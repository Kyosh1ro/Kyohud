-- lua/ky_buff_render.lua -- Buff rendering, value resolution, and autonomous refresh
-- Loaded in the hudmanagerpd2 context declared in mod.txt.
-- Must be loaded after core.lua so that KH utilities are available.
-- This module owns all buff value/text resolution and the autonomous refresh
-- methods that feed KH:draw with presentation data.

if not kyohud then kyohud = Kyosh1roHUD or {} end
Kyosh1roHUD = kyohud
local KH = kyohud

if RequiredScript == "lib/managers/hudmanagerpd2"
        and not KH._buff_render_initialized then

    -- Resolve shared utilities from core.lua (exposed on KH for cross-chunk use).
    local clamp                    = KH.clamp
    local buff_game_time           = KH.BuffGameTime
    local HUD_ACCENT_COLOR         = KH.HUD_ACCENT_COLOR
    local RENDER_CACHES            = KH.RENDER_CACHES
    local FALLBACK_TEXTURE         = KH.FALLBACK_TEXTURE
    local KYO_BUFF_CONFIG          = KH.KYO_BUFF_CONFIG
    local KYO_BUFF_COLORS          = KYO_BUFF_CONFIG and KYO_BUFF_CONFIG.colors
    local KYO_BUFF_PRESENTATION    = KYO_BUFF_CONFIG and KYO_BUFF_CONFIG.buffs

    -- Buff constants grouped into one module table to keep top-level locals low.
    local C = {
        -- ── Autonomous-refresh identifiers ──
        PASSIVE_REGEN_INTERVAL = 5,
        HACKER_SPECIALIZATION_ID = 21,
        POCKET_ECM_GRENADE_ID = "pocket_ecm_jammer",
        POCKET_ECM_COOLDOWN_ID = "pocket_ecm_jammer_debuff",

        -- ── Cell frame geometry ──
        BUFF_CELL_LINE_WIDTH = 1,
        BUFF_PROGRESS_SHADOW_ALPHA = 0.38,
        -- Risers reinforce gently from top to bottom, following the background
        -- gradient. The bottom bar lightens only at its ends: the base remains
        -- anchored and both junctions with the risers stay visible.
        BUFF_CELL_EDGE_ALPHA_TOP    = 0.46,
        BUFF_CELL_EDGE_ALPHA_MID    = 0.54,
        BUFF_CELL_EDGE_ALPHA_BOTTOM = 0.62,
        BUFF_CELL_FOOTER_ALPHA_END  = 0.56,

        -- ── Adaptive visual state thresholds ──
        BUFF_WARNING_RATIO        = 0.35,
        BUFF_WARNING_MIN_SECONDS  = 1.5,
        BUFF_WARNING_MAX_SECONDS  = 5,
        BUFF_CRITICAL_RATIO       = 0.15,
        BUFF_CRITICAL_MIN_SECONDS = 0.75,
        BUFF_CRITICAL_MAX_SECONDS = 2,
        -- `math.sin` receives radians. A frequency of 1.6 Hz remains perceptible
        -- without producing the aggressive flicker of a high-frequency alert.
        BUFF_CRITICAL_PULSE_HZ    = 1.6,
        BUFF_CRITICAL_PULSE_DEPTH = 0.16,
        BUFF_WARNING_COLOR  = Color(1, 0.68, 0.16),
        BUFF_CRITICAL_COLOR = Color(1, 0.26, 0.22),

        -- ── Label placement ──
        BUFF_LABEL_TOP = "top",
        BUFF_LABEL_TIMER = "timer",
    }

    -- Expose label constants
    KH.BUFF_LABEL_TOP = C.BUFF_LABEL_TOP
    KH.BUFF_LABEL_TIMER = C.BUFF_LABEL_TIMER

    -- Expose hacker specialization ID for DebugSimulate in core.lua
    KH.HACKER_SPECIALIZATION_ID = C.HACKER_SPECIALIZATION_ID

    -- Reused work table: `KH:draw` rebuilds the panel twenty times per second
    -- and must not allocate a table per displayed buff. Its lifetime limits to
    -- one render loop iteration.
    local buff_state = {
        remaining    = nil,
        progress     = nil,
        accent_color = nil,
        timer_color  = nil,
        emphasis     = 0,
        alpha_scale  = 1,
    }

    -- ═══════════════════════════════════════════════════
    -- Cross-chunk helper used by core.lua's handle_buff_event
    -- ═══════════════════════════════════════════════════

    -- Native properties and some cooldowns use application time, not game time.
    local function read_app_time() return Application:time() end
    local function application_time()
        local ok, t = pcall(read_app_time)
        t = ok and tonumber(t)
        return t and t == t and t ~= math.huge and t ~= -math.huge and t or nil
    end
    KH.ApplicationTime = application_time

    -- ═══════════════════════════════════════════════════
    -- Buff cell frame rendering
    -- ═══════════════════════════════════════════════════

    -- Row positions are fractional. The static frame and animated outline must
    -- be rounded exactly the same way, or the two traces offset by half a pixel
    -- and appear washed out.
    local function align_buff_cell_rect(x, y, w, h)
        local left = math.floor(x + 0.5)
        local top  = math.floor(y + 0.5)
        local min_size = C.BUFF_CELL_LINE_WIDTH * 2
        return left,
            top,
            math.max(min_size, math.floor(x + w + 0.5) - left),
            math.max(min_size, math.floor(y + h + 0.5) - top)
    end

    -- Cache lookup: nested numeric buckets for exact r, g, b channels plus an
    -- alpha key rounded to 2 decimals. Payloads are allocated only on misses;
    -- distinct Color objects with equal RGB share the same cached entry.
    local function color_alpha_get(cache, color, alpha_key)
        local b1 = cache[color.r or 0]
        if not b1 then return nil end
        local b2 = b1[color.g or 0]
        if not b2 then return nil end
        local b3 = b2[color.b or 0]
        if not b3 then return nil end
        return b3[alpha_key]
    end

    local function color_alpha_set(cache, color, alpha_key, value)
        local cr = color.r or 0
        local b1 = cache[cr]
        if not b1 then b1 = {}; cache[cr] = b1 end
        local cg = color.g or 0
        local b2 = b1[cg]
        if not b2 then b2 = {}; b1[cg] = b2 end
        local cb = color.b or 0
        local b3 = b2[cb]
        if not b3 then b3 = {}; b2[cb] = b3 end
        b3[alpha_key] = value
    end

    local function draw_buff_cell_frame(panel, x, y, w, h, alpha, layer, color, reuse)
        local left, top, width, height = align_buff_cell_rect(x, y, w, h)
        local has_custom_outline = color ~= nil
        color = color or HUD_ACCENT_COLOR

        -- P4+P6: clé numérique bornée (2 décimales = 100 valeurs max)
        local bg_key = math.floor(alpha * 100 + 0.5)
        local bg_gradient = RENDER_CACHES.buff_cell_bg[bg_key]
        if not bg_gradient then
            bg_gradient = {
                0, Color(0.05, 0.09, 0.13):with_alpha(math.min(1, alpha * 1.04)),
                0.45, Color(0.04, 0.07, 0.10):with_alpha(math.min(1, alpha * 1.13)),
                1, Color(0.02, 0.04, 0.06):with_alpha(math.min(1, alpha * 1.22)),
            }
            RENDER_CACHES.buff_cell_bg[bg_key] = bg_gradient
        end

        -- Risers share the same gradient points table; `panel:gradient` accepts the
        -- same reference for both without modification.
        local edge_points = color_alpha_get(RENDER_CACHES.edge_points, color, bg_key)
        if not edge_points then
            edge_points = {
                0, color:with_alpha(alpha * C.BUFF_CELL_EDGE_ALPHA_TOP),
                0.55, color:with_alpha(alpha * C.BUFF_CELL_EDGE_ALPHA_MID),
                1, color:with_alpha(alpha * C.BUFF_CELL_EDGE_ALPHA_BOTTOM),
            }
            color_alpha_set(RENDER_CACHES.edge_points, color, bg_key, edge_points)
        end
        local footer_gradient = color_alpha_get(RENDER_CACHES.buff_cell_footer, color, bg_key)
        if not footer_gradient then
            footer_gradient = {
                0,   color:with_alpha(alpha * C.BUFF_CELL_FOOTER_ALPHA_END),
                0.5, color:with_alpha(alpha * C.BUFF_CELL_EDGE_ALPHA_BOTTOM),
                1,   color:with_alpha(alpha * C.BUFF_CELL_FOOTER_ALPHA_END),
            }
            color_alpha_set(RENDER_CACHES.buff_cell_footer, color, bg_key, footer_gradient)
        end

        if reuse then
            -- Only standard frames are retained. The accent is constant, and
            -- the three immutable gradients use the same rounded alpha key.
            if reuse.fill ~= bg_gradient then
                if reuse[1]:set_gradient_points(bg_gradient) == false
                        or reuse[2]:set_gradient_points(edge_points) == false
                        or reuse[3]:set_gradient_points(edge_points) == false
                        or reuse[4]:set_gradient_points(footer_gradient) == false then return false end
                reuse.fill = bg_gradient
            end
            return true
        end
        panel:gradient({
            x = left,
            y = top,
            w = width,
            h = height,
            orientation = "vertical",
            gradient_points = bg_gradient,
            layer = layer,
        })

        panel:gradient({
            x = left,
            y = top,
            w = C.BUFF_CELL_LINE_WIDTH,
            h = height,
            orientation = "vertical",
            gradient_points = edge_points,
            layer = layer + 1,
        })
        panel:gradient({
            x = left + width - C.BUFF_CELL_LINE_WIDTH,
            y = top,
            w = C.BUFF_CELL_LINE_WIDTH,
            h = height,
            orientation = "vertical",
            gradient_points = edge_points,
            layer = layer + 1,
        })

        panel:gradient({
            x = left,
            y = top + height - C.BUFF_CELL_LINE_WIDTH,
            w = width,
            h = C.BUFF_CELL_LINE_WIDTH,
            orientation = "horizontal",
            gradient_points = footer_gradient,
            layer = layer + 1,
        })

        if has_custom_outline then
            local stroke = C.BUFF_CELL_LINE_WIDTH
            local outline_color = color_alpha_get(RENDER_CACHES.buff_cell_outline, color, bg_key)
            if not outline_color then
                outline_color = color:with_alpha(math.min(1, alpha * 1.15))
                color_alpha_set(RENDER_CACHES.buff_cell_outline, color, bg_key, outline_color)
            end
            local outline_layer = layer + 1
            panel:rect({
                x = left,
                y = top,
                w = width,
                h = stroke,
                color = outline_color,
                layer = outline_layer,
            })
            panel:rect({
                x = left,
                y = top + height - stroke,
                w = width,
                h = stroke,
                color = outline_color,
                layer = outline_layer,
            })
            panel:rect({
                x = left,
                y = top + stroke,
                w = stroke,
                h = height - stroke * 2,
                color = outline_color,
                layer = outline_layer,
            })
            panel:rect({
                x = left + width - stroke,
                y = top + stroke,
                w = stroke,
                h = height - stroke * 2,
                color = outline_color,
                layer = outline_layer,
            })
        end
        return bg_gradient
    end
    KH.DrawBuffCellFrame = draw_buff_cell_frame

    -- ═══════════════════════════════════════════════════
    -- Timed buff progress perimeter outline
    -- ═══════════════════════════════════════════════════

    -- Traces the still-active part of a temporary buff's outline. The path
    -- starts at the top edge midpoint and advances clockwise; its end thus
    -- recedes continuously as the timer approaches zero.
    -- Generic static frames stay at three sides. A buff with an explicit frame
    -- color may use a complete static outline instead.
    local function append_progress_segment(points, corners, remaining, x1, y1, x2, y2, length)
        if remaining <= 0 or length <= 0 then return remaining end
        local index = #points + 1
        if remaining >= length then
            local corner = corners and corners[index]
            if not corner then
                corner = Vector3(x2, y2, 0)
                if corners then corners[index] = corner end
            end
            points[index] = corner
            return remaining - length
        end
        -- Never move a vector that may still belong to an earlier polyline.
        local ratio = remaining / length
        points[index] = Vector3(x1 + (x2 - x1) * ratio, y1 + (y2 - y1) * ratio, 0)
        return 0
    end

    local function draw_timed_buff_progress(panel, x, y, w, h, progress, color, alpha, layer, slot, reuse)
        progress = clamp(tonumber(progress) or 0, 0, 1)
        if progress <= 0 then return end

        -- Same rounding as the static frame: the two outlines overlap.
        x, y, w, h = align_buff_cell_rect(x, y, w, h)

        local line_width = clamp(math.min(w, h) * 0.055, 2, 3)
        -- A full-canvas polyline would obstruct every teammate. Keep the
        -- rounded world bounds as the cache key, but draw in local space.
        local padding = (line_width + 2) * 0.5
        local origin_x, origin_y = x - padding, y - padding
        local remaining_length = (w * 2 + h * 2) * progress
        local half_w = w * 0.5

        -- One immutable start and at most five complete endpoints per visible
        -- slot. Keep the fractional endpoint live, including during a pulse.
        local corners = slot and slot.corners
        if slot and (not corners or corners.x ~= x or corners.y ~= y or corners.w ~= w or corners.h ~= h) then
            corners = { x = x, y = y, w = w, h = h, Vector3(padding + half_w, padding, 0) }
            slot.corners = corners
        end
        local points = slot and slot.points or RENDER_CACHES.progress
        for i = #points, 2, -1 do points[i] = nil end
        x, y = padding, padding
        points[1] = corners and corners[1] or Vector3(x + half_w, y, 0)
        remaining_length = append_progress_segment(
            points, corners, remaining_length, x + half_w, y, x + w, y, half_w
        )
        remaining_length = append_progress_segment(
            points, corners, remaining_length, x + w, y, x + w, y + h, h
        )
        remaining_length = append_progress_segment(
            points, corners, remaining_length, x + w, y + h, x, y + h, w
        )
        remaining_length = append_progress_segment(
            points, corners, remaining_length, x, y + h, x, y, h
        )
        append_progress_segment(
            points, corners, remaining_length, x, y, x + half_w, y, half_w
        )

        if reuse then
            local halo, stroke = reuse[5], reuse[6]
            if halo:set_points(points) == false or stroke:set_points(points) == false then return false end
            if reuse.tint ~= color then
                if stroke:set_color(color) == false then return false end
            end
            if reuse.tint ~= color or reuse.opacity ~= alpha then
                if halo:set_alpha(alpha * C.BUFF_PROGRESS_SHADOW_ALPHA) == false or stroke:set_alpha(alpha) == false then return false end
            end
            return true
        end
        panel:polyline({
            x = origin_x, y = origin_y, w = w + 2 * padding, h = h + 2 * padding,
            points = points,
            line_width = line_width + 2,
            color = Color.black,
            alpha = alpha * C.BUFF_PROGRESS_SHADOW_ALPHA,
            layer = layer,
        })
        panel:polyline({
            x = origin_x, y = origin_y, w = w + 2 * padding, h = h + 2 * padding,
            points = points,
            line_width = line_width,
            color = color,
            alpha = alpha,
            layer = layer + 1,
        })
    end
    KH.DrawTimedBuffProgress = draw_timed_buff_progress

    -- ═══════════════════════════════════════════════════
    -- Adaptive visual state of a buff cell
    -- ═══════════════════════════════════════════════════
    -- Only four states, resolved once per rendered buff:

    --   persistent: no known timer. Stable tint, no simulated progression,
    --                no pulsing.
    --   normal     : temporary buff far from expiry. It keeps its presentation
    --                color, including debuff tint.
    --   warning    : approaching expiry. Amber, increased opacity.
    --   critical   : imminent expiry. Red, increased opacity and retained
    --                pulsing.

    -- `accent_color` tints the animated perimeter outline and is set only for
    -- a temporary buff: a permanent indicator never receives it. The cell's
    -- static frame is not part of this state — it always keep `HUD_ACCENT_COLOR`
    -- and its three-sided silhouette.

    -- Thresholds combine a fraction of duration and second bounds:
    -- a 60 s buff thus does not turn amber for twenty seconds, and a
    -- 3 s buff still retains a readable warning phase.

    local function resolve_buff_state(buff, t)
        local state = buff_state
        local duration = tonumber(buff.duration)

        -- Debug preview freezes remaining time to present each state long enough
        -- to inspect; the game uses only `t_end`.
        local remaining = tonumber(buff.preview_remaining)
        if not remaining and buff.t_end then
            remaining = math.max(0, buff.t_end - t)
        end

        state.remaining    = remaining
        state.progress     = nil
        state.accent_color = nil
        state.timer_color  = nil
        state.emphasis     = 0
        state.alpha_scale  = 1

        if not remaining or not duration or duration <= 0 then
            -- Permanent indicator: no progression, no perimeter outline, no
            -- invented urgency.
            return state
        end

        state.progress = clamp(remaining / duration, 0, 1)
        -- A temporary debuff remains identifiable by its own color as long as
        -- no urgency must take precedence.
        state.accent_color = buff.color or HUD_ACCENT_COLOR

        local critical_at = clamp(
            duration * C.BUFF_CRITICAL_RATIO,
            C.BUFF_CRITICAL_MIN_SECONDS,
            C.BUFF_CRITICAL_MAX_SECONDS
        )
        local warning_at = clamp(
            duration * C.BUFF_WARNING_RATIO,
            C.BUFF_WARNING_MIN_SECONDS,
            C.BUFF_WARNING_MAX_SECONDS
        )

        if remaining <= critical_at then
            state.accent_color = C.BUFF_CRITICAL_COLOR
            state.timer_color  = C.BUFF_CRITICAL_COLOR
            state.emphasis     = 1
            local pulse = 0.5 + 0.5 * math.sin(t * math.pi * 2 * C.BUFF_CRITICAL_PULSE_HZ)
            state.alpha_scale = 1 - C.BUFF_CRITICAL_PULSE_DEPTH * (1 - pulse)
        elseif remaining <= warning_at then
            state.accent_color = C.BUFF_WARNING_COLOR
            state.timer_color  = C.BUFF_WARNING_COLOR
            state.emphasis     = 0.55
        end

        return state
    end
    KH.ResolveBuffState = resolve_buff_state

    -- ═══════════════════════════════════════════════════
    -- Buff metadata and icon resolution
    -- ═══════════════════════════════════════════════════

    -- Optional cell label, bypassing value_text. AI buffs retain their historical marker above the icon; others have one only if KyoHUD presentation declares `label`, whose `placement` field chooses between BUFF_LABEL_TOP and BUFF_LABEL_TIMER. Text and placement are returned separately: KH:draw allocates no table and translation is resolved once per identifier, not per frame.
    local function buff_label(buff)
        if buff.label_text then
            return buff.label_text, buff.label_placement or C.BUFF_LABEL_TOP
        elseif buff.title_text then
            return buff.title_text, C.BUFF_LABEL_TOP
        end
        return nil, C.BUFF_LABEL_TOP
    end
    KH.BuffLabel = buff_label

    local function icon_for_buff(buff_id)
        local map_entry = KH:GetVanillaHUDBuffDefinition(buff_id)
        if map_entry then
            local tex, rect = KH.get_icon_data(map_entry)
            local descriptor = { texture = tex, rect = rect }
            if map_entry.icon_rotation then
                descriptor.rotation = map_entry.icon_rotation
            end
            return descriptor
        end
        return { texture = FALLBACK_TEXTURE }
    end
    KH.IconForBuff = icon_for_buff

    local function current_perk_deck_ids()
        local ok, specialization_id, base_specialization_id = pcall(function()
            local skilltree = managers and managers.skilltree
            local current = skilltree and skilltree:get_specialization_value("current_specialization")
            current = tonumber(current)
            if not current then return nil, nil end

            local skilltree_tweak = tweak_data and tweak_data.skilltree
            local specialization = skilltree_tweak
                and skilltree_tweak.specializations
                and skilltree_tweak.specializations[current]
            return current, tonumber(specialization and specialization.based_on) or current
        end)
        if not ok then return nil, nil end
        return specialization_id, base_specialization_id
    end
    KH.CurrentPerkDeckIds = current_perk_deck_ids

    local function color_from_presentation(value)
        if not value then return nil end
        if type(value) ~= "string" then return value end

        local definition = KYO_BUFF_COLORS[value] or value
        local ok, color = pcall(function()
            if type(definition) == "table" then
                return Color(unpack(definition))
            end
            return Color(definition)
        end)
        return ok and color or nil
    end

    -- Provider metadata never owns the KyoHUD-specific tint.
    local function color_for_buff(buff_id, is_debuff)
        if is_debuff then
            return color_from_presentation("debuff")
                or Color.white
        end

        local presentation = KYO_BUFF_PRESENTATION[buff_id]
        return color_from_presentation(presentation and presentation.color)
            or Color.white
    end
    KH.ColorForBuff = color_for_buff

    local function frame_color_for_buff(buff_id)
        local presentation = KYO_BUFF_PRESENTATION[buff_id]
        return color_from_presentation(presentation and presentation.frame_color)
    end
    KH.FrameColorForBuff = frame_color_for_buff

    local function icon_for_equipped_perk_deck()
        local specialization_id = current_perk_deck_ids()
        if not specialization_id then
            return icon_for_buff("equipped_perk_deck")
        end

        if KH._equipped_perk_deck_id == specialization_id and KH._equipped_perk_deck_icon then
            return KH._equipped_perk_deck_icon
        end

        -- This game API resolves the correct atlas itself, including for DLC decks. Keep the generic provider icon as a fallback.
        local icon_ok, texture, rect = pcall(function()
            local skilltree_tweak = tweak_data and tweak_data.skilltree
            return skilltree_tweak:get_specialization_icon_data(specialization_id)
        end)
        if not (icon_ok and texture and KH.has_texture(texture)) then
            return icon_for_buff("equipped_perk_deck")
        end

        KH._equipped_perk_deck_id = specialization_id
        KH._equipped_perk_deck_icon = { texture = texture, rect = rect }
        return KH._equipped_perk_deck_icon
    end
    KH.IconForEquippedPerkDeck = icon_for_equipped_perk_deck

    local function equipped_perk_deck_entry(hud)
        if not hud._equipped_perk_deck_buff then
            hud._equipped_perk_deck_buff = {
                id = "equipped_perk_deck",
                color = color_for_buff("equipped_perk_deck", false),
                persistent = true,
            }
        end
        hud._equipped_perk_deck_buff.icon = icon_for_equipped_perk_deck()
        return hud._equipped_perk_deck_buff
    end
    KH.EquippedPerkDeckEntry = equipped_perk_deck_entry

    local function active_equipped_perk_buff(hud)
        local _, base_specialization_id = current_perk_deck_ids()
        local candidates = KH:GetKyoEquippedPerkBuffCandidates(base_specialization_id)

        for _, buff_id in ipairs(candidates) do
            local buff = hud._buffs[buff_id]
            if buff and buff.icon and hud:is_buff_visible(buff_id) then
                return buff, buff_id
            end
        end

        return nil, nil
    end
    KH.ActiveEquippedPerkBuff = active_equipped_perk_buff

    local function title_for_buff(buff_id)
        local definition = KH:GetVanillaHUDBuffDefinition(buff_id)
        local title = definition and definition.title
        if title == nil then return nil end
        title = tostring(title)
        return definition.localized and KH.localized_text(title, title) or title
    end
    KH.TitleForBuff = title_for_buff

    local function presentation_label_for_buff(buff_id)
        local presentation = KYO_BUFF_PRESENTATION[buff_id]
        local label = presentation and presentation.label
        if not label then return nil, nil end
        local text = label.id and KH.localized_text(label.id, label.fallback) or label.fallback
        return text, label.placement == "timer" and "timer" or "top"
    end
    KH.PresentationLabelForBuff = presentation_label_for_buff

    local function compare_buff_arrival(a, b)
        local pa = tonumber(a.priority) or 0
        local pb = tonumber(b.priority) or 0
        if pa ~= pb then return pa < pb end
        local oa = a.order_t or a.start_t or 0
        local ob = b.order_t or b.start_t or 0
        if oa ~= ob then return oa < ob end
        return a.id < b.id
    end
    KH.CompareBuffArrival = compare_buff_arrival

    -- ═══════════════════════════════════════════════════
    -- Buff source timing and value resolution
    -- ═══════════════════════════════════════════════════
    -- Moved from core.lua: these helpers are only consumed by the autonomous
    -- refresh methods and format_buff_value, both now owned by this module.

    local function source_deadline(data)
        local expire_t = tonumber(data.expire_t)
        local duration = tonumber(data.duration)
        if expire_t then return expire_t, duration end
        if duration then
            local start_t = tonumber(data.t)
            return start_t and start_t + duration, duration
        end

        if type(data.stacks) == "table" then
            local latest_expire_t
            for _, stack in ipairs(data.stacks) do
                local stack_expire_t = type(stack) == "table" and tonumber(stack.expire_t)
                if stack_expire_t and (not latest_expire_t or stack_expire_t > latest_expire_t) then
                    latest_expire_t = stack_expire_t
                end
            end
            return latest_expire_t, data._timed_stacks and 0 or nil
        end
    end

    -- An untagged deadline was historically converted once from application
    -- time. Keep that conversion per source, not on the winning HUD card.
    local function legacy_deadline(source, deadline, duration, game_t, app_t)
        if source._legacy_deadline ~= deadline then
            source._legacy_deadline = deadline
            source._legacy_game_end, source._legacy_hint_end = nil, nil
        end
        if source._legacy_game_end then return source._legacy_game_end end
        if deadline and not app_t then
            if duration and not source._legacy_hint_end then source._legacy_hint_end = game_t + duration end
            return source._legacy_hint_end, true
        end
        source._legacy_game_end = game_t + (deadline and deadline - app_t or duration)
        return source._legacy_game_end
    end

    local function largest_source_value(sources)
        local result
        for _, source in pairs(sources) do
            if not source.is_calculated then
                local value = tonumber(source.value)
                if value and (not result or value > result) then
                    result = value
                end
            end
        end
        return result
    end

    local function source_stack_count(source)
        local count = tonumber(source and source.stack_count)
        if count then return math.floor(count) end
        if source and type(source.stacks) == "table" then return #source.stacks end
        return nil
    end

    local function largest_stack_count(sources)
        local result
        for _, source in pairs(sources) do
            local count = source_stack_count(source)
            if count and (not result or count > result) then
                result = count
            end
        end
        return result
    end

    local function compact_number(value)
        local text = string.format("%.2f", value)
        text = string.gsub(text, "(%..-)0+$", "%1")
        return string.gsub(text, "%.$", "")
    end

    -- ═══════════════════════════════════════════════════
    -- Native game-state multipliers (moved from core.lua)
    -- ═══════════════════════════════════════════════════
    -- These wrap PD2 manager calls and return the multiplier/fraction used
    -- by the stat-card text formatters below.

    local function current_player_damage()
        local ok, player_damage = pcall(function()
            local player = managers.player and managers.player:player_unit()
            return alive(player) and player:character_damage()
        end)
        return ok and player_damage or nil
    end

    -- Private receivers for the read-only stat query. Never patch a game object
    -- or retain its blueprint, parts, state or multiplier between refreshes.
    local factory_view, market_view = {}, {}
    -- Only bound during the protected private query; nested reads restore it.
    local damage_trace

    function factory_view:_part_data(id, model, overrides)
        local catalog = tweak_data.weapon.factory
        local spec, part = catalog[model], catalog.parts[id]
        -- Stock traversal only reads these tables. Overlays need writable
        -- copies; let the real factory handle those and nonstandard entries.
        if spec and type(part) == "table" and getmetatable(part) == nil
                and not (spec.override and spec.override[id]) and not (overrides and overrides[id]) then
            return part
        end
        if damage_trace then damage_trace.stock_parts = damage_trace.stock_parts + 1 end
        return managers.weapon_factory:_part_data(id, model, overrides)
    end

    -- The stock assembler preserves the input order when no part can add,
    -- override or exclude another. In that case the last ammo entry wins.
    -- Inspect the live parts every time; never keep a blueprint or its stats.
    local plain_ammo_reader
    local function plain_ammo(model, blueprint)
        local catalog = tweak_data.weapon.factory
        local spec, parts = catalog[model], catalog.parts
        if not spec or getmetatable(spec) or getmetatable(parts) then return false end
        local stats
        for _, id in ipairs(blueprint) do
            local part = parts[id]
            if (spec.adds and spec.adds[id]) or (spec.override and spec.override[id])
                    or type(part) ~= "table" or getmetatable(part) or part.override or part.adds or part.adds_type
                    or part.depends_on or part.forbids then return false end
            if part.type == "ammo" then stats = part.custom_stats end
        end
        return true, stats
    end

    local function damage_stamp()
        local rt = KH.hud and KH.hud.runtime
        local probe = rt and rt._residual_probe
        if probe and probe.active and not probe.done and not probe.mode then
            return rt, rt:_residual_stamp()
        end
    end

    function market_view:ignore_damage_upgrades(name, blueprint)
        local rt, start = damage_stamp()
        local trace = damage_trace
        if trace then trace.ammo_start = trace.timer:_residual_stamp() end
        local model = managers.weapon_factory:get_factory_id_by_weapon_id(name)
        local simple, stats
        if plain_ammo_reader then simple, stats = plain_ammo(model, blueprint) end
        if not simple then stats = factory_view:get_ammo_data_from_weapon(model, blueprint) end
        if trace then
            trace.path = simple and "plain" or "assembly"
            trace.ammo_end = trace.timer:_residual_stamp()
        end
        if start then rt:_residual_record(simple and "buff_damage_plain" or "buff_damage_assembly", start) end
        if stats and stats.ignore_damage_upgrades ~= nil then return stats.ignore_damage_upgrades end
        return managers.blackmarket:ignore_damage_upgrades(name, nil)
    end

    local MARKET_SOURCE = "lib/managers/blackmarketmanager"
    local FACTORY_SOURCE = "lib/managers/weaponfactorymanager"
    local methods = {
        {"damage_multiplier", "lib/units/weapons/newraycastweaponbase", 1, "_alt_fire_data", "_blueprint"},
        {"damage_multiplier", MARKET_SOURCE, 7},
        {"ignore_damage_upgrades", MARKET_SOURCE, 3, "get_ammo_data_from_weapon", "ignore_damage_upgrades"},
        {"is_weapon_modified", MARKET_SOURCE, 3},
        {"_convert_add_to_mul", MARKET_SOURCE, 2},
        {"get_factory_id_by_weapon_id", FACTORY_SOURCE, 2},
        {"get_ammo_data_from_weapon", FACTORY_SOURCE, 3},
        {"get_assembled_blueprint", FACTORY_SOURCE, 3},
        {"_get_forbidden_parts", FACTORY_SOURCE, 3},
        {"_get_override_parts", FACTORY_SOURCE, 3},
        {"_part_data", FACTORY_SOURCE, 4, "deep_clone", "is_part_valid"},
        {"is_part_valid", FACTORY_SOURCE, 2},
        {"deep_clone", "core/lib/utils/coretable", 1},
    }

    -- Identity alone would accept a replacement installed before HUD init.
    -- Check origin, shape and the literal dependencies of adapted methods.
    -- No bytecode is loaded, retained or logged.
    local function recognized(fn, spec)
        if type(fn) ~= "function" then return false end
        local info = debug.getinfo(fn, "Su")
        if not info or info.what ~= "Lua" or info.nups ~= 0 or info.isvararg
                or (info.nparams and info.nparams ~= spec[3]) then return false end
        local path = info.source:lower():gsub("^[@=]", ""):gsub("\\", "/"):gsub("%.lua$", "")
        if path ~= spec[2] then return false end
        if spec[4] then
            local body = string.dump(fn)
            if not body:find(spec[4], 1, true) or not body:find(spec[5], 1, true) then return false end
        end
        return true
    end

    -- A protected metatable can expose the expected class while dispatching
    -- elsewhere. Compare identities only; never follow a custom __index.
    local function class_of(object)
        if type(object) ~= "table" then return nil end
        local class = getmetatable(object)
        if type(class) == "table" and rawequal(rawget(class, "__index"), class)
                and rawequal(debug.getmetatable(object), class) then return class end
        return nil
    end

    local function instance(object, class)
        return type(class) == "table" and rawequal(class_of(object), class)
    end

    -- CoreClass subclasses inherit the same reader only while every link
    -- agrees with its declared super and none shadows the method. Recheck on
    -- every query: links and methods can change without replacing the object.
    local function inherits_damage_reader(base)
        local root = NewRaycastWeaponBase
        if type(root) ~= "table" then return false end
        local class = class_of(base)
        for _ = 1, 8 do
            if rawequal(class, root) then return true end
            if not class or rawget(class, "damage_multiplier") ~= nil then return false end
            local parent = class_of(class)
            if not parent or not rawequal(rawget(class, "super"), parent) then return false end
            class = parent
        end
        return rawequal(class, root)
    end

    local function damage_view(base)
        if not debug or type(debug.getinfo) ~= "function" or type(debug.getmetatable) ~= "function" then
            return nil, "context", "info"
        end
        if not inherits_damage_reader(base) or type(rawget(base, "_blueprint")) ~= "table"
                or getmetatable(base._blueprint) ~= nil then return nil, "base" end
        local market, factory = rawget(managers, "blackmarket"), rawget(managers, "weapon_factory")
        if not instance(market, BlackMarketManager) then return nil, "context", "market" end
        if not instance(factory, WeaponFactoryManager) then return nil, "context", "factory" end
        if type(string.dump) ~= "function" then return nil, "context", "dump" end

        for i, spec in ipairs(methods) do
            local key, source = spec[1], spec[2]
            local object, class, view
            if source == FACTORY_SOURCE then
                object, class, view = factory, WeaponFactoryManager, factory_view
            elseif source == MARKET_SOURCE then
                object, class, view = market, BlackMarketManager, market_view
            elseif i == 1 then
                object, class = base, NewRaycastWeaponBase
            else
                class = _G
            end
            if object and rawget(object, key) ~= nil then return nil, "shadow", i end
            local fn = rawget(class, key)
            if not spec.fn then
                if not recognized(fn, spec) then return nil, "source", i end
                if key == "get_ammo_data_from_weapon" then
                    local body = string.dump(fn)
                    plain_ammo_reader = body:find("get_assembled_blueprint", 1, true)
                        and body:find("ammo", 1, true) and body:find("custom_stats", 1, true)
                end
                spec.fn = fn
                if view and not view[key] then view[key] = fn end
            elseif fn ~= spec.fn then
                return nil, "changed", i
            end
        end

        if damage_trace then damage_trace.checked = damage_trace.timer:_residual_stamp() end
        local user = base._setup and base._setup.user_unit
        local movement = alive(user) and user:movement()
        local value = market_view:damage_multiplier(base._name_id, base:categories(), base._silencer,
            nil, movement and movement._current_state, base._blueprint)
        local alt = base._alt_fire_active and base._alt_fire_data
        return alt and value * (alt.damage_mul or 1) or value
    end

    -- The optional diagnostic observes the refusal and slot at this boundary.
    -- Never pass diagnostic arguments on to the game.
    local function measured_native(rt, start, ...)
        rt:_residual_record("buff_damage_fallback", start)
        return ...
    end

    function KH.ReadNativeDamageMultiplier(base)
        local rt, start = damage_stamp()
        if start then return measured_native(rt, start, base:damage_multiplier()) end
        return base:damage_multiplier()
    end

    local function finish_damage(trace, ...)
        trace.timer:record_damage(trace)
        return ...
    end

    function KH.ReadDamageMultiplier(base)
        local rt = KH.hud and KH.hud.runtime
        local timer = rt and rt._timeline
        if timer and timer.row and not timer.invalid then
            local previous = damage_trace
            local trace = {timer=timer, start=timer:_residual_stamp(), stock_parts=0}
            damage_trace = trace
            local ok, value, reason, slot = pcall(damage_view, base)
            damage_trace = previous
            if ok and type(value) == "number" then return finish_damage(trace, value) end
            trace.reason, trace.slot = ok and reason or "error", slot
            trace.native = timer:_residual_stamp()
            return finish_damage(trace, KH.ReadNativeDamageMultiplier(base, trace.reason, slot))
        end
        local ok, value, reason, slot = pcall(damage_view, base)
        if ok and type(value) == "number" then return value end
        return KH.ReadNativeDamageMultiplier(base, ok and reason or "error", slot)
    end

    local function native_damage_increase_multiplier()
        local ok, multiplier = pcall(function()
            local pm = managers.player
            if not pm then return 1 end
            local player = pm:player_unit()
            local damage = alive(player) and player:character_damage()
            local inventory = alive(player) and player:inventory()
            local weapon = inventory and inventory:equipped_unit()
            local base = alive(weapon) and weapon:base()
            local tweak = base and base:weapon_tweak_data()
            local categories = tweak and tweak.categories or {}
            local primary_category = categories[1]

            -- BlackMarketManager:damage_multiplier() includes Trigger Happy even
            -- though PlayerStandard applies that property to each shot. Remove it
            -- from this fresh static query, then apply it once below.
            local trigger_mul = tonumber(pm:get_property("trigger_happy", 1)) or 1

            local static_mul = 1
            if base then
                local ok_static, base_mul = pcall(KH.ReadDamageMultiplier, base)
                if ok_static and base_mul then static_mul = static_mul * base_mul end
            end
            if trigger_mul ~= 0 then static_mul = static_mul / trigger_mul end

            local ignore = tweak and tweak.ignore_damage_multipliers
            local combat_medic_mul = pm:temporary_upgrade_value(
                "temporary", "combat_medic_damage_multiplier", 1)
            if ignore then return static_mul * combat_medic_mul end

            local state = pm:get_current_state()
            local overkill_all = state and state._overkill_all_weapons or false
            local health_ratio_mul = state and state._damage_health_ratio_mul or 0
            local health_ratio_mul_melee = state and state._damage_health_ratio_mul_melee or 0

            local mul = 1
            mul = mul * pm:temporary_upgrade_value("temporary", "dmg_multiplier_outnumbered", 1)
            if overkill_all or (base and base:is_category("shotgun", "saw")) then
                mul = mul * pm:temporary_upgrade_value("temporary", "overkill_damage_multiplier", 1)
            end
            if damage then
                local health_ratio = damage:health_ratio()
                local damage_health_ratio = pm:get_damage_health_ratio(health_ratio, primary_category or "primary")
                if damage_health_ratio > 0 then
                    local upgrade = (base and base:is_category("saw") and health_ratio_mul_melee)
                        or health_ratio_mul or 0
                    mul = mul * (1 + upgrade * damage_health_ratio)
                end
            end
            mul = mul * pm:temporary_upgrade_value("temporary", "berserker_damage_multiplier", 1)
            mul = mul * trigger_mul
            mul = mul * combat_medic_mul
            return static_mul * mul
        end)
        return ok and tonumber(multiplier) or 1
    end

    local function native_damage_reduction_multiplier()
        local ok, multiplier = pcall(function()
            local pm = managers.player
            if not pm or not pm.damage_reduction_skill_multiplier then return 1 end
            -- Only the native passive_damage_reduction branch indexes
            -- player_unit():character_damage() without guarding. When that
            -- upgrade is owned but no live player unit exists (custody,
            -- pre-spawn, spectating), skip the native call to avoid a
            -- per-frame engine nil-index error; every other case is safe.
            if pm.has_category_upgrade
                and pm:has_category_upgrade("player", "passive_damage_reduction")
                and not alive(pm:player_unit()) then
                return 1
            end
            return pm:damage_reduction_skill_multiplier("bullet")
        end)
        return ok and tonumber(multiplier) or 1
    end

    local function native_passive_health_regen_fraction()
        local ok, fraction = pcall(function()
            local pm = managers.player
            local damage = current_player_damage()
            if not pm or not damage then return 0 end

            local maximum = tonumber(damage:_max_health())
            if not maximum or maximum <= 0 then return 0 end

            -- health_regen() is a max-health ratio (Muscle/Gorilla,
            -- Hostage Taker and temporary ratio sources). fixed_health_regen()
            -- is a health-point amount (crew regeneration), normalized here.
            local ratio = tonumber(pm:health_regen()) or 0
            local fixed = tonumber(pm:fixed_health_regen(damage:health_ratio())) or 0
            local healing_mul = tonumber(damage._healing_reduction) or 1
            local base_fraction = (ratio + fixed / maximum) * healing_mul

            -- Grinder heals a fixed amount per stack and tick. Normalize its
            -- active throughput to the same five-second interval as PV+.
            local grinder_fraction = 0
            local grinder_stacks = damage._damage_to_hot_stack
            if grinder_stacks and #grinder_stacks > 0 then
                local grinder_value = tonumber(pm:upgrade_value(
                    "player", "damage_to_hot", 0)) or 0
                local grinder_tick_time = tonumber(damage._doh_data
                    and damage._doh_data.tick_time) or 1
                if grinder_tick_time > 0 then
                    local hp_per_interval = #grinder_stacks * grinder_value
                        * C.PASSIVE_REGEN_INTERVAL / grinder_tick_time
                    grinder_fraction = hp_per_interval / maximum * healing_mul
                end
            end

            return math.max(0, base_fraction + grinder_fraction)
        end)
        return ok and tonumber(fraction) or 0
    end

    local function native_melee_damage_multiplier()
        local ok, multiplier = pcall(function()
            local pm = managers.player
            if not pm then return 1 end
            local player = pm:player_unit()
            local damage = alive(player) and player:character_damage()
            local mul = 1
            mul = mul * pm:upgrade_value("player", "non_special_melee_multiplier", 1)
            local melee_entry = managers.blackmarket and managers.blackmarket:equipped_melee_weapon()
            local melee_tweak = melee_entry and tweak_data.blackmarket.melee_weapons[melee_entry]
            if melee_tweak and melee_tweak.stats then
                local weapon_type = melee_tweak.stats.weapon_type
                if weapon_type then
                    mul = mul * pm:upgrade_value("player",
                        "melee_" .. tostring(weapon_type) .. "_damage_multiplier", 1)
                end
            end
            if pm:has_category_upgrade("melee", "stacking_hit_damage_multiplier") then
                local movement = alive(player) and player:movement()
                local stack_state = movement and movement._state_data
                    and movement._state_data.stacking_dmg_mul
                    and movement._state_data.stacking_dmg_mul.melee
                if stack_state and stack_state[1] then
                    local t = TimerManager:game():time()
                    if t < stack_state[1] then
                        mul = mul * (1 + pm:upgrade_value("melee", "stacking_hit_damage_multiplier", 0)
                            * (stack_state[2] or 0))
                    end
                end
            end
            local state = pm:get_current_state()
            local health_ratio_mul_melee = state and state._damage_health_ratio_mul_melee or 0
            if damage then
                local health_ratio = damage:health_ratio()
                local damage_health_ratio = pm:get_damage_health_ratio(health_ratio, "melee")
                if damage_health_ratio > 0 then
                    mul = mul * (1 + health_ratio_mul_melee * damage_health_ratio)
                end
            end
            mul = mul * pm:temporary_upgrade_value("temporary", "berserker_damage_multiplier", 1)
            mul = mul * pm:get_melee_dmg_multiplier()
            return mul
        end)
        return ok and tonumber(multiplier) or 1
    end

    -- ═══════════════════════════════════════════════════
    -- Stat-card text formatters (moved from core.lua)
    -- ═══════════════════════════════════════════════════

    local function damage_increase_text()
        local multiplier = native_damage_increase_multiplier()
        local bonus = (multiplier - 1) * 100
        if bonus <= 5 then return "+5%" end
        return string.format("%+.0f%%", bonus)
    end

    local function damage_reduction_text()
        local multiplier = native_damage_reduction_multiplier()
        local reduction = clamp(1 - multiplier, 0, 1)
        if reduction < 0.005 then return "-0%" end
        return string.format("-%.0f%%", reduction * 100)
    end

    local function passive_health_regen_text()
        return string.format("%.1f%%", native_passive_health_regen_fraction() * 100)
    end

    local function melee_damage_increase_text()
        local multiplier = native_melee_damage_multiplier()
        return "x" .. compact_number(multiplier)
    end

    local function calculated_base_dodge()
        local pm = managers.player
        local player = pm:player_unit()
        if not alive(player) then return end
        local movement = player:movement()
        local damage = player:character_damage()
        if not movement or not damage then return end

        local screens
        if pm.smoke_screens then
            screens = pm:smoke_screens()
        else
            screens = pm._smoke_screen_effects
        end
        if type(screens) ~= "table" then return end
        local position
        if next(screens) then
            position = movement:m_pos()
            if not position then return end
        end

        -- PlayerManager already accounts for Sicario, personal multipliers and allied bonuses.
        local armor = pm:body_armor_value("dodge")
        local skill = pm:skill_dodge_chance(movement:running(), movement:crouching(), movement:zipline_unit())
        if not armor or not skill then return end
        local result = (tweak_data.player.damage.DODGE_INIT or 0) + armor + skill
        if damage._temporary_dodge_t then
            local now = buff_game_time()
            if not now then return end
            if damage._temporary_dodge_t > now then result = result + damage._temporary_dodge end
        end

        -- PlayerDamage uses just the first matching projectile for this separate roll.
        local smoke_dodge = 0
        if position then
            for _, smoke in pairs(screens) do
                if smoke:alive() then
                    local inside, _, data = smoke:is_in_smoke(position)
                    if inside then
                        if not data or not data.dodge_chance then return end
                        smoke_dodge = data.dodge_chance
                        break
                    end
                end
            end
        end
        -- Keep the native operation order even at zero: half-point rounding depends on it.
        return 1 - (1 - result) * (1 - smoke_dodge)
    end

    local function total_dodge_chance_text()
        local ok, value = pcall(calculated_base_dodge)
        if not ok or not value or value ~= value or math.abs(value) == math.huge then return end
        return string.format("%.0f%%", math.max(value * 100, 0))
    end

    -- ═══════════════════════════════════════════════════
    -- BUFF_VALUE_FORMATTERS: dispatch table for value_format strings
    -- ═══════════════════════════════════════════════════

    local BUFF_VALUE_FORMATTERS = {
        percent = function(sources)
            local value = largest_source_value(sources)
            return value and string.format("%.0f%%", value * 100) or nil
        end,
        multiplier_percent = function(sources)
            local value = largest_source_value(sources)
            return value and string.format("%+.0f%%", (value - 1) * 100) or nil
        end,
        multiplier = function(sources)
            local value = largest_source_value(sources)
            return value and ("x" .. compact_number(value)) or nil
        end,
        negative_number = function(sources)
            local value = largest_source_value(sources)
            return value and string.format("-%.0f", math.abs(value)) or nil
        end,
        negative_number_1 = function(sources)
            local value = largest_source_value(sources)
            return value and string.format("-%.1f", math.abs(value)) or nil
        end,
        bonus_fraction = function(sources)
            local value = largest_source_value(sources)
            return value and value > 0 and string.format("%+.0f%%", value * 100) or nil
        end,
        reduction_fraction = function(sources)
            local value = largest_source_value(sources)
            return value and value > 0 and string.format("-%.0f%%", value * 100) or nil
        end,
        health_per_interval = function(sources)
            local source
            for _, candidate in pairs(sources) do
                if tonumber(candidate.value) and tonumber(candidate.interval) then
                    source = candidate
                    break
                end
            end
            if not source or source.value <= 0 or source.interval <= 0 then return nil end
            local suffix = source.value_kind == "health_points_per_tick" and " HP" or "%"
            local value = source.value_kind == "health_points_per_tick"
                and source.value or source.value * 100
            return compact_number(value) .. suffix .. " / " .. compact_number(source.interval) .. "s"
        end,
        damage_increase = damage_increase_text,
        damage_reduction = damage_reduction_text,
        melee_damage_increase = melee_damage_increase_text,
        passive_health_regen = passive_health_regen_text,
        total_dodge_chance = total_dodge_chance_text,
        sixth_sense_count = function(sources)
            local value = largest_source_value(sources)
            if value == nil or value <= 0 then return nil end
            return tostring(value)
        end,
        -- Underdog merged card: the basic upgrade (dmg_multiplier_outnumbered) is a
        -- damage multiplier (e.g. 1.15 -> "+15%"), the aced upgrade
        -- (dmg_dampener_outnumbered) is a damage-taken multiplier (e.g. 0.9 ->
        -- "-10%"). Both sources feed this one buff via the catalog route; each is
        -- identified by its source_id. Returns "+15%|-10%" when both are owned.
        underdog_combined = function(sources)
            local bonus_text, reduction_text
            for _, source in pairs(sources) do
                local value = tonumber(source.value)
                if value then
                    if source.source_id == "underdog" then
                        local bonus = (value - 1) * 100
                        if math.abs(bonus) >= 0.5 then
                            bonus_text = string.format("+%.0f%%", bonus)
                        end
                    elseif source.source_id == "underdog_aced" then
                        local reduction = clamp(1 - value, 0, 1) * 100
                        if reduction >= 0.5 then
                            reduction_text = string.format("-%.0f%%", reduction)
                        end
                    end
                end
            end
            if bonus_text and reduction_text then
                return bonus_text .. "|" .. reduction_text
            end
            return bonus_text or reduction_text
        end,
    }

    local function format_vanillahud_value(definition, sources)
        local show_value = definition and definition.show_value
        if show_value == nil or show_value == false then return nil end

        local value = largest_source_value(sources)
        if value == nil then return nil end

        local ok, text = pcall(function()
            if type(show_value) == "function" then
                return show_value(value)
            elseif type(show_value) == "string" then
                return string.format(show_value, value)
            end
            return tostring(value)
        end)
        return ok and text ~= nil and tostring(text) or nil
    end

    local function format_buff_value(buff_id, sources)
        local runtime_definition = KH:GetVanillaHUDBuffDefinition(buff_id)
        local presentation = KYO_BUFF_PRESENTATION[buff_id]
        local value_format = presentation and presentation.value_format
        local formatter = value_format and BUFF_VALUE_FORMATTERS[value_format]
        local value_text
        if presentation and presentation.value_format then
            value_text = formatter and formatter(sources) or nil
        elseif runtime_definition and runtime_definition.show_value ~= nil then
            value_text = format_vanillahud_value(runtime_definition, sources)
        else
            value_text = formatter and formatter(sources) or nil
        end
        local stack_count = largest_stack_count(sources)
        local stack_text
        local stack_format = presentation and presentation.stack_format
        if stack_format == "biker_charges" and stack_count then
            local maximum = tonumber(tweak_data and tweak_data.upgrades
                and tweak_data.upgrades.wild_max_triggers_per_time) or 0
            stack_text = "x" .. tostring(math.max(0, maximum - stack_count))
        elseif runtime_definition and runtime_definition.show_stack_count ~= false
                and stack_count and stack_count > 0 then
            stack_text = "x" .. tostring(stack_count)
        end
        return value_text, stack_text
    end

    -- ═══════════════════════════════════════════════════
    -- Autonomous refresh methods (moved from core.lua)
    -- ═══════════════════════════════════════════════════
    -- These feed KH:draw with presentation data derived from live game state.

    local function await_clock(self, clock, id)
        local pending = self._pending_buff_clocks or {}
        pending[clock] = pending[clock] or {}
        pending[clock][id] = true
        self._pending_buff_clocks = pending
    end

    local function clear_pending(self, id)
        local pending = self._pending_buff_clocks
        if not pending then return end
        for clock, ids in pairs(pending) do
            ids[id] = nil
            if not next(ids) then pending[clock] = nil end
        end
        if not next(pending) then self._pending_buff_clocks = nil end
    end

    local function player_time()
        return KH.BuffPlayerTime and KH.BuffPlayerTime() or false
    end

    local function source_remaining(source, observed)
        if observed then source._observed = observed end
        if source._observed and source._end then
            source._left = source._end - source._observed
            return source._left
        end
    end

    local function longer(a, b)
        if a and (not b or a._left > b._left or
            (a._left == b._left and b.is_debuff and not a.is_debuff)) then return a end
        return b
    end

    -- Keep one candidate per clock. Offsets can change while the provider
    -- is silent: the longest game timer need not remain the longest overall.
    function KH:_refresh_source_target(buff_id, game_t, app_t, player_t, existing)
        clear_pending(self, buff_id)
        local sources = self._buff_sources and self._buff_sources[buff_id]
        if not sources or not next(sources) then
            self:remove_buff(buff_id)
            return
        end
        game_t = game_t or buff_game_time()
        if not game_t then
            await_clock(self, "game", buff_id)
            return
        end

        local persistent, debuff = false, true
        local game, app, player, first_game, first_app, first_player
        local live, excluded = 0, false
        for _, source in pairs(sources) do
            source._live = false
            local deadline, duration = source_deadline(source)
            local clock = source.clock
            if not deadline and not duration then
                source._live = true
                persistent = true
                if not source.is_debuff then debuff = false end
            else
                local observed = game_t
                if clock == "application" then
                    if app_t == nil then app_t = application_time() or false end
                    observed = app_t
                elseif clock == "player" then
                    if player_t == nil then player_t = player_time() end
                    observed = player_t
                elseif not clock then
                    if deadline and not source._legacy_game_end and app_t == nil then
                        app_t = application_time() or false
                    end
                    local estimated
                    deadline, estimated = legacy_deadline(source, deadline, duration, game_t, app_t)
                    if estimated then await_clock(self, "application", buff_id) end
                end
                -- An outage freezes a known readout; it cannot start a new one.
                source._end = deadline
                local left = source_remaining(source, observed)
                if deadline and not left then
                    await_clock(self, clock, buff_id)
                elseif left and left > 0 then
                    source._span = clock and duration or source._span or source._left
                    source._live = true
                    if clock == "application" then
                        app = longer(source, app)
                        first_app = math.min(first_app or deadline, deadline)
                    elseif clock == "player" then
                        player = longer(source, player)
                        first_player = math.min(first_player or deadline, deadline)
                    else
                        game = longer(source, game)
                        first_game = math.min(first_game or deadline, deadline)
                    end
                end
            end
            if source._live then live = live + 1 else excluded = true end
        end

        local winner = longer(game, longer(app, player))
        if not persistent and not winner then
            self:remove_buff(buff_id)
            return
        end
        -- A shorter contribution (e.g. Underdog basic) can expire while the
        -- merged card remains. Only reformat that target at the next boundary.
        if excluded then
            local visible = {}
            for key, source in pairs(sources) do
                if source._live then visible[key] = source end
            end
            sources = visible
        end
        local value_text, stack_text = format_buff_value(buff_id, sources)
        local timers
        if app or player or (game and live > 1) then
            timers = { game=game, application=app, player=player }
            if live > 1 then
                timers.first_game, timers.first_app, timers.first_player = first_game, first_app, first_player
            end
        end
        local left, span
        if not persistent then left, span, debuff = winner._left, winner._span, winner.is_debuff end
        -- These direct cards have fixed presentation. Keep their row identity on
        -- renewal, repricing and resync, but always use the freshly resolved timer.
        if not existing and (buff_id == "sicario_dodge" or buff_id == "sicario_dodge_debuff"
                or buff_id == "smoke_screen_grenade") and not self._debug_preview_active
                and self._buffs[buff_id] and self:is_buff_visible(buff_id) then
            existing = self._buffs[buff_id]
            existing.start_t = game_t
        end
        if existing then
            existing.value_text, existing.stack_text = value_text, stack_text
            existing.native_timers, existing.persistent = timers, persistent
            existing.t_end, existing.duration = left and game_t + left, span
            if existing.is_debuff ~= debuff then
                existing.is_debuff, existing.color = debuff, KH.ColorForBuff(buff_id, debuff)
            end
        else
            self:add_buff(buff_id, nil, left, nil, persistent, debuff, value_text, stack_text, game_t, span, timers)
        end
    end

    function KH:UpdateBuffTimers(t)
        local app_t, player_t
        local pending = self._pending_buff_clocks
        if pending then
            if pending.application then app_t = application_time() or false end
            if pending.player then player_t = player_time() end
            -- Detach ready queues before callbacks can re-arm another clock.
            local game, app, player = pending.game, app_t and pending.application, player_t and pending.player
            pending.game = nil
            if app then pending.application = nil end
            if player then pending.player = nil end
            if not next(pending) then self._pending_buff_clocks = nil end
            if game then for id in pairs(game) do self:_refresh_source_target(id, t, app_t, player_t) end end
            if app then for id in pairs(app) do self:_refresh_source_target(id, t, app_t, player_t) end end
            if player then for id in pairs(player) do
                if not app or not app[id] then self:_refresh_source_target(id, t, app_t, player_t) end
            end end
        end

        -- Reuse the normal purge traversal. Stable draws only compare deadlines.
        for id, b in pairs(self._buffs) do
            local timers = b.native_timers
            if timers then
                if timers.application and app_t == nil then app_t = application_time() or false end
                if timers.player and player_t == nil then player_t = player_time() end
                if (timers.first_game and t >= timers.first_game)
                        or (timers.first_app and app_t and app_t >= timers.first_app)
                        or (timers.first_player and player_t and player_t >= timers.first_player) then
                    self:_refresh_source_target(id, t, app_t, player_t, b)
                elseif not b.persistent then
                    local winner = timers.game
                    if winner then source_remaining(winner, t) end
                    if timers.application then
                        source_remaining(timers.application, app_t)
                        winner = longer(timers.application, winner)
                    end
                    if timers.player then
                        source_remaining(timers.player, player_t)
                        winner = longer(timers.player, winner)
                    end
                    b.t_end, b.duration = t + winner._left, winner._span
                    if b.is_debuff ~= winner.is_debuff then
                        b.is_debuff, b.color = winner.is_debuff, KH.ColorForBuff(id, winner.is_debuff)
                    end
                end
            end
            if b.t_end and b.t_end <= t then self._buffs[id] = nil end
        end
    end

    local EQUIPPED_SKILL_COUNTER_BUFFS = {}
    for buff_id, presentation in pairs(KYO_BUFF_PRESENTATION) do
        if presentation.persistent_counter then
            table.insert(EQUIPPED_SKILL_COUNTER_BUFFS, buff_id)
        end
    end
    table.sort(EQUIPPED_SKILL_COUNTER_BUFFS)

    local function equipped_skill_counter_text(definition)
        if not definition or not definition.skill_id or not definition.persistent_counter then
            return false, nil
        end

        local ok_step, skill_step = pcall(function()
            return managers.skilltree and managers.skilltree:skill_step(definition.skill_id)
        end)
        skill_step = ok_step and tonumber(skill_step) or nil
        if skill_step == nil then
            -- The status is not yet available: keep the previous entry
            -- instead of flashing the icon during loading.
            return nil, nil
        end
        if skill_step < 1 then
            return false, nil
        end

        if definition.persistent_counter == "local_minions" then
            local ok_count, count = pcall(function()
                return managers.player and managers.player:num_local_minions()
            end)
            count = ok_count and tonumber(count) or nil
            if count == nil then return nil, nil end

            local maximum_definition = definition.counter_max_upgrade or {}
            local minimum = tonumber(maximum_definition.minimum) or 0
            local ok_maximum, maximum = pcall(function()
                return managers.player and managers.player:upgrade_value(
                    maximum_definition.category,
                    maximum_definition.upgrade,
                    minimum
                )
            end)
            maximum = ok_maximum and tonumber(maximum) or minimum
            maximum = math.max(minimum, math.floor(maximum or minimum))
            return true, tostring(math.max(0, math.floor(count))) .. "/" .. tostring(maximum)
        end

        return false, nil
    end

    function KH:RefreshEquippedSkillCounters()
        if self._debug_preview_active then return end

        for _, buff_id in ipairs(EQUIPPED_SKILL_COUNTER_BUFFS) do
            local definition = KYO_BUFF_PRESENTATION[buff_id]
            local visible = self:is_buff_visible(buff_id)
            local equipped, value_text = equipped_skill_counter_text(definition)
            local existing = self._buffs[buff_id]

            if visible and equipped == true then
                if not existing then
                    self:add_buff(buff_id, nil, nil, nil, true, false, value_text)
                    existing = self._buffs[buff_id]
                end
                if existing then
                    -- The indicator represents equipped status, not a duration: an
                    -- active event should therefore not add a timer to it.
                    existing.value_text = value_text
                    existing.duration = nil
                    existing.t_end = nil
                    existing.native_timers = nil
                    existing.persistent = true
                    existing._equipped_skill_counter = true
                end
            elseif not visible or equipped == false then
                self:remove_buff(buff_id)
            end
        end
    end

    local function equipped_pocket_ecm_amount()
        local ok, amount = pcall(function()
            local session = managers.network and managers.network:session()
            local peer = session and session:local_peer()
            local peer_id = peer and peer:id()
            local player_manager = peer_id and managers.player
            if not player_manager then return nil end
            -- Les grenades synchronisées peuvent ne pas encore exister pour ce
            -- peer en tout début de partie : get_grenade_amount indexe alors
            -- synced_grenades[peer_id].amount sur nil et provoque une FATAL ERROR.
            -- On garde d'abord l'existence de l'entrée synchronisée.
            local synced = player_manager.get_synced_grenades
                and player_manager:get_synced_grenades(peer_id)
        if not (synced and synced.amount ~= nil and synced.grenade == C.POCKET_ECM_GRENADE_ID) then return nil end
            return player_manager:get_grenade_amount(peer_id)
        end)
        amount = ok and tonumber(amount) or nil
        return amount and math.max(0, math.floor(amount)) or nil
    end

    local function pocket_ecm_cooldown_remaining()
        local ok, remaining = pcall(function()
            local player_manager = managers and managers.player
            if not (player_manager and player_manager.get_timer_remaining) then return nil end
            return player_manager:get_timer_remaining("replenish_grenades")
        end)
        return ok and tonumber(remaining) or nil
    end

    function KH:RefreshHackerPocketECMStatus()
        if self._debug_preview_active then return end

        local deck_entry = KH.EquippedPerkDeckEntry(self)
    -- Copycat can equip the same ECM. The live loadout and peer registry
    -- must agree before borrowing the shared grenade cooldown.
    local grenade_ok, grenade_id = pcall(function()
        return managers.blackmarket and managers.blackmarket:equipped_grenade()
    end)
    local amount = grenade_ok and grenade_id == C.POCKET_ECM_GRENADE_ID and equipped_pocket_ecm_amount()
    if not amount then
            deck_entry.value_text = nil
            self:remove_buff(C.POCKET_ECM_COOLDOWN_ID)
            return
        end

    deck_entry.value_text = "x" .. tostring(amount)

        local remaining = pocket_ecm_cooldown_remaining()
        if not self:is_buff_visible(C.POCKET_ECM_COOLDOWN_ID)
                or not remaining or remaining <= 0 then
            self:remove_buff(C.POCKET_ECM_COOLDOWN_ID)
            return
        end

        local t = buff_game_time()
        if not t then return end
        local existing = self._buffs[C.POCKET_ECM_COOLDOWN_ID]
        if not existing then
            self:add_buff(C.POCKET_ECM_COOLDOWN_ID, nil, remaining, nil, false, true, nil, nil, t)
            return
        end

        -- A new recharge can start immediately after the previous one
        -- if there is still charge remaining. Reset the progression,
        -- but keep the fixed position of the cell.
        local previous_remaining = existing.t_end and math.max(0, existing.t_end - t) or 0
        if remaining > previous_remaining + 1 then
            existing.start_t = t
            existing.duration = remaining
        end
        existing.t_end = t + remaining
        existing.is_debuff = true
        existing.color = KH.ColorForBuff(C.POCKET_ECM_COOLDOWN_ID, true)
    end

    local STAT_CARD_BUFF_IDS = {
        "passive_health_regen",
        "damage_increase",
        "damage_reduction",
        "melee_damage_increase",
        "total_dodge_chance",
    }

    local STAT_CARD_VALUE_TEXT = {
        passive_health_regen = { formatter = passive_health_regen_text, neutral = "0.0%" },
        damage_increase = { formatter = damage_increase_text, neutral = "+5%" },
        damage_reduction = { formatter = damage_reduction_text, neutral = "-0%" },
        melee_damage_increase = { formatter = melee_damage_increase_text, neutral = "x1" },
        total_dodge_chance = { formatter = total_dodge_chance_text, neutral = "0%" },
    }

    local DODGE_ONLY = { "total_dodge_chance" }
    function KH:RefreshCalculatedBuffValues(dodge_only)
        if self._debug_preview_active then return end
        self._dodge_refresh_due = nil

        for _, buff_id in ipairs(dodge_only and DODGE_ONLY or STAT_CARD_BUFF_IDS) do
            if self:is_buff_visible(buff_id) then
                local presentation = STAT_CARD_VALUE_TEXT[buff_id]
                local value_text = presentation.formatter()
                if not value_text or value_text == presentation.neutral then
                    self:remove_buff(buff_id)
                else
                    local existing = self._buffs[buff_id]
                    if not existing then
                        self:add_buff(buff_id, nil, nil, nil, true, false, value_text)
                    else
                        existing.value_text = value_text
                        existing.persistent = true
                    end
                end
            else
                self:remove_buff(buff_id)
            end
        end
    end

    KH._buff_render_initialized = true
end
