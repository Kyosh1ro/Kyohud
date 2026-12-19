kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then
    Kyosh1roHUD = kyohud
end

kyohud.hud = kyohud.hud or {}

local FONT = "fonts/font_large_mf"

local SEGMENT_RATIOS = { 0.3, 0.2, 0.25, 0.25 }
-- Mockup obliques: vertical edges share a -17 degree parallel slant.
local SLANT = .3057306814586604 -- tan(17°), independent of Diesel angle units
local ARMOR_H = 5
local BAR_GAP = 3
local HEALTH_H = 13
local BAR_BLOCK_H = ARMOR_H + BAR_GAP + HEALTH_H
-- Flat-color references sampled from the native radial in the user's capture.
-- Do not copy the radial shader's progress-encoding Color(1, 0, 1, 1).
local HEALTH_TRACK = Color(.18, .24, .12)
local INK_HEALTH = Color(159 / 255, 208 / 255, 94 / 255)
local ARMOR_TRACK = Color(.25, .285, .31)
local INK_ARMOR = Color(1, 1, 1)
local INK_DARK = Color(11 / 255, 12 / 255, 14 / 255)
local INK_TRACK = Color(0.10, 0.10, 0.10)
local INK_STORED_HEALTH = Color(0.20, 0.65, 0.95)
local INK_INFO_BG = Color(0.15, 0.35, 0.70)
local INK_INFO_FILL = Color(0.35, 0.65, 1.0)
local INK_DEBT = Color(1, 0.55, 0.12)
local INK_ABSORB = Color(0.20, 0.85, 0.95)
-- Custom progress ink (Swansong-like). Distinct from HP green and debt orange.
local INK_CUSTOM = Color(0.85, 0.3, 0.9)
-- Dodge indicator ink. The native radial_custom deck channel is rendered as a
-- dedicated blue owned bar, distinct from the magenta custom progress stripes.
local INK_DODGE = Color(0.35, 0.62, 1.0)
local INK_COPR = Color(0.95, 0.90, 0.45)
local INK_OUTER_TRACK = Color(0, 0, 0)
local INK_NUMERIC_BG = Color(1, .03, .035, .043)
local INK_NUMERIC_FRAME = Color(1, 0.35, 0.38, 0.42)
local RGB_KEYS = {"r", "g", "b"}
local OUTLINE_EDGES = {"top", "bottom", "left", "right"}

-- Diagnostic-only side channel; no reads, formatting or retained primitive
-- references when the reserved capture is disabled or complete.
local function maniac_diag(verifier, predicate, property, expected, actual, index)
    local rt = kyohud.hud.runtime
    if rt and rt._stoic_trace_enabled == true and rt._maniac_diag_active == true
        and rt._maniac_diag_done ~= true then
        pcall(rt._maniac_diag_report, rt, verifier, predicate, property, expected, actual, index)
    end
end

local function safe_get(fn)
    local ok, val = pcall(fn)
    if ok then return val end
    return nil
end

local function isfinite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function maniac_diag_fit(verifier, d, tw, th, index)
    local rt = kyohud.hud.runtime
    if not rt or not rt:_maniac_diag_live() then return end
    -- Use the actual rejected measurements, including height-only failures.
    local property, expected, actual = "text_height", d.h + 0.5, th
    if not isfinite(tw) or tw < 0 or tw > d.w + 0.5 then
        property, expected, actual = "text_width", d.w + 0.5, tw
    end
    maniac_diag(verifier, "text_fit", property, expected, actual, index)
end

local function clamp01(v)
    if not isfinite(v) then return 0 end
    if v < 0 then return 0 end
    if v > 1 then return 1 end
    return v
end

local function copr_marker_x(seg_x, seg_w, threshold, marker_w)
    if type(seg_x) ~= "table" or type(seg_w) ~= "table" then return nil end
    if not isfinite(threshold) or not isfinite(marker_w) then return nil end
    local cursor = 0
    for i = 1, 4 do
        local next_cursor = cursor + SEGMENT_RATIOS[i]
        if threshold >= cursor - 1e-9 and threshold <= next_cursor + 1e-9 then
            local sx = seg_x[i] or 0
            local sw = seg_w[i] or 0
            local frac = (threshold - cursor) / SEGMENT_RATIOS[i]
            if frac < 0 then frac = 0 elseif frac > 1 then frac = 1 end
            local base = sx + sw * frac
            local max_x = sx + sw - marker_w
            if max_x < sx then max_x = sx end
            local mx = base - marker_w / 2
            if mx < sx then mx = sx elseif mx > max_x then mx = max_x end
            return mx
        end
        cursor = next_cursor
    end
    return nil
end

-- Split an absolute effect amount the same way the native radial does: armor
-- first, then residual health. Proven local armor (0, 0) is known absent, while
-- nil current/total stays unknown so no split is invented. Returns
-- armor_part, health_part, armor_total or nil when either channel is unknown.
local function split_effect_amount(health, armor, amount)
    if not (health and health.valid and health.provenance == "local") then return nil end
    if not isfinite(health.current) or health.current < 0 then return nil end
    if not isfinite(health.total) or health.total <= 0 then return nil end
    if not isfinite(amount) or amount < 0 then return nil end
    if not armor or armor.provenance ~= "local" then return nil end
    local armor_part, armor_total
    if armor.valid and isfinite(armor.current) and armor.current >= 0
        and isfinite(armor.total) and armor.total > 0 then
        armor_part = math.min(amount, armor.current)
        armor_total = armor.total
    elseif isfinite(armor.current) and armor.current == 0
        and isfinite(armor.total) and armor.total == 0 then
        armor_part = 0
        armor_total = 0
    else
        return nil
    end
    local health_part = math.min(amount - armor_part, health.current)
    return armor_part, health_part, armor_total
end

local function fmt_pct(m)
    if not m or not m.valid then return "--" end
    local r = m.ratio
    if not isfinite(r) then return "--" end
    return math.round(clamp01(r) * 100) .. "%"
end

local function fmt_real(m, mult)
    if not m or not m.valid then return "--" end
    if m.provenance ~= "local" then return "--" end
    if not isfinite(mult) then return "--" end
    if mult <= 0 then return "--" end
    local c = m.current
    if not isfinite(c) then return "--" end
    local product = c * mult
    if not isfinite(product) then return "--" end
    return tostring(math.round(product))
end

local function safe_remove_owned(parent, root)
    if not parent or not root then return end
    local ok_a, pa, ra = pcall(function()
        if type(alive) ~= "function" then return false, false end
        return not not alive(parent), not not alive(root)
    end)
    if not ok_a or not pa or not ra then return end
    local ok_m, member = pcall(function()
        if type(root.name) ~= "function" or type(parent.child) ~= "function" then
            return true
        end
        return parent:child(root:name()) == root
    end)
    if not ok_m or member == false then return end
    pcall(function() parent:remove(root) end)
end

local G = {}
G.__index = G

local M = {}
local VALUE_CROP = {0, 0, 64, 32}

local function value_bitmaps_valid(self)
    local surface, root = self._value_surface, self.root
    local hp, ar = self._health_value_bg, self._armor_value_bg
    return hp and ar and alive(hp) and alive(ar) and hp:parent() == root and ar:parent() == root
        and root:child(self._hp_bg_name) == hp and root:child(self._ar_bg_name) == ar
        and surface:matches(hp, VALUE_CROP) and surface:matches(ar, VALUE_CROP)
end

local function create_value_bitmaps(self)
    local root, texture = self.root, self._value_surface.texture
    self._health_value_bg = root:bitmap({name = self._hp_bg_name, texture = texture, texture_rect = VALUE_CROP, layer = 4, visible = false})
    self._armor_value_bg = root:bitmap({name = self._ar_bg_name, texture = texture, texture_rect = VALUE_CROP, layer = 4, visible = false})
    return value_bitmaps_valid(self)
end

local function create_frame(root, prefix)
    local frame = {}
    for i = 1, 4 do frame[i] = root:rect({name = prefix .. i, layer = 5}) end
    return frame
end

-- Switch both cells together, never mixing an old bitmap with a new frame.
local function use_value_rects(self)
    local root, name = self.root, self._name
    if self._value_surface then
        local retire = self._value_surface.retire
        if not retire(root, self._hp_bg_name, self._health_value_bg)
            or not retire(root, self._ar_bg_name, self._armor_value_bg) then return false end
    end
    self._health_value_bg = root:rect({name = self._hp_bg_name, layer = 4})
    self._armor_value_bg = root:rect({name = self._ar_bg_name, layer = 4})
    self._health_value_frame = create_frame(root, name .. "_hvfr")
    self._armor_value_frame = create_frame(root, name .. "_avfr")
    self._value_surface = nil
    return true
end

local function strips(root, prefix, count)
    local parts = {}
    for i = 1, count do
        parts[i] = root:rect({name = prefix .. i, layer = 5})
    end
    return parts
end

local make_quad

function M.new(parent, name, value_surface, split, fallback, flat)
    local building_quad, skin, caps = false
    local function new_quad_polygon(root, key, layer)
        if skin then
            if key:match("_mkpoly%d+$") then return skin:bitmap(root,key,"divider",layer) end
            local body = root:rect({name=key, layer=layer, visible=false})
            caps[body] = {skin:bitmap(root,key.."_l","cap_l",layer), skin:bitmap(root,key.."_r","cap_r",layer), root}
            return body
        end
        if flat then return nil end
        building_quad = true
        local p = make_quad(root, key, layer)
        if not p or not p.clear or not p.add_triangles then error("unsupported gauge polygon") end
        building_quad = false
        return p
    end
    if not parent or not name then return nil end

    local existing = nil
    pcall(function()
        if type(parent.child) == "function" then
            existing = parent:child(name)
        end
    end)
    if existing then return nil end

    local self = setmetatable({}, G)
    local rt = kyohud.hud.runtime
    skin = split and not fallback and rt and rt._new_skin and rt:_new_skin()
    caps = skin and {} or nil
    self._caps = caps
    self._skin = skin
    self._parent = parent
    self._name = name
    self._x = 0
    self._y = 0
    self._w = 0
    self._h = 0
    self._copr_markers = {}
    self._copr_seg_x = { 0, 0, 0, 0 }
    self._copr_seg_w = { 0, 0, 0, 0 }
    self._dodge_override = nil
    self._dodge_hidden = false
    self._dodge_fresh_authoritative = false
    self._rendered_dodge_ratio = nil

    local ok = pcall(function()
        self.root = parent:panel({ name = name })
        self.root:set_visible(true)
        if split then
            if skin then
                self._cross = {skin:bitmap(self.root, name.."_cross", "cross", 5)}
                self._shield = {skin:bitmap(self.root, name.."_shield", "shield", 5)}
                self._armor_cut = {skin:bitmap(self.root, name.."_cut", "notch", 5)}
            else
                self._cross = strips(self.root, name .. "_cross", 2)
                self._shield = strips(self.root, name .. "_shield", 9)
                self._armor_cut = strips(self.root, name .. "_cut", 3)
            end
            self._armor_track_poly = new_quad_polygon(self.root, name .. "_atrack", 1)
            self._armor_fill_poly = new_quad_polygon(self.root, name .. "_afillpoly", 1)
        end

        self._health_bg = self.root:rect({ name = name .. "_hbg", layer = 2 })
        self._health_bg:set_visible(true)
        pcall(function() self._health_bg:set_color(Color(0.15, 0.15, 0.15)) end)

        -- Owned inner panel, not a second continuous health bar.
        self.health_fill = self.root:panel({ name = name .. "_hfill", layer = 3 })
        self.health_fill:set_visible(true)
        self.health_segments = {}
        for i = 1, 4 do
            self.health_segments[i] = {
                background = self.health_fill:rect({name = name .. "_segment_bg" .. i, layer = 0}),
                fill = skin and skin:bitmap(self.health_fill, name.."_segment_fill"..i, "rail", 1)
                    or self.health_fill:rect({name = name .. "_segment_fill" .. i, layer = 1}),
            }
            if split then
                self.health_segments[i].background_poly = new_quad_polygon(self.health_fill, name .. "_segment_bg_poly" .. i, 0)
                self.health_segments[i].fill_poly = new_quad_polygon(self.health_fill, name .. "_segment_fill_poly" .. i, 1)
            end
        end

        -- Delayed-damage debt overlays: layer 2 sits above segment fills and
        -- below the markers so gap/threshold dividers stay uncovered.
        self._delayed_health = {}
        for i = 1, 4 do
            local dh = self.health_fill:rect({ name = name .. "_dhealth" .. i, layer = 2 })
            dh:set_visible(false)
            pcall(function() dh:set_color(INK_DEBT) end)
            self._delayed_health[i] = dh
        end

        -- Absorption overlays: cyan prefixes, independent from debt. Each
        -- preserved strip is the TOP edge of a four-sided owned contour drawn
        -- from the left; the outline primitives are allocated once here.
        self._absorb_health = {}
        self._absorb_health_outline = {}
        for i = 1, 4 do
            local ah = self.health_fill:rect({ name = name .. "_habs" .. i, layer = 3 })
            ah:set_visible(false)
            pcall(function() ah:set_color(INK_ABSORB) end)
            self._absorb_health[i] = ah
            local edges = {}
            for _, edge in ipairs(OUTLINE_EDGES) do
                if edge == "top" then
                    edges[edge] = ah
                else
                    local ep = self.health_fill:rect({
                        name = name .. "_habs" .. i .. "_" .. edge,
                        layer = 3,
                    })
                    ep:set_visible(false)
                    pcall(function() ep:set_color(INK_ABSORB) end)
                    edges[edge] = ep
                end
            end
            self._absorb_health_outline[i] = edges
        end

        -- Custom progress stripes: retained top magenta bands whose prefix
        -- [0, ratio] follows the rendered segments, independent from current HP.
        self._custom_health = {}
        for i = 1, 4 do
            local ch = self.health_fill:rect({ name = name .. "_chealth" .. i, layer = 3 })
            ch:set_visible(false)
            pcall(function() ch:set_color(INK_CUSTOM) end)
            self._custom_health[i] = ch
        end

        self.markers = {}
        if split then
            self._marker_polys = {}
            self._health_track_poly = new_quad_polygon(self.root, name .. "_htrack", 2)
        end
        for i = 1, 3 do
            local mr = self.health_fill:rect({ name = name .. "_mk" .. i, layer = 2 })
            mr:set_visible(true)
            pcall(function() mr:set_color(INK_DARK) end)
            self.markers[i] = mr
            if split then
                self._marker_polys[i] = new_quad_polygon(self.health_fill, name .. "_mkpoly" .. i, 2)
            end
        end

        self.health_text = self.root:text({ name = name .. "_htxt", font = FONT, align = "center", vertical = "center" })
        self.health_text:set_visible(true)
        pcall(function() self.health_text:set_font_size(14) end)

        self._armor_bg = self.root:rect({ name = name .. "_abg" })
        self._armor_bg:set_visible(true)
        pcall(function() self._armor_bg:set_color(Color(0.15, 0.15, 0.15)) end)

        self.armor_fill = skin and skin:bitmap(self.root, name.."_afill", "rail", 1) or self.root:rect({ name = name .. "_afill", layer = 1 })
        self.armor_fill:set_visible(true)
        pcall(function() self.armor_fill:set_color(Color(0.5, 0.5, 0.5)) end)

        -- Delayed-damage debt overlay on the armor track, below health_fill.
        self._delayed_armor = self.root:rect({ name = name .. "_darmor", layer = 2 })
        self._delayed_armor:set_visible(false)
        pcall(function() self._delayed_armor:set_color(INK_DEBT) end)

        -- Absorption overlay on the armor track: a cyan prefix contour. The
        -- preserved primitive is the TOP edge; the other three edges are
        -- allocated once alongside it.
        self._absorb_armor = self.root:rect({ name = name .. "_aabs", layer = 2 })
        self._absorb_armor:set_visible(false)
        pcall(function() self._absorb_armor:set_color(INK_ABSORB) end)
        self._absorb_armor_outline = {}
        for _, edge in ipairs(OUTLINE_EDGES) do
            if edge == "top" then
                self._absorb_armor_outline[edge] = self._absorb_armor
            else
                local ep = self.root:rect({ name = name .. "_aabs_" .. edge, layer = 2 })
                ep:set_visible(false)
                pcall(function() ep:set_color(INK_ABSORB) end)
                self._absorb_armor_outline[edge] = ep
            end
        end

        self.armor_text = self.root:text({ name = name .. "_atxt", font = FONT, align = "center", vertical = "center" })
        self.armor_text:set_visible(true)
        pcall(function() self.armor_text:set_font_size(14) end)

        self._hp_bg_name, self._ar_bg_name = name .. "_hvbg", name .. "_avbg"
        self._value_surface = value_surface
        local created, valid
        if self._value_surface then created, valid = pcall(create_value_bitmaps, self) end
        if not created or not valid then
            if not use_value_rects(self) then error("value cell creation failed") end
        end

        -- Ex-President stored-health reserve. Kept below the numeric layers.
        self._stored_health_bg = self.root:rect({ name = name .. "_shbg", layer = 2 })
        self._stored_health_bg:set_visible(false)
        pcall(function() self._stored_health_bg:set_color(INK_DARK) end)

        self._stored_health_fill = self.root:rect({ name = name .. "_shfill", layer = 3 })
        self._stored_health_fill:set_visible(false)
        pcall(function() self._stored_health_fill:set_color(INK_STORED_HEALTH) end)

        -- Cocaine info meter: capacity track and consumed fill are a full-area
        -- overlay across the armor box, sitting above the armor inks so both
        -- stay readable.
        self._info_meter_bg = self.root:rect({ name = name .. "_imbg", layer = 3 })
        self._info_meter_bg:set_visible(false)
        pcall(function() self._info_meter_bg:set_color(INK_INFO_BG) end)

        self._info_meter_fill = self.root:rect({ name = name .. "_imfill", layer = 3 })
        self._info_meter_fill:set_visible(false)
        pcall(function() self._info_meter_fill:set_color(INK_INFO_FILL) end)

        -- Dodge radial_custom replacement: a translucent blue owned overlay over
        -- the full armor track area.
        self._dodge_bg = self.root:rect({ name = name .. "_dbg", layer = 3 })
        self._dodge_bg:set_visible(false)
        pcall(function() self._dodge_bg:set_color(INK_OUTER_TRACK) end)

        self._dodge_indicator = self.root:rect({ name = name .. "_dfill", layer = 3 })
        self._dodge_indicator:set_visible(false)
        pcall(function() self._dodge_indicator:set_color(INK_DODGE) end)
    end)

    if not ok or not self.root then
        if self.root and parent then
            safe_remove_owned(parent, self.root)
        end
        if building_quad then return M.new(parent, name, value_surface, split, fallback, true) end
        if skin and not skin:valid() then return M.new(parent, name, value_surface, split, true, flat) end
        return nil
    end

    return self
end

function G:set_geometry(x, y, w, h, reference_scale, unit)
    self._unit = self._cross and unit
    if not self.root then return end
    self._x = x or 0
    self._y = y or 0
    self._w = w or 0
    self._h = h or 0
    if reference_scale ~= nil and isfinite(reference_scale) and reference_scale > 0 then
        self._reference_scale = reference_scale
    else
        self._reference_scale = nil
    end
    pcall(function()
        self.root:set_shape(self._x, self._y, self._w, self._h)
    end)
    self:_layout()
end

function G:_layout()
    self:render(self._health, self._armor, self._mode, self._multiplier, self._peer_color, self._health_effects)
end

local function apply_primitive(p, prior, x, y, w, h, visible, color, alpha, layer)
    if not prior or prior.x ~= x or prior.y ~= y or prior.w ~= w or prior.h ~= h then
        p:set_shape(x, y, w, h)
    end
    if not prior or prior.visible ~= visible then p:set_visible(visible) end
    local recolor = color and (not prior or prior.color ~= color)
    if recolor then p:set_color(color) end
    -- Diesel may reset alpha when the tint changes.
    if recolor or not prior or prior.alpha ~= alpha then p:set_alpha(alpha) end
    if layer and (not prior or prior.layer ~= layer) then p:set_layer(layer) end
end

local function read_rgb(c) return c.r, c.g, c.b end

local function set_vec(v, x, y, z)
    if mvector3 and type(mvector3.set_static) == "function" then
        mvector3.set_static(v, x, y, z)
    else
        v.x, v.y, v.z = x, y, z
    end
end

function make_quad(root, name, layer)
    local v = {}
    for i = 1, 3 do v[i] = Vector3(0, 0, 0) end
    return root:polygon({name = name, layer = layer, x = 0, y = 0, w = 0, h = 0,
        triangles = v})
end

local function apply_quad(self, p, prior, x0t, x1t, x0b, x1b, y0, y1,
    bx, by, bw, bh, visible, color, alpha, layer)
    if not prior or prior.x ~= bx or prior.y ~= by or prior.w ~= bw or prior.h ~= bh then
        p:set_shape(bx, by, bw, bh)
    end
    if not prior or prior.visible ~= visible then p:set_visible(visible) end
    local recolor = color and (not prior or prior.color ~= color)
    if recolor then p:set_color(color) end
    if recolor or not prior or prior.alpha ~= alpha then p:set_alpha(alpha) end
    if layer and (not prior or prior.layer ~= layer) then p:set_layer(layer) end
    if not prior or prior.p ~= p or prior.mx0t ~= x0t or prior.mx1t ~= x1t
        or prior.mx0b ~= x0b or prior.mx1b ~= x1b or prior.my1 ~= y1 then
        local store = self._quad_vectors
        if not store then store = {}; self._quad_vectors = store end
        local vecs = store[p]
        if not vecs then
            vecs = {}
            for i = 1, 6 do vecs[i] = Vector3(0, 0, 0) end
            store[p] = vecs
        end
        local lx0t, lx1t = x0t - bx, x1t - bx
        local lx0b, lx1b = x0b - bx, x1b - bx
        local ly0, ly1 = 0, y1 - y0
        set_vec(vecs[1], lx0t, ly0, 0); set_vec(vecs[2], lx1t, ly0, 0); set_vec(vecs[3], lx1b, ly1, 0)
        set_vec(vecs[4], lx0t, ly0, 0); set_vec(vecs[5], lx1b, ly1, 0); set_vec(vecs[6], lx0b, ly1, 0)
        p:clear()
        p:add_triangles(vecs)
    end
end


local function place_value_cell(place, surface, bg, frame, x, w, e, visible, u)
    if u then
        -- Blend the retained atlas or procedural underlay into the dark footer.
        local y = (54 - 32) / 2 * u
        place(bg, x, y, w, 32*u, INK_DARK, nil, nil, 4, .12, visible)
        if not surface then
            for i = 1, 4 do place(frame[i], x, y, w, u, INK_DARK, nil, nil, 5, nil, false) end
        end
        return
    end
    local h = 32 * e
    if surface then
        -- Both frame and translucent fill are baked in; tint at full white.
        place(bg, x, 0, w, h, INK_ARMOR, nil, nil, 4, nil, visible)
        return
    end
    place(bg, x, 0, w, h, INK_NUMERIC_BG, nil, nil, 4, .86, visible)
    place(frame[1], x, 0, w, e, INK_NUMERIC_FRAME, nil, nil, 5, nil, visible)
    place(frame[2], x + w - e, 0, e, h, INK_NUMERIC_FRAME, nil, nil, 5, nil, visible)
    place(frame[3], x, h - e, w, e, INK_NUMERIC_FRAME, nil, nil, 5, nil, visible)
    place(frame[4], x, 0, e, h, INK_NUMERIC_FRAME, nil, nil, 5, nil, visible)
end

-- Measure the alternate value first, leaving the requested text on screen.
-- Keep just the last pair per cell. Live text, font and ink bounds are still
-- checked in both full verification passes, even on a measurement hit.
local function measure_pair(p, text, other, fs, set_font, capacity, suffix)
    if set_font then p:set_font_size(fs) end
    local alternate = 0
    if other ~= text then
        p:set_text(other)
        local _, _, w = p:text_rect()
        if not isfinite(w) or w < 0 then return nil end
        alternate = w
    end
    if suffix and text ~= "100%" and other ~= "100%" then
        p:set_text("100%")
        local _, _, percent = p:text_rect()
        if not isfinite(percent) or percent < 0 then return nil end
        alternate = math.max(alternate, percent)
    end
    if capacity and capacity ~= text and capacity ~= other then
        -- Measure the full resource, not just the digits left after damage.
        p:set_text(capacity)
        local _, _, full = p:text_rect()
        if not isfinite(full) or full < 0 then return nil end
        alternate = math.max(alternate, full)
    end
    p:set_text(text)
    if suffix and text:sub(-1) == "%" and type(p.set_range_color) == "function" then
        p:set_range_color(#text-1, #text, suffix)
    end
    local _, _, w = p:text_rect()
    if not isfinite(w) or w < 0 then return nil end
    return math.max(w, alternate)
end

local function number_width(self, cache, p, text, other, e, delta, metric, suffix)
    if not p or not alive(p) then
        self._primitive_lost, self._render_ok = true, false
        return 40 * e
    end
    local fs = 24 * e
    local same_font = delta and cache.p == p and cache.fs == fs
    local total = self._unit and metric and metric.valid and metric.provenance == "local" and metric.total
    local mult = self._multiplier
    local capacity = total and isfinite(total) and isfinite(mult) and mult > 0 and isfinite(total*mult)
        and math.round(total*mult) or nil
    if same_font and cache.text == text and cache.other == other and cache.capacity == capacity
        and cache.suffix == suffix then return cache.width end
    local ok, w = pcall(measure_pair, p, text, other, fs, not same_font,
        capacity and tostring(capacity), suffix)
    if not ok or not w then
        self._render_ok, cache.p = false, nil
        return 40 * e
    end
    cache.p, cache.fs, cache.text, cache.other = p, fs, text, other
    cache.capacity, cache.suffix = capacity, suffix
    cache.width = math.max(40 * e, math.ceil(w) + 2 * e)
    return cache.width
end

function G:render(health, armor, mode, multiplier, peer_color, health_effects, checked_gauge)
    if not self.root then return end
    local delta = checked_gauge == self and self.verify == G.verify and self._render_ok == true
    self._health, self._armor = health, armor
    self._mode, self._multiplier = mode, multiplier
    self._peer_color = peer_color
    self._health_effects = health_effects
    local e = self._reference_scale or math.min(self._w / 440, self._h / 42)
    self._expected = self._expected or {}
    self._primitive_lost = false
    self._rendered_dodge_ratio = nil
    self._render_ok = isfinite(e) and e > 0
    if not self._render_ok then return end
    local ht = mode == "real" and fmt_real(health, multiplier) or fmt_pct(health)
    local converted = armor and armor.converted == true and armor.provenance == "local"
        and armor.current == 0 and armor.total == 0 and health and health.valid == true
    local at = converted and "" or mode == "real" and fmt_real(armor, multiplier) or fmt_pct(armor)
    local hr = health and health.valid and clamp01(health.ratio) or 0
    local ar = armor and armor.valid and clamp01(armor.ratio) or 0
    local hp_ink, track = INK_HEALTH, HEALTH_TRACK
    local pc = peer_color
    if pc ~= nil then
        local ok, pr, pg, pb = pcall(read_rgb, pc)
        if ok and isfinite(pr) and isfinite(pg) and isfinite(pb)
            and pr >= 0 and pr <= 1 and pg >= 0 and pg <= 1 and pb >= 0 and pb <= 1 then
            if self._ink_r ~= pr or self._ink_g ~= pg or self._ink_b ~= pb then
                self._peer_ink = Color(pr, pg, pb)
                self._peer_track = Color(.03 + pr*.22, .03 + pg*.22, .03 + pb*.22)
                self._ink_r, self._ink_g, self._ink_b = pr, pg, pb
            end
            hp_ink, track = self._peer_ink, self._peer_track
        end
    end
    local expected, expected_index = self._expected, 0
    local reindex = self._perk_expected_source ~= expected or not self._perk_expected_index
    local function place(p, x, y, w, h, color, text, fs, layer, alpha, visible)
        expected_index = expected_index + 1
        local d = expected[expected_index] or {}
        if d.p ~= p then reindex = true end
        local prior = delta and d.p == p and d
        if alpha == nil then alpha = color and color.a or 1 end
        if visible == nil then visible = true end
        if not p or not alive(p) then
            self._primitive_lost, self._render_ok = true, false
        else
            if prior and d.x == x and d.y == y and d.w == w and d.h == h
                and d.visible == visible and d.color == color and d.alpha == alpha
                and d.layer == layer and d.text == text and d.fs == fs then return end
            if not pcall(apply_primitive, p, prior, x, y, w, h, visible, color, alpha, layer) then
                self._render_ok = false
            end
        end
        d.p, d.x, d.y, d.w, d.h = p, x, y, w, h
        d.color, d.text, d.fs = color, text, fs
        d.alpha, d.visible, d.layer = alpha, visible, layer
        expected[expected_index] = d
    end
    -- Shared four-sided absorption contour. The prefix box is LEFT-anchored;
    -- the four strokes stay INSIDE it at min(2*e, width, height) and are
    -- certified through the ordinary place path. A missing owned edge fails
    -- closed instead of being silently skipped.
    local function place_outline(outline, ox, oy, ow, oh, layer, visible, alpha)
        local stroke = 0
        if isfinite(ow) and isfinite(oh) and ow > 0 and oh > 0 then
            stroke = math.min(2 * e, ow, oh, self._unit and oh/4 or oh)
        end
        if not isfinite(stroke) or stroke < 0 then stroke = 0 end
        if type(outline) ~= "table" then
            self._render_ok = false
            self._primitive_lost = true
            return stroke
        end
        local top, bottom = outline.top, outline.bottom
        local left, right = outline.left, outline.right
        if not (top and bottom and left and right) then
            self._render_ok = false
            self._primitive_lost = true
            return stroke
        end
        place(top, ox, oy, ow, stroke, INK_ABSORB, nil, nil, layer, alpha, visible)
        place(bottom, ox, oy + oh - stroke, ow, stroke,
            INK_ABSORB, nil, nil, layer, alpha, visible)
        place(left, ox, oy, stroke, oh, INK_ABSORB, nil, nil, layer, alpha, visible)
        place(right, ox + ow - stroke, oy, stroke, oh,
            INK_ABSORB, nil, nil, layer, alpha, visible)
        return stroke
    end
    local function place_quad(p, x, y, w, h, color, layer, alpha, visible, parent_y)
        local py = parent_y or 0
        local cy = self._bar_center_y or 0
        local s0 = SLANT * (cy - (py + y))
        local s1 = SLANT * (cy - (py + y + h))
        local x0t, x1t = x + s0, x + w + s0
        local x0b, x1b = x + s1, x + w + s1
        if self._skin then
            local ends = self._caps[p]
            local center = x + (s0+s1)*.5
            if ends then
                -- The cap midpoint is the true resource boundary, not its outer pixel.
                local cw = math.min(w, h*.35)
                local on = visible and cw > 0
                place(ends[1], center-cw*.5, y, cw, h, color, nil, nil, layer, alpha, on)
                place(p, center+cw*.5, y, w-cw, h, color, nil, nil, layer, alpha, on and w>cw)
                place(ends[2], center+w-cw*.5, y, cw, h, color, nil, nil, layer, alpha, on)
            else
                place(p, center+w*.5-h*.25, y, h*.5, h, color, nil, nil, layer, alpha, visible)
            end
            return
        end
        local bxq = math.min(x0t, x0b)
        local bwq = math.max(x1t, x1b) - bxq
        expected_index = expected_index + 1
        local d = expected[expected_index] or {}
        if d.p ~= p then reindex = true end
        local prior = delta and d.p == p and d
        if alpha == nil then alpha = color and color.a or 1 end
        if visible == nil then visible = true end
        if not p or not alive(p) then
            self._primitive_lost, self._render_ok = true, false
        elseif not (prior and d.x == bxq and d.y == y and d.w == bwq and d.h == h
            and d.visible == visible and d.color == color and d.alpha == alpha
            and d.layer == layer and d.mx0t == x0t and d.mx1t == x1t
            and d.mx0b == x0b and d.mx1b == x1b and d.my1 == y + h) then
            if not pcall(apply_quad, self, p, prior, x0t, x1t, x0b, x1b,
                y, y + h, bxq, y, bwq, h, visible, color, alpha, layer) then
                self._render_ok = false
            end
        end
        d.p, d.x, d.y, d.w, d.h = p, bxq, y, bwq, h
        d.color, d.alpha, d.visible, d.layer = color, alpha, visible, layer
        d.mx0t, d.mx1t, d.mx0b, d.mx1b, d.my1 = x0t, x1t, x0b, x1b, y + h
        expected[expected_index] = d
    end
    local u = self._unit
    local rt = u and kyohud.hud.runtime
    local probe = rt and rt._residual_probe
    local start = probe and probe.active and not probe.done and not probe.mode and rt:_residual_stamp()
    local font_scale = u or e
    local hfs, afs = 24 * font_scale, 24 * font_scale
    self._hp_measure = self._hp_measure or {}
    self._ar_measure = self._ar_measure or {}
    local hw = number_width(self, self._hp_measure, self.health_text, ht,
        mode == "real" and fmt_pct(health) or fmt_real(health, multiplier), font_scale, delta, health, u and hp_ink)
    local aw = number_width(self, self._ar_measure, self.armor_text, at,
        converted and "" or mode == "real" and fmt_pct(armor) or fmt_real(armor, multiplier), font_scale, delta, armor, u and INK_NUMERIC_FRAME)
    local bx, by = 14 * e + hw + 12 * e, 3 * e
    local bw = self._w - 28 * e - hw - 12 * e - (converted and 0 or aw + 12 * e)
    local ah, inset, hy = 26 * e, 6 * e, by + 6 * e
    if u then
        -- Centered slanted bars with equal side zones for the two readings.
        hw, aw = math.max(hw, 48*u), math.max(aw, 48*u)
        local block_h = BAR_BLOCK_H * u
        local shear = SLANT * block_h / 2
        local right_req = converted and (14*u + shear) or (aw + 41*u + shear)
        bx = math.max(98*u, hw + 40*u + shear, right_req)
        bw = self._w - bx - (converted and 14*u or bx)
        by = (self._h - block_h) / 2
        ah = ARMOR_H * u
        inset = 0
        hy = by + ah + BAR_GAP * u
        self._bar_center_y = self._h / 2
    else
        self._bar_center_y = nil
    end
    if start then rt:_residual_record("vitals_layout", start) end
    if bw <= 16 * e then self._render_ok = false; return end
    -- Cocaine info meter: total/max is the capacity track, current/max the
    -- consumed fill. An explicit manager publication applied through
    -- apply_info_meter wins over the possibly stale health-effects snapshot so
    -- a later _layout does not revert it. Unknown or non-finite inputs hide
    -- both instead of inventing ratios; a zero current still keeps the known
    -- capacity visible.
    local publication = self._info_meter_publication
    local im = publication ~= nil and publication
        or (health_effects and health_effects.info_meter)
    local im_bg_w, im_fill_w = 0, 0
    local show_im = false
    if im ~= nil and im.known == true
        and isfinite(im.current) and im.current >= 0
        and isfinite(im.total) and im.total >= 0
        and isfinite(im.max) and im.max > 0 then
        local total_ratio = im.total / im.max
        local fill_ratio = im.current / im.max
        if isfinite(total_ratio) and isfinite(fill_ratio) then
            im_bg_w = bw * clamp01(total_ratio)
            im_fill_w = bw * clamp01(fill_ratio)
            show_im = im.total > 0 or im.current > 0
        end
    end
    local ih, iw = u and HEALTH_H*u or 14*e, bw - 2*inset
    local gap = u and BAR_GAP*u or 2*e
    local usable = iw - 3*gap
    -- Delayed-damage debt and absorption share one split: armor first, then
    -- residual health. Proven local (0, 0) armor is known absent, while nil
    -- current/total hides the respective overlay instead of inventing a split.
    local dd = health_effects and health_effects.delayed_damage
    local armor_debt, health_debt, armor_debt_total
    if dd ~= nil and dd.known == true then
        armor_debt, health_debt, armor_debt_total = split_effect_amount(health, armor, dd.amount)
    end
    local debt_ok = armor_debt ~= nil
    local show_armor_debt = debt_ok and armor_debt > 0
    local armor_debt_x, armor_debt_w = bx, 0
    if show_armor_debt then
        armor_debt_w = bw * math.min(clamp01(armor_debt / armor_debt_total), ar)
        armor_debt_x = bx + bw * ar - armor_debt_w
    end
    local show_health_debt = debt_ok and health_debt > 0
    local debt_hi = hr
    local debt_lo = show_health_debt and (hr - health_debt / health.total) or hr
    local ab = health_effects and health_effects.absorption
    local armor_absorb, health_absorb, armor_absorb_total
    if ab ~= nil and ab.known == true then
        armor_absorb, health_absorb, armor_absorb_total = split_effect_amount(health, armor, ab.amount)
    end
    local absorb_ok = armor_absorb ~= nil
    self._absorption_render_known = absorb_ok
    self._absorption_render_amount = absorb_ok and ab.amount or nil
    local show_armor_absorb = absorb_ok and armor_absorb > 0
    -- Absorption is a LEFT-anchored prefix inside the native armor box. The
    -- amount is already clipped to current armor by split_effect_amount and is
    -- normalized against the armor total; the box follows the armor track.
    local armor_absorb_w = 0
    if show_armor_absorb then
        armor_absorb_w = bw * clamp01(armor_absorb / armor_absorb_total)
    end
    local show_health_absorb = absorb_ok and health_absorb > 0
    local health_absorb_frac = 0
    if show_health_absorb and health ~= nil
        and isfinite(health.total) and health.total > 0 then
        health_absorb_frac = clamp01(health_absorb / health.total)
    end
    -- Custom progress is its own channel: known, finite, in range and consistent
    -- with clamp01(current/total). It never inflates current HP nor adds health.
    local custom = health_effects and health_effects.custom_radial
    local custom_ratio = nil
    if custom ~= nil and custom.known == true then
        if isfinite(custom.current) and custom.current >= 0
            and isfinite(custom.total) and custom.total > 0
            and isfinite(custom.ratio) and custom.ratio >= 0 and custom.ratio <= 1 then
            local expected_ratio = clamp01(custom.current / custom.total)
            if math.abs(custom.ratio - expected_ratio) <= 1e-6 then
                custom_ratio = custom.ratio
            end
        end
    end
    -- Dodge bar ratio for the owned replacement, independent from the custom
    -- stripes. The local dodge sync may supply an override derived from the
    -- native radial_custom leaf when the captured channel is absent, and a
    -- release suppresses any stale source until the next positive sync.
    local dodge_ratio = nil
    if self._dodge_hidden ~= true then
        local override = self._dodge_override
        local override_valid = isfinite(override) and override > 0 and override <= 1
        if self._dodge_fresh_authoritative == true and override_valid then
            -- Explicit fresh-authoritative mode: a validated managed source wins
            -- over the possibly frozen health-effects cache. Legacy one-arg
            -- callers never set this mode and keep the original precedence.
            dodge_ratio = override
        elseif custom ~= nil and custom.known == true then
            dodge_ratio = custom_ratio
        elseif override_valid then
            dodge_ratio = override
        end
    end
    place(self.root, self._x, self._y, self._w, self._h)
    local show_armor = not (u and converted)
    local armor_color = u and ARMOR_TRACK or INK_OUTER_TRACK
    if u and self._armor_track_poly then
        place(self._armor_bg, bx, by, bw, ah, armor_color, nil, nil, nil, nil, false)
        place(self.armor_fill, bx, by, bw * ar, ah, INK_ARMOR, nil, nil, nil, nil, false)
        place_quad(self._armor_track_poly, bx, by, bw, ah, armor_color, 1, nil, show_armor, 0)
        place_quad(self._armor_fill_poly, bx, by, bw * ar, ah, INK_ARMOR, 1, nil,
            show_armor and bw * ar > 0.001, 0)
    else
        place(self._armor_bg, bx, by, bw, ah, armor_color, nil, nil, nil, nil, show_armor)
        place(self.armor_fill, bx, by, bw * ar, ah, INK_ARMOR, nil, nil, nil, nil, show_armor)
    end
    place(self._delayed_armor, armor_debt_x, by, armor_debt_w, ah,
        INK_DEBT, nil, nil, 2, nil, show_armor_debt)
    -- Armor absorption contour: LEFT-anchored prefix over the full native armor
    -- box height. The preserved _absorb_armor reuses the computed TOP edge so
    -- it and outline.top certify the exact same geometry.
    local armor_absorb_box_w = show_armor_absorb and armor_absorb_w or 0
    if not absorb_ok or ab.amount <= 0 then
        self._absorb_pulse_armor = nil
        self._absorb_pulse_health = nil
    end
    if not self._absorb_armor_outline
        or self._absorb_armor_outline.top ~= self._absorb_armor then
        self._render_ok = false
    end
    place_outline(self._absorb_armor_outline, bx, by,
        armor_absorb_box_w, ah, 2, show_armor_absorb, self._absorb_pulse_armor)
    place(self._info_meter_bg, bx, by, im_bg_w, ah,
        INK_INFO_BG, nil, nil, 2, 0.3, show_im)
    place(self._info_meter_fill, bx, by, im_fill_w, ah,
        INK_INFO_FILL, nil, nil, 2, 0.65, show_im)
    if u and self._armor_track_poly then
        place(self._health_bg, bx + inset, hy, iw, ih, INK_DARK, nil, nil, nil, nil, false)
        place_quad(self._health_track_poly, bx + inset, hy, iw, ih, INK_DARK, 2, nil, true, 0)
    else
        place(self._health_bg, bx + inset, hy, iw, ih, INK_DARK)
    end
    place(self.health_fill, bx + inset, hy, iw, ih)
    -- Ex-President reserve: value comes from stored stock, never extra current HP.
    local stored = health_effects and health_effects.stored_health
    local stored_known = stored ~= nil and stored.known == true
    local stored_ratio = stored and stored.ratio
    local stored_max = stored and stored.max_ratio
    local show_stored = stored_known
        and isfinite(stored_ratio) and stored_ratio >= 0
        and isfinite(stored_max) and stored_max > 0 and stored_max <= 1
    local stored_fill_ratio = show_stored and clamp01(stored_ratio / stored_max) or 0
    place(self._stored_health_bg, bx, u and 40*u or 35*e, show_stored and bw or 0, 4 * e,
        INK_DARK, nil, nil, 2, nil, show_stored)
    place(self._stored_health_fill, bx, u and 40*u or 35*e, show_stored and bw * stored_fill_ratio or 0, 4 * e,
        INK_STORED_HEALTH, nil, nil, 3, nil, show_stored)
    -- Dodge: the native radial_custom custom channel is replaced by a
    -- translucent blue overlay over the full armor track area. Unknown,
    -- non-finite, zero or inconsistent ratios hide both owned primitives
    -- instead of inventing progress.
    if self.root and alive(self.root) then
        if not self._dodge_bg then
            local ok, prim = pcall(function()
                return self.root:rect({ name = self._name .. "_dbg", layer = 3 })
            end)
            if ok and prim then
                self._dodge_bg = prim
                pcall(function() prim:set_color(INK_OUTER_TRACK) end)
            end
        end
        if not self._dodge_indicator then
            local ok, prim = pcall(function()
                return self.root:rect({ name = self._name .. "_dfill", layer = 3 })
            end)
            if ok and prim then
                self._dodge_indicator = prim
                pcall(function() prim:set_color(INK_DODGE) end)
            end
        end
    end
    local show_dodge = dodge_ratio ~= nil and dodge_ratio > 0
    local dodge_w = show_dodge and bw * clamp01(dodge_ratio) or 0
    place(self._dodge_bg, bx, by, bw, ah,
        INK_OUTER_TRACK, nil, nil, 2, 0.35, show_dodge)
    place(self._dodge_indicator, bx, by, dodge_w, ah,
        INK_DODGE, nil, nil, 2, 0.55, show_dodge)
    self._rendered_dodge_ratio = show_dodge and clamp01(dodge_ratio) or nil
    local x, lo = 0, 0
    for i = 1, 4 do
        local sw = usable * SEGMENT_RATIOS[i]
        if self._copr_seg_x and self._copr_seg_w then
            self._copr_seg_x[i] = x
            self._copr_seg_w[i] = sw
        end
        local fill = clamp01((hr - lo) / SEGMENT_RATIOS[i])
        local s = self.health_segments[i]
        local seg_track = u and track or INK_TRACK
        if u and self._armor_track_poly then
            place(s.background, x, 0, sw, ih, seg_track, nil, nil, 0, nil, false)
            place(s.fill, x, 0, sw * fill, ih, hp_ink, nil, nil, 1, nil, false)
            place_quad(s.background_poly, x, 0, sw, ih, seg_track, 0, nil, true, hy)
            place_quad(s.fill_poly, x, 0, sw * fill, ih, hp_ink, 1, nil,
                sw * fill > 1e-9, hy)
        else
            place(s.background, x, 0, sw, ih, seg_track)
            place(s.fill, x, 0, sw * fill, ih, hp_ink)
        end
        -- Segment-local debt interval, clipped to this segment so gaps and
        -- threshold markers stay untouched.
        local da = clamp01((debt_lo - lo) / SEGMENT_RATIOS[i])
        local db = clamp01((debt_hi - lo) / SEGMENT_RATIOS[i])
        local debt_w = sw * (db - da)
        place(self._delayed_health[i], x + sw * da, 0, debt_w, ih,
            INK_DEBT, nil, nil, 2, nil, show_health_debt and db > da)
        -- Absorption health prefix is drawn FROM 0 through the same segment
        -- ratios, real gaps and health_fill coordinates, never as an end
        -- interval. The preserved strip is the prefix TOP edge; the four edges
        -- share the stroke so none can become a full cyan fill.
        local absorb_frac = 0
        if show_health_absorb then
            absorb_frac = clamp01((health_absorb_frac - lo) / SEGMENT_RATIOS[i])
        end
        local absorb_w = sw * absorb_frac
        local absorb_visible = show_health_absorb and absorb_frac > 1e-9
        local health_outline = self._absorb_health_outline
            and self._absorb_health_outline[i]
        if not health_outline or health_outline.top ~= self._absorb_health[i] then
            self._render_ok = false
        end
        place_outline(health_outline, x, 0, absorb_w, ih,
            3, absorb_visible, self._absorb_pulse_health)
        -- Custom prefix [0, ratio] mapped through this segment's real usable
        -- width. Hidden unless the custom channel is known and consistent.
        local custom_fill = custom_ratio ~= nil
            and clamp01((custom_ratio - lo) / SEGMENT_RATIOS[i]) or 0
        place(self._custom_health[i], x, 0, sw * custom_fill, 4 * e,
            INK_CUSTOM, nil, nil, 3, nil, custom_fill > 0)
        if i < 4 then
            -- Equal integer widths and a shared raster phase avoid alternating
            -- thin/thick dividers at fractional proportional segment boundaries.
            -- Overlay the gap and its edges without changing the resource ratios.
            local thickness = math.ceil(3 * e)
            local marker_x = math.floor(x + sw + gap/2 - thickness / 2 + 0.5)
            if u and self._armor_track_poly then
                place(self.markers[i], marker_x, 0, thickness, ih, INK_OUTER_TRACK, nil, nil, 2, nil, false)
                place_quad(self._marker_polys[i], marker_x, 0, thickness, ih, INK_OUTER_TRACK, 2, nil, true, hy)
            else
                place(self.markers[i], marker_x, 0, thickness, ih, INK_OUTER_TRACK)
            end
        end
        x = x + sw + gap
        lo = lo + SEGMENT_RATIOS[i]
    end
    local copr_markers = self._copr_markers
    local copr_ok = type(copr_markers) == "table"
    if not copr_ok then
        self._render_ok = false
        self._primitive_lost = true
    end
    local copr = health_effects and health_effects.copr
    local copr_n = 0
    local copr_allowed = false
    if copr_ok and copr ~= nil and copr.known == true and copr.active == true
        and health ~= nil and health.valid == true
        and health.provenance == "local"
        and isfinite(health.ratio) and health.ratio > 0 and health.ratio <= 1
        and isfinite(copr.static_damage_ratio)
        and copr.static_damage_ratio > 0 and copr.static_damage_ratio <= 1 then
        local raw_n = 1 / copr.static_damage_ratio
        if isfinite(raw_n) and raw_n >= 1 then
            copr_n = math.ceil(raw_n)
            if copr_n <= 64 then
                copr_allowed = true
            end
        end
    end
    if copr_ok and copr_allowed then
        local i = #copr_markers + 1
        while i <= copr_n do
            local created, marker = pcall(function()
                return self.health_fill:rect({
                    name = self._name .. "_copr" .. i,
                    layer = 4,
                })
            end)
            if not created or not marker or not alive(marker) then
                self._render_ok = false
                self._primitive_lost = true
                break
            end
            pcall(function()
                marker:set_color(INK_COPR)
                marker:set_visible(false)
            end)
            copr_markers[i] = marker
            i = i + 1
        end
    end
    if copr_ok then
        local marker_w = math.ceil(2 * e)
        local marker_h = ih
        local total = #copr_markers
        for i = 1, total do
            local marker = copr_markers[i]
            local visible = false
            local mx = 0
            if copr_allowed and i <= copr_n then
                local threshold = 1 - (i - 1) / copr_n
                visible = threshold <= hr + 0.01
                local mapped = copr_marker_x(self._copr_seg_x, self._copr_seg_w,
                    threshold, marker_w)
                if mapped then mx = mapped end
            end
            place(marker, mx, 0, marker_w, marker_h, INK_COPR,
                nil, nil, 4, nil, visible)
        end
    end
    local htx = 14 * e
    local atx = self._w - 14 * e - aw
    local ty, line_h = 4*e, hfs
    if u then
        -- Both readings are centered in equal side zones; the icon sits beside
        -- its digits and the whole group is centered in its zone.
        local cy = self._bar_center_y
        local left_group = 20*u + 4*u + hw + 8*u
        local icon_x = math.max(0, (bx - left_group) / 2)
        htx = icon_x + 20*u + 4*u + 4*u
        local right_group = 21*u + 4*u + aw + 8*u
        local shield_x = (self._w - bx) + math.max(0, (bx - right_group) / 2)
        atx = shield_x + 21*u + 4*u + 4*u
        -- Native line height can exceed the requested font size.
        ty, line_h = (self._h - 32*u) / 2, 32*u
        local cross, shield = self._cross, self._shield
        local cut_center = bx + bw/2
        if self._skin then
            place(cross[1], icon_x, cy - 10*u, 20*u, 20*u, hp_ink, nil, nil, 5)
            place(shield[1], shield_x, cy - 11*u, 21*u, 22*u, INK_ARMOR, nil, nil, 5, nil, show_armor)
            place(self._armor_cut[1], cut_center - ah/2, by, ah, ah, INK_DARK, nil, nil, 5, nil, show_armor)
        else
            place(cross[1], icon_x + 2*u, cy - 3*u, 16*u, 6*u, hp_ink, nil, nil, 5)
            place(cross[2], icon_x + 7*u, cy - 8*u, 6*u, 16*u, hp_ink, nil, nil, 5)
            -- Taper the white shield and step the central notch without a texture.
            local sx = shield_x + 2.5*u
            local sy = cy - 9*u
            place(shield[1], sx, sy, 16*u, 10*u, INK_ARMOR, nil, nil, 5, nil, show_armor)
            for i = 1, 4 do
                local margin = (2*i-1)*u
                place(shield[i+1], sx+margin, sy + 8*u + 2*i*u, 16*u-2*margin, 2*u,
                    INK_ARMOR, nil, nil, 5, nil, show_armor)
            end
            place(shield[6], sx+2*u, sy+2*u, 12*u, 7*u, INK_DARK, nil, nil, 6, nil, show_armor)
            for i = 1, 3 do
                local margin = (2*i+1)*u
                place(shield[6+i], sx+margin, sy + 7*u + 2*i*u, 16*u-2*margin, 2*u,
                    INK_DARK, nil, nil, 6, nil, show_armor)
                place(self._armor_cut[i], cut_center-1.5*u+(2-i)*SLANT*ah/3, by+(i-1)*ah/3, 3*u, ah/3,
                    INK_DARK, nil, nil, 5, nil, show_armor)
            end
        end
    end
    place(self.health_text, htx, ty, hw, line_h, u and INK_ARMOR or hp_ink, ht, hfs, 6)
    place(self.armor_text, atx, ty, aw, line_h, INK_ARMOR, at, afs, 6, nil, not converted)
    if self._value_surface and not delta then
        local ok, valid = pcall(value_bitmaps_valid, self)
        if not ok or not valid then
            local switched, ready = pcall(use_value_rects, self)
            if not switched or not ready then self._render_ok = false; return end
        end
    end
    if not self._value_surface and (not self._health_value_frame or not self._armor_value_frame) then
        self._render_ok = false
        return
    end
    place_value_cell(place, self._value_surface, self._health_value_bg, self._health_value_frame,
        htx - 4 * e, hw + 8 * e, e, true, u)
    place_value_cell(place, self._value_surface, self._armor_value_bg, self._armor_value_frame,
        atx - 4 * e, aw + 8 * e, e, not converted, u)
    local expected_len = #expected
    if not reindex and expected_len == expected_index then return end
    if expected_len > expected_index then
        for i = expected_len, expected_index + 1, -1 do
            expected[i] = nil
        end
    end
    -- Cache descriptor bindings, never verification results or native values.
    local index = self._perk_expected_index or {}
    for p in pairs(index) do index[p] = nil end
    for i = 1, #expected do
        local p = expected[i].p
        if p then index[p] = i end
    end
    self._perk_expected_index = index
    self._perk_expected_source = expected
end

local function hide_if_visible(p)
    if p:visible() ~= false then p:set_visible(false) end
end

-- Runtime-driven dodge bar. The local dodge sync reads the native radial_custom
-- leaf, supplies its ratio here, and only then leases the native leaf. Routing
-- the owned geometry through the ordinary layout keeps the certification table
-- coherent; the second return value lets the caller demand a fresh readback
-- before the lease. A nil ratio hides the owned bar and fails closed.
function G:apply_dodge(ratio, fresh_authoritative)
    if not self.root or not alive(self.root) then return false, false end
    local bg = self._dodge_bg
    local fill = self._dodge_indicator
    if not bg or not alive(bg) or not fill or not alive(fill) then return false, false end
    local wanted = nil
    if isfinite(ratio) and ratio > 0 then wanted = clamp01(ratio) end
    -- Only a strictly true, already validated fresh source may take precedence
    -- over the captured health-effects channel. Any release (nil/zero) or a
    -- legacy one-arg caller clears the authority so the old precedence returns.
    local authoritative = fresh_authoritative == true and wanted ~= nil
    self._dodge_fresh_authoritative = authoritative
    local current = self._rendered_dodge_ratio
    local same = (wanted == nil and current == nil)
        or (wanted ~= nil and current ~= nil and math.abs(wanted - current) <= 1e-6)
    self._dodge_override = wanted
    self._dodge_hidden = (wanted == nil)
    if same then
        if wanted == nil then
            if not pcall(hide_if_visible, bg) then pcall(function() bg:set_visible(false) end) end
            if not pcall(hide_if_visible, fill) then pcall(function() fill:set_visible(false) end) end
        end
        return true, false
    end
    self:_layout()
    local now = self._rendered_dodge_ratio
    local accepted = (wanted == nil and now == nil)
        or (wanted ~= nil and now ~= nil and math.abs(wanted - now) <= 1e-6)
    if not accepted or self._render_ok ~= true then return false, true end
    local v1 = safe_get(function() return bg:visible() end)
    local v2 = safe_get(function() return fill:visible() end)
    local visible_ok
    if wanted == nil then
        visible_ok = v1 == false and v2 == false
    else
        visible_ok = v1 == true and v2 == true
    end
    return visible_ok == true, true
end

local function dimension_matches(d, key, value, verifier, index)
    if isfinite(value) and math.abs(value - d[key]) <= 0.01 then return true end
    if verifier then maniac_diag(verifier, "geometry", key, d[key], value, index) end
    return false
end

-- Diesel Object:shape() returns local x, y, w, h in one call. Read again
-- on every proof, including after a native setter. Only an absent method
-- permits scalar getters; a malformed tuple or exception fails the proof.
local function geometry_matches(p, d, verifier, index)
    local shape = p.shape
    if shape == nil then
        return dimension_matches(d, "x", p:x(), verifier, index)
            and dimension_matches(d, "y", p:y(), verifier, index)
            and dimension_matches(d, "w", p:w(), verifier, index)
            and dimension_matches(d, "h", p:h(), verifier, index)
    end
    local x, y, w, h = shape(p)
    return dimension_matches(d, "x", x, verifier, index)
        and dimension_matches(d, "y", y, verifier, index)
        and dimension_matches(d, "w", w, verifier, index)
        and dimension_matches(d, "h", h, verifier, index)
end

local function verify_expected(self)
    if self._skin and not self._skin:valid() then self._primitive_lost = true; return false end
    if self._value_surface and not value_bitmaps_valid(self) then return false end
    for diag_index, d in ipairs(self._expected) do
        local p = d.p
        if not p or not alive(p) then self._primitive_lost = true; maniac_diag("full", "primitive_alive", "alive", true, false, diag_index); return false end
        if not geometry_matches(p, d, "full", diag_index) then return false end
        local diag_visible = p:visible()
        if diag_visible ~= d.visible then maniac_diag("full", "visibility", "visible", d.visible, diag_visible, diag_index); return false end
        local alpha = p:alpha()
        if not isfinite(alpha) or math.abs(alpha - d.alpha) > 0.001 then maniac_diag("full", "alpha", "alpha", d.alpha, alpha, diag_index); return false end
        if d.text then
            local fs = p:font_size()
            if p:text() ~= d.text or not isfinite(fs) or math.abs(fs - d.fs) > 0.01 then maniac_diag("full", "text_style", "text_or_font_size", d.fs, fs, diag_index); return false end
            local _, _, tw, th = p:text_rect()
            if not isfinite(tw) or not isfinite(th) or tw < 0 or th < 0 or tw > d.w + 0.5 or th > d.h + 0.5 then maniac_diag_fit("full", d, tw, th, diag_index); return false end
        end
        if d.color then
            if type(p.color) ~= "function" or type(p.alpha) ~= "function" then maniac_diag("full", "color_getter", "color", "callable", "missing", diag_index); return false end
            local color = p:color()
            for _, key in ipairs(RGB_KEYS) do
                local actual = color and color[key]
                if not isfinite(actual) or math.abs(actual - d.color[key]) > 0.001 then
                    maniac_diag("full", "color", key, d.color[key], actual, diag_index)
                    return false
                end
            end
        end
        if d.layer then
            if type(p.layer) ~= "function" then maniac_diag("full", "layer_getter", "layer", "callable", "missing", diag_index); return false end
            local l = p:layer()
            if not isfinite(l) or math.abs(l - d.layer) > 0.01 then maniac_diag("full", "layer", "layer", d.layer, l, diag_index); return false end
        end
    end
    return true
end

function G:verify()
    if not self._render_ok or not self._expected then maniac_diag("full", "gauge_state", "render_ok", true, self._render_ok); return false end
    self._primitive_lost = false
    local ok, result = pcall(verify_expected, self)
    if not ok then maniac_diag("full", "gauge_getter_error", "error", "readable", result) end
    return ok and result == true
end

local function expected_entry_valid(d, diag_verifier, diag_index)
    local p = d and d.p
    if not p or not alive(p) then if diag_verifier then maniac_diag(diag_verifier, "primitive_alive", "alive", true, false, diag_index) end; return false end
    if not geometry_matches(p, d, diag_verifier, diag_index) then return false end
    local diag_visible = p:visible()
    if diag_visible ~= d.visible then if diag_verifier then maniac_diag(diag_verifier, "visibility", "visible", d.visible, diag_visible, diag_index) end; return false end
    local alpha = p:alpha()
    if not isfinite(alpha) or math.abs(alpha - d.alpha) > 0.001 then if diag_verifier then maniac_diag(diag_verifier, "alpha", "alpha", d.alpha, alpha, diag_index) end; return false end
    if d.text then
        local fs = p:font_size()
        if p:text() ~= d.text or not isfinite(fs) or math.abs(fs - d.fs) > 0.01 then if diag_verifier then maniac_diag(diag_verifier, "text_style", "text_or_font_size", d.fs, fs, diag_index) end; return false end
        local _, _, tw, th = p:text_rect()
        if not isfinite(tw) or not isfinite(th) or tw < 0 or th < 0 or tw > d.w + 0.5 or th > d.h + 0.5 then if diag_verifier then maniac_diag_fit(diag_verifier, d, tw, th, diag_index) end; return false end
    end
    if d.color then
        if type(p.color) ~= "function" or type(p.alpha) ~= "function" then if diag_verifier then maniac_diag(diag_verifier, "color_getter", "color", "callable", "missing", diag_index) end; return false end
        local color = p:color()
        for _, key in ipairs(RGB_KEYS) do
            local actual = color and color[key]
            if not isfinite(actual) or math.abs(actual - d.color[key]) > 0.001 then
                if diag_verifier then maniac_diag(diag_verifier, "color", key, d.color[key], actual, diag_index) end
                return false
            end
        end
    end
    if d.layer then
        if type(p.layer) ~= "function" then if diag_verifier then maniac_diag(diag_verifier, "layer_getter", "layer", "callable", "missing", diag_index) end; return false end
        local l = p:layer()
        if not isfinite(l) or math.abs(l - d.layer) > 0.01 then if diag_verifier then maniac_diag(diag_verifier, "layer", "layer", d.layer, l, diag_index) end; return false end
    end
    return true
end

local function expected_has_valid_primitive(expected, index, p, diag_verifier)
    -- No alive probe here: the only caller (verify_perk's valid helper) checks
    -- alive before the parent, and expected_entry_valid re-checks alive.
    local position = index[p]
    local d = position and expected[position]
    if diag_verifier and (d == nil or d.p ~= p) then
        maniac_diag(diag_verifier, "expected_identity", "descriptor", "current", "missing", position)
    end
    return d ~= nil and d.p == p and expected_entry_valid(d, diag_verifier, position)
end

local function apply_outline_pulse(self, outline, parent, alpha)
    if type(outline) ~= "table" then return false end
    for _, edge in ipairs(OUTLINE_EDGES) do
        local p = outline[edge]
        if not p or not alive(p) or p:parent() ~= parent then return false end
        local position = self._perk_expected_index[p]
        local d = position and self._expected[position]
        if not d or d.p ~= p then return false end
        local current = p:alpha()
        if not isfinite(current) then return false end
        if math.abs(current - alpha) > 1e-7 then
            if p:set_alpha(alpha) == false then return false end
            current = p:alpha()
            if not isfinite(current) or math.abs(current - alpha) > 0.001 then return false end
        end
        d.alpha = alpha
    end
    return true
end

-- Native animation intent only: no layout, clock or geometry repair here.
function G:apply_absorption_pulse(armor_alpha, health_alpha)
    if not isfinite(armor_alpha) or armor_alpha < 0 or armor_alpha > 1
        or not isfinite(health_alpha) or health_alpha < 0 or health_alpha > 1 then
        return false
    end
    if self._render_ok ~= true or self._perk_expected_source ~= self._expected
        or type(self._perk_expected_index) ~= "table" then return false end
    if not self._absorb_armor_outline
        or self._absorb_armor_outline.top ~= self._absorb_armor
        or type(self._absorb_health_outline) ~= "table"
        or type(self._absorb_health) ~= "table" then return false end
    if not apply_outline_pulse(self, self._absorb_armor_outline, self.root, armor_alpha) then
        return false
    end
    for i = 1, 4 do
        local outline = self._absorb_health_outline[i]
        if not outline or outline.top ~= self._absorb_health[i] then return false end
        if not apply_outline_pulse(self, outline, self.health_fill, health_alpha) then return false end
    end
    self._absorb_pulse_armor = armor_alpha
    self._absorb_pulse_health = health_alpha
    return true
end

-- File-scope helpers for the runtime-driven info-meter republish path so no
-- closures are allocated per publication. The parent probe is a protected
-- method call and the setter block is one protected function reached with
-- explicit arguments.
local function info_meter_parent(p)
    return p:parent()
end

local function info_meter_setters(p, x, y, w, h, visible, color, alpha, layer)
    p:set_shape(x, y, w, h)
    p:set_visible(visible)
    if color then p:set_color(color) end
    p:set_alpha(alpha)
    if layer then p:set_layer(layer) end
end

local function republish_info_meter(d, p, root, base_x, base_y, base_h, w, visible)
    if not p or not alive(p) then return false end
    local ok_parent, parent = pcall(info_meter_parent, p)
    if not ok_parent or parent ~= root then return false end
    if d.x == base_x and d.y == base_y and d.w == w and d.h == base_h
        and d.visible == visible then
        local ok_valid, valid = pcall(expected_entry_valid, d)
        if not ok_valid then return false end
        if valid == true then return true end
    end
    local ok = pcall(info_meter_setters, p, base_x, base_y, w, base_h,
        visible, d.color, d.alpha, d.layer)
    if not ok then return false end
    d.x, d.y, d.w, d.h = base_x, base_y, w, base_h
    d.visible = visible
    return true
end

-- Runtime-driven manager publication for the cocaine info meter. The source is
-- copied as DATA (known/current/total/max), never as an on-screen certificate
-- and never through _health_effects; render prefers it over the possibly stale
-- snapshot so a later _layout does not revert it. Geometry reuses the canonical
-- _perk_expected_index/_expected descriptors and the base armor_bg box width,
-- updating only the two owned shapes/visibility and their descriptor geometry
-- while preserving RGB/layer/alpha and original identities. A nil source
-- explicitly clears the publication without inventing data.
function G:apply_info_meter(source)
    if source == nil then
        -- A clear is unconditional: a released lease must never leave a stale
        -- owned publication behind, even with a broken render state.
        self._info_meter_publication = nil
        return true
    end
    if not self.root or not alive(self.root) then return false end
    if self._render_ok ~= true or type(self._expected) ~= "table" then return false end
    local index = self._perk_expected_index
    if self._perk_expected_source ~= self._expected or type(index) ~= "table" then return false end
    if type(source) ~= "table" then return false end
    if source.known ~= true then return false end
    if not isfinite(source.current) or source.current < 0 then return false end
    if not isfinite(source.total) or source.total < 0 then return false end
    if not isfinite(source.max) or source.max <= 0 then return false end
    local total_ratio = source.total / source.max
    local fill_ratio = source.current / source.max
    if not isfinite(total_ratio) or not isfinite(fill_ratio) then return false end
    local publication = self._info_meter_publication
    if type(publication) ~= "table"
        or publication.known ~= true
        or publication.current ~= source.current
        or publication.total ~= source.total
        or publication.max ~= source.max then
        publication = {
            known = true,
            current = source.current,
            total = source.total,
            max = source.max,
        }
        self._info_meter_publication = publication
    end
    local e = self._reference_scale or math.min(self._w / 440, self._h / 42)
    if not isfinite(e) or e <= 0 then return false end
    local bg_pos = index[self._info_meter_bg]
    local fill_pos = index[self._info_meter_fill]
    local armor_pos = index[self._armor_bg]
    if not bg_pos or not fill_pos or not armor_pos then return false end
    local expected = self._expected
    local bd, fd, ad = expected[bg_pos], expected[fill_pos], expected[armor_pos]
    if not bd or bd.p ~= self._info_meter_bg then return false end
    if not fd or fd.p ~= self._info_meter_fill then return false end
    if not ad or ad.p ~= self._armor_bg then return false end
    if not expected_entry_valid(ad) then return false end
    local base_x, base_y, base_w, base_h = ad.x, ad.y, ad.w, ad.h
    if not isfinite(base_x) or not isfinite(base_y)
        or not isfinite(base_w) or base_w <= 0
        or not isfinite(base_h) or base_h <= 0 then return false end
    local show_im = source.total > 0 or source.current > 0
    local im_bg_w = show_im and base_w * clamp01(total_ratio) or 0
    local im_fill_w = show_im and base_w * clamp01(fill_ratio) or 0
    local ok_bg = republish_info_meter(bd, self._info_meter_bg, self.root,
        base_x, base_y, base_h, im_bg_w, show_im)
    local ok_fill = republish_info_meter(fd, self._info_meter_fill, self.root,
        base_x, base_y, base_h, im_fill_w, show_im)
    return ok_bg and ok_fill
end

local function verify_perk_primitive(self, expected, index, diag_verifier, p, parent)
    if not p or not alive(p) or p:parent() ~= (parent or self.root) then
        if diag_verifier then
            maniac_diag(diag_verifier, "primitive_parent_or_alive", "parent", "owned", "unavailable_or_unexpected", index[p])
        end
        return false
    end
    local ends = self._caps and self._caps[p]
    if ends then
        for i=1,2 do
            local cap = ends[i]
            if not cap or not alive(cap) or cap:parent() ~= (parent or self.root)
                or not expected_has_valid_primitive(expected, index, cap, diag_verifier) then return false end
        end
    end
    return expected_has_valid_primitive(expected, index, p, diag_verifier)
end

-- Only the functions are reused. Every call rereads the live primitives
-- inside the same protected pass, including after a native animation write.
local function verify_perk_expected(self, kind, expected, index)
    if self._skin and not self._skin:valid() then return false end
    local diag_verifier = kind == "maniac" and "perk" or nil
    if not verify_perk_primitive(self, expected, index, diag_verifier, self.root, self._parent) then return false end
    if not verify_perk_primitive(self, expected, index, diag_verifier, self._armor_bg) then return false end
    if not verify_perk_primitive(self, expected, index, diag_verifier, self.armor_fill) then return false end
    if not verify_perk_primitive(self, expected, index, diag_verifier, self._health_bg) then return false end
    if not verify_perk_primitive(self, expected, index, diag_verifier, self.health_fill) then return false end
    local segments = self.health_segments
    if type(segments) ~= "table" then
        if diag_verifier then maniac_diag(diag_verifier, "segments", "segments", "table", type(segments)) end
        return false
    end
    for i = 1, 4 do
        local segment = segments[i]
        if type(segment) ~= "table" then
            if diag_verifier then maniac_diag(diag_verifier, "segment", "segment", "table", type(segment), i) end
            return false
        end
        if not verify_perk_primitive(self, expected, index, diag_verifier, segment.background, self.health_fill) then return false end
        if not verify_perk_primitive(self, expected, index, diag_verifier, segment.fill, self.health_fill) then return false end
        if segment.background_poly and (not verify_perk_primitive(self, expected, index, nil, segment.background_poly, self.health_fill)
            or not verify_perk_primitive(self, expected, index, nil, segment.fill_poly, self.health_fill)) then return false end
    end
    if self._unit and self._armor_track_poly then
        if not verify_perk_primitive(self, expected, index, diag_verifier, self._armor_track_poly)
            or not verify_perk_primitive(self, expected, index, diag_verifier, self._armor_fill_poly)
            or not verify_perk_primitive(self, expected, index, diag_verifier, self._health_track_poly) then return false end
    end
    if kind == "vitals" then
        if self._unit and self._armor_track_poly then
            local polys = self._marker_polys
            if type(polys) ~= "table" then return false end
            for i = 1, 3 do
                if not verify_perk_primitive(self, expected, index, nil, polys[i], self.health_fill) then return false end
            end
        end
        if self._unit then
            for i = 1, self._skin and 1 or 9 do
                if not verify_perk_primitive(self, expected, index, nil, self._shield[i], self.root)
                    or (i <= 3 and not verify_perk_primitive(self, expected, index, nil, self._armor_cut[i], self.root))
                    or (i <= 2 and not verify_perk_primitive(self, expected, index, nil, self._cross[i], self.root)) then return false end
            end
        end
        -- Verify the hidden armor cell too: it must stay hidden at zero capacity.
        if not verify_perk_primitive(self, expected, index, nil, self._delayed_armor)
            or not verify_perk_primitive(self, expected, index, nil, self.health_text)
            or not verify_perk_primitive(self, expected, index, nil, self.armor_text)
            or not verify_perk_primitive(self, expected, index, nil, self._health_value_bg)
            or not verify_perk_primitive(self, expected, index, nil, self._armor_value_bg) then return false end
        for i = 1, 4 do
            if not verify_perk_primitive(self, expected, index, nil, self._delayed_health[i], self.health_fill) then return false end
            if i < 4 and not verify_perk_primitive(self, expected, index, nil, self.markers[i], self.health_fill) then return false end
            if not self._value_surface then
                if not verify_perk_primitive(self, expected, index, nil, self._health_value_frame[i])
                    or not verify_perk_primitive(self, expected, index, nil, self._armor_value_frame[i]) then return false end
            end
        end
        if self._value_surface and not value_bitmaps_valid(self) then return false end
    elseif kind == "maniac" then
        if not verify_perk_primitive(self, expected, index, diag_verifier, self._info_meter_bg) then return false end
        if not verify_perk_primitive(self, expected, index, diag_verifier, self._info_meter_fill) then return false end
    elseif kind == "absorption" then
        local armor_outline = self._absorb_armor_outline
        if type(armor_outline) ~= "table" or armor_outline.top ~= self._absorb_armor then return false end
        for _, edge in ipairs(OUTLINE_EDGES) do
            if not verify_perk_primitive(self, expected, index, diag_verifier, armor_outline[edge]) then return false end
        end
        local health_outline = self._absorb_health_outline
        if type(health_outline) ~= "table" or type(self._absorb_health) ~= "table" then return false end
        for i = 1, 4 do
            local edges = health_outline[i]
            if type(edges) ~= "table" or edges.top ~= self._absorb_health[i] then return false end
            for _, edge in ipairs(OUTLINE_EDGES) do
                if not verify_perk_primitive(self, expected, index, diag_verifier, edges[edge], self.health_fill) then return false end
            end
        end
    else
        if not verify_perk_primitive(self, expected, index, diag_verifier, self._dodge_bg) then return false end
        if not verify_perk_primitive(self, expected, index, diag_verifier, self._dodge_indicator) then return false end
    end
    return true
end

function G:verify_perk(kind)
    if kind ~= "vitals" and kind ~= "maniac" and kind ~= "absorption" and kind ~= "dodge" then
        return false
    end
    if self._render_ok ~= true or type(self._expected) ~= "table" then
        if kind == "maniac" then maniac_diag("perk", "gauge_state", "render_ok", true, self._render_ok) end
        return false
    end
    local expected = self._expected
    local index = self._perk_expected_index
    if self._perk_expected_source ~= expected or type(index) ~= "table" then
        if kind == "maniac" then maniac_diag("perk", "expected_generation", "expected_index", "current", "missing_or_stale") end
        return false
    end
    local ok, result = pcall(verify_perk_expected, self, kind, expected, index)
    if not ok and kind == "maniac" then maniac_diag("perk", "gauge_getter_error", "error", "readable", result) end
    return ok and result == true
end

function G:destroy()
    if self._parent and self.root then
        safe_remove_owned(self._parent, self.root)
    end
    self.root = nil
    self._armor_track_poly = nil
    self._armor_fill_poly = nil
    self._health_track_poly = nil
    self._marker_polys = nil
    self._quad_vectors = nil
    self.health_fill = nil
    self._skin = nil
    self._armor_cut, self._shield, self._cross = nil, nil, nil
    self.health_segments = nil
    self._expected = nil
    self._hp_measure, self._ar_measure = nil, nil
    self._perk_expected_index = nil
    self._perk_expected_source = nil
    self._absorb_pulse_armor = nil
    self._absorb_pulse_health = nil
    self.armor_fill = nil
    self.markers = nil
    self.health_text = nil
    self.armor_text = nil
    self._health_bg = nil
    self._armor_bg = nil
    self._health_value_bg = nil
    self._armor_value_bg = nil
    self._health_value_frame = nil
    self._armor_value_frame = nil
    self._value_surface = nil
    self._stored_health_bg = nil
    self._stored_health_fill = nil
    self._info_meter_bg = nil
    self._info_meter_fill = nil
    self._info_meter_publication = nil
    self._dodge_bg = nil
    self._dodge_indicator = nil
    self._dodge_override = nil
    self._dodge_hidden = false
    self._dodge_fresh_authoritative = false
    self._rendered_dodge_ratio = nil
    self._delayed_armor = nil
    self._delayed_health = nil
    self._absorb_armor = nil
    self._absorb_armor_outline = nil
    self._absorb_health = nil
    self._absorb_health_outline = nil
    self._custom_health = nil
    self._copr_markers = nil
    self._copr_seg_x = nil
    self._copr_seg_w = nil
    self._health_effects = nil
    self._absorption_render_known = nil
    self._absorption_render_amount = nil
    self._parent = nil
end

kyohud.hud.gauge = M
return M
