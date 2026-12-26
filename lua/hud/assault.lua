kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then Kyosh1roHUD = kyohud end

kyohud.hud = kyohud.hud or {}

local A = kyohud.hud.assault or {}
kyohud.hud.assault = A

A._state = A._state or {}
local S = A._state
if S.active == nil then S.active = false end
if S.endless == nil then S.endless = false end
if S.phase == nil then S.phase = nil end
if S.presenting == nil then S.presenting = false end
if S.client_preparation == nil then S.client_preparation = false end
if S.is_host == nil then S.is_host = false end

A._native_mode = A._native_mode

local REQUIRED_CONTEXT = "lib/managers/hudmanagerpd2"

local function is_finite_nonneg(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    if v < 0 then return false end
    return true
end

local VALID_PHASES = {
    anticipation = true,
    build = true,
    sustain = true,
    fade = true,
}

local function _collect_phase(state, is_host)
    if not is_host then return nil end
    local ok_td, td = pcall(function() return state._task_data end)
    if not ok_td or type(td) ~= "table" then return nil end
    local ok_a, assault = pcall(function() return td.assault end)
    if not ok_a or type(assault) ~= "table" then return nil end
    local ok_active, active = pcall(function() return assault.active end)
    if not ok_active or active ~= true then return nil end
    local ok_p, phase = pcall(function() return assault.phase end)
    if not ok_p or type(phase) ~= "string" then return nil end
    if not VALID_PHASES[phase] then return nil end
    return phase
end

function A:_purge_bai_bridge()
    self._bai_instance = nil
    self._bai_registered = false
    self._bai_bonus_phase = nil
    self._bai_qualified = false
    self._bai_advanced_active = false
    self._bai_show_assault_states = nil
    self._bai_source = nil
    self._bai_manager = nil
    self._bai_corner = nil
    self._bai_heist_id = nil
end

function A:_bai_track_provenance()
    self._bai_source = self._source
    self._bai_manager = self._manager
    self._bai_heist_id = self._heist_manager_id
    if self._manager then
        local ok_c, c = pcall(function() return self._manager._hud_assault_corner end)
        if ok_c then
            self._bai_corner = c
        else
            self._bai_corner = nil
        end
    else
        self._bai_corner = nil
    end
end

function A:_bai_provenance_stale()
    if self._bai_source ~= self._source then return true end
    if self._bai_manager ~= self._manager then return true end
    if self._bai_heist_id ~= self._heist_manager_id then return true end
    if self._manager and self._bai_corner then
        local ok_c, c = pcall(function() return self._manager._hud_assault_corner end)
        if ok_c and c ~= self._bai_corner then return true end
    end
    return false
end

local function _bai_cb_live_valid(self_ref, bai)
    if self_ref._bai_instance ~= bai then return false end
    local lh = false
    local ok_bh, bh = pcall(function() return bai.BAIHost end)
    if ok_bh and bh == true then lh = true end
    if not lh and self_ref._manager then
        local ok_c, c = pcall(function() return self_ref._manager._hud_assault_corner end)
        if ok_c and type(c) == "table" then
            local ok_ch, ch = pcall(function() return c.BAIHost end)
            if ok_ch and ch == true then lh = true end
        end
    end
    local ls = false
    if lh and type(bai.GetOption) == "function" then
        local ok_so, so = pcall(function() return bai:GetOption("show_assault_states") end)
        if ok_so and so == true then ls = true end
    end
    if not (lh and ls) then return false end
    local ok_gs, gs = pcall(function() return managers.groupai:state() end)
    if not ok_gs or not gs then return false end
    if gs ~= self_ref._bai_source then return false end
    if self_ref._manager ~= self_ref._bai_manager then return false end
    if self_ref._heist_manager_id ~= self_ref._bai_heist_id then return false end
    if self_ref._bai_corner then
        local ok_lc, lc = pcall(function() return self_ref._manager._hud_assault_corner end)
        if not ok_lc or lc ~= self_ref._bai_corner then return false end
    end
    local ok_am, am = pcall(function() return gs:get_assault_mode() end)
    if not ok_am or am ~= true then return false end
    if self_ref._state.active ~= true then return false end
    return true
end

function A:_register_bai_callbacks(bai)
    local ok_el, el = pcall(function() return bai.EventList end)
    if not ok_el or type(el) ~= "table" then return end
    local asc_name = el.AssaultStateChange
    local asco_name = el.AssaultStateChangeOverride
    if type(bai.AddEvent) ~= "function" then return end
    local self_ref = self
    if type(asc_name) == "string" then
        local cb = function(state)
            if not _bai_cb_live_valid(self_ref, bai) then return end
            if state ~= "build" and state ~= "sustain" and state ~= "fade" and state ~= "anticipation" then return end
            if self_ref._state.is_host == true and self_ref._state.phase then return end
            self_ref._bai_bonus_phase = state
            self_ref._data_dirty = true
        end
        pcall(function() bai:AddEvent(asc_name, cb, 0, 0, "kyohud_bai_state") end)
    end
    if type(asco_name) == "string" then
        local cb_ov = function(state, override)
            if not _bai_cb_live_valid(self_ref, bai) then return end
            if override ~= true then return end
            if state ~= "build" and state ~= "sustain" and state ~= "fade" and state ~= "anticipation" then return end
            if self_ref._state.is_host == true and self_ref._state.phase then return end
            self_ref._bai_bonus_phase = state
            self_ref._data_dirty = true
        end
        pcall(function() bai:AddEvent(asco_name, cb_ov, 0, 0, "kyohud_bai_override") end)
    end
end

function A:_refresh_bai_bridge()
    local ok_bai, bai = pcall(function() return BAI end)
    if not ok_bai or type(bai) ~= "table" then
        self:_purge_bai_bridge()
        return
    end
    local advanced = true
    if type(bai.ShowAdvancedAssaultInfo) == "function" then
        local ok_adv, adv_val = pcall(function() return bai:ShowAdvancedAssaultInfo() end)
        if ok_adv and type(adv_val) == "boolean" then
            advanced = adv_val
        end
    end
    if self._bai_instance ~= nil and self._bai_instance ~= bai then
        self:_purge_bai_bridge()
    end
    self._bai_instance = bai
    self._bai_advanced_active = advanced
    local bai_host = false
    local ok_host, host_val = pcall(function() return bai.BAIHost end)
    if ok_host and host_val == true then
        bai_host = true
    end
    if not bai_host and self._manager then
        local ok_corner, corner = pcall(function() return self._manager._hud_assault_corner end)
        if ok_corner and type(corner) == "table" then
            local ok_ch, ch_val = pcall(function() return corner.BAIHost end)
            if ok_ch and ch_val == true then
                bai_host = true
            end
        end
    end
    local show_states = false
    if bai_host then
        if type(bai.GetOption) == "function" then
            local ok_opt, opt_val = pcall(function() return bai:GetOption("show_assault_states") end)
            if ok_opt and opt_val == true then
                show_states = true
            end
        end
    end
    self._bai_show_assault_states = show_states
    local qualified = bai_host and show_states
    if not qualified then
        if self._bai_qualified then
            self._bai_bonus_phase = nil
            self._data_dirty = true
        end
        self._bai_qualified = false
        return
    end
    self._bai_qualified = true
    if not self._bai_registered then
        self:_register_bai_callbacks(bai)
        self._bai_registered = true
        self:_bai_track_provenance()
    else
        if self:_bai_provenance_stale() then
            self._bai_bonus_phase = nil
            self._data_dirty = true
            self:_bai_track_provenance()
        end
    end
end

kyohud.hud._installed_hooks = kyohud.hud._installed_hooks or {}

function A:snapshot(manager)
    local previous_source = self._source
    local first_mount_with_events = (previous_source == nil) and (self._event_manager == self._manager)

    local ok_state, state = pcall(function()
        return managers.groupai:state()
    end)

    if not ok_state or not state then
        self._lull_source, self._lull_manager = nil, nil
        if not first_mount_with_events then
            self._event_manager = nil
            self._event_has_active = false
            self._event_has_endless = false
            self._event_has_number = false
            self._event_has_hostages = false
            self._event_has_client_preparation = false
            self._state.active = false
            self._state.endless = false
            self._state.number = nil
            self._state.hostages = nil
            self._state.converted = nil
            self._state.phase = nil
            self._state.is_host = false
            self._state.client_preparation = false
            self._state.presenting = false
        else
            if not self._event_has_active then self._state.active = false end
            if not self._event_has_endless then self._state.endless = false end
            if not self._event_has_number then self._state.number = nil end
            if not self._event_has_hostages then self._state.hostages = nil end
            self._state.converted = nil
            if not self._event_has_client_preparation then self._state.client_preparation = false end
            self._state.phase = nil
            self._state.is_host = false
        end
        self._source = nil
        self:_apply_event_provenance()
        self:_update_presenting()
        return
    end

    if previous_source ~= nil and previous_source ~= state then
        self._lull_source, self._lull_manager = nil, nil
        self._event_manager = nil
        self._event_has_active = false
        self._event_has_endless = false
        self._event_has_number = false
        self._event_has_hostages = false
        self._event_client_preparation = false
        self._event_has_client_preparation = false
        self._state.client_preparation = false
        self._after_assault_active = false
        self._after_assault_pending = false
        self._after_assault_start = nil
    end

    self._source = state

    local ok1, v1 = pcall(function() return state:get_assault_mode() end)
    self._state.active = (ok1 and v1 == true)

    local ok2, v2 = pcall(function() return state:get_hunt_mode() end)
    self._state.endless = (ok2 and v2 == true)

    local is_server = false
    local net_decided = false
    local ok_net, net_srv = pcall(function() return Network:is_server() end)
    if ok_net then
        is_server = (net_srv == true)
        net_decided = true
    end
    if not net_decided then
        local ok_s, s = pcall(function() return state._is_server end)
        if ok_s and s == true then is_server = true end
    end
    self._state.is_host = is_server

    self._state.phase = _collect_phase(state, is_server)

    local ok3, v3 = pcall(function() return state:get_assault_number() end)
    if ok3 and is_finite_nonneg(v3) then
        self._state.number = v3
    else
        self._state.number = nil
    end

    local ok4, hc = pcall(function() return state:hostage_count() end)
    if ok4 and is_finite_nonneg(hc) then
        self._state.hostages = hc
    else
        self._state.hostages = nil
    end

    local ok5, registry = pcall(function() return state:all_converted_enemies() end)
    if ok5 and type(registry) == "table" then
        local count = 0
        local all_ok = true
        for _, unit in pairs(registry) do
            local ok_alive, is_alive = pcall(function() return alive(unit) end)
            if not ok_alive or type(is_alive) ~= "boolean" then all_ok = false; break end
            if is_alive then
                local ok_cd, cd = pcall(function() return unit:character_damage() end)
                if not ok_cd or (type(cd) ~= "table" and type(cd) ~= "userdata") then
                    all_ok = false
                    break
                end
                local ok_dead, is_dead = pcall(function() return cd:dead() end)
                if not ok_dead or (is_dead ~= nil and is_dead ~= false and is_dead ~= true) then
                    all_ok = false
                    break
                end
                if is_dead ~= true then
                    count = count + 1
                end
            end
        end
        if all_ok then
            self._state.converted = count
        else
            self._state.converted = nil
        end
    else
        self._state.converted = nil
    end

    self:_apply_event_provenance()
    self:_update_presenting()
end

function A:_apply_event_provenance()
    if self._event_manager ~= self._manager then return end
    if self._event_has_active then
        self._state.active = self._event_active == true
    end
    if self._event_has_endless then
        self._state.endless = self._event_endless == true
    end
    if self._event_has_number then
        self._state.number = self._event_number
    end
    if self._event_has_hostages then
        self._state.hostages = self._event_hostages
    end
    if self._event_has_client_preparation then
        self._state.client_preparation = self._event_client_preparation == true
    end
end

function A:_update_presenting()
    if self._state.active == true or self._state.endless == true
        or self._state.phase == "anticipation" or self._state.client_preparation == true then
        self._lull_source, self._lull_manager = nil, nil
    end
    local active = self._state.active == true
    local endless = self._state.endless == true
    local is_host = self._state.is_host == true
    local phase = self._state.phase
    local client_prep = self._state.client_preparation == true
    local after = self._after_assault_active == true
    if endless or active or self._wave then
        self._state.presenting = true
    elseif after or self:_is_lull() then
        self._state.presenting = true
    elseif is_host and type(phase) == "string" and phase == "anticipation" then
        self._state.presenting = true
    elseif client_prep then
        self._state.presenting = true
    else
        self._state.presenting = false
    end
end

A._mounted = A._mounted or false
A._root_panel = A._root_panel
A._parent_panel = A._parent_panel
A._manager = A._manager
A._bg_rect = A._bg_rect
A._ticker_panel = A._ticker_panel
A._ticker_a = A._ticker_a
A._ticker_b = A._ticker_b
A._glyph_prim = A._glyph_prim
A._status_bg = A._status_bg
A._hostages_prim = A._hostages_prim
A._converted_prim = A._converted_prim
A._hostages_bg = A._hostages_bg
A._converted_bg = A._converted_bg
A._hostages_icon = A._hostages_icon
A._converted_icon = A._converted_icon
A._layout_cache = A._layout_cache
A._render_verified = A._render_verified or false
A._render_failed = A._render_failed or false
A._ticker_x_a = A._ticker_x_a or 0
A._ticker_x_b = A._ticker_x_b or 0
A._ticker_measured_w = A._ticker_measured_w or 0
A._ticker_gap = A._ticker_gap
A._status_font_size = A._status_font_size
A._hostages_measured_w = A._hostages_measured_w or 0
A._converted_measured_w = A._converted_measured_w or 0
A._bg_mark = A._bg_mark or false
A._status_bg_mark = A._status_bg_mark or false
A._hostages_bg_mark = A._hostages_bg_mark or false
A._converted_bg_mark = A._converted_bg_mark or false
A._wave_bg_mark = A._wave_bg_mark or false
A._color_current = A._color_current
A._color_target = A._color_target
A._color_fade_active = A._color_fade_active or false
A._color_fade_elapsed = A._color_fade_elapsed or 0
A._color_fade_from_r = A._color_fade_from_r
A._color_fade_from_g = A._color_fade_from_g
A._color_fade_from_b = A._color_fade_from_b
A._color_fade_to_r = A._color_fade_to_r
A._color_fade_to_g = A._color_fade_to_g
A._color_fade_to_b = A._color_fade_to_b
A._render_palette = A._render_palette
A._transition_old_font_size = A._transition_old_font_size
A._last_counter_time = A._last_counter_time
A._snapshot_taken = A._snapshot_taken or false
A._cached_ticker_text = A._cached_ticker_text
A._cached_glyph_text = A._cached_glyph_text
A._cached_hostages_text = A._cached_hostages_text
A._cached_converted_text = A._cached_converted_text
A._cached_font = A._cached_font
A._cached_font_size = A._cached_font_size
A._cached_bg_key = A._cached_bg_key
A._cached_text_color_key = A._cached_text_color_key
A._cached_status_texture = A._cached_status_texture
A._texture_avail_cache = A._texture_avail_cache or {}

A._native_corner = A._native_corner
A._native_hud_panel = A._native_hud_panel
A._native_targets = A._native_targets
A._native_acquired = A._native_acquired or false
A._native_generation = A._native_generation or 0
A._native_requests = A._native_requests
A._native_had_text_panel = A._native_had_text_panel
A._conflict_corner = A._conflict_corner

A._event_manager = A._event_manager
A._event_active = A._event_active
A._event_endless = A._event_endless
A._event_number = A._event_number
A._event_hostages = A._event_hostages
A._event_has_active = A._event_has_active or false
A._event_has_number = A._event_has_number or false
A._event_has_endless = A._event_has_endless or false
A._event_has_hostages = A._event_has_hostages or false
A._event_client_preparation = A._event_client_preparation
A._event_has_client_preparation = A._event_has_client_preparation or false
A._data_dirty = A._data_dirty or false
A._heist_manager_id = A._heist_manager_id
A._bai_instance = A._bai_instance
A._bai_registered = A._bai_registered or false
A._bai_bonus_phase = A._bai_bonus_phase
A._bai_qualified = A._bai_qualified or false
A._bai_advanced_active = A._bai_advanced_active or false
A._bai_show_assault_states = A._bai_show_assault_states
A._bai_source = A._bai_source
A._bai_manager = A._bai_manager
A._bai_corner = A._bai_corner
A._bai_heist_id = A._bai_heist_id

A._transition_active = A._transition_active or false
A._transition_elapsed = A._transition_elapsed or 0
A._transition_duration = 0.15
A._outgoing_ticker_a = A._outgoing_ticker_a
A._outgoing_ticker_b = A._outgoing_ticker_b
A._transition_old_text = A._transition_old_text
A._transition_old_x_a = A._transition_old_x_a
A._transition_old_x_b = A._transition_old_x_b
A._transition_old_w = A._transition_old_w
A._transition_old_color_r = A._transition_old_color_r
A._transition_old_color_g = A._transition_old_color_g
A._transition_old_color_b = A._transition_old_color_b
A._cached_label_key = A._cached_label_key
A._force_full = A._force_full or false
A._last_full_time = A._last_full_time
A._last_verify_time = A._last_verify_time
A._prov_root = A._prov_root
A._prov_parent = A._prov_parent
A._prov_manager = A._prov_manager
A._prov_layout = A._prov_layout
A._prov_source = A._prov_source

A._after_assault_active = A._after_assault_active or false
A._after_assault_start = A._after_assault_start
A._after_assault_pending = A._after_assault_pending or false

local ASSAULT_ROOT_NAME = "kyohud_assault_panel"
local BG_RECT_NAME = "kyohud_assault_bg"
local STATUS_BG_NAME = "kyohud_assault_status_bg"
local TICKER_PANEL_NAME = "kyohud_assault_ticker"
local TICKER_A_NAME = "kyohud_assault_ticker_a"
local TICKER_B_NAME = "kyohud_assault_ticker_b"
local GLYPH_NAME = "kyohud_assault_glyph"
local HOSTAGES_NAME = "kyohud_assault_hostages"
local CONVERTED_NAME = "kyohud_assault_converted"
local HOSTAGES_BG_NAME = "kyohud_assault_hostages_bg"
local CONVERTED_BG_NAME = "kyohud_assault_converted_bg"
local HOSTAGES_ICON_NAME = "kyohud_assault_hostages_icon"
local CONVERTED_ICON_NAME = "kyohud_assault_converted_icon"

local TEX_ASSAULT = "guis/textures/pd2/hud_icon_assaultbox"
local TEX_PADLOCK = "guis/textures/pd2/hud_icon_padlockbox"
local TEX_HOSTAGE = "guis/textures/pd2/hud_icon_hostage"
local TEX_CONVERTED = "guis/textures/pd2/skilltree/icons_atlas"
local TEX_CONVERTED_RECT = { 384, 512, 64, 64 }

local REF_MARGIN_RIGHT = 40
local REF_WIDTH = 383
local REF_HEIGHT = 78
local REF_TICKER_W = 383
local REF_TICKER_H = 40
local REF_STATUS_W = 40
local REF_STATUS_H = 40
local REF_COUNTER_VGAP = 4
local REF_COUNTER_H = 34
local REF_FONT_SIZE = 20
local REF_COUNTER_FONT = 22
local MIN_FONT_SIZE = 12
local MIN_COUNTER_FONT = 10
local REF_TICKER_SPEED = 60
local REF_TICKER_GAP = 40
local REF_CELL_PAD = 10
local REF_ICON_SIZE = 24
local REF_ICON_GAP = 6
local REF_CELL_GAP = 3
local REF_PLATE_GAP = 5
local REF_COUNTER_W = 66
local REF_COUNTER_GAP = 5
local REF_PLATE_STATUS_W = REF_COUNTER_W * 2 + REF_COUNTER_GAP
local PLATE_SKEW_RATIO = 0.13
local COLOR_FADE_DURATION = 0.55
local TEX_WAVE = "guis/textures/pd2/specialization/icons_atlas"
local COUNTER_INTERVAL = 0.5
local TRANSITION_DURATION = 0.15
local AFTER_ASSAULT_WINDOW = 1.5

local PHASE_LABEL_KEYS = {
    difficulty = true,
    ky_hud_assault_lull = true,
    ky_hud_assault_preparation = true,
    ky_hud_assault_build = true,
    ky_hud_assault_sustain = true,
    ky_hud_assault_fade = true,
    ky_hud_assault_status = true,
    ky_hud_assault_endless = true,
    ky_hud_assault_after = true,

}

local function a_panel_alive(p)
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

local a_call_ok = "ok"
local a_call_missing = "missing"
local a_call_error = "error"

-- Diesel can throw while indexing the object as well as when calling it.
-- Protect both steps together and always look up the current method.
local function a_dispatch(obj, method_name, ...)
    local method = obj[method_name]
    if type(method) ~= "function" then return a_call_missing end
    return a_call_ok, (method(obj, ...))
end

local function a_safe_call(obj, method_name, ...)
    if obj == nil then return a_call_missing, nil end
    local ok, status, result = pcall(a_dispatch, obj, method_name, ...)
    if not ok then return a_call_error, nil end
    return status, result
end

local function a_is_finite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function a_is_vr()
    return _G.IS_VR == true
end

local function a_texture_available(path)
    if type(path) ~= "string" or path == "" then return false end
    if A._texture_avail_cache[path] ~= nil then
        return A._texture_avail_cache[path]
    end
    local result = true
    if DB ~= nil then
        local ok, res = pcall(function()
            local has = DB.has
            if type(has)~="function" then return false end
            return has(DB,Idstring("texture"),Idstring(path))
        end)
        if not ok then
            result = false
        else
            result = res == true
        end
    end
    A._texture_avail_cache[path] = result
    return result
end

local function same_texture(actual, expected_path)
    return actual:key() == Idstring(expected_path):key()
end

local function a_texture_matches(actual, expected_path)
    if type(expected_path) ~= "string" or expected_path == "" then return false end
    if actual == nil then return false end
    if type(actual) == "string" then return actual == expected_path end
    local ok, matches = pcall(same_texture, actual, expected_path)
    return ok and matches == true
end

-- Keep the hot no-argument readers fixed-arity: scalar getters return one
-- value, while text_rect must preserve all four positions, including nils.
local function a_scalar(prim, key)
    local method = prim[key]
    if type(method) ~= "function" then return false end
    return true, (method(prim))
end

local function a_read_method(prim, method_name)
    if not prim then return false end
    local ok, valid, value = pcall(a_scalar, prim, method_name)
    if not ok or not valid then return false end
    return true, value
end

local function a_rect(prim)
    local method = prim.text_rect
    if type(method) ~= "function" then return false end
    local x, y, w, h = method(prim)
    return true, x, y, w, h
end

local function a_read_text_rect(prim)
    if not prim then return false end
    local ok, valid, x, y, w, h = pcall(a_rect, prim)
    if not ok or not valid then return false end
    return true, x, y, w, h
end

local function a_field(obj, key) return obj[key] end

local function a_shape(prim)
    local read = prim.shape
    if type(read) == "function" then return read(prim) end
    return prim:x(), prim:y(), prim:w(), prim:h()
end

local function a_read_shape(prim)
    local ok, x, y, w, h = pcall(a_shape, prim)
    if ok and a_is_finite(x) and a_is_finite(y) and a_is_finite(w) and a_is_finite(h) then
        return x, y, w, h
    end
end

-- The four channels form one readback. A failed component invalidates it
-- entirely, including when a Diesel color throws while indexing its fields.
local function a_color_values(prim)
    local c = prim:color()
    if type(c) ~= "table" and type(c) ~= "userdata" then return end
    -- The tint can be transparent even when the primitive reports full alpha.
    local alpha = prim:alpha()
    if alpha == 1 and (not a_is_finite(c.a) or math.abs(c.a - 1) > .02) then return end
    return c.r, c.g, c.b, alpha
end

local function a_read_color(prim)
    if not prim or not a_panel_alive(prim) then return nil end
    local ok, r, g, b, a = pcall(a_color_values, prim)
    if not ok or not a_is_finite(r) or not a_is_finite(g) or not a_is_finite(b) or not a_is_finite(a) then return nil end
    return r, g, b, a
end

local function a_resolve_status_texture(endless)
    if endless then
        if a_texture_available(TEX_PADLOCK) then return TEX_PADLOCK end
        if a_texture_available(TEX_ASSAULT) then return TEX_ASSAULT end
        return nil
    else
        if a_texture_available(TEX_ASSAULT) then return TEX_ASSAULT end
        return nil
    end
end

-- Parallel mask slopes are specified at the centre of each cut.
local function a_plate_geometry(x, y, w, h, slant_l, slant_r)
    if not (a_is_finite(x) and a_is_finite(y) and a_is_finite(w) and a_is_finite(h)) then return nil end
    if w <= 0 or h <= 0 then return nil end
    local skew = h * PLATE_SKEW_RATIO
    local l = slant_l and skew or 0
    local r = slant_r and skew or 0
    local x0t, x0b = x + l, x - l
    local x1t, x1b = x + w + r, x + w - r
    local bx = math.min(x0t, x0b)
    local right = math.max(x1t, x1b)
    if not (a_is_finite(bx) and a_is_finite(right) and right > bx) then return nil end
    return {
        x = x, y = y, w = w, h = h, skew = skew,
        bx = bx, by = y, bw = right - bx, bh = h,
        x0t = x0t, x0b = x0b, x1t = x1t, x1b = x1b,
        slant_l = slant_l == true, slant_r = slant_r == true,
    }
end

local function a_plate_kind(pg)
    if pg.slant_l then return pg.slant_r and "band" or "left" end
    if pg.slant_r then return "right" end
end

-- Diesel can multiply the tint by the primitive opacity. Keep the requested
-- alpha in the style descriptor, but apply it only on the primitive.
local function opaque_tint(color)
    if color.a == 1 then return color end
    return Color(1, color.r, color.g, color.b)
end

local function a_new_plate(root, name, layer, pg, color)
    if not root or not pg then return nil end
    local status, child = a_safe_call(root, "child", name)
    if status ~= a_call_ok or child then return nil end
    local rt, kind = kyohud.hud.runtime, a_plate_kind(pg)
    if kind and rt and rt.mark_bitmap then
        local p, mark = rt:mark_bitmap(root, {
            name=name, layer=layer, x=pg.bx, y=pg.by, w=pg.bw, h=pg.bh,
            color=opaque_tint(color), alpha=color.a, visible=false,
        }, kind, pg.skew * 2)
        if p or mark == false then return p, mark end
    end
    -- Keep the nominal gap. Using the mask's bounding box here would
    -- overlap two opaque rectangles at the title/status separator.
    local made, rect = a_safe_call(root, "rect", {
        name=name, layer=layer, x=pg.x, y=pg.y, w=pg.w, h=pg.h,
        color=opaque_tint(color), alpha=color.a, visible=false,
    })
    if made == a_call_ok and rect then return rect, false end
end

local function a_plate_shape(pg, mark)
    if mark then return pg.bx, pg.by, pg.bw, pg.bh end
    return pg.x, pg.y, pg.w, pg.h
end

local function a_apply_plate(p, mark, pg)
    if not p or not a_panel_alive(p) or not pg then return false end
    local x,y,w,h = a_plate_shape(pg, mark)
    local ox, oy, ow, oh = a_read_shape(p)
    if ox == nil or math.abs(ox - x) > 0.001 or math.abs(oy - y) > 0.001
        or math.abs(ow - w) > 0.001 or math.abs(oh - h) > 0.001 then
        a_safe_call(p, "set_shape", x, y, w, h)
    end
    if not mark then return mark == false end
    return mark.p == p and kyohud.hud.runtime:fit_mark(mark, a_plate_kind(pg), w, pg.skew * 2)
end

local function a_plate_ready(p, mark, pg)
    if not mark then return mark == false end
    return mark.p == p and mark.width == pg.bw and mark.slant == pg.skew * 2
        and mark.kind == a_plate_kind(pg) and kyohud.hud.runtime:mark_valid(mark)
end

local function a_color(r, g, b, a)
    if a ~= nil then
        return Color(a, r, g, b)
    end
    return Color(1, r, g, b)
end

local COLOR_TICKER_BG_NORMAL = nil
local COLOR_TICKER_BG_ENDLESS = nil
local COLOR_TICKER_INK_NORMAL = nil
local COLOR_TICKER_INK_ENDLESS = nil
local COLOR_CELL_BG = nil
local COLOR_COUNTER_INK = nil
local COLOR_STAGE_PALETTES = nil
local INK_DARK_R = 19 / 255
local INK_DARK_G = 20 / 255
local INK_DARK_B = 22 / 255
local CELL_R, CELL_G, CELL_B, CELL_A = 16 / 255, 17 / 255, 20 / 255, 237 / 255
local COUNTER_R, COUNTER_G, COUNTER_B = 250 / 255, 250 / 255, 250 / 255

local function a_init_colors()
    if COLOR_TICKER_BG_NORMAL then return end
    COLOR_TICKER_BG_NORMAL  = a_color(1, 220 / 255, 69 / 255)
    COLOR_TICKER_BG_ENDLESS = a_color(1, 117 / 255, 106 / 255)
    COLOR_TICKER_INK_NORMAL = a_color(INK_DARK_R, INK_DARK_G, INK_DARK_B)
    COLOR_TICKER_INK_ENDLESS = a_color(1, 1, 1, 1)
    COLOR_CELL_BG           = a_color(CELL_R, CELL_G, CELL_B, CELL_A)
    COLOR_COUNTER_INK       = a_color(COUNTER_R, COUNTER_G, COUNTER_B)
    COLOR_STAGE_PALETTES = {}
    local function palette(key,r,g,b,white)
        COLOR_STAGE_PALETTES[key] = {
            bg=a_color(r,g,b), r=r,g=g,b=b,
            ink=white and COLOR_TICKER_INK_ENDLESS or COLOR_TICKER_INK_NORMAL,
            ir=white and 1 or INK_DARK_R, ig=white and 1 or INK_DARK_G, ib=white and 1 or INK_DARK_B,
        }
    end
    palette("normal",1,220 / 255,69 / 255,false)
    palette("preparation",1,188 / 255,88 / 255,false)
    palette("sustain",1,159 / 255,78 / 255,false)
    palette("fade",1,235 / 255,150 / 255,false)
    palette("survived",.125,.902,.125,false)
    palette("ended",188 / 255,203 / 255,219 / 255,false)
    palette("endless",1,117 / 255,106 / 255,false)
end

-- Only the two stock finite-wave modes. The HUD relay precedes Skirmish
-- sync, and joining in control can restore GroupAI without a HUD start.
local function wave_values(self, corner)
    if corner._wave_counter and corner._wave_counter ~= 1 then return end
    local state, job = managers.groupai:state(), managers.job
    if not state or state ~= self._source or managers.hud ~= self._manager then return end
    local level = job:current_level_data()
    local mode = level and level.group_ai_state
    if mode ~= "skirmish" and not (mode == "safehouse" and job:current_level_id() == "chill_combat") then return end
    local total = corner._max_waves
    if not is_finite_nonneg(total) or total < 1 or total % 1 ~= 0
        or total ~= job:current_level_wave_count() then return end
    local number
    if not self._state.is_host then
        local hud_number = corner._wave_number
        if not is_finite_nonneg(hud_number) then return end
        if hud_number > 0 then
            number = hud_number
        elseif self._event_manager == self._manager and self._event_has_number then
            number = self._event_number
        elseif mode == "skirmish" then
            local synced = managers.skirmish:current_wave_number()
            if not is_finite_nonneg(synced) then return end
            if synced > 0 then number = synced end
        end
    end
    if not number then number = state:get_assault_number() end
    if not is_finite_nonneg(number) or number > total or number % 1 ~= 0
        or (number == 0 and self._state.active) then return end
    return number, total, mode
end

local function native_text(key, macros)
    local text = managers.localization:to_upper_text(key, macros)
    if type(text) == "string" and text:find("%S") and text ~= key and text ~= key:upper()
        and not text:find("LOC:", 1, true) and not text:find("ERROR:", 1, true) then return text end
end

local function native_palette(color)
    if not color then return end
    local r, g, b = color.r, color.g, color.b
    if not a_is_finite(r) or not a_is_finite(g) or not a_is_finite(b) then return end
    local dark = .299*r + .587*g + .114*b < .50
    local v = dark and 1 or INK_DARK_R
    local vg = dark and 1 or INK_DARK_G
    local vb = dark and 1 or INK_DARK_B
    return {bg=a_color(r,g,b), r=r, g=g, b=b, ir=v, ig=vg, ib=vb,
        ink=dark and COLOR_TICKER_INK_ENDLESS or COLOR_TICKER_INK_NORMAL}
end

local function collect_wave(self, corner)
    if corner:should_display_waves() ~= true then return end
    local number, total, mode = wave_values(self, corner)
    if not number then return end
    local old = self._wave
    if old and old.corner == corner and old.source == self._source and old.number == number
        and old.total == total and old.mode == mode and old.loc == managers.localization then return old end
    local text = native_text("hud_assault_waves", {current = number, max = total})
    local survived = native_text("hud_assault_survived")
    if not text or not survived or not text:find(tostring(number),1,true)
        or not text:find(tostring(total),1,true) then return end
    a_init_colors()
    return {corner=corner, source=self._source, number=number, total=total,
        mode=mode, text=text, survived=survived, loc=managers.localization,
        palette=native_palette(corner._assault_color), ended=native_palette(corner._assault_survived_color)}
end

-- Read the synchronized team value only; neither spawn time nor tweak
-- increments describe the current protection on a joining client.
local function vip_reduction(source)
    if not source or type(source._get_law1_team) ~= "function" then return end
    local team = source:_get_law1_team()
    local amount = team and team.damage_reduction
    if is_finite_nonneg(amount) and amount > 0 and amount <= 1 then
        local percent = math.floor(amount*100+.5)
        if percent > 0 then return percent end
    end
end

-- Phalanx is a HUD mode, not a synonym for hunt. In particular load()
-- can publish the mode before GroupAI has restored the hunt bit.
local function collect_vip(self, corner)
    if corner._assault_mode ~= "phalanx" or not self._state.endless then return end
    local color = corner._vip_assault_color
    if not a_panel_alive(corner._hud_panel) then return end
    local buffs = corner._hud_panel:child("buffs_panel")
    if not a_panel_alive(buffs) then return end
    local active = buffs:visible()
    if type(active) ~= "boolean" then return end
    local percent
    if active then
        local ok, value = pcall(vip_reduction, self._source)
        if ok then percent = value end
    end
    local vip = self._vip
    if not vip or vip.corner ~= corner or vip.source ~= self._source or vip.loc ~= managers.localization
        or vip.color ~= color then
        local text
        if type(managers.localization.to_upper_text) == "function" then text = native_text("hud_assault_vip") end
        vip = {corner=corner, source=self._source, loc=managers.localization, color=color,
            palette=native_palette(color), instruction=text or self:_banner_text("ky_hud_assault_vip"),
            protected=self:_banner_text("ky_hud_assault_protected"),
            reduction=self:_banner_text("ky_hud_assault_reduction")}
    elseif vip.active == active and vip.percent == percent then
        return vip
    end
    vip.active, vip.percent = active, percent
    vip.caption = active and vip.protected or nil
    if percent then vip.caption = vip.reduction .. " " .. percent .. "%" end
    return vip
end

function A:_refresh_variants()
    local ok, corner = pcall(a_field, self._manager, "_hud_assault_corner")
    local previous = self._vip and self._vip.caption
    local wave, vip
    if ok and corner then
        local valid, result = pcall(collect_wave, self, corner)
        if valid then wave = result end
        -- HUDManager:load may have fired between polls, before GroupAI:load.
        -- Reconcile that early mode notification on the first dirty frame.
        if not self._state.endless and self._source and self._native_mode == "phalanx" then
            local read, hunt = a_read_method(self._source, "get_hunt_mode")
            if read and hunt == true then
                self._state.endless = true
                self._event_has_endless = false
                self._data_dirty = true
                self:_update_presenting()
            end
        end
        if self._state.endless then
            a_init_colors()
            valid, result = pcall(collect_vip, self, corner)
            if valid then vip = result end
        end
    end
    if wave ~= self._wave or vip ~= self._vip then
        if vip and not self._vip then self._title_x = 0 end
        self._vip = vip
        self._wave = wave
        self._data_dirty = true
        self:_update_presenting()
    end
    local caption = vip and vip.caption
    return (caption ~= nil) ~= (previous ~= nil), previous ~= caption
end

function A:_target_palette()
    a_init_colors()
    local key = self:_resolve_label_key()
    if self._vip and self._vip.palette then return self._vip.palette end
    if self._state.endless == true then return COLOR_STAGE_PALETTES.endless end
    if key == "ky_hud_assault_after" or key == "ky_hud_assault_lull" then
        if self._wave and (self:_is_lull() or self._after_assault_active) then
            return self._wave.ended or COLOR_STAGE_PALETTES.survived
        end
        return COLOR_STAGE_PALETTES.ended
    elseif key == "ky_hud_assault_preparation" then return COLOR_STAGE_PALETTES.preparation
    elseif key == "ky_hud_assault_sustain" then return COLOR_STAGE_PALETTES.sustain
    elseif key == "ky_hud_assault_fade" then return COLOR_STAGE_PALETTES.fade end
    return self._wave and self._wave.palette or COLOR_STAGE_PALETTES.normal
end

function A:_refresh_render_palette(target)
    local cur = self._color_current
    if not cur then
        cur = { r = target.r, g = target.g, b = target.b }
        self._color_current = cur
        self._color_target = target
        self._color_fade_active = false
        self._color_fade_elapsed = 0
    end
    local rp = self._render_palette
    if not rp then rp = {}; self._render_palette = rp end
    local r, g, b = cur.r, cur.g, cur.b
    rp.r, rp.g, rp.b = r, g, b
    rp.ir, rp.ig, rp.ib = target.ir, target.ig, target.ib
    rp.ink = target.ink
    if rp._cr == nil or math.abs(rp._cr - r) > 1e-6 or math.abs(rp._cg - g) > 1e-6
        or math.abs(rp._cb - b) > 1e-6 then
        rp.bg = a_color(r, g, b)
        rp._cr, rp._cg, rp._cb = r, g, b
    end
    return rp
end

function A:_banner_palette()
    local target = self:_target_palette()
    if not self._render_palette then
        return self:_refresh_render_palette(target)
    end
    return self._render_palette
end

function A:_update_color_fade(dt)
    local target = self:_target_palette()
    local cur = self._color_current
    if not cur then
        self._color_current = { r = target.r, g = target.g, b = target.b }
        self._color_target = target
        self._color_fade_to_r, self._color_fade_to_g, self._color_fade_to_b = target.r, target.g, target.b
        self._color_fade_active = false
        self._color_fade_elapsed = 0
        self:_refresh_render_palette(target)
        return true
    end
    local changed = false
    local tr, tg, tb = target.r, target.g, target.b
    local retarget = self._color_target ~= target
        or self._color_fade_to_r ~= tr or self._color_fade_to_g ~= tg
        or self._color_fade_to_b ~= tb
    if retarget then
        self._color_target = target
        self._color_fade_from_r, self._color_fade_from_g, self._color_fade_from_b = cur.r, cur.g, cur.b
        self._color_fade_to_r, self._color_fade_to_g, self._color_fade_to_b = tr, tg, tb
        self._color_fade_elapsed = 0
        self._color_fade_active = (math.abs(cur.r - tr) > 1e-6
            or math.abs(cur.g - tg) > 1e-6 or math.abs(cur.b - tb) > 1e-6)
        if self._color_fade_active then self._data_dirty = true end
        changed = true
    end
    if self._color_fade_active then
        if a_is_finite(dt) and dt > 0 then
            local elapsed = (self._color_fade_elapsed or 0) + dt
            local t = elapsed / COLOR_FADE_DURATION
            if t >= 1 then
                t = 1
                self._color_fade_active = false
                self._color_fade_elapsed = COLOR_FADE_DURATION
                cur.r, cur.g, cur.b = tr, tg, tb
            else
                self._color_fade_elapsed = elapsed
                local k = t * t * (3 - 2 * t)
                cur.r = self._color_fade_from_r + (tr - self._color_fade_from_r) * k
                cur.g = self._color_fade_from_g + (tg - self._color_fade_from_g) * k
                cur.b = self._color_fade_from_b + (tb - self._color_fade_from_b) * k
            end
            changed = true
        end
    elseif retarget and (math.abs(cur.r - tr) > 1e-6 or math.abs(cur.g - tg) > 1e-6
        or math.abs(cur.b - tb) > 1e-6) then
        cur.r, cur.g, cur.b = tr, tg, tb
        changed = true
    end
    self:_refresh_render_palette(target)
    return changed
end

local function a_get_runtime_root()
    local rt = kyohud.hud.runtime
    if not rt then return nil end
    if not rt._mounted then return nil end
    local root = rt._root_panel
    if not root or not a_panel_alive(root) then return nil end
    return root
end

function A:_get_font()
    local ok_td, td = pcall(function() return tweak_data end)
    if ok_td and td then
        local ok_hud, hud = pcall(function() return td.hud end)
        if ok_hud and hud then
            local ok_font, f = pcall(function() return hud.medium_font_noshadow end)
            if ok_font and type(f) == "string" and f ~= "" then return f end
        end
    end
    return "fonts/font_medium_mf"
end

function A:_compute_layout(parent_w, parent_h)
    if not a_is_finite(parent_w) or not a_is_finite(parent_h) then return nil end
    if parent_w <= 0 or parent_h <= 0 then return nil end
    local layout = kyohud.hud.layout
    if not layout or type(layout.assault_alerts) ~= "function" then return nil end
    local scale = kyohud.settings.hud_scale or 1
    local geom = layout.assault_alerts(parent_w, parent_h, scale)
    if not geom or not geom.valid then return nil end
    local es = geom.es
    local bar_h = geom.ticker and geom.ticker.h or REF_TICKER_H * es
    local root_w = geom.root_w
    local counter_w = REF_COUNTER_W * es
    local counter_gap = REF_COUNTER_GAP * es
    local status_w = REF_PLATE_STATUS_W * es
    local plate_gap = REF_PLATE_GAP * es
    if status_w + plate_gap >= root_w then return nil end
    local title_w = root_w - status_w - plate_gap
    local title_plate = a_plate_geometry(0, 0, title_w, bar_h, false, true)
    local status_x = title_w + plate_gap
    local status_plate = a_plate_geometry(status_x, 0, status_w, bar_h, true, false)
    if not title_plate or not status_plate then return nil end
    local status_pad_l = 9 * es
    local status_pad_r = 7 * es
    geom.title_plate = title_plate
    geom.status_plate = status_plate
    geom.title = { x = 10 * es, y = 0, w = title_w - 22 * es, h = bar_h }
    geom.ticker = {
        x = status_x + status_pad_l,
        y = 0,
        w = status_w - status_pad_l - status_pad_r,
        h = bar_h,
    }
    geom.bg = { x = title_plate.bx, y = title_plate.by, w = title_plate.bw, h = title_plate.bh }
    geom.status_bg = { x = status_plate.bx, y = status_plate.by, w = status_plate.bw, h = status_plate.bh }
    geom.counter_w = counter_w
    geom.counter_gap = counter_gap
    local cy = geom.counter_y or (bar_h + REF_COUNTER_VGAP * es)
    local ch = geom.counter_h or REF_COUNTER_H * es
    local c_x = root_w - counter_w
    local h_x = c_x - counter_gap - counter_w
    local hostages_cell = a_plate_geometry(h_x, cy, counter_w, ch, false, true)
    local converted_cell = a_plate_geometry(c_x, cy, counter_w, ch, true, false)
    if not hostages_cell or not converted_cell then return nil end
    geom.counter_hostages = hostages_cell
    geom.counter_converted = converted_cell
    geom.counter_font = geom.counter_font or REF_COUNTER_FONT * es
    geom.icon_size = geom.icon_size or REF_ICON_SIZE * es
    geom.cell_pad = geom.cell_pad or REF_CELL_PAD * es
    geom.icon_gap = geom.icon_gap or REF_ICON_GAP * es
    geom.cell_gap = geom.cell_gap or REF_CELL_GAP * es
    return geom
end

function A:_resolve_difficulty_text()
    local ok_job, job = pcall(function() return managers.job end)
    local stars_available = false
    local stars = 0
    if ok_job and job then
        local ok_s, s = pcall(function() return job:current_difficulty_stars() end)
        if ok_s and type(s) == "number" and is_finite_nonneg(s) then
            stars = math.floor(s)
            stars_available = true
        end
    end
    local skull
    local ok_loc, loc = pcall(function() return managers.localization end)
    if ok_loc and loc then
        local ok_m, m = pcall(function() return loc:get_default_macro("BTN_SKULL") end)
        if ok_m and type(m) == "string" and m ~= "" then skull = m end
    end
    local diff_text
    if not stars_available then
        diff_text = "--"
    elseif stars == 0 then
        diff_text = ""
    elseif skull then
        diff_text = string.rep(skull, stars)
    else
        diff_text = tostring(stars)
    end
    local ok_cs, cs = pcall(function() return managers.crime_spree end)
    if ok_cs and cs then
        local ok_active, active = pcall(function() return cs:is_active() end)
        if ok_active and active == true then
            local ok_level, level = pcall(function() return cs:server_spree_level() end)
            if ok_level and type(level) == "number" and is_finite_nonneg(level) then
                local cs_level = math.floor(level)
                if diff_text ~= "" then
                    diff_text = diff_text .. " [" .. cs_level .. "]"
                else
                    diff_text = "[" .. cs_level .. "]"
                end
            end
        end
    end
    return diff_text
end

local STATUS_FALLBACKS = {
    ky_hud_assault_lull = "LULL",
    ky_hud_assault_title = "POLICE ASSAULT",
    ky_hud_assault_active_title = "POLICE ASSAULT IN PROGRESS",
    ky_hud_assault_vip = "ELIMINATE THE VIP",
    ky_hud_assault_reduction = "POLICE DAMAGE REDUCTION:",
    ky_hud_assault_protected = "POLICE PROTECTED",
    ky_hud_assault_idle_title = "ASSAULT ENDED",
    ky_hud_assault_endless = "ENDLESS",
    ky_hud_assault_preparation = "PREPARATION",
    ky_hud_assault_build = "BUILD",
    ky_hud_assault_sustain = "SUSTAIN",
    ky_hud_assault_fade = "FADE",
    ky_hud_assault_after = "AFTER ASSAULT",
    ky_hud_assault_status = "ASSAULT",
}

function A:_resolve_label_key()
    if self._state.endless == true then
        return "ky_hud_assault_endless"
    elseif self._wave and not self._state.active and self._state.phase ~= "anticipation"
        and not self._state.client_preparation and not self._after_assault_active then
        return "ky_hud_assault_lull"
    elseif self:_is_lull() and not self._after_assault_active then
        return "ky_hud_assault_lull"
    elseif self._after_assault_active == true then
        return "ky_hud_assault_after"
    elseif self._state.is_host == true then
        local phase = self._state.phase
        if phase == "anticipation" then return "ky_hud_assault_preparation"
        elseif phase == "build" then return "ky_hud_assault_build"
        elseif phase == "sustain" then return "ky_hud_assault_sustain"
        elseif phase == "fade" then return "ky_hud_assault_fade"
        else return "ky_hud_assault_status" end
    elseif self._bai_qualified == true and type(self._bai_bonus_phase) == "string" then
        local bp = self._bai_bonus_phase
        if bp == "anticipation" then return "ky_hud_assault_preparation"
        elseif bp == "build" then return "ky_hud_assault_build"
        elseif bp == "sustain" then return "ky_hud_assault_sustain"
        elseif bp == "fade" then return "ky_hud_assault_fade"
        else return "ky_hud_assault_status" end
    elseif self._state.client_preparation == true then
        return "ky_hud_assault_preparation"
    else
        return "ky_hud_assault_status"
    end
end

function A:_resolve_status_label()
    local key = self:_resolve_label_key()
    local ok_loc, loc = pcall(function() return managers.localization end)
    if ok_loc and loc then
        local ok_t, t = pcall(function() return loc:text(key) end)
        if ok_t and type(t) == "string" and t ~= "" and t ~= key
            and not string.find(t, "LOC:", 1, true) then return t end
    end
    return STATUS_FALLBACKS[key] or "ASSAULT"
end

function A:_resolve_ticker_text()
    local key, difficulty = self:_resolve_display_key()
    if key == "difficulty" then return difficulty or "--", key end
    return self:_banner_text(key), key
end

function A:_resolve_display_key()
    local key = self:_resolve_label_key()
    if key == "ky_hud_assault_after" or key == "ky_hud_assault_lull" then
        return "difficulty", self:_resolve_banner_difficulty()
    end
    local active = self._state.active == true or self._state.endless == true
    if active and key ~= "ky_hud_assault_preparation"
        and (not self._display_reminder or key == "ky_hud_assault_build") then
        local difficulty = self:_resolve_banner_difficulty()
        if difficulty then return "difficulty", difficulty end
    end
    if key == "ky_hud_assault_build" then return "ky_hud_assault_status" end
    return key
end

function A:_update_banner_alternation(dt)
    local old = self._display_reminder == true
    local key = self:_resolve_label_key()
    local active = (self._state.active == true or self._state.endless == true)
        and key ~= "ky_hud_assault_preparation" and key ~= "ky_hud_assault_after"
        and key ~= "ky_hud_assault_lull"
    local source_changed = self._banner_clock_source ~= self._source
        or self._banner_clock_manager ~= self._manager
    if not active or source_changed then self._banner_clock = 0 end
    self._banner_clock_source, self._banner_clock_manager = self._source, self._manager
    if active and a_is_finite(dt) and dt > 0 then
        self._banner_clock = ((self._banner_clock or 0) + dt) % 10
    end
    -- A new qualified phase gets four full presentation seconds. Source
    -- replacement starts a fresh cycle, not an inferred phase event.
    if active and not source_changed and self._banner_phase ~= nil
        and self._banner_phase ~= key
        and (key == "ky_hud_assault_sustain" or key == "ky_hud_assault_fade") then
        self._banner_clock = 6
    end
    self._banner_phase = key
    self._display_reminder = active and (self._banner_clock or 0) >= 6
    if old ~= self._display_reminder then self._data_dirty = true end
end

function A:_resolve_hostages_text()
    local h = self._state.hostages
    if h == nil then
        return "--"
    end
    return tostring(h)
end

function A:_resolve_converted_text()
    local c = self._state.converted
    if c == nil then
        return "--"
    end
    return tostring(c)
end

function A:_ensure_bg_rect()
    if self._bg_rect and a_panel_alive(self._bg_rect) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local layout = self._layout_cache
    local endless = self._state.endless == true
    local pg = layout.title_plate
    if not pg then return end
    local prim, mark = a_new_plate(self._root_panel, BG_RECT_NAME, 0, pg, self:_banner_palette().bg)
    if prim then
        self._bg_rect = prim
        self._bg_mark = mark
        a_apply_plate(prim, self._bg_mark, pg)
        self._cached_bg_key = endless and "endless" or "normal"
    end
end

function A:_ensure_status_bg()
    if self._status_bg and a_panel_alive(self._status_bg) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local pg = self._layout_cache.status_plate
    if not pg then return end
    local prim, mark = a_new_plate(self._root_panel, STATUS_BG_NAME, 0, pg, COLOR_CELL_BG)
    if prim then
        self._status_bg = prim
        self._status_bg_mark = mark
        a_apply_plate(prim, self._status_bg_mark, pg)
    end
end

function A:_ensure_ticker_panel()
    if self._ticker_panel and a_panel_alive(self._ticker_panel) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    local layout = self._layout_cache
    local status, pnl = a_safe_call(self._root_panel, "panel", {
        name = TICKER_PANEL_NAME,
        x = layout.ticker.x, y = layout.ticker.y,
        w = layout.ticker.w, h = layout.ticker.h,
        clipping = true,
        layer = 1,
    })
    if status == a_call_ok and pnl then
        self._ticker_panel = pnl
    end
end

function A:_apply_status_font(text)
    if not self._ticker_a or not a_panel_alive(self._ticker_a) then return end
    local g = self._layout_cache
    if not g then return end
    local maxw = g.ticker and g.ticker.w or 1
    local base = g.ticker_font or REF_FONT_SIZE
    local fs = base
    -- Measure at the requested size, not the previous (possibly fitted) label.
    a_safe_call(self._ticker_a, "set_font_size", base)
    a_safe_call(self._ticker_a, "set_text", text)
    local ok, _, _, w = a_read_text_rect(self._ticker_a)
    local minimum = math.max(7, math.floor(10 * g.es))
    if ok and a_is_finite(w) and w > maxw + 0.01 then
        fs = math.max(minimum, math.floor(base * maxw / w))
        for _ = 1, 3 do
            a_safe_call(self._ticker_a, "set_font_size", fs)
            local ok2, _, _, w2 = a_read_text_rect(self._ticker_a)
            if not ok2 or not a_is_finite(w2) then break end
            if w2 <= maxw + 0.01 or fs <= minimum then break end
            fs = math.max(minimum, fs - 1)
        end
    end
    self._status_font_size = fs
    a_safe_call(self._ticker_a, "set_font_size", fs)
    if self._ticker_b and a_panel_alive(self._ticker_b) then
        a_safe_call(self._ticker_b, "set_font_size", fs)
    end
end

function A:_ensure_ticker_texts()
    if self._ticker_a and a_panel_alive(self._ticker_a)
        and self._ticker_b and a_panel_alive(self._ticker_b) then return end
    if not self._ticker_panel or not a_panel_alive(self._ticker_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local font = self:_get_font()
    local layout = self._layout_cache
    local palette = self:_banner_palette()
    local text_color = a_color(palette.r, palette.g, palette.b)
    local ticker_text = self:_resolve_ticker_text()
    local sa, pa = a_safe_call(self._ticker_panel, "text", {
        name = TICKER_A_NAME,
        text = ticker_text,
        font = font,
        font_size = layout.ticker_font,
        color = text_color,
        x = 0, y = 0,
        w = layout.ticker.w, h = layout.ticker.h,
        align = "center", vertical = "center",
        wrap = false, word_wrap = false,
        layer = 1,
    })
    if sa == a_call_ok and pa then
        self._ticker_a = pa
        self._cached_ticker_text = ticker_text
        self._cached_font = font
        self._cached_font_size = layout.ticker_font
        self._ticker_x_a = 0
        self._ticker_measured_w = 0
        self._ticker_gap = 0
    end
    local sb, pb = a_safe_call(self._ticker_panel, "text", {
        name = TICKER_B_NAME,
        text = ticker_text,
        font = font,
        font_size = layout.ticker_font,
        color = text_color,
        x = 0, y = 0,
        w = layout.ticker.w, h = layout.ticker.h,
        align = "center", vertical = "center",
        wrap = false, word_wrap = false,
        layer = 1,
    })
    if sb == a_call_ok and pb then
        self._ticker_b = pb
        self._ticker_x_b = 0
    end
    if self._ticker_a and self._ticker_b then
        self:_apply_status_font(ticker_text)
    end
end

function A:_ensure_glyph_prim()
    -- R7 V3 removes the owned police badge. Native leaves are still leased by
    -- native_visibility during an eligible assault.
end

function A:_ensure_hostages_prim()
    if self._hostages_prim and a_panel_alive(self._hostages_prim) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local font = self:_get_font()
    local layout = self._layout_cache
    local text = self:_resolve_hostages_text()
    local status, prim = a_safe_call(self._root_panel, "text", {
        name = HOSTAGES_NAME,
        text = text,
        font = font,
        font_size = layout.counter_font,
        color = COLOR_COUNTER_INK,
        x = 0, y = layout.counter_y,
        w = 1, h = layout.counter_h,
        align = "left", vertical = "center",
        wrap = false, word_wrap = false,
        layer = 2,
    })
    if status == a_call_ok and prim then
        self._hostages_prim = prim
        self._cached_hostages_text = text
        self._hostages_measured_w = self:_measure_text_w(prim)
    end
end

function A:_ensure_converted_prim()
    if self._converted_prim and a_panel_alive(self._converted_prim) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local font = self:_get_font()
    local layout = self._layout_cache
    local text = self:_resolve_converted_text()
    local status, prim = a_safe_call(self._root_panel, "text", {
        name = CONVERTED_NAME,
        text = text,
        font = font,
        font_size = layout.counter_font,
        color = COLOR_COUNTER_INK,
        x = 0, y = layout.counter_y,
        w = 1, h = layout.counter_h,
        align = "left", vertical = "center",
        wrap = false, word_wrap = false,
        layer = 2,
    })
    if status == a_call_ok and prim then
        self._converted_prim = prim
        self._cached_converted_text = text
        self._converted_measured_w = self:_measure_text_w(prim)
    end
end

function A:_measure_text_w(prim)
    if not prim or not a_panel_alive(prim) then return 0 end
    local ok, mx, my, mw, mh = a_read_text_rect(prim)
    if ok and a_is_finite(mw) and mw > 0 then return mw end
    return 0
end

function A:_cell_width(text_w)
    local layout = self._layout_cache
    if not layout then return 0 end
    local pad = (layout.cell_pad or REF_CELL_PAD) * 2
    local icon = layout.icon_size or REF_ICON_SIZE
    local gap = layout.icon_gap or REF_ICON_GAP
    return text_w + pad + icon + gap
end

local function fit_cell(p, x, y, w, h)
    local ox, oy, ow, oh = a_read_shape(p)
    if not ox or math.abs(ox-x)>.001 or math.abs(oy-y)>.001 or math.abs(ow-w)>.001 or math.abs(oh-h)>.001 then
        a_safe_call(p, "set_shape", x, y, w, h)
    end
end

local function wave_cell(self, right)
    local wave, root, g = self._wave, self._root_panel, self._layout_cache
    if not wave then
        if a_panel_alive(self._wave_text) then self._wave_text:set_visible(false) end
        if a_panel_alive(self._wave_bg) then self._wave_bg:set_visible(false) end
        if a_panel_alive(self._wave_icon) then self._wave_icon:set_visible(false) end
        return
    end
    if not a_texture_available(TEX_WAVE) then return end
    a_init_colors()
    if not a_panel_alive(self._wave_text) then
        self._wave_text = root:text({name="kyohud_wave_number", font=self:_get_font(),
            text=wave.text, font_size=g.counter_font, color=COLOR_COUNTER_INK, layer=2,
            align="left", vertical="center", wrap=false, word_wrap=false})
    end
    if not a_panel_alive(self._wave_bg) then
        local init_pg = a_plate_geometry(0, g.counter_y, g.counter_w or REF_COUNTER_W,
            g.counter_h, false, true)
        if not init_pg then return end
        local bgp, mark = a_new_plate(root, "kyohud_wave_bg", 1, init_pg, COLOR_CELL_BG)
        if bgp then
            self._wave_bg = bgp
            self._wave_bg_mark = mark
        end
    end
    if not a_panel_alive(self._wave_icon) then
        self._wave_icon = root:bitmap({name="kyohud_wave_icon", layer=2, texture=TEX_WAVE,
            texture_rect={192,64,64,64}, color=COLOR_TICKER_INK_ENDLESS})
    end
    local text, icon, bg = self._wave_text, self._wave_icon, self._wave_bg
    if not a_panel_alive(text) or not a_panel_alive(icon) or not a_panel_alive(bg) then return end
    if text:text() ~= wave.text then text:set_text(wave.text) end
    if text:font_size() ~= g.counter_font then text:set_font_size(g.counter_font) end
    if not a_texture_matches(icon:texture_name(), TEX_WAVE) then icon:set_image(TEX_WAVE,192,64,64,64) end
    local tw = self:_measure_text_w(text)
    local w = self:_cell_width(tw)
    local x, y, h = right - (g.counter_gap or REF_COUNTER_GAP) - w, g.counter_y, g.counter_h
    local pg = a_plate_geometry(x, y, w, h, false, true)
    if not pg then return end
    a_apply_plate(bg, self._wave_bg_mark, pg)
    local pad = g.cell_pad or REF_CELL_PAD
    local isz = g.icon_size or REF_ICON_SIZE
    local igap = g.icon_gap or REF_ICON_GAP
    fit_cell(icon, x + pad, y + math.floor((h - isz) / 2), isz, isz)
    fit_cell(text, x + pad + isz + igap, y, tw, h)
    return true
end

function A:_position_counters()
    if not self._layout_cache then return end
    local layout = self._layout_cache
    local h_tw = self._hostages_measured_w or 0
    local c_tw = self._converted_measured_w or 0
    local cy = layout.counter_y
    local ch = layout.counter_h
    local pad = layout.cell_pad or REF_CELL_PAD
    local isz = layout.icon_size or REF_ICON_SIZE
    local igap = layout.icon_gap or REF_ICON_GAP
    local hp = layout.counter_hostages
    local cp = layout.counter_converted
    if not hp or not cp then return end
    local c_x, h_x = cp.x, hp.x

    if self._wave or self._wave_text or self._wave_icon or self._wave_bg then
        local ok, ready = pcall(wave_cell, self, h_x)
        self._wave_ready = ok and ready == true
    end

    if self._converted_bg and a_panel_alive(self._converted_bg) then
        a_apply_plate(self._converted_bg, self._converted_bg_mark, cp)
    end
    if self._hostages_bg and a_panel_alive(self._hostages_bg) then
        a_apply_plate(self._hostages_bg, self._hostages_bg_mark, hp)
    end

    local text_y = cy
    local text_h = ch

    if self._converted_prim and a_panel_alive(self._converted_prim) then
        local tx = c_x + pad + isz + igap
        fit_cell(self._converted_prim, tx, text_y, c_tw, text_h)
    end
    if self._hostages_prim and a_panel_alive(self._hostages_prim) then
        local tx = h_x + pad + isz + igap
        fit_cell(self._hostages_prim, tx, text_y, h_tw, text_h)
    end

    local icon_y = cy + math.floor((ch - isz) / 2)
    if icon_y < cy then icon_y = cy end

    if self._converted_icon and a_panel_alive(self._converted_icon) then
        fit_cell(self._converted_icon, c_x + pad, icon_y, isz, isz)
    end
    if self._hostages_icon and a_panel_alive(self._hostages_icon) then
        fit_cell(self._hostages_icon, h_x + pad, icon_y, isz, isz)
    end
end

function A:_ensure_hostages_bg()
    if self._hostages_bg and a_panel_alive(self._hostages_bg) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local pg = self._layout_cache.counter_hostages
    if not pg then return end
    local prim, mark = a_new_plate(self._root_panel, HOSTAGES_BG_NAME, 1, pg, COLOR_CELL_BG)
    if prim then
        self._hostages_bg = prim
        self._hostages_bg_mark = mark
        a_apply_plate(prim, self._hostages_bg_mark, pg)
    end
end

function A:_ensure_converted_bg()
    if self._converted_bg and a_panel_alive(self._converted_bg) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    a_init_colors()
    local pg = self._layout_cache.counter_converted
    if not pg then return end
    local prim, mark = a_new_plate(self._root_panel, CONVERTED_BG_NAME, 1, pg, COLOR_CELL_BG)
    if prim then
        self._converted_bg = prim
        self._converted_bg_mark = mark
        a_apply_plate(prim, self._converted_bg_mark, pg)
    end
end

function A:_ensure_hostages_icon()
    if self._hostages_icon and a_panel_alive(self._hostages_icon) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    if not a_texture_available(TEX_HOSTAGE) then return end
    local layout = self._layout_cache
    local isz = layout.icon_size or REF_ICON_SIZE
    local status, prim = a_safe_call(self._root_panel, "bitmap", {
        name = HOSTAGES_ICON_NAME,
        texture = TEX_HOSTAGE,
        x = 0, y = layout.counter_y,
        w = isz, h = isz,
        layer = 2,
    })
    if status == a_call_ok and prim then
        self._hostages_icon = prim
    end
end

function A:_ensure_converted_icon()
    if self._converted_icon and a_panel_alive(self._converted_icon) then return end
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._layout_cache then return end
    if not a_texture_available(TEX_CONVERTED) then return end
    local layout = self._layout_cache
    local isz = layout.icon_size or REF_ICON_SIZE
    local status, prim = a_safe_call(self._root_panel, "bitmap", {
        name = CONVERTED_ICON_NAME,
        texture = TEX_CONVERTED,
        texture_rect = TEX_CONVERTED_RECT,
        x = 0, y = layout.counter_y,
        w = isz, h = isz,
        layer = 2,
    })
    if status == a_call_ok and prim then
        self._converted_icon = prim
    end
end

function A:_ensure_primitives(sync_pending)
    self:_quality_mark_full()
    self:_ensure_bg_rect()
    self:_ensure_status_bg()
    self:_ensure_ticker_panel()
    self:_ensure_ticker_texts()
    self:_ensure_hostages_prim()
    self:_ensure_converted_prim()
    self:_ensure_hostages_bg()
    self:_ensure_converted_bg()
    self:_ensure_hostages_icon()
    self:_ensure_converted_icon()
    -- Poll/settings immediately sync the data. Publish both regions once,
    -- after the new text is known; mount still needs the initial layout.
    if not sync_pending then
        self:_sync_primitives()
    end
end

function A:_sync_bg_rect()
    if not self._layout_cache then return end
    a_init_colors()
    local endless = self._state.endless == true
    local key = endless and "endless" or "normal"
    local palette = self:_banner_palette()
    local layout = self._layout_cache
    if self._bg_rect and a_panel_alive(self._bg_rect) and layout.title_plate then
        a_apply_plate(self._bg_rect, self._bg_mark, layout.title_plate)
        local r, g, b, alpha = a_read_color(self._bg_rect)
        local exp_r, exp_g, exp_b = palette.r, palette.g, palette.b
        if r and (math.abs(r - exp_r) > 0.01 or math.abs(g - exp_g) > 0.01
            or math.abs(b - exp_b) > 0.01 or math.abs(alpha - 1) > 0.02) then
            a_safe_call(self._bg_rect, "set_color", palette.bg)
        end
        local ok_v, vis = pcall(function() return self._bg_rect:visible() end)
        if ok_v and vis ~= true then a_safe_call(self._bg_rect, "set_visible", true) end
    end
    if self._status_bg and a_panel_alive(self._status_bg) and layout.status_plate then
        a_apply_plate(self._status_bg, self._status_bg_mark, layout.status_plate)
        local r, g, b, alpha = a_read_color(self._status_bg)
        if r and (math.abs(r - CELL_R) > 0.01 or math.abs(g - CELL_G) > 0.01
            or math.abs(b - CELL_B) > 0.01 or math.abs(alpha - CELL_A) > 0.02) then
            a_safe_call(self._status_bg, "set_color", opaque_tint(COLOR_CELL_BG))
            a_safe_call(self._status_bg, "set_alpha", CELL_A)
        end
        local ok_v, vis = pcall(function() return self._status_bg:visible() end)
        if ok_v and vis ~= true then a_safe_call(self._status_bg, "set_visible", true) end
    end
    self._cached_bg_key = key
end

function A:_sync_ticker_text()
    if not self._ticker_a or not a_panel_alive(self._ticker_a) then return end
    if not self._ticker_b or not a_panel_alive(self._ticker_b) then return end
    if not self._layout_cache then return end
    local g = self._layout_cache
    local new_text, new_key = self:_resolve_ticker_text()
    self._ticker_x_a = 0
    -- Keep the second copy outside the clipped lane, also during crossfades.
    self._ticker_x_b = g.ticker.w + 1
    local old_key = self._cached_label_key
    local label_key_changed = PHASE_LABEL_KEYS[new_key] and PHASE_LABEL_KEYS[old_key] and new_key ~= old_key
    local snap_text, snap_x_a, snap_x_b, snap_w, snap_r, snap_g, snap_b, snap_fs
    if label_key_changed then
        if self._transition_active then
            if self._ticker_a and a_panel_alive(self._ticker_a) then
                a_safe_call(self._ticker_a, "set_alpha", 1.0)
            end
            if self._ticker_b and a_panel_alive(self._ticker_b) then
                a_safe_call(self._ticker_b, "set_alpha", 1.0)
            end
            if self._outgoing_ticker_a and a_panel_alive(self._outgoing_ticker_a) then
                a_safe_call(self._outgoing_ticker_a, "set_visible", false)
            end
            if self._outgoing_ticker_b and a_panel_alive(self._outgoing_ticker_b) then
                a_safe_call(self._outgoing_ticker_b, "set_visible", false)
            end
            self._transition_active = false
            self._transition_elapsed = 0
            self._transition_old_text = nil
            self._transition_old_color_r = nil
            self._transition_old_color_g = nil
            self._transition_old_color_b = nil
            self._transition_old_font_size = nil
        end
        snap_text = self._cached_ticker_text
        snap_x_a = 0
        snap_x_b = self._ticker_x_b
        snap_w = g.ticker.w
        snap_fs = self._status_font_size or g.ticker_font
        local palette = self:_banner_palette()
        local r, gr, b = palette.r, palette.g, palette.b
        local pr, pg, pb = a_read_color(self._ticker_a)
        if pr then r, gr, b = pr, pg, pb end
        snap_r, snap_g, snap_b = r, gr, b
    end
    local needs_fit = false
    if new_text ~= self._cached_ticker_text then
        a_safe_call(self._ticker_a, "set_text", new_text)
        a_safe_call(self._ticker_b, "set_text", new_text)
        local ok_ra, ra = pcall(function() return self._ticker_a:text() end)
        local ok_rb, rb = pcall(function() return self._ticker_b:text() end)
        if ok_ra and ra == new_text and ok_rb and rb == new_text then
            self._cached_ticker_text = new_text
        end
        needs_fit = true
    else
        local ok_a, actual_a = pcall(function() return self._ticker_a:text() end)
        if ok_a and type(actual_a) == "string" and actual_a ~= new_text then
            a_safe_call(self._ticker_a, "set_text", new_text)
            needs_fit = true
        end
        local ok_b, actual_b = pcall(function() return self._ticker_b:text() end)
        if ok_b and type(actual_b) == "string" and actual_b ~= new_text then
            a_safe_call(self._ticker_b, "set_text", new_text)
            needs_fit = true
        end
    end
    if needs_fit then
        self:_apply_status_font(new_text)
    end
    local fs = self._status_font_size or g.ticker_font
    local ok_fa, fa = pcall(function() return self._ticker_a:font_size() end)
    if ok_fa and fa ~= fs then a_safe_call(self._ticker_a, "set_font_size", fs) end
    local ok_fb, fb = pcall(function() return self._ticker_b:font_size() end)
    if ok_fb and fb ~= fs then a_safe_call(self._ticker_b, "set_font_size", fs) end
    fit_cell(self._ticker_a, 0, 0, g.ticker.w, g.ticker.h)
    fit_cell(self._ticker_b, self._ticker_x_b, 0, g.ticker.w, g.ticker.h)
    if new_key == "ky_hud_assault_preparation" then
        -- Preparation is a persistent announcement, not a periodic reminder.
        -- Do not leave its sole on-screen label transparent at entry.
        if self._transition_active then self:_settle_transition() end
        a_safe_call(self._ticker_a, "set_alpha", 1.0)
        a_safe_call(self._ticker_b, "set_alpha", 1.0)
    elseif label_key_changed and snap_text and snap_text ~= new_text then
        self:_start_label_transition(snap_text, snap_x_a, snap_x_b, snap_w,
            snap_r, snap_g, snap_b, snap_fs)
    end
    self._cached_label_key = new_key
end

function A:_hide_outgoing()
    if self._outgoing_ticker_a and a_panel_alive(self._outgoing_ticker_a) then
        a_safe_call(self._outgoing_ticker_a, "set_visible", false)
    end
    if self._outgoing_ticker_b and a_panel_alive(self._outgoing_ticker_b) then
        a_safe_call(self._outgoing_ticker_b, "set_visible", false)
    end
    self._transition_active = false
    self._transition_elapsed = 0
end

function A:_cancel_transition()
    if self._outgoing_ticker_a and a_panel_alive(self._outgoing_ticker_a) then
        a_safe_call(self._outgoing_ticker_a, "set_visible", false)
        if self._ticker_panel and a_panel_alive(self._ticker_panel) then
            a_safe_call(self._ticker_panel, "remove", self._outgoing_ticker_a)
        end
    end
    if self._outgoing_ticker_b and a_panel_alive(self._outgoing_ticker_b) then
        a_safe_call(self._outgoing_ticker_b, "set_visible", false)
        if self._ticker_panel and a_panel_alive(self._ticker_panel) then
            a_safe_call(self._ticker_panel, "remove", self._outgoing_ticker_b)
        end
    end
    self._outgoing_ticker_a = nil
    self._outgoing_ticker_b = nil
    self._transition_active = false
    self._transition_elapsed = 0
    self._transition_old_text = nil
    self._transition_old_x_a = nil
    self._transition_old_x_b = nil
    self._transition_old_w = nil
    self._transition_old_color_r = nil
    self._transition_old_color_g = nil
    self._transition_old_color_b = nil
end

function A:_settle_transition()
    if self._ticker_a and a_panel_alive(self._ticker_a) then
        a_safe_call(self._ticker_a, "set_alpha", 1.0)
    end
    if self._ticker_b and a_panel_alive(self._ticker_b) then
        a_safe_call(self._ticker_b, "set_alpha", 1.0)
    end
    if self._outgoing_ticker_a and a_panel_alive(self._outgoing_ticker_a) then
        a_safe_call(self._outgoing_ticker_a, "set_visible", false)
    end
    if self._outgoing_ticker_b and a_panel_alive(self._outgoing_ticker_b) then
        a_safe_call(self._outgoing_ticker_b, "set_visible", false)
    end
    self._transition_active = false
    self._transition_elapsed = 0
    self._transition_old_text = nil
    self._transition_old_x_a = nil
    self._transition_old_x_b = nil
    self._transition_old_w = nil
    self._transition_old_color_r = nil
    self._transition_old_color_g = nil
    self._transition_old_color_b = nil
    self:_sync_title()
end

function A:_start_label_transition(old_text, old_x_a, old_x_b, old_w, old_r, old_g, old_b, old_fs)
    if not self._ticker_panel or not a_panel_alive(self._ticker_panel) then return end
    if not self._layout_cache then return end
    if not old_text or old_text == "" then return end
    a_init_colors()
    local font = self:_get_font()
    local layout = self._layout_cache
    local ticker_h = layout.ticker.h
    local old_color = Color(1, old_r or 1, old_g or 1, old_b or 1)
    local ow = old_w and old_w > 0 and old_w or layout.ticker.w
    local old_x_a_val = old_x_a or 0
    local old_x_b_val = old_x_b or old_x_a_val
    local old_font_size = old_fs or self._status_font_size or layout.ticker_font
    if self._outgoing_ticker_a and a_panel_alive(self._outgoing_ticker_a) then
        a_safe_call(self._outgoing_ticker_a, "set_text", old_text)
        a_safe_call(self._outgoing_ticker_a, "set_font_size", old_font_size)
        a_safe_call(self._outgoing_ticker_a, "set_color", old_color)
        a_safe_call(self._outgoing_ticker_a, "set_alpha", 1.0)
        a_safe_call(self._outgoing_ticker_a, "set_shape", old_x_a_val, 0, ow, ticker_h)
        a_safe_call(self._outgoing_ticker_a, "set_layer", 1)
        a_safe_call(self._outgoing_ticker_a, "set_visible", true)
    else
        local sa, pa = a_safe_call(self._ticker_panel, "text", {
            name = "kyohud_assault_outgoing_a",
            text = old_text,
            font = font,
            font_size = old_font_size,
            color = old_color,
            x = old_x_a_val, y = 0,
            w = ow, h = ticker_h,
            align = "center", vertical = "center",
            wrap = false, word_wrap = false,
            layer = 1,
        })
        if sa == a_call_ok and pa then
            self._outgoing_ticker_a = pa
        end
    end
    if self._outgoing_ticker_b and a_panel_alive(self._outgoing_ticker_b) then
        a_safe_call(self._outgoing_ticker_b, "set_text", old_text)
        a_safe_call(self._outgoing_ticker_b, "set_font_size", old_font_size)
        a_safe_call(self._outgoing_ticker_b, "set_color", old_color)
        a_safe_call(self._outgoing_ticker_b, "set_alpha", 1.0)
        a_safe_call(self._outgoing_ticker_b, "set_shape", old_x_b_val, 0, ow, ticker_h)
        a_safe_call(self._outgoing_ticker_b, "set_layer", 1)
        a_safe_call(self._outgoing_ticker_b, "set_visible", true)
    else
        local sb, pb = a_safe_call(self._ticker_panel, "text", {
            name = "kyohud_assault_outgoing_b",
            text = old_text,
            font = font,
            font_size = old_font_size,
            color = old_color,
            x = old_x_b_val, y = 0,
            w = ow, h = ticker_h,
            align = "center", vertical = "center",
            wrap = false, word_wrap = false,
            layer = 1,
        })
        if sb == a_call_ok and pb then
            self._outgoing_ticker_b = pb
        end
    end
    self._transition_old_text = old_text
    self._transition_old_x_a = old_x_a_val
    self._transition_old_x_b = old_x_b_val
    self._transition_old_w = ow
    self._transition_old_color_r = old_r or 1
    self._transition_old_color_g = old_g or 1
    self._transition_old_color_b = old_b or 1
    self._transition_old_font_size = old_font_size
    self._transition_active = true
    self._transition_elapsed = 0
    if self._ticker_a and a_panel_alive(self._ticker_a) then
        a_safe_call(self._ticker_a, "set_alpha", 0)
    end
    if self._ticker_b and a_panel_alive(self._ticker_b) then
        a_safe_call(self._ticker_b, "set_alpha", 0)
    end
end

function A:_update_transition(dt)
    if not self._transition_active then return end
    if not a_is_finite(dt) or dt <= 0 then return end
    self._transition_elapsed = (self._transition_elapsed or 0) + dt
    local dur = self._transition_duration or TRANSITION_DURATION
    local progress = self._transition_elapsed / dur
    if progress >= 1.0 then
        self:_settle_transition()
        return
    end
    if self._ticker_a and a_panel_alive(self._ticker_a) then
        a_safe_call(self._ticker_a, "set_alpha", progress)
    end
    if self._ticker_b and a_panel_alive(self._ticker_b) then
        a_safe_call(self._ticker_b, "set_alpha", progress)
    end
    if self._outgoing_ticker_a and a_panel_alive(self._outgoing_ticker_a) then
        a_safe_call(self._outgoing_ticker_a, "set_alpha", 1.0 - progress)
    end
    if self._outgoing_ticker_b and a_panel_alive(self._outgoing_ticker_b) then
        a_safe_call(self._outgoing_ticker_b, "set_alpha", 1.0 - progress)
    end
end

function A:_sync_glyph_texture()
    -- No owned status glyph in R7 V3.
end

function A:_sync_hostages_text()
    if not self._hostages_prim or not a_panel_alive(self._hostages_prim) then return end
    local new_text = self:_resolve_hostages_text()
    local changed = false
    if new_text ~= self._cached_hostages_text then
        a_safe_call(self._hostages_prim, "set_text", new_text)
        local ok_r, r = pcall(function() return self._hostages_prim:text() end)
        if ok_r and r == new_text then
            self._cached_hostages_text = new_text
        end
        changed = true
    else
        local ok_a, actual = pcall(function() return self._hostages_prim:text() end)
        if ok_a and type(actual) == "string" and actual ~= new_text then
            a_safe_call(self._hostages_prim, "set_text", new_text)
            changed = true
        end
    end
    if changed then
        self._hostages_measured_w = self:_measure_text_w(self._hostages_prim)
    end
end

function A:_sync_converted_text()
    if not self._converted_prim or not a_panel_alive(self._converted_prim) then return end
    local new_text = self:_resolve_converted_text()
    local changed = false
    if new_text ~= self._cached_converted_text then
        a_safe_call(self._converted_prim, "set_text", new_text)
        local ok_r, r = pcall(function() return self._converted_prim:text() end)
        if ok_r and r == new_text then
            self._cached_converted_text = new_text
        end
        changed = true
    else
        local ok_a, actual = pcall(function() return self._converted_prim:text() end)
        if ok_a and type(actual) == "string" and actual ~= new_text then
            a_safe_call(self._converted_prim, "set_text", new_text)
            changed = true
        end
    end
    if changed then
        self._converted_measured_w = self:_measure_text_w(self._converted_prim)
    end
end

function A:_sync_text_colors()
    a_init_colors()
    local endless = self._state.endless == true
    local key = endless and "endless" or "normal"
    local palette = self:_banner_palette()
    local exp_tr, exp_tg, exp_tb = palette.r, palette.g, palette.b
    local ticker_color = palette.bg
    local exp_ta = 1
    local in_transition = self._transition_active == true
    local pr, pg, pb, pa = a_read_color(self._ticker_a)
    if in_transition then
        if pr and (math.abs(pr - exp_tr) > 0.01 or math.abs(pg - exp_tg) > 0.01
            or math.abs(pb - exp_tb) > 0.01) then
            -- A zero-alpha tint survives set_alpha(1) at the end of the fade.
            a_safe_call(self._ticker_a, "set_color", ticker_color)
            a_safe_call(self._ticker_a, "set_alpha", pa)
        end
        pr, pg, pb, pa = a_read_color(self._ticker_b)
        if pr and (math.abs(pr - exp_tr) > 0.01 or math.abs(pg - exp_tg) > 0.01
            or math.abs(pb - exp_tb) > 0.01) then
            a_safe_call(self._ticker_b, "set_color", ticker_color)
            a_safe_call(self._ticker_b, "set_alpha", pa)
        end
    else
        if pr and (math.abs(pr - exp_tr) > 0.01 or math.abs(pg - exp_tg) > 0.01
            or math.abs(pb - exp_tb) > 0.01 or math.abs(pa - exp_ta) > 0.02) then
            a_safe_call(self._ticker_a, "set_color", ticker_color)
        end
        pr, pg, pb, pa = a_read_color(self._ticker_b)
        if pr and (math.abs(pr - exp_tr) > 0.01 or math.abs(pg - exp_tg) > 0.01
            or math.abs(pb - exp_tb) > 0.01 or math.abs(pa - exp_ta) > 0.02) then
            a_safe_call(self._ticker_b, "set_color", ticker_color)
        end
    end
    local exp_cr, exp_cg, exp_cb = COUNTER_R, COUNTER_G, COUNTER_B
    pr, pg, pb, pa = a_read_color(self._converted_prim)
    if pr and (math.abs(pr - exp_cr) > 0.01 or math.abs(pg - exp_cg) > 0.01
        or math.abs(pb - exp_cb) > 0.01 or math.abs(pa - 1) > 0.02) then
        a_safe_call(self._converted_prim, "set_color", COLOR_COUNTER_INK)
    end
    pr, pg, pb, pa = a_read_color(self._hostages_prim)
    if pr and (math.abs(pr - exp_cr) > 0.01 or math.abs(pg - exp_cg) > 0.01
        or math.abs(pb - exp_cb) > 0.01 or math.abs(pa - 1) > 0.02) then
        a_safe_call(self._hostages_prim, "set_color", COLOR_COUNTER_INK)
    end
    self._cached_text_color_key = key
end

function A:_sync_palette_surface()
    if not self._layout_cache then return end
    a_init_colors()
    local palette = self:_banner_palette()
    if self._bg_rect and a_panel_alive(self._bg_rect) then
        local r, g, b, alpha = a_read_color(self._bg_rect)
        if not r or math.abs(r - palette.r) > 0.01 or math.abs(g - palette.g) > 0.01
            or math.abs(b - palette.b) > 0.01 or math.abs(alpha - 1) > 0.02 then
            a_safe_call(self._bg_rect, "set_color", palette.bg)
        end
    end
    self:_sync_text_colors()
end

function A:_sync_primitives()
    self:_quality_mark_full()
    self:_sync_bg_rect()
    self:_sync_ticker_text()
    self:_sync_title()
    self:_sync_hostages_text()
    self:_sync_converted_text()
    self:_sync_text_colors()
    self:_position_counters()
    self:_sync_icon_states()
end

-- One protected reader, not one capturing closure per leaf and sync.
local function same_style(p, color, layer)
    local r,g,b,alpha = a_color_values(p)
    return a_is_finite(r) and a_is_finite(g) and a_is_finite(b) and a_is_finite(alpha)
        and math.abs(r-color.r)<.001 and math.abs(g-color.g)<.001
        and math.abs(b-color.b)<.001 and math.abs(alpha-color.a)<.001
        and p:layer()==layer and p:visible()==true
end

local function restore_style(p, color, layer)
    if not a_panel_alive(p) then return end
    local ok, same = pcall(same_style, p, color, layer)
    if not ok or not same then
        a_safe_call(p,"set_color",opaque_tint(color))
        a_safe_call(p,"set_alpha",color.a)
        a_safe_call(p,"set_layer",layer)
        a_safe_call(p,"set_visible",true)
    end
end

function A:_sync_icon_states()
    a_init_colors()
    restore_style(self._hostages_bg,COLOR_CELL_BG,1)
    restore_style(self._converted_bg,COLOR_CELL_BG,1)
    restore_style(self._hostages_icon,COLOR_TICKER_INK_ENDLESS,2)
    restore_style(self._converted_icon,COLOR_TICKER_INK_ENDLESS,2)
    if self._wave then
        restore_style(self._wave_text,COLOR_COUNTER_INK,2)
        restore_style(self._wave_bg,COLOR_CELL_BG,1)
        restore_style(self._wave_icon,COLOR_TICKER_INK_ENDLESS,2)
    end
    if self._hostages_icon and a_panel_alive(self._hostages_icon) then
        local ok_v, v = a_read_method(self._hostages_icon, "visible")
        if ok_v and v ~= true then
            a_safe_call(self._hostages_icon, "set_visible", true)
        end
        local ok_tex, tex = a_read_method(self._hostages_icon, "texture_name")
        if ok_tex and not a_texture_matches(tex, TEX_HOSTAGE) then
            a_safe_call(self._hostages_icon, "set_image", TEX_HOSTAGE)
        end
    end
    if self._converted_icon and a_panel_alive(self._converted_icon) then
        local ok_v, v = a_read_method(self._converted_icon, "visible")
        if ok_v and v ~= true then
            a_safe_call(self._converted_icon, "set_visible", true)
        end
        local ok_tex, tex = a_read_method(self._converted_icon, "texture_name")
        if ok_tex and not a_texture_matches(tex, TEX_CONVERTED) then
            a_safe_call(self._converted_icon, "set_image", TEX_CONVERTED)
        end
        -- Native Bitmap has no texture_rect getter. Reapply the atlas crop at
        -- the existing bounded poll instead of certifying a fictional readback.
        a_safe_call(self._converted_icon,"set_texture_rect",TEX_CONVERTED_RECT[1],
            TEX_CONVERTED_RECT[2],TEX_CONVERTED_RECT[3],TEX_CONVERTED_RECT[4])
    end
    if self._hostages_bg and a_panel_alive(self._hostages_bg) then
        local ok_v, v = a_read_method(self._hostages_bg, "visible")
        if ok_v and v ~= true then
            a_safe_call(self._hostages_bg, "set_visible", true)
        end
    end
    if self._converted_bg and a_panel_alive(self._converted_bg) then
        local ok_v, v = a_read_method(self._converted_bg, "visible")
        if ok_v and v ~= true then
            a_safe_call(self._converted_bg, "set_visible", true)
        end
    end
end

function A:_update_ticker(dt)
    -- Historical ticker fields now own the fixed state/crossfade pair.
    -- Only the separate main-title pair scrolls.
    self:_update_title(dt)
end

function A:_refresh_counters()
    local ok_state, state = pcall(function() return managers.groupai:state() end)
    if not ok_state or not state then
        self:snapshot(self._manager)
        return
    end
    local source_changed = (state ~= self._source)
    if source_changed then
        if self._bai_bonus_phase ~= nil then
            self._bai_bonus_phase = nil
            self._data_dirty = true
        end
        self:snapshot(self._manager)
        return
    end
    local same_source_event = (self._event_manager == self._manager)
    local ok_active_r, active_r = pcall(function() return state:get_assault_mode() end)
    if ok_active_r then
        if not (same_source_event and self._event_has_active) then
            self._state.active = active_r == true
        end
    end
    local ok_hunt, hunt = pcall(function() return state:get_hunt_mode() end)
    if ok_hunt then
        -- A HUD load may have preceded the GroupAI load. Its sampled bit
        -- cannot pin hunt after a drop-in or after a later mission event.
        self._state.endless = hunt == true
        self._event_has_endless = false
    end
    local is_server = false
    local net_decided = false
    local ok_net, net_srv = pcall(function() return Network:is_server() end)
    if ok_net then
        is_server = (net_srv == true)
        net_decided = true
    end
    if not net_decided then
        local ok_s, s = pcall(function() return state._is_server end)
        if ok_s and s == true then is_server = true end
    end
    self._state.is_host = is_server
    self._state.phase = _collect_phase(state, is_server)
    self:_update_presenting()
    local ok_h, hc = pcall(function() return state:hostage_count() end)
    if same_source_event and self._event_has_hostages then
        self._state.hostages = self._event_hostages
    elseif ok_h and is_finite_nonneg(hc) then
        self._state.hostages = hc
    else
        self._state.hostages = nil
    end
    local ok_reg, registry = pcall(function() return state:all_converted_enemies() end)
    if ok_reg and type(registry) == "table" then
        local count = 0
        local all_ok = true
        for _, unit in pairs(registry) do
            local ok_alive, is_alive = pcall(function() return alive(unit) end)
            if not ok_alive or type(is_alive) ~= "boolean" then all_ok = false; break end
            if is_alive then
                local ok_cd, cd = pcall(function() return unit:character_damage() end)
                if not ok_cd or (type(cd) ~= "table" and type(cd) ~= "userdata") then all_ok = false; break end
                local ok_dead, is_dead = pcall(function() return cd:dead() end)
                if not ok_dead or (is_dead ~= nil and is_dead ~= false and is_dead ~= true) then all_ok = false; break end
                if is_dead ~= true then count = count + 1 end
            end
        end
        if all_ok then
            self._state.converted = count
        else
            self._state.converted = nil
        end
    else
        self._state.converted = nil
    end
end

function A:_update_layout()
    self:_quality_mark_full()
    if not self._root_panel or not a_panel_alive(self._root_panel) then return end
    if not self._parent_panel or not a_panel_alive(self._parent_panel) then return end
    local pw_s, pw = a_safe_call(self._parent_panel, "w")
    local ph_s, ph = a_safe_call(self._parent_panel, "h")
    if pw_s ~= a_call_ok or ph_s ~= a_call_ok then return end
    if not a_is_finite(pw) or not a_is_finite(ph) then return end
    if pw <= 0 or ph <= 0 then return end
    local new_layout = self:_compute_layout(pw, ph)
    if not new_layout then
        self._layout_cache = nil
        return
    end
    local old = self._layout_cache
    local changed = not old or
        old.root_x ~= new_layout.root_x or
        old.root_y ~= new_layout.root_y or
        old.root_w ~= new_layout.root_w or
        old.root_h ~= new_layout.root_h or
        old.ticker_font ~= new_layout.ticker_font or
        old.counter_font ~= new_layout.counter_font or
        old.ticker.w ~= new_layout.ticker.w or
        old.counter_w ~= new_layout.counter_w or
        old.icon_size ~= new_layout.icon_size
    if not changed then
        self:_repair_layout_shapes(old)
        return
    end
    -- Outgoing label geometry is a snapshot of the previous scale. The phase
    -- clock and the independent color interpolation continue across a resize.
    if self._transition_active then self:_settle_transition() end
    self._layout_cache = new_layout
    a_safe_call(self._root_panel, "set_shape", new_layout.root_x, new_layout.root_y, new_layout.root_w, new_layout.root_h)
    if self._bg_rect and a_panel_alive(self._bg_rect) then
        a_apply_plate(self._bg_rect, self._bg_mark, new_layout.title_plate)
    end
    if self._status_bg and a_panel_alive(self._status_bg) then
        a_apply_plate(self._status_bg, self._status_bg_mark, new_layout.status_plate)
    end
    if self._ticker_panel and a_panel_alive(self._ticker_panel) then
        a_safe_call(self._ticker_panel, "set_shape", new_layout.ticker.x, new_layout.ticker.y, new_layout.ticker.w, new_layout.ticker.h)
    end
    if self._title_panel and a_panel_alive(self._title_panel) then
        a_safe_call(self._title_panel, "set_shape", new_layout.title.x, new_layout.title.y, new_layout.title.w, new_layout.title.h)
    end
    if self._hostages_prim and a_panel_alive(self._hostages_prim) then
        a_safe_call(self._hostages_prim, "set_font_size", new_layout.counter_font)
        self._hostages_measured_w = self:_measure_text_w(self._hostages_prim)
    end
    if self._converted_prim and a_panel_alive(self._converted_prim) then
        a_safe_call(self._converted_prim, "set_font_size", new_layout.counter_font)
        self._converted_measured_w = self:_measure_text_w(self._converted_prim)
    end
    if self._ticker_a and a_panel_alive(self._ticker_a) then
        self:_apply_status_font(self._cached_ticker_text or self:_resolve_ticker_text())
    elseif self._ticker_b and a_panel_alive(self._ticker_b) then
        a_safe_call(self._ticker_b, "set_font_size", new_layout.ticker_font)
    end
    self._ticker_gap = 0
    self._ticker_measured_w = 0
    self:_position_counters()
    self:_repair_layout_shapes(new_layout)
end

function A:_repair_layout_shapes(layout)
    if not layout then return end
    local function repair(p, x, y, w, h)
        if not p or not a_panel_alive(p) then return end
        local ok, same = pcall(function()
            return p:x() == x and p:y() == y and p:w() == w and p:h() == h
        end)
        if not ok or not same then a_safe_call(p, "set_shape", x, y, w, h) end
    end
    repair(self._root_panel, layout.root_x, layout.root_y, layout.root_w, layout.root_h)
    if self._bg_rect and a_panel_alive(self._bg_rect) and layout.title_plate then
        a_apply_plate(self._bg_rect, self._bg_mark, layout.title_plate)
    end
    if self._status_bg and a_panel_alive(self._status_bg) and layout.status_plate then
        a_apply_plate(self._status_bg, self._status_bg_mark, layout.status_plate)
    end
    if self._ticker_panel and a_panel_alive(self._ticker_panel) then
        local s_x, tx = a_safe_call(self._ticker_panel, "x")
        local s_y, ty = a_safe_call(self._ticker_panel, "y")
        local s_w, tw = a_safe_call(self._ticker_panel, "w")
        local s_h, th = a_safe_call(self._ticker_panel, "h")
        if s_x == a_call_ok and s_y == a_call_ok and s_w == a_call_ok and s_h == a_call_ok
            and a_is_finite(tx) and a_is_finite(ty) and a_is_finite(tw) and a_is_finite(th) then
            if math.abs(tx - layout.ticker.x) > 0.5 or math.abs(ty - layout.ticker.y) > 0.5
                or math.abs(tw - layout.ticker.w) > 0.5 or math.abs(th - layout.ticker.h) > 0.5 then
                a_safe_call(self._ticker_panel, "set_shape", layout.ticker.x, layout.ticker.y, layout.ticker.w, layout.ticker.h)
            end
        end
    end
    if self._title_panel and a_panel_alive(self._title_panel) then
        repair(self._title_panel, layout.title.x, layout.title.y, layout.title.w, layout.title.h)
    end
    repair(self._ticker_a, 0, 0, layout.ticker.w, layout.ticker.h)
    repair(self._ticker_b, layout.ticker.w + 1, 0, layout.ticker.w, layout.ticker.h)
end

function A:_verify_render()
    if not self._layout_cache then
        self._render_verified = false
        return false
    end
    local geom = self._layout_cache
    local title_ok, title_prim, title_x, title_y, title_w, title_h = self:_verify_title()
    if not title_ok then
        self._render_verified = false
        return false
    end
    if not a_is_finite(geom.root_w) or not a_is_finite(geom.root_h) then
        self._render_verified = false
        return false
    end
    if not a_is_finite(geom.ticker_font) or not a_is_finite(geom.counter_font) then
        self._render_verified = false
        return false
    end
    if geom.root_w <= 0 or geom.root_h <= 0 or geom.ticker_font <= 0 or geom.counter_font <= 0 then
        self._render_verified = false
        return false
    end
    if not self._root_panel or not a_panel_alive(self._root_panel) then
        self._render_verified = false
        return false
    end
    local ok_parent, owned_parent = a_read_method(self._root_panel, "parent")
    if not ok_parent or owned_parent ~= self._parent_panel then
        self._render_verified = false
        return false
    end
    if not self._bg_rect or not a_panel_alive(self._bg_rect) then
        self._render_verified = false
        return false
    end
    if not self._status_bg or not a_panel_alive(self._status_bg) then
        self._render_verified = false
        return false
    end
    if not self._ticker_panel or not a_panel_alive(self._ticker_panel) then
        self._render_verified = false
        return false
    end
    if not self._ticker_a or not a_panel_alive(self._ticker_a) then
        self._render_verified = false
        return false
    end
    if not self._ticker_b or not a_panel_alive(self._ticker_b) then
        self._render_verified = false
        return false
    end
    if not self._hostages_prim or not a_panel_alive(self._hostages_prim) then
        self._render_verified = false
        return false
    end
    if not self._converted_prim or not a_panel_alive(self._converted_prim) then
        self._render_verified = false
        return false
    end
    if not self._hostages_bg or not a_panel_alive(self._hostages_bg) then
        self._render_verified = false
        return false
    end
    if not self._converted_bg or not a_panel_alive(self._converted_bg) then
        self._render_verified = false
        return false
    end
    if not self._hostages_icon or not a_panel_alive(self._hostages_icon) then
        self._render_verified = false
        return false
    end
    if not self._converted_icon or not a_panel_alive(self._converted_icon) then
        self._render_verified = false
        return false
    end
    local tol = 0.5
    local ox, oy, ow, oh = a_read_shape(self._root_panel)
    if ox == nil then
        self._render_verified = false
        return false
    end
    if math.abs(ox - geom.root_x) > tol or math.abs(oy - geom.root_y) > tol
        or math.abs(ow - geom.root_w) > tol or math.abs(oh - geom.root_h) > tol then
        self._render_verified = false
        return false
    end
    local ok_vis, vis = a_read_method(self._root_panel, "visible")
    local ok_alpha, alpha = a_read_method(self._root_panel, "alpha")
    if not ok_vis or vis ~= true or not ok_alpha or alpha ~= (self._mission_alpha or 1) then
        self._render_verified = false
        return false
    end
    a_init_colors()
    local palette = self:_banner_palette()
    local function check_plate(prim, mark, pg, exp_r, exp_g, exp_b, exp_a, layer)
        if not prim or not a_panel_alive(prim) then
            self._render_verified = false
            return false
        end
        local px, py, pw, ph = a_read_shape(prim)
        if px == nil then
            self._render_verified = false
            return false
        end
        local x,y,w,h = a_plate_shape(pg, mark)
        if not a_plate_ready(prim, mark, pg) or math.abs(px - x) > tol or math.abs(py - y) > tol
            or math.abs(pw - w) > tol or math.abs(ph - h) > tol then
            self._render_verified = false
            return false
        end
        local ok_v, v = a_read_method(prim, "visible")
        if not ok_v or v ~= true then
            self._render_verified = false
            return false
        end
        local r, g, b, a = a_read_color(prim)
        if not r then
            self._render_verified = false
            return false
        end
        if math.abs(r - exp_r) > 0.01 or math.abs(g - exp_g) > 0.01
            or math.abs(b - exp_b) > 0.01 or math.abs(a - exp_a) > 0.02 then
            self._render_verified = false
            return false
        end
        local ok_l, l = a_read_method(prim, "layer")
        if not ok_l or not a_is_finite(l) or math.abs(l - layer) > 0.001 then
            self._render_verified = false
            return false
        end
        return true
    end
    if not check_plate(self._bg_rect, self._bg_mark, geom.title_plate, palette.r, palette.g, palette.b, 1, 0) then
        return false
    end
    if not check_plate(self._status_bg, self._status_bg_mark, geom.status_plate, CELL_R, CELL_G, CELL_B, CELL_A, 0) then
        return false
    end
    local tp_x, tp_y, tp_w, tp_h = a_read_shape(self._ticker_panel)
    if tp_x == nil then
        self._render_verified = false
        return false
    end
    if math.abs(tp_x - geom.ticker.x) > tol or math.abs(tp_y - geom.ticker.y) > tol
        or math.abs(tp_w - geom.ticker.w) > tol or math.abs(tp_h - geom.ticker.h) > tol then
        self._render_verified = false
        return false
    end
    local ok_tv, tv = a_read_method(self._ticker_panel, "visible")
    if not ok_tv or tv ~= true then
        self._render_verified = false
        return false
    end
    local ok_tp, tp_parent = a_read_method(self._ticker_panel, "parent")
    if not ok_tp or tp_parent ~= self._root_panel then
        self._render_verified = false
        return false
    end
    local desired_ticker = self._cached_ticker_text
    if type(desired_ticker) ~= "string" or desired_ticker == "" then
        self._render_verified = false
        return false
    end
    local function check_text(prim, desired, expected_fs, skip_x, skip_y, region_y, region_h, max_w)
        local ok_v, v = a_read_method(prim, "visible")
        if not ok_v or v ~= true then
            self._render_verified = false
            return false
        end
        local ok_t, t = a_read_method(prim, "text")
        if not ok_t or type(t) ~= "string" then
            self._render_verified = false
            return false
        end
        if t ~= desired then
            self._render_verified = false
            return false
        end
        local ok_fs, fs = a_read_method(prim, "font_size")
        if not ok_fs or not a_is_finite(fs) or fs <= 0 then
            self._render_verified = false
            return false
        end
        if math.abs(fs - expected_fs) > 0.5 then
            self._render_verified = false
            return false
        end
        local px, py, pw, ph = a_read_shape(prim)
        if px == nil then
            self._render_verified = false
            return false
        end
        local expected_x = prim == self._ticker_b and geom.ticker.w + 1 or 0
        if not skip_x and math.abs(px - expected_x) > tol then
            self._render_verified = false
            return false
        end
        if not skip_y and region_y then
            if math.abs(py - region_y) > tol then
                self._render_verified = false
                return false
            end
        end
        if region_h and math.abs(ph - region_h) > tol then
            self._render_verified = false
            return false
        end
        local mr_x, mr_y, mw, mh
        if prim == title_prim and title_ok then
            mr_x, mr_y, mw, mh = title_x, title_y, title_w, title_h
        else
            local ok_mr, rx, ry, rw, rh = a_read_text_rect(prim)
            if not ok_mr then
                self._render_verified = false
                return false
            end
            mr_x, mr_y, mw, mh = rx, ry, rw, rh
        end
        if not a_is_finite(mw) or not a_is_finite(mh) then
            self._render_verified = false
            return false
        end
        if mw <= 0 or mh <= 0 then
            self._render_verified = false
            return false
        end
        if mh > ph + tol then
            self._render_verified = false
            return false
        end
        if max_w and mw > max_w + tol then
            self._render_verified = false
            return false
        end
        return true, px, pw, mw
    end
    local status_fs = self._status_font_size or geom.ticker_font
    local ok_a, tax, taw, ta_mw = check_text(self._ticker_a, desired_ticker, status_fs,
        false, false, 0, geom.ticker.h, geom.ticker.w)
    if not ok_a then return false end
    if math.abs(taw - geom.ticker.w) > tol then
        self._render_verified = false
        return false
    end
    local ok_b, tbx, tbw, tb_mw = check_text(self._ticker_b, desired_ticker, status_fs,
        false, false, 0, geom.ticker.h, geom.ticker.w)
    if not ok_b then return false end
    if math.abs(tbw - geom.ticker.w) > tol then
        self._render_verified = false
        return false
    end
    local ok_pa, pa_parent = a_read_method(self._ticker_a, "parent")
    if not ok_pa or pa_parent ~= self._ticker_panel then
        self._render_verified = false
        return false
    end
    local ok_pb, pb_parent = a_read_method(self._ticker_b, "parent")
    if not ok_pb or pb_parent ~= self._ticker_panel then
        self._render_verified = false
        return false
    end
    local desired_hostages = self._cached_hostages_text
    if type(desired_hostages) ~= "string" or desired_hostages == "" then
        self._render_verified = false
        return false
    end
    local desired_converted = self._cached_converted_text
    if type(desired_converted) ~= "string" or desired_converted == "" then
        self._render_verified = false
        return false
    end
    local hp, cp = self._hostages_prim, self._converted_prim
    local hx0 = geom.counter_hostages.x
    local cx0 = geom.counter_converted.x
    local pad = geom.cell_pad or REF_CELL_PAD
    local isz = geom.icon_size or REF_ICON_SIZE
    local igap = geom.icon_gap or REF_ICON_GAP
    local inset = pad + isz + igap
    local counter_max_w = (geom.counter_w or REF_COUNTER_W) - inset
    local ok_h, hx, hw, h_tw = check_text(hp, desired_hostages, geom.counter_font, true, false,
        geom.counter_y, geom.counter_h, counter_max_w)
    if not ok_h then return false end
    local ok_c, cx, cw, c_tw = check_text(cp, desired_converted, geom.counter_font, true, false,
        geom.counter_y, geom.counter_h, counter_max_w)
    if not ok_c then return false end
    local function check_color_rgba(prim, exp_r, exp_g, exp_b, exp_a)
        if not prim or not a_panel_alive(prim) then
            self._render_verified = false
            return false
        end
        local r, g, b, a = a_read_color(prim)
        if not r then
            self._render_verified = false
            return false
        end
        if math.abs(r - exp_r) > 0.01 then
            self._render_verified = false
            return false
        end
        if math.abs(g - exp_g) > 0.01 then
            self._render_verified = false
            return false
        end
        if math.abs(b - exp_b) > 0.01 then
            self._render_verified = false
            return false
        end
        if math.abs(a - exp_a) > 0.02 then
            self._render_verified = false
            return false
        end
        return true
    end
    local exp_ticker_r, exp_ticker_g, exp_ticker_b = palette.r, palette.g, palette.b
    local exp_ticker_a = 1
    local exp_outgoing_a = 0
    if self._transition_active then
        local dur = self._transition_duration or TRANSITION_DURATION
        local p = (self._transition_elapsed or 0) / dur
        if p < 0 then p = 0 end
        if p > 1 then p = 1 end
        exp_ticker_a = p
        exp_outgoing_a = 1.0 - p
    end
    if not check_color_rgba(self._ticker_a, exp_ticker_r, exp_ticker_g, exp_ticker_b, exp_ticker_a) then
        return false
    end
    if not check_color_rgba(self._ticker_b, exp_ticker_r, exp_ticker_g, exp_ticker_b, exp_ticker_a) then
        return false
    end
    if self._transition_active then
        if not self._outgoing_ticker_a or not a_panel_alive(self._outgoing_ticker_a) then
            self._render_verified = false
            return false
        end
        if not self._outgoing_ticker_b or not a_panel_alive(self._outgoing_ticker_b) then
            self._render_verified = false
            return false
        end
        local snap = self._transition_old_text
        if type(snap) ~= "string" or snap == "" then
            self._render_verified = false
            return false
        end
        local out_r = self._transition_old_color_r or exp_ticker_r
        local out_g = self._transition_old_color_g or exp_ticker_g
        local out_b = self._transition_old_color_b or exp_ticker_b
        local out_w = self._transition_old_w or geom.ticker.w
        if out_w <= 0 then out_w = geom.ticker.w end
        local out_ticker_h = geom.ticker.h
        local out_fs = self._transition_old_font_size or status_fs
        local function check_outgoing(prim, exp_x)
            if not prim or not a_panel_alive(prim) then
                self._render_verified = false
                return false
            end
            local ok_v, v = a_read_method(prim, "visible")
            if not ok_v or v ~= true then
                self._render_verified = false
                return false
            end
            local ok_t, t = a_read_method(prim, "text")
            if not ok_t or type(t) ~= "string" or t ~= snap then
                self._render_verified = false
                return false
            end
            local ok_fs, fs = a_read_method(prim, "font_size")
            if not ok_fs or not a_is_finite(fs) or fs <= 0 then
                self._render_verified = false
                return false
            end
            if math.abs(fs - out_fs) > 0.5 then
                self._render_verified = false
                return false
            end
            local x, y, w, h = a_read_shape(prim)
            if x == nil then
                self._render_verified = false
                return false
            end
            if math.abs(y - 0) > tol then
                self._render_verified = false
                return false
            end
            if math.abs(w - out_w) > 1.5 then
                self._render_verified = false
                return false
            end
            if math.abs(h - out_ticker_h) > tol then
                self._render_verified = false
                return false
            end
            local ok_l, l = a_read_method(prim, "layer")
            if not ok_l or not a_is_finite(l) or math.abs(l - 1) > 0.001 then
                self._render_verified = false
                return false
            end
            local ok_p, p = a_read_method(prim, "parent")
            if not ok_p or p ~= self._ticker_panel then
                self._render_verified = false
                return false
            end
            if math.abs(x - exp_x) > 1.5 then
                self._render_verified = false
                return false
            end
            local ok_al, al = a_read_method(prim, "alpha")
            if not ok_al or not a_is_finite(al) or math.abs(al - exp_outgoing_a) > 0.05 then
                self._render_verified = false
                return false
            end
            local ok_mr, mr_x, mr_y, mw, mh = a_read_text_rect(prim)
            if not ok_mr or not a_is_finite(mw) or not a_is_finite(mh)
                or mw <= 0 or mh <= 0 or mw > out_w + tol then
                self._render_verified = false
                return false
            end
            local r, g, b, a = a_read_color(prim)
            if not r or math.abs(r - out_r) > 0.01 or math.abs(g - out_g) > 0.01
                or math.abs(b - out_b) > 0.01 or math.abs(a - exp_outgoing_a) > 0.02 then
                self._render_verified = false
                return false
            end
            return true
        end
        if not check_outgoing(self._outgoing_ticker_a, self._transition_old_x_a or 0) then
            return false
        end
        if not check_outgoing(self._outgoing_ticker_b, self._transition_old_x_b or 0) then
            return false
        end
    end
    if not check_plate(self._hostages_bg, self._hostages_bg_mark, geom.counter_hostages, CELL_R, CELL_G, CELL_B, CELL_A, 1) then
        return false
    end
    if not check_plate(self._converted_bg, self._converted_bg_mark, geom.counter_converted, CELL_R, CELL_G, CELL_B, CELL_A, 1) then
        return false
    end
    if not check_color_rgba(self._hostages_prim, COUNTER_R, COUNTER_G, COUNTER_B, 1) then
        return false
    end
    if not check_color_rgba(self._converted_prim, COUNTER_R, COUNTER_G, COUNTER_B, 1) then
        return false
    end
    if not check_color_rgba(self._hostages_icon, 1, 1, 1, 1) then
        return false
    end
    if not check_color_rgba(self._converted_icon, 1, 1, 1, 1) then
        return false
    end
    if hp ~= self._hostages_prim or cp ~= self._converted_prim or not a_panel_alive(hp) or not a_panel_alive(cp) then
        self._render_verified = false
        return false
    end
    local h_ok, h_parent = a_read_method(hp, "parent")
    if not h_ok or h_parent ~= self._root_panel or math.abs(hx - (hx0 + inset)) > tol
        or math.abs(hw - h_tw) > tol then
        self._render_verified = false
        return false
    end
    local c_ok, c_parent = a_read_method(cp, "parent")
    if not c_ok or c_parent ~= self._root_panel or math.abs(cx - (cx0 + inset)) > tol
        or math.abs(cw - c_tw) > tol then
        self._render_verified = false
        return false
    end
    local hi_x, hi_y, hi_w, hi_h = a_read_shape(self._hostages_icon)
    if hi_x == nil then
        self._render_verified = false
        return false
    end
    local ci_x, ci_y, ci_w, ci_h = a_read_shape(self._converted_icon)
    if ci_x == nil then
        self._render_verified = false
        return false
    end
    local expected_counter_y = geom.counter_y
    local expected_cell_h = geom.counter_h
    local expected_icon_y = expected_counter_y + math.floor((expected_cell_h - isz) / 2)
    if expected_icon_y < expected_counter_y then expected_icon_y = expected_counter_y end
    if math.abs(hi_x - (hx0 + pad)) > tol or math.abs(hi_y - expected_icon_y) > tol
        or math.abs(hi_w - isz) > tol or math.abs(hi_h - isz) > tol then
        self._render_verified = false
        return false
    end
    if math.abs(ci_x - (cx0 + pad)) > tol or math.abs(ci_y - expected_icon_y) > tol
        or math.abs(ci_w - isz) > tol or math.abs(ci_h - isz) > tol then
        self._render_verified = false
        return false
    end
    local ok_hi_v, hi_v = a_read_method(self._hostages_icon, "visible")
    local ok_ci_v, ci_v = a_read_method(self._converted_icon, "visible")
    if not ok_hi_v or hi_v ~= true or not ok_ci_v or ci_v ~= true then
        self._render_verified = false
        return false
    end
    local ok_hi_tex, hi_tex = a_read_method(self._hostages_icon, "texture_name")
    if not ok_hi_tex or hi_tex == nil or not a_texture_matches(hi_tex, TEX_HOSTAGE) then
        self._render_verified = false
        return false
    end
    local ok_ci_tex, ci_tex = a_read_method(self._converted_icon, "texture_name")
    if not ok_ci_tex or ci_tex == nil or not a_texture_matches(ci_tex, TEX_CONVERTED) then
        self._render_verified = false
        return false
    end
    local function check_layer(prim, expected)
        if not prim or not a_panel_alive(prim) then
            self._render_verified = false
            return false
        end
        local ok_l, l = a_read_method(prim, "layer")
        if not ok_l or not a_is_finite(l) or math.abs(l - expected) > 0.001 then
            self._render_verified = false
            return false
        end
        return true
    end
    if not check_layer(self._ticker_panel, 1) then return false end
    if not check_layer(self._ticker_a, 1) then return false end
    if not check_layer(self._ticker_b, 1) then return false end
    if not check_layer(self._hostages_prim, 2) then return false end
    if not check_layer(self._converted_prim, 2) then return false end
    if not check_layer(self._hostages_icon, 2) then return false end
    if not check_layer(self._converted_icon, 2) then return false end
    self._render_verified = true
    return true
end
function A:_quality_mark_full()
    self._force_full = true
end

function A:_quality_reset()
    self._force_full = true
    self._last_full_time = nil
    self._last_verify_time = nil
    self._prov_root = nil
    self._prov_parent = nil
    self._prov_manager = nil
    self._prov_layout = nil
    self._prov_source = nil
end

function A:_quality_identity_changed()
    return self._prov_root ~= self._root_panel
        or self._prov_parent ~= self._parent_panel
        or self._prov_manager ~= self._manager
        or self._prov_layout ~= self._layout_cache
        or self._prov_source ~= self._source
end

function A:_quality_store_identity()
    self._prov_root = self._root_panel
    self._prov_parent = self._parent_panel
    self._prov_manager = self._manager
    self._prov_layout = self._layout_cache
    self._prov_source = self._source
end

function A:_verify_light_root(geom)
    if not geom then return false end
    if not a_is_finite(geom.root_w) or not a_is_finite(geom.root_h)
        or geom.root_w <= 0 or geom.root_h <= 0 then
        return false
    end
    if not self._root_panel or not a_panel_alive(self._root_panel) then
        return false
    end
    local ps, parent = a_read_method(self._root_panel, "parent")
    if not ps or parent ~= self._parent_panel then return false end
    local vs, vis = a_read_method(self._root_panel, "visible")
    if not vs or vis ~= true then return false end
    local as, alpha = a_read_method(self._root_panel, "alpha")
    if not as or alpha ~= (self._mission_alpha or 1) then
        return false
    end
    local ax, ay, aw, ah = a_read_shape(self._root_panel)
    if ax == nil then return false end
    if math.abs(ax - geom.root_x) > 0.5 or math.abs(ay - geom.root_y) > 0.5
        or math.abs(aw - geom.root_w) > 0.5 or math.abs(ah - geom.root_h) > 0.5 then
        return false
    end
    return true
end

function A:_verify_light_ticker_panel(geom)
    if not geom or not geom.ticker then return false end
    if not self._ticker_panel or not a_panel_alive(self._ticker_panel) then
        return false
    end
    local ps, parent = a_read_method(self._ticker_panel, "parent")
    if not ps or parent ~= self._root_panel then return false end
    local vs, vis = a_read_method(self._ticker_panel, "visible")
    if not vs or vis ~= true then return false end
    local as, alpha = a_read_method(self._ticker_panel, "alpha")
    if not as or not a_is_finite(alpha) or alpha <= 0 then return false end
    local ax, ay, aw, ah = a_read_shape(self._ticker_panel)
    if ax == nil then return false end
    if math.abs(ax - geom.ticker.x) > 0.5 or math.abs(ay - geom.ticker.y) > 0.5
        or math.abs(aw - geom.ticker.w) > 0.5 or math.abs(ah - geom.ticker.h) > 0.5 then
        return false
    end
    return true
end

function A:_verify_light_text(prim, desired, expected_fs, expected_h, expected_w,
    expected_layer, exp_r, exp_g, exp_b, exp_a, measured, mw, mh)
    if not prim or not a_panel_alive(prim) then return false end
    local ps, parent = a_read_method(prim, "parent")
    if not ps or parent ~= self._ticker_panel then return false end
    local vs, vis = a_read_method(prim, "visible")
    if not vs or vis ~= true then return false end
    local ts, text = a_read_method(prim, "text")
    if not ts or type(text) ~= "string" or text ~= desired then return false end
    local fs_status, fs = a_read_method(prim, "font_size")
    if not fs_status or not a_is_finite(fs) or math.abs(fs - expected_fs) > 0.5 then
        return false
    end
    local ls, layer = a_read_method(prim, "layer")
    if not ls or layer ~= expected_layer then return false end
    local ax, ay, aw, ah = a_read_shape(prim)
    if ax == nil then return false end
    local expected_x = prim == self._ticker_b and expected_w + 1 or 0
    if math.abs(ax - expected_x) > 0.5 or math.abs(ay) > 0.5 or math.abs(aw - expected_w) > 0.5
        or math.abs(ah - expected_h) > 0.5 then
        return false
    end
    -- As in the full verifier, only reuse the measurement of this exact
    -- primitive from the current title check, never from a previous frame.
    if prim ~= measured then
        local ok, x, y, w, h = a_read_text_rect(prim)
        if not ok then return false end
        mw, mh = w, h
    end
    if not a_is_finite(mw) or not a_is_finite(mh) or mw <= 0 or mh <= 0
        or mh > expected_h + 0.5 or mw > expected_w + 0.5 then
        return false
    end
    local r, g, b, a = a_read_color(prim)
    if not r or math.abs(r - exp_r) > 0.01 or math.abs(g - exp_g) > 0.01
        or math.abs(b - exp_b) > 0.01 or math.abs(a - exp_a) > 0.02 then
        return false
    end
    return true, ax, aw
end

function A:_verify_light_ticker(geom, measured, mw, mh)
    if not geom then return false end
    local desired = self._cached_ticker_text
    if type(desired) ~= "string" or desired == "" then return false end
    local palette = self:_banner_palette()
    local exp_alpha = 1
    if self._transition_active then
        local dur = self._transition_duration or TRANSITION_DURATION
        local p = (self._transition_elapsed or 0) / dur
        if p < 0 then p = 0 end
        if p > 1 then p = 1 end
        exp_alpha = p
    end
    local fs = self._status_font_size or geom.ticker_font
    local pa, pb = self._ticker_a, self._ticker_b
    local ok_a, tax, taw = self:_verify_light_text(pa, desired, fs,
        geom.ticker.h, geom.ticker.w, 1, palette.r, palette.g, palette.b,
        exp_alpha, measured, mw, mh)
    if not ok_a then return false end
    local ok_b, tbx, tbw = self:_verify_light_text(pb, desired, fs,
        geom.ticker.h, geom.ticker.w, 1, palette.r, palette.g, palette.b, exp_alpha)
    if not ok_b or pa ~= self._ticker_a or pb ~= self._ticker_b then return false end
    if not a_is_finite(tax) or not a_is_finite(taw)
        or not a_is_finite(tbx) or not a_is_finite(tbw) then
        return false
    end
    if math.abs(taw - geom.ticker.w) > 0.5 or math.abs(tbw - geom.ticker.w) > 0.5 then
        return false
    end
    return true
end

function A:_verify_light_outgoing(prim, expected_x, exp_alpha, out_w, geom)
    if not prim or not a_panel_alive(prim) then return false end
    local snap = self._transition_old_text
    if type(snap) ~= "string" or snap == "" then return false end
    local palette = self:_banner_palette()
    local out_r = self._transition_old_color_r or palette.r
    local out_g = self._transition_old_color_g or palette.g
    local out_b = self._transition_old_color_b or palette.b
    local out_fs = self._transition_old_font_size or self._status_font_size or geom.ticker_font
    local vs, vis = a_read_method(prim, "visible")
    if not vs or vis ~= true then return false end
    local ts, text = a_read_method(prim, "text")
    if not ts or type(text) ~= "string" or text ~= snap then return false end
    local fs_status, fs = a_read_method(prim, "font_size")
    if not fs_status or not a_is_finite(fs) or fs <= 0
        or math.abs(fs - out_fs) > 0.5 then return false end
    local x, y, w, h = a_read_shape(prim)
    if x == nil or math.abs(x - expected_x) > 1.5 or math.abs(y) > 0.5
        or math.abs(w - out_w) > 1.5 or math.abs(h - geom.ticker.h) > 0.5 then return false end
    local ls, layer = a_read_method(prim, "layer")
    if not ls or not a_is_finite(layer) or math.abs(layer - 1) > 0.001 then return false end
    local ps, parent = a_read_method(prim, "parent")
    if not ps or parent ~= self._ticker_panel then return false end
    local as, alpha = a_read_method(prim, "alpha")
    if not as or not a_is_finite(alpha) or math.abs(alpha - exp_alpha) > 0.05 then return false end
    local mr_ok, mx, my, mw, mh = a_read_text_rect(prim)
    if not mr_ok or not a_is_finite(mw) or not a_is_finite(mh)
        or mw <= 0 or mh <= 0 or mw > out_w + 0.5 then return false end
    local r, g, b, a = a_read_color(prim)
    if not r or math.abs(r - out_r) > 0.01 or math.abs(g - out_g) > 0.01
        or math.abs(b - out_b) > 0.01 or math.abs(a - exp_alpha) > 0.02 then
        return false
    end
    return true
end

function A:_verify_render_light()
    local geom = self._layout_cache
    if not geom then return false end
    if not self:_verify_light_root(geom) then return false end
    if not self:_verify_light_ticker_panel(geom) then return false end
    local ok, measured, x, y, w, h = self:_verify_title()
    if not ok or not self:_verify_light_ticker(geom, measured, w, h) then return false end
    if self._transition_active then
        local dur = self._transition_duration or TRANSITION_DURATION
        local p = (self._transition_elapsed or 0) / dur
        if p < 0 then p = 0 end
        if p > 1 then p = 1 end
        local exp_alpha = 1.0 - p
        local out_w = self._transition_old_w or 0
        if out_w <= 0 then out_w = geom.ticker.w end
        if not self:_verify_light_outgoing(self._outgoing_ticker_a,
            self._transition_old_x_a or 0, exp_alpha, out_w, geom) then
            return false
        end
        if not self:_verify_light_outgoing(self._outgoing_ticker_b,
            self._transition_old_x_b or 0, exp_alpha, out_w, geom) then
            return false
        end
    end
    return true
end

function A:_verify_render_frame(t, post_write)
    if t ~= nil and a_is_finite(t) then
        if self._last_verify_time ~= nil and a_is_finite(self._last_verify_time)
            and t < self._last_verify_time then
            self._force_full = true
        end
        self._last_verify_time = t
    else
        self._last_full_time = nil
    end
    if self:_quality_identity_changed() then
        self._force_full = true
    end
    local full
    if not post_write then
        full = (self._native_acquired ~= true)
            or (self._render_verified ~= true)
            or self._force_full == true
            or t == nil
            or not a_is_finite(t)
            or (self._last_full_time ~= nil and t < self._last_full_time)
    else
        full = (self._native_acquired ~= true)
            or (self._render_verified ~= true)
            or (self._last_full_time == nil)
            or self._force_full == true
            or t == nil
            or not a_is_finite(t)
            or (self._last_full_time ~= nil and t < self._last_full_time)
            or (self._last_full_time ~= nil and (t - self._last_full_time) >= 0.05)
    end
    if full then
        local result = self:_verify_render()
        if result then
            self._force_full = false
            self:_quality_store_identity()
        else
            self._force_full = true
        end
        if t ~= nil and a_is_finite(t) then
            self._last_full_time = t
        end
        return result
    end
    local ok = self:_verify_render_light()
    if not ok then
        self._force_full = true
    end
    return ok
end

function A:_handle_render_failure()
    self._render_failed = true
    self._render_verified = false
    if self._root_panel and a_panel_alive(self._root_panel) then
        a_safe_call(self._root_panel, "set_visible", false)
    end
    self:_release_native()
end

-- All required lookups fail closed together. Recheck every name and parent on
-- every pass, without allocating a protected closure for each Diesel call.
local function belongs(child, parent)
    if not child then return false end
    -- Both callers (target resolution and VIP coverage) run under pcall.
    -- An unreadable handle must reject the entire native replacement.
    if type(alive) == "function" then
        if alive(child) ~= true then return false end
    elseif not a_panel_alive(child) then
        return false
    end
    return child:parent() == parent
end

local function frame_leaves(box, held)
    local bg = box:child("bg")
    if not belongs(bg, box) then return end
    local lt = box:child("left_top")
    if not belongs(lt, box) then return end
    local lb = box:child("left_bottom")
    if not belongs(lb, box) then return end
    local rt = box:child("right_top")
    if not belongs(rt, box) then return end
    local rb = box:child("right_bottom")
    if not belongs(rb, box) then return end
    if held and #held == 5 and held[1] == bg and held[2] == lt and held[3] == lb
        and held[4] == rt and held[5] == rb then return held end
    return {bg, lt, lb, rt, rb}
end

-- A same-name, same-texture replacement is not evidence that the game
-- built it. Keep the six constructor identities, not a visibility receipt.
-- The box is unnamed. HUDManager:_create_assault_corner assigns the new
-- corner only AFTER init returns, so key this by the actual receiver.
A._vip_surfaces = A._vip_surfaces or setmetatable({}, {__mode="k"})

-- GetFunction unwraps SuperBLT hooks. An earlier posthook could replace
-- a leaf before our callback and still report the stock original. Qualify
-- the actual entry point before installing ours, and the live box factory.
local vip_init = type(HUDAssaultCorner) == "table" and HUDAssaultCorner.init
local function stock_constructor(class, method, entry, file)
    if not debug or type(debug.getinfo) ~= "function" or type(Hooks.GetFunction) ~= "function" then return false end
    local fn = Hooks:GetFunction(class, method)
    if type(fn) ~= "function" or entry ~= fn then return false end
    local info = debug.getinfo(fn, "S")
    local src = info and info.source
    return type(src) == "string" and src:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "") == file
end

local function vip_art(box, icon, frame)
    local bg = frame[1]
    if bg:layer() ~= -1 or bg:w() ~= 38 or bg:h() ~= 38
        or icon:x() ~= 0 or icon:y() ~= 0 or icon:w() ~= 38 or icon:h() ~= 38
        or icon:layer() ~= 0 or icon:alpha() ~= 1
        or not a_texture_matches(icon:texture_name(), "guis/textures/pd2/hud_buff_shield") then return false end
    for i = 2, 5 do
        local p = frame[i]
        if p:layer() ~= 0 or not a_texture_matches(p:texture_name(), "guis/textures/pd2/hud_corner") then return false end
    end
    return box:x() == 162 and box:y() == 0 and box:w() == 38 and box:h() == 38
end

local function remember_vip(corner, hud)
    if a_is_vr() or not stock_constructor(HUDAssaultCorner, "init", vip_init, "lib/managers/hud/hudassaultcorner")
        or not stock_constructor(_G, "HUDBGBox_create", HUDBGBox_create, "lib/managers/hud/hudobjectives") then return end
    local hp = corner._hud_panel
    if not hp or hp ~= hud.panel or not a_panel_alive(hp) then return end
    local buffs, box = hp:child("buffs_panel"), corner._vip_bg_box
    if not belongs(buffs, hp) or not belongs(box, buffs) then return end
    local icon, frame = box:child("vip_icon"), frame_leaves(box)
    if not frame or not belongs(icon, box) or not vip_art(box, icon, frame) then return end
    local bg = frame[1]
    if bg.child or bg.texture_name or bg.text_rect or type(bg.set_color) ~= "function" then return end
    A._vip_surfaces[corner] = {hp=hp, buffs=buffs, box=box, icon=icon, frame=frame}
end

local function on_corner_init(corner, hud)
    if A._terminating_corner == corner then A._terminating_corner = nil end
    A._vip_surfaces[corner] = nil
    pcall(remember_vip, corner, hud)
end

-- The pulse only rewrites Color on bg. Never stop it or infer ownership
-- from alpha. The buff bit lives on the parent, which we never acquire.
local function vip_targets(self, corner, hp)
    local v = self._vip_surfaces[corner]
    if not v or v.foreign or v.hp ~= hp or corner._vip_bg_box ~= v.box or hp:child("buffs_panel") ~= v.buffs then return end
    local buffs, box, icon = v.buffs, v.box, v.icon
    if not belongs(buffs, hp) or buffs:visible() ~= true or buffs:alpha() ~= 1
        or buffs:y() ~= 0 or buffs:w() ~= 200 or buffs:h() ~= 38
        or not belongs(box, buffs) or box:visible() ~= true or box:alpha() ~= 1
        or box:child("vip_icon") ~= icon or not belongs(icon, box)
        or frame_leaves(box, v.frame) ~= v.frame or not vip_art(box, icon, v.frame) then return end
    if icon:visible() ~= true then
        local nv = kyohud.hud.native_visibility
        if not self._native_acquired or not nv or not nv:_holds_hidden_visible("assault", self._native_generation, icon) then return end
    end
    return v
end

local function resolve_targets(self, held)
    local corner = self._manager._hud_assault_corner
    if not corner or corner._point_of_no_return == true or corner._casing == true then return end
    local hp = corner._hud_panel
    if not hp or not a_panel_alive(hp) then return end
    local ap = hp:child("assault_panel")
    if not belongs(ap, hp) then return end
    local icon = ap:child("icon_assaultbox")
    if not belongs(icon, ap) then return end
    local bg = corner._bg_box
    if not belongs(bg, ap) then return end
    local tp = bg:child("text_panel")
    if tp ~= nil and ((type(tp) ~= "table" and type(tp) ~= "userdata") or not belongs(tp, bg)) then return end
    local bg_leaves
    if self._state.presenting then
        bg_leaves = frame_leaves(bg, held and held.bg_leaves)
        if not bg_leaves then return end
    end
    local hostages_panel = hp:child("hostages_panel")
    if not belongs(hostages_panel, hp) then return end
    local hi = hostages_panel:child("hostages_icon")
    if not belongs(hi, hostages_panel) then return end
    local hb = corner._hostages_bg_box
    if not belongs(hb, hostages_panel) then return end
    local num = hb:child("num_hostages")
    if not belongs(num, hb) then return end
    local hostage_bg_leaves = frame_leaves(hb, held and held.hostage_bg_leaves)
    if not hostage_bg_leaves then return end
    -- In quiet play the ticker can be absent. Never acquire its frame or
    -- the assault icon: only the seven already-qualified hostage leaves.
    if not self._state.presenting then
        if self._wave or self._vip or corner._assault
            or hostages_panel:visible() ~= true or hostages_panel:alpha() <= 0
            or hb:visible() ~= true or hb:alpha() <= 0 then return end
        -- _close_assault_box leaves its outer panel visible. Wait through the
        -- icon blink and the pending hostage offset; never hide that panel.
        local open = ap:visible()
        if open ~= false and (open ~= true or corner._assault ~= false
            or corner._remove_hostage_offset or corner._start_assault_after_hostage_offset
            or bg:visible() ~= false or bg:w() ~= 0 or icon:alpha() ~= 0) then return end
        if held and held.idle and held.corner == corner and held.hud_panel == hp
            and held.hostage_icon == hi and held.hostage_bg == hb and held.num == num
            and held.hostage_bg_leaves == hostage_bg_leaves then return held end
        return { idle = true, corner = corner, hud_panel = hp, hostage_icon = hi,
            hostage_bg = hb, num = num, hostage_bg_leaves = hostage_bg_leaves, bg_leaves = {} }
    end
    local wave_panel, wave_box, wave_icon, wave_num, wave_frame
    if self._wave then
        wave_panel = hp:child("wave_panel")
        if not belongs(wave_panel, hp) or wave_panel:visible() ~= true or wave_panel:alpha() ~= 1 then return end
        wave_box = corner._wave_bg_box
        wave_icon = wave_panel:child("waves_icon")
        if not belongs(wave_box, wave_panel) or not belongs(wave_icon, wave_panel) then return end
        wave_num = wave_box:child("num_waves")
        if not belongs(wave_num, wave_box) then return end
        wave_frame = frame_leaves(wave_box, held and held.wave_frame)
        if not wave_frame then return end
    end
    if tp == nil then
        if self._state.active == true then return nil end
        if self._state.endless == true then return nil end
        local host_anticipation = (self._state.is_host == true and self._state.phase == "anticipation")
        local client_prep_known = (self._state.client_preparation == true)
        if not host_anticipation and not client_prep_known and not self._wave then return nil end
        local ca = corner._assault
        if ca ~= nil and ca ~= false then return nil end
    end
    local vip
    if self._vip and self._vip.active then
        vip = vip_targets(self, corner, hp)
        if not vip then return end
    end
    -- Reuse only the immutable list of identities, never a visibility proof.
    if held and held.corner == corner and held.hud_panel == hp and held.text_panel == tp
        and held.text_panel_absent == (tp == nil) and held.bg_leaves == bg_leaves
        and held.assault_icon == icon and held.hostage_icon == hi and held.hostage_bg == hb
        and held.hostage_bg_leaves == hostage_bg_leaves and held.num == num
        and held.wave_panel == wave_panel and held.wave_box == wave_box and held.wave_frame == wave_frame
        and held.wave_icon == wave_icon and held.wave_num == wave_num and held.vip == vip then
        return held
    end
    return {
        corner = corner,
        hud_panel = hp,
        text_panel = tp,
        text_panel_absent = tp == nil,
        bg_leaves = bg_leaves,
        assault_icon = icon,
        hostage_icon = hi,
        hostage_bg = hb,
        hostage_bg_leaves = hostage_bg_leaves,
        wave_panel = wave_panel, wave_box = wave_box, wave_frame = wave_frame,
        wave_icon = wave_icon, wave_num = wave_num, vip = vip,
        num = num,
    }
end

function A:_resolve_native_targets(held)
    if not self._manager then return nil end
    local ok, targets = pcall(resolve_targets, self, held)
    if ok then return targets end
    return nil
end

local fallback_panels = {"point_of_no_return_panel", "buffs_panel"}
local function read_child(panel, name) return panel:child(name) end
local function vip_covered(self, corner, hp, buffs)
    local vip = self._vip
    if not vip or vip.corner ~= corner or vip.loc ~= managers.localization or not self._state.endless
        or not self._source or vip.source ~= self._source or managers.hud ~= self._manager
        or managers.groupai:state() ~= self._source or self._source:get_hunt_mode() ~= true then return false end
    local captain = hp:child("captain_panel")
    if captain and captain:visible() ~= false then return false end
    if not buffs then return not vip.active end
    if not vip.active or not vip.caption then return false end
    local root = self._parent_panel
    return root == a_get_runtime_root() and belongs(root, hp) and root:visible() == true and root:alpha() == 1
        and hp:visible() == true and hp:alpha() == 1 and hp:child("kyohud_root_panel") == root
        and root:child(ASSAULT_ROOT_NAME) == self._root_panel
end

function A:_should_fallback_native()
    if not self._manager then return true end
    local ok_corner, corner = pcall(a_field, self._manager, "_hud_assault_corner")
    if not ok_corner or not corner then return true end
    local ok_waves, waves = a_read_method(corner, "should_display_waves")
    if not ok_waves or type(waves) ~= "boolean" or waves ~= (self._wave ~= nil) then
        return true
    end
    if waves then
        local wave = self._wave
        local ok, number, total, mode = pcall(wave_values, self, corner)
        if not ok or corner ~= wave.corner or wave.source ~= self._source or wave.loc ~= managers.localization
            or number ~= wave.number or total ~= wave.total or mode ~= wave.mode then return true end
    end
    local ok_pnr, pnr = pcall(a_field, corner, "_point_of_no_return")
    if ok_pnr and pnr == true then return true end
    local ok_cas, cas = pcall(a_field, corner, "_casing")
    if ok_cas and cas == true then return true end
    local AL = kyohud and kyohud.hud and kyohud.hud.alerts
    if type(AL) == "table" and type(AL.blocks_assault) == "function" then
        local ok_ba, ba = pcall(AL.blocks_assault, AL, self._manager)
        if ok_ba then
            if ba == true then return true end
        else
            return true
        end
    else
        local ok_hp2, hp2 = pcall(a_field, corner, "_hud_panel")
        if ok_hp2 and hp2 and a_panel_alive(hp2) then
            local ok_cp, cp = pcall(read_child, hp2, "casing_panel")
            if ok_cp and cp and a_panel_alive(cp) then
                local ok_cv, cv = a_read_method(cp, "visible")
                if ok_cv and cv == true then return true end
            end
        end
    end
    local ok_hp, hp = pcall(a_field, corner, "_hud_panel")
    local buffs
    if ok_hp and hp and a_panel_alive(hp) then
        for _, name in ipairs(fallback_panels) do
            local ok_p, pnl = pcall(read_child, hp, name)
            if not ok_p then return true end
            if pnl and a_panel_alive(pnl) then
                local ok_v, v = a_read_method(pnl, "visible")
                if not ok_v then return true end
                if v == true then
                    if name ~= "buffs_panel" or not self._vip then return true end
                    buffs = pnl
                end
            end
        end
    end
    local ok_am, am = pcall(a_field, corner, "_assault_mode")
    if not ok_am or (am ~= nil and am ~= "normal" and am ~= "phalanx") then return true end
    if am == "phalanx" or self._vip then
        if am ~= "phalanx" or not self._vip then return true end
        local ok, covered = pcall(vip_covered, self, corner, hp, buffs)
        if not ok or not covered then return true end
    end
    return self._bai_advanced_active == true
end

-- Used only during a partial rebuild. A surviving leaf may still have been
-- changed by another HUD; never read the obsolete handles as current ones.
local function still_target(targets, obj)
    local vip = targets.vip
    if vip and obj == vip.icon then return true end
    if obj == targets.text_panel or obj == targets.assault_icon or obj == targets.hostage_icon
        or obj == targets.num or obj == targets.wave_num or obj == targets.wave_icon then return true end
    for i = 1, 5 do
        if obj == targets.bg_leaves[i] or obj == targets.hostage_bg_leaves[i]
            or (targets.wave_frame and obj == targets.wave_frame[i])
            or (vip and obj == vip.frame[i]) then return true end
    end
    return false
end

function A:_try_acquire_native()
    if not self._render_verified then return false end
    if self._state.presenting ~= true then return false end
    if a_is_vr() then return false end
    if self:_should_fallback_native() then return false end
    local targets = self:_resolve_native_targets(self._native_targets)
    if not targets or targets.idle then return false end
    return self:_acquire_verified_targets(targets)
end

function A:_acquire_verified_targets(targets)
    if self._conflict_corner and self._conflict_corner == targets.corner then
        return false
    end
    local rt = kyohud.hud.runtime
    if not rt then return false end
    local gen = rt._generation or 0
    local nv = kyohud.hud.native_visibility
    if not nv then return false end
    local has_text_panel = (targets.text_panel ~= nil) and (not targets.text_panel_absent)
    if self._native_acquired and self._native_corner == targets.corner then
        -- resolve_targets returns the held table only after comparing every
        -- current identity, including both frames and the optional ticker.
        local same = targets == self._native_targets
        local requests = self._native_requests
        if not requests then return false end
        for _, req in ipairs(requests) do
            if same or still_target(targets, req.id) then
                local actual, err = nv:_read_value(req.id, req.property)
                if err or actual == nil or actual ~= req.value then
                    self._conflict_corner = self._native_corner
                    nv:release("assault", self._native_generation)
                    self._native_acquired = false
                    return false
                end
            end
        end
        if same and self._native_generation == gen and self._native_had_text_panel == has_text_panel then return true end
    end
    if self._native_corner then
        if not self:_release_native() or not self:_verify_render() then return false end
        if self:_should_fallback_native() or self:_resolve_native_targets(targets) ~= targets then return false end
    end
    if has_text_panel then
        nv._whitelist[targets.text_panel] = nv._whitelist[targets.text_panel] or {}
        nv._whitelist[targets.text_panel].alpha = true
    end
    local visible_objs = { targets.hostage_icon, targets.num }
    if targets.assault_icon then table.insert(visible_objs, 1, targets.assault_icon) end
    for _, leaf in ipairs(targets.bg_leaves) do
        visible_objs[#visible_objs + 1] = leaf
    end
    for _, leaf in ipairs(targets.hostage_bg_leaves) do
        visible_objs[#visible_objs + 1] = leaf
    end
    if targets.wave_frame then
        visible_objs[#visible_objs + 1] = targets.wave_icon
        visible_objs[#visible_objs + 1] = targets.wave_num
        for _, leaf in ipairs(targets.wave_frame) do visible_objs[#visible_objs + 1] = leaf end
    end
    if targets.vip then
        visible_objs[#visible_objs + 1] = targets.vip.icon
        for _, leaf in ipairs(targets.vip.frame) do visible_objs[#visible_objs + 1] = leaf end
    end
    for _, obj in ipairs(visible_objs) do
        nv._whitelist[obj] = nv._whitelist[obj] or {}
        nv._whitelist[obj].visible = true
    end
    local requests = {}
    if has_text_panel then
        requests[#requests + 1] = { id = targets.text_panel, property = "alpha", value = 0 }
    end
    for _, obj in ipairs(visible_objs) do
        requests[#requests + 1] = { id = obj, property = "visible", value = false }
    end
    self._native_requests = requests
    self._native_corner = targets.corner
    self._native_hud_panel = targets.hud_panel
    self._native_targets = targets
    self._native_generation = gen
    self._native_had_text_panel = has_text_panel
    local acquired = nv:acquire("assault", gen, requests)
    if acquired then
        self._native_acquired = true
        return true
    end
    self._native_acquired = false
    return false
end

function A:_release_native()
    -- Alert prehooks also release the assault owner before the next update.
    local idle = self._idle_hostages
    if idle and a_panel_alive(idle._root_panel) then
        a_safe_call(idle._root_panel, "set_visible", false)
    end
    if not self._native_acquired and not self._native_corner then return true end
    local nv = kyohud.hud.native_visibility
    if not nv then return false end
    local gen = self._native_generation
    if gen and self._native_requests then
        nv:release("assault", gen)
    end
    local pending = false
    if gen then
        for _, e in ipairs(nv._entries) do
            if e.owner == "assault" and e.generation == gen then
                pending = true
                break
            end
        end
    end
    if pending then
        return false
    end
    if self._native_requests then
        for _, req in ipairs(self._native_requests) do
            local props = nv._whitelist[req.id]
            if props then
                props[req.property] = nil
                if not next(props) then nv._whitelist[req.id] = nil end
            end
        end
    end
    self._native_corner = nil
    self._native_hud_panel = nil
    self._native_targets = nil
    self._native_requests = nil
    self._native_acquired = false
    self._native_had_text_panel = nil
    self._native_generation = 0
    return true
end

-- Only the owned panel. A failed getter must not prevent a fallback hide.
local function sync_root_visibility(panel, wanted)
    local ok, visible = a_read_method(panel, "visible")
    if not ok or visible ~= wanted then a_safe_call(panel, "set_visible", wanted) end
end

local function idle_shape(p, parent, x, y, w, h)
    fit_cell(p, x, y, w, h)
    local px, py, pw, ph = a_read_shape(p)
    return px and math.abs(px-x) <= .5 and math.abs(py-y) <= .5
        and math.abs(pw-w) <= .5 and math.abs(ph-h) <= .5
        and p:parent() == parent and p:visible() == true
end

-- Separate owned sibling: no ticker, conversion total or synthetic assault.
-- The stock number keeps receiving set_control_info even while hidden.
local function idle_plate(w, h)
    -- Keep the cut inside the cell: no extra width or shift of the icon.
    local pg = a_plate_geometry(0, 0, w, h, false, false)
    pg.x0t, pg.slant_l = 2 * pg.skew, true
    return pg
end

local function present_idle(self)
    local g, parent = self._layout_cache, self._parent_panel
    if not g or not self._source or not a_panel_alive(parent) or parent ~= a_get_runtime_root()
        or a_is_vr() or self:_should_fallback_native() then return false end
    local targets = self:_resolve_native_targets(self._native_targets)
    if not targets or not targets.idle or self._conflict_corner == targets.corner then return false end
    if self._native_corner and (self._native_targets ~= targets or not self._native_acquired
        or self._native_generation ~= kyohud.hud.runtime._generation) then
        if not self:_release_native() then return false end
        targets = self:_resolve_native_targets(nil)
        if not targets or not targets.idle then return false end
    end
    if not self._native_acquired and (not targets.num:visible() or not targets.hostage_icon:visible()) then return false end
    local value = targets.num:text()
    if type(value) ~= "string" or not value:match("^%d+$") then return false end
    local idle = self._idle_hostages
    if not idle or not a_panel_alive(idle._root_panel) then
        local root = parent:panel({name="kyohud_idle_hostages", visible=false, layer=1})
        if not root then return false end
        idle = { _root_panel=root, _layout_cache={counter_y=0}, _state={},
            _get_font=A._get_font, _resolve_hostages_text=A._resolve_hostages_text,
            _measure_text_w=A._measure_text_w }
        self._idle_hostages = idle
    end
    local root, layout = idle._root_panel, idle._layout_cache
    local w, h, size = g.counter_w, g.counter_h, g.icon_size
    if layout.es ~= g.es then
        layout.es, layout.counter_font, layout.counter_h, layout.icon_size = g.es, g.counter_font, h, size
        layout.counter_hostages = idle_plate(w, h)
    end
    idle._state.hostages = value
    A._ensure_hostages_bg(idle)
    A._ensure_hostages_icon(idle)
    A._ensure_hostages_prim(idle)
    local bg, icon, text = idle._hostages_bg, idle._hostages_icon, idle._hostages_prim
    if not a_panel_alive(bg) or not a_panel_alive(icon) or not a_panel_alive(text) then return false end
    restore_style(bg, COLOR_CELL_BG, 1)
    restore_style(icon, COLOR_TICKER_INK_ENDLESS, 2)
    restore_style(text, COLOR_COUNTER_INK, 2)
    if text:text() ~= value then text:set_text(value) end
    if text:font_size() ~= g.counter_font then text:set_font_size(g.counter_font) end
    local inset = g.cell_pad + size + g.icon_gap
    local _, _, tw, th = text:text_rect()
    if not a_is_finite(tw) or not a_is_finite(th) or tw <= 0 or th <= 0 or th > h+.5 then return false end
    w = math.max(w, inset + tw + 5*g.es)
    if w > g.root_w then return false end
    if layout.counter_hostages.w ~= w then layout.counter_hostages = idle_plate(w, h) end
    if not a_apply_plate(bg, idle._hostages_bg_mark, layout.counter_hostages) then return false end
    if self._mission_alpha and root:alpha() ~= self._mission_alpha then root:set_alpha(self._mission_alpha) end
    sync_root_visibility(root, true)
    if not idle_shape(root,parent,g.root_x+g.root_w-w,g.root_y,w,h) or root:alpha() ~= (self._mission_alpha or 1)
        or not idle_shape(bg,root,0,0,w,h) or not same_style(bg,COLOR_CELL_BG,1)
        or not idle_shape(icon,root,g.cell_pad,math.floor((h-size)/2),size,size)
        or not same_style(icon,COLOR_TICKER_INK_ENDLESS,2) or not a_texture_matches(icon:texture_name(),TEX_HOSTAGE)
        or not idle_shape(text,root,inset,0,tw,h) or not same_style(text,COLOR_COUNTER_INK,2)
        or text:text() ~= value or text:font_size() ~= g.counter_font then return false end
    if self:_resolve_native_targets(targets) ~= targets or targets.num:text() ~= value then return false end
    return self:_acquire_verified_targets(targets)
end

-- ElementTerminateAssault fades these two parents, not the independent wave
-- or VIP box. Read the original animation rather than starting a second clock.
-- This path is dormant until the exact HUDManager request has been observed.
local function mission_opacity(self)
    local corner = self._manager._hud_assault_corner
    if not corner or self._manager ~= managers.hud then return end
    if corner ~= self._terminating_corner then
        -- A graphical rebuild keeps the original corner; a new one does not
        -- inherit a partial fade, even if both owned panels were retained.
        local idle = self._idle_hostages
        for i = 1, 2 do
            local root
            if i == 1 then root = self._root_panel elseif idle then root = idle._root_panel end
            if a_panel_alive(root) then
                if not belongs(root, self._parent_panel) then return end
                if root:alpha() ~= 1 then root:set_alpha(1) end
                if root:alpha() ~= 1 then return end
            end
        end
        self._terminating_corner, self._termination_done, self._mission_alpha = nil, nil, nil
        return true
    end
    if self._termination_done or self._wave or self._vip then return end
    local hp = corner._hud_panel
    if not a_panel_alive(hp) or hp ~= self._manager:script(PlayerBase.PLAYER_INFO_HUD_PD2).panel then return end
    local assault, hostages = hp:child("assault_panel"), hp:child("hostages_panel")
    if not belongs(assault, hp) or not belongs(hostages, hp) then return end
    local alpha = hostages:alpha()
    if not a_is_finite(alpha) or alpha ~= assault:alpha() or alpha < 0 or alpha > 1 then return end
    if alpha == 0 then
        self._termination_done = hostages:visible() == false and assault:visible() == false
        return
    end
    if hostages:visible() ~= true or (self._state.presenting and assault:visible() ~= true) then return end
    self._mission_alpha = alpha
    if self._state.presenting then
        local root = self._root_panel
        if not belongs(root, self._parent_panel) then return end
        if root:alpha() ~= alpha then root:set_alpha(alpha) end
    end
    return true
end

function A:_sync_native_visibility(t)
    if self._terminating_corner or self._mission_alpha then
        local ok, ready = pcall(mission_opacity, self)
        if not ok or not ready then
            self._render_verified, self._render_failed = false, false
            if a_panel_alive(self._root_panel) then sync_root_visibility(self._root_panel, false) end
            if self._native_corner or self._native_acquired then self:_release_native() end
            return false
        end
    end
    if self._state.presenting ~= true then
        self:_hide_outgoing()
        if a_panel_alive(self._root_panel) then sync_root_visibility(self._root_panel, false) end
        local ok, shown = pcall(present_idle, self)
        if not ok or not shown then self:_release_native() end
        return false
    end
    if self._native_targets and self._native_targets.idle and not self:_release_native() then return false end
    local should_fallback = self:_should_fallback_native()
    if not should_fallback and (not self._root_panel or not a_panel_alive(self._root_panel)) then
        should_fallback = true
    end
    if not should_fallback and not self._layout_cache then
        should_fallback = true
    end

    if should_fallback then
        if self._native_acquired or self._native_corner then
            self:_release_native()
        end
        self:_hide_outgoing()
        if self._root_panel and a_panel_alive(self._root_panel) then
            sync_root_visibility(self._root_panel, false)
        end
        return false
    end

    sync_root_visibility(self._root_panel, true)

    if not self:_verify_render_frame(t, false) then
        self:_handle_render_failure()
        return false
    end

    if not self:_try_acquire_native() then
        self:_release_native()
        a_safe_call(self._root_panel, "set_visible", false)
        return false
    end

    return true
end

function A:_check_native_corner()
    if not self._native_corner then return end
    if not self._manager then return end
    local ok_corner, corner = pcall(a_field, self._manager, "_hud_assault_corner")
    if not ok_corner or not corner then return end
    if corner == self._native_corner then return end
    self:_release_native()
    self._render_verified = false
end

function A:_take_initial_snapshot()
    if not self._snapshot_taken then
        self:snapshot(self._manager)
        if self._event_manager == self._manager then
            if self._event_has_active then
                self._state.active = self._event_active == true
            end
            if self._event_has_endless then
                self._state.endless = self._event_endless == true
            end
            if self._event_has_number then
                self._state.number = self._event_number
            end
            if self._event_has_hostages then
                self._state.hostages = self._event_hostages
            end
        end
        self._snapshot_taken = true
    end
    self:_refresh_variants()
end

function A:mount(manager)
    self:_quality_mark_full()
    if kyohud.settings.enable_hud_foundation ~= true then
        return
    end
    if kyohud.settings.enable_assault ~= true then
        return
    end
    if a_is_vr() then
        return
    end
    local mgr = manager or self._manager
    if not mgr then
        return
    end
    self._manager = mgr
    local parent = a_get_runtime_root()
    if not parent then
        return
    end
    if self._mounted and self._root_panel and a_panel_alive(self._root_panel) then
        if self._parent_panel == parent then
            self:_update_layout()
            return
        end
        self:unmount()
    end
    if self._root_panel and not a_panel_alive(self._root_panel) then
        self._root_panel = nil
        self._bg_rect = nil
        self._status_bg = nil
        self._ticker_panel = nil
        self._ticker_a = nil
        self._ticker_b = nil
        self._glyph_prim = nil
        self._hostages_prim = nil
        self._converted_prim = nil
        self._hostages_bg = nil
        self._converted_bg = nil
        self._hostages_icon = nil
        self._converted_icon = nil
    end
    local status, existing = a_safe_call(parent, "child", ASSAULT_ROOT_NAME)
    if status == a_call_ok and existing ~= nil and a_panel_alive(existing) then
        if self._root_panel == existing then
            self._mounted = true
            self._parent_panel = parent
            self:_take_initial_snapshot()
            self:_update_layout()
            self:_ensure_primitives()
            self:_refresh_bai_bridge()
            self:_sync_native_visibility()
            return
        end
        return
    end
    if status ~= a_call_ok then
        return
    end
    local cs, root = a_safe_call(parent, "panel", {name = ASSAULT_ROOT_NAME})
    if cs ~= a_call_ok or root == nil then
        return
    end
    self._root_panel = root
    self._wave_bg, self._wave_icon, self._wave_text = nil, nil, nil
    self._title_panel, self._title_a, self._title_b, self._vip_line = nil, nil, nil, nil
    self._vip_font = nil
    self._status_bg, self._status_bg_mark = nil, false
    self._bg_mark, self._hostages_bg_mark, self._converted_bg_mark, self._wave_bg_mark = false, false, false, false
    self._parent_panel = parent
    self._mounted = true
    self:_take_initial_snapshot()
    self:_update_layout()
    self:_ensure_primitives()
    self:_refresh_bai_bridge()
    self:_sync_native_visibility()
end

function A:unmount()
    self._vip_buff_dirty, self._title_measure_owner = nil, nil
    self._wave, self._vip, self._wave_ready = nil, nil, nil
    self._wave_text, self._wave_bg, self._wave_icon = nil, nil, nil
    self:_quality_reset()
    local released = self:_release_native()
    local idle = self._idle_hostages
    if idle and a_panel_alive(idle._root_panel) and belongs(idle._root_panel, self._parent_panel) then
        a_safe_call(self._parent_panel, "remove", idle._root_panel)
    end
    self._idle_hostages = nil
    if released then
        self._conflict_corner = nil
    end
    self:_cancel_transition()
    self._after_assault_active = false
    self._after_assault_pending = false
    self._after_assault_start = nil
    self._cached_label_key = nil
    if not self._mounted and not self._root_panel then return true end
    if self._root_panel then
        if a_panel_alive(self._root_panel) then
            local parent = self._parent_panel
            if parent and a_panel_alive(parent) then
                local status, result = a_safe_call(parent, "remove", self._root_panel)
                if status == a_call_ok and result ~= false then
                    self._root_panel = nil
                else
                    self._mounted = false
                    return false
                end
            else
                self._root_panel = nil
            end
        else
            self._root_panel = nil
        end
    end
    self._bg_rect = nil
    self._status_bg = nil
    self._ticker_panel = nil
    self._ticker_a = nil
    self._ticker_b = nil
    self._glyph_prim = nil
    self._hostages_prim = nil
    self._converted_prim = nil
    self._hostages_bg = nil
    self._converted_bg = nil
    self._hostages_icon = nil
    self._converted_icon = nil
    self._parent_panel = nil
    self._title_panel, self._title_a, self._title_b, self._vip_line = nil, nil, nil, nil
    self._vip_font = nil
    self._color_current, self._color_target, self._render_palette = nil, nil, nil
    self._color_fade_active = false
    self._color_fade_elapsed = 0
    self._status_font_size = nil
    self._hostages_measured_w, self._converted_measured_w = 0, 0
    self._mounted = false
    self._layout_cache = nil
    self._render_verified = false
    self._render_failed = false
    self._cached_ticker_text = nil
    self._cached_glyph_text = nil
    self._cached_hostages_text = nil
    self._cached_converted_text = nil
    self._cached_font = nil
    self._cached_font_size = nil
    self._cached_bg_key = nil
    self._cached_text_color_key = nil
    self._cached_status_texture = nil
    self._bai_bonus_phase = nil
    self._bai_qualified = false
    self._bai_advanced_active = false
    self._ticker_x_a = 0
    self._ticker_x_b = 0
    self._ticker_measured_w = 0
    self._outgoing_ticker_a = nil
    self._outgoing_ticker_b = nil
    return true
end

function A:rebuild(manager)
    self:unmount()
    self:mount(manager)
end

function A:refresh_settings(manager)
    if kyohud.settings.enable_hud_foundation == true and kyohud.settings.enable_assault == true then
        self._conflict_corner = nil
        self:_quality_mark_full()
        if not self._mounted or not self._root_panel or not a_panel_alive(self._root_panel) then
            self:mount(manager)
            return
        end
        self:_refresh_variants()
        self:_update_layout()
        self._render_failed = false
        self:_ensure_primitives(true)
        self:_sync_primitives()
        if not self:_verify_render() then
            self._render_failed = true
        end
        self:_sync_native_visibility()
    else
        if self._mounted or self._root_panel then
            self:unmount()
        end
    end
end

function A:update(manager, t, dt)
    if kyohud.settings.enable_hud_foundation ~= true or kyohud.settings.enable_assault ~= true then
        self:unmount()
        return
    end
    if a_is_vr() then
        self:unmount()
        return
    end
    if self._mounted and self._root_panel and not a_panel_alive(self._root_panel) then
        self._root_panel = nil
        self._parent_panel = nil
        self._bg_rect = nil
        self._status_bg = nil
        self._ticker_panel = nil
        self._ticker_a = nil
        self._ticker_b = nil
        self._glyph_prim = nil
        self._hostages_prim = nil
        self._converted_prim = nil
        self._hostages_bg = nil
        self._converted_bg = nil
        self._hostages_icon = nil
        self._converted_icon = nil
        self._title_panel, self._title_a, self._title_b = nil, nil, nil
        self._mounted = false
        self._layout_cache = nil
        self._render_verified = false
        self._color_current, self._color_target, self._render_palette = nil, nil, nil
        self._color_fade_active = false
    end
    if not self._mounted then
        self:mount(manager or self._manager)
        if not self._mounted then return end
    end
    if self._after_assault_pending then
        self._after_assault_pending = false
        self._after_assault_active = true
        self._after_assault_start = t
        self:_update_presenting()
        self._data_dirty = true
    end
    if self._after_assault_active and self._after_assault_start and a_is_finite(t) then
        local elapsed = t - self._after_assault_start
        if elapsed >= AFTER_ASSAULT_WINDOW then
            self._after_assault_active = false
            self._after_assault_start = nil
            self:_update_presenting()
            self._data_dirty = true
        end
    end
    local do_refresh = false
    if t and (self._last_counter_time == nil or (t - self._last_counter_time) >= COUNTER_INTERVAL) then
        do_refresh = true
        self._last_counter_time = t
    end
    if do_refresh then
        self:_refresh_bai_bridge()
        self:_refresh_counters()
    end
    local moved, caption
    -- A load may restore the law team without another HUD publication.
    if do_refresh or self._data_dirty or self._vip_buff_dirty or self._vip then
        self._vip_buff_dirty = nil
        moved, caption = self:_refresh_variants()
    end
    if do_refresh then
        self:_update_layout()
        self:_ensure_primitives(true)
    end
    self:_update_banner_alternation(dt)
    local color_changed = self:_update_color_fade(dt)
    if do_refresh or self._data_dirty then
        self:_sync_primitives()
        -- No native crop getter. Renew only at the bounded source poll.
        if do_refresh and self._wave and self._wave_ready then
            self._wave_ready = a_safe_call(self._wave_icon,"set_texture_rect",192,64,64,64) == a_call_ok
        end
        self._data_dirty = false
    else
        if color_changed then self:_sync_palette_surface() end
        if moved then self:_sync_title()
        elseif caption then self:_sync_vip_caption() end
    end
    local sync_ok = self:_sync_native_visibility(t)
    if not sync_ok then
        if self._render_failed then
            if t and (self._last_counter_time == nil or (t - self._last_counter_time) >= COUNTER_INTERVAL) then
                self._last_counter_time = t
                self._render_failed = false
                self:_update_layout()
                self:_ensure_primitives(true)
                self:_sync_primitives()
                a_safe_call(self._root_panel, "set_visible", true)
                if not self:_verify_render_frame(t, false) then
                    self:_handle_render_failure()
                end
            end
        end
        return
    end
    self._render_failed = false
    if self._transition_active and a_is_finite(dt) and dt > 0 then
        self:_update_transition(dt)
    end
    if a_is_finite(dt) and dt > 0 then
        self:_update_ticker(dt)
    end
    if not self:_verify_render_frame(t, true) then
        self:_handle_render_failure()
    end
end

function A:destroy(manager)
    if manager and self._manager and manager ~= self._manager then return end
    self._terminating_corner, self._termination_done, self._mission_alpha = nil, nil, nil
    self:unmount()
end

function A:on_heist_start(manager)
    local mgr = manager or self._manager
    if not mgr then return end
    if self._heist_manager_id == mgr then return end
    self:_quality_reset()
    self._lull_source, self._lull_manager = nil, nil
    self._heist_manager_id = mgr
    self._native_mode = nil
    if self._mounted or self._root_panel then
        self:unmount()
    end
    self._snapshot_taken = false
    self._last_counter_time = nil
    self._event_manager = nil
    self._event_active = nil
    self._event_endless = nil
    self._event_number = nil
    self._event_hostages = nil
    self._event_has_active = false
    self._event_has_endless = false
    self._event_has_number = false
    self._event_has_hostages = false
    self._event_client_preparation = nil
    self._event_has_client_preparation = false
    self._state.phase = nil
    self._state.is_host = false
    self._state.client_preparation = false
    self._state.presenting = false
    self._after_assault_active = false
    self._after_assault_pending = false
    self._after_assault_start = nil
    self._cached_label_key = nil
    self:_purge_bai_bridge()
    self._manager = mgr
end

local function safe_hook(class, method, id, fn)
    if type(class) ~= "table" then return end
    if kyohud.hud._installed_hooks[id] then return end
    if type(class[method]) ~= "function" then return end
    Hooks:PostHook(class, method, id, fn)
    kyohud.hud._installed_hooks[id] = true
end

function A:_is_lull()
    return self._source ~= nil and self._lull_source == self._source
        and self._lull_manager == self._manager
        and self._state.active ~= true and self._state.endless ~= true
        and self._state.phase ~= "anticipation" and self._state.client_preparation ~= true
end

local function banner_translation(key) return managers.localization:text(key) end

function A:_banner_text(key)
    local ok, text = pcall(banner_translation, key)
    if ok and type(text)=="string" and text:find("%S") and text~=key and text~=key:upper()
        and not text:find("LOC:",1,true) and not text:find("ERROR:",1,true) then return text end
    return STATUS_FALLBACKS[key] or key
end

local ACCENT_UPPER = {
    ["\195\160"] = "\195\128", ["\195\162"] = "\195\130", ["\195\164"] = "\195\132",
    ["\195\167"] = "\195\135", ["\195\169"] = "\195\137", ["\195\168"] = "\195\136",
    ["\195\170"] = "\195\138", ["\195\171"] = "\195\139", ["\195\174"] = "\195\142",
    ["\195\175"] = "\195\143", ["\195\180"] = "\195\148", ["\195\182"] = "\195\150",
    ["\195\185"] = "\195\153", ["\195\187"] = "\195\155", ["\195\188"] = "\195\156",
    ["\195\191"] = "\197\184", ["\195\166"] = "\195\134", ["\197\147"] = "\197\146",
    ["\195\177"] = "\195\145", ["\195\179"] = "\195\147", ["\197\149"] = "\197\148",
    ["\197\155"] = "\197\160", ["\197\188"] = "\197\189", ["\197\186"] = "\197\185",
}

local function a_upper_utf8(text)
    if type(text) ~= "string" or text == "" then return text end
    local out, i, n = {}, 1, #text
    while i <= n do
        local b = text:byte(i)
        if b and b >= 128 and b <= 247 then
            local len = (b >= 240 and 4) or (b >= 224 and 3) or 2
            local seq = text:sub(i, i + len - 1)
            out[#out + 1] = ACCENT_UPPER[seq] or seq
            i = i + len
        else
            out[#out + 1] = text:sub(i, i):upper()
            i = i + 1
        end
    end
    return table.concat(out)
end

function A:_resolve_banner_difficulty()
    local ok, difficulty = pcall(function()
        local name_id = tweak_data.difficulty_name_ids[Global.game_settings.difficulty]
        if not name_id then return nil end
        local text = managers.localization:text(name_id)
        if type(text)~="string" or text=="" or text==name_id then return nil end
        return text
    end)
    if not ok or not difficulty then
        difficulty = self:_resolve_difficulty_text()
    else
        -- Named difficulty replaces the old skull string, not Crime Spree data.
        difficulty = a_upper_utf8(difficulty)
        local ok_cs, level = pcall(function()
            local cs = managers.crime_spree
            if cs and cs:is_active() == true then return cs:server_spree_level() end
        end)
        if ok_cs and is_finite_nonneg(level) then
            difficulty = difficulty .. " [" .. math.floor(level) .. "]"
        end
    end
    if difficulty and difficulty ~= "" and difficulty ~= "--" then return difficulty end
    return nil
end

function A:_resolve_title_text()
    if self._vip then return self._vip.instruction end
    local key = "ky_hud_assault_title"
    if self:_is_lull() or self._after_assault_active then
        if self._wave then return self._wave.survived end
        key = "ky_hud_assault_idle_title"
    elseif self._state.active == true or self._state.endless == true then
        key = "ky_hud_assault_active_title"
    end
    return self:_banner_text(key)
end

function A:_sync_banner_regions()
    local g = self._layout_cache
    if not g or not g.title or not g.ticker then return false end
    if not a_panel_alive(self._ticker_panel) or not a_panel_alive(self._ticker_a) then return false end
    a_safe_call(self._ticker_panel, "set_shape", g.ticker.x, g.ticker.y, g.ticker.w, g.ticker.h)
    if self._title_panel and a_panel_alive(self._title_panel) then
        a_safe_call(self._title_panel, "set_shape", g.title.x, g.title.y, g.title.w, g.title.h)
    end
    return true
end

-- Protection has its own fixed line. Its changing digits must never become
-- part of the scrolling cycle or restart the instruction between two ticks.
local function title_lane(self, g)
    if self._vip then
        -- Keep the same measured cycle when only the protection line toggles.
        local height = self._vip.active and g.title.h * .54 or g.title.h
        return height, math.max(9, math.floor(17*g.es))
    end
    return g.title.h, g.ticker_font
end

function A:_sync_vip_caption()
    self:_quality_mark_full()
    local g, parent, p = self._layout_cache, self._title_panel, self._vip_line
    local value = self._vip and self._vip.caption
    self._vip_font = nil
    if not g or not a_panel_alive(parent) then return end
    if not value then
        if a_panel_alive(p) then
            local ok, shown = a_read_method(p, "visible")
            if not ok or shown then a_safe_call(p, "set_visible", false) end
        end
        return
    end
    local y = title_lane(self, g)
    local w, h = g.title.w, g.title.h - y
    local ink = self:_banner_palette().ink
    local size = math.max(8, math.floor(15*g.es))
    local state, child = a_safe_call(parent, "child", "kyohud_vip_protection")
    if state ~= a_call_ok or (child and child ~= p) then return end
    if not a_panel_alive(p) then
        if child then return end
        local status, created = a_safe_call(parent, "text", {
            name="kyohud_vip_protection", text=value, font=self:_get_font(), font_size=size,
            x=0, y=y, w=w, h=h, color=ink, layer=1, align="center", vertical="center",
            wrap=false, word_wrap=false,
        })
        if status ~= a_call_ok or not created then return end
        self._vip_line, p = created, created
    elseif child ~= p then return end
    local has_parent, owner = a_read_method(p, "parent")
    if not has_parent or owner ~= parent then return end
    local ok, text = a_read_method(p, "text")
    if not ok or text ~= value then a_safe_call(p, "set_text", value) end
    restore_style(p, ink, 1)
    fit_cell(p, 0, y, w, h)
    local _, current = a_read_method(p, "font_size")
    local minimum = math.max(8, math.floor(12*g.es))
    while size >= minimum do
        if current ~= size then a_safe_call(p, "set_font_size", size) end
        local read, _, _, mw, mh = a_read_text_rect(p)
        if not read or not a_is_finite(mw) or not a_is_finite(mh) or mw <= 0 or mh <= 0 then return end
        if mw <= w and mh <= h then self._vip_font = size; return end
        current, size = size, size - 1
    end
end

function A:_sync_title()
    if not self._layout_cache or not a_panel_alive(self._root_panel) then return end
    if not self:_sync_banner_regions() then return end
    a_init_colors()
    local g = self._layout_cache
    local t = g.title
    local ink = self:_banner_palette().ink
    if not self._title_panel or not a_panel_alive(self._title_panel) then
        local status, panel = a_safe_call(self._root_panel,"panel",{
            name="kyohud_assault_main_title",x=t.x,y=t.y,w=t.w,h=t.h,clipping=true,layer=1,
        })
        if status~=a_call_ok or not panel then return end
        self._title_panel = panel
        self._title_a, self._title_b, self._title_x = nil, nil, 0
        self._vip_line, self._vip_font = nil, nil
    end
    fit_cell(self._title_panel, t.x, t.y, t.w, t.h)
    a_safe_call(self._title_panel,"set_visible",true)
    a_safe_call(self._title_panel,"set_alpha",1)
    a_safe_call(self._title_panel,"set_layer",1)
    local base = self:_resolve_title_text()
    local height, size = title_lane(self, g)
    if self._vip or self._vip_line then self:_sync_vip_caption() end
    local text = base .. " /// "
    for _,field in ipairs({"_title_a","_title_b"}) do
        local p = self[field]
        if not p or not a_panel_alive(p) then
            local status,created = a_safe_call(self._title_panel,"text",{
                name=field,text=text,font=self:_get_font(),font_size=size,
                x=0,y=0,w=t.w,h=height,color=ink,layer=1,
                align="left",vertical="center",wrap=false,word_wrap=false,
            })
            if status~=a_call_ok or not created then return end
            self[field],p = created,created
        end
        restore_style(p, ink, 1)
        local _, current = a_read_method(p, "font_size")
        if current ~= size then a_safe_call(p, "set_font_size", size) end
    end
    local run, w
    if self._title_run_base == base and self._title_size == size and self._title_budget == t.w
        and self._title_measure_owner == self._title_a and not self._render_failed then
        run, w = self._title_run_text, self._title_w
    end
    if not run then
        -- Measure one cycle first, then tile without a blank at either edge.
        a_safe_call(self._title_a, "set_text", text)
        local ok, _, _, width = a_read_text_rect(self._title_a)
        if not ok or not a_is_finite(width) or width <= 0 then return end
        for count = math.max(1, math.ceil(t.w/width)), 32 do
            run = string.rep(text, count)
            if count > 1 then
                a_safe_call(self._title_a, "set_text", run)
                local measured, _, _, next_w = a_read_text_rect(self._title_a)
                if not measured or not a_is_finite(next_w) then return end
                width = next_w
            end
            if width >= t.w then w = width; break end
        end
        if not w then return end
        self._title_run_base, self._title_run_text = base, run
        self._title_size, self._title_budget = size, t.w
        self._title_measure_owner = self._title_a
        self._title_w, self._title_cycle = w, w
    end
    self._title_x = -((-(self._title_x or 0)) % w)
    for i=1,2 do
        local p = i == 1 and self._title_a or self._title_b
        local _, actual = a_read_method(p, "text")
        if actual ~= run then a_safe_call(p, "set_text", run) end
        fit_cell(p, self._title_x+(i-1)*w, 0, w, height)
    end
end

function A:_update_title(dt)
    if not a_is_finite(dt) or dt<=0 or not self._title_cycle then return end
    if not a_panel_alive(self._title_a) or not a_panel_alive(self._title_b) then return end
    local es = self._layout_cache and self._layout_cache.es or 1
    self._title_x = -((-(self._title_x or 0)+REF_TICKER_SPEED*es*dt) % self._title_cycle)
    a_safe_call(self._title_a,"set_x",self._title_x)
    a_safe_call(self._title_b,"set_x",self._title_x+self._title_cycle)
end

-- Protected together by _verify_title, before and after the animation writes.
local function title_shape(p,parent,x,y,w,h,layer)
    if not a_panel_alive(p) or p:parent()~=parent or p:visible()~=true then return false end
    local ax,ay,aw,ah = a_shape(p)
    return math.abs(ax-x)<=.5 and math.abs(ay-y)<=.5 and math.abs(aw-w)<=.5 and math.abs(ah-h)<=.5
        and p:layer()==layer
end

local function wave_ink(p, expected)
    local r, green, b, alpha = a_color_values(p)
    return r and math.abs(r-expected.r)<=.01 and math.abs(green-expected.g)<=.01
        and math.abs(b-expected.b)<=.01 and math.abs(alpha-expected.a)<=.02
end

local function verify_wave(self, g)
    local text, icon, bg = self._wave_text, self._wave_icon, self._wave_bg
    if not self._wave then
        return (not a_panel_alive(text) or text:visible()==false)
            and (not a_panel_alive(icon) or icon:visible()==false)
            and (not a_panel_alive(bg) or bg:visible()==false)
    end
    if not self._wave_ready or not a_panel_alive(text) or not a_panel_alive(self._hostages_bg) then return false end
    local _,_,tw,th = text:text_rect()
    local h, y, size = g.counter_h, g.counter_y, g.icon_size
    if not a_is_finite(tw) or not a_is_finite(th) or tw<=0 or th<=0 or th>h+.5 then return false end
    local w = self:_cell_width(tw)
    local x = self._hostages_bg:x() - (g.counter_gap or REF_COUNTER_GAP) - w
    local pg = a_plate_geometry(x, y, w, h, false, true)
    if not pg then return false end
    local root = self._root_panel
    local bx,by,bw,bh = a_plate_shape(pg, self._wave_bg_mark)
    return x>=0 and bx+bw<=g.root_w+.5 and text:text()==self._wave.text and text:font_size()==g.counter_font
        and a_plate_ready(bg, self._wave_bg_mark, pg)
        and title_shape(bg,root,bx,by,bw,bh,1) and wave_ink(bg,COLOR_CELL_BG)
        and title_shape(text,root,x+(g.cell_pad or REF_CELL_PAD)+(g.icon_size or REF_ICON_SIZE)+(g.icon_gap or REF_ICON_GAP),y,tw,h,2) and wave_ink(text,COLOR_COUNTER_INK)
        and title_shape(icon,root,x+(g.cell_pad or REF_CELL_PAD),y+math.floor((h-size)/2),size,size,2)
        and wave_ink(icon,COLOR_TICKER_INK_ENDLESS) and a_texture_matches(icon:texture_name(),TEX_WAVE)
end

local function verify_title(self, g)
    if (self._wave or self._wave_text) and not verify_wave(self, g) then return false end
    local t = g.title
    -- Text opacity is checked with its ink below; the colored plate carries the contrast.
    if not title_shape(self._title_panel,self._root_panel,t.x,t.y,t.w,t.h,1)
        or not (math.abs(self._title_panel:alpha()-1)<=.02) then return false end
    local ticker = self._ticker_a
    if not a_panel_alive(ticker) then return false end
    local sx,sy,sw,sh = ticker:text_rect()
    if not a_is_finite(sw) or not a_is_finite(sh) or sw>g.ticker.w+.5
        or sh>g.ticker.h+.5 then return false end
    if not self._title_a or not self._title_b then return false end
    if not a_is_finite(self._title_cycle) or not a_is_finite(self._title_x)
        or self._title_cycle<=0 or self._title_x>0 or self._title_x < -self._title_cycle then return false end
    if self._title_run_base ~= self:_resolve_title_text()
        or type(self._title_run_text) ~= "string" or self._title_run_text == ""
        or self._title_w < t.w or math.abs(self._title_cycle-self._title_w)>.5 then return false end
    local text = self._title_run_text
    local ink = self:_banner_palette().ink
    local height, size = title_lane(self, g)
    local line, value = self._vip_line, self._vip and self._vip.caption
    if value then
        local h = t.h - height
        if not self._vip_font or not title_shape(line,self._title_panel,0,height,t.w,h,1)
            or self._title_panel:child("kyohud_vip_protection") ~= line
            or line:text() ~= value or line:font_size() ~= self._vip_font
            or not wave_ink(line,ink) or not (math.abs(line:alpha()-1)<=.02) then return false end
        local _, _, mw, mh = line:text_rect()
        if not a_is_finite(mw) or not a_is_finite(mh) or mw<=0 or mh<=0
            or mw>t.w+.5 or mh>h+.5 then return false end
    elseif line and a_panel_alive(line) and line:visible() ~= false then return false end
    for i=1,2 do
        local p = i==1 and self._title_a or self._title_b
        if not title_shape(p,self._title_panel,self._title_x+(i-1)*self._title_cycle,0,self._title_w,height,1)
            or p:text()~=text or p:font_size()~=size then return false end
        local x,y,w,h = p:text_rect()
        if not a_is_finite(w) or not a_is_finite(h) or h<=0 or math.abs(w-self._title_w)>1.5 or h>height+.5 then return false end
        local r,green,b,alpha = a_read_color(p)
        if not r or math.abs(r-ink.r)>.01 or math.abs(green-ink.g)>.01
            or math.abs(b-ink.b)>.01 or math.abs(alpha-1)>.02 then return false end
    end
    return ticker == self._ticker_a, ticker, sx, sy, sw, sh
end

function A:_verify_title()
    local g = self._layout_cache
    if not g or not g.title then return false end
    local ok,verified,ticker_prim,ticker_x,ticker_y,ticker_w,ticker_h = pcall(verify_title, self, g)
    if not ok or verified ~= true then return false end
    return true, ticker_prim, ticker_x, ticker_y, ticker_w, ticker_h
end

-- Mode and protection have separate network relays. Either can arrive last,
-- or both can finish between HUD frames. Never advance presentation clocks
-- or replay an original from a PostHook.
function A:_sync_vip_event(manager)
    if manager ~= self._manager or not self._mounted then return end
    self._vip_buff_dirty = true
    if kyohud.settings.enable_hud_foundation ~= true or kyohud.settings.enable_assault ~= true
        or a_is_vr() or not self._layout_cache or not a_panel_alive(self._root_panel)
        or self._parent_panel ~= a_get_runtime_root() or not self._parent_panel then
        self:_handle_render_failure()
        return
    end
    local valid, state = a_read_method(managers.groupai, "state")
    if not valid or not state or state ~= self._source or manager ~= managers.hud then
        self:_handle_render_failure()
        return
    end
    local moved, changed = self:_refresh_variants()
    self._vip_buff_dirty = nil
    if self._data_dirty then
        self:_update_presenting()
        self:_update_color_fade(0)
        self:_sync_primitives()
        self._data_dirty = false
    elseif moved then
        self:_sync_title()
    elseif changed then
        self:_sync_vip_caption()
    end
    self:_sync_native_visibility(self._last_verify_time)
end

if RequiredScript == REQUIRED_CONTEXT then
    local function cb_sync_start(self, assault_number)
        A._banner_clock, A._display_reminder = 0, false
        A._banner_phase = nil
        A._lull_source, A._lull_manager = nil, nil
        local ok_corner, corner = pcall(function() return self._hud_assault_corner end)
        if not ok_corner or not corner then return end
        local ok_pnr, pnr = pcall(function() return corner._point_of_no_return end)
        local ok_cas, cas = pcall(function() return corner._casing end)
        if not ok_pnr or not ok_cas or pnr or cas then return end
        S.active = true
        if S.phase == "anticipation" then S.phase = nil end
        S.number = assault_number
        S.client_preparation = false
        A._event_manager = self
        A._event_active = true
        A._event_has_active = true
        A._event_client_preparation = false
        A._event_has_client_preparation = true
        if type(assault_number) == "number" and assault_number == assault_number
                and assault_number ~= math.huge and assault_number ~= -math.huge then
            A._event_number = assault_number
            A._event_has_number = true
        end
        if A._after_assault_active or A._after_assault_pending then
            A._after_assault_active = false
            A._after_assault_pending = false
            A._after_assault_start = nil
        end
        A:_update_presenting()
        A._data_dirty = true
    end

    local function cb_sync_end(self, result)
        local was_active = S.active == true
        local was_pnr_or_casing = false
        local ok_corner, corner = pcall(function() return self._hud_assault_corner end)
        if ok_corner and corner then
            local ok_pnr, pnr = pcall(function() return corner._point_of_no_return end)
            local ok_cas, cas = pcall(function() return corner._casing end)
            if (ok_pnr and pnr == true) or (ok_cas and cas == true) then
                was_pnr_or_casing = true
            end
        end
        S.active = false
        A._event_manager = self
        A._event_active = false
        A._event_has_active = true
        A._state.client_preparation = false
        A._event_client_preparation = false
        A._event_has_client_preparation = true
        if was_active and not was_pnr_or_casing then
            A._lull_source = A._source
            A._lull_manager = self
            if not A._after_assault_active and not A._after_assault_pending then
                A._after_assault_pending = true
            end
        else
            if not A._after_assault_active and not A._after_assault_pending then
                A._after_assault_active = false
                A._after_assault_pending = false
                A._after_assault_start = nil
            end
        end
        A:_update_presenting()
        A._data_dirty = true
    end

    local function cb_sync_number(self, assault_number)
        S.number = assault_number
        A._event_manager = self
        if type(assault_number) == "number" and assault_number == assault_number
                and assault_number ~= math.huge and assault_number ~= -math.huge then
            A._event_number = assault_number
            A._event_has_number = true
            A._data_dirty = true
        end
    end

    local function cb_sync_mode(self, mode)
        if A._mounted and self ~= A._manager then return end
        local vip_edge = mode == "phalanx" or A._native_mode == "phalanx" or A._vip ~= nil
        A._native_mode = mode
        local ok, state = a_read_method(managers.groupai, "state")
        local sampled, hunt = a_read_method(ok and state, "get_hunt_mode")
        if sampled then
            S.endless = hunt == true
            A._event_manager = self
            A._event_endless = hunt == true
            A._event_has_endless = true
            A._data_dirty = true
        end
        if vip_edge then A:_sync_vip_event(self) end
    end

    local function cb_vip_buff(self, name)
        -- The stock writer ignores the name and shows the same box. A
        -- foreign use must not inherit a previous VIP's proof, even on load.
        local ok, corner = pcall(a_field, self, "_hud_assault_corner")
        local surface = ok and A._vip_surfaces[corner]
        if surface then surface.foreign = name ~= "vip" end
        A:_sync_vip_event(self)
    end

    local function cb_set_control(self, data)
        if type(data) ~= "table" then return end
        local ok_h, h = pcall(function() return data.nr_hostages end)
        if ok_h and is_finite_nonneg(h) then
            S.hostages = h
            A._event_manager = self
            A._event_hostages = h
            A._event_has_hostages = true
            A._data_dirty = true
        end
    end

    local function cb_sync_anticipation_music(self)
        A._event_manager = self
        A._state.client_preparation = true
        A._event_client_preparation = true
        A._event_has_client_preparation = true
        A._state.presenting = true
        if A._after_assault_active or A._after_assault_pending then
            A._after_assault_active = false
            A._after_assault_pending = false
            A._after_assault_start = nil
        end
        A._data_dirty = true
    end

    local function cb_hide_panels(self, first, second, ...)
        if self == managers.hud and first == "assault_panel" and second == "hostages_panel"
            and select("#", ...) == 0 and not a_is_vr() then
            A._terminating_corner, A._termination_done = self._hud_assault_corner, nil
        end
    end

    safe_hook(HUDManager, "hide_panels", "KyohHUD_Assault_MissionFade", cb_hide_panels)
    safe_hook(HUDAssaultCorner, "init", "KyohHUD_Assault_VIPSurface", on_corner_init)
    safe_hook(HUDManager, "sync_start_assault", "KyohHUD_Assault_SyncStart", cb_sync_start)
    safe_hook(HUDManager, "sync_end_assault", "KyohHUD_Assault_SyncEnd", cb_sync_end)
    safe_hook(HUDManager, "sync_assault_number", "KyohHUD_Assault_SyncNumber", cb_sync_number)
    safe_hook(HUDManager, "sync_set_assault_mode", "KyohHUD_Assault_SyncMode", cb_sync_mode)
    safe_hook(HUDManager, "set_buff_enabled", "KyohHUD_Assault_VIPBuff", cb_vip_buff)
    safe_hook(HUDManager, "set_control_info", "KyohHUD_Assault_SetControlInfo", cb_set_control)
    safe_hook(HUDManager, "sync_start_anticipation_music", "KyohHUD_Assault_SyncAnticipation", cb_sync_anticipation_music)
end
