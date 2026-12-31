kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then Kyosh1roHUD = kyohud end

kyohud.hud = kyohud.hud or {}

local P = kyohud.hud.player or {}
kyohud.hud.player = P

P._root = P._root
P._gauge = P._gauge
P._downs_text = P._downs_text
P._condition_text = P._condition_text

P._downs_label = P._downs_label
P._mounted = P._mounted or false
P._parent_panel = P._parent_panel
P._manager = P._manager
P._layout_cache = P._layout_cache
P._last_update_time = P._last_update_time
P._render_verified = P._render_verified or false
-- quality split approved 2026-11-10
P._update_ran_now = P._update_ran_now or false
P._verify_ok_now = P._verify_ok_now or false
P._downs_icon = P._downs_icon
P._downs_icon_available = P._downs_icon_available

P._exp_downs_label_text = P._exp_downs_label_text
P._exp_downs_text = P._exp_downs_text
P._exp_condition_text = P._exp_condition_text

local PLAYER_ROOT_NAME = "kyohud_player_panel"
local GAUGE_NAME = "kyohud_player_gauge"
local DOWNS_NAME = "kyohud_player_downs"
local CONDITION_NAME = "kyohud_player_condition"

local DOWNS_LABEL_NAME = "kyohud_player_downs_label"
local DOWNS_ICON_NAME = "kyohud_player_downs_icon"
local HEART_TEXTURE_PATH = "guis/dlcs/chico/textures/pd2/specialization/icons_atlas"
local HEART_TEXTURE_CROP = {64, 0, 64, 64}
local REF_W = 300
-- Extend only the owned root to the left; the gauge keeps its world geometry.
local DOWNS_RESERVE = 80
local REF_H = 120
local BOTTOM_RESERVE = 200
local UPDATE_INTERVAL = 0.05

local CALL_OK = "ok"
local CALL_MISSING = "missing"
local CALL_ERROR = "error"

local function is_vr()
    return _G.IS_VR == true
end

local function panel_alive(p)
    if p == nil then return false end
    if type(alive) == "function" then
        local ok, a = pcall(alive, p)
        if ok then return a == true end
    end
    if type(p) == "table" and type(p.alive) == "function" then
        local ok, a = pcall(p.alive, p)
        if ok then return a == true end
    end
    return p ~= nil
end

local function lookup_and_invoke(obj, method_name, ...)
    local method = obj[method_name]
    if type(method) ~= "function" then return CALL_MISSING, nil end
    return CALL_OK, method(obj, ...)
end

local function safe_call(obj, method_name, ...)
    if obj == nil then return CALL_MISSING, nil end
    local ok, status, result = pcall(lookup_and_invoke, obj, method_name, ...)
    if not ok then return CALL_ERROR, nil end
    return status, result
end

local function is_finite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function loc_text(key)
    local ok, mgr = pcall(function() return managers.localization end)
    if ok and mgr and type(mgr.text) == "function" then
        local ok2, txt = pcall(mgr.text, mgr, key)
        if ok2 and type(txt) == "string" and txt ~= "" and txt ~= key then
            return txt
        end
    end
    return nil
end

local function check_texture_available(path)
    local ok, has = pcall(function()
        if not DB or type(DB.has) ~= "function" then
            return false
        end
        return DB:has(Idstring("texture"), Idstring(path))
    end)
    return ok and has == true
end

local function get_runtime_root()
    local rt = kyohud.hud.runtime
    if not rt or not rt._mounted then return nil end
    local root = rt._root_panel
    if not root or not panel_alive(root) then return nil end
    return root
end

function P:_compute_layout(parent_w, parent_h)
    if not is_finite(parent_w) or not is_finite(parent_h) then return nil end
    if parent_w <= 0 or parent_h <= 0 then return nil end
    local layout = kyohud.hud.layout
    if not layout or type(layout.local_player) ~= "function" then return nil end
    local scale = kyohud.settings.hud_scale or 1
    local lc = layout.local_player(parent_w, parent_h, scale)
    if not lc then return nil end
    local joined = kyohud.settings.enable_equipment and kyohud.settings.enable_weapons or false
    local left = joined and lc.downs_column or 0
    if lc.x < left then return nil end
    return {
        -- Keep the logical column for carry and mission items. Only the owned
        -- canvas extends to the outside of the assembled backdrop.
        x = lc.x, y = lc.y, w = lc.w, h = lc.h, e = lc.e,
        joined = joined, left = left,
        parent_w = parent_w, parent_h = parent_h,
    }
end

function P:_create_primitives()
    if not self._root or not panel_alive(self._root) then return end
    if not self._layout_cache then return end
    local gauge_mod = kyohud.hud.gauge
    if gauge_mod and type(gauge_mod.new) == "function" and not self._gauge then
        local rt = kyohud.hud.runtime
        local cells = rt and rt._player_dds and rt:_player_dds("cells")
        self._gauge = gauge_mod.new(self._root, GAUGE_NAME, cells, true)
    end

    self._exp_downs_label_text = loc_text("ky_hud_player_downs") or "DOWNS"
    if not self._downs_bg then
        local ok,prim=pcall(function()
            return self._root:rect({name="kyohud_downs_bg",layer=0,visible=false})
        end)
        if ok then self._downs_bg=prim end
    end
    if not self._downs_icon then
        local available = check_texture_available(HEART_TEXTURE_PATH)
        self._downs_icon_available = available
        self._heart_available = available
        if available then
            local ok, prim = pcall(function()
                return self._root:bitmap({
                    name = DOWNS_ICON_NAME,
                    layer = 1,
                    texture = HEART_TEXTURE_PATH,
                    texture_rect = HEART_TEXTURE_CROP,
                })
            end)
            if ok and prim then
                self._downs_icon = prim
            end
        end
    end
    if not self._downs_label then
        local ok, prim = pcall(function()
            return self._root:text({
                name = DOWNS_LABEL_NAME,
                align = "center", vertical = "center",
                layer = 1,
                font = "fonts/font_medium_mf",
                text = self._exp_downs_label_text,
            })
        end)
        if ok and prim then self._downs_label = prim end
    end
    if not self._downs_text then
        local ok, prim = pcall(function()
            return self._root:text({
                name = DOWNS_NAME,
                layer = 1,
                align = "center",
                vertical = "center",
                font = "fonts/font_medium_mf",
                text = "",
            })
        end)
        if ok and prim then
            self._downs_text = prim
        end
    end
    if not self._condition_text then
        local ok, prim = pcall(function()
            return self._root:text({
                name = CONDITION_NAME,
                layer = 1, vertical = "center",
                font = "fonts/font_medium_mf",
                text = "",
            })
        end)
        if ok and prim then
            self._condition_text = prim
        end
    end
end

local PLAYER_FONT = "fonts/font_medium_mf"
local VERIFY_LAYOUT_TOKEN = {}
local retained_verify_layout = nil

-- Only captions without a usable symbol require a separate text lane.
-- The end cell and its timer never move with equipment or subtitle pages.
local function condition_box(lc)
    return lc.left + DOWNS_RESERVE*lc.e, lc.condition_y or 0, REF_W*lc.e, 26*lc.e
end

function P:sync_subtitle_condition(apply)
    local lc = self._layout_cache
    if not lc then return end
    local region, y = kyohud._subtitle_lane or kyohud._subtitle_bounds, 0
    local x, _, w, h = condition_box(lc)
    if region and panel_alive(self._parent_panel) then
        local status, parent = safe_call(self._parent_panel, "parent")
        if status == CALL_OK and parent == region.parent then
            y = region:place(lc.x-lc.left+x, lc.y, w, h, lc.y, lc.y+92*lc.e, true) - lc.y
        end
    end
    if y == (lc.condition_y or 0) then return end
    lc.condition_y = y
    self._carry_stack = nil
    if self._pickup_row then self._pickup_row.dirty = true end
    if apply and panel_alive(self._condition_text) then
        safe_call(self._condition_text, "set_shape", x, y, w, h)
    end
end

function P:_desired_layout(purpose)
    local lc = self._layout_cache
    if not lc then return nil end
    local x = lc.x - lc.left
    local w, h = lc.w + lc.left + (lc.joined and 2*lc.e or 0), lc.h
    if not is_finite(w) or not is_finite(h) or w <= 0 or h <= 0 then return nil end
    local e = lc.e
    local gauge_w = REF_W * e
    local cx, cy, cw, ch = condition_box(lc)
    local ge = (360 / 440) * e
    local box_h = 54 * e
    local joined = lc.joined
    local split = self._dock_count ~= nil
    local text_fs, text_h = 24*ge, 24*ge
    local metrics = self._downs_metrics
    if metrics and metrics.primitive==self._downs_text and metrics.text==self._exp_downs_text
        and metrics.fs==24*ge then
        text_fs = metrics.effective
        text_h = math.max(text_fs, metrics.height)
    end
    if purpose == VERIFY_LAYOUT_TOKEN and retained_verify_layout then
        local rr = retained_verify_layout.root
        local rdt = retained_verify_layout.downs_text
        if rr.x == x and rr.y == lc.y and rr.w == w and rr.h == h and rdt.h == text_h
            and retained_verify_layout.joined == joined and retained_verify_layout.split == split
            and retained_verify_layout.downs_text_fs == text_fs
            and retained_verify_layout.condition_text.x == cx and retained_verify_layout.condition_text.y == cy then
            return retained_verify_layout
        end
    end
    -- Joined cell origin y=106+8; centers at 16.5 and 43.
    local center_y = joined and 157*e or h-16*e
    -- Downs content sits 12e from the right edge of the owned canvas.
    local downs_right = w - 12*e
    local center_x = joined and downs_right - 16*e or 46*e
    local icon_y = joined and 130.5*e or h-41*e
    local icon_size = (split and 15 or 24)*e
    local icon_x = center_x - (split and 16*e or icon_size/2)
    local text_y = center_y-text_h/2
    local text_x = center_x-16*e
    local dl = {
        joined = joined, split = split,
        root = { x = x, y = lc.y, w = w, h = h },
        gauge = { x = joined and 0 or DOWNS_RESERVE * e, y = h-box_h, w = joined and w or gauge_w, h = box_h },
        gauge_scale = ge,
        downs_box = { x = text_x, y = joined and 114*e or h-box_h,
                      w = 32*e, h = joined and 60*e or box_h },
        downs_label = split and { x = center_x, y = icon_y-11*e, w = 16*e, h = 22*e }
            or { x = text_x, y = text_y, w = 32*e, h = text_h },
        downs_icon = { x = icon_x, y = icon_y-icon_size/2, w = icon_size, h = icon_size },
        downs_text = { x = text_x, y = text_y, w = 32*e, h = text_h },
        condition_text = {x=cx, y=cy, w=cw, h=ch},
        font = PLAYER_FONT,

        downs_label_fs = split and 14*e or 24*ge,
        downs_text_fs = text_fs,
        condition_text_fs = 22*e,
    }
    if purpose == VERIFY_LAYOUT_TOKEN then retained_verify_layout = dl end
    return dl
end

function P:_apply_layout()
    if not self._root or not panel_alive(self._root) then return end
    self:sync_subtitle_condition(false)
    local dl = self:_desired_layout()
    if not dl then return end
    -- The secondary value is only shown alongside a downed or cuffed clock.
    self._downs_measure_valid = false
    if self._downs_text and panel_alive(self._downs_text) then
        local ok, measured = pcall(function()
            self._downs_text:set_font_size(dl.downs_text_fs)
            local _, _, width = self._downs_text:text_rect()
            return width
        end)
        if ok and is_finite(measured) and measured >= 0 then
            -- Fit is certified after the fresh snapshot has repaired the text.
            self._downs_measure_valid = true
        end
    end
    local lc = self._layout_cache
    safe_call(self._root, "set_shape", dl.root.x, dl.root.y, dl.root.w, dl.root.h)
    if panel_alive(self._downs_bg) then
        local r=dl.downs_box
        safe_call(self._downs_bg,"set_shape",r.x,r.y,r.w,r.h)
    end
    if self._downs_icon and panel_alive(self._downs_icon) and self._downs_icon_available then
        local r = dl.downs_icon
        safe_call(self._downs_icon, "set_shape", r.x, r.y, r.w, r.h)
    end
    if self._gauge then
        self._gauge:set_geometry(dl.gauge.x, dl.gauge.y, dl.gauge.w, dl.gauge.h, dl.gauge_scale, lc.e)
    end

    if self._downs_label and panel_alive(self._downs_label) then
        local r = dl.downs_label
        safe_call(self._downs_label, "set_shape", r.x, r.y, r.w, r.h)
        safe_call(self._downs_label, "set_font_size", math.max(1, dl.downs_label_fs))
        safe_call(self._downs_label, "set_text", self._exp_downs_label_text or "DOWNS")
        safe_call(self._downs_label,"set_color",Color(.75,.78,.81))
        safe_call(self._downs_label,"set_alpha",1)
        safe_call(self._downs_label,"set_visible",false)
    end
    if self._downs_text and panel_alive(self._downs_text) then
        local r = dl.downs_text
        safe_call(self._downs_text, "set_shape", r.x, r.y, r.w, r.h)
        safe_call(self._downs_text, "set_font_size", math.max(1, dl.downs_text_fs))
        safe_call(self._downs_text,"set_color",Color(1,1,1))
        safe_call(self._downs_text,"set_alpha",1)
    end
    if self._condition_text and panel_alive(self._condition_text) then
        local r = dl.condition_text
        safe_call(self._condition_text, "set_shape", r.x, r.y, r.w, r.h)
        safe_call(self._condition_text, "set_font_size", math.max(1, dl.condition_text_fs))
    end
end

function P:_resolve_downs_str(snapshot)
    local downs = snapshot and snapshot.downs
    if type(downs) == "number" and is_finite(downs) then
        return tostring(math.max(math.floor(downs), 0))
    end
    return "--"
end

local heart_art = {texture=HEART_TEXTURE_PATH, rect=HEART_TEXTURE_CROP}
local function usable_caption(s)
    return type(s) == "string" and s ~= "" and not s:match("^mugshot_")
        and not s:match("^LOC:") and not s:match("^ERROR:") and not s:match("^ky_hud_")
end

function P:_resolve_condition_str(snapshot, checked)
    local hud = kyohud.hud
    local live = hud.actors and hud.actors._local_unit
    local kind = snapshot and (snapshot.local_phase or live and snapshot.condition_icon)
    local caption = live and snapshot and snapshot.condition_text
    if checked and kind == self._status_kind and caption == self._status_source then
        return self._exp_condition_text, true
    end
    local style = hud.crew_card and hud.crew_card.condition_style
    local text, tint, art
    if style and kind and kind ~= "mugshot_normal" then text, tint, art = style(kind) end
    if kind == "mugshot_normal" then
        text = ""
    elseif not usable_caption(text) then
        text = usable_caption(caption) and caption or loc_text("ky_hud_player_unknown_condition")
        if not usable_caption(text) then text = "UNKNOWN" end
    end
    -- Keep the localized fallback when an atlas or a third-party state is unknown.
    return art and "" or text, false, kind, caption, tint, art
end

local function present_status(self, snapshot, checked)
    local text, unchanged, kind, caption, tint, art = self:_resolve_condition_str(snapshot, checked)
    if unchanged then return true end
    self._status_kind, self._status_source = kind, caption
    self._exp_condition_text = text
    self._tile_color = tint or Color(18/255,26/255,34/255)
    self._tile_alpha = tint and .48 or .91
    local bg = self._downs_bg
    if panel_alive(bg) then
        bg:set_color(self._tile_color)
        bg:set_alpha(self._tile_alpha)
        bg:set_visible(true)
    end
    local label = self._condition_text
    self._status_color = tint or Color(1,1,1)
    if panel_alive(label) then
        label:set_text(text)
        label:set_color(self._status_color)
        label:set_alpha(1)
        label:set_visible(true)
    end
    -- Keep the count readable even if the status atlas is unavailable.
    -- Never use a heart in place of a missing emergency symbol.
    local icon = self._downs_icon
    self._status_art = art or (not tint and self._heart_available and heart_art or nil)
    if art and not icon then
        if self._root:child(DOWNS_ICON_NAME) then return false end
        icon = self._root:bitmap({name=DOWNS_ICON_NAME, layer=1, visible=false, texture=art.texture, texture_rect=art.rect})
        self._downs_icon, self._downs_icon_available = icon, true
        local box = self:_desired_layout().downs_icon
        icon:set_shape(box.x,box.y,box.w,box.h)
    end
    if panel_alive(icon) then
        local target = self._status_art
        icon:set_visible(false)
        if target then
            local r = target.rect
            icon:set_image(target.texture, r[1], r[2], r[3], r[4])
            self._symbol_color = tint or Color(159/255,208/255,94/255)
            icon:set_color(self._symbol_color)
            icon:set_alpha(1)
            icon:set_visible(true)
        end
    end
    return not art or panel_alive(icon)
end

local function number_ink(p)
    local _,_,w,h = p:text_rect()
    return w,h
end

-- A native font's line height is not necessarily its requested font size.
-- Measure the fresh count, retain its center, and keep the visible badge fixed.
function P:_fit_downs_text()
    self._downs_measure_valid=false
    local p=self._downs_text
    local dl=self:_desired_layout()
    if not dl or not panel_alive(p) then return end
    local fs,source=24*dl.gauge_scale,self._exp_downs_text
    local metrics=self._downs_metrics
    if not metrics or metrics.primitive~=p or metrics.text~=source or metrics.fs~=fs then
        safe_call(p,"set_font_size",fs)
        local ok,w,h=pcall(number_ink,p)
        if not ok or not is_finite(w) or not is_finite(h) or w<0 or h<0 then return end
        local effective=fs
        if w>dl.downs_text.w+.5 and self._status_seconds~=nil then
            effective=math.floor(fs*dl.downs_text.w/w*.98)
            if effective < 12*self._layout_cache.e then return end
            safe_call(p,"set_font_size",effective)
            ok,w,h=pcall(number_ink,p)
            if not ok or not is_finite(w) or not is_finite(h) or w<=0 or h<=0 then return end
        end
        if w>dl.downs_text.w+.5 then return end
        local height=math.max(effective,math.ceil(h))
        local center=dl.downs_text.y+dl.downs_text.h/2
        if center-height/2<dl.downs_icon.y+dl.downs_icon.h or center+height/2>dl.downs_box.y+dl.downs_box.h+.01 then return end
        self._downs_metrics={primitive=p,text=source,fs=fs,effective=effective,height=height}
        dl=self:_desired_layout()
    else
        safe_call(p,"set_font_size",metrics.effective)
    end
    local r=dl.downs_text
    safe_call(p,"set_shape",r.x,r.y,r.w,r.h)
    if panel_alive(self._downs_label) then
        local label=dl.downs_label
        safe_call(self._downs_label,"set_shape",label.x,label.y,label.w,label.h)
    end
    -- Setter failures and actual ink bounds are still checked by verify().
    self._downs_measure_valid=true
end

-- The timer denotes a duration (including zero), never proof that the
-- native revive counter is covered. No estimate when the clock is missing.
local normal_value, last_value, zero_value
local function count_color(text)
    return text=="0" and zero_value or text=="1" and last_value or normal_value
end

-- Use the retained label for a second, independently qualified value. The
-- native counter is not replaced when the live revive count is unavailable.
local function sync_dock_count(self, count, checked)
    if checked and self._dock_count == count then return end
    self._dock_count = count
    self._dock_label = count and count.."x" or nil
    self._dock_color = count_color(count)
    local p, dl = self._downs_label, self:_desired_layout()
    if not dl or not panel_alive(p) then return end
    local r=dl.downs_label
    safe_call(p,"set_shape",r.x,r.y,r.w,r.h)
    safe_call(p,"set_font_size",dl.downs_label_fs)
    safe_call(p,"set_text",self._dock_label or self._exp_downs_label_text)
    safe_call(p,"set_color",self._dock_color)
    safe_call(p,"set_alpha",1)
    safe_call(p,"set_visible",count~=nil)
    if panel_alive(self._downs_icon) then
        r=dl.downs_icon
        safe_call(self._downs_icon,"set_shape",r.x,r.y,r.w,r.h)
    end
end

function P:sync_down_dock(snapshot, checked)
    if not normal_value then
        normal_value,last_value,zero_value=Color(1,1,1),Color(1,.65,.25),Color(1,.32,.25)
    end
    local kind=self._status_kind
    local down, cuff = kind=="mugshot_downed", kind=="mugshot_cuffed"
    local seconds = snapshot and snapshot.local_seconds
    local count = (down or cuff) and self:_resolve_downs_str(snapshot)
    sync_dock_count(self, count and count~="--" and count or nil, checked)
    local text, color
    if down or cuff or kind=="mugshot_in_custody" then
        if not (down or cuff) or not is_finite(seconds) or seconds<0 then seconds=nil end
        if seconds~=nil then
            text = self._status_seconds==seconds and self._exp_downs_text or seconds.."s"
        else text="--" end
        color = down and zero_value or cuff and last_value or self._status_color
    else
        seconds=nil
        text=self:_resolve_downs_str(snapshot)
        color=count_color(text)
    end
    self._status_seconds=seconds
    local n=self._downs_text
    if not checked or text~=self._exp_downs_text then
        safe_call(n,"set_text",text)
        self._exp_downs_text=text
        self:_fit_downs_text()
    end
    if not checked or color~=self._value_color then
        self._value_color=color
        safe_call(n,"set_color",color)
        safe_call(n,"set_alpha",1)
        safe_call(n,"set_visible",true)
    end
end

function P:render(snapshot, multiplier, checked_gauge)
    if not self._root or not panel_alive(self._root) then return end
    local mode_num = kyohud.settings.player_value_mode or 1
    local mode = (mode_num == 2) and "real" or "percentage"
    local health = snapshot and snapshot.health or nil
    local armor = snapshot and snapshot.armor or nil
    local peer_color, carry_text
    local actors = kyohud.hud.actors
    if actors and type(actors.get_local_presentation) == "function" then
        peer_color, carry_text = actors:get_local_presentation(self._manager)
    elseif actors and type(actors.get_local_peer_color) == "function" then
        peer_color = actors:get_local_peer_color()
    end
    if self._gauge then
        self._gauge:render(health, armor, mode, multiplier, peer_color, snapshot and snapshot.health_effects or nil, checked_gauge)
    end
    local checked = checked_gauge and checked_gauge == self._gauge
    local ok, valid = pcall(present_status, self, snapshot, checked)
    self._status_valid = ok and valid == true and panel_alive(self._downs_text)
    if self._status_valid then self:sync_down_dock(snapshot, checked) end
    -- The loadout renders after the player. Place the local badge once those
    -- bounds and native priority are known, not against last frame's equipment.
    self._carry_text = carry_text
    self._carry_present_due = carry_text ~= nil
end

local function same_rgb(c, target)
    return c and target and math.abs(c.r-target.r)<.001 and math.abs(c.g-target.g)<.001
        and math.abs(c.b-target.b)<.001
end

local function verify_dock_count(self, dl)
    local p=self._downs_label
    if not panel_alive(p) or p:parent()~=self._root or self._root:child(DOWNS_LABEL_NAME)~=p
        or not p:visible() or p:layer()<=0 or p:alpha()~=1 or not same_rgb(p:color(),self._dock_color)
        or p:text()~=self._dock_label then return false end
    local _,_,w,h=p:text_rect()
    return is_finite(w) and w>0 and w<=dl.downs_label.w+.5 and is_finite(h) and h>0 and h<=dl.downs_label.h+.5
end

local function verify_downs_style(self, dl)
    local bg, icon, n, label = self._downs_bg, self._downs_icon, self._downs_text, self._condition_text
    if not self._status_valid or not panel_alive(n) or not panel_alive(label) or not bg:visible()
        or bg:parent() ~= self._root or self._root:child("kyohud_downs_bg") ~= bg
        or not same_rgb(bg:color(),self._tile_color) or not (math.abs(bg:alpha()-self._tile_alpha)<.001)
        or bg:layer() ~= 0 or n:layer() <= bg:layer() or n:parent() ~= self._root or n:alpha() ~= 1 then return false end
    if not same_rgb(n:color(),self._value_color) or self._root:child(DOWNS_NAME) ~= n then return false end
    if dl.split and not verify_dock_count(self,dl) then return false end
    if self._exp_condition_text ~= "" then
        if label:parent() ~= self._root or not label:visible() or label:alpha() ~= 1
            or not same_rgb(label:color(),self._status_color) then return false end
        local _,_,w,h = label:text_rect()
        if not (is_finite(w) and w>0 and w<=label:w()+.5 and is_finite(h) and h>0 and h<=label:h()+.5) then return false end
    end
    local art = self._status_art
    if not art then return not icon or not icon:visible() end
    if not icon or icon:parent() ~= self._root or self._root:child(DOWNS_ICON_NAME) ~= icon or icon:layer() <= bg:layer()
        or icon:alpha() ~= 1 or not same_rgb(icon:color(),self._symbol_color) then return false end
    local card = kyohud.hud.crew_card
    if card and card.condition_art_matches then return card.condition_art_matches(icon, art) end
    local name = icon:texture_name()
    return name == art.texture or (name and name:key() == Idstring(art.texture):key())
end

local function verify_downs_text_fit(self, dl)
    local _,_,w,h=self._downs_text:text_rect()
    return is_finite(w) and is_finite(h) and w>=0 and h>=0
        and w<=dl.downs_text.w+.5 and h<=dl.downs_text.h+.5
end

-- Called only inside a protected reader. Match safe_call's method contract.
local function live_scalar(obj, key)
    local method = obj[key]
    if type(method) ~= "function" then return nil end
    return (method(obj))
end

-- Group the four live reads in one protected call, never cache a geometry snapshot.
local function live_geometry(prim)
    local shape = prim.shape
    if shape ~= nil then
        local x, y, w, h = shape(prim)
        if is_finite(x) and is_finite(y) and is_finite(w) and is_finite(h) then return x, y, w, h end
        return
    end
    local x = live_scalar(prim, "x")
    if not is_finite(x) then return end
    local y = live_scalar(prim, "y")
    if not is_finite(y) then return end
    local w = live_scalar(prim, "w")
    if not is_finite(w) then return end
    local h = live_scalar(prim, "h")
    if is_finite(h) then return x, y, w, h end
end

local function chk_geom(prim, desired)
    local ok, x, y, w, h = pcall(live_geometry, prim)
    return ok and x ~= nil and math.abs(x - desired.x) <= 0.5
        and math.abs(y - desired.y) <= 0.5 and math.abs(w - desired.w) <= 0.5
        and math.abs(h - desired.h) <= 0.5
end

local function chk_visible(prim)
    local s, v = safe_call(prim, "visible")
    if s ~= CALL_OK then return true end
    return v == true
end

local function chk_font_size(prim, size)
    local s, f = safe_call(prim, "font_size")
    return s == CALL_OK and is_finite(f) and math.abs(f - size) <= 0.01
end

local function chk_text(prim, expected)
    if expected == nil then return true end
    local s, t = safe_call(prim, "text")
    if s ~= CALL_OK then return false end
    return t == expected
end

local function chk_text_item(self, prim, rect, exp_text, fs)
    if not prim or not panel_alive(prim) then
        self._render_verified = false
        return false
    end
    if not chk_geom(prim, rect) then
        self._render_verified = false
        return false
    end
    local visible=chk_visible(prim)
    if visible ~= (prim~=self._downs_label or self._dock_count~=nil) then
        self._render_verified = false
        return false
    end
    if not chk_font_size(prim, fs) then
        self._render_verified = false
        return false
    end
    if not chk_text(prim, exp_text) then
        self._render_verified = false
        return false
    end
    return true
end

function P:verify()
    -- quality split approved 2026-11-10
    self._verify_ok_now = false
    if self._downs_measure_valid ~= true then
        self._render_verified = false
        return false
    end
    if not self._root or not panel_alive(self._root) then
        self._render_verified = false
        return false
    end
    if not self._parent_panel or not panel_alive(self._parent_panel) then
        self._render_verified = false
        return false
    end
    local dl = self:_desired_layout(VERIFY_LAYOUT_TOKEN)
    if not dl then
        self._render_verified = false
        return false
    end
    if not chk_geom(self._root, dl.root) then
        self._render_verified = false
        return false
    end
    if not chk_visible(self._root) then
        self._render_verified = false
        return false
    end
    if not panel_alive(self._downs_bg) then
        self._render_verified = false; return false
    end
    if not chk_geom(self._downs_bg,dl.downs_box) then
        self._render_verified=false; return false
    end
    if not chk_visible(self._downs_bg) then
        self._render_verified = false; return false
    end
    if self._downs_icon and self._downs_icon_available then
        if not panel_alive(self._downs_icon) then
            self._render_verified = false; return false
        end
        if not chk_geom(self._downs_icon, dl.downs_icon) then
            self._render_verified=false; return false
        end
        local code, visible = safe_call(self._downs_icon, "visible")
        if code ~= CALL_OK or visible ~= (self._status_art ~= nil) then
            self._render_verified = false; return false
        end
    end
    local style_ok,style_valid=pcall(verify_downs_style, self, dl)
    if not style_ok or not style_valid then
        self._render_verified = false; return false
    end
    if not self._gauge then
        self._render_verified = false
        return false
    end
    local gauge_ok = self._gauge:verify()
    if not gauge_ok then
        self._render_verified = false
        return false
    end
    if not chk_text_item(self, self._downs_label, dl.downs_label, self._dock_label or self._exp_downs_label_text, dl.downs_label_fs) then return false end
    if not chk_text_item(self, self._downs_text, dl.downs_text, self._exp_downs_text, dl.downs_text_fs) then return false end
    if not chk_text_item(self, self._condition_text, dl.condition_text, self._exp_condition_text, dl.condition_text_fs) then return false end
    local fit_ok,fit=pcall(verify_downs_text_fit, self, dl)
    if not fit_ok or not fit then self._render_verified = false; return false end
    self._render_verified = true
    -- quality split approved 2026-11-10
    self._verify_ok_now = true
    return true
end

local PERK_KINDS = {
    vitals = true,
    maniac = true,
    absorption = true,
    dodge = true,
}

local function prove_saferect_true_root(self, candidate, previous_ancestor)
    local rt = kyohud.hud.runtime
    if type(rt) ~= "table" then
        return false
    end
    if rt._mounted ~= true then
        return false
    end
    local mgr = self._manager
    if mgr == nil then
        return false
    end
    if rt._manager ~= mgr then
        return false
    end
    local mh_ok, mh = pcall(function() return managers.hud end)
    if not mh_ok or mh ~= mgr then
        return false
    end
    if self._parent_panel ~= rt._root_panel then
        return false
    end
    if not rt._root_panel or not panel_alive(rt._root_panel) then
        return false
    end
    if type(PlayerBase) ~= "table" or PlayerBase.PLAYER_INFO_HUD_PD2 == nil then
        return false
    end
    local script_ok, script = safe_call(mgr, "script", PlayerBase.PLAYER_INFO_HUD_PD2)
    if script_ok ~= CALL_OK or type(script) ~= "table" then
        return false
    end
    local script_panel = script.panel
    if not script_panel or not panel_alive(script_panel) then
        return false
    end
    if script_panel ~= rt._parent_panel then
        return false
    end
    local parent_ok, root_parent = safe_call(rt._root_panel, "parent")
    if parent_ok ~= CALL_OK or root_parent ~= script_panel then
        return false
    end
    local ws_ok, ws = safe_call(mgr, "workspace", "saferect")
    if ws_ok ~= CALL_OK or ws == nil then
        return false
    end
    local ws_panel_ok, ws_panel = safe_call(ws, "panel")
    if ws_panel_ok ~= CALL_OK or not ws_panel or not panel_alive(ws_panel) then
        return false
    end
    if ws_panel ~= candidate then
        if previous_ancestor ~= ws_panel then
            return false
        end
        local fresh_ok, fresh_parent = safe_call(ws_panel, "parent")
        if fresh_ok ~= CALL_OK or fresh_parent ~= candidate then
            return false
        end
    end
    local key_ok, key = safe_call(ws, "key")
    if key_ok ~= CALL_OK or key == nil then
        return false
    end
    local cfg_ok, cfg = pcall(function()
        local gd = managers.gui_data
        if type(gd) ~= "table" then return nil end
        local wsc = gd._workspace_configuration
        if type(wsc) ~= "table" then return nil end
        return wsc[key]
    end)
    if not cfg_ok or type(cfg) ~= "table" then
        return false
    end
    if cfg.workspace_object ~= "screen" then
        return false
    end
    return true
end

function P:verify_perk(kind, exposure_depth)
    if not PERK_KINDS[kind] then return false end
    if self._mounted ~= true then return false end
    if self._manager == nil then return false end
    local root = self._root
    if not root or not panel_alive(root) then return false end
    local parent = self._parent_panel
    if not parent or not panel_alive(parent) then return false end
    local parent_status, actual_parent = safe_call(root, "parent")
    if parent_status ~= CALL_OK or actual_parent ~= parent then return false end
    local ancestor = root
    local previous_ancestor = nil
    local reached_top = false
    local cumulative = 1
    for depth = 1, 32 do
        local vs, visible = safe_call(ancestor, "visible")
        local als, alpha = safe_call(ancestor, "alpha")
        if vs ~= CALL_OK or visible ~= true or als ~= CALL_OK
            or not is_finite(alpha) or alpha <= 0 then
            return false
        end
        -- Runtime's exposure guard multiplies the first depth + 1 alphas.
        -- This is a live walk, not a certificate shared across acquisitions.
        if exposure_depth and depth <= exposure_depth + 1 then
            cumulative = cumulative * alpha
            if not is_finite(cumulative) or cumulative <= 0 then return false end
        end
        -- même invocation relue telle quelle : lecture seule, aucune mutation depuis le garde root-parent
        local ps, next_parent
        if depth == 1 then
            ps, next_parent = parent_status, actual_parent
        else
            ps, next_parent = safe_call(ancestor, "parent")
        end
        if ps ~= CALL_OK then return false end
        if next_parent == nil then reached_top = true; break end
        if next_parent == ancestor and prove_saferect_true_root(self, ancestor, previous_ancestor) then
            -- Diesel's self-parent workspace still occupies every remaining
            -- hop of root_exposed. Preserve its reads and underflow check.
            if exposure_depth then
                for hop = depth + 1, exposure_depth + 1 do
                    if not panel_alive(ancestor) then return false end
                    local sv, v = safe_call(ancestor, "visible")
                    local sa, a = safe_call(ancestor, "alpha")
                    if sv ~= CALL_OK or v ~= true or sa ~= CALL_OK or not is_finite(a) or a <= 0 then return false end
                    cumulative = cumulative * a
                    if not is_finite(cumulative) or cumulative <= 0 then return false end
                    if hop <= exposure_depth then
                        local sp, p = safe_call(ancestor, "parent")
                        if sp ~= CALL_OK or p ~= ancestor then return false end
                    end
                end
            end
            reached_top = true
            break
        end
        if not panel_alive(next_parent) then return false end
        previous_ancestor = ancestor
        ancestor = next_parent
    end
    if not reached_top then return false end
    if not self._layout_cache then return false end
    local dl = self:_desired_layout(VERIFY_LAYOUT_TOKEN)
    if not dl then return false end
    if not dl.root or not chk_geom(root, dl.root) then return false end
    local gauge = self._gauge
    if not gauge or type(gauge.verify_perk) ~= "function" then return false end
    if gauge._parent ~= self._root then return false end
    -- The built-in proof checks the same root against gauge._parent. A
    -- foreign verifier still needs the independent player-side guard.
    if kind ~= "absorption" or gauge.verify_perk ~= gauge._checks_root_parent then
        if not gauge.root or not panel_alive(gauge.root) then return false end
        local gauge_parent_status, gauge_parent = safe_call(gauge.root, "parent")
        if gauge_parent_status ~= CALL_OK or gauge_parent ~= root then return false end
    end
    if gauge:verify_perk(kind) ~= true then return false end
    return true
end
P._exposure_verifier = P.verify_perk

local function stats_multiplier()
    local gui = tweak_data and tweak_data.gui
    return gui and gui.stats_present_multiplier
end

local function local_player_unit()
    return managers.player:player_unit()
end

function P:_capture_and_render(mgr, checked_gauge)
    local actors = kyohud.hud.actors
    if not actors or type(actors.refresh) ~= "function" then return end
    if type(actors.get_actor) ~= "function" then return end
    local slot = nil
    if type(HUDManager) == "table" then
        slot = HUDManager.PLAYER_PANEL
    end
    if not slot then return end
    local rt = kyohud.hud.runtime
    actors:refresh(mgr or self._manager)
    local snapshot = actors:get_actor(slot)
    local ok, mult = pcall(stats_multiplier)
    if not ok or not is_finite(mult) then mult = nil end
    self:render(snapshot, mult, checked_gauge)
    -- Re-read both live identities after rendering; never use the actor snapshot as proof.
    local unit, damage
    local unit_ok, live_unit = pcall(local_player_unit)
    if unit_ok and live_unit then
        unit = live_unit
        local status, live_damage = safe_call(live_unit, "character_damage")
        if status == CALL_OK then damage = live_damage end
    end
    local health = snapshot and snapshot.health or nil
    local armor = snapshot and snapshot.armor or nil
    local effects = snapshot and snapshot.health_effects or nil
    local delayed = effects and effects.delayed_damage or nil
    local panels = self._manager and self._manager._teammate_panels
    self._delayed_source_receipt = {
        manager = mgr or self._manager,
        entry = panels and panels[slot],
        runtime_root = rt and rt._root_panel or nil,
        generation = rt and rt._generation or nil,
        root = self._root,
        unit = unit,
        damage = damage,
        health_current = health and health.current or nil,
        health_total = health and health.total or nil,
        health_ratio = health and health.ratio or nil,
        armor_current = armor and armor.current or nil,
        armor_total = armor and armor.total or nil,
        armor_ratio = armor and armor.ratio or nil,
        delayed_known = delayed ~= nil and delayed.known == true,
        delayed_amount = delayed and delayed.amount or nil,
    }
    local stored = effects and effects.stored_health or nil
    self._reserve_source_receipt = {
        manager = mgr or self._manager,
        runtime_root = rt and rt._root_panel or nil,
        generation = rt and rt._generation or nil,
        root = self._root,
        unit = unit,
        damage = damage,
        stored_known = stored ~= nil and stored.known == true,
        stored_ratio = stored and stored.ratio or nil,
        stored_max_ratio = stored and stored.max_ratio or nil,
    }
    local pm = managers and managers.player or nil
    local copr_active = nil
    local copr_ratio = nil
    if pm then
        local active_status, active = safe_call(pm, "has_activate_temporary_upgrade",
            "temporary", "copr_ability")
        if active_status == CALL_OK and type(active) == "boolean" then
            copr_active = active
            if active == true then
                local ratio_status, ratio = safe_call(pm, "upgrade_value",
                    "player", "copr_static_damage_ratio", 0)
                if ratio_status == CALL_OK and is_finite(ratio) then
                    copr_ratio = ratio
                end
            end
        end
    end
    self._copr_source_receipt = {
        manager = mgr or self._manager,
        runtime_root = rt and rt._root_panel or nil,
        generation = rt and rt._generation or nil,
        root = self._root,
        unit = unit,
        damage = damage,
        health_current = health and health.current or nil,
        health_total = health and health.total or nil,
        health_ratio = health and health.ratio or nil,
        copr_active = copr_active,
        copr_ratio = copr_ratio,
    }
    -- The new snapshot can fail fitting or a setter after the pre-update
    -- certification succeeded. Do not expose that failed frame until next tick.
    if not self:verify() then
        safe_call(self._root, "set_visible", false)
        return nil
    end
    -- A managed handoff must distinguish a real refresh from an early
    -- return or a valid placeholder rendered without an actor.
    return snapshot
end

local function refresh_phase(self, manager, rt)
    self:_capture_and_render(manager)
    rt:_sync_local_backdrop(nil)
end

function P:on_phase(manager)
    local rt = kyohud.hud.runtime
    if self._phase_sync or self._manager ~= manager or not self._mounted or not self._render_verified
        or not kyohud.settings.enable_hud_foundation or not kyohud.settings.enable_player or is_vr()
        or not rt or not rt._mounted or rt._disabled or rt._freeflight or rt._manager ~= manager
        or not panel_alive(self._root) or not chk_visible(self._root) then return end
    self._phase_sync = true
    local ok = pcall(refresh_phase, self, manager, rt)
    self._phase_sync = nil
    if not ok then
        self._render_verified, self._verify_ok_now = false, false
        if panel_alive(self._root) then safe_call(self._root, "set_visible", false) end
        rt:_h5_release_group("local_p_p")
    end
end

local full_player_verify = P.verify
P._builtin_verify = full_player_verify

-- A live perk can change between presentations without invalidating layout.
-- Use the ordinary delta renderer only after a full read of the previous
-- presentation. A hidden root, foreign verifier or any drift still needs repair.
local function checked_refresh_gauge(self, mgr)
    local g = self._gauge
    if not self._mounted or self._manager ~= mgr or not self._render_verified
        or self.verify ~= full_player_verify or not g or not g.verify or g.verify ~= g._builtin_verify then return end
    self:sync_subtitle_condition(false)
    local dl = self:_desired_layout(VERIFY_LAYOUT_TOKEN)
    local box = dl and dl.gauge
    if not box or g._x ~= box.x or g._y ~= box.y or g._w ~= box.w or g._h ~= box.h
        or g._reference_scale ~= dl.gauge_scale or g._unit ~= self._layout_cache.e then return end
    if self:verify() and self._gauge == g then return g end
end

function P:_repair_and_certify(mgr, refresh)
    if not self._root or not panel_alive(self._root) then return false end
    local checked = refresh and self._layout_cache and checked_refresh_gauge(self, mgr)
    if not checked then safe_call(self._root, "set_visible", true) end
    if self._layout_cache then
        if not checked then self:_apply_layout() end
        self:_capture_and_render(mgr or self._manager, checked)
    end
    return self:verify()
end

local function release_carry(p, rebuilding)
    if p._pickup_row then kyohud.hud.pickups:release(p, rebuilding) end
    local carry = kyohud.hud.carry
    if carry and p._carry_badge then carry:discard_local(p, rebuilding) end
    p._carry_text, p._carry_stack, p._carry_present_due = nil, nil, nil
end

function P:mount(manager)
    if kyohud.settings.enable_player ~= true then return end
    if kyohud.settings.enable_hud_foundation ~= true then return end
    if is_vr() then return end
    local mgr = manager or self._manager
    if not mgr then return end
    self._manager = mgr
    local parent = get_runtime_root()
    if not parent then return end
    if self._mounted and self._root and panel_alive(self._root) then
        if self._parent_panel == parent then
            return
        end
        self:unmount()
    end
    if self._root and not panel_alive(self._root) then
        release_carry(self)
        self._root = nil
        self._gauge = nil
        self._downs_text = nil
        self._condition_text, self._status_kind, self._status_seconds = nil, nil, nil
        self._downs_label, self._downs_bg = nil, nil
        self._downs_icon = nil
        self._downs_icon_available = nil
        self._delayed_source_receipt = nil
        self._reserve_source_receipt = nil
        self._copr_source_receipt = nil
    end
    local status, existing = safe_call(parent, "child", PLAYER_ROOT_NAME)
    if status == CALL_OK and existing ~= nil and panel_alive(existing) then
        if self._root == existing then
            self._mounted = true
            self._parent_panel = parent
            return
        end
        return
    end
    if status ~= CALL_OK then
        return
    end
    local create_status, root = safe_call(parent, "panel", {name = PLAYER_ROOT_NAME, layer = 1})
    if create_status ~= CALL_OK or root == nil then return end
    self._root = root
    self._parent_panel = parent
    self._mounted = true
    local pw_s, pw = safe_call(parent, "w")
    local ph_s, ph = safe_call(parent, "h")
    if pw_s == CALL_OK and ph_s == CALL_OK and is_finite(pw) and is_finite(ph) and pw > 0 and ph > 0 then
        self._layout_cache = self:_compute_layout(pw, ph)
    end
    if self._layout_cache then
        self:_create_primitives()
        self:_apply_layout()
        self:_capture_and_render(mgr)
        self:verify()
    end
end

function P:unmount(manager, rebuilding)
    release_carry(self, rebuilding)
    local rt = kyohud.hud.runtime
    if rt and type(rt._release_delayed_replacement) == "function" then
        rt:_release_delayed_replacement(true)
    end
    if rt and type(rt._release_reserve_replacement) == "function" then
        rt:_release_reserve_replacement(true)
    end
    if rt and type(rt._release_copr_replacement) == "function" then
        rt:_release_copr_replacement(true)
    end
    if not self._mounted and not self._root then return true end
    if self._gauge and type(self._gauge.destroy) == "function" then
        self._gauge:destroy()
    end
    self._gauge = nil
    if self._root then
        if panel_alive(self._root) then
            local parent = self._parent_panel
            if parent and panel_alive(parent) then
                safe_call(parent, "remove", self._root)
            end
        end
        self._root = nil
    end
    self._downs_text = nil
    self._condition_text, self._status_kind, self._status_seconds = nil, nil, nil
    self._downs_label = nil
    self._dock_count,self._dock_label,self._dock_color = nil,nil,nil
    self._downs_label_width = nil
    self._downs_bg = nil
    self._downs_icon = nil
    self._downs_icon_available = nil
    self._downs_metrics = nil
    self._status_valid, self._status_art, self._heart_available = nil, nil, nil
    self._downs_measure_valid = false
    self._parent_panel = nil
    self._mounted = false
    self._layout_cache = nil
    self._render_verified = false
    self._delayed_source_receipt = nil
    self._reserve_source_receipt = nil
    self._copr_source_receipt = nil
    return true
end

function P:rebuild(manager)
    if self._mounted and self._root and panel_alive(self._root) then
        self:_capture_and_render(manager or self._manager)
        self:verify()
    else
        self:mount(manager)
    end
end

function P:refresh_settings(manager)
    if kyohud.settings.enable_player == true
       and kyohud.settings.enable_hud_foundation == true
       and not is_vr() then
        if not self._mounted or not self._root or not panel_alive(self._root) then
            self:mount(manager)
            return
        end
        local parent = self._parent_panel
        if parent and panel_alive(parent) then
            local pw_s, pw = safe_call(parent, "w")
            local ph_s, ph = safe_call(parent, "h")
            if pw_s == CALL_OK and ph_s == CALL_OK and is_finite(pw) and is_finite(ph) and pw > 0 and ph > 0 then
                self._layout_cache = self:_compute_layout(pw, ph)
            end
        end
        if self._layout_cache then
            self:_apply_layout()
            self:_capture_and_render(manager or self._manager)
            self:verify()
        end
    else
        if self._mounted or self._root then
            self:unmount()
        end
    end
end

function P:on_heist_start(manager)
    local actors = kyohud.hud.actors
    if actors and type(actors.on_heist_start) == "function" then
        actors:on_heist_start(manager or self._manager)
    end
end

function P:update(manager, t, dt)
    -- quality split approved 2026-11-10
    self._update_ran_now = false
    self._verify_ok_now = false
    if not t then return end
    if kyohud.settings.enable_player ~= true
       or kyohud.settings.enable_hud_foundation ~= true
       or is_vr() then
        if self._mounted or self._root then
            self:unmount()
        end
        return
    end
    if self._mounted and self._root and not panel_alive(self._root) then
        release_carry(self)
        self._root = nil
        self._gauge = nil
        self._downs_text = nil
        self._condition_text, self._status_kind, self._status_seconds = nil, nil, nil
        self._downs_label, self._downs_bg = nil, nil
        self._downs_icon = nil
        self._downs_icon_available = nil
        self._mounted = false
        self._layout_cache = nil
        self._render_verified = false
        self._delayed_source_receipt = nil
        self._reserve_source_receipt = nil
        self._copr_source_receipt = nil
    end
    if not self._mounted then
        self:mount(manager or self._manager)
    end
    if not self._mounted or not self._root then return end
    if self._last_update_time ~= nil and (t - self._last_update_time) < UPDATE_INTERVAL then
        return
    end
    self._last_update_time = t
    -- quality split approved 2026-11-10: main block ran, not a throttle return.
    self._update_ran_now = true
    if not self:verify() then
        if self._root and panel_alive(self._root) then
            safe_call(self._root, "set_visible", false)
        end
        local repaired = self:_repair_and_certify(manager or self._manager)
        if repaired then
            safe_call(self._root, "set_visible", true)
            return
        end
        -- A recoverable no-op/throwing setter is not a reason to discard all
        -- live primitives. Keep the owned block hidden and retry next update.
        local lost = not self._gauge or self._gauge._primitive_lost == true
        for _, key in ipairs({"_downs_label", "_downs_text", "_condition_text", "_downs_bg"}) do
            if not panel_alive(self[key]) then lost = true end
        end
        if self._downs_icon_available and not panel_alive(self._downs_icon) then
            lost = true
        end
        if lost then
            self:unmount()
            self:mount(manager or self._manager)
        elseif self._root and panel_alive(self._root) then
            safe_call(self._root, "set_visible", false)
        end
        return
    end
    -- As for a short-frame source refresh, require a full live read before
    -- delta rendering. Repairs and layout changes still write everything.
    -- _capture_and_render independently verifies the result before handoff.
    local checked = self.verify == full_player_verify and self._gauge
    self:_capture_and_render(manager or self._manager, checked)
end

function P:destroy(manager)
    if manager and self._manager and manager ~= self._manager then
        return
    end
    self._pickup_row = nil -- final teardown: the runtime root owns the row, no Diesel reads or replay
    local carry = kyohud.hud.carry
    if carry then carry:forget_local(self) end
    self:unmount(manager, true)
end
