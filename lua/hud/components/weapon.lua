kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then
    Kyosh1roHUD = kyohud
end

kyohud.hud = kyohud.hud or {}

local FONT = "fonts/font_medium_mf"
local INK = Color(1, 1, 1)
local DIM = Color(.43, .47, .51)
local SECONDARY = Color(.73, .75, .78)
local NIGHT = Color(18/255, 26/255, 34/255)
local MODE_INK = Color(17/255, 23/255, 26/255)
local MODE_BG = Color(239/255, 243/255, 245/255)
local AMMO_DIM = Color(89/255, 97/255, 106/255)
local AMMO_WARNING = {empty = Color(.9,.3,.3), low = Color(.9,.9,.3)}
local AMMO_MIN_DIGITS = 3
local AMMO_PAD_X = 6
local COUNTER_GAP = 5
local MODE_FONT = 17
local MODE_PAD_X = 6

local function style(p, color, alpha)
    local c = p:color()
    return c and math.abs(c.r-color.r)<.001 and math.abs(c.g-color.g)<.001
        and math.abs(c.b-color.b)<.001 and math.abs(p:alpha()-alpha)<.001
end

local function isfinite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function live(p)
    if p == nil or type(alive) ~= "function" then return false end
    local ok, result = pcall(alive, p)
    return ok and result == true
end

local function near(a, b)
    return isfinite(a) and isfinite(b) and math.abs(a-b) <= 0.05
end

local function shape(p, x, y, w, h)
    if p:x() ~= x or p:y() ~= y or p:w() ~= w or p:h() ~= h then
        p:set_shape(x, y, w, h)
    end
end

local ALLOWED_MODES = {single = true, auto = true, burst = true, volley = true}

-- Minimum three digits: leading zeros are dimmed, the significant digits carry warnings.
-- Unknown (--), negative and wide values are preserved verbatim.
local function format_ammo(value)
    if value == nil then return "--", 0 end
    local text = tostring(value)
    if #text < AMMO_MIN_DIGITS and text:match("^%d+$") then
        local pad = AMMO_MIN_DIGITS - #text
        return string.rep("0", pad) .. text, pad
    end
    return text, 0
end

local function apply_ammo_range(p, pad, fit, recolored)
    if pad and pad > 0 and type(p.set_range_color) == "function" then
        if not recolored and fit.padded == p then return end
        fit.padded = nil
        if p:set_range_color(0, pad, AMMO_DIM) ~= false then fit.padded = p end
    end
end

local function mode_label(slot, texts)
    local key = slot.fire_mode
    local label = ALLOWED_MODES[key] and texts[key] or "--"
    if slot.alt_fire then return label .. " " .. (texts.alt or "ALT") end
    return label
end

local function show(p, visible, ink, alpha)
    local recolored = visible and not style(p, ink, alpha)
    if recolored then
        p:set_color(ink)
        p:set_alpha(alpha)
    end
    if p:visible() ~= visible then p:set_visible(visible) end
    return recolored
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

local W = {}
W.__index = W

local M = {}

function M.new(parent, name)
    if not parent or not name then return nil end

    if not live(parent) then return nil end

    local existing = nil
    local child_ok = pcall(function()
        assert(type(parent.child) == "function", "collision lookup unavailable")
        existing = parent:child(name)
    end)
    if not child_ok or existing then return nil end

    local self = setmetatable({}, W)
    self._parent = parent
    self._name = name
    self._x = 0
    self._y = 0
    self._w = 0
    self._h = 0

    local ok = pcall(function()
        self._root = parent:panel({ name = name, layer = 1 })
        self._root:set_visible(true)
        self._background = self._root:rect({name="background",layer=0,color=NIGHT})
        self._mode_bg = self._root:rect({name="mode_bg",layer=0,color=MODE_BG})

        self._name_text = self._root:text({ name = name .. "_name", font = FONT, layer = 1, color = INK })
        self._name_text:set_visible(true)
        pcall(function() self._name_text:set_font_size(16) end)

        self._ammo_text = self._root:text({ name = name .. "_clip", font = "fonts/font_large_mf", layer = 1 })
        self._clip_text = self._ammo_text
        self._reserve_text = self._root:text({ name = name .. "_reserve", font = "fonts/font_large_mf", layer = 1 })
        self._ammo_text:set_visible(true)
        pcall(function() self._ammo_text:set_font_size(14) end)

        self._mode_text = self._root:text({ name = name .. "_mode", font = FONT, layer = 1, color = MODE_INK })
        self._mode_text:set_visible(true)
        pcall(function() self._mode_text:set_font_size(14) end)
    end)

    if not ok or not self._root then
        if self._root and parent then
            safe_remove_owned(parent, self._root)
        end
        return nil
    end

    self._last_name = nil
    self._last_ammo = nil
    self._last_mode = nil
    self._last_selected = nil
    self._compact_selected = false

    return self
end

function W:layout(x, y, w, h)
    if not self._root then return end

    local alive_ok = pcall(function()
        if type(alive) ~= "function" then error("no alive") end
        if not alive(self._root) then error("dead root") end
    end)
    if not alive_ok then return end

    local ax, ay, aw, ah = x or 0, y or 0, w or 0, h or 0
    if not (isfinite(ax) and isfinite(ay) and isfinite(aw) and isfinite(ah)) then return end
    if aw <= 0 or ah <= 0 then return end

    self._x = ax
    self._y = ay
    self._w = aw
    self._h = ah

    pcall(shape, self._root, self._x, self._y, self._w, self._h)

    self:_layout_texts()
end

local function layout_compact(self, shapes)
    for key, r in pairs(shapes) do shape(self[key], r[1], r[2], r[3], r[4]) end
end

function W:_layout_texts()
    if self._compact then
        local g=self:_compact_shapes()
        pcall(layout_compact, self, g)
        return
    end
    local w = self._w
    local h = self._h
    if not (isfinite(w) and isfinite(h) and w > 0 and h > 0) then return end

    local alive_ok = pcall(function()
        if type(alive) ~= "function" then error("no alive") end
        if not alive(self._root) then error("dead root") end
        if self._name_text and not alive(self._name_text) then error("dead name_text") end
        if self._ammo_text and not alive(self._ammo_text) then error("dead ammo_text") end
        if self._mode_text and not alive(self._mode_text) then error("dead mode_text") end
    end)
    if not alive_ok then return end

    local half_h = h * .25

    pcall(function()
        if self._name_text then
            shape(self._name_text, 0, 0, w * .63, half_h)
        end

        if self._ammo_text then
            shape(self._ammo_text, 0, half_h, w * .65, h - half_h)
            shape(self._reserve_text, w * .67, half_h, w * .33, h - half_h)
        end

        if self._mode_text then
            shape(self._mode_text, w * .65, 0, w * .35, half_h)
        end
    end)
end

-- Only native measurement is used for fitting. Geometry-only fixtures may omit it.
local function measured(p)
    if type(p.text_rect) ~= "function" then return nil end
    local _, _, w, h = p:text_rect()
    assert(isfinite(w) and isfinite(h), "invalid weapon text measurement")
    return w, h
end

local function trim_utf8(text)
    local last = #text
    while last > 0 and text:byte(last) >= 128 and text:byte(last) < 192 do last = last - 1 end
    return text:sub(1, last - 1)
end

function W:_fit_text(p, key, source, size)
    self._fit_cache = self._fit_cache or {}
    local cached = self._fit_cache[key]
    local width, height = p:w(), p:h()
    if not cached or cached.source ~= source or cached.size ~= size
        or cached.w ~= width or cached.h ~= height then
        local fitted, font = source, size
        if p:font_size() ~= font then p:set_font_size(font) end
        if p:text() ~= fitted then p:set_text(fitted) end
        local tw, th = measured(p)
        if tw and (tw > width or th > height) then
            font = math.max(6, math.min(font, font * math.min(width / math.max(tw, 1), height / math.max(th, 1))))
            if p:font_size() ~= font then p:set_font_size(font) end
            tw, th = measured(p)
            local remaining = source
            while key == "name" and tw > width and #remaining > 0 do
                remaining = trim_utf8(remaining)
                fitted = remaining .. "..."
                p:set_text(fitted)
                tw, th = measured(p)
            end
        end
        cached = {source=source, size=size, w=width, h=height, text=fitted, font=font}
        self._fit_cache[key] = cached
    end
    if p:text() ~= cached.text then cached.padded = nil; p:set_text(cached.text) end
    if p:font_size() ~= cached.font then cached.padded = nil; p:set_font_size(cached.font) end
    return cached.text, cached.font
end

local function check_render_nodes(self)
    if type(alive) ~= "function" then error("no alive") end
    if not alive(self._root) then error("dead root") end
    if self._name_text and not alive(self._name_text) then error("dead name_text") end
    if self._ammo_text and not alive(self._ammo_text) then error("dead ammo_text") end
    if self._mode_text and not alive(self._mode_text) then error("dead mode_text") end
end

local function render_card(self, selected, name_str, ammo_str, reserve_str, mode_str)
    self._compact_selected = selected == true
    self:_layout_texts()

    shape(self._root, self._x, self._y, self._w, self._h)

    local scale = self._compact or self._h / 120

    if self._compact then
        self._last_name = ""
        self._name_size = 16 * scale
        if self._name_text:text() ~= "" then self._name_text:set_text("") end
        if not near(self._name_text:font_size(), self._name_size) then self._name_text:set_font_size(self._name_size) end
    else
        self._last_name, self._name_size = self:_fit_text(self._name_text, "name", name_str, math.max(6, self._compact_header_font or 16 * scale))
    end

    local clip_fs, res_fs
    if self._compact then
        clip_fs = math.max(6, (selected and (self._short_band and 42 or 60) or 26) * scale * self._compact_clip_scale)
        res_fs = math.max(6, (selected and 23 or 20) * scale)
    else
        clip_fs = math.max(6, (selected and 60 or 36) * scale)
        res_fs = math.max(6, (selected and 22 or 16) * scale)
    end
    self._last_ammo, self._ammo_size = self:_fit_text(self._ammo_text, "ammo", ammo_str, clip_fs)
    self._last_reserve, self._reserve_size = self:_fit_text(self._reserve_text, "reserve", reserve_str, res_fs)


    local mode_fs = math.max(6, self._compact_header_font or 12 * scale)
    if self._compact and not selected then
        self._last_mode = mode_str
        self._mode_size = mode_fs
    else
        self._last_mode, self._mode_size = self:_fit_text(self._mode_text, "mode", mode_str, mode_fs)
    end

    if self._compact then
        local active = selected == true
        shape(self._background, 0, 12*scale, self._w, 80*scale)
        if active then
            local r = self:_compact_shapes()._mode_text
            shape(self._mode_bg, r[1]-MODE_PAD_X*scale, r[2], r[3]+2*MODE_PAD_X*scale, r[4])
        end
        show(self._background, false)
        show(self._name_text, false)
        show(self._mode_bg, active, MODE_BG, 1)
        show(self._mode_text, active, MODE_INK, 1)
        local clip_changed = show(self._ammo_text, true, self._clip_ink, active and 1 or .7)
        local reserve_changed = show(self._reserve_text, true, self._total_ink, active and 1 or .7)
        apply_ammo_range(self._ammo_text, self._ammo_pad, self._fit_cache.ammo, clip_changed)
        apply_ammo_range(self._reserve_text, self._reserve_pad, self._fit_cache.reserve, reserve_changed)
        self._selected = active
        return
    end

    self._reserve_text:set_color(self._total_ink)
    self._reserve_text:set_alpha(1)
    shape(self._background, 0, 0, self._w, self._h)
    self._background:set_color(NIGHT)
    self._background:set_alpha(.91)
    self._background:set_visible(true)
    shape(self._mode_bg, self._w*.65, 0, self._w*.35, self._h*.25)
    self._mode_bg:set_color(MODE_BG)
    self._mode_bg:set_alpha(1)
    self._mode_bg:set_visible(true)
    self._mode_text:set_color(MODE_INK)
    self._mode_text:set_alpha(1)
    self._name_text:set_color(selected and INK or SECONDARY)
    self._name_text:set_alpha(1)
    self._ammo_text:set_color(self._clip_ink)
    self._ammo_text:set_alpha(1)
    self._selected = selected == true

    self._ammo_text:set_visible(true)
    self._reserve_text:set_visible(true)
    self._name_text:set_visible(true)
    self._mode_text:set_visible(true)
end

function W:render(slot, selected, texts, index)
    if not self._root then return end
    if not live(self._reserve_text) or not live(self._background) or not live(self._mode_bg) then
        if live(self._root) then pcall(function() self._root:set_visible(false) end) end
        return
    end

    if not pcall(check_render_nodes, self) then return end

    local texts = texts or {}
    local slot = slot or {}

    local name_str = texts.name or ""

    local clip = slot.current_clip
    local res = slot.reserve
    local actors = kyohud.hud.actors
    local a, b, qualified
    if actors and actors.ammo_warnings then
        a, b, qualified = actors:ammo_warnings(slot, HUDManager and HUDManager.PLAYER_PANEL, index)
    end
    self._ammo_qualified = qualified ~= false
    self._clip_ink = AMMO_WARNING[a] or ((self._compact or selected) and INK or SECONDARY)
    self._total_ink = AMMO_WARNING[b] or (self._compact and INK or DIM)

    local ammo_str, ammo_pad = format_ammo(clip)
    local reserve_str, reserve_pad = format_ammo(res)
    if not self._compact then
        ammo_str, reserve_str = tostring(clip or "--"), tostring(res or "--")
    end
    self._ammo_pad, self._reserve_pad = ammo_pad, reserve_pad
    local mode_str = mode_label(slot, texts)

    pcall(render_card, self, selected, name_str, ammo_str, reserve_str, mode_str)
end

function W:verify()
    if self._compact then return self:_verify_compact() end
    if not live(self._reserve_text) or not live(self._root) or not live(self._name_text)
        or not live(self._ammo_text) or not live(self._mode_text) then return false end
    local result = true
    local function chk(cond)
        if not cond then result = false end
    end

    local worked = pcall(function()
        chk(live(self._background) and live(self._mode_bg))
        chk(self._background:visible() and self._mode_bg:visible())
        chk(style(self._name_text,self._selected and INK or SECONDARY,1))
        chk(self._ammo_qualified and style(self._ammo_text,self._clip_ink,1))
        chk(style(self._reserve_text,self._total_ink,1))
        chk(style(self._mode_text,MODE_INK,1))
        chk(style(self._background,NIGHT,.91))
        chk(style(self._mode_bg,MODE_BG,1))
        chk(math.abs(self._background:x())<=.05 and math.abs(self._background:y())<=.05)
        chk(math.abs(self._background:w()-self._w)<=.05 and math.abs(self._background:h()-self._h)<=.05)
        chk(math.abs(self._mode_bg:x()-self._w*.65)<=.05 and math.abs(self._mode_bg:y())<=.05)
        chk(math.abs(self._mode_bg:w()-self._w*.35)<=.05 and math.abs(self._mode_bg:h()-self._h*.25)<=.05)
        chk(alive(self._root))
        chk(alive(self._name_text))
        chk(alive(self._ammo_text))
        chk(alive(self._mode_text))

        local rx = self._root:x()
        local ry = self._root:y()
        local rw = self._root:w()
        local rh = self._root:h()
        chk(isfinite(rx) and rx >= 0)
        chk(isfinite(ry) and ry >= 0)
        chk(isfinite(rw) and rw >= 0)
        chk(isfinite(rh) and rh >= 0)

        local TOL = 0.5
        chk(math.abs(rx - self._x) <= TOL)
        chk(math.abs(ry - self._y) <= TOL)
        chk(math.abs(rw - self._w) <= TOL)
        chk(math.abs(rh - self._h) <= TOL)

        local w = self._w
        local h = self._h
        local half_h = h * .25
        local half_w = w * .65

        local nx = self._name_text:x()
        local ny = self._name_text:y()
        local nw = self._name_text:w()
        local nh = self._name_text:h()
        chk(isfinite(nx) and math.abs(nx - 0) <= TOL)
        chk(isfinite(ny) and math.abs(ny - 0) <= TOL)
        chk(isfinite(nw) and math.abs(nw - w * .63) <= TOL)
        chk(isfinite(nh) and math.abs(nh - half_h) <= TOL)

        local ax = self._ammo_text:x()
        local ay = self._ammo_text:y()
        local aw = self._ammo_text:w()
        local ah = self._ammo_text:h()
        chk(isfinite(ax) and math.abs(ax - 0) <= TOL)
        chk(isfinite(ay) and math.abs(ay - half_h) <= TOL)
        chk(isfinite(aw) and math.abs(aw - half_w) <= TOL)
        chk(isfinite(ah) and math.abs(ah - (h - half_h)) <= TOL)

        local mx = self._mode_text:x()
        local my = self._mode_text:y()
        local mw = self._mode_text:w()
        local mh = self._mode_text:h()
        chk(isfinite(mx) and math.abs(mx - half_w) <= TOL)
        chk(isfinite(my) and math.abs(my) <= TOL)
        chk(isfinite(mw) and math.abs(mw - w * .35) <= TOL)
        chk(isfinite(mh) and math.abs(mh - half_h) <= TOL)

        chk(self._root:visible() == true)

        local nt = self._name_text:text()
        chk(type(nt) == "string")
        if self._last_name ~= nil then
            chk(nt == self._last_name)
        end

        local at = self._ammo_text:text()
        chk(type(at) == "string")
        if self._last_ammo ~= nil then
            chk(at == self._last_ammo)
        end

        local mt = self._mode_text:text()
        chk(type(mt) == "string")
        if self._last_mode ~= nil then
            chk(mt == self._last_mode)
        end

        chk(self._name_text:visible() == true)
        chk(self._ammo_text:visible() == true)
        chk(self._mode_text:visible() == true)

        local ok_ns, ns = pcall(function() return self._name_text:font_size() end)
        chk(ok_ns and isfinite(ns) and self._name_size ~= nil and math.abs(ns-self._name_size) <= 0.05)
        local ok_as, as = pcall(function() return self._ammo_text:font_size() end)
        chk(ok_as and isfinite(as) and self._ammo_size ~= nil and math.abs(as-self._ammo_size) <= 0.05)
        local ok_ms, ms = pcall(function() return self._mode_text:font_size() end)
        chk(ok_ms and isfinite(ms) and self._mode_size ~= nil and math.abs(ms-self._mode_size) <= 0.05)
        chk(self._reserve_text:text() == self._last_reserve)
        chk(math.abs(self._reserve_text:font_size() - self._reserve_size) <= .05)
        chk(self._reserve_text:visible() == true)
        chk(math.abs(self._reserve_text:x() - w * .67) <= TOL)
        chk(math.abs(self._reserve_text:y() - half_h) <= TOL)
        chk(math.abs(self._reserve_text:w() - w * .33) <= TOL)
        chk(math.abs(self._reserve_text:h() - (h-half_h)) <= TOL)
        for _, p in ipairs({self._name_text, self._ammo_text, self._mode_text, self._reserve_text}) do
            local tw, th = measured(p)
            if tw then chk(tw <= p:w()+0.5 and th <= p:h()+0.5) end
        end
    end)

    if not worked then return false end
    return result
end

local function measure_width(p, value, size, e)
    local text=format_ammo(value)
    if p:font_size()~=size then p:set_font_size(size) end
    if p:text()~=text then p:set_text(text) end
    local w,h=measured(p)
    assert(isfinite(w) and isfinite(h),"missing compact weapon measurement")
    return math.ceil(w)+e
end

-- Keep capacity and current readings separate. On a miss measure the maximum
-- first so the last write always leaves the desired counter on screen.
local function measure_card(self,slot,selected,mode,e,old)
    local cf,rf=(selected and (self._short_band and 42 or 60) or 26)*e,(selected and 23 or 20)*e
    local clip_max=old and old.maximum==slot.max_clip and old.clip_max
        or measure_width(self._clip_text,slot.max_clip,cf,e)
    local clip=old and old.current==slot.current_clip and old.clip_now
        or measure_width(self._clip_text,slot.current_clip,cf,e)
    local res_max=old and old.total==slot.max_total and old.res_max
        or measure_width(self._reserve_text,slot.max_total,rf,e)
    local reserve=old and old.remaining==slot.reserve and old.res_now
        or measure_width(self._reserve_text,slot.reserve,rf,e)
    local badge=old and old.label==mode and old.mode or measure_width(self._mode_text,mode,MODE_FONT*e,e)
    local cw,rw=math.max(clip,clip_max),math.max(reserve,res_max)
    local badge_w=badge+2*MODE_PAD_X*e
    local content=cw+COUNTER_GAP*e+rw
    local width=selected and math.max(content,badge_w) or math.max(cw,rw)
    return {short=self._short_band,e=e,label=mode,current=slot.current_clip,maximum=slot.max_clip,remaining=slot.reserve,total=slot.max_total,
        clip_max=clip_max,clip_now=clip,res_max=res_max,res_now=reserve,
        width=width+2*AMMO_PAD_X*e,clip=cw,reserve=rw,mode=badge,badge_w=badge_w}
end

function W:preferred_width(slot,selected,texts,e)
    if not live(self._clip_text) or not live(self._reserve_text) or not live(self._name_text) or not live(self._mode_text) then return nil end
    self._compact=e
    self._compact_clip_scale=1
    self._compact_pad=AMMO_PAD_X
    local mode=mode_label(slot,texts)
    local index=selected and 2 or 1
    self._width_cache=self._width_cache or {}
    local cached=self._width_cache[index]
    if cached and (cached.e~=e or cached.short~=self._short_band) then cached=nil end
    if not cached or cached.label~=mode or cached.current~=slot.current_clip or cached.maximum~=slot.max_clip
        or cached.remaining~=slot.reserve or cached.total~=slot.max_total then
        -- Measuring a capacity uses the live Text and can clear its ranges
        -- even when the final string is the same as the previous one.
        local fit=self._fit_cache
        if fit and fit.ammo and (not cached or cached.maximum~=slot.max_clip or cached.current~=slot.current_clip) then
            fit.ammo.padded=nil
        end
        if fit and fit.reserve and (not cached or cached.total~=slot.max_total or cached.remaining~=slot.reserve) then
            fit.reserve.padded=nil
        end
        local ok,result=pcall(measure_card,self,slot,selected,mode,e,cached)
        if not ok then return nil end
        cached=result
        self._width_cache[index]=cached
    end
    self._compact_clip_w,self._compact_reserve_w,self._compact_mode_w=cached.clip,cached.reserve,cached.mode
    self._compact_badge_w=cached.badge_w
    return cached.width
end

function W:_compact_shapes()
    local e=self._compact
    self._compact_header_font=MODE_FONT*e
    local mode_w=self._compact_mode_w or 0
    local badge_w=mode_w+2*MODE_PAD_X*e
    local pad=(self._compact_pad or AMMO_PAD_X)*e
    local cached=self._shapes_cache
    if cached and cached.e==e and cached.w==self._w and cached.h==self._h and cached.mode==mode_w
        and cached.pad==pad
        and cached.selected==self._compact_selected and cached.clip==self._compact_clip_w
        and cached.reserve==self._compact_reserve_w then return cached.shapes end
    local mode_h=self._compact_header_font
    local clip_fs=(self._compact_selected and (self._short_band and 42 or 60) or 26)*e
    local res_fs=(self._compact_selected and 23 or 20)*e
    local gap=COUNTER_GAP*e
    local clip_w=self._compact_clip_w or 0
    local res_w=self._compact_reserve_w or 0
    local inner_w=self._w-2*pad
    local shapes
    if self._compact_selected then
        -- Side-by-side when the enlarged selector clears the clip digits,
        -- otherwise the selector gets its own full-width top row.
        local side=inner_w-badge_w-gap>=clip_w and inner_w>=clip_w+gap+res_w and inner_w>=badge_w
        if side then
            local badge_x=self._w-pad-badge_w
            local badge_y=(self._short_band and 5 or 14)*e
            local bottom=self._h-(self._short_band and 6 or 10)*e
            shapes={
                _name_text={0,0,0,0},
                _mode_text={badge_x+MODE_PAD_X*e,badge_y,mode_w,mode_h},
                _ammo_text={pad,bottom-clip_fs,clip_w,clip_fs},
                _reserve_text={self._w-pad-res_w,bottom-res_fs,res_w,res_fs},
            }
        else
            local badge_x=(self._w-badge_w)/2
            shapes={
                _name_text={0,0,0,0},
                _mode_text={badge_x+MODE_PAD_X*e,0,mode_w,mode_h},
                _ammo_text={pad,self._h-clip_fs,clip_w,clip_fs},
                _reserve_text={self._w-pad-res_w,self._h-res_fs,res_w,res_fs},
            }
        end
    else
        local reserve_x=(self._w-res_w)/2
        local clip_x=(self._w-clip_w)/2
        local clip_y=(self._h-clip_fs-3*e-res_fs)/2
        local reserve_y=clip_y+clip_fs+3*e
        shapes={
            _name_text={0,0,0,0},
            _mode_text={self._w-badge_w,0,mode_w,mode_h},
            _ammo_text={clip_x,clip_y,clip_w,clip_fs},
            _reserve_text={reserve_x,reserve_y,res_w,res_fs},
        }
    end
    self._shapes_cache={e=e,w=self._w,h=self._h,selected=self._compact_selected,mode=mode_w,pad=pad,
        clip=self._compact_clip_w,reserve=self._compact_reserve_w,shapes=shapes}
    return shapes
end

local function matches_bound(value,wanted)
    return isfinite(value) and math.abs(value-wanted)<.5
end

local function rect(p,x,y,w,h)
    return live(p) and p:visible() and matches_bound(p:x(),x) and matches_bound(p:y(),y)
        and matches_bound(p:w(),w) and matches_bound(p:h(),h)
end

local function verify_compact(self)
    if not rect(self._root,self._x,self._y,self._w,self._h) then return false end
    if self._root:parent()~=self._parent or self._root:alpha()~=1 then return false end
    if not live(self._name_text) then return false end
    if self._name_text:visible() then return false end
    local shapes=self:_compact_shapes()
    local ammo_p=self._ammo_text
    if not rect(ammo_p,unpack(shapes._ammo_text)) or ammo_p:parent()~=self._root
        or ammo_p:text()~=self._last_ammo or not isfinite(self._ammo_size)
        or math.abs(ammo_p:font_size()-self._ammo_size)>.05 or not self._ammo_qualified or not style(ammo_p,self._clip_ink,self._selected and 1 or .7) then return false end
    local aw,ah=measured(ammo_p)
    if not aw or aw>ammo_p:w()+.5 or ah>ammo_p:h()+.5 then return false end
    local res_p=self._reserve_text
    if not rect(res_p,unpack(shapes._reserve_text)) or res_p:parent()~=self._root
        or res_p:text()~=self._last_reserve or not isfinite(self._reserve_size)
        or math.abs(res_p:font_size()-self._reserve_size)>.05 or not style(res_p,self._total_ink,self._selected and 1 or .7) then return false end
    local rw,rh=measured(res_p)
    if not rw or rw>res_p:w()+.5 or rh>res_p:h()+.5 then return false end
    if self._selected then
        local mode_p=self._mode_text
        if not rect(mode_p,unpack(shapes._mode_text)) or mode_p:parent()~=self._root
            or mode_p:text()~=self._last_mode or not isfinite(self._mode_size)
            or math.abs(mode_p:font_size()-self._mode_size)>.05 or not style(mode_p,MODE_INK,1) then return false end
        local mw,mh=measured(mode_p)
        if not mw or mw>mode_p:w()+.5 or mh>mode_p:h()+.5 then return false end
        local r=shapes._mode_text
        if not rect(self._mode_bg,r[1]-MODE_PAD_X*self._compact,r[2],r[3]+2*MODE_PAD_X*self._compact,r[4])
            or self._mode_bg:parent()~=self._root or not style(self._mode_bg,MODE_BG,1) then return false end
    else
        if not live(self._mode_text) then return false end
        if self._mode_text:visible() then return false end
        if not live(self._mode_bg) then return false end
        if self._mode_bg:visible() then return false end
    end
    if not live(self._background) then return false end
    if self._background:visible() then return false end
    local e=self._compact
    return near(self._background:x(),0) and near(self._background:y(),12*e)
        and near(self._background:w(),self._w) and near(self._background:h(),80*e)
end

function W:_verify_compact()
    local ok, result = pcall(verify_compact, self)
    return ok and result == true
end

function W:destroy()
    if self._parent and self._root then
        safe_remove_owned(self._parent, self._root)
    end
    self._root = nil
    self._name_text = nil
    self._ammo_text = nil
    self._clip_text = nil
    self._reserve_text = nil
    self._background = nil
    self._mode_bg = nil
    self._mode_text = nil
    self._parent = nil
end

kyohud.hud.weapon_component = M
return M
