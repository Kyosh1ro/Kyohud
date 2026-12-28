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
-- Balanced changes only the split player footer. Keep the DDS cuts at
-- their original aspect ratios and the horizontal thresholds independent.
local RAIL_SCALE = 1.5
local ARMOR_H = 5 * RAIL_SCALE
local BAR_GAP = 3
local HEALTH_H = 13 * RAIL_SCALE
local CUT_W = 2.522 * RAIL_SCALE
local VALUE_H = 38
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
local INK_NUMERIC_BG = Color(18/255, 26/255, 34/255)
local INK_NUMERIC_FRAME = Color(1, 0.35, 0.38, 0.42)
local OUTLINE_EDGES = {"top", "bottom", "left", "right"}


local function isfinite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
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

-- The four rails keep their roles for the lifetime of a mounted gauge.
-- An index hit alone could otherwise certify the fill in place of its track.
local PERK_RAILS = {"_armor_bg", "armor_fill", "_health_bg", "health_fill"}
local function rails_match(self)
    local rails = self._rails
    return rails and rails[1] == self._armor_bg and rails[2] == self.armor_fill
        and rails[3] == self._health_bg and rails[4] == self.health_fill
end

function M.new(parent, name, value_surface, split, fallback)
    local skin, caps
    local function new_rail(root, key, layer)
        if not skin then return nil end
        local body = root:rect({name=key, layer=layer, visible=false})
        caps[body] = {skin:bitmap(root,key.."_l","cap_l",layer), skin:bitmap(root,key.."_r","cap_r",layer), root}
        return body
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
                self._shield = strips(self.root, name .. "_shield", 2)
                self._armor_cut = strips(self.root, name .. "_cut", 1)
            end
            self._armor_track_poly = new_rail(self.root, name .. "_atrack", 1)
            self._armor_fill_poly = new_rail(self.root, name .. "_afillpoly", 1)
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
            if skin then
                self.health_segments[i].background_poly = new_rail(self.health_fill, name .. "_segment_bg_poly" .. i, 0)
                self.health_segments[i].fill_poly = new_rail(self.health_fill, name .. "_segment_fill_poly" .. i, 1)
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
        if skin then
            self._marker_polys = {}
            self._health_track_poly = new_rail(self.root, name .. "_htrack", 2)
        end
        for i = 1, 3 do
            local mr = self.health_fill:rect({ name = name .. "_mk" .. i, layer = 2 })
            mr:set_visible(true)
            pcall(function() mr:set_color(INK_DARK) end)
            self.markers[i] = mr
            if skin then
                self._marker_polys[i] = skin:bitmap(self.health_fill, name .. "_mkpoly" .. i, "divider", 2)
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
        if skin and not skin:valid() then return M.new(parent, name, value_surface, split, true) end
        return nil
    end

    self._rails = {self._armor_bg, self.armor_fill, self._health_bg, self.health_fill}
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

local function perk_part_owned(root, p)
    return p and alive(p) and alive(root) and p:parent() == root
end

local function apply_primitive(p, prior, x, y, w, h, visible, color, alpha, layer, owner)
    -- Managed perk pairs can change hands during a read or a setter.
    -- Never use the ownership check for one write to authorize the next.
    if not prior or prior.x ~= x or prior.y ~= y or prior.w ~= w or prior.h ~= h then
        if owner and not perk_part_owned(owner, p) then return false end
        p:set_shape(x, y, w, h)
    end
    if not prior or prior.visible ~= visible then
        if owner and not perk_part_owned(owner, p) then return false end
        p:set_visible(visible)
    end
    local recolor = color and (not prior or prior.color ~= color)
    if recolor then
        if owner and not perk_part_owned(owner, p) then return false end
        p:set_color(color)
    end
    -- Diesel may reset alpha when the tint changes.
    if recolor or not prior or prior.alpha ~= alpha then
        if owner and not perk_part_owned(owner, p) then return false end
        p:set_alpha(alpha)
    end
    if layer and (not prior or prior.layer ~= layer) then
        if owner and not perk_part_owned(owner, p) then return false end
        p:set_layer(layer)
    end
    return true
end

local function read_rgb(c) return c.r, c.g, c.b end

local function place_value_cell(place, surface, bg, frame, x, w, e, visible, u)
    if u then
        -- Blend the retained atlas or procedural underlay into the dark footer.
        local y = (54 - VALUE_H) / 2 * u
        place(bg, x, y, w, VALUE_H*u, INK_DARK, nil, nil, 4, .12, visible)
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
    place(bg, x, 0, w, h, INK_NUMERIC_BG, nil, nil, 4, .91, visible)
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

local function number_width(self, cache, p, text, other, e, fs, delta, metric, suffix)
    if not p or not alive(p) then
        self._primitive_lost, self._render_ok = true, false
        return 40 * e
    end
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

local full_gauge_verify

function G:render(health, armor, mode, multiplier, peer_color, health_effects, checked_gauge)
    if not self.root then return end
    if not rails_match(self) then
        self._primitive_lost, self._render_ok = true, false
        return
    end
    local delta = checked_gauge == self and self.verify == full_gauge_verify and self._render_ok == true
    self._health, self._armor = health, armor
    self._mode, self._multiplier = mode, multiplier
    self._peer_color = peer_color
    -- _layout reuses the last snapshot, including after a failed handoff.
    -- Only a fresh actor capture or a new publication may revive the meter.
    if self._info_meter_withdrawn and health_effects ~= self._health_effects then self._info_meter_withdrawn = nil end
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
    local function place(p, x, y, w, h, color, text, fs, layer, alpha, visible, owner)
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
            local ok, applied = pcall(apply_primitive, p, prior, x, y, w, h, visible, color, alpha, layer, owner)
            if not ok or not applied then self._render_ok = false end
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
        for i = 1, 4 do
            local p, px, py, pw, ph
            if i == 1 then p, px, py, pw, ph = top, ox, oy, ow, stroke
            elseif i == 2 then p, px, py, pw, ph = bottom, ox, oy + oh - stroke, ow, stroke
            elseif i == 3 then p, px, py, pw, ph = left, ox, oy, stroke, oh
            else p, px, py, pw, ph = right, ox + ow - stroke, oy, stroke, oh end
            place(p, px, py, pw, ph, INK_ABSORB, nil, nil, layer, alpha, visible)
        end
        return stroke
    end
    -- Each pair of DDS caps shares one centerline across both rails.
    -- Widths smaller than a cap still cover exactly the requested amount.
    local function place_quad(p, x, y, w, h, color, layer, alpha, visible, parent_y)
        local center = x + SLANT * (self._bar_center_y - parent_y - y - h*.5)
        local ends = self._caps[p]
        if ends then
            local cw = math.min(w, h*.35)
            local on = visible and cw > 0
            place(ends[1], center-cw*.5, y, cw, h, color, nil, nil, layer, alpha, on)
            place(p, center+cw*.5, y, w-cw, h, color, nil, nil, layer, alpha, on and w>cw)
            place(ends[2], center+w-cw*.5, y, cw, h, color, nil, nil, layer, alpha, on)
        else
            place(p, center+w*.5-h*.25, y, h*.5, h, color, nil, nil, layer, alpha, visible)
        end
    end
    local u = self._unit
    local font_scale = u or e
    local value_fs = u and 27.6*u or 24*e
    self._hp_measure = self._hp_measure or {}
    self._ar_measure = self._ar_measure or {}
    local hw = number_width(self, self._hp_measure, self.health_text, ht,
        mode == "real" and fmt_pct(health) or fmt_real(health, multiplier), font_scale, value_fs, delta, health, u and hp_ink)
    local aw = number_width(self, self._ar_measure, self.armor_text, at,
        converted and "" or mode == "real" and fmt_pct(armor) or fmt_real(armor, multiplier), font_scale, value_fs, delta, armor, u and INK_NUMERIC_FRAME)
    local bx, by = 14 * e + hw + 12 * e, 3 * e
    local bw = self._w - 28 * e - hw - 12 * e - (converted and 0 or aw + 12 * e)
    local ah, inset, hy = 26 * e, 6 * e, by + 6 * e
    if u then
        -- Centered slanted bars with equal side zones for the two readings.
        hw, aw = math.max(hw, 48*u), math.max(aw, 48*u)
        local block_h = BAR_BLOCK_H * u
        local shear = SLANT * block_h / 2
        -- Allow 8u past the nearest slanted edge. On the narrow standalone
        -- footer, six-digit values can use up to 6u of that padding on
        -- either side of each group. Never shrink or truncate the digits.
        local clearance = 2 * (8*u + shear)
        local right_req = converted and 0 or aw + 33*u + clearance
        bx = math.max(hw + 32*u + clearance, right_req)
        if not converted and self._w - 2*bx < 32*u then
            bx = math.max(bx - 12*u, (self._w - 32*u) / 2)
        end
        bw = self._w - bx - (converted and 14*u or bx)
        by = (self._h - block_h) / 2
        ah = ARMOR_H * u
        inset = 0
        hy = by + ah + BAR_GAP * u
        self._bar_center_y = self._h / 2
    else
        self._bar_center_y = nil
    end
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
    if not self._info_meter_withdrawn and im ~= nil and im.known == true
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
        place(self.armor_fill, bx, by, bw * ar, ah, INK_ARMOR, nil, nil, nil, nil, show_armor and (not u or ar > 0))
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
        INK_INFO_BG, nil, nil, 2, 0.3, show_im, self.root)
    place(self._info_meter_fill, bx, by, im_fill_w, ah,
        INK_INFO_FILL, nil, nil, 2, 0.65, show_im, self.root)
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
    local stored_y = u and hy + ih + 2.5*u or 35*e
    place(self._stored_health_bg, bx, stored_y, show_stored and bw or 0, 4 * e,
        INK_DARK, nil, nil, 2, nil, show_stored)
    place(self._stored_health_fill, bx, stored_y, show_stored and bw * stored_fill_ratio or 0, 4 * e,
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
        INK_OUTER_TRACK, nil, nil, 2, 0.35, show_dodge, self.root)
    place(self._dodge_indicator, bx, by, dodge_w, ah,
        INK_DODGE, nil, nil, 2, 0.55, show_dodge, self.root)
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
            -- Center on the true gap. Rounding one side of the midpoint
            -- displaces the 50% line relative to the armor notch above it.
            local thickness = u and CUT_W*u or math.ceil(3*e)
            local marker_x = x + sw + (gap-thickness)*.5
            if not u then marker_x = math.floor(marker_x+.5) end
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
    local ty, line_h = 4*e, value_fs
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
        ty, line_h = (self._h - VALUE_H*u) / 2, VALUE_H*u
        local cross, shield = self._cross, self._shield
        local cut_center = bx + bw/2
        if self._skin then
            place(cross[1], icon_x, cy - 10*u, 20*u, 20*u, hp_ink, nil, nil, 5)
            place(shield[1], shield_x, cy - 11*u, 21*u, 22*u, INK_ARMOR, nil, nil, 5, nil, show_armor)
            local axis = cut_center + SLANT * (cy - by - ah*.5)
            place(self._armor_cut[1], axis - ah/2, by, ah, ah, INK_OUTER_TRACK, nil, nil, 5, nil, show_armor)
        else
            place(cross[1], icon_x + 2*u, cy - 3*u, 16*u, 6*u, hp_ink, nil, nil, 5)
            place(cross[2], icon_x + 7*u, cy - 8*u, 6*u, 16*u, hp_ink, nil, nil, 5)
            -- Rectangular shield with a dark inset, never a staircase.
            place(shield[1], shield_x+2.5*u, cy-9*u, 16*u, 18*u, INK_ARMOR, nil, nil, 5, nil, show_armor)
            place(shield[2], shield_x+5.5*u, cy-6*u, 10*u, 12*u, INK_DARK, nil, nil, 6, nil, show_armor)
            place(self._armor_cut[1], cut_center-CUT_W*u/2, by, CUT_W*u, ah,
                INK_OUTER_TRACK, nil, nil, 5, nil, show_armor)
        end
    end
    place(self.health_text, htx, ty, hw, line_h, u and INK_ARMOR or hp_ink, ht, value_fs, 6)
    place(self.armor_text, atx, ty, aw, line_h, INK_ARMOR, at, value_fs, 6, nil, not converted)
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

-- Try each owned rectangle independently: a geometry failure must not stop
-- the visibility write, nor prevent withdrawal of the other half. Alpha is
-- only an emergency stop; a rejected hide still invalidates the render.
local function hide_perk_part(root, p)
    if not p or not alive(p) then return false end
    if p:visible() == false then return true end
    if p:parent() ~= root then return false end
    p:set_visible(false)
    return p:visible() == false
end

local function mute_perk_part(root, p)
    if p and alive(p) and p:parent() == root then p:set_alpha(0) end
end

local function withdraw_perk_part(root, p)
    local ok, hidden = pcall(hide_perk_part, root, p)
    if ok and hidden then return true end
    pcall(mute_perk_part, root, p)
    return false
end

local function perk_pair_owned(root, bg, fill)
    return perk_part_owned(root, bg) and perk_part_owned(root, fill)
end

-- A managed publication only changes the blue pair. The full readback is
-- also required at both edges: drift or a replaced verifier needs a layout.
-- A lost owner or rejected write is a refusal, never a request to repaint.
local function resize_dodge(self, bg, fill, wanted)
    local expected, index, root = self._expected, self._perk_expected_index, self.root
    if self.verify ~= full_gauge_verify or not index or self._perk_expected_source ~= expected
        or not self:verify() then return nil end
    if self.root ~= root or self._dodge_bg ~= bg or self._dodge_indicator ~= fill
        or self._expected ~= expected or self._perk_expected_index ~= index
        or not perk_pair_owned(root, bg, fill) then return false end
    local base, d = expected[index[bg]], expected[index[fill]]
    if not base or base.p ~= bg or not d or d.p ~= fill or base.visible ~= d.visible
        or base.visible ~= (self._rendered_dodge_ratio ~= nil)
        or d.x ~= base.x or d.y ~= base.y or d.h ~= base.h or not isfinite(base.w) or base.w <= 0 then
        return nil
    end
    local visible = wanted ~= nil
    local width = visible and base.w * wanted or 0
    if fill:set_shape(base.x, base.y, width, base.h) == false then return false end
    if visible ~= base.visible then
        -- Keep the track at full width on retirement, as in a full layout.
        -- Both visibility writes are retried independently on withdrawal.
        if not visible and (not perk_part_owned(root, bg)
            or bg:set_shape(base.x, base.y, base.w, base.h) == false) then return false end
        if not perk_part_owned(root, bg) or bg:set_visible(visible) == false
            or not perk_part_owned(root, fill) or fill:set_visible(visible) == false then return false end
        base.visible, d.visible = visible, visible
    end
    d.w = width
    -- Zero has no subsequent lease check. Detect a silent shape refusal here.
    if not visible and not full_gauge_verify(self) then return false end
    self._rendered_dodge_ratio = wanted
    return true
end

local function both_visible(bg, fill)
    return bg:visible() == true and fill:visible() == true
end

-- The second return asks the caller for a fresh readback before leasing.
function G:apply_dodge(ratio, fresh_authoritative)
    if not self.root or not alive(self.root) then return false, false end
    local bg, fill = self._dodge_bg, self._dodge_indicator
    local wanted = nil
    if isfinite(ratio) and ratio > 0 then wanted = clamp01(ratio) end
    local authoritative = fresh_authoritative == true and wanted ~= nil
    local current = self._rendered_dodge_ratio
    local same = (wanted == nil and current == nil)
        or (wanted ~= nil and current ~= nil and math.abs(wanted - current) <= 1e-6)
    self._dodge_fresh_authoritative = authoritative
    self._dodge_override = wanted
    self._dodge_hidden = (wanted == nil)
    if wanted or not same then
        local ok, owned = pcall(perk_pair_owned, self.root, bg, fill)
        if not ok or not owned then
            self._render_ok = false
        elseif same then
            return true, false
        else
            local resized
            if authoritative or not wanted then
                ok, resized = pcall(resize_dodge, self, bg, fill, wanted)
            end
            if ok and resized == nil then ok = pcall(self._layout, self) end
            if not ok or resized == false then self._render_ok = false end
        end
    end
    local now = self._rendered_dodge_ratio
    if not wanted then
        local back_hidden = withdraw_perk_part(self.root, bg)
        local fill_hidden = withdraw_perk_part(self.root, fill)
        self._rendered_dodge_ratio = nil
        if not back_hidden or not fill_hidden or now ~= nil then self._render_ok = false end
        return self._render_ok == true, not same
    end
    if not self._render_ok or not now or math.abs(wanted - now) > 1e-6 then return false, true end
    local ok, visible = pcall(both_visible, bg, fill)
    return ok and visible == true, true
end

local function dimension_matches(d, key, value)
    return isfinite(value) and math.abs(value - d[key]) <= 0.01
end

-- Diesel Object:shape() returns local x, y, w, h in one call. Read again
-- on every proof, including after a native setter. Only an absent method
-- permits scalar getters; a malformed tuple or exception fails the proof.
local function geometry_matches(p, d)
    local shape = p.shape
    if shape == nil then
        return dimension_matches(d, "x", p:x())
            and dimension_matches(d, "y", p:y())
            and dimension_matches(d, "w", p:w())
            and dimension_matches(d, "h", p:h())
    end
    local x, y, w, h = shape(p)
    -- Common Diesel tuple: no dynamic key dispatch on a valid shape.
    return type(x) == "number" and type(y) == "number" and type(w) == "number" and type(h) == "number"
        and math.abs(x - d.x) <= 0.01 and math.abs(y - d.y) <= 0.01
        and math.abs(w - d.w) <= 0.01 and math.abs(h - d.h) <= 0.01
end

-- Each group is read once per proof. Positive tolerance comparisons reject
-- non-finite differences (including NaN); never cache a Diesel value.
local function color_matches(actual, target, key)
    return type(actual) == "number" and math.abs(actual - target[key]) <= 0.001
end

local function expected_entry_valid(d, full)
    local p = d and d.p
    if not p or not alive(p) then
        if full then full._primitive_lost = true end
        return false
    end
    if not geometry_matches(p, d) then return false end
    if p:visible() ~= d.visible then return false end
    local get_alpha = p.alpha
    local alpha = get_alpha(p)
    if not isfinite(alpha) or math.abs(alpha - d.alpha) > 0.001 then return false end
    if d.text then
        local fs = p:font_size()
        if p:text() ~= d.text or not isfinite(fs) or math.abs(fs - d.fs) > 0.01 then return false end
        local _, _, tw, th = p:text_rect()
        if not isfinite(tw) or not isfinite(th) or tw < 0 or th < 0 or tw > d.w + 0.5 or th > d.h + 0.5 then return false end
    end
    if d.color then
        local get_color = p.color
        if type(get_color) ~= "function" or type(get_alpha) ~= "function" then return false end
        local color = get_color(p)
        local target = d.color
        if not color_matches(color and color.r, target, "r")
            or not color_matches(color and color.g, target, "g")
            or not color_matches(color and color.b, target, "b") then return false end
    end
    if d.layer then
        local get_layer = p.layer
        if type(get_layer) ~= "function" then return false end
        local l = get_layer(p)
        if not isfinite(l) or math.abs(l - d.layer) > 0.01 then return false end
    end
    return true
end

local function verify_expected(self)
    if not rails_match(self) then self._primitive_lost = true; return false end
    if self._skin and not self._skin:valid() then self._primitive_lost = true; return false end
    if self._value_surface and not value_bitmaps_valid(self) then return false end
    for _, d in ipairs(self._expected) do
        if not expected_entry_valid(d, self) then return false end
    end
    return true
end

function G:verify()
    if not self._render_ok or not self._expected then return false end
    self._primitive_lost = false
    local ok, result = pcall(verify_expected, self)
    return ok and result == true
end
full_gauge_verify = G.verify
G._builtin_verify = full_gauge_verify

-- HUDTeammate's Leech notches follow the current radial animation, not
-- necessarily the (unrounded) number printed beside the health gauge.
-- The runtime has already qualified the entire ordinal population.
function G:apply_copr_visibility(n, first)
    local index = self._perk_expected_index
    local markers = self._copr_markers
    if not self._render_ok or not index or self._perk_expected_source ~= self._expected
        or not markers or #markers < n or not first or first < 1 or first > n + 1 then return false end
    for i = 1, n do
        local p = markers[i]
        local d = self._expected[index[p]]
        if not d or d.p ~= p or not alive(p) or p:parent() ~= self.health_fill then return false end
        local want = i >= first
        if d.visible ~= want then
            if p:set_visible(want) == false then return false end
            d.visible = want
        end
        if p:visible() ~= want then return false end
    end
    return true
end

local function expected_has_valid_primitive(expected, index, p)
    -- No alive probe here: the only caller (verify_perk's valid helper) checks
    -- alive before the parent, and expected_entry_valid re-checks alive.
    local position = index[p]
    local d = position and expected[position]
    return d ~= nil and d.p == p and expected_entry_valid(d)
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

-- Read the old entry before using it as a delta. A repeated value still
-- repairs drift; a changed width does not recolor a valid rectangle. Check
-- the new geometry as well: Diesel setters can fail without throwing.
local function apply_meter_part(d, p, root, x, y, h, w, visible)
    if not perk_part_owned(root, p) then return false end
    local prior = expected_entry_valid(d) and d or nil
    if prior and d.x == x and d.y == y and d.w == w and d.h == h and d.visible == visible then
        return perk_part_owned(root, p)
    end
    if not apply_primitive(p, prior, x, y, w, h, visible, d.color, d.alpha, d.layer, root) then return false end
    d.x, d.y, d.w, d.h, d.visible = x, y, w, h, visible
    return expected_entry_valid(d) and perk_part_owned(root, p)
end

local function republish_info_meter(...)
    local ok, applied = pcall(apply_meter_part, ...)
    return ok and applied == true
end

-- A failed publication must also withdraw a half-painted pair. Keep the
-- retained geometry: an ordinary capture can republish on these same parts.
local function withdraw_meter_part(self, p)
    local hidden = withdraw_perk_part(self.root, p)
    local index = self._perk_expected_index
    local pos = index and index[p]
    local d = pos and self._expected and self._expected[pos]
    if hidden and d and d.p == p and self._perk_expected_source == self._expected then
        d.visible = false
    else
        self._render_ok = false
    end
end

-- Runtime-driven manager publication for the cocaine info meter. The source is
-- copied as DATA (known/current/total/max), never as an on-screen certificate
-- and never through _health_effects; render prefers it over the possibly stale
-- snapshot so a later _layout does not revert it. Geometry reuses the canonical
-- _perk_expected_index/_expected descriptors and the base armor_bg box width,
-- updating only the two owned shapes/visibility and their descriptor geometry
-- while preserving RGB/layer/alpha and original identities. A nil source
-- explicitly clears the publication without inventing data.
function G:apply_info_meter(source, withdraw)
    if source == nil then
        -- A clear is unconditional: a released lease must never leave a stale
        -- owned publication behind, even with a broken render state.
        self._info_meter_publication = nil
        if withdraw and self.root and alive(self.root) then
            self._info_meter_withdrawn = true
            withdraw_meter_part(self, self._info_meter_bg)
            withdraw_meter_part(self, self._info_meter_fill)
        end
        return true
    end
    if not self.root or not alive(self.root) or not rails_match(self) then return false end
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
    if not ok_bg or not ok_fill then return false end
    self._info_meter_withdrawn = nil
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
    return true
end

local function verify_perk_primitive(self, expected, index, p, parent)
    if not p or not alive(p) or p:parent() ~= (parent or self.root) then
        return false
    end
    local ends = self._caps and self._caps[p]
    if ends then
        for i=1,2 do
            local cap = ends[i]
            if not cap or not alive(cap) or cap:parent() ~= (parent or self.root)
                or not expected_has_valid_primitive(expected, index, cap) then return false end
        end
    end
    return expected_has_valid_primitive(expected, index, p)
end

-- Only the functions are reused. Every call rereads the live primitives
-- inside the same protected pass, including after a native animation write.
local function verify_perk_expected(self, kind, expected, index)
    if self._skin and not self._skin:valid() then return false end
    if not verify_perk_primitive(self, expected, index, self.root, self._parent) then return false end
    local rails = self._rails
    if not rails then return false end
    for i = 1, #PERK_RAILS do
        local p = self[PERK_RAILS[i]]
        if p ~= rails[i] or not verify_perk_primitive(self, expected, index, p) then return false end
    end
    local segments = self.health_segments
    if type(segments) ~= "table" then
        return false
    end
    for i = 1, 4 do
        local segment = segments[i]
        if type(segment) ~= "table" then
            return false
        end
        if not verify_perk_primitive(self, expected, index, segment.background, self.health_fill) then return false end
        if not verify_perk_primitive(self, expected, index, segment.fill, self.health_fill) then return false end
        if segment.background_poly and (not verify_perk_primitive(self, expected, index, segment.background_poly, self.health_fill)
            or not verify_perk_primitive(self, expected, index, segment.fill_poly, self.health_fill)) then return false end
    end
    if self._unit and self._armor_track_poly then
        if not verify_perk_primitive(self, expected, index, self._armor_track_poly)
            or not verify_perk_primitive(self, expected, index, self._armor_fill_poly)
            or not verify_perk_primitive(self, expected, index, self._health_track_poly) then return false end
    end
    if kind == "vitals" then
        if self._unit and self._armor_track_poly then
            local polys = self._marker_polys
            if type(polys) ~= "table" then return false end
            for i = 1, 3 do
                if not verify_perk_primitive(self, expected, index, polys[i], self.health_fill) then return false end
            end
        end
        if self._unit then
            for i = 1, self._skin and 1 or 2 do
                if not verify_perk_primitive(self, expected, index, self._shield[i], self.root)
                    or (i == 1 and not verify_perk_primitive(self, expected, index, self._armor_cut[i], self.root))
                    or not verify_perk_primitive(self, expected, index, self._cross[i], self.root) then return false end
            end
        end
        -- Verify the hidden armor cell too: it must stay hidden at zero capacity.
        if not verify_perk_primitive(self, expected, index, self._delayed_armor)
            or not verify_perk_primitive(self, expected, index, self.health_text)
            or not verify_perk_primitive(self, expected, index, self.armor_text)
            or not verify_perk_primitive(self, expected, index, self._health_value_bg)
            or not verify_perk_primitive(self, expected, index, self._armor_value_bg) then return false end
        for i = 1, 4 do
            if not verify_perk_primitive(self, expected, index, self._delayed_health[i], self.health_fill) then return false end
            if i < 4 and not verify_perk_primitive(self, expected, index, self.markers[i], self.health_fill) then return false end
            if not self._value_surface then
                if not verify_perk_primitive(self, expected, index, self._health_value_frame[i])
                    or not verify_perk_primitive(self, expected, index, self._armor_value_frame[i]) then return false end
            end
        end
        if self._value_surface and not value_bitmaps_valid(self) then return false end
    elseif kind == "maniac" then
        if not verify_perk_primitive(self, expected, index, self._info_meter_bg) then return false end
        if not verify_perk_primitive(self, expected, index, self._info_meter_fill) then return false end
    elseif kind == "absorption" then
        local armor_outline = self._absorb_armor_outline
        if type(armor_outline) ~= "table" or armor_outline.top ~= self._absorb_armor then return false end
        for _, edge in ipairs(OUTLINE_EDGES) do
            if not verify_perk_primitive(self, expected, index, armor_outline[edge]) then return false end
        end
        local health_outline = self._absorb_health_outline
        if type(health_outline) ~= "table" or type(self._absorb_health) ~= "table" then return false end
        for i = 1, 4 do
            local edges = health_outline[i]
            if type(edges) ~= "table" or edges.top ~= self._absorb_health[i] then return false end
            for _, edge in ipairs(OUTLINE_EDGES) do
                if not verify_perk_primitive(self, expected, index, edges[edge], self.health_fill) then return false end
            end
        end
    else
        if not verify_perk_primitive(self, expected, index, self._dodge_bg) then return false end
        if not verify_perk_primitive(self, expected, index, self._dodge_indicator) then return false end
    end
    return true
end

function G:verify_perk(kind)
    if kind ~= "vitals" and kind ~= "maniac" and kind ~= "absorption" and kind ~= "dodge" then
        return false
    end
    if self._render_ok ~= true or type(self._expected) ~= "table" then
        return false
    end
    local expected = self._expected
    local index = self._perk_expected_index
    if self._perk_expected_source ~= expected or type(index) ~= "table" then
        return false
    end
    local ok, result = pcall(verify_perk_expected, self, kind, expected, index)
    return ok and result == true
end
-- This verifier checks root liveness and its actual parent inside pcall.
G._checks_root_parent = G.verify_perk

function G:destroy()
    if self._parent and self.root then
        safe_remove_owned(self._parent, self.root)
    end
    self.root = nil
    self._armor_track_poly = nil
    self._armor_fill_poly = nil
    self._health_track_poly = nil
    self._marker_polys = nil
    self.health_fill = nil
    self._skin = nil
    self._armor_cut, self._shield, self._cross = nil, nil, nil
    self.health_segments = nil
    self._expected = nil
    self._rails = nil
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
    self._info_meter_withdrawn = nil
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
