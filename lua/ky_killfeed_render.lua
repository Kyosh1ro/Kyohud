-- lua/ky_killfeed_render.lua - Killfeed rendering subsystem
-- Extracted from core.lua to separate rendering logic from game state
-- Loaded after core.lua

if not kyohud then kyohud = Kyosh1roHUD or {} end
Kyosh1roHUD = kyohud
local KH = kyohud

if RequiredScript == "lib/managers/hudmanagerpd2"
        and not KH._killfeed_render_initialized then
KH._killfeed_render_initialized = true

local RENDER_CACHES = KH.RENDER_CACHES
local now = KH.now
local clamp = KH.clamp
local approximate_text_width = KH.approximate_text_width
local format_kill_score = KH.format_kill_score
local killfeed_size = KH.killfeed_size
local combo_label = KH.combo_label

-- ═══════════════════════════════════════════════════
-- Render-only constants grouped in C table
-- ═══════════════════════════════════════════════════

-- Helper functions (faithfully moved from core.lua)
local function chevron_triangles(w, h, direction)
    if direction > 0 then
        return {
            Vector3(0, 0, 0),
            Vector3(0, h, 0),
            Vector3(w, h * 0.5, 0),
        }
    end
    return {
        Vector3(w, 0, 0),
        Vector3(w, h, 0),
        Vector3(0, h * 0.5, 0),
    }
end

local function inset_chevron_triangles(w, h, direction, inset)
    if direction > 0 then
        return {
            Vector3(inset, inset, 0),
            Vector3(inset, h - inset, 0),
            Vector3(w - inset, h * 0.5, 0),
        }
    end
    return {
        Vector3(w - inset, inset, 0),
        Vector3(w - inset, h - inset, 0),
        Vector3(inset, h * 0.5, 0),
    }
end

local C = {
    KILL_SCROLL_TIME = 0.2,
    KILL_SLIDE_X = 18,
    BANNER_INTRO_GROWTH = 0.06,
    MEDAL_INTRO_GROWTH = 0.05,
    KILLFEED_FRAME_CLEARANCE = 1.5,
    -- Special chevron geometry
    SPECIAL_CHEVRON_SLOTS = 3,
    SPECIAL_CHEVRON_W = 7,
    SPECIAL_CHEVRON_H = 12,
    SPECIAL_CHEVRON_GAP = 3,
    SPECIAL_CHEVRON_MARGIN = 16,
    -- Multikill chevron geometry
    MULTIKILL_CHEVRON_SLOTS = 5,
    MULTIKILL_CHEVRON_W = 6,
    MULTIKILL_CHEVRON_H = 12,
    MULTIKILL_CHEVRON_GAP = 2,
    BANNER_CHEVRON_TEXT_GAP = 5,
    -- Multikill chevron rendering
    MULTIKILL_CHEVRON_GLOW_DX = 1,
    MULTIKILL_CHEVRON_HOLE_INSET = 1,
    MULTIKILL_CHEVRON_OUTLINE_ALPHA = 0.26,
    MULTIKILL_CHEVRON_HOLE_ALPHA = 0.7,
    MULTIKILL_CHEVRON_GLOW_ALPHA = 0.18,
    -- Tables for chevron shapes and text glow
    MULTIKILL_CHEVRON_SHAPES = {},
    TEXT_GLOW_OFFSETS = {
        { -1, 0 }, { 1, 0 }, { 0, -1 }, { 0, 1 },
    },
}
C.SPECIAL_CHEVRON_GROUP_W = C.SPECIAL_CHEVRON_SLOTS * C.SPECIAL_CHEVRON_W
    + (C.SPECIAL_CHEVRON_SLOTS - 1) * C.SPECIAL_CHEVRON_GAP
C.MULTIKILL_CHEVRON_GROUP_W = C.MULTIKILL_CHEVRON_SLOTS * C.MULTIKILL_CHEVRON_W
    + (C.MULTIKILL_CHEVRON_SLOTS - 1) * C.MULTIKILL_CHEVRON_GAP
C.MULTIKILL_CHEVRON_MARGIN = C.SPECIAL_CHEVRON_MARGIN
    + C.SPECIAL_CHEVRON_GROUP_W
    - C.MULTIKILL_CHEVRON_GROUP_W
C.MULTIKILL_CHEVRON_GLOW_W = C.MULTIKILL_CHEVRON_W + 2
C.MULTIKILL_CHEVRON_GLOW_H = C.MULTIKILL_CHEVRON_H + 2

-- Initialize MULTIKILL_CHEVRON_SHAPES using the helpers
for _, direction in ipairs({ 1, -1 }) do
    C.MULTIKILL_CHEVRON_SHAPES[direction] = {
        fill = chevron_triangles(C.MULTIKILL_CHEVRON_W, C.MULTIKILL_CHEVRON_H, direction),
        glow = chevron_triangles(C.MULTIKILL_CHEVRON_GLOW_W, C.MULTIKILL_CHEVRON_GLOW_H, direction),
        hole = inset_chevron_triangles(
            C.MULTIKILL_CHEVRON_W,
            C.MULTIKILL_CHEVRON_H,
            direction,
            C.MULTIKILL_CHEVRON_HOLE_INSET
        ),
    }
end

-- ═══════════════════════════════════════════════════
-- Helper functions (moved from core.lua)
-- ═══════════════════════════════════════════════════

-- Measure killfeed entries (moved from core.lua lines 264-302)
local function measure_killfeed_entries(panel, kills, first_kill, count, font, font_size, stealth_label)
    local measurer = nil

    local function measure(text)
        if not measurer then
            measurer = panel:text({
                name = "ky_killfeed_text_measurer",
                text = "",
                font = font,
                font_size = font_size,
                visible = false,
                wrap = false,
                word_wrap = false,
            })
        end

        measurer:set_text(tostring(text or ""))
        local ok, _, _, text_w = pcall(function()
            return measurer:text_rect()
        end)
        if ok and type(text_w) == "number" and text_w > 0 then
            return text_w
        end
        return approximate_text_width(text, font_size)
    end

    for slot = 1, count do
        local kill = kills[first_kill + slot - 1]
        if kill then
            local base_name = kill.display_text or kill.name
            local label = kill.stealth and not kill.special_kind and not kill.action and stealth_label or nil
            if kill._display_base_name ~= base_name or kill._display_stealth_label ~= label then
                kill._display_base_name = base_name
                kill._display_stealth_label = label
                kill._full_display_text = label and (label .. " " .. base_name) or base_name
                kill._measure_font_size = nil
            end
            if kill._measure_font_size ~= font_size then
                kill._measured_name_w = measure(kill._full_display_text)
                kill._measured_score_w = kill.score_text and measure(kill.score_text) or 0
                kill._measure_font_size = font_size
            end
        end
    end

    if measurer and alive(measurer) then
        panel:remove(measurer)
    end
end

-- Combo color (moved from core.lua lines 760-762)
local function combo_color(count)
    return RENDER_CACHES.combo_colors[math.min(math.max(count, 2), 5)]
end

-- Special enemy color (moved from core.lua lines 827-830, adapted to use KH)
local function special_enemy_color(kind)
    local definition = KH.SPECIAL_ENEMY_DEFINITIONS and KH.SPECIAL_ENEMY_DEFINITIONS[kind] or nil
    return definition and definition.color or KH.HUD_ACCENT_COLOR
end

-- Multikill chevron fill (moved from core.lua lines 917-919)
local function multikill_chevron_fill(count)
    return clamp((tonumber(count) or 2) - 1, 1, C.MULTIKILL_CHEVRON_SLOTS)
end

-- Draw multikill chevrons (moved from core.lua lines 924-987)
local function draw_multikill_chevrons(panel, x, y, direction, color, alpha, layer, filled)
    local shapes = C.MULTIKILL_CHEVRON_SHAPES[direction > 0 and 1 or -1]
    local start_x = math.floor(x + 0.5)
    local center_y = math.floor(y + 0.5)
    local top = center_y - C.MULTIKILL_CHEVRON_H * 0.5
    local glow_top = center_y - C.MULTIKILL_CHEVRON_GLOW_H * 0.5

    for slot = 1, C.MULTIKILL_CHEVRON_SLOTS do
        local arrow_x = start_x + (slot - 1) * (C.MULTIKILL_CHEVRON_W + C.MULTIKILL_CHEVRON_GAP)
        local rank = direction > 0 and (C.MULTIKILL_CHEVRON_SLOTS - slot + 1) or slot

        if rank <= filled then
            local prominence = 1 - (rank - 1) / (C.MULTIKILL_CHEVRON_SLOTS - 1)
            local slot_alpha = alpha * (0.72 + 0.28 * prominence)

            panel:polygon({
                x = arrow_x - C.MULTIKILL_CHEVRON_GLOW_DX,
                y = glow_top,
                w = C.MULTIKILL_CHEVRON_GLOW_W,
                h = C.MULTIKILL_CHEVRON_GLOW_H,
                triangles = shapes.glow,
                color = color,
                alpha = slot_alpha * C.MULTIKILL_CHEVRON_GLOW_ALPHA,
                layer = layer,
            })
            panel:polygon({
                x = arrow_x,
                y = top,
                w = C.MULTIKILL_CHEVRON_W,
                h = C.MULTIKILL_CHEVRON_H,
                triangles = shapes.fill,
                color = color,
                alpha = slot_alpha,
                layer = layer + 1,
            })
        else
            panel:polygon({
                x = arrow_x,
                y = top,
                w = C.MULTIKILL_CHEVRON_W,
                h = C.MULTIKILL_CHEVRON_H,
                triangles = shapes.fill,
                color = color,
                alpha = alpha * C.MULTIKILL_CHEVRON_OUTLINE_ALPHA,
                layer = layer,
            })
            panel:polygon({
                x = arrow_x,
                y = top,
                w = C.MULTIKILL_CHEVRON_W,
                h = C.MULTIKILL_CHEVRON_H,
                triangles = shapes.hole,
                color = Color.black,
                alpha = alpha * C.MULTIKILL_CHEVRON_HOLE_ALPHA,
                layer = layer + 1,
            })
        end
    end
end

-- Draw chevrons (moved from core.lua lines 991-1042)
-- Restored parent semantics: count is constant, cache indexed by size_key then dir_key
local function draw_chevrons(panel, x, y, direction, color, alpha, layer, style)
    local count = C.SPECIAL_CHEVRON_SLOTS
    local arrow_w = style and style.arrow_w or C.SPECIAL_CHEVRON_W
    local arrow_h = style and style.arrow_h or C.SPECIAL_CHEVRON_H
    local gap = style and style.gap or C.SPECIAL_CHEVRON_GAP
    local dir_key = direction > 0 and 1 or -1
    local size_key = arrow_w .. ":" .. arrow_h
    local bucket = RENDER_CACHES.chevrons[size_key]
    if not bucket then
        bucket = {}
        RENDER_CACHES.chevrons[size_key] = bucket
    end
    local triangles = bucket[dir_key]
    if not triangles then
        if direction > 0 then
            triangles = {
                Vector3(0, 0, 0),
                Vector3(0, arrow_h, 0),
                Vector3(arrow_w, arrow_h * 0.5, 0),
            }
        else
            triangles = {
                Vector3(arrow_w, 0, 0),
                Vector3(arrow_w, arrow_h, 0),
                Vector3(0, arrow_h * 0.5, 0),
            }
        end
        bucket[dir_key] = triangles
    end

    for i = 0, count - 1 do
        local arrow_x = x + i * (arrow_w + gap)

        local prominence
        if direction > 0 then
            prominence = i / (count - 1)
        else
            prominence = (count - 1 - i) / (count - 1)
        end

        panel:polygon({
            x = arrow_x,
            y = y - arrow_h * 0.5,
            w = arrow_w,
            h = arrow_h,
            triangles = triangles,
            color = color,
            alpha = alpha * (0.55 + 0.45 * prominence),
            layer = layer,
        })
    end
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

-- Draw killfeed card frame (moved from core.lua lines 1065-1123)
local function draw_killfeed_card_frame(panel, x, y, w, h, color, alpha, layer)
    local bg_key = math.floor(alpha * 100 + 0.5)
    local bg_gradient = RENDER_CACHES.killfeed_bg[bg_key]
    if not bg_gradient then
        bg_gradient = {
            0, Color.black:with_alpha(alpha * 0.68),
            0.72, Color.black:with_alpha(alpha * 0.42),
            1, Color.black:with_alpha(alpha * 0.05),
        }
        RENDER_CACHES.killfeed_bg[bg_key] = bg_gradient
    end

    panel:gradient({
        x = x,
        y = y + 1,
        w = w,
        h = h - 2,
        orientation = "horizontal",
        gradient_points = bg_gradient,
        layer = layer,
    })

    local top_edge_gradient = color_alpha_get(RENDER_CACHES.killfeed_top_edge, color, bg_key)
    if not top_edge_gradient then
        top_edge_gradient = {
            0, color:with_alpha(alpha * 0.9),
            0.5, color:with_alpha(alpha * 0.5),
            1, color:with_alpha(alpha * 0.9),
        }
        color_alpha_set(RENDER_CACHES.killfeed_top_edge, color, bg_key, top_edge_gradient)
    end

    panel:gradient({
        x = x + 2,
        y = y + 1,
        w = w - 4,
        h = 1,
        orientation = "horizontal",
        gradient_points = top_edge_gradient,
        layer = layer + 1,
    })

    panel:rect({
        x = x, y = y + 2, w = 2, h = h - 4,
        color = color, alpha = alpha * 0.9, layer = layer + 1,
    })
    panel:rect({
        x = x + 2, y = y + h - 2, w = w - 4, h = 1,
        color = color, alpha = alpha * 0.5, layer = layer + 1,
    })
    panel:rect({
        x = x + w - 2, y = y + 2, w = 2, h = h - 4,
        color = color, alpha = alpha * 0.9, layer = layer + 1,
    })
end

-- Draw glowing text (moved from core.lua lines 1129-1174)
local function draw_glowing_text(panel, label, font, font_size, color, x, y, w, h, alpha, layer)
    panel:text({
        text = label,
        font = font,
        font_size = font_size,
        color = Color.black,
        align = "center",
        vertical = "center",
        x = x + 1,
        y = y + 1,
        w = w,
        h = h,
        layer = layer,
        alpha = alpha * 0.9,
    })
    for _, offset in ipairs(C.TEXT_GLOW_OFFSETS) do
        panel:text({
            text = label,
            font = font,
            font_size = font_size,
            color = color,
            align = "center",
            vertical = "center",
            x = x + offset[1],
            y = y + offset[2],
            w = w,
            h = h,
            layer = layer,
            alpha = alpha * 0.16,
        })
    end
    panel:text({
        text = label,
        font = font,
        font_size = font_size,
        color = color,
        align = "center",
        vertical = "center",
        x = x,
        y = y,
        w = w,
        h = h,
        layer = layer + 1,
        alpha = alpha,
    })
end

-- ═══════════════════════════════════════════════════
-- Main render function (moved from core.lua lines 2566-3038)
-- ═══════════════════════════════════════════════════

-- The desktop dial and our combat panel are siblings in the player saferect.
-- Reserve its live bounds; never stop the native fade or write to the dial.
local function top_clear_of_suspicion(owner, panel, view_h, x, top, w, h, banner_w)
    local parent, dial = owner._hud_panel, owner._suspicion_panel
    if not alive(parent) or not alive(dial) or not alive(panel) then return end
    if panel:parent() ~= parent or dial:parent() ~= parent then return end
    if not dial:visible() or not (dial:alpha() > 0) then return end

    local dx, dy = dial:x() - panel:x(), dial:y() - panel:y()
    local dw, dh = dial:w(), dial:h()
    if not (dx > -math.huge and dx < math.huge and dy > -math.huge and dy < math.huge
        and dw > 0 and dw < math.huge and dh > 0 and dh < math.huge) then return end

    -- Include the corner brackets and the banner's 6% entrance scale.
    local pad_x, pad_y = KH.BANNER_FRAME_EXTENSION + banner_w * 0.03, 8
    if x + w + pad_x <= dx or dx + dw <= x - pad_x then return end
    local upper, lower = dy - pad_y, dy + dh + pad_y
    if top + h > upper and top < lower then
        if lower + h <= view_h - 16 then return lower, upper, lower end
        if upper - h >= 8 then return upper - h, upper, lower end
    end
    return nil, upper, lower
end

-- Stock challenge/achievement notices have their own fullscreen workspace. The
-- queue includes the visible item and starts its successor *inside* close().
local popup, popup_hud, popup_shifted
local function layout_stamp()
    local rt = KH.hud and KH.hud.runtime
    local probe = rt and rt._residual_probe
    if probe and probe.active and not probe.done and type(rt._residual_stamp) == "function"
        and type(rt._residual_record) == "function" then return rt, rt:_residual_stamp() end
end

local function request_feed_layout(include_total)
    if KH.settings and KH.settings.enable_killfeed and (KH._special_kill_banner or KH._medal_card
        or (KH._kill_combo and (KH._kill_combo.count or 0) >= 2) or (KH._kills and #KH._kills > 0)
        or (include_total and KH._heist_score_recorded and KH.settings.show_total_score ~= false)) then
        -- Use the next HUD update, even if it would otherwise be throttled. Never
        -- run a combat redraw (or any gameplay callback) from the native animation.
        KH._update_acc = math.max(KH._update_acc or 0, 0.05)
    end
end

local notice = HudChallengeNotification
if notice and type(notice.init) == "function" and type(notice.close) == "function"
    and type(notice.default_queue) == "table" and Hooks then
    Hooks:PostHook(notice, "init", "KH_ChallengePopupOpen", function(owner)
        if _G.IS_VR or not owner._ws or owner._queue ~= notice.default_queue or not (managers and managers.hud) then return end
        local rt, start = layout_stamp()
        popup, popup_hud, popup_shifted = owner, managers.hud, false
        request_feed_layout()
        if start then rt:_residual_record("challenge_popup_event", start) end
    end)
    Hooks:PostHook(notice, "close", "KH_ChallengePopupClose", function(owner)
        if popup ~= owner then return end -- a successor may already own the reservation
        local rt, start = layout_stamp()
        if popup_shifted and managers and managers.hud == popup_hud then request_feed_layout() end
        popup, popup_hud, popup_shifted = nil, nil, nil
        if start then rt:_residual_record("challenge_popup_event", start) end
    end)
    if HUDManager and HUDManager.destroy then
        Hooks:PreHook(HUDManager, "destroy", "KH_ChallengePopupClear", function(hud)
            if hud == popup_hud then popup, popup_hud, popup_shifted = nil, nil, nil end
        end)
    end
end

local function finite_coord(v)
    return type(v) == "number" and v > -math.huge and v < math.huge
end

local function project_screen_box(hud, parent, origin, source, x, y, w, h, require_screen)
    local gd = managers.gui_data
    if not gd or not alive(parent) then return end
    local dest = hud:workspace("saferect")
    if not alive(dest) or parent:parent() ~= dest:panel() then
        dest = hud:workspace("workspace") -- core.lua's fullscreen player fallback
        if not alive(dest) or parent:parent() ~= dest:panel() then return end
    end
    if source:gui() ~= dest:gui() then return end
    local cfg = gd._workspace_configuration
    local from, to = cfg and cfg[source:key()], cfg and cfg[dest:key()]
    if not from or not to or to.workspace_object ~= "screen" then return end
    if from.workspace_object ~= "screen" and (require_screen or from.workspace_object or (gd._workspace_objects and gd._workspace_objects.default)) then return end
    local l, t = gd:convert_pos_float(source, dest, x, y)
    local r, b = gd:convert_pos_float(source, dest, x + w, y + h)
    local px, py = origin:world_position()
    if finite_coord(l) and finite_coord(t) and finite_coord(r) and finite_coord(b)
        and r > l and b > t and finite_coord(px) and finite_coord(py) then
        return l - px, t - py, r - px, b - py
    end
end

local function popup_bounds_in_feed(panel)
    local source, box = popup._ws, popup._panel
    if not alive(source) or not alive(box) or not alive(panel) then return end
    local root = source:panel()
    if not alive(root) or box:parent() ~= root or not box:visible() or not (box:alpha() > 0)
        or not root:visible() or not (root:alpha() > 0) then return end
    local x, y = box:world_position()
    return project_screen_box(popup_hud, panel:parent(), panel, source, x, y, box:w(), box:h())
end

-- Observe the stock desktop presenter. The native workspace, font, pages,
-- visibility and animation clock are never changed. Coalesce its notifications
-- until the next HUD update, after both native resolution callbacks have run.
do
    local module = CoreSubtitlePresenter
    if not module and not _G.IS_VR and core and type(core._name_to_module) == "function" then
        -- Resolve the registered class without importing another name into _G.
        local ok, result = pcall(core._name_to_module, core, "CoreSubtitlePresenter")
        if ok then module = result end
    end
    local overlay = module and module.OverlayPresenter
    local owner
    local region = {}

    -- min_y/max_y constrain painted bounds, not empty slots in the canvas.
    function region:place(x, y, w, h, min_y, max_y, below_first)
        local rt, start = layout_stamp()
        local l, t, r, b = self.l, self.t, self.r, self.b
        if x + w > l and x < r and y + h > t and y < b and (not self.advance
            or (y < b - self.advance and x + w > l + self.inset1 and x < r - self.inset1)
            or (y + h > t + self.advance and x + w > l + self.inset2 and x < r - self.inset2)) then
            local below, above = b + 3, t - 3 - h
            if below_first and below + h <= max_y and below >= min_y then y = below
            elseif above >= min_y and above + h <= max_y then y = above
            elseif below + h <= max_y and below >= min_y then y = below end
        end
        if start then rt:_residual_record("subtitle_place", start) end
        return y
    end

    local function line_width(label, first, last)
        local x1, _, w1 = label:character_rect(first)
        local x2, _, w2 = label:character_rect(last)
        if finite_coord(x1) and finite_coord(x2) and finite_coord(w1) and finite_coord(w2) then
            return math.max(x1 + w1, x2 + w2) - math.min(x1, x2)
        end
    end

    -- Narrow the envelope only for two centered lines with verified breaks and
    -- extents. A different wrap or unreadable metrics keep the full text_rect.
    local function line_insets(label, text, w, h, scale)
        local newline = text:find("\n", 1, true)
        -- Only infer widths from logical endpoints for simple Latin text.
        -- UTF-8 lead bytes >= 0xCC include combining marks, bidi scripts and
        -- directional controls: reserve the measured page rather than guess.
        if not newline or text:find("[\204-\255]") then return end
        local breaks = label:line_breaks()
        if #breaks ~= 2 or breaks[1] ~= 0 then return end
        local mid, n = breaks[2], utf8.len(text)
        if mid ~= utf8.len(text:sub(1, newline)) or mid < 2 or mid >= n then return end
        local a, b = line_width(label, 0, mid - 2), line_width(label, mid, n - 1)
        local advance = label:line_height()
        if not a or not b or a <= 0 or b <= 0 or math.abs(math.max(a, b) - w) > 1
            or not finite_coord(advance) or advance <= 0 or advance >= h then return end
        return math.max(0, (w - a) * .5 - 1) * scale, math.max(0, (w - b) * .5 - 1) * scale, advance * scale
    end

    local function read_region(hud)
        local sm = managers.subtitle
        local p = type(sm) == "table" and rawget(sm, "__presenter")
        if getmetatable(p) ~= overlay or _G.IS_VR then return end
        local source, box = p.__ws, p.__subtitle_panel
        if not alive(source) or not source:visible() or not alive(box) then return end
        local root = source:panel()
        if not alive(root) or box:parent() ~= root or not root:visible() or not (root:alpha() > 0)
            or not box:visible() or not (box:alpha() > 0) then return end
        local label = box:child("label")
        if not alive(label) or label:parent() ~= box or not label:visible() or not (label:alpha() > 0)
            or label:align() ~= "center" or label:vertical() ~= "bottom" then return end
        local text = label:text()
        if type(text) ~= "string" or text == "" then return end
        local _, _, w, h = label:text_rect()
        if not finite_coord(w) or not finite_coord(h) or w <= 0 or h <= 0 then return end
        -- Anchor to the stock component. Our zero-origin combat canvas can be
        -- destroyed and recreated between two pages without a native event.
        local script = hud:script(PlayerBase.PLAYER_INFO_HUD_PD2)
        if not (script and alive(script.panel)) then script = hud:script(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2) end
        local parent = script and script.panel
        local x, y = label:world_position()
        local l, t, r, b = project_screen_box(hud, parent, parent, source, x + (label:w() - w) * .5, y + label:h() - h, w, h, true)
        if not l then return end
        local ok, inset1, inset2, advance = pcall(line_insets, label, text, w, h, (r - l) / w)
        if not ok then inset1 = nil end
        return l, t, r, b, parent, inset1, inset2, advance
    end

    local function refresh(hud)
        if hud ~= owner or managers.hud ~= owner then return end
        KH._pending_subtitle_layout = nil
        local rt, start = layout_stamp()
        local ok, l, t, r, b, parent, inset1, inset2, advance = pcall(read_region, hud)
        if not ok then l = nil end
        if (l and (KH._subtitle_bounds ~= region or region.parent ~= parent or region.l ~= l or region.t ~= t
                or region.r ~= r or region.b ~= b or region.inset1 ~= inset1 or region.inset2 ~= inset2
                or region.advance ~= advance)) or (not l and KH._subtitle_bounds) then
            region.parent, region.inset1, region.inset2, region.advance = parent, inset1, inset2, advance
            region.l, region.t, region.r, region.b = l, t, r, b
            KH._subtitle_bounds = l and region or nil
            local player = KH.hud and KH.hud.player
            if player and player.sync_subtitle_condition then player:sync_subtitle_condition(true) end
            request_feed_layout(true)
        end
        if start then rt:_residual_record("subtitle_layout", start) end
    end

    if not _G.IS_VR and overlay and Hooks and HUDManager and HUDManager.init_finalize and HUDManager.update
        and type(overlay.show_text) == "function" and type(overlay._on_resolution_changed) == "function" then
        local function changed(p)
            local sm = managers and managers.subtitle
            if not owner or type(sm) ~= "table" or managers.hud ~= owner or rawget(sm, "__presenter") ~= p
                or getmetatable(p) ~= overlay then return end
            local rt, start = layout_stamp()
            KH._pending_subtitle_layout = refresh
            if start then rt:_residual_record("subtitle_event", start) end
        end
        for _, name in ipairs({"show_text", "show", "hide", "_on_resolution_changed", "destroy"}) do
            if type(overlay[name]) == "function" then Hooks:PostHook(overlay, name, "KH_Subtitle_" .. name, changed) end
        end
        Hooks:PostHook(HUDManager, "init_finalize", "KH_SubtitleStart", function(hud)
            owner, KH._pending_subtitle_layout = hud, refresh
        end)
        if HUDManager.destroy then Hooks:PreHook(HUDManager, "destroy", "KH_SubtitleStop", function(hud)
            if owner == hud then owner, KH._pending_subtitle_layout, KH._subtitle_bounds, region.parent = nil, nil, nil, nil end
        end) end
    end
end

function KH:render_killfeed(panel, w, h, size, alpha, radius)
    local s = self.settings
    local t = now()

    -- Killfeed rendering (moved from core.lua lines 2566-3038)
    local combo = self._kill_combo
    local special_banner = self._special_kill_banner
    local medal_card = self._medal_card

    local combo_active = combo and combo.count and combo.count >= 2 and combo.last_t
    local special_banner_active = special_banner ~= nil
    local banner_active = special_banner_active or combo_active
    local medal_card_active = medal_card ~= nil
    if s.enable_killfeed and (#self._kills > 0 or banner_active or medal_card_active) then
        local killfeed_limit = killfeed_size(s)
        local visible_count = math.min(#self._kills, killfeed_limit)
        if visible_count > 0 and self.team_tab_hides_cards and self:team_tab_hides_cards() then
            if not banner_active and not medal_card_active then return end
            visible_count = 0 -- Only the card row and its subtotal belong to the Tab handoff.
        end
        local item_h = clamp(size * 0.72 + 6, 28, 42)
        local item_gap = clamp(size * 0.3, 8, 14)
        local kill_font = tweak_data.menu.pd2_small_font or "fonts/font_small_mf"
        local kill_font_size = clamp(size * 0.42, 13, 18)
        local text_padding = clamp(size * 0.34, 10, 16)
        local text_gap = clamp(size * 0.14, 4, 7)
        local headshot_icon_size = clamp(item_h * 0.52, 15, 20)
        local headshot_icon_gap = clamp(size * 0.1, 3, 5)
        local score_total_text = visible_count > 0
            and self._killfeed_score_has_value
            and format_kill_score(self._killfeed_score_total)
        local score_font_size = kill_font_size
        local score_w = score_total_text
            and math.max(
                item_h,
                math.ceil(
                    approximate_text_width(score_total_text, score_font_size)
                        + text_padding * 2
                )
            )
            or 0
        local score_gap = score_total_text and item_gap or 0
        local available_w = math.max(1, w - 16 - score_w - score_gap)
        local first_kill = #self._kills - visible_count + 1
        local banner_w = math.min(clamp(size * 7.5, 220, 320), math.max(1, w - 16))
        local base_banner_w = banner_w
        if special_banner_active and special_banner.multikill_style then
            local reserved = C.MULTIKILL_CHEVRON_MARGIN + C.MULTIKILL_CHEVRON_GROUP_W
                + C.BANNER_CHEVRON_TEXT_GAP
            local label_w = approximate_text_width(special_banner.label, clamp(size * 0.65, 17, 27))
            banner_w = math.min(math.max(1, w - 16), math.max(banner_w, label_w + reserved * 2 + 12))
        end

        local stealth_label = KH.localized_text
            and KH.localized_text("ky_hud_stealth_kill_label", "STEALTH")
            or "STEALTH"

        measure_killfeed_entries(
            panel,
            self._kills,
            first_kill,
            visible_count,
            kill_font,
            kill_font_size,
            stealth_label
        )

        local item_widths = {}
        local desired_row_w = 0
        for slot = 1, visible_count do
            local kill = self._kills[first_kill + slot - 1]
            local name_w = kill._measured_name_w
                or approximate_text_width(kill._full_display_text or kill.display_text or kill.name, kill_font_size)
            local score_w = kill.score_text
                and (kill._measured_score_w or approximate_text_width(kill.score_text, kill_font_size))
                or 0
            local content_gap = kill.score_text and text_gap or 0
            local leading_icon = kill.sentry_icon
                or kill.throw_icon
                or kill.action_icon
                or (kill.headshot and kill.headshot_icon)
            local icon_reserved = leading_icon
                and (headshot_icon_size + headshot_icon_gap)
                or 0
            local item_w = math.ceil(
                icon_reserved + name_w + score_w + content_gap + text_padding * 2
            )
            item_w = math.max(item_h, item_w)
            item_widths[slot] = item_w
            desired_row_w = desired_row_w + item_w
        end

        if visible_count > 1 then
            item_gap = math.min(
                item_gap,
                math.max(0, (available_w - desired_row_w) / (visible_count - 1))
            )
        end

        local item_budget = math.max(1, available_w - item_gap * math.max(0, visible_count - 1))
        if desired_row_w > item_budget and desired_row_w > 0 then
            local scale = item_budget / desired_row_w
            desired_row_w = 0
            for slot = 1, visible_count do
                item_widths[slot] = math.max(1, item_widths[slot] * scale)
                desired_row_w = desired_row_w + item_widths[slot]
            end
        end

        local feed_row_w = visible_count > 0
            and desired_row_w + item_gap * (visible_count - 1)
            or 0
        local item_offsets = {}
        local next_offset = 0
        for slot = 1, visible_count do
            item_offsets[slot] = next_offset
            next_offset = next_offset + item_widths[slot] + item_gap
        end
        local banner_h = math.max(38, size + 8)
        local banner_feed_gap = KH.BANNER_FRAME_EXTENSION
            + C.KILLFEED_FRAME_CLEARANCE
        local medal_h = medal_card_active and clamp(item_h + 6, 34, 46) or 0
        local medal_top_gap = medal_card_active and KH.MEDAL_TOP_GAP or 0
        local medal_feed_gap = (medal_card_active and visible_count > 0)
            and KH.MEDAL_ROW_GAP
            or 0
        local block_h = banner_h + banner_feed_gap + medal_top_gap
            + medal_h + medal_feed_gap
            + (visible_count > 0 and item_h or 0)
        local preferred_top = h * 0.5 + clamp(radius * 0.55, 70, 160)
        local block_top = math.max(8, math.min(preferred_top, h - block_h - 16))
        local feed_color = KH.HUD_ACCENT_COLOR
        local card_row_w = score_w + score_gap + feed_row_w
        local block_w = math.max(banner_w, card_row_w)
        local block_x = clamp(w * 0.5 - block_w * 0.5, 8, math.max(8, w - 8 - block_w))
        local block_center = block_x + block_w * 0.5
        local hud = banner_active and not _G.IS_VR and managers and managers.hud
        local suspicion = hud and hud._hud_suspicion
        local eye_active = type(suspicion) == "table" and rawget(suspicion, "_eye_animation")
        local eye_top, eye_bottom
        if eye_active then
            local rt = KH.hud and KH.hud.runtime
            local probe = rt and rt._residual_probe
            local start = probe and probe.active and not probe.done
                and type(rt._residual_stamp) == "function" and type(rt._residual_record) == "function"
                and rt:_residual_stamp()
            local ok, top, upper, lower = pcall(top_clear_of_suspicion, suspicion, panel, h, block_x, block_top, block_w, block_h, banner_w)
            if start then rt:_residual_record("suspicion_banner_layout", start) end
            if ok then block_top, eye_top, eye_bottom = top or block_top, upper, lower end
        end
        local has_popup = popup and not _G.IS_VR and managers and popup_hud == managers.hud
        local subtitle = KH._subtitle_bounds
        if subtitle and subtitle.parent ~= panel:parent() then subtitle = nil end
        if has_popup or subtitle then
            -- Reserve only rows we draw, including their entrance animations.
            local frame_half = math.max(banner_active and banner_w * (1 + C.BANNER_INTRO_GROWTH) * 0.5 + KH.BANNER_FRAME_EXTENSION or 0,
                medal_card_active and base_banner_w * (1 + C.MEDAL_INTRO_GROWTH) * 0.5 or 0)
            local left = block_center - math.max(frame_half, card_row_w * 0.5)
            local right = block_center + math.max(frame_half, visible_count > 0 and card_row_w * 0.5 + C.KILL_SLIDE_X or 0)
            local banner_pad = KH.BANNER_FRAME_EXTENSION + banner_h * C.BANNER_INTRO_GROWTH * 0.5
            local medal_pad = medal_card_active and 1 + medal_h * C.MEDAL_INTRO_GROWTH * 0.5 or 0
            local first = banner_active and -banner_pad or banner_h + banner_feed_gap + medal_top_gap - medal_pad
            local last = visible_count > 0 and block_h or (medal_card_active and block_h + medal_pad or banner_h + banner_pad)
            local ceiling, floor = 8, h - 8
            if has_popup then
                local rt, start = layout_stamp()
                local ok, l, top, r, bottom = pcall(popup_bounds_in_feed, panel)
                popup_shifted = false
                if ok and l and left < r and right > l then
                    if block_top + first < bottom and block_top + last > top then
                        local below, above = bottom + 4 - first, top - 4 - last
                        if below + last <= floor then block_top, popup_shifted = below, true
                        elseif above + first >= ceiling and not eye_active then block_top, popup_shifted = above, true end
                    end
                    if block_top + first >= bottom then ceiling = math.max(ceiling, bottom + 4)
                    elseif block_top + last <= top then floor = math.min(floor, top - 4) end
                end
                if start then rt:_residual_record("challenge_popup_layout", start) end
            end
            if subtitle then
                if eye_bottom and block_top + first >= eye_bottom then ceiling = math.max(ceiling, eye_bottom)
                elseif eye_top and block_top + last <= eye_top then floor = math.min(floor, eye_top) end
                block_top = subtitle:place(left, block_top + first, right - left, last - first, ceiling, floor, true) - first
            end
        end
        local medal_y = block_top + banner_h + banner_feed_gap + medal_top_gap
        local feed_y = medal_y + medal_h + medal_feed_gap
        local card_row_x = block_center - card_row_w * 0.5

        if score_total_text then
            local newest = self._kills[#self._kills]
            local score_intro = newest and newest.start_t
                and clamp((t - newest.start_t) / C.KILL_SCROLL_TIME, 0, 1)
                or 1
            local score_color = (self._killfeed_score_total or 0) < 0
                and KH.KILLFEED_SCORE_PENALTY_COLOR
                or KH.KILLFEED_SCORE_COLOR
            local score_alpha = alpha * score_intro
            draw_killfeed_card_frame(
                panel,
                card_row_x,
                feed_y,
                score_w,
                item_h,
                score_color,
                score_alpha,
                101
            )
            panel:text({
                text = score_total_text,
                font = kill_font,
                font_size = score_font_size,
                color = score_color,
                align = "center",
                vertical = "center",
                x = card_row_x,
                y = feed_y,
                w = score_w,
                h = item_h,
                layer = 103,
                alpha = score_alpha,
            })
        end

        if banner_active then
            local remaining = special_banner_active
                and (special_banner.preview
                    and KH.SPECIAL_KILL_BANNER_DURATION
                    or special_banner.t_end - t)
                or (combo.preview
                    and KH.KILL_COMBO_WINDOW
                    or combo.last_t + KH.KILL_COMBO_WINDOW - t)
            if remaining > 0 then
                local updated_t = special_banner_active
                    and special_banner.started_t
                    or combo.updated_t
                local intro = clamp((t - (updated_t or t)) / 0.15, 0, 1)
                local fade_out = clamp(remaining / 0.35, 0, 1)
                local banner_alpha = alpha * fade_out
                local scale = 1 + (1 - intro) * C.BANNER_INTRO_GROWTH
                local bw = banner_w * scale
                local bh = banner_h * scale
                local bx = block_center - bw * 0.5
                local by = block_top - (bh - banner_h) * 0.5
                local color = special_banner_active
                    and (special_banner.color or KH.HUD_ACCENT_COLOR)
                    or combo_color(combo.count)

                KH.DrawTacticalFrame(
                    panel,
                    bx,
                    by,
                    bw,
                    bh,
                    color,
                    banner_alpha,
                    103,
                    KH.BANNER_FRAME_STYLE
                )

                local multikill_style = not special_banner_active or special_banner.multikill_style == true
                local arrow_group_w = multikill_style
                    and C.MULTIKILL_CHEVRON_GROUP_W or C.SPECIAL_CHEVRON_GROUP_W
                local arrow_margin = multikill_style
                    and C.MULTIKILL_CHEVRON_MARGIN or C.SPECIAL_CHEVRON_MARGIN
                local arrow_reserved = arrow_margin + arrow_group_w + C.BANNER_CHEVRON_TEXT_GAP
                local arrow_y = by + bh * 0.5
                local left_arrow_x = bx + arrow_margin
                local right_arrow_x = bx + bw - arrow_margin - arrow_group_w

                if not multikill_style then
                    draw_chevrons(panel, left_arrow_x, arrow_y, 1, color, banner_alpha, 106)
                    draw_chevrons(panel, right_arrow_x, arrow_y, -1, color, banner_alpha, 106)
                else
                    local filled = special_banner_active and C.MULTIKILL_CHEVRON_SLOTS
                        or multikill_chevron_fill(combo.count)
                    draw_multikill_chevrons(
                        panel, left_arrow_x, arrow_y, 1, color, banner_alpha, 106, filled
                    )
                    draw_multikill_chevrons(
                        panel, right_arrow_x, arrow_y, -1, color, banner_alpha, 106, filled
                    )
                end

                local text_x = bx + arrow_reserved
                local text_w = math.max(1, bw - arrow_reserved * 2)
                local font_size = clamp(size * 0.65, 17, 27)
                local label = special_banner_active
                    and special_banner.label
                    or combo.label
                    or combo_label(combo.count, combo.label_variant)
                if special_banner_active and special_banner.multikill_style then
                    font_size = math.min(font_size,
                        text_w / math.max(1, approximate_text_width(label, 1)))
                end
                draw_glowing_text(
                    panel,
                    label,
                    tweak_data.menu.pd2_large_font or "fonts/font_large_mf",
                    font_size,
                    color,
                    text_x,
                    by,
                    text_w,
                    bh,
                    banner_alpha,
                    106
                )
            end
        end

        if medal_card_active then
            local remaining = medal_card.preview
                and KH.MEDAL_CARD_DURATION
                or medal_card.t_end - t
            if remaining > 0 then
                local intro = clamp((t - (medal_card.started_t or t)) / 0.15, 0, 1)
                local fade_out = clamp(remaining / 0.3, 0, 1)
                local medal_alpha = alpha * fade_out
                local scale = 1 + (1 - intro) * C.MEDAL_INTRO_GROWTH
                local mw = base_banner_w * scale
                local mh = medal_h * scale
                local mx = block_center - mw * 0.5
                local my = medal_y - (mh - medal_h) * 0.5
                local medal_color = medal_card.color or KH.HUD_ACCENT_COLOR

                KH.DrawMedalFrame(
                    panel, mx, my, mw, mh, medal_color, medal_alpha, 101
                )

                local content_padding = KH.MEDAL_CONTENT_PADDING
                if medal_card.kind == KH.MEDAL_KIND_WEAPON_STREAK then
                    content_padding = KH.MEDAL_CHEVRON_MARGIN
                        + KH.MEDAL_CHEVRON_GROUP_W
                        + KH.MEDAL_CHEVRON_TEXT_GAP
                    local arrow_y = my + mh * 0.5
                    draw_chevrons(
                        panel,
                        mx + KH.MEDAL_CHEVRON_MARGIN,
                        arrow_y,
                        1,
                        medal_color,
                        medal_alpha,
                        104,
                        KH.MEDAL_CHEVRON_STYLE
                    )
                    draw_chevrons(
                        panel,
                        mx + mw - KH.MEDAL_CHEVRON_MARGIN - KH.MEDAL_CHEVRON_GROUP_W,
                        arrow_y,
                        -1,
                        medal_color,
                        medal_alpha,
                        104,
                        KH.MEDAL_CHEVRON_STYLE
                    )
                end

                local font_size = clamp(size * 0.48, 15, 21)
                local text_x = mx + content_padding
                local text_w = math.max(1, mw - content_padding * 2)

                local icon = medal_card.icon
                if icon and icon.texture then
                    local icon_size = clamp(
                        mh * KH.MEDAL_ICON_H_RATIO, KH.MEDAL_ICON_MIN, KH.MEDAL_ICON_MAX
                    )
                    local reserved = icon_size + KH.MEDAL_ICON_TEXT_GAP
                    text_x = text_x + reserved
                    text_w = math.max(1, text_w - reserved)

                    local label_w = approximate_text_width(medal_card.label, font_size)
                    local params = {
                        layer   = 104,
                        w       = icon_size,
                        h       = icon_size,
                        x       = text_x + (text_w - label_w) * 0.5 - reserved,
                        y       = my + (mh - icon_size) * 0.5,
                        texture = icon.texture,
                    }
                    if icon.rect then
                        params.texture_rect = icon.rect
                    end

                    local bmp = panel:bitmap(params)
                    bmp:set_color(medal_card.icon_color or medal_color)
                    bmp:set_alpha(medal_alpha)
                    if icon.rotation then
                        bmp:set_rotation(icon.rotation)
                    end
                end

                draw_glowing_text(
                    panel,
                    medal_card.label,
                    tweak_data.menu.pd2_medium_font or "fonts/font_medium_mf",
                    font_size,
                    medal_color,
                    text_x,
                    my,
                    text_w,
                    mh,
                    medal_alpha,
                    104
                )
            end
        end

        local newest = self._kills[#self._kills]
        local scroll = 1
        if newest and newest.start_t then
            scroll = clamp((t - newest.start_t) / C.KILL_SCROLL_TIME, 0, 1)
        end

        local feed_x = card_row_x + score_w + score_gap
        for slot = 1, visible_count do
            local kill = self._kills[first_kill + slot - 1]
            local item_w = item_widths[slot]
            local item_x = feed_x + item_offsets[slot]

            local life = 1
            if kill.start_t and kill.t_end then
                local dur = kill.t_end - kill.start_t
                if dur > 0 then
                    life = clamp(1 - ((t - kill.start_t) / dur), 0, 1)
                end
            end

            local item_alpha = alpha * (0.25 + 0.75 * life)
            if slot == visible_count then
                item_alpha = item_alpha * scroll
                item_x = item_x + C.KILL_SLIDE_X * (1 - scroll)
            end

            local item_color = kill.sentry and Color.white
                or (kill.special_kind and special_enemy_color(kill.special_kind))
                or (kill.stealth and KH.STEALTH_KILLFEED_COLOR)
                or feed_color
            draw_killfeed_card_frame(
                panel,
                item_x,
                feed_y,
                item_w,
                item_h,
                item_color,
                item_alpha,
                101
            )

            local score_text = kill.score_text
            local inner_w = math.max(1, item_w - text_padding * 2)
            local leading_icon = kill.sentry_icon
                or kill.throw_icon
                or kill.action_icon
                or (kill.headshot and kill.headshot_icon)
            local minimum_text_w = 1 + (score_text and (text_gap + 1) or 0)
            local icon_available_w = math.max(0, inner_w - minimum_text_w)
            local icon_size = leading_icon
                and math.min(
                    headshot_icon_size,
                    math.max(0, icon_available_w - headshot_icon_gap)
                )
                or 0
            local icon_gap = icon_size > 0
                and math.min(headshot_icon_gap, math.max(0, icon_available_w - icon_size))
                or 0
            local icon_reserved = icon_size + icon_gap
            local score_w = score_text
                and math.min(
                    kill._measured_score_w or 0,
                    math.max(1, inner_w - icon_reserved - text_gap - 1)
                )
                or 0
            local name_w = math.min(
                kill._measured_name_w or inner_w,
                math.max(
                    1,
                    inner_w - icon_reserved - score_w - (score_text and text_gap or 0)
                )
            )
            local content_w = icon_reserved + name_w + score_w
                + (score_text and text_gap or 0)
            local content_x = item_x + (item_w - content_w) * 0.5
            local text_x = content_x + icon_reserved

            if icon_size > 0 then
                local params = {
                    layer = 102,
                    w = icon_size,
                    h = icon_size,
                    x = content_x,
                    y = feed_y + (item_h - icon_size) * 0.5,
                    texture = leading_icon.texture,
                }
                if leading_icon.rect then
                    params.texture_rect = leading_icon.rect
                end
                local bitmap = panel:bitmap(params)
                bitmap:set_color(item_color)
                bitmap:set_alpha(item_alpha)
                if leading_icon.rotation then
                    bitmap:set_rotation(leading_icon.rotation)
                end
            end

            local name_text = kill._full_display_text or kill.display_text or kill.name
            local name_color = kill.special_kind and item_color or RENDER_CACHES.killfeed_name_color
            if kill.stealth and not kill.special_kind then
                name_color = KH.STEALTH_KILLFEED_COLOR or item_color
            end

            panel:text({
                text = name_text,
                font = kill_font,
                font_size = kill_font_size,
                color = name_color,
                align = score_text and "right" or "center",
                vertical = "center",
                x = text_x,
                y = feed_y,
                w = name_w,
                h = item_h,
                layer = 102,
                alpha = item_alpha,
            })

            if score_text then
                local score_color = kill.score and kill.score < 0
                    and RENDER_CACHES.killfeed_negative_score_color
                    or item_color
                panel:text({
                    text = score_text,
                    font = kill_font,
                    font_size = kill_font_size,
                    color = score_color,
                    align = "left",
                    vertical = "center",
                    x = text_x + name_w + text_gap,
                    y = feed_y,
                    w = score_w,
                    h = item_h,
                    layer = 103,
                    alpha = item_alpha,
                })
            end
        end
    end
end

end -- if RequiredScript == "lib/managers/hudmanagerpd2" and not KH._killfeed_render_initialized
