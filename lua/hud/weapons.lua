-- weapons.lua — KyoHUD two-slot weapons snapshot via refresh/get_snapshot
-- Local two-slot snapshot manager for weapons inventory state.

if not kyohud then kyohud = Kyosh1roHUD or {} end
Kyosh1roHUD = kyohud

kyohud.hud = kyohud.hud or {}

local weapons = kyohud.hud.weapons or {}
kyohud.hud.weapons = weapons

-- quality split approved 2026-11-10
weapons._update_ran_now = weapons._update_ran_now or false
weapons._verify_ok_now = weapons._verify_ok_now or false

local function sanitize_number(value)
    if type(value) ~= "number" then return nil end
    if value ~= value then return nil end
    if value == math.huge or value == -math.huge then return nil end
    if value < 0 then return nil end
    return value
end

-- Resolve and invoke inside the same protected scope, including on swaps.
local function invoke_method(obj, name, ...)
    local fn = obj[name]
    if type(fn) ~= "function" then return false end
    return true, fn(obj, ...)
end

local function safe_method(obj, name, ...)
    local t = type(obj)
    if t ~= "table" and t ~= "userdata" then return false end
    local ok, called, r1, r2, r3, r4 = pcall(invoke_method, obj, name, ...)
    if not ok or not called then return false end
    return true, r1, r2, r3, r4
end

local function check_alive(unit)
    if unit == nil then return false end
    local ok, result = pcall(alive, unit)
    if not ok then return false end
    return result
end

local function get_weapon_base(unit)
    if not check_alive(unit) then return nil end
    local ok, base = safe_method(unit, "base")
    if not ok or not base then return nil end
    return base
end

local function get_ammo_info(base)
    if not base then return nil end
    local ok, max_clip, current_clip, total, maximum = safe_method(base, "ammo_info")
    if not ok then return nil end
    return {
        max_clip = sanitize_number(max_clip),
        current_clip = sanitize_number(current_clip),
        total_raw = sanitize_number(total),
        max_total = sanitize_number(maximum),
    }
end

local function get_fire_mode(base)
    if not base then return nil end
    local ok, mode = safe_method(base, "fire_mode")
    if not ok then return nil end
    return mode
end

local function get_alt_fire_info(base)
    if not base then return nil, false end
    local ok, alt = safe_method(base, "alt_fire_active")
    if not ok then return nil, false end
    if alt == nil then return false, true end
    if type(alt) ~= "boolean" then return nil, false end
    return alt, true
end

local function get_ammo_base_ref(base)
    if not base then return nil end
    local ok, ab = safe_method(base, "ammo_base")
    if not ok or not ab then return nil end
    return ab
end

local function normalize_fire_mode(raw_mode)
    if type(raw_mode) ~= "string" then return "--" end
    local mode = raw_mode:lower()
    if mode == "single" or mode == "auto" or mode == "burst" or mode == "volley" then
        return mode
    end
    return "--"
end

local function compute_reserve(total_raw, current_clip)
    if total_raw == nil or current_clip == nil then return nil end
    local diff = total_raw - current_clip
    if diff < 0 then return 0 end
    return diff
end

local function refs_equal(a, b)
    if not a or not b then return false end
    return a.manager == b.manager
        and a.player == b.player
        and a.inventory == b.inventory
        and a.unit1 == b.unit1
        and a.unit2 == b.unit2
        and a.ab1 == b.ab1
        and a.ab2 == b.ab2
end

local function snapshot_slot(slot_data)
    if not slot_data or not slot_data.unit then
        return {present = false}
    end

    local unit = slot_data.unit
    if not check_alive(unit) then
        return {present = false}
    end

    local base = get_weapon_base(unit)
    if not base then
        return {present = false}
    end

    local ammo = get_ammo_info(base)
    local fire_mode_raw = get_fire_mode(base)
    local alt_fire, alt_known = get_alt_fire_info(base)
    local name_ok, weapon_id = safe_method(base, "get_name_id")
    local tweak_ok, data = safe_method(base, "weapon_tweak_data")
    local name_id = tweak_ok and type(data) == "table" and data.name_id or nil
    if type(name_id) ~= "string" then name_id = nil end
    if not name_ok or type(weapon_id) ~= "string" then weapon_id = nil end
    if type(fire_mode_raw) ~= "string" then fire_mode_raw = nil end

    local fire_mode = normalize_fire_mode(fire_mode_raw)

    local reserve = nil
    local coherent = true
    if ammo then
        reserve = compute_reserve(ammo.total_raw, ammo.current_clip)
        if ammo.total_raw ~= nil and ammo.current_clip ~= nil then
            coherent = ammo.total_raw >= ammo.current_clip
        end
    end

    return {
        present = true,
        weapon_id = weapon_id,
        name_id = name_id,
        current_clip = ammo and ammo.current_clip or nil,
        total_raw = ammo and ammo.total_raw or nil,
        max_clip = ammo and ammo.max_clip or nil,
        max_total = ammo and ammo.max_total or nil,
        reserve = reserve,
        coherent = coherent,
        fire_mode = fire_mode,
        fire_mode_raw = fire_mode_raw,
        alt_fire = alt_fire,
        alt_known = alt_known,
    }
end

local function player_unit_now()
    return managers.player and managers.player:player_unit()
end

local function get_player_unit()
    local ok, player_unit = pcall(player_unit_now)
    if not ok or not player_unit then return nil end
    if not check_alive(player_unit) then return nil end
    return player_unit
end

local function get_inventory(player_unit)
    if not check_alive(player_unit) then return nil end
    local ok, inventory = safe_method(player_unit, "inventory")
    if not ok or not inventory then return nil end
    return inventory
end

local function player_state_now()
    return managers.player and managers.player:current_state()
end

local function get_current_state()
    local ok, state = pcall(player_state_now)
    if not ok or not state then return nil end
    if type(state) == "table" then
        return state.name
    end
    return state
end

local function is_supported_state(state_name)
    return type(state_name) == "string" and state_name ~= "player_turret" and state_name ~= "turret"
end

local function clear_state()
    if not weapons._current_snapshot then return end
    weapons._current_snapshot = nil
    weapons._identity_refs = nil
    weapons._layout_cache = nil
    weapons._verify_ok_now = false
    -- The turret publishes into the personal HUD slots before the next render.
    -- Yield the owned cards, counters and selectors on the first invalidation.
    if check_alive(weapons._root) then safe_method(weapons._root, "set_visible", false) end
    local rt = kyohud.hud.runtime
    if rt and rt._manager == weapons._manager and rt._h5_release_group then
        rt:_h5_release_group("local_p_w")
        rt:_h5_release_group("local_p_w_tabs")
        rt:_h5_release_group("local_p_w_selector")
    end
end

local function collect_identity(player_unit, inventory, selections, manager)
    local units = {}
    local ammo_bases = {}
    for i = 1, 2 do
        local sd = selections[i]
        if sd and sd.unit and check_alive(sd.unit) then
            units[i] = sd.unit
            local b = get_weapon_base(sd.unit)
            if b then
                ammo_bases[i] = get_ammo_base_ref(b)
            end
        end
    end
    return {
        manager = manager,
        player = player_unit,
        inventory = inventory,
        unit1 = units[1],
        unit2 = units[2],
        ab1 = ammo_bases[1],
        ab2 = ammo_bases[2],
    }
end

local function build_snapshot(inventory)
    local ok, selections = safe_method(inventory, "available_selections")
    if not ok or type(selections) ~= "table" then
        return nil
    end

    local ok2, equipped_sel = safe_method(inventory, "equipped_selection")
    if not ok2 or type(equipped_sel) ~= "number" then
        equipped_sel = nil
    end

    local ok3, equipped_unit = safe_method(inventory, "equipped_unit")
    if not ok3 then
        equipped_unit = nil
    end

    if equipped_sel ~= 1 and equipped_sel ~= 2 then
        equipped_sel = nil
    end

    if not equipped_unit or not check_alive(equipped_unit) then
        equipped_sel = nil
    elseif equipped_sel then
        local sd = selections[equipped_sel]
        if not sd or sd.unit ~= equipped_unit then
            equipped_sel = nil
        end
    end

    local slots = {}
    for i = 1, 2 do
        local sd = selections[i]
        slots[i] = snapshot_slot(sd)
    end

    return {
        selected = equipped_sel,
        slots = slots,
    }
end

function weapons:refresh(manager)
    if manager ~= managers.hud then return end

    local player_unit = get_player_unit()
    if not player_unit then
        clear_state()
        return
    end

    local state_name = get_current_state()
    if not is_supported_state(state_name) then
        clear_state()
        return
    end

    local inventory = get_inventory(player_unit)
    if not inventory then
        clear_state()
        return
    end

    local ok_peek, selections_peek = safe_method(inventory, "available_selections")
    if not ok_peek or type(selections_peek) ~= "table" then
        clear_state()
        return
    end

    local new_refs = collect_identity(player_unit, inventory, selections_peek, manager)

    weapons._source_generation = weapons._source_generation or 0

    local identity_changed = not refs_equal(new_refs, weapons._identity_refs)

    local snapshot = build_snapshot(inventory)
    if not snapshot then
        clear_state()
        return
    end

    if identity_changed then
        weapons._source_generation = weapons._source_generation + 1
    end
    snapshot.source_generation = weapons._source_generation
    weapons._identity_refs = new_refs
    weapons._current_snapshot = snapshot
end

function weapons:get_snapshot()
    if not weapons._current_snapshot then
        return nil
    end

    local src = weapons._current_snapshot
    local detached_slots = {}
    for i = 1, 2 do
        local slot = src.slots[i]
        if slot then
            detached_slots[i] = {
                present = slot.present,
                weapon_id = slot.weapon_id,
                name_id = slot.name_id,
                current_clip = slot.current_clip,
                total_raw = slot.total_raw,
                max_clip = slot.max_clip,
                max_total = slot.max_total,
                reserve = slot.reserve,
                coherent = slot.coherent,
                fire_mode = slot.fire_mode,
                fire_mode_raw = slot.fire_mode_raw,
                alt_fire = slot.alt_fire,
                alt_known = slot.alt_known,
            }
        else
            detached_slots[i] = {present = false}
        end
    end

    return {
        selected = src.selected,
        slots = detached_slots,
        source_generation = src.source_generation,
    }
end

kyohud.hud._installed_hooks = kyohud.hud._installed_hooks or {}

local function install_hook(key, class, method, tag, fn)
    if kyohud.hud._installed_hooks[key] then return end
    local ct = type(class)
    if ct ~= "table" and ct ~= "userdata" then return end
    local ok_fn, fnv = pcall(function() return class[method] end)
    if not ok_fn or type(fnv) ~= "function" then return end
    Hooks:PostHook(class, method, tag, fn)
    kyohud.hud._installed_hooks[key] = true
end

local function try_refresh()
    local w = kyohud.hud.weapons
    if not w or type(w.refresh) ~= "function" then return end
    if not managers or not managers.hud then return end
    w:refresh(managers.hud)
end

local function is_player_panel(id)
    if not HUDManager then return false end
    local ok, pp = pcall(function() return HUDManager.PLAYER_PANEL end)
    if not ok then return false end
    return id == pp
end

function weapons:_mediates_ammo(entry)
    local S = kyohud.hud.perk_native_writes
    local installed = S and S._installed and S._installed[HUDTeammate]
    return installed and installed.crew_ammo and entry and entry._main_player == true
        and entry._id == HUDManager.PLAYER_PANEL and entry.set_ammo_amount_by_type == installed.crew_ammo
end

local function stock_ammo_relay()
    if not HUDManager or not Hooks or type(Hooks.GetFunction) ~= "function"
        or not debug or type(debug.getinfo) ~= "function" then return end
    local ok, fn = pcall(Hooks.GetFunction, Hooks, HUDManager, "set_teammate_ammo_amount")
    if not ok or type(fn) ~= "function" then return end
    local read, info = pcall(debug.getinfo, fn, "S")
    if read and info and type(info.source) == "string"
        and info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "") == "lib/managers/hudmanagerpd2" then
        return fn
    end
end

local function hud_hook(method, key)
    local relay = method == "set_teammate_ammo_amount" and stock_ammo_relay()
    install_hook(key, HUDManager, method, "kh_weapons_hud_" .. method, function(self, id, selection_index, ...)
        if self ~= managers.hud then return end
        if not is_player_panel(id) then return end
        if selection_index ~= 1 and selection_index ~= 2 then return end
        -- The stock relay calls exactly one teammate writer, then returns.
        -- A retained lease means that writer already reread both live guns.
        if relay then
            local rt = kyohud.hud.runtime
            local held = rt and rt._h5_groups and rt._h5_groups.local_p_w
            local entry = self._teammate_panels and self._teammate_panels[id]
            if held and not held._release_pending and held.manager == self and held.root_gen == rt._generation
                and weapons:_mediates_ammo(entry) and held.entry_panel == entry._panel
                and Hooks:GetFunction(HUDManager, method) == relay then return end
        end
        try_refresh()
    end)
end

if RequiredScript == "lib/managers/hudmanagerpd2" then
    hud_hook("set_teammate_ammo_amount", "weapons_set_teammate_ammo_amount")
    hud_hook("_set_teammate_weapon_selected", "weapons_set_teammate_weapon_selected")
    hud_hook("set_teammate_weapon_firemode", "weapons_set_teammate_weapon_firemode")
    -- hudmanagerpd2 requires HUDTeammate first. Hook the writer, not only
    -- the manager relay: direct calls and bitmap recreation also set visibility.
    if type(HUDTeammate) == "table" and type(Hooks.PreHook) == "function" then
        for _, method in ipairs({"set_weapon_firemode", "recreate_weapon_firemode", "set_weapon_firemode_burst"}) do
            local id = "kh_weapons_native_" .. method
            if type(HUDTeammate[method]) == "function" and not kyohud.hud._installed_hooks[id] then
                Hooks:PreHook(HUDTeammate, method, id .. "_pre", function(entry)
                    local rt = kyohud.hud.runtime
                    if rt then rt:_on_weapon_mode_write(entry, true) end
                end)
                Hooks:PostHook(HUDTeammate, method, id, function(entry)
                    local rt = kyohud.hud.runtime
                    if rt then rt:_on_weapon_mode_write(entry, false) end
                end)
                kyohud.hud._installed_hooks[id] = true
                if method == "set_weapon_firemode" then weapons._native_mode_writer = HUDTeammate[method] end
            end
        end
    end
end

local function inv_hook(method, key)
    local ok_cls, cls = pcall(function() return PlayerInventory end)
    if not ok_cls or not cls then return end
    install_hook(key, cls, method, "kh_weapons_inv_" .. method, function(self, ...)
        local ok_check, is_live = pcall(function()
            if not managers or not managers.player then return false end
            local pu = managers.player:player_unit()
            if not pu then return false end
            if not alive(pu) then return false end
            return self._unit == pu and pu:inventory() == self
        end)
        if not ok_check or not is_live then return end
        try_refresh()
    end)
end

if RequiredScript == "lib/units/beings/player/playerinventory" then
    inv_hook("add_unit", "weapons_add_unit")
    inv_hook("equip_selection", "weapons_equip_selection")
    inv_hook("unequip_selection", "weapons_unequip_selection")
    inv_hook("remove_selection", "weapons_remove_selection")
end

-- Presentation lifecycle --------------------------------------------------

local WROOT = "kyohud_weapons_panel"
local CNAMES = {"weapon_card1", "weapon_card2"}
local RW, RH = 360, 120
local CARD_GAP = 8
local CARD_PAD_X = 6
local CARD_COUNTER_GAP = 5
local UI = 0.05
local LKEYS = {"ky_hud_weapon_secondary", "ky_hud_weapon_primary"}
local MKEYS = {single="ky_hud_weapon_single", auto="ky_hud_weapon_auto", burst="ky_hud_weapon_burst", volley="ky_hud_weapon_volley"}
local AKEY = "ky_hud_weapon_alt"
local FALLBACKS = {
    ky_hud_weapon_secondary = "SECONDARY", ky_hud_weapon_primary = "PRIMARY",
    ky_hud_weapon_single = "SINGLE", ky_hud_weapon_auto = "AUTO",
    ky_hud_weapon_burst = "BURST", ky_hud_weapon_volley = "VOLLEY", ky_hud_weapon_alt = "ALT"
}

local function near(a, b)
    return type(a) == "number" and a == a and math.abs(a - b) <= 0.5
end

local function loc(k)
    local ok, l = pcall(function() return managers.localization end)
    if not ok or not l then return FALLBACKS[k] or k end
    local ok2, r = pcall(function() return l:text(k) end)
    return (ok2 and type(r)=="string" and r~="" and r~=k) and r or FALLBACKS[k] or k
end

local function btexts()
    local t = {}
    for _, k in ipairs(LKEYS) do t[k] = loc(k) end
    for m, k in pairs(MKEYS) do t[m] = loc(k) end
    t.alt = loc(AKEY)
    return t
end

function weapons:mount(manager)
    if kyohud.settings.enable_hud_foundation ~= true then return end
    if kyohud.settings.enable_weapons ~= true then return end
    if _G.IS_VR == true then return end
    local mgr = manager or self._manager
    if not mgr or mgr ~= managers.hud then return end
    self._manager = mgr
    local rt = kyohud.hud.runtime
    if not rt or not rt._mounted then return end
    local parent = rt._root_panel
    if not parent or not check_alive(parent) then return end
    if self._mounted and self._root and check_alive(self._root) and self._parent == parent then return end
    if self._root and not check_alive(self._root) then self._root = nil; self._cards = nil end
    local cs, ex = pcall(function() return parent:child(WROOT) end)
    if not cs then return end
    if cs and ex and check_alive(ex) then
        if self._root == ex then self._parent = parent; self._mounted = true; return end
        return
    end
    local wc = kyohud.hud.weapon_component
    if type(wc) ~= "table" or type(wc.new) ~= "function" then self._cards = nil; return end
    local rs, root = pcall(function() return parent:panel({name=WROOT,layer=1}) end)
    if not rs or not root then return end
    self._root = root; self._parent = parent; self._mounted = true
    local sep_ok, separator=pcall(function() return root:rect({name="separator",layer=2,color=Color(1,1,1)}) end)
    if not sep_ok or not separator then self:unmount();return end
    self._separator=separator
    local cards = {}
    for i = 1, 2 do
        local c = wc.new(root, CNAMES[i])
        if not c then
            self._cards = cards
            self:unmount()
            return
        end
        cards[i] = c
    end
    self._cards = cards
    self._texts = btexts()
    self:refresh(mgr)
    self:_apply()
    self:_render()
end

function weapons:unmount()
    if self._cards then
        for i = 1, #self._cards do if self._cards[i] then self._cards[i]:destroy() end end
        self._cards = nil
    end
    if self._root and check_alive(self._root) and self._parent and check_alive(self._parent) then
        pcall(function() self._parent:remove(self._root) end)
    end
    self._root = nil; self._parent = nil; self._mounted = false; self._layout_cache = nil
    self._separator=nil
    self._last_poll = nil
    self._last_mount_attempt = nil
    self._wua = 0
end

function weapons:_geom()
    if not self._parent or not check_alive(self._parent) then return nil end
    local wok, pw = safe_method(self._parent, "w")
    local hok, ph = safe_method(self._parent, "h")
    if not wok or not hok then return nil end
    if type(pw) ~= "number" or type(ph) ~= "number" or pw <= 0 or ph <= 0 then return nil end
    local L = kyohud.hud.layout
    if not L or type(L.resolve) ~= "function" then return nil end
    local settings = kyohud.settings
    return L.local_loadout(pw,ph,settings.hud_scale or 1,settings.enable_player and settings.enable_equipment)
end

local function separator_white(p)
    local c=p:color()
    return c and c.r==1 and c.g==1 and c.b==1
end

local function separator_alpha(p)
    local a=p:alpha()
    return type(a)=="number" and math.abs(a-.12)<=.001
end

local function sync_separator(p, x, g)
    if not check_alive(p) then return end
    local y,w,h=(g.joined and 8 or 12)*g.e,g.e,g.h-(g.joined and 20 or 22)*g.e
    if p:x()~=x or p:y()~=y or p:w()~=w or p:h()~=h then p:set_shape(x,y,w,h) end
    if not separator_white(p) then p:set_color(Color(1,1,1)) end
    if not separator_alpha(p) then p:set_alpha(.12) end
    if not p:visible() then p:set_visible(true) end
end

function weapons:_apply()
    if not self._root or not check_alive(self._root) then return end
    local g = self:_geom()
    if not g then self._layout_cache = nil; return end
    local _, x = safe_method(self._root, "x")
    local _, y = safe_method(self._root, "y")
    local _, w = safe_method(self._root, "w")
    local _, h = safe_method(self._root, "h")
    if not near(x, g.x) or not near(y, g.y) or not near(w, g.w) or not near(h, g.h) then
        safe_method(self._root, "set_shape", g.x, g.y, g.w, g.h)
    end
    local snap=self._current_snapshot
    if not snap or not snap.slots or not self._cards then self._layout_cache=nil;return end
    local selected=snap.selected==2 and 2 or 1

    local texts=self._texts or btexts()
    local widths={}
    for i=1,2 do
        local slot=snap.slots[i] or {}
        self._cards[i]._compact_selected=i==selected
        self._cards[i]._short_band=g.joined
        widths[i]=self._cards[i]:preferred_width(slot,i==selected,texts,g.e)
        if not widths[i] then self._layout_cache=nil;return end
    end
    local natural={widths[1],widths[2]}
    local eq=kyohud.hud.equipment
    local reserve=kyohud.settings.enable_equipment and eq and eq._required_width or 0
    if eq and eq._required_scale and eq._required_scale~=g.e then reserve=reserve*g.e/eq._required_scale end
    local used=g.w-g.trailing-reserve-g.gutter
    local budget=used-g.inset-CARD_GAP*g.e
    local sum=widths[1]+widths[2]
    if sum<=0 or budget<=0 then self._layout_cache=nil;return end
    -- Generous padding first: 12e per card (6e each side). When two
    -- deployables leave less room, give the padding back before fitting only
    -- the active magazine against its measured capacity.
    local pad_total=2*CARD_PAD_X*g.e
    local trim=math.max(0,(sum-budget)/2)
    if trim>pad_total then
        local active=self._cards[selected]
        local other=3-selected
        local idle=self._cards[other]
        self._cards[selected]._compact_pad=0
        self._cards[other]._compact_pad=0
        widths[other]=math.max(idle._compact_clip_w,idle._compact_reserve_w)
        widths[selected]=budget-widths[other]
        local available=widths[selected]-CARD_COUNTER_GAP*g.e-active._compact_reserve_w
        local ratio=available/active._compact_clip_w
        if ratio<.5 or ratio>=1 or widths[selected]<active._compact_badge_w then self._layout_cache=nil;return end
        active._compact_clip_scale=ratio
        active._compact_clip_w=available
    elseif trim>0 then
        local newpad=math.max(0,CARD_PAD_X-trim/(2*g.e))
        for i=1,2 do
            widths[i]=widths[i]-trim
            self._cards[i]._compact_pad=newpad
        end
    else
        for i=1,2 do
            local scaled=widths[i]*(budget/sum)
            local extra=scaled-natural[i]
            widths[i]=scaled
            self._cards[i]._compact_pad=CARD_PAD_X+math.max(0,extra/(2*g.e))
        end
    end
    for i=1,2 do
        local c=self._cards[i]
        local min_w
        if i==selected then
            min_w=math.max(c._compact_clip_w+CARD_COUNTER_GAP*g.e+c._compact_reserve_w,c._compact_badge_w)
        else
            min_w=math.max(c._compact_clip_w,c._compact_reserve_w)
        end
        if widths[i]+.001<min_w then self._layout_cache=nil;return end
    end
    self._used_width=used
    self._separator_x=g.inset+widths[2]+(CARD_GAP-1)*g.e/2
    self._layout_cache = g
    pcall(sync_separator,self._separator,self._separator_x,g)
    for i = 1, 2 do
        local left=i==2 and g.inset or g.inset+CARD_GAP*g.e+widths[2]
        local c=self._cards[i]
        local top,h=(g.joined and 8 or 12)*g.e,g.h-(g.joined and 20 or 22)*g.e
        -- render still reads and repairs the actual widget bounds each pass.
        if c._x~=left or c._y~=top or c._w~=widths[i] or c._h~=h then c:layout(left,top,widths[i],h) end
    end
end

local function sync_visibility(root, valid)
    if root:visible() ~= valid then root:set_visible(valid) end
end

local function separator_matches(self, lc)
    local p=self._separator
    return check_alive(p) and p:visible() and near(p:x(),self._separator_x)
        and near(p:y(),(lc.joined and 8 or 12)*lc.e) and near(p:w(),lc.e) and near(p:h(),lc.h-(lc.joined and 20 or 22)*lc.e)
        and separator_white(p) and separator_alpha(p)
end

-- HUDTeammate recolours both texts, even on an inactive gun. Bracket only
-- that synchronous call, on the two leaves already leased by this player.
-- Never obtain ownership here: acquisition belongs to the H5 coordinator.
local function ammo_child(parent, name)
    if not check_alive(parent) then return end
    local p = parent:child(name)
    if check_alive(p) and p:parent() == parent then return p end
end

local function ammo_pair(entry, kind, with_bg)
    local player = ammo_child(entry._panel, "player")
    if not player or player ~= entry._player_panel then return end
    local slots = ammo_child(player, "weapons_panel")
    local panel = ammo_child(slots, kind == "primary" and "primary_weapon_panel" or "secondary_weapon_panel")
    return panel, ammo_child(panel, "ammo_clip"), ammo_child(panel, "ammo_total"),
        with_bg and ammo_child(panel, "bg")
end

local function ammo_current(rt, state, entry)
    local mgr = rt._manager
    return rt == kyohud.hud.runtime and mgr and mgr == managers.hud and state.manager == mgr
        and mgr._teammate_panels and mgr._teammate_panels[HUDManager.PLAYER_PANEL] == entry
        and state.entry_panel == entry._panel and state.root_gen == rt._generation
        and rt._h5_groups and rt._h5_groups.local_p_w == state and not state._release_pending
        and state.property == "alpha" and weapons._manager == mgr and weapons._mounted
end

local function ammo_exposed(rt, root)
    local parent, hud = rt._root_panel, rt._parent_panel
    return check_alive(root) and check_alive(parent) and check_alive(hud)
        and root:parent() == parent and parent:parent() == hud
        and root:visible() and root:alpha() == 1 and parent:visible() and parent:alpha() == 1
        and hud:visible() and (sanitize_number(hud:alpha()) or 0) > 0
end

local function ammo_refusal(rt, state, entry, kind, conflict)
    if not rt._h5_groups or rt._h5_groups.local_p_w ~= state then return end
    if conflict then
        weapons._ammo_conflict = {entry = entry, kind = kind, leaf = conflict, generation = state.root_gen}
    end
    weapons._verify_ok_now = false
    if check_alive(weapons._root) then safe_method(weapons._root, "set_visible", false) end
    rt:_h5_release_group("local_p_w")
    rt:_h5_release_group("local_p_w_tabs")
    rt:_h5_release_group("local_p_w_selector")
end

local function foreign_alpha(nv, state, leaf, after)
    if not leaf or not check_alive(leaf) or nv:_held_native_alpha(state.owner, state.generation, leaf) == nil then return end
    local a = nv:_read_value(leaf, "alpha")
    if a and a ~= 0 and not (after and a == 1) then return leaf end
end

-- A write outside the bracket cannot be attributed to HUDTeammate. Resolve
-- only on a failed renewal, before the service releases the old records.
function weapons:_ammo_lease_failed(rt, state, nv)
    local entries = state.manager._teammate_panels
    local entry = entries and entries[HUDManager.PLAYER_PANEL]
    if not self:_mediates_ammo(entry) or not ammo_current(rt, state, entry) then return end
    for i = 1, 2 do
        local kind = i == 1 and "secondary" or "primary"
        local ok, _, a, b, bg = pcall(ammo_pair, entry, kind, true)
        local leaf = ok and (foreign_alpha(nv, state, a) or foreign_alpha(nv, state, b) or foreign_alpha(nv, state, bg))
        if leaf then
            self._ammo_conflict = {entry = entry, kind = kind, leaf = leaf, background = leaf == bg, generation = state.root_gen}
            return
        end
    end
end

function weapons:_sync_ammo(rt, entry, kind, capacity, clip, total, maximum)
    local snap = self._current_snapshot
    local slot = snap and snap.slots[kind == "secondary" and 1 or 2]
    if not slot or not snap.selected or not slot.present or not slot.coherent
        or not slot.reserve or not slot.max_clip or slot.current_clip ~= clip or slot.total_raw ~= total
        or slot.max_clip ~= capacity or slot.max_total ~= maximum or not self._layout_cache
        or not ammo_exposed(rt, self._root) then return false end
    self._verify_ok_now = false
    self:_apply()
    self:_render()
    return self._verify_ok_now and self._current_snapshot == snap and ammo_exposed(rt, self._root)
end

local function finish_ammo(rt, state, nv, entry, kind, capacity, clip, total, maximum, panel, a, b, ok, ...)
    if ammo_current(rt, state, entry) then
        -- Even a throwing native writer can follow a successful reload. Keep
        -- the fresh tuple for the next presentation, not the next rescue poll.
        weapons:refresh(state.manager)
        local valid, shown = false, false
        if ok and select(1, ...) ~= false and a and b and rt._mounted and not rt._disabled and not rt._freeflight
            and not _G.IS_VR and kyohud.settings.enable_hud_foundation and kyohud.settings.enable_weapons then
            valid, shown = pcall(weapons._sync_ammo, weapons, rt, entry, kind, capacity, clip, total, maximum)
        end
        local found, same, first, second = pcall(ammo_pair, entry, kind)
        if not valid or not shown or not found or same ~= panel or first ~= a.object or second ~= b.object
            or not ammo_current(rt, state, entry) or nv ~= kyohud.hud.native_visibility
            or not nv:_finish_native_color(a, nil, 1) or not nv:_finish_native_color(b, nil, 1) then
            local conflict = found and nv and (foreign_alpha(nv, state, first, true) or foreign_alpha(nv, state, second, true))
            ammo_refusal(rt, state, entry, kind, conflict)
        else
            -- The two cards share one root. The other gun may have been
            -- exposed between updates; never take that for a stock recolour.
            for _, leaf in ipairs(state.targets) do
                if leaf ~= first and leaf ~= second and not nv:_begin_native_color(state.owner, state.generation, leaf) then
                    weapons:_ammo_lease_failed(rt, state, nv)
                    ammo_refusal(rt, state, entry, kind)
                    break
                end
            end
        end
    end
    if not ok then error((...), 0) end
    return ...
end

function weapons:_native_ammo_write(rt, state, native, stock, entry, kind, capacity, clip, total, maximum, ...)
    local supplied = ...
    if not ammo_current(rt, state, entry) then
        return native(entry, kind, capacity, clip, total, maximum, ...)
    end
    local found, panel, first, second = pcall(ammo_pair, entry, kind)
    if supplied and (not found or supplied ~= panel) then
        return native(entry, kind, capacity, clip, total, maximum, ...)
    end
    local nv = kyohud.hud.native_visibility
    local a = found and nv and first and nv:_begin_native_color(state.owner, state.generation, first)
    local b = found and nv and second and nv:_begin_native_color(state.owner, state.generation, second)
    if not a or not b or not stock then
        local conflict = found and nv and (not stock and first or foreign_alpha(nv, state, first) or foreign_alpha(nv, state, second))
        ammo_refusal(rt, state, entry, kind, conflict)
        return native(entry, kind, capacity, clip, total, maximum, ...)
    end
    return finish_ammo(rt, state, nv, entry, kind, capacity, clip, total, maximum, panel, a, b,
        pcall(native, entry, kind, capacity, clip, total, maximum, ...))
end

function weapons:_render()
    local runtime = kyohud.hud.runtime
    if runtime and runtime._civilian_gear and runtime:_gear_hidden(HUDManager.PLAYER_PANEL) then
        self._verify_ok_now = false
        if check_alive(self._root) then pcall(sync_visibility, self._root, false) end
        return
    end
    local conflict = self._ammo_conflict
    if conflict then
        local rt = kyohud.hud.runtime
        local entries = self._manager and self._manager._teammate_panels
        if rt and rt._generation == conflict.generation and entries and entries[HUDManager.PLAYER_PANEL] == conflict.entry then
            local ok, _, a, b, bg = pcall(ammo_pair, conflict.entry, conflict.kind, conflict.background)
            if not ok or not a or not b or conflict.leaf == a or conflict.leaf == b
                or (conflict.background and (not bg or conflict.leaf == bg)) then
                self._verify_ok_now = false
                if check_alive(self._root) then safe_method(self._root, "set_visible", false) end
                return
            end
        end
        self._ammo_conflict = nil
    end
    local snap = weapons._current_snapshot
    if not self._layout_cache or not snap or not snap.slots then
        if self._root and check_alive(self._root) then safe_method(self._root, "set_visible", false) end
        return
    end
    if not self._cards then return end
    local texts = self._texts or btexts()
    for i = 1, 2 do
        local slot = snap.slots[i] or {present=false}
        if self._cards[i] then self._cards[i]:render(slot, snap.selected==i, texts, i) end
    end
    local valid = self:verify()
    if self._root and check_alive(self._root) then
        pcall(sync_visibility, self._root, valid)
    end
end

function weapons:verify()
    -- quality split approved 2026-11-10
    self._verify_ok_now = false
    if not self._mounted or not self._root or not check_alive(self._root) then return false end
    if not self._layout_cache then return false end
    local lc = self._layout_cache
    local ok_x, ax = safe_method(self._root, "x")
    local ok_y, ay = safe_method(self._root, "y")
    local ok_w, aw = safe_method(self._root, "w")
    local ok_h, ah = safe_method(self._root, "h")
    if not ok_x or not ok_y or not ok_w or not ok_h then return false end
    if not near(ax, lc.x) or not near(ay, lc.y) or not near(aw, lc.w) or not near(ah, lc.h) then return false end
    local sep_ok, sep_valid = pcall(separator_matches, self, lc)
    if not sep_ok or not sep_valid then return false end
    if not self._cards or #self._cards ~= 2 then return false end
    for i = 1, 2 do
        if not self._cards[i] then return false end
        if type(self._cards[i].verify) ~= "function" then return false end
        if not self._cards[i]:verify() then return false end
    end
    -- quality split approved 2026-11-10
    self._verify_ok_now = true
    return true
end

function weapons:refresh_settings(manager)
    if kyohud.settings.enable_hud_foundation == true and kyohud.settings.enable_weapons == true and _G.IS_VR ~= true then
        if not self._mounted or not self._root or not check_alive(self._root) then self:mount(manager); return end
        self:refresh(manager or self._manager)
        self._texts = btexts()
        self:_apply()
        self:_render()
    else
        if self._mounted or self._root then self:unmount() end
    end
end

function weapons:rebuild(manager)
    self:unmount(); self:mount(manager)
end

function weapons:on_heist_start(manager)
    if not (manager or self._manager) then return end
    self._manager = manager or self._manager
    clear_state()
end

function weapons:destroy(manager)
    if manager and self._manager and manager ~= self._manager then return end
    self:unmount(); self._manager = nil
end

function weapons:update(manager, t, dt)
    -- quality split approved 2026-11-10
    self._update_ran_now = false
    self._verify_ok_now = false
    if manager ~= managers.hud then return end
    if type(t) ~= "number" or t ~= t or t == math.huge or t == -math.huge then return end
    if kyohud.settings.enable_hud_foundation ~= true or kyohud.settings.enable_weapons ~= true or _G.IS_VR == true then
        if self._mounted or self._root then self:unmount() end
        return
    end
    if self._mounted and self._root and not check_alive(self._root) then
        self._root = nil; self._cards = nil; self._parent = nil; self._mounted = false; self._layout_cache = nil
    end
    if not self._mounted then
        if self._last_mount_attempt ~= nil and t >= self._last_mount_attempt
            and t - self._last_mount_attempt < 0.5 then return end
        self:mount(manager or self._manager)
        self._last_mount_attempt = t
    end
    if not self._mounted then return end
    self._wua = (self._wua or 0) + (dt or 0)
    if self._wua < UI then return end
    self._wua = 0
    -- quality split approved 2026-11-10: main block ran, not a throttle return.
    self._update_ran_now = true
    if type(t) ~= "number" or t ~= t then return end
    if self._last_poll == nil or t < self._last_poll or t - self._last_poll >= 0.5 then
        self._last_poll = t
        self:refresh(manager or self._manager)
    end
    if self._root and check_alive(self._root) and self._parent and check_alive(self._parent) then
        self:_apply()
        self:_render()
    end
end
