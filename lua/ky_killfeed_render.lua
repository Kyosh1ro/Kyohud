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
local game_time = KH.BuffGameTime
local clamp = KH.clamp
local approximate_text_width = KH.approximate_text_width
local format_kill_score = KH.format_kill_score
local killfeed_size = KH.killfeed_size
local combo_label = KH.combo_label

-- ═══════════════════════════════════════════════════
-- Render-only constants grouped in C table
-- ═══════════════════════════════════════════════════

local C = {
    KILL_SCROLL_TIME = 0.2,
    KILLFEED_FRAME_CLEARANCE = 1.5,
    -- Special chevron geometry
    SPECIAL_CHEVRON_SLOTS = 3,
    SPECIAL_CHEVRON_W = 7,
    SPECIAL_CHEVRON_H = 12,
    SPECIAL_CHEVRON_GAP = 3,
    SPECIAL_CHEVRON_MARGIN = 16,
    -- Multikill chevron geometry
    MULTIKILL_CHEVRON_SLOTS = 5,
    FACET_MULTIKILL_SLOTS = 3,
    MULTIKILL_CHEVRON_W = 6,
    MULTIKILL_CHEVRON_H = 12,
    MULTIKILL_CHEVRON_GAP = 2,
    BANNER_CHEVRON_TEXT_GAP = 5,
    -- Multikill chevron rendering
    MULTIKILL_CHEVRON_GLOW_DX = 1,
    MULTIKILL_CHEVRON_OUTLINE_ALPHA = 0.26,
    MULTIKILL_CHEVRON_HOLE_ALPHA = 0.7,
    MULTIKILL_CHEVRON_GLOW_ALPHA = 0.18,
    -- Tables for chevron shapes and text glow
    MULTIKILL_CHEVRON_SHAPES = {
        [-1] = {fill="arrow_l", hole="hole_l"},
        [1] = {fill="arrow_r", hole="hole_r"},
    },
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

local function snap(value)
    return math.floor(value + .5)
end

-- ═══════════════════════════════════════════════════
-- Helper functions (moved from core.lua)
-- ═══════════════════════════════════════════════════

-- Both presentations use the same event wording, stealth prefix and case.
local function entry_name(kill, stealth_label)
    local base_name = kill.display_text or kill.name
    local label
    if kill.stealth and not kill.special_kind and not kill.action then
        stealth_label = stealth_label or (KH.localized_text
            and KH.localized_text("ky_hud_stealth_kill_label", "STEALTH")) or "STEALTH"
        label = stealth_label
    end
    if kill._display_base_name ~= base_name or kill._display_stealth_label ~= label then
        kill._display_base_name = base_name
        kill._display_stealth_label = label
        kill._full_display_text = label and (label .. " " .. base_name) or base_name
        kill._measure_font_size = nil
    end
    return kill._full_display_text, stealth_label
end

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
            local _, prefix = entry_name(kill, stealth_label)
            stealth_label = prefix
            if kill._measure_font_size ~= font_size or kill._measure_font ~= font
                    or kill._measure_score ~= kill.score_text then
                kill._measure_font = font
                kill._measure_score = kill.score_text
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

-- Map only the accent, never the displayed count or translated wording.
local function combo_color(count)
    local tier = count >= 25 and 25 or count >= 20 and 20 or count >= 15 and 15
        or count >= 10 and 10 or math.max(count, 2)
    return RENDER_CACHES.combo_colors[tier]
end

-- Special enemy color (moved from core.lua lines 827-830, adapted to use KH)
local function special_enemy_color(kind)
    local definition = KH.SPECIAL_ENEMY_DEFINITIONS and KH.SPECIAL_ENEMY_DEFINITIONS[kind] or nil
    return definition and definition.color or KH.HUD_ACCENT_COLOR
end

local function entry_color(kill)
    return kill.sentry and Color.white
        or (kill.special_kind and special_enemy_color(kill.special_kind))
        or (kill.stealth and KH.STEALTH_KILLFEED_COLOR)
        or KH.HUD_ACCENT_COLOR
end

-- Multikill chevron fill (moved from core.lua lines 917-919)
local function multikill_chevron_fill(count)
    return clamp((tonumber(count) or 2) - 1, 1, C.MULTIKILL_CHEVRON_SLOTS)
end

-- Draw multikill chevrons (moved from core.lua lines 924-987)
local function draw_multikill_chevrons(panel, x, y, direction, color, alpha, layer, filled, owner)
    local shapes = C.MULTIKILL_CHEVRON_SHAPES[direction > 0 and 1 or -1]
    local start_x = math.floor(x + 0.5)
    local center_y = math.floor(y + 0.5)
    local top = center_y - C.MULTIKILL_CHEVRON_H * C.scale * 0.5
    local glow_top = center_y - C.MULTIKILL_CHEVRON_GLOW_H * C.scale * 0.5

    -- Rank from the title outwards on both sides.
    local slots = KH.settings.combat_style == 2 and C.FACET_MULTIKILL_SLOTS or C.MULTIKILL_CHEVRON_SLOTS
    for slot = 1, slots do
        local arrow_x = start_x + (slot - 1) * (C.MULTIKILL_CHEVRON_W * C.scale + C.MULTIKILL_CHEVRON_GAP * C.scale)
        local rank = direction > 0 and (slots - slot + 1) or slot

        local w,h = C.MULTIKILL_CHEVRON_W * C.scale, C.MULTIKILL_CHEVRON_H * C.scale
        if rank <= filled then
            local prominence = 1 - (rank - 1) / (slots - 1)
            local slot_alpha = alpha * (0.72 + 0.28 * prominence)
            local halo = KH.DrawCombatMark(panel, shapes.fill, arrow_x - C.MULTIKILL_CHEVRON_GLOW_DX * C.scale,
                glow_top, C.MULTIKILL_CHEVRON_GLOW_W * C.scale, C.MULTIKILL_CHEVRON_GLOW_H * C.scale,
                0, color, slot_alpha * C.MULTIKILL_CHEVRON_GLOW_ALPHA, layer, owner)
            local glyph = KH.DrawCombatMark(panel, shapes.fill, arrow_x, top, w, h, 0, color, slot_alpha, layer+1, owner)
            local bank = owner and owner.bank
            if bank and halo and glyph then
                bank[#bank+1], bank[#bank+2] = halo, slot_alpha * C.MULTIKILL_CHEVRON_GLOW_ALPHA
                bank[#bank+1], bank[#bank+2] = glyph, slot_alpha
            end
        else
            KH.DrawCombatMark(panel, shapes.fill, arrow_x, top, w, h, 0, color,
                alpha * C.MULTIKILL_CHEVRON_OUTLINE_ALPHA, layer, owner)
            KH.DrawCombatMark(panel, shapes.hole, arrow_x, top, w, h, 0, Color.black,
                alpha * C.MULTIKILL_CHEVRON_HOLE_ALPHA, layer+1, owner)
        end
    end
end

-- Draw chevrons (moved from core.lua lines 991-1042)
-- Restored parent semantics: count is constant, cache indexed by size_key then dir_key
local function draw_chevrons(panel, x, y, direction, color, alpha, layer, style, owner)
    local count = C.SPECIAL_CHEVRON_SLOTS
    local arrow_w = style and style.arrow_w or C.SPECIAL_CHEVRON_W
    local arrow_h = style and style.arrow_h or C.SPECIAL_CHEVRON_H
    local gap = style and style.gap or C.SPECIAL_CHEVRON_GAP
    arrow_w, arrow_h, gap = arrow_w * C.scale, arrow_h * C.scale, gap * C.scale
    local dir_key = direction > 0 and 1 or -1
    local size_key = arrow_w .. ":" .. arrow_h
    local bucket = RENDER_CACHES.chevrons[size_key]
    if not bucket then
        bucket = {}
        RENDER_CACHES.chevrons[size_key] = bucket
    end
    local mask = bucket[dir_key]
    if not mask then
        mask = C.MULTIKILL_CHEVRON_SHAPES[dir_key].fill
        bucket[dir_key] = mask
    end

    for i = 0, count - 1 do
        local arrow_x = x + i * (arrow_w + gap)

        local prominence
        if direction > 0 then
            prominence = i / (count - 1)
        else
            prominence = (count - 1 - i) / (count - 1)
        end

        KH.DrawCombatMark(panel, mask, arrow_x, y - arrow_h * 0.5, arrow_w, arrow_h,
            0, color, alpha * (0.55 + 0.45 * prominence), layer, owner)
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
        w = math.max(0, w - 4),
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
        x = x + 2, y = y + h - 2, w = math.max(0, w - 4), h = 1,
        color = color, alpha = alpha * 0.5, layer = layer + 1,
    })
    panel:rect({
        x = x + w - 2, y = y + 2, w = 2, h = h - 4,
        color = color, alpha = alpha * 0.9, layer = layer + 1,
    })
end

-- Draw glowing text (moved from core.lua lines 1129-1174)
local function draw_glowing_text(panel, label, font, font_size, color, x, y, w, h, alpha, layer)
    local shadow = panel:text({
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
    if shadow and shadow.text_rect and shadow.set_font_size then
        local ok, _, _, tw, th = pcall(shadow.text_rect, shadow)
        if ok and type(tw) == "number" and type(th) == "number" and (tw > w or th > h) then
            font_size = math.max(1, math.floor(font_size * math.min(w / math.max(1, tw), h / math.max(1, th)) * .98))
            shadow:set_font_size(font_size)
        end
    end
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
    return panel:text({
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

-- An engine call returning nil can mean either success or a silent no-op.
-- Check the owned surface, not the HUD parent, only on the failed-remove path.
local function clear_surface(view)
    local panel = view.panel
    -- A title lost before clear cannot serve as proof of removal afterwards.
    local witness = view.title
    if not panel.num_children and not view.widths and not alive(witness) then
        witness = view.total or view.flash or view.emblem or view[1] or (view.marks and view.marks[1].p)
        if not alive(witness) then witness = nil end
    end
    if panel:clear() == false then return false end
    if panel.num_children then return panel:num_children() == 0 end
    -- Some hosts expose no count. A live card or notice still forbids a copy.
    if view.widths then
        if view.score and alive(view.score) then return false end
        for i = 1, #view do
            if alive(view[i].panel) then return false end
        end
        return true
    end
    return witness ~= nil and not alive(witness)
end

-- Only abandon a surface after checking the exact child again. A refused
-- removal may still allow the transient canvas to take over, but only once
-- our old graphics are gone. Retry removal on the next full draw.
local function retire_surface(hud, key, name)
    local view = hud[key]
    if not view then return true end
    local root, panel = view.root, view.panel
    if root == hud._combat_root and alive(root) and alive(panel) and root:child(name) == panel then
        pcall(root.remove, root, panel)
        if alive(root) and alive(panel) and root:child(name) == panel then
            view.retiring, view.moving = true, false
            if not view.cleared then
                local ok, empty = pcall(clear_surface, view)
                view.cleared = ok and empty
            end
            return view.cleared
        end
    end
    hud[key] = nil
    return true
end

function KH:clear_killfeed_row()
    return retire_surface(self, "_killfeed_row", "kyohud_cards")
end

local function create_panel(parent, x, y, w, h, name)
    if parent:child(name) then return end
    local child = parent:panel({
        name = name, layer = 0, x = x, y = y, w = w, h = h,
    })
    if child and child ~= parent and alive(child) and parent:child(name) == child then return child end
end

local function child_panel(...)
    local ok, child = pcall(create_panel, ...)
    if ok then return child end
end

local function card_icon(kill)
    return kill.sentry_icon or kill.throw_icon or kill.action_icon or (kill.headshot and kill.headshot_icon) or nil
end

local function remember_icon(view, icon)
    local rect = icon and icon.rect
    view.icon = icon
    if icon then view.texture, view.rotation = icon.texture, icon.rotation end
    if rect then view.u, view.v, view.tw, view.th = rect[1], rect[2], rect[3], rect[4] end
end

local function same_icon(view, icon)
    if view.icon ~= icon then return false end
    if not icon then return true end
    if view.texture ~= icon.texture or view.rotation ~= icon.rotation then return false end
    local rect = icon.rect
    if not rect then return view.u == nil end
    return view.u == rect[1] and view.v == rect[2] and view.tw == rect[3] and view.th == rect[4]
end

-- Allocate the entire row before drawing any of it. If a host rejects a
-- child, drop only this surface and render directly on the transient canvas.
local function mount_row(hud, row, kills, first, widths, offsets, x, height, score_w, score_gap)
    local surface = child_panel(row.root, 0, row.y, row.w, height, "kyohud_cards")
    if not surface then return end
    hud._killfeed_row = row
    row.panel, row.rendered = surface, row.y
    row.widths, row.offsets = widths, offsets
    if row.score_text then
        row.score = child_panel(surface, x, 0, score_w, height, "score")
        if not row.score then hud:clear_killfeed_row(); return end
    end
    local feed_x = x + score_w + score_gap
    for slot = 1, row.count do
        local kill = kills[first + slot - 1]
        local pos = feed_x + offsets[slot]
        local panel = child_panel(surface, pos, 0, widths[slot], height, "card_" .. slot)
        if not panel then hud:clear_killfeed_row(); return end
        row[slot] = {kill = kill, panel = panel, x = pos,
            label = kill.display_text or kill.name, score = kill.score_text, value = kill.score,
            stealth = kill.stealth, special = kill.special_kind, sentry = kill.sentry, action = kill.action}
        remember_icon(row[slot], card_icon(kill))
    end
    return row
end

local function row_matches(row, kills, first, count, score, w, h, size, font)
    if row.marks and not KH.hud.runtime:marks_valid(row.marks) then return false end
    if row.count ~= count or row.score_value ~= score or row.w ~= w or row.h ~= h
            or row.size ~= size or row.font ~= font or not alive(row.panel)
            or row.style ~= KH.settings.combat_style
            or row.language ~= KH.settings.language or row.localization ~= managers.localization
            or row.root:child("kyohud_cards") ~= row.panel
            or (row.score and not alive(row.score)) then return false end
    for slot = 1, count do
        local kill = kills[first + slot - 1]
        local card = row[slot]
        if card.kill ~= kill or card.label ~= (kill.display_text or kill.name)
                or card.score ~= kill.score_text or card.value ~= kill.score or card.action ~= kill.action
                or card.stealth ~= kill.stealth or card.special ~= kill.special_kind or card.sentry ~= kill.sentry
                or not same_icon(card, card_icon(kill)) or not alive(card.panel) then return false end
    end
    return true
end

local function card_opacity(kill, t, alpha)
    local life = 1
    if kill.start_t and kill.t_end then
        local dur = kill.t_end - kill.start_t
        if dur > 0 then life = clamp(1 - ((t - kill.start_t) / dur), 0, 1) end
    end
    return alpha * (0.25 + 0.75 * life)
end

-- Placement uses HUD-local logical coordinates. Native objects are read-only;
-- a missing/foreign workspace must never be treated as a 1:1 conversion.
-- A successful walk returns its length. Share only a verified suffix of
-- the same read-only pass. A detached child still walks its actual parents.
local function visible(node, checked, suffix)
    for depth = 1, 8 do
        if not node then return depth > 1 and depth - 1 end
        if node == checked then
            local n = depth - 1 + (suffix or 0)
            return n < 8 and n
        end
        if not alive(node) or not node:visible() or node:alpha() <= 0 then return false end
        node = node:parent()
    end
    return false
end

local function reserve(p, left, top, right, bottom, kind)
    local i = p.count + 1
    local box = p[i]
    if not box then box = {}; p[i] = box end
    box.left, box.top, box.right, box.bottom = left, top, right, bottom
    box.kind, p.count = kind, i
end

local function target_workspace(p)
    local target = p.space == "saferect" and p.safe or p.hud:workspace(p.space)
    if not target or not alive(target) or not target:visible() then return end
    local parent = p.parent
    if parent.parent then
        local root, node = target:panel(), parent
        for depth = 1, 8 do
            if node == root then break end
            if not node or not alive(node) then return end
            node = node:parent()
        end
        if node ~= root then return end
    end
    p.ox, p.oy = parent:world_position()
    p.target = target
    return target
end

local function project(p, source, node, kind, align, checked, suffix)
    if not node or not source then return end
    if source ~= p.target and (not alive(source) or not source:visible()) then return end
    if not visible(node, checked, suffix) then return end
    local text
    if align then
        text = node:text()
        if type(text) ~= "string" or not text:find("%S") then return end
    end
    local x, y = node:world_position()
    local w, h
    if not align and type(node.size) == "function" then
        local ok
        ok, w, h = pcall(node.size, node)
        if not ok or type(w) ~= "number" or type(h) ~= "number" then w, h = node:w(), node:h() end
    else
        w, h = node:w(), node:h()
    end
    if align then
        local font = node.font_size and node:font_size()
        local scale = node.font_scale and node:font_scale()
        local cache = p.ink[kind]
        if not cache then cache = {}; p.ink[kind] = cache end
        if cache.node ~= node or cache.text ~= text or cache.w ~= w or cache.h ~= h
                or cache.font ~= font or cache.scale ~= scale then
            local _, _, tw, th = node:text_rect()
            if not (tw > 0 and th > 0) then return end
            cache.node, cache.text, cache.w, cache.h, cache.font = node, text, w, h, font
            cache.scale, cache.tw, cache.th = scale, math.min(w, tw), math.min(h, th)
        end
        x, y = x + (w - cache.tw) * .5, y + (h - cache.th) * align
        w, h = cache.tw, cache.th
    end
    local target = p.target or target_workspace(p)
    if not target then return end
    local l, t, r, b = x, y, x + w, y + h
    if source ~= target then
        local gui = managers.gui_data
        l, t = gui:convert_pos_float(source, target, x, y)
        r, b = gui:convert_pos_float(source, target, x + w, y + h)
    end
    local ox, oy = p.ox, p.oy
    if l and t and r and b and l > -math.huge and t > -math.huge and r < math.huge and b < math.huge
            and r > l and b > t then
        reserve(p, l - ox, t - oy, r - ox, b - oy, kind)
        return p[p.count]
    end
end

local function subtitle(p, manager)
    local presenter = manager:presenter()
    local panel = presenter and presenter.__subtitle_panel
    if panel and alive(panel) then
        project(p, presenter.__ws, panel:child("label"), "caption", 1)
    end
end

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
local popup, popup_hud, subtitle_owner, uses_stock_presenter
local function request_feed_layout()
    local s = KH.settings
    if not s then return end
    local feed = s.enable_killfeed and (KH._special_kill_banner or KH._medal_card
        or (KH._kill_combo and (KH._kill_combo.count or 0) >= 2) or (KH._kills and #KH._kills > 0)
        or (KH._heist_score_recorded and s.show_total_score ~= false and tonumber(s.score_position_y) ~= 100))
    if feed or (s.enable_buffs and KH._buffs and next(KH._buffs)) then
        -- Use the next HUD update, even if it would otherwise be throttled. Never
        -- run a combat redraw (or any gameplay callback) from the native animation.
        KH._update_acc = math.max(KH._update_acc or 0, 0.05)
    end
end

KH.RequestFeedLayout = request_feed_layout

local notice = HudChallengeNotification
if notice and type(notice.init) == "function" and type(notice.close) == "function"
        and Hooks and Hooks.PostHook and Hooks.PreHook then
    Hooks:PostHook(notice, "init", "KH_ChallengePopupOpen", function(owner)
        if _G.IS_VR or not owner._ws or not (managers and managers.hud) then return end
        if notice.default_queue and owner._queue ~= notice.default_queue then return end
        popup, popup_hud = owner, managers.hud
        request_feed_layout()
    end)
    -- close can open the next item synchronously. Release only this instance.
    Hooks:PreHook(notice, "close", "KH_ChallengePopupClose", function(owner)
        if popup ~= owner then return end
        if managers and managers.hud == popup_hud then request_feed_layout() end
        popup, popup_hud = nil, nil
    end)
    if HUDManager and HUDManager.destroy then
        Hooks:PreHook(HUDManager, "destroy", "KH_ChallengePopupClear", function(hud)
            if hud == popup_hud then popup, popup_hud = nil, nil end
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

-- The pinned score can use two tall rows (52) plus its six-unit inset.
-- Reserve this even before the first kill so its appearance cannot lift buffs.
local FOOTER_INSET = 58

-- Anchor the first line in HUD space. A second line grows down over the
-- tops of the buffs, never up into the interaction prompt. Keep the same
-- projection for the idle reservation and for the visible presenter.
local function lower_caption_y(parent, home, top, bottom, ratio)
    local h, s = parent:h(), KH.settings
    local anchor = tonumber(s.buff_position_y) or 85
    if s.enable_buffs and (anchor == 83 or anchor == 85) then
        -- Budget both labels (34), timer (18) and padded art (38) even
        -- before a buff arrives. Icon count and chat never change this Y.
        local single = (s.subtitle_size or 20) + KH.hud.subtitles.vertical_padding
        local edge = h - FOOTER_INSET - 90 - single * ratio
        local interaction = KH.hud.interaction
        if interaction and interaction.lane_bottom then edge = math.max(edge, interaction:lane_bottom(h) + 4) end
        return math.ceil(home + (edge - top) / ratio)
    end
    return math.floor(home + (h - 56 - bottom) / ratio)
end

function KH:chat_caption_y(v, parent)
    local hud = managers.hud
    if not hud or not alive(parent) or v.offset ~= 0 then return end
    local page = v.chat_page
    if not page or page.hud ~= hud or page.parent ~= parent or self._pending_subtitle_layout then
        v.chat_page = nil
        local x, y = v.parent:world_position()
        local l, t, _, b = project_screen_box(hud, parent, parent, v.ws, x + v.x, y + v.home, v.w, v.h, true)
        if not l then return end
        page = page or {}
        page.hud, page.parent = hud, parent
        page.target = lower_caption_y(parent, v.home, t, b, (b-t)/v.h)
        v.chat_page = page
    end
    return page.target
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
    local region = {}

    function region:intersects(x, y, w, h)
        local l, t, r, b = self.l, self.t, self.r, self.b
        return x + w > l and x < r and y + h > t and y < b and (not self.advance
            or (y < b - self.advance and x + w > l + self.inset1 and x < r - self.inset1)
            or (y + h > t + self.advance and x + w > l + self.inset2 and x < r - self.inset2))
    end

    -- min_y/max_y constrain painted bounds, not empty slots in the canvas.
    function region:place(x, y, w, h, min_y, max_y, below_first)
        if self:intersects(x, y, w, h) then
            local below, above = self.b + 3, self.t - 3 - h
            if below_first and below + h <= max_y and below >= min_y then y = below
            elseif above >= min_y and above + h <= max_y then y = above
            elseif below + h <= max_y and below >= min_y then y = below end
        end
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

    -- Keep the two-line dialogue lane reserved even while the workspace is
    -- hidden between lines. Project it only on presenter/layout events.
    local lane = {intersects=region.intersects, place=region.place}
    function KH._read_subtitle_lane(hud, p)
        local settings = KH.settings
        if not (KH.hud and KH.hud.subtitles and settings.enable_subtitles and settings.enable_hud_foundation)
            or getmetatable(p) ~= overlay then return end
        local source, box = p.__ws, p.__subtitle_panel
        if not alive(source) or not alive(box) or box:parent() ~= source:panel() then return end
        local script = hud:script(PlayerBase.PLAYER_INFO_HUD_PD2)
        if not (script and alive(script.panel)) then script = hud:script(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2) end
        local parent = script and script.panel
        local x,y = source:panel():world_position()
        local height = 2 * (settings.subtitle_size or 20) + 4 + KH.hud.subtitles.vertical_padding
        local offset = settings.subtitle_offset or 0
        local top = math.max(0, math.min(box:h()+8-height-offset, source:panel():h()-height))
        local l,t,r,b = project_screen_box(hud,parent,parent,source,x,y+top,box:w(),height,true)
        if l and offset == 0 then
            local ratio = (b-t)/height
            local target = lower_caption_y(parent, top, t, b, ratio)
            if target then
                local shift = (target-top)*ratio
                t,b = t+shift-.01,b+shift+.01
            end
        end
        return l,t,r,b,parent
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
        local captions = KH.hud and KH.hud.subtitles
        local v = captions and captions.active
        if v and v.presenter == p and v.parent == root and alive(v.panel) and v.panel:parent() == root
            and v.panel:visible() and v.panel:alpha() > 0 then
            -- The gradient and its two rules occupy the entire rectangle,
            -- including the side margins of a shorter second line.
            local script = hud:script(PlayerBase.PLAYER_INFO_HUD_PD2)
            if not (script and alive(script.panel)) then script = hud:script(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2) end
            local parent = script and script.panel
            local x, y = v.panel:world_position()
            local l, t, r, b = project_screen_box(hud, parent, parent, source, x, y, v.panel:w(), v.panel:h(), true)
            return l, t, r, b, parent
        end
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

    local last_presenter
    local function refresh(hud, drawing)
        if hud ~= subtitle_owner or managers.hud ~= subtitle_owner then return end
        KH._pending_subtitle_layout = nil
        local sm = managers.subtitle
        last_presenter = type(sm) == "table" and rawget(sm, "__presenter")
        local ok, l, t, r, b, parent, inset1, inset2, advance = pcall(read_region, hud)
        if not ok then l = nil end
        local valid, left, top, right, bottom, host = pcall(KH._read_subtitle_lane, hud, last_presenter)
        if not valid then left = nil end
        local use_lane = left and (not l or parent == host and l >= left and t >= top and r <= right and b <= bottom)
        local changed = KH._subtitle_lane ~= (use_lane and lane or nil)
            or use_lane and (lane.parent ~= host or lane.l ~= left or lane.t ~= top or lane.r ~= right or lane.b ~= bottom)
        lane.parent, lane.l, lane.t, lane.r, lane.b = host, left, top, right, bottom
        KH._subtitle_lane = use_lane and lane or nil
        if changed or (l and (KH._subtitle_bounds ~= region or region.parent ~= parent or region.l ~= l or region.t ~= t
                or region.r ~= r or region.b ~= b or region.inset1 ~= inset1 or region.inset2 ~= inset2
                or region.advance ~= advance)) or (not l and KH._subtitle_bounds) then
            region.parent, region.inset1, region.inset2, region.advance = parent, inset1, inset2, advance
            region.l, region.t, region.r, region.b = l, t, r, b
            KH._subtitle_bounds = l and region or nil
            local player = KH.hud and KH.hud.player
            if player and player.sync_subtitle_condition then player:sync_subtitle_condition(true) end
            if not drawing then request_feed_layout() end
        end
    end

    -- A replacement may not emit a stock show/hide event. Release stale
    -- bounds once, without remeasuring stable pages or bypassing the stock
    -- workspace checks when a native page is hidden or unprojectable.
    uses_stock_presenter = function(hud)
        local sm = managers.subtitle
        local current = type(sm) == "table" and rawget(sm, "__presenter")
        if current ~= last_presenter then refresh(hud, true) end
        return current and getmetatable(current) == overlay
    end

    if not _G.IS_VR and overlay and Hooks and HUDManager and HUDManager.init_finalize and HUDManager.update
        and type(overlay.show_text) == "function" and type(overlay._on_resolution_changed) == "function" then
        local function changed(p)
            local sm = managers and managers.subtitle
            if not subtitle_owner or type(sm) ~= "table" or managers.hud ~= subtitle_owner or rawget(sm, "__presenter") ~= p
                or getmetatable(p) ~= overlay then return end
            KH._pending_subtitle_layout = refresh
        end
        KH._subtitle_changed = changed
        for _, name in ipairs({"show_text", "show", "hide", "_on_resolution_changed", "destroy"}) do
            if type(overlay[name]) == "function" then Hooks:PostHook(overlay, name, "KH_Subtitle_" .. name, changed) end
        end
        Hooks:PostHook(HUDManager, "init_finalize", "KH_SubtitleStart", function(hud)
            subtitle_owner, KH._pending_subtitle_layout = hud, refresh
        end)
        if HUDManager.destroy then Hooks:PreHook(HUDManager, "destroy", "KH_SubtitleStop", function(hud)
            if subtitle_owner == hud then
                subtitle_owner, last_presenter, KH._pending_subtitle_layout = nil, nil, nil
                KH._subtitle_bounds, region.parent = nil, nil
                KH._subtitle_lane, lane.parent = nil, nil
            end
        end) end
    end
end

local function notification(p)
    local surface, ws = popup._panel, popup._ws
    if not ws or not alive(ws) or not alive(surface) then
        popup = nil
        return
    end
    local depth = visible(surface)
    if not depth then return end
    local bg, box = popup._box_bg, popup._box
    if visible(box and box._panel, surface, depth) or (visible(bg, surface, depth) and bg:w() > 0) then
        project(p, ws, surface, "notice", nil, surface, depth)
    end
end

-- A hidden leaf may enlarge the bound but never shrink it. Include protruding
-- leaves too: the size of the enclosing panel is not a clipping guarantee.
local function leaf_bottom(node)
    if not node or not alive(node) then return -math.huge end
    if not node.world_bottom then return math.huge end
    local y = node:world_bottom()
    return type(y) == "number" and y > -math.huge and y or math.huge
end

local function suspicion_bottom(ring, misc)
    local edge = math.max(leaf_bottom(ring:child("suspicion_left")), leaf_bottom(ring:child("suspicion_right")),
        leaf_bottom(ring:child("suspicion_detected")))
    if not misc or not alive(misc) then return edge end
    return math.max(edge, leaf_bottom(misc:child("hud_stealthmeter_bg")), leaf_bottom(misc:child("hud_stealth_eye")),
        leaf_bottom(misc:child("hud_stealth_exclam")))
end

local function suspicion(p, module)
    local ring = module._suspicion_panel
    if not ring or not visible(ring) then return end
    local ws = p.safe or p.space == "saferect" and p.target or p.hud:workspace("saferect")
    p.safe = ws
    -- If a destination needed guards last draw, go straight to the precise
    -- test. Never carry the bound, visibility or workspace across draws.
    if p.try_bound and p.count == 0 and p.space == "saferect" and ws and target_workspace(p) == ws then
        local ok, edge = pcall(suspicion_bottom, ring, module._misc_panel)
        if ok and edge < math.huge then
            p.pending, p.edge = module, edge - p.oy
            return
        end
    end
    local left = project(p, ws, ring:child("suspicion_left"), "ring", nil, ring)
    local right = project(p, ws, ring:child("suspicion_right"), "ring", nil, ring)
    project(p, ws, ring:child("suspicion_detected"), "detected", .5, ring)
    local misc = module._misc_panel
    if visible(misc, ring) then
        project(p, ws, misc:child("hud_stealthmeter_bg"), "ring", nil, misc)
        project(p, ws, misc:child("hud_stealth_eye"), "eye", nil, misc)
        project(p, ws, misc:child("hud_stealth_exclam"), "exclamation", nil, misc)
    end
    if left and right then return math.max(left.right, right.right) end
end

-- Only constrain a proposed move. Transparent teammate and interaction
-- containers are not themselves occupied rectangles.
local function guards(p)
    local hud = p.hud
    local ws = p.safe or p.space == "saferect" and p.target or hud:workspace("saferect")
    local interaction = hud._hud_interaction
    local root = interaction and interaction._hud_panel
    if root and alive(root) then
        project(p, ws, root:child("interact_text"), "interaction", .5)
        project(p, ws, root:child("interact_invalid_text"), "invalid", .5)
    end
    local team = hud._teammate_panels
    if team then
        for i = 1, 4 do
            local mate = team[i]
            local panel = mate and mate._panel
            if panel and alive(panel) and panel:visible() then
                -- A failed walk rejects a child only if its actual chain
                -- joins this parent. A detached leaf must check its own.
                local depth = visible(panel) or 8
                project(p, ws, panel:child("name"), "guard", nil, panel, depth)
                local player = mate._player_panel
                if player and alive(player) then
                    local n = visible(player, panel, depth) or 8
                    project(p, ws, player:child("radial_health_panel"), "guard", nil, player, n)
                    project(p, ws, player:child("weapons_panel"), "guard", nil, player, n)
                end
            end
        end
    end
end

-- The native prompt and the owned bar share the safe root's coordinates.
-- Read the live hold (or its short completion stroke), never an old draw's
-- reservation: suspicion can be published before the next combat update.
local function hold_lane(hud, parent, w, h)
    local modules = hud.hud
    local m = modules and modules.interaction
    local v = m and (m.active or m.remaining and m.view)
    if v and v.host_w == w and v.host_h == h and v.parent == modules.runtime._root_panel
            and parent == modules.runtime._parent_panel then return v end
end

-- Meter and combat share the same lower edge of the sight and card gap.
local METER_TOP, METER_GAP = 35, 8

-- One collection per full draw, never in the intermediate animation callback.
local function placement(hud, t, w, h, banner)
    local preview = hud._debug_preview_active
    if not hud._combat_parent and not preview then return end
    local p = hud._placement
    if not p then
        p = {ink = {}, parts = {}, feed = {}, notices = {}, buffs = {}, score = {}}
        hud._placement = p
    end
    if p.ready then return p end
    p.ready, p.count, p.t, p.w, p.h = true, 0, t, w, h
    p.buff_box, p.hold, p.chat, p.chat_top, p.fixed_buffs = nil, nil, nil, nil, nil
    p.meter_half, p.meter_bottom, p.dial_right = nil, nil, nil
    p.page_bottom, p.buff_prefix, p.chat_cards = nil, nil, nil
    p.hud, p.parent, p.space = managers.hud, hud._combat_parent, hud._combat_space
    local fixed = hud._fixed_score
    if fixed then
        reserve(p, fixed.left, fixed.top, fixed.right, fixed.bottom, "score")
        p.score.target, p.score.start = nil, nil
    end
    if preview then
        -- Preview shares KyoHUD geometry, never native game workspaces.
        p.native, p.eye, p.pending, p.instant = false, nil, nil, true
        return p
    end
    p.pending, p.try_bound = nil, not p.guarded
    p.guarded, p.target, p.safe = false, nil, nil
    p.native = p.hud and p.hud.workspace and managers.gui_data and not _G.IS_VR
    local desktop = p.hud and not _G.IS_VR
    local dial = desktop and p.hud._hud_suspicion
    local combo = hud._kill_combo
    banner = banner or (hud.settings.enable_killfeed and (hud._special_kill_banner
        or (combo and combo.count and combo.count >= 2 and combo.last_t)))
    p.eye = banner and type(dial) == "table" and rawget(dial, "_eye_animation") and dial or nil
    local stock = desktop and subtitle_owner == p.hud and uses_stock_presenter(p.hud)
    local region = stock and (hud._subtitle_lane or hud._subtitle_bounds)
    local queue = desktop and popup and popup_hud == p.hud and notice.default_queue
    -- Native page changes and the stock popup must clear on the first frame,
    -- including release. Poll only hosts without the coalesced presenter.
    p.instant, p.was_obstructed = p.was_obstructed or region or queue or p.eye, region or queue or p.eye
    local chat = desktop and hud.hud and hud.hud.chat
    if chat and (chat.owner or chat.covers_dialogue) then
        local before = p.count
        pcall(chat.reserve, chat, p, reserve)
        if p.count > before then
            -- Messages precede the wider editor. Keep the top of the
            -- first visible region even when both are on screen.
            p.chat, p.instant, p.was_obstructed = p[p.count], true, true
            p.chat_top = p[before + 1].top
        end
    end
    -- A reading can arrive between draws and grow to its confirmed width.
    -- Both sight lanes must clear it even when the chat is closed.
    if desktop and (p.chat or hud.settings.enable_interaction_bar or hud.settings.killfeed_mode == 2
            or hud.settings.combat_style == 2 and (banner or hud._medal_card)) then
        local meter = hud.hud and hud.hud.suspicion
        if meter and meter:can_reserve(p.hud, p.parent, w, h) then
            p.meter_half = math.ceil(meter.max_width * .5) + 5
            p.meter_bottom = math.ceil(h * .5 + METER_TOP) + meter.max_height + METER_GAP
        end
    end
    local hold = desktop and hold_lane(hud, p.parent, w, h)
    if hold then
        -- Both native prompts span the safe root. Their cancel/invalid text
        -- can change between draws, including after the timer's first SHOW.
        reserve(p, 0, hold.prompt_top, w, hold.bottom, "hold")
        p.hold = p[p.count]
        p.hold.bar_left, p.hold.bar_right = hold.x, hold.x + hold.width
        local dynamic = hud.settings.killfeed_mode == 2
        p.hold.sight = hud.settings.enable_killfeed and (dynamic and #hud._kills > 0
            or (dynamic or hud.settings.combat_style == 2) and not not (banner or hud._medal_card))
        p.instant, p.was_obstructed = true, true
    end
    if queue then
        local ok, l, top, r, bottom = pcall(popup_bounds_in_feed, hud._combat_root or hud._panel)
        if ok and l then reserve(p, l, top, r, bottom, "notice") end
    elseif p.native and popup and popup_hud == p.hud then
        pcall(notification, p)
    end
    if p.native and dial and (p.chat or not p.eye) then
        -- With chat, the notices can sit beside an already running dial.
        -- Keep the broad fallback unless both native halves were projected.
        local ok, edge = pcall(suspicion, p, dial)
        if p.chat and ok and edge then
            p.dial_right = edge + 4
            p.eye = nil
        end
    end

    -- A full lower stack may leave no strip for classic cards, even when
    -- captions are disabled. Keep a direct landing below the objectives.
    if desktop and hud.settings.killfeed_mode ~= 2 and hud.hud and hud.hud.layout
            and (hud.settings.enable_interaction_bar or p.chat and region and region == hud._subtitle_lane) then
        local scale = hud.settings.hud_scale
        if p.corner_w ~= w or p.corner_h ~= h or p.corner_scale ~= scale then
            local corner = hud.hud.layout.mission_objectives(w, h, scale, true, true)
            p.corner_w, p.corner_h, p.corner_scale = w, h, scale
            p.corner_edge = corner and math.ceil(corner.objectives_y + corner.objectives_h) + 5
        end
        p.chat_cards = p.corner_edge
    end
    if region and region.parent == p.parent then
        local l, top, r, bottom = region.l, region.t, region.r, region.b
        if bottom < h * .5 - 64 then
            p.page_bottom = bottom
        elseif p.chat and p.chat_cards and region == hud._subtitle_lane then
            p.page_bottom = p.chat_cards + 52
        end
        if region.advance then
            reserve(p, l + region.inset1, top, r - region.inset1, bottom - region.advance, "caption")
            reserve(p, l + region.inset2, top + region.advance, r - region.inset2, bottom, "caption")
        else
            reserve(p, l, top, r, bottom, "caption")
        end
    elseif p.native and managers.subtitle and not stock then
        pcall(subtitle, p, managers.subtitle)
    end
    return p
end

local function overlaps(box, left, right, top, bottom)
    -- A projecting hold tile can leave a subpixel gap without intersecting.
    -- Apply the same clearance to the preferred lane as to a displaced row.
    local edge = box.kind == "hold" and box.bottom + 4 or box.bottom
    return left < box.right and right > box.left and top < edge and bottom > box.top
end

local function free(p, left, right, top, bottom, dy, replacing, fixed_row, owned_caption)
    top, bottom = top + dy, bottom + dy
    if top < 4 or bottom > p.h - 4 then return false end
    -- Check the path as well: never send the feed through the reticle to
    -- an otherwise valid free strip on the opposite side of the screen.
    if left < p.w * .5 + 64 and right > p.w * .5 - 64 then
        local center = p.h * .5
        if top < (p.meter_bottom or center + 64) and bottom > center - 64 then return false end
        if (top - dy >= center and bottom <= center) or (bottom - dy <= center and top >= center) then
            return false
        end
    end
    for i = 1, p.count do
        local box = p[i]
        if box ~= replacing and not (fixed_row and box.kind == "chat")
            and not (owned_caption and box.kind == "caption")
            and overlaps(box, left, right, top, bottom) then return false end
    end
    return true
end

-- Test each visible surface, not the empty corners of the enclosing stack.
local function intersects_parts(parts, box)
    for i = 1, parts.count do
        local a = parts[i]
        if overlaps(box, a.left, a.right, a.top, a.bottom) then return true end
    end
end

local function clear_group(p, parts, dy)
    for i = 1, parts.count do
        local a = parts[i]
        if a.kind == "above_meter" and a.bottom + dy > p.h * .5 + METER_TOP - 4 then return false end
        if not free(p, a.left, a.right, a.top, a.bottom, dy) then return false end
    end
    return true
end

local function collect_guards(p)
    if p.native and not p.guarded then
        p.guarded = true
        pcall(guards, p)
    end
end

local function destination(p, left, right, top, bottom, previous, parts)
    local hit, caption
    for i = 1, p.count do
        local box = p[i]
        if box.kind ~= "guard" and box.kind ~= "interaction" and box.kind ~= "invalid"
                and overlaps(box, left, right, top, bottom) and (not parts or intersects_parts(parts, box)) then
            hit = true
            if box.kind == "caption" then caption = true end
        end
    end
    if p.pending and (hit or top <= p.edge + 1) then
        -- Any move, even one caused by another obstacle, needs the exact
        -- rectangles. Restore their original tie order ahead of subtitles
        -- and previously reserved groups. Resolve at most once per draw.
        local pending, saved = p.pending, p.count
        p.pending, p.try_bound = nil, false
        pcall(suspicion, p, pending)
        if p.count > saved then
            if saved > 0 then
                for i = 1, p.count - saved do table.insert(p, 1, table.remove(p, p.count)) end
            end
            return destination(p, left, right, top, bottom, previous, parts)
        end
    end
    if not hit and (not parts or clear_group(p, parts, 0)) then return 0 end
    collect_guards(p)
    local best, cost
    for i = 1, p.count do
        local box = p[i]
        -- Contact can occur on any of the three surfaces, not just the
        -- outer bounds. Never treat gaps between surfaces as ink.
        for j = 1, parts and parts.count or 1 do
            local a = parts and parts[j]
            if box.left < (a and a.right or right) and box.right > (a and a.left or left) then
                local gap = box.kind == "buffs" and 8 or 4
                for side = 1, 2 do
                    local dy = side == 1 and box.top - (a and a.bottom or bottom) - gap
                        or box.bottom - (a and a.top or top) + gap
                    local distance = math.abs(dy)
                    if caption and dy > 0 then distance = distance + 32 end
                    if previous and previous * dy < 0 then distance = distance + 12 end
                    if (not best or distance < cost) and ((parts and clear_group(p, parts, dy))
                            or (not parts and free(p, left, right, top, bottom, dy))) then
                        best, cost = dy, distance
                    end
                end
            end
        end
    end
    return best
end

local function sample(track, t)
    if track.start then
        local u = clamp((t - track.start) / track.duration, 0, 1)
        if u < 1 then return track.from + (track.target - track.from) * u * (2 - u) end
        track.start = nil
    end
    return track.target or 0
end

local function move(track, t, target, immediate)
    if immediate then
        track.target, track.start = target, nil
        return target
    end
    if track.target ~= target then
        if track.target ~= nil then
            track.from = sample(track, t)
            track.start, track.duration = t, target == 0 and .18 or .1
        end
        track.target = target
    end
    return sample(track, t)
end

-- An upper caption can close the staggered plan above a long chat.
-- Fit whole slots into two right-hand rows, from the end (including +N).
-- Any remaining prefix goes on the left, beside the intact notice stack.
local function suffix_start(slots, last, width)
    local edge = slots[last].x + slots[last].w * .5
    local first = last + 1
    while first > 1 do
        local slot = slots[first - 1]
        if edge - (slot.x - slot.w * .5) > width then break end
        first = first - 1
    end
    return first
end

local function page_flanks(p, offset, layout, box)
    local slots, n = layout.positions, layout.slot_count
    local step = math.ceil(box.bottom - box.top) + 6
    local shift = math.ceil(p.page_bottom + 4 - box.top)
    local upper = math.max(p.w * .5 + 64, p.dial_right or 0)
    local lower = upper
    if p.meter_half and box.bottom + shift + step + 4 > p.h * .5 + METER_TOP then
        lower = math.max(lower, p.w * .5 + p.meter_half)
    end
    -- Keep one unit of slack for rounding the horizontal translation.
    local first, second = suffix_start(slots, n, p.w - 5 - upper), n + 1
    if first > 1 then
        second = suffix_start(slots, n, p.w - 5 - lower)
        if second > n then return end
        first = suffix_start(slots, second - 1, p.w - 5 - upper)
    end
    local count, prefix = p.count
    for j = 1, 3 do
        local from = j == 1 and 1 or j == 2 and first or second
        local last = j == 1 and first - 1 or j == 2 and second - 1 or n
        if last >= from then
            local l = slots[from].x - slots[from].w * .5
            local r = slots[last].x + slots[last].w * .5
            local dx = math.ceil((j == 1 and 4 or j == 2 and upper or lower) - l)
            if j == 3 then shift = shift + step end
            l, r = l + dx, r + dx
            if r > p.w - 4 or not free(p, l, r, box.top, box.bottom, shift, box) then break end
            local lift = j < 3 and second <= n and step or 0
            for i = from, last do slots[i].dx, slots[i].lift = dx, lift end
            if last == n then
                box.left, box.top, box.right, box.bottom = l, box.top + shift, r, box.bottom + shift
                layout.flanked, p.buff_prefix = true, prefix
                p.buffs.target = p.buffs.target + shift
                return offset + shift
            end
            reserve(p, l, box.top + shift, r, box.bottom + shift, "buffs")
            if j == 1 then prefix = p[p.count] end
        end
    end
    p.count = count
end

-- A hold or chat can close the last vertical lane. Split on whole slot
-- boundaries, using measured widths, preserving order and the existing +N.
-- Integer translations keep the two snapped edges of each timer intact.
local function flank_buffs(p, offset, chat)
    local hold, box, layout = p.hold, p.buff_box, RENDER_CACHES.layout
    if layout.flanked then return end
    local slots, n = layout.positions, layout.slot_count
    -- Flank the prompt on both sides, or keep the entire row to the
    -- right of chat. The final group always carries the overflow cell.
    local count = p.count
    -- With a hold, a tall history closes only the left lane. Place the
    -- four groups right / both / right in reading order, leaving room
    -- for the banner and medal below the objectives. Fall back to the
    -- symmetric split if the extra right lane is obstructed.
    local stagger = not chat and p.chat_top and p.chat_top < hold.top
    -- With no chat, the split beside the prompt would occupy the sight
    -- lanes. Try the two upper flanks first, with any extra group on the
    -- right above them to leave the objective history clear on the left.
    local extra = not chat and not p.chat and hold.sight and 2 or 0
    for attempt = 1, extra + ((chat or stagger) and 3 or 2) do
        local high = attempt <= extra
        local asymmetric = stagger and attempt == 2
        local groups = chat and attempt or (attempt == extra + 1 and 2 or 4)
        if high then groups = attempt + 1 end
        local gap = (high or groups == 4) and 4 or 8
        local step = math.ceil(box.bottom - box.top) + gap
        local edge_y = chat and chat.bottom - 4 or hold.top - gap
        if high then edge_y = math.min(edge_y, p.h * .5 - 64) end
        if not chat and p.chat_top then
            edge_y = math.min(edge_y, p.chat_top - gap + (asymmetric and step or 0))
        end
        local target = math.floor(offset + edge_y - box.bottom)
        local span = (box.right - box.left + layout.gap) / groups
        local first = 1
        for j = 1, groups do
            local edge = box.left + j * span - layout.gap * .5
            local last = first - 1
            while last < n and slots[last + 1].x < edge do last = last + 1 end
            if last >= first then
                local l = slots[first].x - slots[first].w * .5
                local r = slots[last].x + slots[last].w * .5
                local left, lift
                if chat then
                    lift = (groups - j) * step
                elseif high then
                    left = j == groups - 1
                    lift = j < groups - 1 and step or 0
                elseif asymmetric then
                    left = j == 2
                    lift = j == 1 and step * 2 or (j < 4 and step or 0)
                else
                    left = j % 2 == 1
                    lift = j <= groups - 2 and step or 0
                end
                local dy = target - offset - lift
                local dx
                if chat then
                    -- Keep the strip just below chat free for the cards. A
                    -- tall row that reaches the reticle must clear it on X.
                    local x = math.max(chat.right + 8, box.left, p.dial_right or 0)
                    if p.meter_half then x = math.max(x, p.w * .5 + p.meter_half)
                    elseif box.top + dy < p.h * .5 + 64 then x = math.max(x, p.w * .5 + 64) end
                    dx = math.ceil(x - l)
                elseif high then
                    dx = left and math.floor(p.w * .5 - 64 - r) or math.ceil(p.w * .5 + 64 - l)
                elseif left then dx = math.floor(hold.bar_left - 8 - r)
                else dx = math.ceil(hold.bar_right + 8 - l) end
                l, r = l + dx, r + dx
                if l < 4 or r > p.w - 4 or not free(p, l, r, box.top, box.bottom, dy, box) then break end
                for i = first, last do slots[i].dx, slots[i].lift = dx, lift end
                if last == n then
                    box.left, box.top, box.right, box.bottom = l, box.top + dy, r, box.bottom + dy
                    layout.flanked = true
                    p.buffs.target = p.buffs.target + target - offset
                    return target
                end
                reserve(p, l, box.top + dy, r, box.bottom + dy, "buffs")
                first = last + 1
            end
        end
        -- Discard the partial plan; the nominal row is still reserved.
        p.count = count
    end
end

-- Fit the lower preset once for the available height. Neither live text
-- nor an active hold participates in the cache key. Keep custom anchors.
function KH:_hold_buffs(h, anchor, size, pad, lines)
    local interaction = self.hud and self.hud.interaction
    if not (interaction and interaction.lane_bottom and self.settings.enable_hud_foundation
            and (self.settings.enable_interaction_bar or self.settings.enable_subtitles)
            and not self._debug_preview_active and (anchor == 83 or anchor == 85)) then return end
    local lane = self._subtitle_lane
    local top, bottom = interaction:lane_bottom(h) + 4, h - FOOTER_INSET
    if lane and lane.parent == self._combat_parent then
        if (self.settings.subtitle_offset or 0) ~= 0 then
            bottom = lane.t - 2
        else
            local font = self.settings.subtitle_size or 20
            local padding = self.hud.subtitles.vertical_padding
            top = lane.t + (lane.b - lane.t) * (font + padding) / (2 * font + 4 + padding) + .25
        end
    end
    -- Keep icon centres stable when an extra label appears above the row.
    local room = bottom - top
    local art = size + pad
    local text_scale = math.min(1, room / (52 + art * .85))
    if text_scale >= .625 then
        local scale = math.min(1, (room - 52 * text_scale) / art)
        return bottom - (lines + 18) * text_scale - art * scale, scale, text_scale
    end
end

-- Buffs yield to crew and native obstacles first. Combat must clear the
-- painted row, not a future position. Only a movable score goes last.
function KH:ClassicOffset(key, w, h, x, y, width, height, band, lane_top)
    -- Don't collect native obstacles at all for an isolated pinned score.
    local fixed = key == "score" and self._fixed_score
    if fixed then
        fixed.left, fixed.top, fixed.right, fixed.bottom = x, y, x + width, y + height
        return 0
    end
    local p = placement(self, self._placement_time, w, h)
    if not p then return 0 end
    if band and band.valid then
        -- Crew clearance already moved the nominal row. Only guard against
        -- a subsequent obstacle pushing it back onto those same cards.
        reserve(p, band.x, band.body_y or band.y, band.x + band.w, band.y + band.h, "guard")
        for i = 1, band.count or 0 do
            local box = band[i]
            reserve(p, box.x, box.y, box.x + box.w, box.y + box.h, "guard")
        end
    end
    if lane_top then
        collect_guards(p)
        -- Width compression can shrink both art and timer after vertical
        -- sizing. Dock the measured row, not the uncompressed estimate.
        if (self.settings.subtitle_offset or 0) == 0 then
            lane_top = h - FOOTER_INSET - height
        end
        local dy = lane_top - y
        -- Reconstructing the bottom after scaling two labels can put a
        -- flush row one ULP inside the pinned score. Move the row itself
        -- into the existing caption gap; never relax the overlap test.
        local score = self._fixed_score
        if score then
            local excess = y + height + dy - score.top
            if excess > 0 and excess < 1e-8 then
                dy = dy - 1e-7
                lane_top = y + dy
            end
        end
        -- Only the default owned lane may extend over the row. The native
        -- presenter and explicit offsets remain ordinary obstacles.
        local anchored = self._subtitle_lane and self._subtitle_lane.parent == p.parent
            and (self.settings.subtitle_offset or 0) == 0
            and (not self._subtitle_bounds or self.hud.subtitles.active)
        if free(p, x, x + width, y, y + height, dy, nil, true, anchored) then
            -- Keep cards and notices out of the idle interaction slot too.
            if not p.hold then
                reserve(p, 0, h*.5 + 80, w, self.hud.interaction:lane_bottom(h) + 4, "action_lane")
            end
            reserve(p, x, lane_top, x + width, lane_top + height, "buffs")
            p.buff_box, p.fixed_buffs = p[p.count], true
            return move(p.buffs, p.t, dy, true)
        end
    end
    local track = p[key]
    local target = destination(p, x, x + width, y, y + height, track.target)
    local offset = move(track, p.t, target or 0, p.instant or (band and band.valid))
    if key == "buffs" then
        reserve(p, x, y + offset, x + width, y + height + offset, key)
        p.buff_box = p[p.count]
        -- Even a clear nominal row can leave no lane for the cards below
        -- the hold. Check native guards before trying a lateral move.
        if p.hold and p.page_bottom and (target ~= 0 or (self.settings.enable_killfeed and #self._kills > 0)) then
            collect_guards(p)
            local shift = page_flanks(p, offset, RENDER_CACHES.layout, p.buff_box)
            if shift then return shift end
        end
        if not target then
            return (p.hold and flank_buffs(p, offset)) or (p.chat and flank_buffs(p, offset, p.chat)) or offset
        end
    end
    return offset
end

-- Diesel setters may return nothing on success. Never commit a refused
-- translation or fade to the retained geometry cache.
local function apply_setter(fn, panel, ...)
    local ok, result = pcall(fn, panel, ...)
    return ok and result ~= false
end

local function translate_notice(view, dy)
    if view and not view.retiring and view.offset ~= dy and alive(view.panel) and alive(view.root)
            and view.root:child(view.key) == view.panel then
        local y = view.y + dy - view.offset
        if apply_setter(view.panel.set_position, view.panel, view.x - view.origin_x, y - view.origin_y) then
            view.y, view.offset = y, dy
        end
    end
end

function KH:animate_placement()
    local p = self._placement
    if not p or not p.moving or not self.settings.enable_killfeed then return end
    local t = game_time()
    if not t then return end
    local dy = sample(p.notices, t)
    translate_notice(self._feed_banner_view, dy)
    translate_notice(self._feed_medal_view, dy)
    p.moving = p.notices.start ~= nil
end

local function position_row(row, t, y)
    local rendered = y + (row.track and sample(row.track, t) or 0)
    if rendered ~= row.rendered then
        if not apply_setter(row.panel.set_position, row.panel, 0, rendered) then return false, rendered end
        row.rendered = rendered
    end
    row.y = y
    row.moving = row.animating or (row.track and row.track.start ~= nil)
    return true, rendered
end

local function present_row(row, t, full)
    local newest = row[row.count]
    local start = newest.kill.start_t
    local scroll = start and clamp((t - start) / C.KILL_SCROLL_TIME, 0, 1) or 1
    local y = row.target_y
    if row.return_t then
        local progress = clamp((t - row.return_t) / C.KILL_SCROLL_TIME, 0, 1)
        if progress < 1 then
            y = row.from_y + (y - row.from_y) * progress
        else
            row.return_t = nil
        end
    end
    row.animating = scroll < 1 or row.return_t ~= nil
    local positioned, rendered = position_row(row, t, y)
    if not positioned then return false, rendered end
    local x = newest.x + row.travel * (1 - scroll)
    if x ~= row.x then
        if not apply_setter(newest.panel.set_position, newest.panel, x, 0) then return false, rendered end
        row.x = x
    end
    local score_alpha = row.alpha * scroll
    if row.score and score_alpha ~= row.score_alpha then
        if not apply_setter(row.score.set_alpha, row.score, score_alpha) then return false, rendered end
        row.score_alpha = score_alpha
    end
    for slot = full and 1 or row.count, row.count do
        local card = row[slot]
        local alpha = card_opacity(card.kill, t, row.alpha)
        if slot == row.count then alpha = alpha * scroll end
        if card.alpha ~= alpha then
            if not apply_setter(card.panel.set_alpha, card.panel, alpha) then return false, rendered end
            card.alpha = alpha
        end
    end
    return true
end

-- A placement tween alone must not change the usual opacity cadence.
function KH:animate_killfeed()
    local row = self._killfeed_row
    if not self.settings or not self.settings.enable_killfeed or not alive(row.root)
            or not alive(row.panel) or not alive(row[row.count].panel)
            or (row.score and not alive(row.score)) then
        self:clear_killfeed_row()
        return
    end
    local t = game_time()
    if not t then return end
    if row.animating then
        present_row(row, t, false)
    else
        position_row(row, t, row.y)
    end
end

-- A medal and an announcement have independent queues. Keep at most one
-- settled surface for each, even if the last kill has already expired.
local function drop_announcement(self, key)
    return retire_surface(self, key, key)
end

function KH:clear_killfeed_announcements()
    self._notice_motion = nil
    drop_announcement(self, "_feed_banner_view")
    drop_announcement(self, "_feed_medal_view")
end

local combat_ink = Color(0.035, 0.06, 0.085)

-- Refit only when the text or its available space changes. Remember a
-- reduction on the owned view so the next label starts at nominal size.
local function fit_ink(title, size, w, h, restore)
    if title and title.text_rect then
        if restore and title:set_font_size(size) == false then return end
        local ok, _, _, tw, th = pcall(title.text_rect, title)
        if ok and type(tw) == "number" and type(th) == "number" and tw > 0 and th > 0 then
            local shrunk = false
            if title.set_font_size and (tw > w or th > h) then
                local fitted = math.max(1, math.floor(size * math.min(w / tw, h / th) * .98))
                if title:set_font_size(fitted) == false then return end
                shrunk = true
                local measured, _, _, width = pcall(title.text_rect, title)
                tw = measured and type(width) == "number" and width or tw * fitted / size
            end
            return math.min(w, math.ceil(tw + .5)), shrunk
        end
    end
    return w
end

local function capitals(label)
    return utf8 and utf8.to_upper and utf8.to_upper(label) or string.upper(label)
end

-- Keep the original label on the card: the player can switch styles mid-award.
local function facet_title(panel, label, font, size, x, y, w, h, alpha, layer, align)
    local title = panel:text({text=capitals(label), font=font, font_size=size, color=Color.white,
        align=align or "center", vertical="center", wrap=false, x=x, y=y, w=w, h=h, alpha=alpha, layer=layer})
    return title, fit_ink(title, size, w, h)
end

-- Tint both the fill and its glow; Diesel can couple RGB and opacity.
local function tint(node, color, alpha)
    return node and node:set_color(color) ~= false and node:set_alpha(alpha) ~= false
end

-- From the fourth kill on the filled arrow bank is invariant. Retarget
-- its owned primitives instead of mounting new faces on every hit.
local function update_bank(v, count, label, color, accent)
    if v.label ~= label then
        if v.title:set_text(capitals(label)) == false then return false end
        local ink, shrunk = fit_ink(v.title, v.font_size, v.text_w, v.h, v.title_shrunk)
        if not ink then return false end
        v.title_shrunk = shrunk
    end
    if v.color ~= color then
        if not tint(v.left_tip, color, 1) or not tint(v.right_tip, color, 1) then return false end
        for i = 1, #v.bank, 2 do
            if not tint(v.bank[i], accent, v.bank[i+1]) then return false end
        end
        if not tint(v.flash, accent, 0) then return false end
        v.flash_alpha = 0
    end
    if count >= 25 and not v.rim then
        local gold = RENDER_CACHES.combo_colors[10]
        local width = v.slant + v.edge * .2
        if not KH.DrawCombatFacet(v.panel, v.origin_x, v.origin_y, width, v.h, v.slant, gold, 1, 105, v)
                or not KH.DrawCombatFacet(v.panel, v.origin_x + v.w - v.edge - v.slant, v.origin_y,
                    width, v.h, v.slant, gold, 1, 105, v) then return false end
        v.rim = true
    end
    v.count, v.label, v.color = count, label, color
    return true
end

-- Qualify the entire owned view before retinting any persistent arrow.
-- The numeric slots hold only fallback rectangles without atlas receipts.
local function notice_intact(view)
    if not alive(view.title) or view.bank and not alive(view.flash)
            or view.emblem and not alive(view.emblem) then return false end
    for i = 1, #view do
        if not alive(view[i]) then return false end
    end
    return not view.marks or KH.hud.runtime:marks_valid(view.marks)
end

-- During the scale-in, draw on the regular canvas. Once settled, all
-- primitives share a single opacity, including gradients and text glow.
-- An unchanged view returns no drawing target: only its fade may change.
-- Only a newly mounted surface returns an owner. In particular, transient
-- drawing after a failed removal must never attach to the retiring view.
local function announcement_target(self, key, canvas, card, label, font, color,
        x, y, w, h, size, intro, alpha, style, bank_accent)
    local root = self._combat_root
    local view = self[key]
    if intro < 1 or canvas ~= self._panel or not root or not alive(root) or not root.child then
        if view and not drop_announcement(self, key) then return end
        return canvas, alpha
    end
    local icon = card.icon
    if view and not view.retiring and view.root == root and view.card == card
            and view.font == font and view.size == size and view.w == w and view.h == h
            and view.style == style and view.kind == card.kind
            and view.multi == card.multikill_style and view.icon_color == card.icon_color
            and same_icon(view, icon) and alive(view.panel) and root:child(key) == view.panel
            and notice_intact(view)
            and ((view.label == label and view.color == color and view.count == card.count)
                or (bank_accent and view.bank and (not view.rim or card.count >= 25)
                    and apply_setter(update_bank, view, card.count, label, color, bank_accent))) then
        if view.x ~= x or view.y ~= y then
            if not apply_setter(view.panel.set_position, view.panel, x - view.origin_x, y - view.origin_y) then
                if not drop_announcement(self, key) then return end
                return canvas, alpha
            end
            view.x, view.y, view.motion_x = x, y, 0
        end
        if not style and view.alpha ~= alpha then
            if not apply_setter(view.panel.set_alpha, view.panel, alpha) then
                if not drop_announcement(self, key) then return end
                return canvas, alpha
            end
            view.alpha = alpha
        end
        return
    end
    if view and not drop_announcement(self, key) then return end
    -- Full canvas dimensions preserve overhanging chevrons, glow and brackets.
    local surface = child_panel(root, 0, 0, self._combat_width, self._combat_height, key)
    if not surface then return canvas, alpha end
    if not apply_setter(surface.set_alpha, surface, alpha) then
        self[key] = {root = root, panel = surface, cleared = true}
        drop_announcement(self, key)
        return canvas, alpha
    end
    self[key] = {
        root = root, panel = surface, card = card, label = label, font = font, style = style,
        color = color, size = size, x = x, y = y, w = w, h = h, alpha = alpha,
        kind = card.kind, count = card.count, multi = card.multikill_style,
        icon_color = card.icon_color, origin_x = x, origin_y = y, key = key, offset = 0, keep_rects = true,
    }
    remember_icon(self[key], icon)
    return surface, 1, self[key]
end

-- A unit pulse peaks halfway through the animation, independent of the
-- host's angle convention (degrees in Diesel, radians in stock Lua).
local function combat_pulse(progress)
    return 4 * progress * (1 - progress)
end

-- No coroutine, no tween queue. Sample the producer's game clock, including
-- a late first draw or the return from a higher priority announcement.
local function notice_step(v, t)
    local age = math.max(0, t - v.start)
    local remaining = v.deadline - t
    local u = math.min(age / .14, 1)
    local n = v.count or 0
    local dx = -(1-u)^2 * math.min(8, v.w * .03)
    if n >= 6 and age < .2 then dx = dx + combat_pulse(age / .2) * math.min(3, v.w * .012) end
    local alpha = v.opacity * (.32 + .68 * u) * clamp(remaining / v.fade, 0, 1)
    if dx ~= v.motion_x and v.panel:set_position(v.x - v.origin_x + dx, v.y - v.origin_y) ~= false then
        v.motion_x = dx
    end
    if alpha ~= v.alpha and v.panel:set_alpha(alpha) ~= false then v.alpha = alpha end
    local span = n >= 6 and .24 or .14
    if v.flash then
        local progress = math.min(age / span, 1)
        local power = 0
        if age < span then
            if n < 6 then power = .15 * combat_pulse(progress)
            elseif n < 8 then power = .34 * combat_pulse(progress)
            elseif n < 10 then power = .48 * math.max(0, 1 - age / .095)
            else power = .38 * (1 - progress)^2 end
        end
        if power ~= v.flash_alpha and v.flash:set_alpha(power) ~= false then v.flash_alpha = power end
        if power > 0 then
            local width = v.w - 2 * (v.edge + v.slant)
            local sweep = n == 6 or n == 7
            local length = sweep and width * .23 or width
            local x = v.origin_x + v.edge + v.slant + (width - length) * progress
            if (x ~= v.flash_x or length ~= v.flash_width) and v.flash.set_shape
                    and v.flash:set_shape(x, v.origin_y, length, v.h) ~= false then
                v.flash_x, v.flash_width = x, length
            end
        end
    end
    return age < span or remaining <= v.fade and remaining > 0
end

local function sample_notice(hud, v, t)
    if not v or not v.style or v.retiring or v.root ~= hud._combat_root
            or not alive(v.root) or not alive(v.panel) or v.root:child(v.key) ~= v.panel
            or v.flash and not alive(v.flash) then return end
    local ok, moving = pcall(notice_step, v, t)
    if not ok then drop_announcement(hud, v.key); return end
    v.moving = moving
    return moving
end

function KH:animate_notices()
    local t = game_time()
    if not t or not self.settings.enable_killfeed then self._notice_motion = nil; return end
    local b, m = self._feed_banner_view, self._feed_medal_view
    local banner = b and b.moving and sample_notice(self, b, t)
    local medal = m and m.moving and sample_notice(self, m, t)
    self._notice_motion = banner or medal
end

local function present_notice(hud, v, t, alpha, start, deadline, fade)
    if not v or v.retiring then return end
    v.start, v.deadline = start or t, deadline or math.huge
    v.opacity, v.fade = alpha, fade
    if sample_notice(hud, v, t) then hud._notice_motion = true end
end

function KH:render_feed_banner(panel, t, alpha, size, block_center, block_top, banner_w, banner_h)
    local special_banner, combo = self._special_kill_banner, self._kill_combo
    local special_banner_active = special_banner ~= nil
    local remaining = special_banner_active
        and (special_banner.preview
            and KH.SPECIAL_KILL_BANNER_DURATION
            or special_banner.t_end - t)
        or (combo.preview
            and KH.KILL_COMBO_WINDOW
            or combo.last_t + KH.KILL_COMBO_WINDOW - t)
    if remaining <= 0 then return drop_announcement(self, "_feed_banner_view") end
    local updated_t = special_banner_active
        and special_banner.started_t
        or combo.updated_t
    local intro = clamp((t - (updated_t or t)) / 0.15, 0, 1)
    local fade_out = clamp(remaining / 0.35, 0, 1)
    local banner_alpha = alpha * fade_out
    local facets = self.settings.combat_style == 2
    local scale = facets and 1 or 1 + (1 - intro) * 0.06
    local bw = banner_w * scale
    local bh = banner_h * scale
    local bx = block_center - bw * 0.5
    local by = block_top - (bh - banner_h) * 0.5
    local color = special_banner_active
        and (special_banner.color or KH.HUD_ACCENT_COLOR)
        or combo_color(combo.count)

    local label = special_banner_active
        and special_banner.label
        or combo.label
        or combo_label(combo.count, combo.label_variant)
    local font = tweak_data.menu.pd2_large_font or "fonts/font_large_mf"
    local platinum = not special_banner_active and combo.count >= 25
    local accent = platinum and RENDER_CACHES.combo_colors[10] or color
    local bank_accent = facets and not special_banner_active and combo.count >= 4 and accent
    local view
    panel, banner_alpha, view = announcement_target(self, "_feed_banner_view", panel,
        special_banner or combo, label, font, color, bx, by, bw, bh, size, facets and 1 or intro,
        banner_alpha, facets, bank_accent)
    if not panel then return end
    if panel == self._panel then self._transient_dirty = true end

    if facets then
        local slant = math.min(bh * .24, bw * .045)
        local edge = math.min(bh * .55, bw * .095)
        local v = view
        KH.DrawCombatFacet(panel, bx, by, bw, bh, slant, combat_ink, banner_alpha * .94, 103, v)
        local left = KH.DrawCombatFacet(panel, bx, by, edge + slant, bh, slant, color, banner_alpha, 104, v)
        local right = KH.DrawCombatFacet(panel, bx + bw - edge - slant, by, edge + slant, bh, slant, color, banner_alpha, 104, v)
        if platinum then
            KH.DrawCombatFacet(panel, bx, by, edge * .2 + slant, bh, slant, accent, banner_alpha, 105, v)
            KH.DrawCombatFacet(panel, bx + bw - edge - slant, by, edge * .2 + slant, bh, slant, accent, banner_alpha, 105, v)
        end
        if v and bank_accent then
            v.bank, v.left_tip, v.right_tip = {}, left, right
            v.slant, v.edge, v.rim = slant, edge, platinum or nil
            v.flash = panel:rect({x=bx+edge+slant, y=by, w=bw-2*(edge+slant), h=bh,
                color=accent, alpha=0, layer=104})
            v.flash_alpha = 0
        end
    else
        KH.DrawTacticalFrame(panel, bx, by, bw, bh, accent, banner_alpha, 103, KH.BANNER_FRAME_STYLE)
    end

    local multikill_style = not special_banner_active or special_banner.multikill_style == true
    local arrow_group_w = multikill_style
        and C.MULTIKILL_CHEVRON_GROUP_W or C.SPECIAL_CHEVRON_GROUP_W
    local arrow_margin = multikill_style
        and C.MULTIKILL_CHEVRON_MARGIN or C.SPECIAL_CHEVRON_MARGIN
    if facets and multikill_style then
        -- Reserve only the three painted arrows, leaving room for long names.
        arrow_margin = C.SPECIAL_CHEVRON_MARGIN
        arrow_group_w = C.FACET_MULTIKILL_SLOTS * (C.MULTIKILL_CHEVRON_W + C.MULTIKILL_CHEVRON_GAP)
            - C.MULTIKILL_CHEVRON_GAP
    end
    arrow_margin, arrow_group_w = math.ceil(arrow_margin * C.scale), arrow_group_w * C.scale
    if facets then
        arrow_margin = math.ceil(math.min(bh * .55, bw * .095) + math.min(bh * .24, bw * .045) * .5 + 2)
    end
    local arrow_reserved = math.ceil(arrow_margin + arrow_group_w + C.BANNER_CHEVRON_TEXT_GAP * C.scale)
    local arrow_y = by + bh * 0.5
    local left_arrow_x = bx + arrow_margin
    local right_arrow_x = bx + bw - arrow_margin - arrow_group_w

    if bw < arrow_reserved * 2 + 24 then
        arrow_reserved = 6
    elseif not multikill_style then
        draw_chevrons(panel, left_arrow_x, arrow_y, 1, color, banner_alpha, 106, nil, view)
        draw_chevrons(panel, right_arrow_x, arrow_y, -1, color, banner_alpha, 106, nil, view)
    else
        local filled = special_banner_active and C.MULTIKILL_CHEVRON_SLOTS
            or multikill_chevron_fill(combo.count)
        draw_multikill_chevrons(
            panel, left_arrow_x, arrow_y, 1, accent, banner_alpha, 106, filled, view
        )
        draw_multikill_chevrons(
            panel, right_arrow_x, arrow_y, -1, accent, banner_alpha, 106, filled, view
        )
    end

    local text_x = bx + arrow_reserved
    local text_w = math.max(1, bw - arrow_reserved * 2)
    local font_size = snap(math.max(17, 23 * banner_h / 44))
    if special_banner_active and special_banner.multikill_style then
        font_size = math.min(font_size, math.max(1, math.floor(
            text_w / math.max(1, approximate_text_width(label, 1)))))
    end
    local title, _, shrunk
    if facets then
        title, _, shrunk = facet_title(panel, label, font, font_size, text_x, by, text_w, bh, banner_alpha, 107)
    else
        title = draw_glowing_text(panel, label, font, font_size, color,
            text_x, by, text_w, bh, banner_alpha, 106)
    end
    if view then
        view.title, view.font_size, view.text_w, view.title_shrunk = title, font_size, text_w, shrunk
    end
end

-- Hybrid medal: the bevel belongs to the pictogram alone. Set the title
-- against the right edge, then bring the pictogram up to the actual ink.
local function hybrid_medal(panel, card, font, x, y, w, h, color, alpha, view)
    local wing = math.min(h * 1.3, w * .32)
    local slant = math.min(h * .27, wing * .28)
    local gap = math.min(8, w * .04)
    local budget = math.max(1, w - wing - gap)
    local title, ink = facet_title(panel, card.label, font, snap(math.max(15, h * .58)),
        x + w - budget, y, budget, h, alpha, 105, "right")
    if not (ink and ink < budget and title and title.set_shape
            and title:set_shape(x + w - ink, y, ink, h) ~= false) then
        ink = budget
    end
    local left = x + w - ink - gap - wing
    KH.DrawCombatFacet(panel, left, y, wing, h, slant, color, alpha, 101, view)
    local icon = card.icon
    if icon and icon.texture then
        local size = math.min(h * .65, wing - 2 * slant)
        local bmp = panel:bitmap({texture=icon.texture, texture_rect=icon.rect, layer=104,
            w=size, h=size, x=left + (wing-size)*.5, y=y + (h-size)*.5})
        if view then view.emblem = bmp end
        if bmp then
            tint(bmp, combat_ink, alpha)
            if icon.rotation then bmp:set_rotation(icon.rotation) end
        end
    else
        -- Weapon streaks have no event texture. Keep the rank motif inside
        -- their own tile rather than bookending a second banner.
        local step = (wing - slant * 2) / 3
        for i = 0, 2 do
            KH.DrawCombatMark(panel, "arrow_r", left + slant + step*i, y + h*.29,
                step*.83, h*.42, 0, combat_ink, alpha, 104, view)
        end
    end
    if view then view.title = title end
end

function KH:render_feed_medal(panel, t, alpha, size, block_center, medal_y, base_banner_w, medal_h)
    local medal_card = self._medal_card
    local remaining = medal_card.preview
        and KH.MEDAL_CARD_DURATION
        or medal_card.t_end - t
    if remaining <= 0 then return drop_announcement(self, "_feed_medal_view") end
    local intro = clamp((t - (medal_card.started_t or t)) / 0.15, 0, 1)
    local fade_out = clamp(remaining / 0.3, 0, 1)
    local medal_alpha = alpha * fade_out
    local facets = self.settings.combat_style == 2
    local scale = facets and 1 or 1 + (1 - intro) * 0.05
    local mw = base_banner_w * scale
    local mh = medal_h * scale
    local mx = block_center - mw * 0.5
    local my = medal_y - (mh - medal_h) * 0.5
    local medal_color = medal_card.color or KH.HUD_ACCENT_COLOR

    local font = tweak_data.menu.pd2_medium_font or "fonts/font_medium_mf"
    local view
    panel, medal_alpha, view = announcement_target(self, "_feed_medal_view", panel,
        medal_card, medal_card.label, font, medal_color, mx, my, mw, mh, size, facets and 1 or intro, medal_alpha, facets)
    if not panel then return end
    if panel == self._panel then self._transient_dirty = true end

    if facets then
        return hybrid_medal(panel, medal_card, font, mx, my, mw, mh, medal_color, medal_alpha, view)
    end
    local icon = medal_card.icon
    local content_padding = math.floor(math.min(KH.MEDAL_CONTENT_PADDING, mw * .1))
    KH.DrawMedalFrame(panel, mx, my, mw, mh, medal_color, medal_alpha, 101)
    if medal_card.kind == KH.MEDAL_KIND_WEAPON_STREAK and mw >= 120 then
        content_padding = (KH.MEDAL_CHEVRON_MARGIN
            + KH.MEDAL_CHEVRON_GROUP_W
            + KH.MEDAL_CHEVRON_TEXT_GAP) * C.scale
        local arrow_y = my + mh * 0.5
        draw_chevrons(
            panel,
            mx + KH.MEDAL_CHEVRON_MARGIN * C.scale,
            arrow_y,
            1,
            medal_color,
            medal_alpha,
            104,
            KH.MEDAL_CHEVRON_STYLE, view
        )
        draw_chevrons(
            panel,
            mx + mw - (KH.MEDAL_CHEVRON_MARGIN + KH.MEDAL_CHEVRON_GROUP_W) * C.scale,
            arrow_y,
            -1,
            medal_color,
            medal_alpha,
            104,
            KH.MEDAL_CHEVRON_STYLE, view
        )
    end

    local font_size = snap(math.max(15, 20 * medal_h / 39))
    local text_x = mx + content_padding
    local text_w = math.max(1, mw - content_padding * 2)

    if icon and icon.texture then
        local icon_size = clamp(
            mh * KH.MEDAL_ICON_H_RATIO, KH.MEDAL_ICON_MIN * C.scale, KH.MEDAL_ICON_MAX * C.scale
        )
        icon_size = math.min(icon_size, mw * .35)
        local reserved = icon_size + KH.MEDAL_ICON_TEXT_GAP
        text_x = text_x + reserved
        text_w = math.max(1, text_w - reserved)
        local label_w = math.min(text_w, approximate_text_width(medal_card.label, font_size))
        local icon_x = text_x + (text_w - label_w) * 0.5 - reserved
        local params = {
            layer   = 104,
            w       = icon_size,
            h       = icon_size,
            x       = icon_x,
            y       = my + (mh - icon_size) * 0.5,
            texture = icon.texture,
        }
        if icon.rect then
            params.texture_rect = icon.rect
        end

        local bmp = panel:bitmap(params)
        if view then view.emblem = bmp end
        bmp:set_color(medal_card.icon_color or medal_color)
        bmp:set_alpha(medal_alpha)
        if icon.rotation then
            bmp:set_rotation(icon.rotation)
        end
    end

    local title = draw_glowing_text(panel, medal_card.label, font, font_size, medal_color,
        text_x, my, text_w, mh, medal_alpha, 104)
    if view then view.title = title end
end

-- Only on a compressed mount. Search byte indices, never cut a UTF-8 sequence.
local function fit_card_name(node, text, width)
    local lo, hi, best = 0, #text - 1, nil
    while lo <= hi do
        local mid = math.floor((lo + hi) / 2)
        local last = mid
        while last > 0 and text:byte(last + 1) >= 128 and text:byte(last + 1) < 192 do
            last = last - 1
        end
        local candidate = text:sub(1, last) .. "..."
        node:set_text(candidate)
        local _, _, measured = node:text_rect()
        if measured <= width then
            lo, best = mid + 1, candidate
        else
            hi = mid - 1
        end
    end
    node:set_text(best or ".")
end

-- One card origin for both the idle detection meter and the painted row.
local function feed_top(h, size, radius, item_h, medal)
    local preferred = h * .5 + clamp(radius * .55, 70, 160)
    return math.max(0, math.min(h - item_h - 16, preferred
        + math.max(38, size + 8) + KH.BANNER_FRAME_EXTENSION + C.KILLFEED_FRAME_CLEARANCE
        + (medal and KH.MEDAL_ROW_GAP or 0)))
end

-- The meter belongs to the foundation, not the killfeed. Follow the actual
-- sample during card movement, including a subtitle-induced displacement.
-- Only inspect the small set of rectangles already reserved by this draw.
function KH:suspicion_top(parent, w, h, width, height)
    local settings, row = self.settings, self._killfeed_row
    local top
    if settings.enable_killfeed and row and not row.retiring and row.w == w and row.h == h then
        if self._combat_parent ~= parent then return end
        if row.rendered and row.rendered > h * .5 then top = row.rendered end
    end
    local p = self._placement
    if not (p and p.ready and p.parent == parent and p.w == w and p.h == h) then p = nil end
    if not top then
        local size = clamp(settings.icon_size or 32, 32, 40)
        local radius = clamp(settings.circle_radius or 250, 128, 291)
        local item_h = clamp(size * .72 + 6, 28, 42) * ((size - 1) / size)
        top = feed_top(h, size, radius, item_h, false)
    end
    local hold = hold_lane(self, parent, w, h)
    if hold then top = math.min(top, hold.prompt_top) end
    local y = math.floor(top - height - METER_GAP)
    if settings.enable_interaction_bar and self.hud and self.hud.interaction then
        y = math.min(y, math.ceil(h * .5 + METER_TOP))
    end
    if p then
        local left, right = (w - width) * .5, (w + width) * .5
        -- Include the immediate-mode cards and any overlapping medal. Never
        -- send the meter through a caption, buff or the centre of the sight.
        for i = 1, p.count do
            local a = p[i]
            if a.kind ~= "cards" and overlaps(a, left, right, y, y + height + 4) then
                y = math.floor(a.top - height - METER_GAP)
            elseif not row and a.kind == "cards" and a.top > h * .5 then
                y = math.min(y, math.floor(a.top - height - METER_GAP))
            end
        end
        if y < top - height - METER_GAP - 1 then
            for i = 1, p.count do
                if overlaps(p[i], left, right, y, y + height) then return end
            end
        end
    elseif self._subtitle_bounds and subtitle_owner and subtitle_owner == managers.hud
            and uses_stock_presenter(subtitle_owner) then
        -- No combat content: use this page's projection, not the last draw's
        -- reservations. A presenter change above may have cleared the page.
        local page = self._subtitle_bounds
        if page and page.parent == parent and page:intersects((w - width) * .5, y, width, height + 4) then
            y = math.floor(page.t - height - METER_GAP)
        end
    end
    if y >= h * .5 + METER_TOP and y + height < h - 16 then return y end
end

-- The two sight lanes have independent anchors. Reserve a fixed envelope,
-- not the current text width, card count, or position inside an entrance.
local function sight_lane(hud, p, left, right, top, bottom)
    if not p then return 0 end
    -- On a narrow surface a full-height lane beside the meter can be
    -- smaller than the badge. Keep the reticle clear and use the space
    -- above the earliest possible reading, including during a hold.
    local above = p.meter_half and left < p.w*.5 + p.meter_half and right > p.w*.5 - p.meter_half
    local shift = above and math.min(0, math.floor(p.h*.5 + METER_TOP - 4 - bottom)) or 0
    top, bottom = top + shift, bottom + shift
    if p.native and p.hud._hud_interaction then collect_guards(p) end
    if p.eye then
        local ok, _, upper, lower = pcall(top_clear_of_suspicion, p.eye,
            hud._combat_root or hud._panel, p.h, left, top, right-left, bottom-top, 0)
        if ok and upper then reserve(p, left, upper, right, lower, "eye") end
    end
    local buffs, layout = p.buff_box, RENDER_CACHES.layout
    if buffs and not p.fixed_buffs and not layout.flanked and overlaps(buffs, left, right, top, bottom) then
        -- Cells are still pending. Yield the whole row, never a single icon.
        local dy = math.ceil(bottom + 5 - buffs.top)
        if not free(p, buffs.left, buffs.right, buffs.top, buffs.bottom, dy, buffs) then
            dy = math.floor(top - 5 - buffs.bottom)
        end
        if free(p, buffs.left, buffs.right, buffs.top, buffs.bottom, dy, buffs) then
            layout.offset = layout.offset + dy
            p.buffs.target, p.buffs.start = layout.offset, nil
            buffs.top, buffs.bottom = buffs.top + dy, buffs.bottom + dy
        end
    end
    local parts = p.parts
    parts.count = 0
    reserve(parts, left, top, right, bottom, above and "above_meter" or "sight")
    return shift + (destination(p, left, right, top, bottom, nil, parts) or 0)
end

local function sight_gutter(p, required)
    local gap = p.meter_half + 4
    return math.floor(p.w * .5 - gap) >= required and gap or 68
end

local function sight_notices(hud, panel, p, t, alpha, w, h, size, radius, banner, medal)
    local unit = math.min(h / 1080, w / 1280)
    local scale = clamp(unit, .60, 1) * (size - 1) / 31
    local frame = hud.settings.combat_style == 2 and 0 or KH.BANNER_FRAME_EXTENSION
    local edge = math.max(math.min(snap(w * .44), 64), snap(w * .5 - math.max(70, 193 * unit)) - frame)
    if p and p.meter_half then
        edge = math.min(edge, math.floor(w * .5 - sight_gutter(p, 120 + 16 + frame) - frame))
    end
    local width = math.max(1, math.min(snap(248 * scale), edge - 16 - frame))
    local bh, mh = snap(41 * scale), snap(36 * scale)
    local gap = snap(5 * unit) + frame * 2
    local x = edge - width * .5
    local y = clamp(snap(h * .5 + 35 * unit + (radius - 250) * .55),
        frame + 5, h - bh - mh - gap - frame - 6)
    local my = y + bh + gap
    local left, right = edge - width - 9 - frame, edge + 4 + frame
    local dy = sight_lane(hud, p, left, right, y-frame-2, my+mh+frame+2)
    y, my = y + dy, my + dy
    if p then
        p.moving, p.notices.start, p.notices.target = false, nil, 0
        if banner then reserve(p, left, y-frame, right, y+bh+frame, "banner") end
        if medal then reserve(p, left, my-frame, right, my+mh+frame, "medal") end
    end
    if banner then
        hud:render_feed_banner(panel, t, alpha, size, x, y, width, bh)
        local special, combo = hud._special_kill_banner, hud._kill_combo
        local card = special or combo
        local deadline
        if not card.preview then deadline = special and special.t_end or combo.last_t + KH.KILL_COMBO_WINDOW end
        present_notice(hud, hud._feed_banner_view, t, alpha, card.started_t or card.updated_t, deadline, .35)
    end
    if medal then
        hud:render_feed_medal(panel, t, alpha, size, x, my, width, mh)
        local card = hud._medal_card
        present_notice(hud, hud._feed_medal_view, t, alpha, card.started_t, card.t_end, .3)
    end
end

-- Compact feed. Retain one score, one target line and at most one badge.
-- Lifetime and points always belong to the producer, never to a tween.
do
local NAME = "kyohud_impact"
local ORANGE = Color(1, 160/255, 30/255)
local SKULL = "guis/textures/pd2/cn_miniskull"

function KH:clear_dynamic_feed()
    return retire_surface(self, "_dynamic_feed", NAME)
end

local function text(panel, font, size, color, x, y, w, h, layer)
    return panel:text({text="", font=font, font_size=size, color=color, align="left",
        vertical="center", wrap=false, word_wrap=false, x=x, y=y, w=w, h=h, layer=layer})
end

-- When no texture is available, all five pieces inherit the multiplier's
-- opacity. On the shared canvas they must instead fade individually.
local function skull(v, panel, x, y, size)
    if KH.has_texture(SKULL) then
        local ok, node = pcall(panel.bitmap, panel, {texture=SKULL, texture_rect={0,0,12,16},
            x=x, y=y, w=size*.75, h=size, color=Color.white, layer=105})
        if ok and node then return node end
    end
    local u = size / 12
    local crown = panel:rect({x=x+u, y=y, w=u*7, h=u*7, color=Color.white, layer=105})
    v.cheeks = panel:rect({x=x, y=y+2*u, w=u*9, h=u*5, color=Color.white, layer=105})
    v.jaw = panel:rect({x=x+2*u, y=y+7*u, w=u*5, h=3*u, color=Color.white, layer=105})
    v.left_eye = panel:rect({x=x+u, y=y+4*u, w=u*2, h=u*2, color=combat_ink, layer=106})
    v.right_eye = panel:rect({x=x+6*u, y=y+4*u, w=u*2, h=u*2, color=combat_ink, layer=106})
    if not (v.cheeks and v.jaw and v.left_eye and v.right_eye) then return end
    return crown
end

local function build(v)
    local panel, k, w = v.panel, v.scale, v.width
    local x, y = v.x0, v.y0
    v.line = v.flat and panel or child_panel(panel, 0, v.line_y, v.room, v.line_h, "target")
    if not v.line then return false end
    local line_y = v.flat and y + v.line_y or 0
    v.total = text(panel, v.large, v.score_size, ORANGE, x, y, w, v.top_h, 104)
    v.track = panel:rect({x=x, y=y+v.rail, w=w, h=math.max(2, 4*k),
        color=combat_ink, alpha=.86, layer=101})
    v.fill = panel:rect({x=x, y=y+v.rail, w=w, h=math.max(1, 2*k), color=ORANGE, layer=102})
    v.title = text(v.line, v.medium, v.name_size, Color.white, x, line_y, w, v.line_h, 104)
    v.gain = text(v.line, v.medium, v.name_size, KH.HUD_ACCENT_COLOR, x, line_y, w, v.line_h, 104)
    v.drawn_size, v.filled = v.score_size, w
    v.name_color, v.gain_color = Color.white, KH.HUD_ACCENT_COLOR
    return v.total and v.track and v.fill and v.title and v.gain
end

local function badge(v, count, accent)
    if count < 2 then
        if v.badge and v.count >= 2 and v.badge:set_alpha(0) == false then return false end
        return true
    end
    local k = v.scale
    if not v.badge then
        local bw, bh = 76*k, 32*k
        local bx, by = v.width - bw + 5*k, v.top_h - bh - 3*k
        local panel = v.flat and v.panel or child_panel(v.panel, bx, by, bw, bh, "multiplier")
        if not panel then return false end
        v.badge, v.bx, v.by = panel, bx, by
        local x, y = v.flat and v.x0 + bx or 0, v.flat and v.y0 + by or 0
        v.face = KH.DrawCombatFacet(panel, x, y, bw, bh, 8*k, combat_ink, .94, 102, v)
        v.rim = KH.DrawCombatFacet(panel, x, y, 13*k, bh, 8*k, accent, 1, 103, v)
        v.skull = skull(v, panel, x+13*k, y+5*k, 22*k)
        v.counter = text(panel, v.medium, snap(21*k), Color.white, x+33*k, y, 35*k, bh, 105)
        if not (v.face and v.rim and v.skull and v.counter) then return false end
    else
        if v.count < 2 and v.badge:set_alpha(1) == false then return false end
        if (v.count < 2 or accent ~= v.accent) and not tint(v.rim, accent, 1) then return false end
    end
    if count ~= v.count then
        if v.counter:set_text("×"..tostring(count)) == false then return false end
        local ink, shrunk = fit_ink(v.counter, snap(21*k), 35*k, 32*k, v.counter_shrunk)
        if not ink then return false end
        v.counter_shrunk = shrunk
    end
    return true
end

local function pictogram(v, icon, accent)
    local bmp = v.pictogram
    if not icon or not icon.texture then
        if bmp and v.icon and bmp:set_alpha(0) == false then return end
        v.icon = nil
        return 0
    end
    local k = v.scale
    local size = 23*k
    if not bmp then
        bmp = v.line:bitmap({texture=icon.texture, texture_rect=icon.rect, layer=104,
            x=v.x0, y=(v.flat and v.y0+v.line_y or 0) + (v.line_h-size)*.5, w=size, h=size})
        if not bmp then return 0 end
        v.pictogram = bmp
    elseif not same_icon(v, icon) then
        local r = icon.rect
        if r then
            if bmp:set_image(icon.texture, r[1], r[2], r[3], r[4]) == false then return end
        elseif bmp:set_image(icon.texture) == false then return end
    end
    if v.rotation ~= icon.rotation and bmp:set_rotation(icon.rotation or 0) == false then return end
    if (not v.icon or v.accent ~= accent) and not tint(bmp, accent, 1) then return end
    v.u = nil
    remember_icon(v, icon)
    return size + 6*k
end

local function sync(v, entry, value, count)
    local accent = entry_color(entry)
    local k = v.scale
    if not badge(v, count, accent) then return false end
    local resized = (count >= 2) ~= (v.count >= 2)
    if value ~= v.value or resized or not v.entry then
        local width = count >= 2 and v.bx - 6*k or v.width
        local score = value and format_kill_score(value) or ""
        if resized and v.total:set_shape(v.x0, v.y0, width, v.top_h) == false then return false end
        if score ~= (v.score_text or "") and v.total:set_text(score) == false then return false end
        v.peak_size = v.score_size
        if score ~= "" then
            if v.drawn_size ~= v.score_size then
                if v.total:set_font_size(v.score_size) == false then return false end
                v.drawn_size = v.score_size
            end
            local _, _, tw, th = v.total:text_rect()
            if tw > width or th > v.top_h then
                v.peak_size = math.max(1, math.floor(v.score_size * math.min(width/tw, v.top_h/th) * .98))
            end
        end
        v.score_text, v.value = score, value
    end
    local name = entry_name(entry)
    local gain = entry.score_text or ""
    local offset = pictogram(v, card_icon(entry), accent)
    if not offset then return false end
    local gain_color = entry.score and entry.score < 0 and RENDER_CACHES.killfeed_negative_score_color or accent
    local title_color = entry.special_kind and accent or entry.stealth and KH.STEALTH_KILLFEED_COLOR or Color.white
    if v.name_color ~= title_color and not tint(v.title, title_color, 1) then return false end
    if v.gain_color ~= gain_color and not tint(v.gain, gain_color, 1) then return false end
    if name ~= v.name or gain ~= v.gain_text or offset ~= v.inset then
        -- Only the gain's measured width and the icon inset affect the
        -- name budget. The gain itself does not depend on the name.
        local gap = gain ~= "" and 9*k or 0
        local gain_w, name_w = v.gain_w, v.name_w
        if gain ~= v.gain_text then
            if (gain ~= "" or v.gain_text) and v.gain:set_text(gain) == false then return false end
            gain_w = 0
            if gain ~= "" then
                gain_w, v.gain_shrunk = fit_ink(v.gain, v.name_size, v.room*.35, v.line_h, v.gain_shrunk)
                if not gain_w then return false end
            end
        end
        local budget = math.max(1, v.room - offset - gap - gain_w - 8*k)
        if name ~= v.name and v.title:set_text(name) == false then return false end
        if name ~= v.name or budget ~= v.name_budget then
            name_w, v.name_shrunk = fit_ink(v.title, v.name_size, budget, v.line_h, v.name_shrunk)
            if not name_w then return false end
        end
        local y = v.flat and v.y0 + v.line_y or 0
        if offset ~= v.inset or name_w ~= v.name_w then
            if v.title:set_shape(v.x0 + offset, y, name_w, v.line_h) == false then return false end
        end
        local gain_x = v.x0 + offset + name_w + gap
        if gain_x ~= v.gain_x or gain_w ~= v.gain_w then
            if v.gain:set_shape(gain_x, y, gain_w, v.line_h) == false then return false end
        end
        v.name_budget, v.name_w, v.gain_x, v.gain_w = budget, name_w, gain_x, gain_w
        v.name, v.gain_text, v.inset = name, gain, offset
    end
    v.name_color, v.gain_color, v.accent = title_color, gain_color, accent
    v.entry, v.count, v.start, v.deadline = entry, count, entry.start_t, entry.t_end
    return true
end

-- One sample for every publication since the previous draw. Simultaneous
-- deaths all scored upstream, but share the newest single Impact clock.
local function impact(v, t)
    local age = v.start and math.max(0, t - v.start) or 1
    local remaining = v.deadline and v.deadline - t or math.huge
    local span = v.start and v.deadline and v.deadline - v.start
    local width = span and span > 0 and v.width * clamp(remaining/span, 0, 1) or v.width
    local alpha = v.opacity * clamp(remaining/.32, 0, 1)
    if width ~= v.filled then
        if v.fill:set_w(width) == false then return false end
        v.filled = width
    end
    local pulse = age < .2 and combat_pulse(age / .2) or 0
    local size = snap(v.peak_size * (.89 + .11 * pulse))
    if size ~= v.drawn_size then
        if v.total:set_font_size(size) == false then return false end
        v.drawn_size = size
    end
    if v.flat then
        v.total:set_alpha(alpha); v.title:set_alpha(alpha); v.gain:set_alpha(alpha)
        v.fill:set_alpha(alpha); v.track:set_alpha(alpha*.86)
        if v.pictogram then v.pictogram:set_alpha(alpha) end
        if v.counter then
            v.counter:set_alpha(alpha); v.skull:set_alpha(alpha)
            if v.cheeks then
                v.cheeks:set_alpha(alpha); v.jaw:set_alpha(alpha)
                v.left_eye:set_alpha(alpha); v.right_eye:set_alpha(alpha)
            end
            v.rim:set_alpha(alpha); v.face:set_alpha(alpha*.94)
        end
        return true
    end
    local dx = 7*v.scale * (1-math.min(1, age/.16))^2
    if dx ~= v.dx then
        if v.line:set_position(dx, v.line_y) == false then return false end
        v.dx = dx
    end
    if v.count >= 2 then
        local lift = 4*v.scale * pulse
        if lift ~= v.lift then
            if v.badge:set_position(v.bx, v.by-lift) == false then return false end
            v.lift = lift
        end
    end
    if alpha ~= v.alpha then
        if v.panel:set_alpha(alpha) == false then return false end
        v.alpha = alpha
    end
    v.moving = age < .2 or v.deadline and remaining > 0
    return true
end

local function linked(v, root)
    return not v.retiring and v.root == root and alive(root) and alive(v.panel)
        and root:child(NAME) == v.panel and alive(v.total) and alive(v.fill) and alive(v.line)
        and v.panel:child("target") == v.line
        and (not v.badge or alive(v.badge) and v.panel:child("multiplier") == v.badge)
end

function KH:animate_dynamic_feed()
    local v = self._dynamic_feed
    if not v or not v.moving then return end
    if not self.settings.enable_killfeed or self.settings.killfeed_mode ~= 2
            or not linked(v, self._combat_root) then self:clear_dynamic_feed(); return end
    local t = game_time()
    if t and not apply_setter(impact, v, t) then self:clear_dynamic_feed() end
end

local function present(v, entry, value, count, t, x, y, alpha)
    if not v.title and not build(v) then return false end
    if not v.flat and (x ~= v.x or y ~= v.y) then
        if v.panel:set_position(x, y) == false then return false end
        v.x, v.y = x, y
    end
    if v.entry ~= entry or v.value ~= value or v.count ~= count
            or v.language ~= KH.settings.language or v.localization ~= managers.localization
            or not same_icon(v, card_icon(entry)) then
        if not sync(v, entry, value, count) then return false end
        v.language, v.localization = KH.settings.language, managers.localization
    end
    v.opacity = alpha
    return impact(v, t)
end

local function create(hud, canvas, x, y, k, room, large, medium, flat)
    local root = hud._combat_root
    local panel = not flat and child_panel(root, x, y, room, 82*k, NAME) or nil
    if not panel then flat = true; panel = canvas; hud._transient_dirty = true end
    local v = {root=root, panel=panel, flat=flat, x=x, y=y, x0=flat and x or 0, y0=flat and y or 0,
        scale=k, room=room, large=large, medium=medium, width=178*k, rail=44*k, top_h=43*k,
        line_y=51*k, line_h=29*k, score_size=snap(43*k), name_size=snap(22*k), count=0}
    if not flat then hud._dynamic_feed = v end
    return v
end

function KH:render_dynamic_feed(canvas, w, h, size, alpha, radius, t, p)
    local entry = self._kills[#self._kills]
    local unit = math.min(h/1080, w/1280)
    local k = math.min(clamp(unit,.65,1) * (size-1)/31, w/600, h/200)
    local x = snap(w*.5 + math.max(math.min(70,w*.1),145*unit))
    -- The right bevel of the multiplier extends 5 units past the 178-unit
    -- rail. Fit both to the same parent before measuring the target label.
    if p and p.meter_half then x = math.max(x, snap(w*.5 + sight_gutter(p, 183*k + 5))) end
    local room = math.min(298*k, w-x-5)
    k = math.min(k, room / 183)
    local y = clamp(snap(h*.5 + 19*unit + (radius-250)*.55), 6, h-82*k-6)
    if p then
        p.feed.start, p.feed.target = nil, nil
        y = y + sight_lane(self, p, x, x+room, y, y+82*k)
        reserve(p, x, y, x+room, y+82*k, "impact")
    end
    local large = tweak_data.menu.pd2_large_font or "fonts/font_large_mf"
    local medium = tweak_data.menu.pd2_medium_font or "fonts/font_medium_mf"
    local value = self._killfeed_score_has_value and self._killfeed_score_total
    local count = self._killfeed_kills or 0
    local root, v = self._combat_root, self._dynamic_feed
    if v and (not linked(v, root) or v.scale ~= k or v.room ~= room
            or v.large ~= large or v.medium ~= medium or not alive(v.title) or not alive(v.gain)
            or not alive(v.track) or v.pictogram and not alive(v.pictogram)
            or v.badge and (not alive(v.counter) or not alive(v.skull) or not alive(v.rim) or not alive(v.face))
            or v.cheeks and (not alive(v.cheeks) or not alive(v.jaw) or not alive(v.left_eye) or not alive(v.right_eye))
            or v.marks and not KH.hud.runtime:marks_valid(v.marks)) then
        if not self:clear_dynamic_feed() then return end
        v = nil
    end
    if not v then
        v = create(self, canvas, x, y, k, room, large, medium,
            not root or canvas ~= self._panel or not alive(root) or self._dynamic_feed ~= nil)
    end
    if v.flat then return present(v, entry, value, count, t, x, y, alpha) end
    local ok, shown = pcall(present, v, entry, value, count, t, x, y, alpha)
    if not (ok and shown) and self:clear_dynamic_feed() then
        -- A refused child must be empty or detached before repainting.
        v = create(self, canvas, x, y, k, room, large, medium, true)
        present(v, entry, value, count, t, x, y, alpha)
    end
end
end

function KH:render_killfeed(panel, w, h, size, alpha, radius)
    self._notice_motion = nil
    local s = self.settings
    local hide_cards = #self._kills > 0 and self.team_tab_hides_cards and self:team_tab_hides_cards()
    local dynamic = s.killfeed_mode == 2
    local show = s.enable_killfeed and not hide_cards and #self._kills > 0
    -- Finish the old surface before another mode can publish its score.
    if self._killfeed_row and (not show or dynamic) then
        if not self:clear_killfeed_row() then show = false end
    end
    if self._dynamic_feed and (not show or not dynamic) then
        if not self:clear_dynamic_feed() then show = false end
    end

    -- Killfeed rendering (moved from core.lua lines 2566-3038)
    local combo = self._kill_combo
    local special_banner = self._special_kill_banner
    local medal_card = self._medal_card

    local combo_active = combo and combo.count and combo.count >= 2 and combo.last_t
    local special_banner_active = special_banner ~= nil
    local banner_active = special_banner_active or combo_active
    local medal_card_active = medal_card ~= nil
    if self._feed_banner_view and not (s.enable_killfeed and banner_active) then
        drop_announcement(self, "_feed_banner_view")
    end
    if self._feed_medal_view and not (s.enable_killfeed and medal_card_active) then
        drop_announcement(self, "_feed_medal_view")
    end
    if self._placement and (not s.enable_killfeed or ((hide_cards or #self._kills == 0) and not banner_active and not medal_card_active)) then
        local p = self._placement
        p.feed.target, p.feed.start, p.notices.target, p.notices.start, p.moving = nil, nil, nil, nil, nil
    end
    if s.enable_killfeed and (show or banner_active or medal_card_active) then
        local t = game_time()
        if not t then return end
        local killfeed_limit = killfeed_size(s)
        local visible_count = show and math.min(#self._kills, killfeed_limit) or 0
        -- One local unit, applied after clamping so minima shrink too.
        local k = (size - 1) / size
        -- Henry's Rock reference: faces follow the HUD height, while the
        -- lettering and arrows keep a readable minimum on small canvases.
        local unit = h / 1080
        local notice_scale = clamp(unit, .60, 1) * (size - 1) / 31
        local type_scale = math.max(17 / 23, notice_scale)
        C.scale = snap(7 * type_scale) / C.MULTIKILL_CHEVRON_W
        local item_h = clamp(size * 0.72 + 6, 28, 42) * k
        local facets = s.combat_style == 2
        if dynamic then
            local p = placement(self, t, w, h, banner_active)
            if banner_active or medal_card_active then
                sight_notices(self, panel, p, t, alpha, w, h, size, radius, banner_active, medal_card_active)
            end
            if show then self:render_dynamic_feed(panel, w, h, size, alpha, radius, t, p) end
            return
        end
        local sight_banner, sight_medal
        if facets and (banner_active or medal_card_active) then
            local p = placement(self, t, w, h, banner_active)
            -- Chat can force a split buff row. Plan the card strip and its
            -- flanks before taking the remaining space above the editor.
            if visible_count > 0 and p and p.chat then
                sight_banner, sight_medal = banner_active, medal_card_active
            else
                sight_notices(self, panel, p, t, alpha, w, h, size, radius, banner_active, medal_card_active)
            end
            banner_active, medal_card_active = false, false
            if visible_count == 0 then return end
        end
        local item_gap = (facets and clamp(size * 0.11, 3, 5) or clamp(size * 0.3, 8, 14)) * k
        local kill_font = tweak_data.menu.pd2_small_font or "fonts/font_small_mf"
        local kill_font_size = (facets and clamp(size * 0.46, 14, 20) or clamp(size * 0.42, 13, 18)) * k
        local text_padding = clamp(size * 0.34, 10, 16) * k
        local text_gap = clamp(size * 0.14, 4, 7) * k
        local headshot_icon_size = clamp(item_h * 0.52, 15 * k, 20 * k)
        local headshot_icon_gap = clamp(size * 0.1, 3, 5) * k
        local first_kill = #self._kills - visible_count + 1
        local score_value = visible_count > 0 and self._killfeed_score_has_value and self._killfeed_score_total
        local row = visible_count > 0 and self._killfeed_row or nil
        local root = self._combat_root
        local blocked = false
        if row and (row.retiring or not row_matches(row, self._kills, first_kill, visible_count,
                score_value, w, h, size, kill_font)) then
            blocked = not self:clear_killfeed_row()
            row = nil
        end
        local reuse = row ~= nil
        local score_font_size = facets and kill_font_size + k or kill_font_size
        local score_total_text, score_w
        if row then
            score_total_text, score_w = row.score_text, row.score_w
        else
            score_total_text = score_value and format_kill_score(score_value)
            score_w = score_total_text and math.max(item_h, math.ceil(
                approximate_text_width(score_total_text, score_font_size) + text_padding * 2)) or 0
        end
        local score_gap = score_total_text and item_gap or 0
        -- Even a pathological host must leave room for every card frame.
        if score_total_text and score_w + score_gap + visible_count * 10 > w - 16 then
            score_gap = 0
            score_w = math.min(score_w, math.max(4, w - 16 - visible_count * 10))
        end
        local available_w = math.max(1, w - 16 - score_w - score_gap)
        -- Left stack: anchor its right edge to the reticle, never to the
        -- live row. Height is the reference axis, including on ultrawide.
        local center = w * .5
        local frame = facets and 0 or KH.BANNER_FRAME_EXTENSION
        local banner_w = math.min(snap(264 * notice_scale),
            math.max(1, math.floor((center * .84 - frame * 2 - 5) / 1.06)))
        local half = banner_w * .53 + frame
        local edge = math.max(math.ceil(4 + half + banner_w * .5), snap(center - 205 * unit) - frame)
        local stack_x = edge - banner_w * .5
        local reference = math.min((5 * 3.5 + 1.75) * size * k * .5, center - 8)

        local item_widths, item_offsets
        local feed_row_w = row and row.feed_w or 0
        if not row and visible_count > 0 then
            measure_killfeed_entries(panel, self._kills, first_kill, visible_count, kill_font, kill_font_size)
            item_widths = {}
            local desired_row_w = 0
            for slot = 1, visible_count do
                local kill = self._kills[first_kill + slot - 1]
                local name_w = kill._measured_name_w
                    or approximate_text_width(kill._full_display_text or kill.display_text or kill.name, kill_font_size)
                local score_w = kill.score_text
                    and (kill._measured_score_w or approximate_text_width(kill.score_text, kill_font_size))
                    or 0
                local content_gap = kill.score_text and text_gap or 0
                local leading_icon = card_icon(kill)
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

            -- Reclaim spare padding before letting unusually wide labels
            -- extend below the notices. Never shorten a name just for placement.
            local budget = reference * 2 - score_w - score_gap
            local trim = (desired_row_w - budget) / visible_count
            if trim > 0 and trim <= text_padding * 2 - 4 then
                for slot = 1, visible_count do item_widths[slot] = item_widths[slot] - trim end
                desired_row_w = budget
            end
            if visible_count > 1 then
                item_gap = math.min(
                    item_gap,
                    math.max(0, ((desired_row_w <= budget and budget or available_w) - desired_row_w) / (visible_count - 1))
                )
            end

            local item_budget = math.max(1, available_w - item_gap * math.max(0, visible_count - 1))
            if desired_row_w > item_budget and desired_row_w > 0 then
                -- Cap only oversized cards. Redistribute the unused shares of
                -- short entries before trimming any text (at most five passes).
                local cap = item_budget / visible_count
                for pass = 2, visible_count do
                    local available, count = item_budget, visible_count
                    for slot = 1, visible_count do
                        if item_widths[slot] < cap then
                            available, count = available - item_widths[slot], count - 1
                        end
                    end
                    if count == 0 or available <= cap * count then break end
                    cap = available / count
                end
                desired_row_w = 0
                for slot = 1, visible_count do
                    item_widths[slot] = math.min(cap, item_widths[slot])
                    desired_row_w = desired_row_w + item_widths[slot]
                end
            end

            feed_row_w = desired_row_w + item_gap * (visible_count - 1)
            item_offsets = {}
            local next_offset = 0
            for slot = 1, visible_count do
                item_offsets[slot] = next_offset
                next_offset = next_offset + item_widths[slot] + item_gap
            end
        end
        local banner_h = snap(44 * notice_scale)
        local medal_h = snap(39 * notice_scale)
        local card_row_w = score_w + score_gap + feed_row_w
        local card_row_x = center - card_row_w * .5
        local travel = clamp(w - card_row_x - card_row_w, 0, 18)
        local feed_y = feed_top(h, size, radius, item_h, medal_card_active)
        -- The reference has 5 px of air between the faces. Keep the
        -- Classic brackets and both intro envelopes outside that gap.
        local gap = math.max(snap(5 * unit), math.ceil(banner_h * .03 + medal_h * .025 + .5))
        local inset = facets and 0 or 1
        local advance = banner_h + gap + frame + inset
        local rise = advance + medal_h * 1.025 + inset + 3
        local anchor = h * .5 + 94 * unit + (radius - 250) * .55
        if not facets then
            -- Include the projecting Classic brackets in the reticle margin.
            anchor = math.max(anchor, h * .5 + 64 + frame + banner_h * .03
                + math.max(0, 1 + (radius - 250) * .55))
        end
        local block_top = math.max(math.ceil(frame + banner_h * .03), math.min(snap(anchor), math.floor(feed_y - rise)))
        local medal_y = banner_active and block_top + advance or block_top
        medal_y = math.min(medal_y, h - medal_h * 1.025 - inset)

        if not self._killfeed_row and root and alive(root) and visible_count > 0 and panel == self._panel then
            row = mount_row(self, {root = root, count = visible_count, score_text = score_total_text,
                score_value = score_value, score_w = score_w,
                w = w, h = h, size = size, font = kill_font, y = feed_y, feed_w = feed_row_w, travel = travel,
                style = s.combat_style, language = s.language, localization = managers.localization},
                self._kills, first_kill, item_widths, item_offsets, card_row_x, item_h, score_w, score_gap)
        end
        local p = placement(self, t, w, h, banner_active)
        if p then
            -- The meter can arrive between two draws. Keep the whole left
            -- stack outside its column while the prompt fixes its height.
            if (p.hold or p.fixed_buffs) and (banner_active or medal_card_active) then
                local edge = p.hold and p.hold.bar_left or self.hud.interaction:lane_left(w)
                stack_x = math.max(math.ceil(4 + half), math.min(stack_x, math.floor(edge - 4 - half)))
            end
            if p.meter_half then
                stack_x = math.max(math.ceil(4 + half), math.min(stack_x, math.floor(center - p.meter_half - half)))
            end
            if p.buff_prefix and p.chat_top and p.chat_top < h * .5 + METER_TOP then
                stack_x = math.max(stack_x, math.ceil(p.buff_prefix.right + half + 8))
            end
            local parts = p.parts
            parts.count = 0
            -- Reserve maximum intro extents through the entire fade so the
            -- last pixel of scale-in cannot change lanes on a later draw.
            local top = block_top - frame - banner_h * .03
            local last = block_top + banner_h * 1.03 + frame
            if banner_active then
                reserve(parts, stack_x - half, top, stack_x + half, last, "banner")
            end
            if medal_card_active then
                local pad = banner_w * .525
                reserve(parts, stack_x - pad, medal_y - inset - medal_h * .025,
                    stack_x + pad, medal_y + medal_h * 1.025 + inset, "medal")
            end
            local notices_count = parts.count
            -- An empty stack must not trigger precise suspicion projection
            -- above the card row. Only bound surfaces that are painted.
            if notices_count == 0 then top, last = feed_y, feed_y end
            local row_right = card_row_x + card_row_w
            local bottom = feed_y + item_h
            if visible_count > 0 then
                local start = self._kills[#self._kills].start_t
                row_right = row_right + (start and travel * (1 - clamp((t - start) / C.KILL_SCROLL_TIME, 0, 1)) or 0)
                reserve(parts, card_row_x, feed_y, row_right, bottom, "cards")
            end
            local left = notices_count > 0 and math.min(stack_x - half, card_row_x) or card_row_x
            local right = notices_count > 0 and math.max(stack_x + half, row_right) or row_right
            if medal_card_active then last = math.max(last, medal_y + medal_h * 1.025 + inset) end
            local group_bottom = math.max(last, bottom)
            if p.eye then
                local ok, _, upper, lower = pcall(top_clear_of_suspicion, p.eye, root or panel,
                    h, left, top, right - left, group_bottom - top, banner_w)
                if ok and upper then reserve(p, left, upper, right, lower, "eye") end
            end
            local target = destination(p, left, right, top, group_bottom, p.feed.target, parts)
            -- A shorter row may itself fit below the page, leaving no room
            -- for the cards. Reuse this draw's obstacles, never re-read them.
            if not target and not p.fixed_buffs and p.hold and p.buff_box and visible_count > 0 then
                local layout, box = RENDER_CACHES.layout, p.buff_box
                -- Try the narrow lane under the icon before splitting the buffs.
                -- Move whole pixels, leaving the nominal slots and pinned score alone.
                local dy = p.hold.bottom + 4 - feed_y
                local push = math.ceil(bottom + dy + 1 - box.top)
                if not layout.flanked and push > 0 and push < item_h
                        and free(p, box.left, box.right, box.top, box.bottom, push, box) then
                    local y1, y2 = box.top, box.bottom
                    box.top, box.bottom = y1 + push, y2 + push
                    if clear_group(p, parts, dy) then
                        layout.offset = layout.offset + push
                        p.buffs.target = p.buffs.target + push
                        target = dy
                    else
                        box.top, box.bottom = y1, y2
                    end
                end
            end
            if not target and not p.fixed_buffs and (p.hold or p.chat) and p.buff_box and visible_count > 0 then
                local layout = RENDER_CACHES.layout
                local offset = p.hold and flank_buffs(p, layout.offset)
                -- If only the notices hit chat, try the independent move
                -- below instead of disturbing an otherwise readable row.
                if not offset and p.chat and not layout.flanked and (notices_count == 0
                        or not destination(p, card_row_x, row_right, feed_y, bottom, p.feed.target)) then
                    offset = flank_buffs(p, layout.offset, p.chat)
                end
                if offset then
                    layout.offset = offset
                    target = destination(p, left, right, top, group_bottom, p.feed.target, parts)
                end
            end
            local notices = target
            -- A very short workspace can have less than the preferred
            -- padding left. Test both hard limits with all guards intact.
            local upper = (p.meter_bottom or h * .5 + 64) - feed_y
            local lower = h - 4 - bottom
            local tight
            if not target and visible_count > 0 then
                if clear_group(p, parts, upper) then target = upper
                elseif clear_group(p, parts, lower) then target = lower
                elseif p.chat and self._fixed_score then
                    -- The strip between the editor and a tall total can fit
                    -- the cards but not their usual gap. Keep every guard.
                    local dy = (p.chat.bottom + self._fixed_score.top - item_h) * .5 - feed_y
                    if free(p, card_row_x, row_right, feed_y, bottom, dy) then
                        tight = dy
                        if notices_count == 0 then target = dy end
                    end
                end
                notices = target
            end
            if (not target or (target ~= 0 and not p.eye)) and visible_count > 0 and notices_count > 0 then
                -- A popup can clip just the new inner edge. Prefer a shorter
                -- row translation when the stack can clear it independently.
                parts.count = notices_count
                local dy = destination(p, card_row_x, row_right, feed_y, bottom, p.feed.target) or tight
                if not dy and free(p, card_row_x, row_right, feed_y, bottom, upper) then dy = upper end
                if not dy then dy = lower end
                if (not target or math.abs(dy) < math.abs(target))
                        and free(p, card_row_x, row_right, feed_y, bottom, dy) then
                    reserve(p, card_row_x, feed_y + dy, row_right, bottom + dy, "cards")
                    local shift = destination(p, stack_x - half, stack_x + half, top, last, p.notices.target, parts)
                    p.count = p.count - 1
                    if shift then target, notices = dy, shift end
                end
                parts.count = notices_count + 1
            end
            -- On short hosts the cards can be forced close to the reticle.
            -- Keep the stack lower if the empty area to their left permits it.
            if target and notices_count > 0 and visible_count > 0 and notices < 0 then
                local offset = card_row_x >= stack_x + half and 0 or math.min(0, math.floor(feed_y + target - last - 3))
                local count = parts.count
                parts.count = notices_count
                reserve(p, card_row_x, feed_y + target, row_right, bottom + target, "cards")
                if clear_group(p, parts, offset) then notices = offset end
                p.count = p.count - 1
                parts.count = count
            end
            if not target and p.chat_cards and visible_count > 0 then
                -- Direct placement only: never interpolate across the sight.
                local y = p.chat_cards
                if free(p, card_row_x, row_right, y, y + item_h, 0) then
                    parts.count = notices_count
                    reserve(p, card_row_x, y, row_right, y + item_h, "cards")
                    local shift = notices_count == 0 and 0 or destination(p, stack_x-half, stack_x+half,
                        top, last, p.notices.target, parts)
                    p.count = p.count - 1
                    parts.count = notices_count + 1
                    if shift then target, notices = y - feed_y, shift end
                end
            end
            target, notices = target or 0, notices or 0
            -- A new obstacle can already cover the previous sample. Never
            -- interpolate through a visible buff, even on throttled frames.
            local immediate = p.instant or p.buff_box
            local dy = move(p.feed, t, target, immediate)
            local shift = move(p.notices, t, notices, immediate)
            for i = 1, parts.count do
                local a = parts[i]
                local offset = a.kind == "cards" and target or notices
                local current = a.kind == "cards" and dy or shift
                reserve(p, a.left, a.top + math.min(current, offset),
                    a.right, a.bottom + math.max(current, offset), a.kind)
            end
            block_top, medal_y = block_top + shift, medal_y + shift
            p.moving = p.notices.start and (banner_active or medal_card_active) or false
            if not row then feed_y = feed_y + dy end
        end

        if row then
            row.track = p and p.feed
            row.alpha = alpha
            -- Reserve a new medal immediately. When the slot empties, move
            -- back without snapping or restarting the tween at each draw.
            if row.target_y ~= feed_y then
                -- A late draw must not replay a return that already elapsed.
                row.return_t = row.medal_end and not medal_card_active and math.min(t, row.medal_end) or nil
                row.from_y, row.target_y = row.y, feed_y
                if row.return_t and row.rendered and p and p.buff_box then
                    row.from_y = row.rendered - p.feed.target
                end
            end
            if p and row.return_t and row.from_y ~= feed_y then
                -- Cards were reserved last. Include both independent tweens
                -- in their sweep, but never test the row against itself.
                local cards = p[p.count]
                local delta = row.from_y - feed_y
                local first = cards.top + math.min(0, delta)
                local last = cards.bottom + math.max(0, delta)
                for i = 1, p.count - 1 do
                    if overlaps(p[i], cards.left, cards.right, first, last) then
                        row.return_t = nil
                        break
                    end
                end
                if row.return_t then cards.top, cards.bottom = first, last end
            end
            row.medal_end = medal_card and (medal_card.preview and math.huge or medal_card.t_end)
            local presented, rendered = present_row(row, t, true)
            if presented then
                feed_y = 0
            else
                -- Paint this very frame on the canvas, with the same tween
                -- sample and measured widths, only after the old row is safe.
                item_widths, item_offsets = row.widths, row.offsets
                blocked = not self:clear_killfeed_row()
                row, reuse, feed_y = nil, false, rendered
            end
        end

        if visible_count > 0 and not row and not blocked and panel == self._panel then self._transient_dirty = true end
        if score_total_text and not reuse and not blocked then
            local newest = self._kills[#self._kills]
            local score_intro = newest and newest.start_t
                and clamp((t - newest.start_t) / C.KILL_SCROLL_TIME, 0, 1)
                or 1
            local score_color = (self._killfeed_score_total or 0) < 0
                and KH.KILLFEED_SCORE_PENALTY_COLOR
                or KH.KILLFEED_SCORE_COLOR
            local score_alpha = alpha * score_intro
            local panel, card_row_x = panel, card_row_x
            if row then
                panel, card_row_x, score_alpha = row.score, 0, 1
            end
            if facets then
                local slant = math.min(6, score_w * 0.2)
                KH.DrawCombatFacet(panel, card_row_x, feed_y, score_w, item_h, slant,
                    score_color, score_alpha, 101, row)
            else
                draw_killfeed_card_frame(panel, card_row_x, feed_y, score_w, item_h,
                    score_color, score_alpha, 101)
            end
            panel:text({
                text = score_total_text,
                font = kill_font,
                font_size = score_font_size,
                color = facets and combat_ink or score_color,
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
            self:render_feed_banner(panel, t, alpha, size, stack_x, block_top, banner_w, banner_h)
        end
        if medal_card_active then
            self:render_feed_medal(panel, t, alpha, size, stack_x, medal_y, banner_w, medal_h)
        end

        if p then
            local offset = sample(p.notices, t)
            if self._feed_banner_view then self._feed_banner_view.offset = offset end
            if self._feed_medal_view then self._feed_medal_view.offset = offset end
        end
        if sight_banner or sight_medal then
            sight_notices(self, panel, p, t, alpha, w, h, size, radius, sight_banner, sight_medal)
        end
        if blocked or reuse then return end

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

            local item_alpha = card_opacity(kill, t, alpha)
            local panel = panel
            if row then
                panel, item_x, item_alpha = row[slot].panel, 0, 1
            elseif slot == visible_count then
                item_alpha = item_alpha * scroll
                item_x = item_x + travel * (1 - scroll)
            end

            local item_color = entry_color(kill)
            local score_text = kill.score_text
            local leading_icon = card_icon(kill)
            local content = (kill._measured_name_w or 0) + (score_text and (kill._measured_score_w or 0) + text_gap or 0)
                + (leading_icon and headshot_icon_size + headshot_icon_gap or 0)
            local padding = clamp(item_w - content, 4, text_padding * 2)
            if facets then
                -- A long name can be shortened without flattening a wide card.
                -- Give up the bevel before taking space from the icon or score.
                local fixed = content - (kill._measured_name_w or 0)
                local spare = item_w - fixed - approximate_text_width("...", kill_font_size)
                if item_w < content + 4 then
                    padding = math.max(padding, math.min(20 * k, spare))
                end
                local inset = math.min(padding * 0.5, item_w * 0.4)
                local accent = math.min(2, inset)
                local slant = math.min(6, inset - accent)
                KH.DrawCombatFacet(panel, item_x, feed_y, item_w, item_h, slant,
                    combat_ink, item_alpha * 0.94, 101, row)
                KH.DrawCombatFacet(panel, item_x, feed_y, slant + accent, item_h, slant,
                    item_color, item_alpha, 101, row)
            else
                draw_killfeed_card_frame(panel, item_x, feed_y, item_w, item_h,
                    item_color, item_alpha, 101)
            end
            local inner_w = math.max(1, item_w - padding)
            local text_gap = math.min(text_gap, math.max(0, inner_w - 2))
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
            local name_color = kill.special_kind and item_color
                or (facets and Color.white or RENDER_CACHES.killfeed_name_color)
            if kill.stealth and not kill.special_kind then
                name_color = KH.STEALTH_KILLFEED_COLOR or item_color
            end

            local name_node = panel:text({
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

            if name_node and (kill._measured_name_w or 0) > name_w + 0.01 then
                if not pcall(fit_card_name, name_node, name_text, name_w) then
                    pcall(name_node.set_text, name_node, name_text)
                end
            end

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
