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

local function maniac_diag(verifier, predicate, property, expected, actual, index, detail)
    local rt = kyohud.hud.runtime
    if rt and rt._stoic_trace_enabled == true and rt._maniac_diag_active == true
        and rt._maniac_diag_done ~= true then
        if type(detail) == "number" then detail = "ancestor_alpha=" .. tostring(detail) end
        pcall(rt._maniac_diag_report, rt, verifier, predicate, property, expected, actual, index, detail)
    end
end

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

-- One diagnostic continuation AFTER the unchanged depth refusal. Never a
-- certificate: even a nil found beyond hop 32 cannot accept the render.
local function maniac_ancestry_snapshot(root, rt)
    local objects, visited, path = {}, {}, {}
    local function object_id(obj)
        if obj == nil then return 0 end
        for i = 1, #objects do
            if objects[i] == obj then return i end
        end
        objects[#objects + 1] = obj
        return #objects
    end
    local node, terminal, hops, repeat_from = root, "depth_limit", 0, 0
    local raw_repeat = false
    local last_entry
    for hop = 1, 64 do
        hops = hop
        local id = object_id(node)
        visited[id] = hop
        local vs, visible = safe_call(node, "visible")
        local als, alpha = safe_call(node, "alpha")
        local ps, parent = safe_call(node, "parent")
        local ns, name = safe_call(node, "name")
        local label = ns == CALL_OK and type(name) == "string"
            and name:gsub("[^%w_%-]", "_"):sub(1, 32) or type(node)
        if node == root then label = "player_root" end
        if node == rt._root_panel then label = "runtime_root" end
        if node == rt._parent_panel then label = "runtime_parent" end
        local parent_id = ps == CALL_OK and object_id(parent) or -1
        last_entry = hop .. ":" .. id .. ":" .. label .. ":"
            .. tostring(visible) .. ":" .. tostring(alpha) .. ">" .. parent_id
        if hop <= 6 then path[#path + 1] = last_entry end
        if ps ~= CALL_OK then terminal = "parent_unreadable"; break end
        if vs ~= CALL_OK or als ~= CALL_OK then terminal = "exposure_unreadable"; break end
        if parent == nil then terminal = "nil"; break end
        if parent == node then
            terminal, repeat_from, raw_repeat = "self_parent", hop, rawequal(parent, node)
            break
        end
        if visited[parent_id] then
            terminal, repeat_from = "cycle", visited[parent_id]
            raw_repeat = rawequal(parent, objects[parent_id])
            break
        end
        if not panel_alive(parent) then terminal = "parent_dead"; break end
        node = parent
    end
    if hops > 6 then path[#path + 1] = "...;" .. last_entry end
    return "chain_observation=after_refusal chain_terminal=" .. terminal
        .. " chain_hops=" .. hops .. " chain_unique=" .. #objects
        .. " chain_repeat_from=" .. repeat_from .. " chain_raw_repeat=" .. tostring(raw_repeat)
        .. " chain_path=" .. table.concat(path, ";")
end

local function maniac_depth_diag(root)
    local rt = kyohud.hud.runtime
    if not rt or rt._stoic_trace_enabled ~= true or rt._maniac_diag_active ~= true
        or rt._maniac_diag_done == true or rt._maniac_ancestry_captured == true then return end
    rt._maniac_ancestry_captured = true
    local ok, detail = pcall(maniac_ancestry_snapshot, root, rt)
    if not ok then detail = "chain_observation=after_refusal chain_terminal=diagnostic_error" end
    maniac_diag("perk", "ancestor_depth", "predicate", true, false, nil, detail)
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
            return self._root:rect({name="kyohud_downs_bg",layer=0,color=Color(.03,.035,.043)})
        end)
        if ok then self._downs_bg=prim end
    end
    if not self._downs_icon then
        local available = check_texture_available(HEART_TEXTURE_PATH)
        self._downs_icon_available = available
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

-- Move only the owned condition line within the unused space above the loadout.
-- Its chosen position is part of the ordinary geometry proof, not an exemption.
function P:sync_subtitle_condition(apply)
    local lc = self._layout_cache
    if not lc then return end
    local region, y = kyohud._subtitle_bounds, 0
    if region and panel_alive(self._parent_panel) then
        local status, parent = safe_call(self._parent_panel, "parent")
        if status == CALL_OK and parent == region.parent then
            local e = lc.e
            -- The upper band has 12 units of padding before its first cell.
            -- Leave four clear even when a two-line subtitle needs the rest.
            y = region:place(lc.x + DOWNS_RESERVE*e, lc.y, REF_W*e, 22*e, lc.y, lc.y + 92*e, true) - lc.y
        end
    end
    if y == (lc.condition_y or 0) then return end
    lc.condition_y = y
    if apply and panel_alive(self._condition_text) then safe_call(self._condition_text, "set_y", y) end
end

function P:_desired_layout(purpose)
    local lc = self._layout_cache
    if not lc then return nil end
    local x = lc.x - lc.left
    local w, h = lc.w + lc.left + (lc.joined and 2*lc.e or 0), lc.h
    if not is_finite(w) or not is_finite(h) or w <= 0 or h <= 0 then return nil end
    local e = lc.e
    local gauge_w = REF_W * e
    local ge = (360 / 440) * e
    local box_h = 54 * e
    local joined = lc.joined
    local text_h = 24*ge
    local metrics = self._downs_metrics
    if metrics and metrics.primitive==self._downs_text and metrics.text==self._exp_downs_text
        and metrics.fs==24*ge then text_h=math.max(text_h,metrics.height) end
    if purpose == VERIFY_LAYOUT_TOKEN and retained_verify_layout then
        local rr = retained_verify_layout.root
        local rdt = retained_verify_layout.downs_text
        if rr.x == x and rr.y == lc.y and rr.w == w and rr.h == h and rdt.h == text_h
            and retained_verify_layout.joined == joined
            and retained_verify_layout.condition_text.y == (lc.condition_y or 0) then
            return retained_verify_layout
        end
    end
    -- Joined cell origin y=106+8; centers at 16.5 and 43.
    local center_y = joined and 157*e or h-box_h/2
    -- Downs content sits 12e from the right edge of the owned canvas.
    local downs_right = w - 12*e
    local center_x = downs_right - 16*e
    local text_y = center_y-text_h/2
    local text_x = joined and center_x-16*e or 42*e
    local dl = {
        joined = joined,
        root = { x = x, y = lc.y, w = w, h = h },
        gauge = { x = joined and 0 or DOWNS_RESERVE * e, y = h-box_h, w = joined and w or gauge_w, h = box_h },
        gauge_scale = ge,
        downs_box = { x = joined and text_x or 14*e, y = center_y-13*ge, w = (joined and 32 or 64)*e, h = 26*ge },
        downs_label = { x = text_x, y = text_y, w = 32*e, h = text_h },
        downs_icon = { x = joined and center_x-8*e or 24*e, y = joined and 122.5*e or center_y-8*e, w = 16*e, h = 16*e },
        downs_text = { x = text_x, y = text_y, w = 32*e, h = text_h },
        condition_text = { x = lc.left + DOWNS_RESERVE*e, y = lc.condition_y or 0, w = gauge_w, h = 22 * e },
        font = PLAYER_FONT,

        downs_label_fs = 24*ge,
        downs_text_fs = 24*ge,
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
    -- Retain the localized label primitive hidden for lifecycle compatibility.
    -- The visible badge contains only the native remaining-count number.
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
        safe_call(self._downs_bg,"set_color",Color(.03,.035,.043))
        safe_call(self._downs_bg,"set_alpha",.86)
        safe_call(self._downs_bg,"set_visible",false)
    end
    if self._downs_icon and panel_alive(self._downs_icon) and self._downs_icon_available then
        local r = dl.downs_icon
        safe_call(self._downs_icon, "set_shape", r.x, r.y, r.w, r.h)
        safe_call(self._downs_icon, "set_color", Color(159/255, 208/255, 94/255))
        safe_call(self._downs_icon, "set_alpha", 1)
        safe_call(self._downs_icon, "set_visible", true)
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

function P:_resolve_condition_str(snapshot)
    local actors = kyohud.hud.actors
    local has_local = false
    if actors and actors._local_unit ~= nil then
        has_local = true
    end
    if not has_local then
        return loc_text("ky_hud_player_unknown_condition") or "UNKNOWN"
    end
    local ci = snapshot and snapshot.condition_icon
    local ct = snapshot and snapshot.condition_text
    if ci == "mugshot_normal" then
        return ""
    end
    if ct ~= nil and type(ct) == "string" and ct ~= "" then
        return ct
    end
    if ci ~= nil and type(ci) == "string" and ci ~= "" then
        return ci
    end
    return loc_text("ky_hud_player_unknown_condition") or "UNKNOWN"
end

-- A native font's line height is not necessarily its requested font size.
-- Measure the fresh count, retain its center, and keep the visible badge fixed.
function P:_fit_downs_text()
    self._downs_measure_valid=false
    local p=self._downs_text
    local dl=self:_desired_layout()
    if not dl or not panel_alive(p) then return end
    local fs=dl.downs_text_fs
    safe_call(p,"set_font_size",fs)
    local source=self._exp_downs_text
    local metrics=self._downs_metrics
    if not metrics or metrics.primitive~=p or metrics.text~=source or metrics.fs~=fs then
        local ok,w,h=pcall(function()
            local _,_,iw,ih=p:text_rect()
            return iw,ih
        end)
        if not ok or not is_finite(w) or not is_finite(h) or w<0 or h<0 or w>dl.downs_text.w+.5 then return end
        local height=math.max(fs,math.ceil(h))
        local center=dl.downs_text.y+dl.downs_text.h/2
        if center-height/2<0 or center+height/2>dl.root.h then return end
        self._downs_metrics={primitive=p,text=source,fs=fs,height=height}
        dl=self:_desired_layout()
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
        local rt = kyohud.hud.runtime
        local start = rt and rt._residual_probe and rt._residual_stamp and rt:_residual_stamp()
        self._gauge:render(health, armor, mode, multiplier, peer_color, snapshot and snapshot.health_effects or nil, checked_gauge)
        if start and rt._residual_record then
            rt:_residual_record(self._gauge._value_surface and "gauge_dds" or "gauge_rects", start)
        end
    end
    local checked = checked_gauge and checked_gauge == self._gauge
    local downs_str = self:_resolve_downs_str(snapshot)
    if (not checked or downs_str ~= self._exp_downs_text) and panel_alive(self._downs_text) then
        safe_call(self._downs_text, "set_text", downs_str)
        self._exp_downs_text = downs_str
        self:_fit_downs_text()
    end
    local cond_str = self:_resolve_condition_str(snapshot)
    if (not checked or cond_str ~= self._exp_condition_text) and panel_alive(self._condition_text) then
        safe_call(self._condition_text, "set_text", cond_str)
        self._exp_condition_text = cond_str
    end
    -- The loadout renders after the player. Place the local badge once those
    -- bounds and native priority are known, not against last frame's equipment.
    self._carry_text = carry_text
    self._carry_present_due = carry_text ~= nil
end

local function verify_downs_style(self)
    local c=self._downs_bg:color()
    return math.abs(c.r-.03)<.001 and math.abs(c.g-.035)<.001 and math.abs(c.b-.043)<.001
        and math.abs(self._downs_bg:alpha()-.86)<.001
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

-- Keep the per-axis exception diagnostics when tracing. Otherwise the four
-- consecutive reads can share one protected call, not a geometry snapshot.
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
    local rt = kyohud.hud.runtime
    if not rt or not rt._maniac_diag_active then
        local ok, x, y, w, h = pcall(live_geometry, prim)
        return ok and x ~= nil and math.abs(x - desired.x) <= 0.5
            and math.abs(y - desired.y) <= 0.5 and math.abs(w - desired.w) <= 0.5
            and math.abs(h - desired.h) <= 0.5
    end
    local s1, ax = safe_call(prim, "x")
    if s1 ~= CALL_OK or not is_finite(ax) then maniac_diag("full", "geometry_getter", "x", desired.x, ax); return false end
    local s2, ay = safe_call(prim, "y")
    if s2 ~= CALL_OK or not is_finite(ay) then maniac_diag("full", "geometry_getter", "y", desired.y, ay); return false end
    local s3, aw = safe_call(prim, "w")
    if s3 ~= CALL_OK or not is_finite(aw) then maniac_diag("full", "geometry_getter", "w", desired.w, aw); return false end
    local s4, ah = safe_call(prim, "h")
    if s4 ~= CALL_OK or not is_finite(ah) then maniac_diag("full", "geometry_getter", "h", desired.h, ah); return false end
    if math.abs(ax - desired.x) > 0.5 then maniac_diag("full", "geometry", "x", desired.x, ax); return false end
    if math.abs(ay - desired.y) > 0.5 then maniac_diag("full", "geometry", "y", desired.y, ay); return false end
    if math.abs(aw - desired.w) > 0.5 then maniac_diag("full", "geometry", "w", desired.w, aw); return false end
    if math.abs(ah - desired.h) > 0.5 then maniac_diag("full", "geometry", "h", desired.h, ah); return false end
    return true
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
    if s ~= CALL_OK then maniac_diag("full", "player_text_readable", "predicate", true, false); return false, true end
    return t == expected
end

local function chk_text_item(self, prim, rect, exp_text, fs)
    if not prim or not panel_alive(prim) then
        self._render_verified = false
        maniac_diag("full", "player_text_alive", "predicate", true, false)
        return false
    end
    if not chk_geom(prim, rect) then
        self._render_verified = false
        return false
    end
    local visible=chk_visible(prim)
    if (prim==self._downs_label and visible) or (prim~=self._downs_label and not visible) then
        self._render_verified = false
        maniac_diag("full", "player_text_visibility", "predicate", true, false)
        return false
    end
    if not chk_font_size(prim, fs) then
        self._render_verified = false
        maniac_diag("full", "player_text_font_size", "predicate", true, false)
        return false
    end
    local ok, diag_done = chk_text(prim, exp_text)
    if not ok then
        self._render_verified = false
        if not diag_done then maniac_diag("full", "player_text_content", "predicate", true, false) end
        return false
    end
    return true
end

function P:verify()
    -- quality split approved 2026-11-10
    self._verify_ok_now = false
    if self._downs_measure_valid ~= true then
        self._render_verified = false
        maniac_diag("full", "downs_measure", "downs_measure_valid", true, self._downs_measure_valid)
        return false
    end
    if not self._root or not panel_alive(self._root) then
        self._render_verified = false
        maniac_diag("full", "player_root_alive", "predicate", true, false)
        return false
    end
    if not self._parent_panel or not panel_alive(self._parent_panel) then
        self._render_verified = false
        maniac_diag("full", "player_parent_alive", "predicate", true, false)
        return false
    end
    local dl = self:_desired_layout(VERIFY_LAYOUT_TOKEN)
    if not dl then
        self._render_verified = false
        maniac_diag("full", "desired_layout", "predicate", true, false)
        return false
    end
    if not chk_geom(self._root, dl.root) then
        self._render_verified = false
        return false
    end
    if not chk_visible(self._root) then
        self._render_verified = false
        maniac_diag("full", "player_root_visible", "predicate", true, false)
        return false
    end
    if not panel_alive(self._downs_bg) then
        self._render_verified=false;maniac_diag("full", "downs_box", "predicate", true, false); return false
    end
    if not chk_geom(self._downs_bg,dl.downs_box) then
        self._render_verified=false; return false
    end
    if chk_visible(self._downs_bg) then
        self._render_verified=false;maniac_diag("full", "downs_box", "predicate", true, false); return false
    end
    if self._downs_icon and self._downs_icon_available then
        if not panel_alive(self._downs_icon) then
            self._render_verified=false;maniac_diag("full", "downs_icon", "predicate", true, false); return false
        end
        if not chk_geom(self._downs_icon, dl.downs_icon) then
            self._render_verified=false; return false
        end
        if not chk_visible(self._downs_icon) then
            self._render_verified=false;maniac_diag("full", "downs_icon", "predicate", true, false); return false
        end
    end
    local style_ok,style_valid=pcall(verify_downs_style, self)
    if not style_ok or not style_valid then self._render_verified=false;maniac_diag("full", "downs_style", "predicate", true, false); return false end
    if not self._gauge then
        self._render_verified = false
        maniac_diag("full", "gauge_present", "predicate", true, false)
        return false
    end
    local gauge_ok = self._gauge:verify()
    if not gauge_ok then
        self._render_verified = false
        return false
    end
    if not chk_text_item(self, self._downs_label, dl.downs_label, self._exp_downs_label_text, dl.downs_label_fs) then return false end
    if not chk_text_item(self, self._downs_text, dl.downs_text, self._exp_downs_text, dl.downs_text_fs) then return false end
    if not chk_text_item(self, self._condition_text, dl.condition_text, self._exp_condition_text, dl.condition_text_fs) then return false end
    local fit_ok,fit=pcall(verify_downs_text_fit, self, dl)
    if not fit_ok or not fit then self._render_verified=false;maniac_diag("full", "downs_text_fit", "predicate", true, false); return false end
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

-- Diagnostic-only reference formatting for the workspace proof: protected
-- tostring, whitespace collapsed so each record stays one line, bounded length.
local function workspace_proof_ref(v)
    local ok, s = pcall(tostring, v)
    if not ok or type(s) ~= "string" or s == "" then s = type(v) end
    s = s:gsub("%s+", "_")
    if #s > 96 then s = s:sub(1, 96) end
    return s
end

-- One workspace-proof observation per VM, maniac kind only, fired strictly
-- AFTER the unchanged guard refusal. Snapshot only, never a certificate. The
-- latch is taken before any formatting/read so a raising logger cannot change
-- a later result; the whole body stays pcall-isolated. Absorption and dodge
-- must neither emit nor consume this capture.
local function workspace_proof_diag(kind, property, expected, actual, candidate, ws_panel, previous_ancestor, read_status)
    if kind ~= "maniac" then return end
    local rt = kyohud.hud.runtime
    if type(rt) ~= "table" then return end
    if rt._stoic_trace_enabled ~= true or rt._maniac_diag_active ~= true
        or rt._maniac_diag_done == true then return end
    if rt._maniac_workspace_proof_captured == true then return end
    rt._maniac_workspace_proof_captured = true
    pcall(function()
        local detail
        if property == "workspace_root_identity" then
            detail = "expected_ref=" .. workspace_proof_ref(candidate)
                .. " actual_ref=" .. workspace_proof_ref(ws_panel)
                .. " candidate_ref=" .. workspace_proof_ref(candidate)
            local ps, ws_parent = safe_call(ws_panel, "parent")
            if ps ~= CALL_OK then
                detail = detail .. " ws_parent_is_candidate=unknown"
            else
                detail = detail .. " ws_parent_is_candidate=" .. tostring(ws_parent == candidate)
                    .. " ws_parent_raw_candidate=" .. tostring(rawequal(ws_parent, candidate))
                    .. " ws_parent_ref=" .. workspace_proof_ref(ws_parent)
            end
            detail = detail .. " ws_panel_is_previous_ancestor=" .. tostring(ws_panel == previous_ancestor)
        elseif property == "workspace_root_parent" then
            detail = "expected_ref=" .. workspace_proof_ref(candidate)
                .. " actual_ref=" .. workspace_proof_ref(ws_panel)
                .. " parent_read_status=" .. workspace_proof_ref(read_status)
        elseif candidate ~= nil or ws_panel ~= nil then
            detail = "expected_ref=" .. workspace_proof_ref(candidate)
                .. " actual_ref=" .. workspace_proof_ref(ws_panel)
        end
        maniac_diag("perk", "workspace_proof", property, expected, actual, nil, detail)
    end)
end

local function prove_saferect_true_root(self, candidate, previous_ancestor, kind)
    local rt = kyohud.hud.runtime
    if type(rt) ~= "table" then
        workspace_proof_diag(kind, "runtime_type", "table", type(rt))
        return false
    end
    if rt._mounted ~= true then
        workspace_proof_diag(kind, "mounted", true, rt._mounted)
        return false
    end
    local mgr = self._manager
    if mgr == nil then
        workspace_proof_diag(kind, "manager", "table", type(mgr))
        return false
    end
    if rt._manager ~= mgr then
        workspace_proof_diag(kind, "current_manager", true, false, mgr, rt._manager)
        return false
    end
    local mh_ok, mh = pcall(function() return managers.hud end)
    if not mh_ok or mh ~= mgr then
        workspace_proof_diag(kind, "runtime_manager", true, false, mgr, mh)
        return false
    end
    if self._parent_panel ~= rt._root_panel then
        workspace_proof_diag(kind, "owned_parent", true, false, rt._root_panel, self._parent_panel)
        return false
    end
    if not rt._root_panel or not panel_alive(rt._root_panel) then
        workspace_proof_diag(kind, "runtime_root", true, false)
        return false
    end
    if type(PlayerBase) ~= "table" or PlayerBase.PLAYER_INFO_HUD_PD2 == nil then
        workspace_proof_diag(kind, "player_base", "table", type(PlayerBase))
        return false
    end
    local script_ok, script = safe_call(mgr, "script", PlayerBase.PLAYER_INFO_HUD_PD2)
    if script_ok ~= CALL_OK or type(script) ~= "table" then
        workspace_proof_diag(kind, "script", "table", type(script))
        return false
    end
    local script_panel = script.panel
    if not script_panel or not panel_alive(script_panel) then
        workspace_proof_diag(kind, "script_panel_alive", true, false)
        return false
    end
    if script_panel ~= rt._parent_panel then
        workspace_proof_diag(kind, "script_panel_identity", true, false, rt._parent_panel, script_panel)
        return false
    end
    local parent_ok, root_parent = safe_call(rt._root_panel, "parent")
    if parent_ok ~= CALL_OK or root_parent ~= script_panel then
        workspace_proof_diag(kind, "runtime_root_parent", true, false, script_panel, root_parent)
        return false
    end
    local ws_ok, ws = safe_call(mgr, "workspace", "saferect")
    if ws_ok ~= CALL_OK or ws == nil then
        workspace_proof_diag(kind, "workspace", "table", type(ws))
        return false
    end
    local ws_panel_ok, ws_panel = safe_call(ws, "panel")
    if ws_panel_ok ~= CALL_OK or not ws_panel or not panel_alive(ws_panel) then
        workspace_proof_diag(kind, "workspace_panel", true, false)
        return false
    end
    if ws_panel ~= candidate then
        if previous_ancestor ~= ws_panel then
            workspace_proof_diag(kind, "workspace_root_identity", true, false, candidate, ws_panel, previous_ancestor)
            return false
        end
        local fresh_ok, fresh_parent = safe_call(ws_panel, "parent")
        if fresh_ok ~= CALL_OK or fresh_parent ~= candidate then
            workspace_proof_diag(kind, "workspace_root_parent", true, false, candidate, fresh_parent, previous_ancestor, fresh_ok)
            return false
        end
    end
    local key_ok, key = safe_call(ws, "key")
    if key_ok ~= CALL_OK or key == nil then
        workspace_proof_diag(kind, "workspace_key", true, false)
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
        workspace_proof_diag(kind, "workspace_config", "table", type(cfg))
        return false
    end
    if cfg.workspace_object ~= "screen" then
        workspace_proof_diag(kind, "workspace_object", "screen", cfg.workspace_object)
        return false
    end
    return true
end

function P:verify_perk(kind, exposure_depth)
    if not PERK_KINDS[kind] then if kind == "maniac" then maniac_diag("perk", "perk_kind", "predicate", true, false) end; return false end
    if self._mounted ~= true then if kind == "maniac" then maniac_diag("perk", "player_mounted", "predicate", true, false) end; return false end
    if self._manager == nil then if kind == "maniac" then maniac_diag("perk", "player_manager_present", "predicate", true, false) end; return false end
    local root = self._root
    if not root or not panel_alive(root) then if kind == "maniac" then maniac_diag("perk", "player_root_alive", "predicate", true, false) end; return false end
    local parent = self._parent_panel
    if not parent or not panel_alive(parent) then if kind == "maniac" then maniac_diag("perk", "player_parent_alive", "predicate", true, false) end; return false end
    local parent_status, actual_parent = safe_call(root, "parent")
    if parent_status ~= CALL_OK or actual_parent ~= parent then if kind == "maniac" then maniac_diag("perk", "player_root_parent", "predicate", true, false) end; return false end
    local ancestor = root
    local previous_ancestor = nil
    local reached_top = false
    local cumulative = 1
    for diag_hop = 1, 32 do
        local vs, visible = safe_call(ancestor, "visible")
        local als, alpha = safe_call(ancestor, "alpha")
        if vs ~= CALL_OK or visible ~= true or als ~= CALL_OK
            or not is_finite(alpha) or alpha <= 0 then
            if kind == "maniac" then maniac_diag("perk", "ancestor_exposure", "visible_alpha", "true_positive", visible, diag_hop, alpha) end
            return false
        end
        -- Runtime's exposure guard multiplies the first depth + 1 alphas.
        -- This is a live walk, not a certificate shared across acquisitions.
        if exposure_depth and diag_hop <= exposure_depth + 1 then
            cumulative = cumulative * alpha
            if not is_finite(cumulative) or cumulative <= 0 then return false end
        end
        -- même invocation relue telle quelle : lecture seule, aucune mutation depuis le garde root-parent
        local ps, next_parent
        if diag_hop == 1 then
            ps, next_parent = parent_status, actual_parent
        else
            ps, next_parent = safe_call(ancestor, "parent")
        end
        if ps ~= CALL_OK then if kind == "maniac" then maniac_diag("perk", "ancestor_parent_readable", "predicate", true, false) end; return false end
        if next_parent == nil then reached_top = true; break end
        if next_parent == ancestor and prove_saferect_true_root(self, ancestor, previous_ancestor, kind) then
            -- Diesel's self-parent workspace still occupies every remaining
            -- hop of root_exposed. Preserve its reads and underflow check.
            if exposure_depth then
                for hop = diag_hop + 1, exposure_depth + 1 do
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
        if not panel_alive(next_parent) then if kind == "maniac" then maniac_diag("perk", "ancestor_alive", "predicate", true, false) end; return false end
        previous_ancestor = ancestor
        ancestor = next_parent
    end
    if not reached_top then if kind == "maniac" then maniac_depth_diag(root) end; return false end
    if not self._layout_cache then if kind == "maniac" then maniac_diag("perk", "layout_cache", "predicate", true, false) end; return false end
    local dl = self:_desired_layout(VERIFY_LAYOUT_TOKEN)
    if not dl then if kind == "maniac" then maniac_diag("perk", "desired_layout", "predicate", true, false) end; return false end
    if not dl.root or not chk_geom(root, dl.root) then if kind == "maniac" then maniac_diag("perk", "player_root_geometry", "predicate", true, false) end; return false end
    local gauge = self._gauge
    if not gauge or type(gauge.verify_perk) ~= "function" then if kind == "maniac" then maniac_diag("perk", "gauge_verifier_present", "predicate", true, false) end; return false end
    if gauge._parent ~= self._root then if kind == "maniac" then maniac_diag("perk", "gauge_owner_parent", "predicate", true, false) end; return false end
    if not gauge.root or not panel_alive(gauge.root) then if kind == "maniac" then maniac_diag("perk", "gauge_root_alive", "predicate", true, false) end; return false end
    local gauge_parent_status, gauge_parent = safe_call(gauge.root, "parent")
    if gauge_parent_status ~= CALL_OK or gauge_parent ~= root then if kind == "maniac" then maniac_diag("perk", "gauge_root_parent", "predicate", true, false) end; return false end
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
    local probe = rt and rt._residual_probe
    local start = probe and probe.active and not probe.done and not probe.mode and rt:_residual_stamp()
    actors:refresh(mgr or self._manager)
    local snapshot = actors:get_actor(slot)
    if start then rt:_residual_record("player_actor", start) end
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
    end
end

function P:_repair_and_certify(mgr)
    if not self._root or not panel_alive(self._root) then return false end
    safe_call(self._root, "set_visible", true)
    if self._layout_cache then
        self:_apply_layout()
        self:_capture_and_render(mgr or self._manager)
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
        self._condition_text = nil
        self._downs_label = nil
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
    self._condition_text = nil
    self._downs_label = nil
    self._downs_label_width = nil
    self._downs_bg = nil
    self._downs_icon = nil
    self._downs_icon_available = nil
    self._downs_metrics = nil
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

local full_player_verify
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
        self._condition_text = nil
        self._downs_label = nil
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
    -- Only this path just read back the gauge in full. Direct renders,
    -- repairs and layout changes must still write the entire presentation.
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

-- Opt-in residual phase probe. Static wrappers are installed after the fresh
-- method definitions and preserve the original bodies, return arity and error
-- propagation. Timing helpers are inert unless a bounded capture is active.
local function install_residual_phase(module, method_name, phase_name, returns_value)
    local marker = "_residual_phase_" .. phase_name
    if module[method_name] == module[marker] then return end
    local original = module[method_name]
    if type(original) ~= "function" then return end
    local wrapped
    if returns_value then
        wrapped = function(self, ...)
            local rt = kyohud.hud.runtime
            local start
            if rt and type(rt._residual_stamp) == "function" then
                start = rt:_residual_stamp()
            end
            local result = original(self, ...)
            if start ~= nil and rt and type(rt._residual_record) == "function" then
                rt:_residual_record(phase_name, start)
            end
            return result
        end
    else
        wrapped = function(self, ...)
            local rt = kyohud.hud.runtime
            local start
            if rt and type(rt._residual_stamp) == "function" then
                start = rt:_residual_stamp()
            end
            original(self, ...)
            if start ~= nil and rt and type(rt._residual_record) == "function" then
                rt:_residual_record(phase_name, start)
            end
        end
    end
    module[marker] = wrapped
    module[method_name] = wrapped
end

install_residual_phase(P, "_capture_and_render", "player_capture", false)
install_residual_phase(P, "render", "player_render", false)
install_residual_phase(P, "verify", "player_verify", true)
full_player_verify = P.verify
