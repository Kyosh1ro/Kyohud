kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then Kyosh1roHUD = kyohud end

kyohud.hud = kyohud.hud or {}

local ACT = kyohud.hud.actors or {}
kyohud.hud.actors = ACT

ACT._store = ACT._store or {}
local _reg = ACT._store

ACT._mgr = ACT._mgr
ACT._local_unit = ACT._local_unit
ACT._local_unit_id = ACT._local_unit_id

local _slot_panels = ACT._slot_panels or {}
ACT._slot_panels = _slot_panels

local _unit_tokens = ACT._unit_tokens
if not _unit_tokens then
    _unit_tokens = setmetatable({}, {__mode = "k"})
    ACT._unit_tokens = _unit_tokens
end
local _next_unit_token = ACT._next_unit_token or 1

local _mgr_txn_depth = ACT._mgr_txn_depth
if not _mgr_txn_depth then
    _mgr_txn_depth = setmetatable({}, {__mode = "k"})
    ACT._mgr_txn_depth = _mgr_txn_depth
end

local _crew_entries = ACT._crew_entries or {}
ACT._crew_entries = _crew_entries
local _crew_identity_tokens = ACT._crew_identity_tokens or {}
ACT._crew_identity_tokens = _crew_identity_tokens
local _crew_next_token = ACT._crew_next_token or 1
local _crew_source_session = ACT._crew_source_session
local _crew_source_criminals = ACT._crew_source_criminals
local _crew_source_mgr = ACT._crew_source_mgr
local _crew_poll_deadline = ACT._crew_poll_deadline

local _crew_by_peer_id = ACT._crew_by_peer_id or {}
ACT._crew_by_peer_id = _crew_by_peer_id

local _slot_color_explicit = ACT._slot_color_explicit or {}
ACT._slot_color_explicit = _slot_color_explicit

local _pm_published = ACT._pm_published
if not _pm_published then
    _pm_published = {
        deployable = {},
        cable_ties = {},
        grenade = {},
        ammo = {},
    }
    ACT._pm_published = _pm_published
end

local REQUIRED_CONTEXT = "lib/managers/hudmanagerpd2"

local function finite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function capture_num(t, k)
    local v = t[k]
    if type(v) == "number" then return v end
    return nil
end

local function build_entry(cur, tot)
    local cur_ok = finite(cur)
    local tot_ok = finite(tot) and tot > 0
    local valid = cur_ok and tot_ok
    local ratio = nil
    if valid then
        ratio = cur / tot
        if ratio < 0 then ratio = 0.0 end
        if ratio > 1 then ratio = 1.0 end
    end
    return {current = cur, total = tot, ratio = ratio, valid = valid}
end

local function capture_bar(data)
    if type(data) ~= "table" then return nil end
    local cur = capture_num(data, "current")
    local tot = capture_num(data, "total")
    if cur == nil and tot == nil then return nil end
    return build_entry(cur, tot)
end

local function player_panel_slot()
    if type(HUDManager) == "table" then
        return HUDManager.PLAYER_PANEL
    end
    return nil
end

local function safe_get(fn, ...)
    local ok, val = pcall(fn, ...)
    if ok then return val end
    return nil
end

local function read_field(obj, key)
    return obj[key]
end

-- Keep lookup and invocation inside a single guard. An actual nil result
-- is distinct from a missing method or a failed engine call.
local function invoke(obj, key, ...)
    local fn = obj[key]
    if type(fn) ~= "function" then return nil, false end
    return fn(obj, ...), true
end

local function safe_invoke(obj, method_name, ...)
    if type(obj) ~= "table" and type(obj) ~= "userdata" then
        return nil, false
    end
    local ok, result, called = pcall(invoke, obj, method_name, ...)
    if ok then return result, called end
    return nil, false
end

local function get_panel(mgr, i)
    if type(mgr) ~= "table" then return nil end
    if type(mgr._teammate_panels) ~= "table" then return nil end
    return mgr._teammate_panels[i]
end

-- HUDTeammate:set_ammo_amount_by_type tests the real count, not the
-- zero-padded string. The second warning can change with identical reserve.
local function ammo_band(n, capacity, divisor)
    if not finite(n) or n < 0 then return end
    if n == 0 then return "empty" end
    if finite(capacity) and capacity >= 0 and n <= math.floor(capacity / divisor + .5) then return "low" end
end

local function alt_clip_visible(entry, selection)
    local player = entry._player_panel
    if not alive(player) then return end
    local weapons = player:child("weapons_panel")
    if not alive(weapons) or weapons:parent() ~= player then return end
    local weapon = weapons:child(selection == 1 and "secondary_weapon_panel" or "primary_weapon_panel")
    if not alive(weapon) or weapon:parent() ~= weapons then return end
    local clip = weapon:child("ammo_clip")
    if alive(clip) and clip:parent() == weapon then return clip:visible() end
end

function ACT:ammo_warnings(ammo, slot, selection)
    if not ammo then return end
    local clip = ammo_band(ammo.current_clip, ammo.max_clip, 4)
    local total = ammo.total_raw
    local entry = get_panel(managers and managers.hud, slot)
    if entry and entry._alt_ammo and (selection == 1 or selection == 2) then
        -- Alpha may have been leased by us. The game tests local visibility
        -- only; don't substitute the local player's preference for a peer.
        local ok, visible = pcall(alt_clip_visible, entry, selection)
        if not ok or type(visible) ~= "boolean" then return clip, nil, false end
        if visible then total = ammo.reserve end
    end
    return clip, ammo_band(total, ammo.max_clip, 2), true
end

local function resolve_provenance(panel)
    if type(panel) ~= "table" then return "unknown" end
    if panel._ai == true then return "bot" end
    if type(panel._peer_id) == "number" then return "network_quantized" end
    return "unknown"
end

local function snapshot_color(src)
    if type(src) ~= "table" and type(src) ~= "userdata" then
        return nil
    end
    local r = safe_get(read_field, src, "r")
    local g = safe_get(read_field, src, "g")
    local b = safe_get(read_field, src, "b")
    if type(r) ~= "number" or not finite(r) or r < 0 or r > 1 then return nil end
    if type(g) ~= "number" or not finite(g) or g < 0 or g > 1 then return nil end
    if type(b) ~= "number" or not finite(b) or b < 0 or b > 1 then return nil end
    return {r = r, g = g, b = b, a = 1}
end

local function resolve_native_color(color_id)
    if not finite(color_id) then return nil end
    if color_id < 1 or color_id ~= math.floor(color_id) then return nil end
    local colors = safe_get(function()
        return tweak_data.chat_colors
    end)
    if type(colors) ~= "table" then return nil end
    local col = colors[color_id]
    if col == nil then
        col = colors[#colors]
    end
    if col == nil then return nil end
    return snapshot_color(col)
end

local function resolve_color_for_id(peer_id, is_ai)
    if is_ai then
        local mp = safe_get(function()
            return tweak_data.max_players
        end)
        if type(mp) == "number" and finite(mp) then
            return resolve_native_color(mp + 1)
        end
        return nil
    end
    if type(peer_id) == "number" then
        return resolve_native_color(peer_id)
    end
    return nil
end

local function read_panel_identity(panel)
    if type(panel) ~= "table" then return nil, false end
    local peer_id = nil
    if type(panel._peer_id) == "number" then peer_id = panel._peer_id end
    local ai = (panel._ai == true)
    return peer_id, ai
end

local function resolve_unit_token(unit)
    if not unit then return nil end
    local tok = _unit_tokens[unit]
    if tok then return tok end
    tok = _next_unit_token
    _next_unit_token = _next_unit_token + 1
    ACT._next_unit_token = _next_unit_token
    _unit_tokens[unit] = tok
    return tok
end

local function player_unit()
    local pm = managers and managers.player
    if not pm then return nil end
    return pm:player_unit()
end

local function resolve_local_unit()
    local unit = safe_get(player_unit)
    if unit and alive(unit) then
        return unit
    end
    return nil
end

local function local_peer_identity()
    if type(managers) ~= "table" or type(managers.network) ~= "table" then return nil end
    local session = managers.network:session()
    if type(session) ~= "table" then return nil end
    local peer = session:local_peer()
    if type(peer) == "table" then return peer:id(), peer, session end
end

local function resolve_local_peer_id()
    local ok, id, peer, session = pcall(local_peer_identity)
    if ok and type(id) == "number" then return id, peer, session end
end

local function unit_live(unit)
    return alive(unit)
end

local function collect_equipped_weapon(unit)
    local unit_alive = safe_get(unit_live, unit)
    if not unit_alive then return nil end

    local inventory = safe_invoke(unit, "inventory")
    if type(inventory) ~= "table" and type(inventory) ~= "userdata" then
        return nil
    end

    local equipped_selection = safe_invoke(inventory, "equipped_selection")
    if type(equipped_selection) ~= "number" then return nil end
    if equipped_selection ~= 1 and equipped_selection ~= 2 then return nil end

    local equipped_unit = safe_invoke(inventory, "equipped_unit")
    if not equipped_unit then return nil end
    local eq_alive = safe_get(unit_live, equipped_unit)
    if not eq_alive then return nil end

    local unit_by_sel = safe_invoke(inventory, "unit_by_selection", equipped_selection)
    if unit_by_sel ~= equipped_unit then return nil end

    local base = safe_invoke(equipped_unit, "base")
    if type(base) ~= "table" and type(base) ~= "userdata" then
        return nil
    end

    local weapon_id = safe_invoke(base, "get_name_id")
    if type(weapon_id) ~= "string" then return nil end

    local name_id = nil
    local wtd = safe_invoke(base, "weapon_tweak_data")
    if type(wtd) == "table" then
        local wtd_name = wtd.name_id
        if type(wtd_name) == "string" then
            name_id = wtd_name
        end
    end

    local weapon_unit_id = resolve_unit_token(equipped_unit)

    return {
        selection_index = equipped_selection,
        weapon_id = weapon_id,
        name_id = name_id,
        unit_id = weapon_unit_id,
        _unit = equipped_unit,
    }
end

local function _snapshot_equality(a, b)
    if a == b then return true end
    if type(a) ~= "table" or type(b) ~= "table" then return false end
    for k, v in pairs(a) do
        if b[k] ~= v then return false end
    end
    for k, _ in pairs(b) do
        if a[k] == nil then return false end
    end
    return true
end

local function _snapshot_shallow(t)
    if type(t) ~= "table" then return t end
    local copy = {}
    for k, v in pairs(t) do
        copy[k] = v
    end
    return copy
end

local function read_registry(pm, key)
    local data = pm._global
    return data and data[key]
end

local function _resolve_pm_context(channel)
    local session = safe_get(function()
        if type(managers) ~= "table" or type(managers.network) ~= "table" then
            return nil
        end
        return managers.network:session()
    end)
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    local registry_source = nil
    if type(pm) == "table" or type(pm) == "userdata" then
        if channel == "deployable" then
            registry_source = safe_get(read_registry, pm, "synced_deployables")
        elseif channel == "cable_ties" then
            registry_source = safe_get(read_registry, pm, "synced_cable_ties")
        elseif channel == "grenade" then
            registry_source = safe_get(read_registry, pm, "synced_grenades")
        elseif channel == "ammo" then
            registry_source = safe_get(read_registry, pm, "synced_ammo_info")
        end
    end
    return session, pm, registry_source
end

local function _qualify_pm_publication(channel, peer_id, peer_obj, current_data, certified)
    if type(peer_id) ~= "number" then return false, false end
    if current_data == nil then return false, false end
    local session, pm, registry_source = _resolve_pm_context(channel)
    local tracker = _pm_published[channel]
    if not tracker then return false, false end
    local slot_key = peer_id
    local prev = tracker[slot_key]
    local context_matches = prev ~= nil
        and prev.session == session
        and prev.pm == pm
        and prev.registry_source == registry_source
        and prev.peer_obj == peer_obj
    if channel == "ammo" and certified then
        local base_peer = math.floor(peer_id / 1000)
        local selection = peer_id % 1000
        local registry_record = nil
        if type(registry_source) == "table" then
            registry_record = registry_source[base_peer]
            if selection == 1 or selection == 2 then
                registry_record = type(registry_record) == "table" and registry_record[selection] or nil
            end
        end
        if registry_record ~= current_data then return false, context_matches end
    end
    local data_snapshot = channel ~= "ammo" and _snapshot_shallow(current_data) or nil
    if not prev then
        tracker[slot_key] = {
            session = session,
            peer_obj = peer_obj,
            pm = pm,
            registry_source = registry_source,
            data = data_snapshot,
            record = current_data,
        }
        return true, context_matches
    end
    if certified then
        prev.session = session
        prev.peer_obj = peer_obj
        prev.pm = pm
        prev.registry_source = registry_source
        prev.data = data_snapshot
        prev.record = current_data
        return true, context_matches
    end
    if prev.session ~= session then return false end
    if prev.pm ~= pm then return false end
    if prev.registry_source ~= registry_source then return false end
    if prev.peer_obj ~= peer_obj then
        if prev.record == current_data then
            return false
        end
        prev.session = session
        prev.peer_obj = peer_obj
        prev.pm = pm
        prev.registry_source = registry_source
        prev.data = data_snapshot
        prev.record = current_data
        return true
    end
    prev.data = data_snapshot
    prev.record = current_data
    return true
end

local function _clear_pm_published_for_peer(peer_id)
    if type(peer_id) ~= "number" then return end
    for _, channel in pairs({"deployable", "cable_ties", "grenade", "ammo"}) do
        local tracker = _pm_published[channel]
        if tracker then
            local keys_to_clear = {}
            for k, v in pairs(tracker) do
                if type(k) == "number" and k == peer_id then
                    keys_to_clear[#keys_to_clear + 1] = k
                elseif type(v) == "table" and v.peer_id == peer_id then
                    keys_to_clear[#keys_to_clear + 1] = k
                end
            end
            for _, k in ipairs(keys_to_clear) do
                tracker[k] = nil
            end
        end
    end
end

local function collect_human_ammo(peer_id, selection_index, ammo_unknown, peer_obj, certified, existing_projection)
    if ammo_unknown then return nil end
    if type(peer_id) ~= "number" then return nil end
    if type(selection_index) ~= "number" then return nil end
    if selection_index ~= 1 and selection_index ~= 2 then return nil end

    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if type(pm) ~= "table" and type(pm) ~= "userdata" then return nil end

    local synced = safe_invoke(pm, "get_synced_ammo_info", peer_id)
    if type(synced) ~= "table" then return nil end

    local sel_data = synced[selection_index]
    if type(sel_data) ~= "table" then return nil end

    local context_matches = false
    if peer_obj ~= nil then
        local accepted, context = _qualify_pm_publication("ammo", peer_id * 1000 + selection_index, peer_obj, sel_data, certified)
        if not accepted then return nil end
        context_matches = context
    end

    local max_clip = capture_num(sel_data, 1)
    if max_clip ~= nil and (not finite(max_clip) or max_clip < 0) then
        max_clip = nil
    end

    local current_clip = capture_num(sel_data, 2)
    if current_clip ~= nil and (not finite(current_clip) or current_clip < 0) then
        current_clip = nil
    end

    local total_raw = capture_num(sel_data, 3)
    if total_raw ~= nil and (not finite(total_raw) or total_raw < 0) then
        total_raw = nil
    end

    local max_total = capture_num(sel_data, 4)
    if max_total ~= nil and (not finite(max_total) or max_total < 0) then
        max_total = nil
    end

    if context_matches and type(existing_projection) == "table"
        and existing_projection.max_clip == max_clip
        and existing_projection.current_clip == current_clip
        and existing_projection.total_raw == total_raw
        and existing_projection.max == max_total then
        return existing_projection
    end

    local reserve = nil
    if current_clip ~= nil and total_raw ~= nil then
        local diff = total_raw - current_clip
        if diff > 0 then
            reserve = diff
        else
            reserve = 0
        end
    end

    return {
        max_clip = max_clip,
        current_clip = current_clip,
        total_raw = total_raw,
        max = max_total,
        reserve = reserve,
        provenance = "network_synced",
    }
end

local function digest_to_number(value)
    if type(value) == "number" then
        if finite(value) then return value end
        return nil
    end
    local app = safe_get(function() return Application end)
    if not app then return nil end
    local result, called = safe_invoke(app, "digest_value", value, false)
    if not called then return nil end
    if type(result) == "number" and finite(result) then return result end
    return nil
end

local function resolve_deployable_name_id(dep_id)
    if type(dep_id) ~= "string" or dep_id == "" then return nil end
    local eq_td = safe_get(function()
        if type(tweak_data) ~= "table" then return nil end
        return tweak_data.equipments
    end)
    if type(eq_td) ~= "table" then return nil end
    local entry = eq_td[dep_id]
    if type(entry) ~= "table" then return nil end
    local text_id = entry.text_id
    if type(text_id) == "string" then return text_id end
    return nil
end

local function resolve_projectile_meta(gren_id)
    if type(gren_id) ~= "string" or gren_id == "" then return nil end
    local proj = safe_get(function()
        if type(tweak_data) ~= "table" then return nil end
        if type(tweak_data.blackmarket) ~= "table" then return nil end
        return tweak_data.blackmarket.projectiles
    end)
    if type(proj) ~= "table" then return nil end
    local entry = proj[gren_id]
    if type(entry) ~= "table" then return nil end
    local name_id = nil
    if type(entry.name_id) == "string" then name_id = entry.name_id end
    local kind = nil
    local ability = entry.ability
    if ability == true then
        kind = "ability"
    elseif type(ability) == "string" and ability ~= "" then
        kind = "ability"
    elseif entry.throwable == true or entry.is_a_grenade == true then
        kind = "throwable"
    end
    return {name_id = name_id, kind = kind}
end

local function collect_human_equipment(peer_id, peer_obj, certified)
    if type(peer_id) ~= "number" then return nil end
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if type(pm) ~= "table" and type(pm) ~= "userdata" then return nil end

    local result = nil

    local dep_data, dep_ok = safe_invoke(pm, "get_synced_deployable_equipment", peer_id)
    if dep_ok and type(dep_data) == "table" then
        local dep_qualified = true
        if peer_obj ~= nil then
            dep_qualified = _qualify_pm_publication("deployable", peer_id, peer_obj, dep_data, certified == "deployable")
        end
        if dep_qualified then
            local dep_id = nil
            if type(dep_data.deployable) == "string" and dep_data.deployable ~= "" then
                dep_id = dep_data.deployable
            end
            local amt_num = nil
            local raw_amt = dep_data.amount
            if finite(raw_amt) and raw_amt >= 0 then
                amt_num = raw_amt
            end
            if dep_id and amt_num ~= nil then
                local name_id = resolve_deployable_name_id(dep_id)
                result = result or {}
                result.deployable = {id = dep_id, amount = amt_num, name_id = name_id}
            end
        end
    end

    local cable_data, cable_ok = safe_invoke(pm, "get_synced_cable_ties", peer_id)
    if cable_ok and type(cable_data) == "table" then
        local cable_qualified = true
        if peer_obj ~= nil then
            cable_qualified = _qualify_pm_publication("cable_ties", peer_id, peer_obj, cable_data, certified == "cable_ties")
        end
        if cable_qualified then
            local raw_amt = cable_data.amount
            if finite(raw_amt) then
                if raw_amt >= 0 or raw_amt == -1 then
                    result = result or {}
                    result.cable_ties = {amount = raw_amt}
                end
            end
        end
    end

    local gren_data, gren_ok = safe_invoke(pm, "get_synced_grenades", peer_id)
    if gren_ok and type(gren_data) == "table" then
        local gren_qualified = true
        if peer_obj ~= nil then
            gren_qualified = _qualify_pm_publication("grenade", peer_id, peer_obj, gren_data, certified == "grenade")
        end
        if gren_qualified then
            local gren_id = nil
            if type(gren_data.grenade) == "string" and gren_data.grenade ~= "" then
                gren_id = gren_data.grenade
            end
            local amt_num = nil
            local digested = digest_to_number(gren_data.amount)
            if digested ~= nil and finite(digested) and digested >= 0 then
                amt_num = digested
            end
            if gren_id and amt_num ~= nil then
                local meta = resolve_projectile_meta(gren_id)
                local name_id = nil
                local kind = nil
                if meta then
                    name_id = meta.name_id
                    kind = meta.kind
                end
                result = result or {}
                result.projectile = {id = gren_id, amount = amt_num, name_id = name_id, kind = kind}
            end
        end
    end

    return result
end

local function _is_panel_local(self, i)
    local local_unit = resolve_local_unit()
    if not local_unit then return false end
    local pp = player_panel_slot()
    if type(pp) ~= "number" or i ~= pp then return false end
    local panel = get_panel(self, i)
    if type(panel) ~= "table" then return false end
    if panel._ai == true then return false end
    local panel_peer = panel._peer_id
    if panel_peer == nil then
        return true
    end
    if type(panel_peer) == "number" then
        local local_peer_id = resolve_local_peer_id()
        if type(local_peer_id) == "number" and panel_peer == local_peer_id then
            return true
        end
        return false
    end
    return false
end

local function clear_vitals(r)
    r.health, r.armor, r.revives, r.downs = nil, nil, nil, nil
    r._vital_peer, r._vital_unit, r._vital_panel = nil, nil, nil
    r._vital_session, r._vital_criminals = nil, nil
end

local function clear_slot_metrics(i, keep_vitals, keep_custody)
    if _reg[i] then
        if not keep_vitals then clear_vitals(_reg[i]) end
        if not keep_custody then
            _reg[i].condition_icon = nil
            _reg[i].condition_text = nil
            _reg[i]._condition_owner = nil
            _reg[i]._condition_leaf = nil
        end
        _reg[i].local_phase, _reg[i].local_seconds = nil, nil
        _reg[i]._bot_unit, _reg[i]._bot_session, _reg[i]._bot_criminals = nil, nil, nil
        _reg[i]._condition_inferred = nil
        _reg[i].interaction = nil
        _reg[i].health_effects = nil
        _reg[i]._effect_cd = nil
    end
    _slot_color_explicit[i] = nil
end

-- Status relays can land between set_unit and the next roster poll. Bind each
-- publication to the live owner, never to the previous roster or the artwork
-- left in a reused HUDTeammate. A partial update cannot adopt old channels.
local function vital_owner(id)
    local session = managers.network:session()
    local peer = session:peer(id)
    if peer and peer ~= session:local_peer() then return session, peer, peer:unit() end
end

local function bind_vitals(r, panel)
    if r.ai or not r.peer_id or r.slot == player_panel_slot() then return end
    local ok, session, peer, unit = pcall(vital_owner, r.peer_id)
    if not ok then session = nil end
    local criminals = managers and managers.criminals
    if r._vital_peer ~= peer or r._vital_unit ~= unit or r._vital_panel ~= panel
        or r._vital_session ~= session or r._vital_criminals ~= criminals then
        clear_vitals(r)
        r._vital_peer, r._vital_unit, r._vital_panel = peer, unit, panel
        r._vital_session, r._vital_criminals = session, criminals
    end
end

local function _invalidate_crew_slot_metrics(s, incoming, lost)
    local pp = player_panel_slot()
    if s == pp then
        local r = _reg[s]
        if r and r.health and r.health.provenance == "local" then
            return
        end
    end
    local r = _reg[s]
    local keep = incoming and not incoming.is_ai and r and r._vital_unit
        and r._vital_unit == incoming.rec.unit and r._vital_peer == incoming.identity_key
        and r._vital_session == _crew_source_session and r._vital_criminals == _crew_source_criminals
        and r._vital_panel == get_panel(_crew_source_mgr, s) and r._vital_panel._peer_id == incoming.peer_id
        and r._vital_panel._ai == false and safe_get(function() return alive(r._vital_unit) end)
    -- A replacement may publish progress between add_teammate_panel and the
    -- first roster refresh. Only the incoming unit's own publication survives.
    local join = incoming and not incoming.is_ai and ACT._crew_arrivals and ACT._crew_arrivals[incoming.peer_id]
    local action = join and r and join.action == r.interaction and join.action
    local keep_action = action and join.peer == incoming.identity_key and join.panel == get_panel(_crew_source_mgr, s)
        and join.unit == _unit_tokens[incoming.rec.unit] and r.peer_id == incoming.peer_id
        and safe_get(function() return alive(incoming.rec.unit) end)
    -- TradeManager may announce custody before the roster loses the unit.
    -- That status belongs to the same peer and HUD leaf, not to the corpse.
    local owner = lost and r and r._condition_owner
    local custody = owner and not incoming.is_ai and r.condition_icon == "mugshot_in_custody"
        and lost._character == incoming.rec and lost.peer_id == incoming.peer_id
        and lost._identity_key == incoming.identity_key and r.peer_id == incoming.peer_id
        and owner == get_panel(_crew_source_mgr, s) and owner._peer_id == r.peer_id and owner._ai == false
        and r._condition_leaf and r._condition_leaf == owner._condition_icon
        and safe_get(unit_live, r._condition_leaf) and safe_invoke(r._condition_leaf, "visible") == true
    clear_slot_metrics(s, keep, custody)
    if keep_action then r.interaction = action end
    if _reg[s] then
        _reg[s].generation = (_reg[s].generation or 0) + 1
    end
end

local function ensure_entry(i)
    if not _reg[i] then _reg[i] = {} end
    if not _reg[i].generation then _reg[i].generation = 0 end
    return _reg[i]
end

local function reconcile(mgr, i)
    if type(mgr) ~= "table" then return end

    if ACT._mgr ~= nil and ACT._mgr ~= mgr then
        for k in pairs(_reg) do _reg[k] = nil end
        for k in pairs(_slot_panels) do _slot_panels[k] = nil end
        for k in pairs(_slot_color_explicit) do _slot_color_explicit[k] = nil end
        ACT._local_unit = nil
        ACT._local_unit_id = nil
    end
    ACT._mgr = mgr

    if i ~= nil then
        local panel = get_panel(mgr, i)
        local new_peer, new_ai = read_panel_identity(panel)

        local entry = ensure_entry(i)
        local old_peer = entry.peer_id
        local old_ai = entry.ai

        local identity_changed = false
        if entry._identity_initialized then
            if old_peer ~= new_peer or old_ai ~= new_ai then
                identity_changed = true
            end
        end

        if identity_changed then
            clear_slot_metrics(i)
            entry.generation = (entry.generation or 0) + 1
        end

        entry.peer_id = new_peer
        entry.ai = new_ai
        entry.slot = i
        entry._identity_initialized = true

        if panel then
            _slot_panels[i] = panel
        end
    end
end

local function reconcile_unit_at_slot(i)
    local slot = player_panel_slot()
    if i ~= slot then return end
    local unit = resolve_local_unit()
    if not unit then
        if ACT._local_unit ~= nil then
            ACT._local_unit = nil
            ACT._local_unit_id = nil
            clear_slot_metrics(i)
            if _reg[i] then _reg[i].unit_id = nil end
        end
        return
    end
    if ACT._local_unit ~= unit then
        if ACT._local_unit ~= nil then
            clear_slot_metrics(i)
        end
        ACT._local_unit = unit
        ACT._local_unit_id = resolve_unit_token(unit)
        local entry = ensure_entry(i)
        entry.unit_id = ACT._local_unit_id
        entry.generation = (entry.generation or 0) + 1
    end
end

-- HUDTeammate:remove_panel does not reset its radial data or revive label.
-- Keep only evidence of the retired artwork, never numbers to seed a peer.
-- A fresh table written without our relay is not an empty first publication.
local function incumbent(panel)
    if type(panel) ~= "table" then return end
    local revive = safe_invoke(panel._player_panel, "child", "revive_panel")
    local label = safe_invoke(revive, "child", "revive_amount")
    return {panel = panel, health = panel._health_data, armor = panel._armor_data,
        label = label, text = safe_invoke(label, "text")}
end

local function remember_vital(r, key, data, retired)
    local panel = r._vital_panel
    if not panel or not r._vital_peer or not r._vital_unit then return end
    local history = ACT._vital_history
    if not history then history = {}; ACT._vital_history = history end
    local previous = history[r.slot]
    if not previous or previous.panel ~= panel then
        previous = {panel = panel}
        history[r.slot] = previous
    end
    if key == "downs" then
        local revive = safe_invoke(panel._player_panel, "child", "revive_panel")
        previous.label = safe_invoke(revive, "child", "revive_amount")
        previous.text = safe_invoke(previous.label, "text")
    else
        previous[key] = data
    end
    previous[key .. "_owner"] = retired or r._vital_unit
    if retired then return end
    local crew = kyohud.hud.crew
    if crew and crew.on_vital then crew:on_vital(r, key) end
end

local function current_relay(r, key, data)
    local hud = kyohud.hud
    if hud._vital_unit then
        hud._vital_relay = true
        if hud._vital_unit ~= r._vital_unit then
            -- The game already wrote the retired unit's art. Remember it
            -- for waiting only; it is not data for this unit.
            remember_vital(r, key, data, hud._vital_unit)
            return false
        end
    end
    local pending = hud._early_vitals and hud._early_vitals[r.peer_id]
    if pending and pending.unit == r._vital_unit then pending[key] = nil end
    return true
end

local function on_health(self, i, data)
    reconcile(self, i)
    reconcile_unit_at_slot(i)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 and not _is_panel_local(self, i) then
        clear_slot_metrics(i)
        return
    end
    local panel = get_panel(self, i)
    local prov = resolve_provenance(panel)
    local entry = ensure_entry(i)
    bind_vitals(entry, panel)
    if not current_relay(entry, "health", data) then return end
    local bar = capture_bar(data)
    if bar then
        bar.provenance = prov
        entry.health = bar
    else
        entry.health = nil
    end
    remember_vital(entry, "health", data)
end

local function on_armor(self, i, data)
    reconcile(self, i)
    reconcile_unit_at_slot(i)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 and not _is_panel_local(self, i) then
        clear_slot_metrics(i)
        return
    end
    local panel = get_panel(self, i)
    local prov = resolve_provenance(panel)
    local entry = ensure_entry(i)
    bind_vitals(entry, panel)
    if not current_relay(entry, "armor", data) then return end
    local bar = capture_bar(data)
    if bar then
        bar.provenance = prov
        entry.armor = bar
    else
        entry.armor = nil
    end
    remember_vital(entry, "armor", data)
end

local function on_revives(self, i, amount)
    reconcile(self, i)
    reconcile_unit_at_slot(i)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 and not _is_panel_local(self, i) then
        clear_slot_metrics(i)
        return
    end
    if type(amount) ~= "number" then return end
    if not finite(amount) then return end
    local entry = ensure_entry(i)
    bind_vitals(entry, get_panel(self, i))
    if not current_relay(entry, "downs") then return end
    entry.revives = amount
    entry.downs = math.max(amount - 1, 0)
    remember_vital(entry, "downs")
end

local function condition_visible(panel)
    local icon = panel._condition_icon
    if not icon or not alive(icon) or type(icon.visible) ~= "function" then return nil end
    return icon:visible()
end

local function read_native_condition(panel)
    if type(panel) ~= "table" then return nil end
    local ok, visible = pcall(condition_visible, panel)
    if ok then return visible end
    return nil
end

-- AI slots have no peer object. Bind a publication to the live unit, not
-- the character name (reused on respawn) or the teammate panel alone.
local function published_bot(mgr, slot)
    if mgr ~= managers.hud then return end
    local characters = safe_invoke(managers.criminals, "characters")
    if type(characters) ~= "table" then return end
    for _, rec in ipairs(characters) do
        if rec.taken and rec.data and rec.data.ai and rec.data.panel_id == slot
            and rec.unit and safe_get(unit_live, rec.unit) then return rec.unit end
    end
end

-- TeamAIMovement writes _should_stay *after* this HUD relay. Pass its
-- argument only to the synchronous paint; subsequent snapshots reread it.
local function on_ai_stopped(self, slot, stopped)
    local crew, panel = kyohud.hud.crew, get_panel(self, slot)
    if not crew or not crew.on_bot_signal or not panel or panel._ai ~= true
        or (stopped ~= nil and type(stopped) ~= "boolean") then return end
    local unit = published_bot(self, slot)
    if unit then crew:on_bot_signal(self, slot, unit, stopped == true) end
end

-- An icon can be published and revoked between ordinary HUD paints. The
-- native phase and damage timer are assigned in separate callbacks. Refresh
-- only a live local presentation, without moving its polling deadline.
local function sync_phase(manager)
    local p = kyohud.hud.player
    if p and p.on_phase and manager == managers.hud and (_mgr_txn_depth[manager] or 0) == 0 then
        p:on_phase(manager)
    end
end

local function local_state_changed(pm)
    if pm == managers.player then sync_phase(managers.hud) end
end

local function on_condition(self, i, icon, text)
    reconcile(self, i)
    reconcile_unit_at_slot(i)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 and not _is_panel_local(self, i) then
        clear_slot_metrics(i)
        return
    end
    local entry = ensure_entry(i)
    entry._condition_inferred = nil
    local owner = get_panel(self, i)
    entry._condition_owner = owner
    entry._condition_leaf = owner and owner._condition_icon
    local ti = type(icon)
    if icon == nil or ti == "string" or ti == "number" or ti == "boolean" then
        entry.condition_icon = icon
    end
    local tt = type(text)
    if text == nil or tt == "string" or tt == "number" or tt == "boolean" then
        entry.condition_text = text
    end
    if entry.ai then
        entry._bot_unit = published_bot(self, i)
        entry._bot_session = safe_invoke(managers.network, "session")
        entry._bot_criminals = managers.criminals
        local crew = kyohud.hud.crew
        if entry._bot_unit and crew and crew.on_bot_signal then crew:on_bot_signal(self, i, entry._bot_unit) end
    elseif i == player_panel_slot() then
        sync_phase(self)
    end
end

function ACT._is_active_manager(mgr)
    if mgr == nil then return false end
    local active = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.hud
    end)
    return active ~= nil and active == mgr
end

-- The native local ratio wrappers each dereference the same network chain.
-- Resolve it once per read, and only call the underlying getters for a valid
-- peer. This is live data, not a publication or render certificate.
local function read_maniac_ratios(pm)
    if type(pm) ~= "table" and type(pm) ~= "userdata" then return nil end
    local current_ratio = pm.get_peer_cocaine_damage_absorption_ratio
    local total_ratio = pm.get_peer_cocaine_damage_absorption_max_ratio
    local global = pm._global
    if type(current_ratio) ~= "function" or type(total_ratio) ~= "function"
        or type(global) ~= "table" or type(global.synced_cocaine_stacks) ~= "table" then
        return nil
    end
    local network = managers and managers.network
    local get_session = type(network) == "table" and network.session
    if type(get_session) ~= "function" then return nil end
    local session = get_session(network)
    local get_peer = type(session) == "table" and session.local_peer
    if type(get_peer) ~= "function" then return nil end
    local peer = get_peer(session)
    local get_id = type(peer) == "table" and peer.id
    if type(get_id) ~= "function" then return nil end
    local id = get_id(peer)
    if not finite(id) or id <= 0 or id ~= math.floor(id) then return nil end
    return current_ratio(pm, id), total_ratio(pm, id)
end

function ACT._read_local_maniac_ratios(pm)
    local ok, current, total = pcall(read_maniac_ratios, pm)
    if ok and finite(current) and current >= 0 and finite(total) and total >= 0 then
        return current, total
    end
end

local function current_player_manager()
    if type(managers) == "table" then return managers.player end
end

function ACT._seed_health_effects(cd, max_health, effects)
    if type(effects) ~= "table" then return end

    local delayed
    local amount, amount_ok = safe_invoke(cd, "remaining_delayed_damage")
    if amount_ok and type(amount) == "number" and finite(amount) and amount >= 0 then
        delayed = {known = true, amount = amount}
    end
    effects.delayed_damage = delayed or {known = false}

    local stored
    local stored_amount, stored_ok = safe_invoke(cd, "armor_stored_health")
    local max_amount, max_ok = safe_invoke(cd, "max_armor_stored_health")
    if type(max_health) == "number" and finite(max_health) and max_health > 0
        and stored_ok and type(stored_amount) == "number"
        and finite(stored_amount) and stored_amount >= 0
        and max_ok and type(max_amount) == "number"
        and finite(max_amount) and max_amount >= 0 then
        local ratio = stored_amount / max_health
        if ratio > 1 then ratio = 1.0 end
        if ratio < 0 then ratio = 0.0 end
        local max_ratio = max_amount / max_health
        if max_ratio > 1 then max_ratio = 1.0 end
        if max_ratio < 0 then max_ratio = 0.0 end
        stored = {known = true, ratio = ratio, max_ratio = max_ratio}
    end
    effects.stored_health = stored or {known = false}

    local pm = safe_get(current_player_manager)
    local pm_ok = type(pm) == "table" or type(pm) == "userdata"

    local absorption
    if pm_ok then
        local absorb_amount, absorb_ok = safe_invoke(pm, "damage_absorption")
        if absorb_ok and type(absorb_amount) == "number" and finite(absorb_amount)
            and absorb_amount >= 0 then
            absorption = {known = true, amount = absorb_amount}
        end
    end
    effects.absorption = absorption or {known = false}

    local info_meter
    if pm_ok then
        local stacked, stacked_ok = safe_invoke(pm, "has_category_upgrade", "player", "cocaine_stacking")
        if stacked_ok and type(stacked) == "boolean" then
            if stacked == false then
                info_meter = {known = true, current = 0, total = 0, max = 1}
            else
                local current, total = ACT._read_local_maniac_ratios(pm)
                if current ~= nil then
                    info_meter = {known = true, current = current, total = total, max = 1}
                end
            end
        end
    end
    effects.info_meter = info_meter or {known = false}

    local copr
    if pm_ok then
        local active, active_ok = safe_invoke(pm, "has_activate_temporary_upgrade", "temporary", "copr_ability")
        if active_ok and type(active) == "boolean" then
            if active == false then
                copr = {known = true, active = false}
            else
                local ratio, ratio_ok = safe_invoke(pm, "upgrade_value", "player", "copr_static_damage_ratio", 0)
                if ratio_ok and type(ratio) == "number" and finite(ratio)
                    and ratio > 0 and ratio <= 1 then
                    copr = {known = true, active = true, static_damage_ratio = ratio}
                end
            end
        end
    end
    effects.copr = copr or {known = false}
end

function ACT._effects_target(mgr, slot)
    if not ACT._is_active_manager(mgr) then return nil end
    if type(slot) ~= "number" then return nil end

    reconcile(mgr, slot)
    reconcile_unit_at_slot(slot)
    if not _is_panel_local(mgr, slot) then return nil end

    local unit = resolve_local_unit()
    if not unit then return nil end
    local cd, cd_ok = safe_invoke(unit, "character_damage")
    local entry = ensure_entry(slot)
    if not cd_ok or type(cd) ~= "table" then
        entry.health_effects = nil
        entry._effect_cd = nil
        return nil
    end

    if entry._effect_cd ~= cd then
        entry.health_effects = nil
        entry._effect_cd = cd
    end

    local effects = entry.health_effects
    if type(effects) ~= "table" then
        effects = {}
        entry.health_effects = effects
    end
    return effects
end

function ACT._apply_stored_ratio(mgr, ratio, field)
    local slot = player_panel_slot()
    local effects = ACT._effects_target(mgr, slot)
    if not effects then return end
    local stored = effects.stored_health
    if type(stored) ~= "table" then
        stored = {}
        effects.stored_health = stored
    end
    if type(ratio) == "number" and finite(ratio) and ratio >= 0 then
        local clamped = ratio
        if clamped > 1 then clamped = 1.0 end
        stored[field] = clamped
    else
        stored[field] = nil
    end
    local ratio_ok = type(stored.ratio) == "number" and finite(stored.ratio)
        and stored.ratio >= 0 and stored.ratio <= 1
    local max_ratio_ok = type(stored.max_ratio) == "number" and finite(stored.max_ratio)
        and stored.max_ratio >= 0 and stored.max_ratio <= 1
    stored.known = (ratio_ok and max_ratio_ok)
end

function ACT._on_delayed_damage(self, i, amount)
    if type(i) ~= "number" then return end
    local effects = ACT._effects_target(self, i)
    if not effects then return end
    if type(amount) == "number" and finite(amount) and amount >= 0 then
        effects.delayed_damage = {known = true, amount = amount}
    else
        effects.delayed_damage = {known = false}
    end
end

function ACT._on_stored_health(self, ratio)
    ACT._apply_stored_ratio(self, ratio, "ratio")
end

function ACT._on_stored_health_max(self, ratio)
    ACT._apply_stored_ratio(self, ratio, "max_ratio")
end

function ACT._on_absorb(self, i, amount)
    if i == nil then i = player_panel_slot() end
    if type(i) ~= "number" then return end
    -- Keep reconciliation even for identical amounts: the slot or unit may
    -- have changed. Never mutate a previously published effect in place.
    local effects = ACT._effects_target(self, i)
    if not effects then return end
    local old = effects.absorption
    local known = type(amount) == "number" and finite(amount) and amount >= 0
    local same = type(old) == "table" and old.known == known
        and old.amount == (known and amount or nil)
    if not same then
        effects.absorption = known and {known = true, amount = amount} or {known = false}
    end
end

function ACT._on_info_meter(self, i, data)
    if i == nil then i = player_panel_slot() end
    if type(i) ~= "number" then return end
    local effects = ACT._effects_target(self, i)
    if not effects then return end
    local entry = {known = false}
    if type(data) == "table" then
        local current = data.current
        local total = data.total
        local max = data.max
        if finite(current) and current >= 0
            and finite(total) and total >= 0
            and finite(max) and max > 0 then
            entry = {known = true, current = current, total = total, max = max}
        end
    end
    effects.info_meter = entry
end

function ACT._on_copr(self, enabled, ratio)
    local slot = player_panel_slot()
    if type(slot) ~= "number" then return end
    local effects = ACT._effects_target(self, slot)
    if not effects then return end
    if enabled == true then
        if type(ratio) == "number" and finite(ratio) and ratio > 0 and ratio <= 1 then
            effects.copr = {known = true, active = true, static_damage_ratio = ratio}
        else
            effects.copr = {known = false}
        end
    elseif enabled == false then
        effects.copr = {known = true, active = false}
    else
        effects.copr = {known = false}
    end
    local rt = kyohud.hud.runtime
    if rt and rt._on_copr_publication then rt:_on_copr_publication(self) end
end

local function _apply_radial(self, i, data, field)
    if type(i) ~= "number" then return end
    local effects = ACT._effects_target(self, i)
    if not effects then return end
    local entry = {known = false}
    if type(data) == "table" then
        local cur = capture_num(data, "current")
        local tot = capture_num(data, "total")
        if finite(cur) and cur >= 0 and finite(tot) and tot > 0 then
            local ratio = cur / tot
            if finite(ratio) then
                if ratio < 0 then ratio = 0.0 end
                if ratio > 1 then ratio = 1.0 end
                entry = {known = true, current = cur, total = tot, ratio = ratio}
            end
        end
    end
    effects[field] = entry
end

function ACT._on_custom_radial(self, i, data)
    _apply_radial(self, i, data, "custom_radial")
end

function ACT._on_ability_radial(self, i, data)
    _apply_radial(self, i, data, "ability_radial")
end

local function _reset_crew_roster()
    for k in pairs(_crew_entries) do _crew_entries[k] = nil end
    for k in pairs(_crew_identity_tokens) do _crew_identity_tokens[k] = nil end
    for k in pairs(_crew_by_peer_id) do _crew_by_peer_id[k] = nil end
    _crew_source_session = nil
    ACT._crew_source_session = nil
    _crew_source_criminals = nil
    ACT._crew_source_criminals = nil
    _crew_source_mgr = nil
    ACT._crew_source_mgr = nil
end

local function _crew_resolve_token(identity_key)
    local tok = _crew_identity_tokens[identity_key]
    if tok then return tok end
    tok = _crew_next_token
    _crew_next_token = _crew_next_token + 1
    ACT._crew_next_token = _crew_next_token
    _crew_identity_tokens[identity_key] = tok
    return tok
end

-- Replay into the collector, not the HUD or network handler: no second
-- damage hint, sync_set_revives, mission event or gameplay write.
local function take_early_vitals(manager, session, criminals, candidate)
    local pending = kyohud.hud._early_vitals
    local id = candidate.peer_id
    local sample = pending and id and pending[id]
    if not sample then return end
    local panel = get_panel(manager, candidate.slot)
    if sample.session ~= session or sample.manager ~= manager or sample.criminals ~= criminals
        or sample.peer ~= candidate.identity_key or candidate.is_ai or sample.unit ~= candidate.rec.unit
        or not safe_get(unit_live, sample.unit) or safe_invoke(sample.peer, "unit") ~= sample.unit then
        pending[id] = nil
        return
    end
    if candidate.slot == player_panel_slot() or not panel or panel._peer_id ~= id or panel._ai ~= false then return end
    pending[id] = nil
    if sample.health then on_health(manager, candidate.slot, sample.health) end
    if sample.armor then on_armor(manager, candidate.slot, sample.armor) end
    if sample.downs then on_revives(manager, candidate.slot, sample.downs) end
end

local function _refresh_crew_roster(manager)
    local session = safe_get(function()
        if type(managers) ~= "table" or type(managers.network) ~= "table" then
            return nil
        end
        return managers.network:session()
    end)
    local criminals = safe_get(function()
        if type(managers) ~= "table" or type(managers.criminals) ~= "table" then
            return nil
        end
        return managers.criminals
    end)

    local source_changed = (_crew_source_session ~= session)
        or (_crew_source_criminals ~= criminals)
        or (_crew_source_mgr ~= manager)

    if source_changed then
        for k in pairs(_crew_identity_tokens) do _crew_identity_tokens[k] = nil end
        for k in pairs(_crew_by_peer_id) do _crew_by_peer_id[k] = nil end
        _crew_source_session = session
        ACT._crew_source_session = session
        _crew_source_criminals = criminals
        ACT._crew_source_criminals = criminals
        _crew_source_mgr = manager
        ACT._crew_source_mgr = manager
    end

    local prev_entries = {}
    for k, v in pairs(_crew_entries) do
        prev_entries[k] = v
    end

    if source_changed then
        for _, prev in pairs(prev_entries) do
            local s = prev.slot
            if type(s) == "number" then
                _invalidate_crew_slot_metrics(s)
            end
        end
    end

    local function abort_roster_qualify()
        if source_changed then return end
        for k in pairs(_crew_identity_tokens) do _crew_identity_tokens[k] = nil end
        for k in pairs(_crew_by_peer_id) do _crew_by_peer_id[k] = nil end
        for _, prev in pairs(prev_entries) do
            local s = prev.slot
            if type(s) == "number" then
                _invalidate_crew_slot_metrics(s)
            end
        end
    end

    for k in pairs(_crew_entries) do _crew_entries[k] = nil end
    for k in pairs(_crew_by_peer_id) do _crew_by_peer_id[k] = nil end

    if type(session) ~= "table" or type(criminals) ~= "table" then
        abort_roster_qualify()
        return
    end

    local local_peer = safe_invoke(session, "local_peer")
    local local_peer_id = nil
    if type(local_peer) == "table" then
        local_peer_id = safe_invoke(local_peer, "id")
    end

    if type(local_peer) ~= "table" or type(local_peer_id) ~= "number" then
        abort_roster_qualify()
        return
    end

    local characters = safe_invoke(criminals, "characters")
    if type(characters) ~= "table" then
        abort_roster_qualify()
        return
    end

    local candidates = {}
    local n = #characters
    for i = 1, n do
        local rec = characters[i]
        if type(rec) == "table" and rec.taken == true and type(rec.name) == "string" then
            local peer_id = rec.peer_id
            local data = rec.data
            local is_ai = false
            local slot = nil
            if type(data) == "table" then
                is_ai = (data.ai == true)
                local pid = data.panel_id
                if finite(pid) and pid >= 1 and pid <= 4 and pid == math.floor(pid) then
                    slot = pid
                end
            end

            local is_local = false
            if type(peer_id) == "number" and peer_id == local_peer_id then
                is_local = true
            end

            if not is_local and slot then
                local identity_key
                local peer_obj = nil
                if is_ai then
                    identity_key = "b" .. tostring(rec.name)
                else
                    if type(peer_id) == "number" then
                        local peer = safe_invoke(session, "peer", peer_id)
                        if type(peer) == "table" then
                            identity_key = peer
                            peer_obj = peer
                        end
                    end
                end

                if identity_key ~= nil then
                    local candidate_peer_id = peer_id
                    if is_ai then
                        candidate_peer_id = nil
                    end
                    table.insert(candidates, {
                        rec = rec,
                        character_index = i,
                        slot = slot,
                        identity_key = identity_key,
                        is_ai = is_ai,
                        peer_id = candidate_peer_id,
                        _peer_obj = peer_obj,
                    })
                end
            end
        end
    end

    local current_by_slot = {}
    for _, c in ipairs(candidates) do
        current_by_slot[c.slot] = c
    end

    if not source_changed then
        for _, prev in pairs(prev_entries) do
            local s = prev.slot
            if type(s) == "number" then
                local cur = current_by_slot[s]
                if not cur or cur.identity_key ~= prev._identity_key then
                    _invalidate_crew_slot_metrics(s, cur)
                else
                    local live_token, lost = nil, not cur.rec.unit
                    if cur.rec and cur.rec.unit then
                        local unit_alive = safe_get(unit_live, cur.rec.unit)
                        lost = unit_alive == false
                        if unit_alive then
                            live_token = resolve_unit_token(cur.rec.unit)
                        end
                    end
                    if live_token ~= prev.unit_id then
                        _invalidate_crew_slot_metrics(s, cur, lost and prev)
                    end
                end
            end
        end
    end

    table.sort(candidates, function(a, b) return a.slot < b.slot end)

    local current_keys = {}
    local current_peer_ids = {}
    for _, c in ipairs(candidates) do
        current_keys[c.identity_key] = true
        if type(c.peer_id) == "number" then
            current_peer_ids[c.peer_id] = true
        end
    end

    for k in pairs(_crew_identity_tokens) do
        if not current_keys[k] then
            _crew_identity_tokens[k] = nil
        end
    end

    -- Keep the last publication's owner across departure. A retained PM record
    -- is not a bootstrap publication for the next occupant of the same peer ID.
    -- These bounded peer/selection records are cleared on heist reset.

    local prev_pos_by_key = {}
    for _, entry in pairs(prev_entries) do
        if entry._identity_key ~= nil then
            prev_pos_by_key[entry._identity_key] = entry.position
        end
    end

    local used_positions = {}
    local new_occupants = {}

    for _, c in ipairs(candidates) do
        local prev_pos = prev_pos_by_key[c.identity_key]
        if prev_pos ~= nil then
            c.position = prev_pos
            used_positions[prev_pos] = true
        else
            table.insert(new_occupants, c)
        end
    end

    local free_positions = {}
    for pos = 1, 3 do
        if not used_positions[pos] then
            table.insert(free_positions, pos)
        end
    end

    for i, c in ipairs(new_occupants) do
        if i <= #free_positions then
            c.position = free_positions[i]
        end
    end

    for _, c in ipairs(candidates) do
        if c.position then
            local token = _crew_resolve_token(c.identity_key)

            local entry = {
                occupant_token = token,
                position = c.position,
                slot = c.slot,
                character_name = c.rec.name,
                peer_id = c.peer_id,
                ai = c.is_ai,
                _identity_key = c.identity_key,
                _unit = c.rec.unit,
                _character = c.rec,
                _character_index = c.character_index,
            }

            if not c.is_ai then
                local peer = safe_invoke(session, "peer", c.rec.peer_id)
                if type(peer) == "table" then
                    local n_val = safe_invoke(peer, "name")
                    if n_val ~= nil then entry.name = n_val end
                    local lvl = safe_invoke(peer, "level")
                    if type(lvl) == "number" and finite(lvl) and lvl >= 0 and lvl == math.floor(lvl) then
                        entry.level = lvl
                    end
                    local rnk = safe_invoke(peer, "rank")
                    if type(rnk) == "number" and finite(rnk) and rnk >= 0 and rnk == math.floor(rnk) then
                        entry.rank = rnk
                    end
                end
            else
                local loc_name = safe_get(function()
                    if type(managers) ~= "table"
                        or type(managers.localization) ~= "table" then
                        return nil
                    end
                    return managers.localization:text("menu_" .. c.rec.name)
                end)
                entry.name = loc_name or c.rec.name

                local unit = c.rec.unit
                local unit_alive = safe_get(unit_live, unit)
                if unit_alive then
                    local cd = safe_invoke(unit, "character_damage")
                    if type(cd) == "table" then
                        local dead_val, dead_ok = safe_invoke(cd, "dead")
                        local fatal_val, fatal_ok = safe_invoke(cd, "fatal")
                        local bleed_val, bleed_ok = safe_invoke(cd, "bleed_out")
                        local arrest_val, arrest_ok = safe_invoke(cd, "arrested")

                        local phase = nil
                        if dead_val then
                            phase = "dead"
                        elseif fatal_val then
                            phase = "fatal"
                        elseif bleed_val then
                            phase = "bleedout"
                        elseif arrest_val ~= nil then
                            phase = "arrested"
                        elseif dead_ok and fatal_ok and bleed_ok and arrest_ok then
                            phase = "normal"
                        end

                        if phase then
                            entry.phase = phase

                            local is_host = safe_get(function()
                                if Network == nil then return false end
                                if type(Network.is_server) ~= "function" then return false end
                                return Network:is_server() == true
                            end)

                            if is_host and (phase == "normal" or phase == "bleedout") then
                                local ratio_ok = true
                                local ratio_val = nil
                                if type(cd.health_ratio) == "function" then
                                    local ok, val = pcall(function() return cd:health_ratio() end)
                                    if ok then
                                        ratio_val = val
                                    else
                                        ratio_ok = false
                                    end
                                else
                                    ratio_ok = false
                                end

                                if ratio_ok and type(ratio_val) == "number" and finite(ratio_val) and ratio_val >= 0 then
                                    local clamped = ratio_val
                                    if clamped > 1 then clamped = 1.0 end
                                    local bar = {
                                        ratio = clamped,
                                        valid = true,
                                        provenance = "bot_host",
                                    }
                                    if phase == "normal" then
                                        entry.health = bar
                                    else
                                        entry.bleedout = bar
                                    end
                                end
                            end
                        end
                    end
                end
            end

            if not c.is_ai and type(c.peer_id) == "number" then
                entry.equipment = collect_human_equipment(c.peer_id, c._peer_obj, false)
                -- A roster poll rebuilds entries. It does not resolve a pending
                -- handoff by itself; only the same registered peer may retry it.
                local prev = prev_entries[c.position]
                if not source_changed and prev and prev._stock_handoff and prev.occupant_token == token
                    and prev._identity_key == c.identity_key and prev.slot == c.slot then
                    entry._stock_handoff = true
                end
            end

            if c.rec.unit then
                local unit_alive = safe_get(unit_live, c.rec.unit)
                if unit_alive then
                    entry.unit_id = resolve_unit_token(c.rec.unit)

                    local weapon_data = collect_equipped_weapon(c.rec.unit)
                    if weapon_data then
                        local turret_hidden = false
                        local turret_unknown = false
                        if not c.is_ai and type(c.peer_id) == "number" then
                            local pm = safe_get(current_player_manager)
                            if type(pm) == "table" or type(pm) == "userdata" then
                                local turret, getter_ok = safe_invoke(pm, "get_player_turret_for_peer", c.peer_id)
                                if getter_ok then
                                    if turret then
                                        local alive_ok, turret_alive = pcall(function()
                                            return alive(turret)
                                        end)
                                        if not alive_ok then
                                            turret_unknown = true
                                        elseif turret_alive then
                                            turret_hidden = true
                                        end
                                    end
                                else
                                    turret_unknown = true
                                end
                            else
                                turret_unknown = true
                            end
                        end

                        if not turret_hidden then
                            local ammo_data = nil
                            local slots_data = nil
                            if not c.is_ai and type(c.peer_id) == "number" then
                                local slot1_data = collect_human_ammo(c.peer_id, 1, turret_unknown, c._peer_obj, false)
                                local slot2_data = collect_human_ammo(c.peer_id, 2, turret_unknown, c._peer_obj, false)
                                if weapon_data.selection_index == 1 then
                                    ammo_data = slot1_data
                                elseif weapon_data.selection_index == 2 then
                                    ammo_data = slot2_data
                                end
                                slots_data = {
                                    [1] = slot1_data,
                                    [2] = slot2_data,
                                }
                            end

                            entry.weapon = {
                                selection_index = weapon_data.selection_index,
                                weapon_id = weapon_data.weapon_id,
                                name_id = weapon_data.name_id,
                                unit_id = weapon_data.unit_id,
                                ammo = ammo_data,
                                _weapon_unit = weapon_data._unit,
                            }
                            if slots_data then
                                entry.ammo_slots = slots_data
                            end
                        end
                    end
                end
            end

            local default_color = resolve_color_for_id(c.peer_id, c.is_ai)
            if default_color then
                entry.default_color = default_color
            end

            _crew_entries[c.position] = entry
            if kyohud.hud._early_vitals then take_early_vitals(manager, session, criminals, c) end
        end
    end

    for k in pairs(_crew_by_peer_id) do _crew_by_peer_id[k] = nil end
    for pos = 1, 3 do
        local e = _crew_entries[pos]
        if e and type(e.peer_id) == "number" then
            _crew_by_peer_id[e.peer_id] = pos
        end
    end
end

-- The native entry also starts at 0/0 on ordinary decks. Only the current
-- local PlayerDamage and the effective upgrade can disambiguate that tuple.
function ACT:local_armor_converted(manager, unit, cd, current, maximum)
    if current ~= 0 or maximum ~= 0 or not unit or not cd or cd._unit ~= unit
        or self._local_unit ~= unit or self._mgr ~= manager or managers.hud ~= manager then return false end
    local slot = player_panel_slot()
    local panel = get_panel(manager, slot)
    if not panel or panel._id ~= slot or panel._main_player ~= true
        or not _is_panel_local(manager, slot) or resolve_local_unit() ~= unit then return false end
    local data = panel._armor_data
    local pm = managers.player
    return type(data) == "table" and data.current == 0 and data.total == 0
        and safe_invoke(unit, "character_damage") == cd
        and safe_invoke(pm, "has_category_upgrade", "player", "armor_to_health_conversion") == true
        and safe_invoke(pm, "upgrade_value", "player", "armor_to_health_conversion") == 100
end

-- Local bleeding/cuffs are published to HUDPlayerDowned, not through
-- the teammate mugshot relay. Keep that relay intact (including Swan Song)
-- and sample the matching damage clock, never a world-label approximation.
local local_phases = {
    tased = "mugshot_electrified", arrested = "mugshot_cuffed",
    bleed_out = "mugshot_downed", fatal = "mugshot_downed", incapacitated = "mugshot_downed",
}

local function local_status(entry, cd)
    local phase = safe_invoke(managers.player, "current_state")
    entry.local_phase = local_phases[phase]
    local remaining
    if type(cd) == "table" then
        if phase == "arrested" then remaining = cd._arrested_timer
        elseif phase == "bleed_out" or phase == "incapacitated" then remaining = cd._downed_timer end
    end
    entry.local_seconds = finite(remaining) and remaining >= 0 and math.ceil(remaining) or nil
end

function ACT:refresh(manager)
    if type(manager) ~= "table" then return end

    reconcile(manager, nil)

    local slot = player_panel_slot()
    if not slot then return end

    reconcile_unit_at_slot(slot)

    local unit = resolve_local_unit()
    if not unit then return end

    local entry = ensure_entry(slot)

    local panel = get_panel(manager, slot)
    local native_visible = read_native_condition(panel)

    if entry._condition_inferred == true then
        entry.condition_icon = nil
        entry.condition_text = nil
    end

    if entry.condition_icon == nil and entry.condition_text == nil and native_visible == false then
        entry.condition_icon = "mugshot_normal"
        entry.condition_text = ""
        entry._condition_inferred = true
    end

    local cd = safe_invoke(unit, "character_damage")
    local_status(entry, cd)
    if type(cd) ~= "table" then
        entry.health = nil
        entry.armor = nil
        entry.revives = nil
        entry.downs = nil
        entry.health_effects = nil
        entry._effect_cd = nil
        return
    end

    local h = safe_invoke(cd, "get_real_health")
    local mh = safe_invoke(cd, "_max_health")
    if h ~= nil or mh ~= nil then
        entry.health = build_entry(h, mh)
        entry.health.provenance = "local"
    else
        entry.health = nil
    end

    local a = safe_invoke(cd, "get_real_armor")
    local ma = safe_invoke(cd, "_max_armor")
    if a ~= nil or ma ~= nil then
        entry.armor = build_entry(a, ma)
        entry.armor.provenance = "local"
        if a == 0 and ma == 0 and entry.health and entry.health.valid and h >= 0
            and self:local_armor_converted(manager, unit, cd, a, ma) then
            entry.armor.converted = true
        end
    else
        entry.armor = nil
    end

    local r = safe_invoke(cd, "get_revives")
    if type(r) == "number" and finite(r) then
        entry.revives = r
        entry.downs = math.max(r - 1, 0)
    else
        entry.revives = nil
        entry.downs = nil
    end

    if entry._effect_cd ~= cd then
        entry.health_effects = nil
    end
    entry._effect_cd = cd
    local effects = entry.health_effects
    if type(effects) ~= "table" then
        effects = {}
        entry.health_effects = effects
    end
    ACT._seed_health_effects(cd, mh, effects)
end

function ACT:refresh_crew(manager, t, arrival_only)
    if type(manager) ~= "table" then return end
    if not finite(t) then return end
    local depth = _mgr_txn_depth[manager] or 0
    if depth > 0 then return end
    local pending = self._crew_human_add_manager == manager or self._crew_order_manager == manager
    if arrival_only and not pending then return end
    if not pending and _crew_poll_deadline and t < _crew_poll_deadline then return end
    if pending or manager ~= self._crew_source_mgr then
        self._crew_human_add_manager, self._crew_order_manager = nil, nil
    end
    _refresh_crew_roster(manager)
    self._crew_arrivals = nil
    if arrival_only then return end
    _crew_poll_deadline = t + 0.5
    ACT._crew_poll_deadline = _crew_poll_deadline
end

function ACT:on_heist_start(manager)
    self._vital_history = {}
    kyohud.hud._early_vitals = nil
    for i = 1, 4 do
        if i ~= player_panel_slot() then self._vital_history[i] = incumbent(get_panel(manager, i)) end
    end
    if type(manager) == "table" then
        _mgr_txn_depth[manager] = nil
    end
    for k in pairs(_reg) do _reg[k] = nil end
    for k in pairs(_slot_panels) do _slot_panels[k] = nil end
    for k in pairs(_slot_color_explicit) do _slot_color_explicit[k] = nil end
    for _, channel in pairs({"deployable", "cable_ties", "grenade", "ammo"}) do
        local tracker = _pm_published[channel]
        if tracker then
            for k in pairs(tracker) do tracker[k] = nil end
        end
    end
    ACT._mgr = nil
    ACT._local_unit = nil
    ACT._local_unit_id = nil
    _reset_crew_roster()
    self._crew_human_add_manager, self._crew_order_manager = nil, nil
    self._crew_arrivals = nil
    _crew_poll_deadline = nil
    ACT._crew_poll_deadline = nil
end

local function copy_info_meter(im)
    local copy = {known = im.known == true}
    if im.current ~= nil then copy.current = im.current end
    if im.total ~= nil then copy.total = im.total end
    if im.max ~= nil then copy.max = im.max end
    return copy
end

local function copy_custom_radial(cr)
    local copy = {known = cr.known == true}
    if cr.current ~= nil then copy.current = cr.current end
    if cr.total ~= nil then copy.total = cr.total end
    if cr.ratio ~= nil then copy.ratio = cr.ratio end
    return copy
end

function ACT:get_actor(slot, channel)
    local r = _reg[slot]
    if not r then return nil end
    -- Perk handoffs need one fresh, detached channel even on throttled frames.
    -- Keep its usual nesting so a full snapshot is also a valid response.
    if channel == "custom_radial" then
        local cr = r.health_effects and r.health_effects.custom_radial
        if not cr then return nil end
        return {health_effects = {custom_radial = copy_custom_radial(cr)}}
    elseif channel == "info_meter" then
        local im = r.health_effects and r.health_effects.info_meter
        if not im then return nil end
        return {health_effects = {info_meter = copy_info_meter(im)}}
    end
    if not r.health and not r.armor and r.revives == nil and r.downs == nil
        and r.condition_icon == nil and r.condition_text == nil and r.local_phase == nil
        and r.health_effects == nil then
        return nil
    end
    local snap = {}
    if r.health then
        snap.health = {
            current = r.health.current,
            total = r.health.total,
            ratio = r.health.ratio,
            valid = r.health.valid,
            provenance = r.health.provenance,
        }
    end
    if r.armor then
        snap.armor = {
            current = r.armor.current,
            total = r.armor.total,
            ratio = r.armor.ratio,
            valid = r.armor.valid,
            provenance = r.armor.provenance,
            converted = r.armor.converted,
        }
    end
    if r.revives ~= nil then snap.revives = r.revives end
    if r.downs ~= nil then snap.downs = r.downs end
    if r.condition_icon ~= nil then snap.condition_icon = r.condition_icon end
    if r.condition_text ~= nil then snap.condition_text = r.condition_text end
    if r.local_phase then snap.local_phase, snap.local_seconds = r.local_phase, r.local_seconds end
    if r.health_effects then
        local effects = r.health_effects
        local copy = {}
        if effects.delayed_damage then
            local dd = effects.delayed_damage
            local dd_copy = {known = dd.known == true}
            if dd.amount ~= nil then dd_copy.amount = dd.amount end
            copy.delayed_damage = dd_copy
        end
        if effects.stored_health then
            local sh = effects.stored_health
            local sh_copy = {known = sh.known == true}
            if sh.ratio ~= nil then sh_copy.ratio = sh.ratio end
            if sh.max_ratio ~= nil then sh_copy.max_ratio = sh.max_ratio end
            copy.stored_health = sh_copy
        end
        if effects.absorption then
            local ab = effects.absorption
            local ab_copy = {known = ab.known == true}
            if ab.amount ~= nil then ab_copy.amount = ab.amount end
            copy.absorption = ab_copy
        end
        if effects.info_meter then
            copy.info_meter = copy_info_meter(effects.info_meter)
        end
        if effects.copr then
            local cp = effects.copr
            local cp_copy = {known = cp.known == true}
            if cp.active ~= nil then cp_copy.active = cp.active end
            if cp.static_damage_ratio ~= nil then
                cp_copy.static_damage_ratio = cp.static_damage_ratio
            end
            copy.copr = cp_copy
        end
        if effects.custom_radial then
            copy.custom_radial = copy_custom_radial(effects.custom_radial)
        end
        if effects.ability_radial then
            local ar = effects.ability_radial
            local ar_copy = {known = ar.known == true}
            if ar.current ~= nil then ar_copy.current = ar.current end
            if ar.total ~= nil then ar_copy.total = ar.total end
            if ar.ratio ~= nil then ar_copy.ratio = ar.ratio end
            copy.ability_radial = ar_copy
        end
        snap.health_effects = copy
    end
    if r.slot ~= nil then snap.slot = r.slot end
    if r.peer_id ~= nil then snap.peer_id = r.peer_id end
    snap.ai = (r.ai == true)
    if r.generation ~= nil then snap.generation = r.generation end
    if r.unit_id ~= nil then snap.unit_id = r.unit_id end
    return snap
end

function ACT:get_local_presentation(manager)
    local id, peer, session = resolve_local_peer_id()
    if not id then return nil end
    local carry = manager and self._local_unit and kyohud.hud.carry
    return resolve_color_for_id(id, false), carry and carry:local_label(manager, self._local_unit, session, peer, id)
end

function ACT:get_local_peer_color()
    local color = self:get_local_presentation()
    return color
end

local function crew_owner_current(src)
    local session = safe_get(function() return managers.network:session() end)
    if session ~= ACT._crew_source_session then return false end
    if safe_get(function() return managers.criminals end) ~= ACT._crew_source_criminals then return false end
    if safe_get(function() return managers.hud end) ~= ACT._crew_source_mgr then return false end
    if not src.ai then
        return safe_invoke(session, "peer", src.peer_id) == src._identity_key
    end
    return true
end

-- Only an identified, live remote occupant can replace the *default* artwork.
-- A missing field after a publication, or an invalid sample, is not a wait.
function ACT:crew_waiting_vitals(row, panel, badge)
    local src = _crew_entries[row.position]
    if not src or src.ai or src.occupant_token ~= row.occupant_token or src.slot ~= row.slot
        or not src._unit or not safe_get(unit_live, src._unit) or not crew_owner_current(src)
        or safe_invoke(src._identity_key, "unit") ~= src._unit
        or panel ~= get_panel(self._crew_source_mgr, src.slot) or panel._id ~= src.slot
        or panel._ai ~= false or panel._peer_id ~= src.peer_id then return end
    local rec = src._character
    if not rec or not rec.taken or rec.unit ~= src._unit or rec.peer_id ~= src.peer_id
        or not rec.data or rec.data.panel_id ~= src.slot or rec.data.ai then return end
    local old = self._vital_history and self._vital_history[src.slot]
    if old and old.panel ~= panel then old = nil end
    local r = _reg[src.slot]
    local h, a = panel._health_data, panel._armor_data
    local text = badge and safe_invoke(badge, "text")
    return not (r and r.health) and type(h) == "table" and not (old and old.health_owner == src._unit)
            and ((h.current == 0 and h.total == 0) or (old and h == old.health)),
        not (r and r.armor) and type(a) == "table" and not (old and old.armor_owner == src._unit)
            and ((a.current == 0 and a.total == 0) or (old and a == old.armor)),
        not (r and r.downs) and text ~= nil and not (old and old.downs_owner == src._unit)
            and (text == "2x" or (old and old.label == badge and text == old.text))
end

-- Resolve a remote publication to its current presentation position. A HUD
-- slot is not a card index, and a reused peer ID is not a NetworkPeer identity.
-- Only the peer object's explicit signal is authoritative. A native label
-- can keep a previous occupant's colour or be repainted by set_callsign.
function ACT:crew_peer_marked(pos, token)
    local src = _crew_entries[pos]
    return src and not src.ai and src.occupant_token == token and crew_owner_current(src)
        and safe_invoke(src._identity_key, "is_cheater") == true
end

function ACT:crew_native_occupant(slot, peer_id)
    local pos = _crew_by_peer_id[peer_id]
    local entry = pos and _crew_entries[pos]
    if entry and entry.slot == slot and entry.peer_id == peer_id and entry.ai == false
        and crew_owner_current(entry) then
        return pos, entry.occupant_token, entry.unit_id
    end
end

-- Before the next presentation there may still be a bot in the roster.
-- Read only this publication's live identities; do not poll or assign a card
-- from the network callback. Callers protect the native lookups with pcall.
function ACT:crew_progress_source(manager, panel, arrival)
    local id, slot = panel._peer_id, panel._id
    if not finite(id) or id < 1 or id ~= math.floor(id) or not finite(slot) or slot < 1 or slot > 4
        or slot ~= math.floor(slot) or manager ~= self._crew_source_mgr or manager ~= managers.hud
        or get_panel(manager, slot) ~= panel or panel._ai ~= false or panel._main_player ~= false
        or (_mgr_txn_depth[manager] or 0) > 0 then return end
    local session, criminals = managers.network:session(), managers.criminals
    if session ~= self._crew_source_session or criminals ~= self._crew_source_criminals then return end
    local peer, me = session:peer(id), session:local_peer()
    if not peer or not me or peer == me or id == me:id() or peer:id() ~= id then return end
    -- The roster's source can itself change before the forced presentation.
    -- Compare to the original announcement, not just the newly current roster.
    if not arrival and self._crew_human_add_manager == manager and self._crew_arrivals then
        arrival = self._crew_arrivals[id]
    end
    if not arrival or arrival.peer ~= peer or arrival.session ~= session or arrival.criminals ~= criminals then return end
    local data = criminals:character_data_by_peer_id(id)
    if not data or data.ai ~= false or data.panel_id ~= slot then return end
    local unit = criminals:character_unit_by_peer_id(id)
    if unit and alive(unit) and peer:unit() == unit then return arrival, resolve_unit_token(unit) end
end

-- Scalar source eligibility only: caller-owned bounded buffers, never UI proofs.
-- Public crew snapshots remain detached; no actor/nested-table references escape here.
local function crew_ammo_known(a)
    return type(a) == "table" and finite(a.current_clip) and a.current_clip >= 0
        and finite(a.total_raw) and a.total_raw >= a.current_clip
        and finite(a.reserve) and a.reserve >= 0
end

local function crew_publication_current(channel, src, selection)
    local key = selection and (src.peer_id * 1000 + selection) or src.peer_id
    local tracker = _pm_published[channel]
    local published = tracker and tracker[key]
    if not published then return false end
    local session, pm, registry = _resolve_pm_context(channel)
    if published.session ~= session or published.pm ~= pm
        or published.registry_source ~= registry or published.peer_obj ~= src._identity_key then
        return false
    end
    local record = type(registry) == "table" and registry[src.peer_id]
    if selection then record = type(record) == "table" and record[selection] end
    return record ~= nil and record == published.record, record
end

function ACT:write_crew_native_coverage(out, presented)
    for i = 1, 3 do
        local row = out[i] or {}
        out[i] = row
        row.valid = false
        local live = _crew_entries[i]
        local src = live
        if presented then src = presented[i] end
        if live and src and crew_owner_current(live)
            and src.occupant_token == live.occupant_token and src.slot == live.slot then
            row.valid = true
            row.slot, row.position, row.occupant_token = src.slot, i, src.occupant_token
            row.ai, row.name, row.peer_id = src.ai, src.name ~= nil, src.peer_id
            local metrics = src
            if not presented and not src.ai then
                local r = _reg[src.slot]
                metrics = r and r.peer_id == src.peer_id and r.ai == false and r or nil
            end
            row.health = metrics and metrics.health and metrics.health.valid == true
                and (src.ai or metrics.health.provenance == "network_quantized") or false
            row.armor = not src.ai and metrics and metrics.armor and metrics.armor.valid == true
                and metrics.armor.provenance == "network_quantized" or false
            row.downs = not src.ai and metrics and finite(metrics.downs) and metrics.downs >= 0 or false
            row.wait_hp = not src.ai and not (metrics and metrics.health)
            row.wait_armor = not src.ai and not (metrics and metrics.armor)
            row.wait_downs = not src.ai and not (metrics and metrics.downs)
            row.unit_id = src.unit_id
            row.condition = metrics and metrics.condition_icon
            local w, slots = src.weapon, src.ammo_slots
            local selected = w and w.selection_index
            row.ammo1, row.ammo2 = false, false
            -- Custody never certifies a normal weapon group. Its two totals
            -- are matched separately against the live peer in crew.lua.
            if not src.ai and (not metrics or metrics.condition_icon ~= "mugshot_in_custody")
                and (selected == 1 or selected == 2) then
                local a1, a2 = slots and slots[1], slots and slots[2]
                if selected == 1 then a1 = w.ammo else a2 = w.ammo end
                row.ammo1, row.ammo2 = crew_ammo_known(a1), crew_ammo_known(a2)
            end
            local eq = not src.ai and src.equipment
            local dep, ties, proj = eq and eq.deployable, eq and eq.cable_ties, eq and eq.projectile
            row.deployable = dep and dep.id ~= nil and finite(dep.amount) and dep.amount >= 0 or false
            row.cables = ties and finite(ties.amount) and (ties.amount >= 0 or ties.amount == -1) or false
            row.projectile = proj and proj.id ~= nil and finite(proj.amount) and proj.amount >= 0
                and (proj.kind == "throwable" or proj.kind == "ability") or false
            row.projectile_id = proj and proj.id
            row.projectile_amount = proj and proj.amount
            if not presented and not src.ai then
                row.ammo1 = row.ammo1 and crew_publication_current("ammo", live, 1)
                row.ammo2 = row.ammo2 and crew_publication_current("ammo", live, 2)
                row.deployable = row.deployable and crew_publication_current("deployable", live)
                row.cables = row.cables and crew_publication_current("cable_ties", live)
                row.projectile = row.projectile and crew_publication_current("grenade", live)
            end
        end
    end
    return out
end

-- Read only the current TeamAI, never the former human's inventory or
-- timers. HuskTeamAIDamage inherits local getters but not the host clock.
function ACT:project_bot(src, copy, stack)
    local unit, rec, slot = src._unit, src._character, src.slot
    local tm = get_panel(self._crew_source_mgr, slot)
    if not src.ai or not rec or not rec.taken or rec.unit ~= unit or not rec.data
        or rec.data.ai ~= true or rec.data.panel_id ~= slot or not tm or tm._ai ~= true
        or not unit or not safe_get(unit_live, unit) then return false end
    local cd = safe_invoke(unit, "character_damage")
    local dead, dead_ok = safe_invoke(cd, "dead")
    if dead then copy.phase = "dead"; return false end
    local mv = safe_invoke(unit, "movement")
    copy.stopped = type(mv) == "table" and mv._should_stay == true
    -- Only a normal snapshot owns the stack reservation. A synchronous
    -- condition/order refresh must not move this badge ahead of its siblings.
    local bags = stack and kyohud.hud.carry
    if bags and bags.bot_label then copy.carry_label = bags:bot_label(src, mv) end
    local r = _reg[slot]
    local kind, text
    if r and r.ai and r._condition_owner == tm and r._condition_leaf == tm._condition_icon
        and r._bot_unit == unit and r._bot_session == self._crew_source_session
        and r._bot_criminals == self._crew_source_criminals then
        kind, text = r.condition_icon, r.condition_text
    end
    local fatal, fatal_ok = safe_invoke(cd, "fatal")
    local bleed, bleed_ok = safe_invoke(cd, "bleed_out")
    local arrested, arrest_ok = safe_invoke(cd, "arrested")
    local down = bleed or fatal
    copy.phase = fatal and "fatal" or bleed and "bleedout" or arrested and "arrested"
        or dead_ok and fatal_ok and bleed_ok and arrest_ok and "normal" or nil
    -- Explicit mugshots (including client-side cuffs) can arrive with a
    -- normal damage phase. Only reconstruct unannounced phases from the unit.
    if not kind or kind == "mugshot_normal" then
        if down then kind = "mugshot_downed"
        elseif finite(arrested) and arrested > 0 then kind = "mugshot_cuffed"
        elseif safe_invoke(mv, "tased") then kind = "mugshot_electrified" end
    end
    local remaining
    if type(cd) == "table" and safe_invoke(Network, "is_server") == true then
        if kind == "mugshot_cuffed" then
            remaining = arrested
        elseif kind == "mugshot_downed" and down then
            if finite(cd._to_dead_t) then
                local game = safe_invoke(TimerManager, "game")
                local now = safe_invoke(game, "time")
                if finite(now) then remaining = cd._to_dead_t - now end
            elseif cd._to_dead_t == nil then
                remaining = cd._to_dead_remaining_t
            end
        end
    end
    copy.condition_icon, copy.condition_text = kind, text
    copy.bot_seconds = finite(remaining) and remaining >= 0 and math.ceil(remaining) or nil
    return true
end

-- A peer's registry can advance while its slot still belongs to the old
-- character. Recheck that particular handoff until the roster catches up.
local function stock_owner_current(src)
    local rec = src._character
    return rec and rec.taken and rec.peer_id == src.peer_id and rec.data and not rec.data.ai
        and rec.data.panel_id == src.slot and rec.unit == src._unit
        and (not src._unit or (safe_get(unit_live, src._unit) and safe_invoke(src._identity_key, "unit") == src._unit))
end


function ACT:get_crew_snapshot()
    local snap = {}
    for i = 1, 3 do
        local src = _crew_entries[i]
        if src and src._stock_handoff and stock_owner_current(src) then src._stock_handoff = nil end
        if src and not src._stock_handoff and crew_owner_current(src) then
            local copy = {
                occupant_token = src.occupant_token,
                position = src.position,
                slot = src.slot,
                character_name = src.character_name,
                peer_id = src.peer_id,
                ai = src.ai,
            }
            if src.name ~= nil then copy.name = src.name end
            if not src.ai and safe_invoke(src._identity_key, "is_cheater") == true then copy.marked = true end
            if src.level ~= nil then copy.level = src.level end
            if src.rank ~= nil then copy.rank = src.rank end
            if src.unit_id ~= nil then copy.unit_id = src.unit_id end

            local carry = kyohud.hud.carry
            if not src.ai and carry then
                copy.carry_label = carry:crew_label(self._crew_source_mgr, self._crew_source_session, src)
            end

            if src.weapon then
                local w = src.weapon
                local weapon_copy = {
                    selection_index = w.selection_index,
                    weapon_id = w.weapon_id,
                    name_id = w.name_id,
                    unit_id = w.unit_id,
                }
                if w.ammo then
                    local a = w.ammo
                    weapon_copy.ammo = {
                        max_clip = a.max_clip,
                        current_clip = a.current_clip,
                        total_raw = a.total_raw,
                        max = a.max,
                        reserve = a.reserve,
                        provenance = a.provenance,
                    }
                end
                copy.weapon = weapon_copy
            end

            if src.ammo_slots then
                local slots_copy = {}
                for si = 1, 2 do
                    local sa = src.ammo_slots[si]
                    if sa then
                        slots_copy[si] = {
                            max_clip = sa.max_clip,
                            current_clip = sa.current_clip,
                            total_raw = sa.total_raw,
                            max = sa.max,
                            reserve = sa.reserve,
                            provenance = sa.provenance,
                        }
                    end
                end
                copy.ammo_slots = slots_copy
            end

            if src.equipment then
                local eq = src.equipment
                local eq_copy = {}
                if eq.deployable then
                    eq_copy.deployable = {
                        id = eq.deployable.id,
                        amount = eq.deployable.amount,
                        name_id = eq.deployable.name_id,
                    }
                end
                if eq.cable_ties then
                    eq_copy.cable_ties = {
                        amount = eq.cable_ties.amount,
                    }
                end
                if eq.projectile then
                    eq_copy.projectile = {
                        id = eq.projectile.id,
                        amount = eq.projectile.amount,
                        name_id = eq.projectile.name_id,
                        kind = eq.projectile.kind,
                    }
                end
                copy.equipment = eq_copy
            end

            local color_to_export = nil
            local s = src.slot
            if type(s) == "number" then
                local explicit = _slot_color_explicit[s]
                local reg_entry = _reg[s]
                if explicit and reg_entry
                    and explicit.manager == _crew_source_mgr
                    and explicit.panel == _slot_panels[s]
                    and explicit.peer_id == src.peer_id
                    and explicit.ai == src.ai
                    and explicit.generation == reg_entry.generation then
                    color_to_export = explicit.color
                end
            end
            if not color_to_export then
                color_to_export = src.default_color
            end
            if color_to_export then
                copy.color = {
                    r = color_to_export.r,
                    g = color_to_export.g,
                    b = color_to_export.b,
                    a = color_to_export.a,
                }
            end

            if src.ai == false then
                local s = src.slot
                if type(s) == "number" then
                    local r = _reg[s]
                    if r and r.peer_id == src.peer_id and r.ai == false then
                        local h_net = r.health and r.health.provenance == "network_quantized"
                        local a_net = r.armor and r.armor.provenance == "network_quantized"
                        if h_net then
                            copy.health = {
                                current = r.health.current,
                                total = r.health.total,
                                ratio = r.health.ratio,
                                valid = r.health.valid,
                                provenance = r.health.provenance,
                            }
                        end
                        if a_net then
                            copy.armor = {
                                current = r.armor.current,
                                total = r.armor.total,
                                ratio = r.armor.ratio,
                                valid = r.armor.valid,
                                provenance = r.armor.provenance,
                            }
                        end
                        if r.revives ~= nil then copy.revives = r.revives end
                        if r.downs ~= nil then copy.downs = r.downs end
                        if r.condition_icon ~= nil then copy.condition_icon = r.condition_icon end
                        if r.condition_text ~= nil then copy.condition_text = r.condition_text end
                        if r.interaction then
                            local int = r.interaction
                            copy.interaction = {
                                type_index = int.type_index,
                                tweak_data_id = int.tweak_data_id,
                                enabled = int.enabled,
                                duration = int.duration,
                                started_t = int.started_t,
                                success = int.success,
                            }
                        end
                    end
                end
            else
                self:project_bot(src, copy, true)
                if src.health and copy.phase == "normal" then
                    copy.health = {
                        ratio = src.health.ratio,
                        valid = src.health.valid,
                        provenance = src.health.provenance,
                    }
                end
                if src.bleedout and copy.phase == "bleedout" then
                    copy.bleedout = {
                        ratio = src.bleedout.ratio,
                        valid = src.bleedout.valid,
                        provenance = src.bleedout.provenance,
                    }
                end
            end

            snap[#snap + 1] = copy
        end
    end
    return snap
end

local function on_remove_panel_pre(self, id)
    local depth = _mgr_txn_depth[self] or 0
    _mgr_txn_depth[self] = depth + 1
    if _reg[id] then
        clear_slot_metrics(id)
    end
end

local function on_add_panel_pre(self, id)
    local depth = _mgr_txn_depth[self] or 0
    _mgr_txn_depth[self] = depth + 1
end

local function on_add_panel_post(self, character_name, player_name, ai, peer_id)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 then
        depth = depth - 1
        _mgr_txn_depth[self] = depth
    end
    if depth == 0 then
        _crew_poll_deadline = nil
        ACT._crew_poll_deadline = nil
        -- Caller still needs to publish panel_id after add_teammate_panel returns.
        if ACT._crew_source_mgr == self and managers and managers.hud == self
            and ai == false and finite(peer_id) and peer_id >= 1 then
            local local_peer = resolve_local_peer_id()
            if local_peer ~= nil and local_peer ~= peer_id then
                ACT._crew_human_add_manager = self
                -- Multiple joins can share one presentation. A reused numeric
                -- ID alone cannot reserve the next occupant's interaction.
                local peer = safe_invoke(ACT._crew_source_session, "peer", peer_id)
                ACT._crew_arrivals = ACT._crew_arrivals or {}
                ACT._crew_arrivals[peer_id] = peer and {
                    peer = peer, session = ACT._crew_source_session, criminals = ACT._crew_source_criminals
                } or nil
            end
        end
    end
end

local function on_remove_panel_post(self, id)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 then
        depth = depth - 1
        _mgr_txn_depth[self] = depth
    end
    if depth == 0 then
        _crew_poll_deadline = nil
        ACT._crew_poll_deadline = nil
    end
end

local function on_set_callsign_post(self, i, id)
    reconcile(self, i)
    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 then return end
    if not finite(id) then return end
    local panel = get_panel(self, i)
    local peer_id, ai = read_panel_identity(panel)
    if ai then peer_id = nil end
    local entry = ensure_entry(i)
    local col = resolve_native_color(id)
    if col then
        _slot_color_explicit[i] = {
            color = col,
            peer_id = peer_id,
            ai = ai,
            generation = entry.generation,
            manager = self,
            panel = panel,
        }
    else
        _slot_color_explicit[i] = nil
    end
end

local function on_progress(self, peer_id, type_index, enabled, tweak_data_id, timer, success)
    if type(peer_id) ~= "number" then return end
    if not finite(peer_id) then return end
    if peer_id < 1 or peer_id ~= math.floor(peer_id) then return end

    local local_peer_id = resolve_local_peer_id()
    if type(local_peer_id) == "number" and peer_id == local_peer_id then return end

    local criminals = safe_get(function()
        if type(managers) ~= "table" or type(managers.criminals) ~= "table" then
            return nil
        end
        return managers.criminals
    end)
    if type(criminals) ~= "table" and type(criminals) ~= "userdata" then return end

    local char_data = safe_get(function()
        return criminals:character_data_by_peer_id(peer_id)
    end)
    if type(char_data) ~= "table" then return end
    if char_data.ai == true then return end

    local slot = char_data.panel_id
    if not finite(slot) then return end
    if slot < 1 or slot > 4 then return end
    if slot ~= math.floor(slot) then return end

    local panel = get_panel(self, slot)
    if type(panel) ~= "table" then return end
    if panel._ai == true then return end
    if panel._peer_id ~= peer_id then return end

    local depth = _mgr_txn_depth[self] or 0
    if depth > 0 then return end

    if type(type_index) ~= "number" then return end
    if not finite(type_index) then return end
    if type_index ~= 1 and type_index ~= 2 and type_index ~= 3 then return end

    if type(tweak_data_id) ~= "string" then return end
    if type(enabled) ~= "boolean" then return end

    local duration = nil
    if type(timer) == "number" and finite(timer) and timer >= 0 then
        duration = timer
    end

    local now = nil
    local gt = safe_invoke(TimerManager, "game")
    if type(gt) == "table" or type(gt) == "userdata" then
        local t = safe_invoke(gt, "time")
        if type(t) == "number" and finite(t) then
            now = t
        end
    end

    local success_val = nil
    if type(success) == "boolean" then
        success_val = success
    end

    reconcile(self, slot)

    local entry = ensure_entry(slot)
    local int = entry.interaction
    if type(int) ~= "table" then
        int = {}
        entry.interaction = int
    end
    int.type_index = type_index
    int.tweak_data_id = tweak_data_id
    int.enabled = enabled
    int.duration = duration
    int.success = success_val
    local join = ACT._crew_arrivals and ACT._crew_arrivals[peer_id]
    if join then
        join.action = nil
        if enabled then
            local ok, source, unit = pcall(ACT.crew_progress_source, ACT, self, panel)
            if ok and source == join then join.action, join.panel, join.unit = int, panel, unit end
        end
    end
    if enabled == true then
        int.started_t = nil
        if type(now) == "number" and finite(now) then
            int.started_t = now
        end
    end
end

local REQUIRED_CONTEXT_PM = "lib/managers/playermanager"

local function _pm_verify_context(peer_obj)
    if peer_obj == nil then return false end
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if type(pm) ~= "table" and type(pm) ~= "userdata" then return false end
    if peer_obj ~= nil then
        local peer_in_session = safe_get(function()
            if type(managers) ~= "table" or type(managers.network) ~= "table" then
                return false
            end
            local session = managers.network:session()
            if type(session) ~= "table" then return false end
            local peer_id = safe_get(function() return peer_obj:id() end)
            if type(peer_id) ~= "number" then return false end
            local session_peer = session:peer(peer_id)
            return session_peer == peer_obj
        end)
        if not peer_in_session then return false end
    end
    return true
end

local function _pm_check_turret(peer_id)
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if type(pm) ~= "table" and type(pm) ~= "userdata" then
        return false, true
    end
    local turret, getter_ok = safe_invoke(pm, "get_player_turret_for_peer", peer_id)
    if getter_ok then
        if turret then
            local alive_ok, turret_alive = pcall(function()
                return alive(turret)
            end)
            if not alive_ok then
                return false, true
            elseif turret_alive then
                return true, false
            end
        end
        return false, false
    end
    return false, true
end

-- PlayerManager relays both totals to the HUD even without a weapon unit.
-- Only use already qualified records, never seed normal ammo or claim an
-- unobserved tuple on the strength of the text left on a reused panel.
local function custody_total(src, panel, selection)
    local current, data = crew_publication_current("ammo", src, selection)
    if not current or type(data) ~= "table" then return end
    local capacity, clip, total = data[1], data[2], data[3]
    if not finite(capacity) or capacity < 0 or not finite(clip) or clip < 0
        or not finite(total) or total < clip then return end
    if panel._alt_ammo then
        local visible = alt_clip_visible(panel, selection)
        if type(visible) ~= "boolean" then return end
        if visible then total = total - clip end
    end
    return total, ammo_band(total, capacity, 2)
end

-- Recheck on short frames too: the registry, turret and native clip
-- visibility can change independently of the card's presentation cadence.
function ACT:crew_custody_totals(actor, panel)
    local src = _crew_entries[actor.position]
    if not src or src.ai or src.occupant_token ~= actor.occupant_token or src.slot ~= actor.slot
        or src.peer_id ~= actor.peer_id or not crew_owner_current(src)
        or get_panel(_crew_source_mgr, src.slot) ~= panel then return end
    -- characters() returns the live array; use the index observed by the
    -- existing roster poll rather than scanning the roster on every frame.
    local list = safe_invoke(_crew_source_criminals, "characters")
    local rec = src._character
    if not rec or type(list) ~= "table" or list[src._character_index] ~= rec
        or not rec.taken or rec.peer_id ~= src.peer_id or not rec.data or rec.data.ai ~= false
        or rec.data.panel_id ~= src.slot or (rec.unit and rec.unit ~= src._unit) then return end
    local turret, unknown = _pm_check_turret(src.peer_id)
    if turret or unknown then return end
    local a, left = custody_total(src, panel, 1)
    local b, right = custody_total(src, panel, 2)
    if a and b then return a, b, left, right end
end

local function _pm_resolve_peer_obj(peer_id)
    if type(peer_id) ~= "number" then return nil end
    return safe_get(function()
        if type(managers) ~= "table" or type(managers.network) ~= "table" then
            return nil
        end
        local session = managers.network:session()
        if type(session) ~= "table" then return nil end
        return session:peer(peer_id)
    end)
end

local function _pm_update_crew_equipment(peer_id, peer_obj, certified)
    local position = _crew_by_peer_id[peer_id]
    if not position then return end
    local entry = _crew_entries[position]
    if not entry then return end
    local equipment = collect_human_equipment(peer_id, peer_obj, certified)
    if entry._identity_key ~= peer_obj or not crew_owner_current(entry) then return end
    entry.equipment = equipment
    -- The HUD relay runs inside the PM writer. Only here is this channel's
    -- registry record qualified for the current peer, separately from its HUD slot.
    local crew = kyohud.hud.crew
    if crew and crew.on_stock and crew_publication_current(certified, entry) then
        -- Peer inventory may be received before the first unit binding. The
        -- extra unit proof is for continuing an already presented card, not
        -- for preventing that first, peer-qualified presentation.
        local shown = crew._native_coverage and crew._native_coverage[position]
        if shown and shown.valid and shown.occupant_token == entry.occupant_token
            and shown.slot == entry.slot and shown.unit_id == entry.unit_id then
            entry._stock_handoff = not stock_owner_current(entry) or nil
        end
        crew:on_stock(entry, certified == "grenade" and "projectile" or certified)
    end
end

local function _pm_update_crew_ammo(peer_id, selection_index, peer_obj, certified)
    local position = _crew_by_peer_id[peer_id]
    if not position then return end
    local entry = _crew_entries[position]
    if not entry then return end
    if entry.ai == true then return end
    if selection_index ~= 1 and selection_index ~= 2 then return end
    if not crew_owner_current(entry) then return end
    if entry._identity_key ~= peer_obj then return end
    local panel = get_panel(ACT._crew_source_mgr, entry.slot)
    local panel_peer, panel_ai = read_panel_identity(panel)
    if panel_ai ~= false or panel_peer ~= peer_id then return end
    local turret_hidden, turret_unknown = _pm_check_turret(peer_id)
    if turret_hidden then
        entry.weapon = nil
        entry.ammo_slots = nil
        return
    end
    if turret_unknown then
        entry.ammo_slots = nil
        if entry.weapon then entry.weapon.ammo = nil end
        return
    end
    local slot_projection = entry.ammo_slots and entry.ammo_slots[selection_index]
    local ammo_data = collect_human_ammo(peer_id, selection_index, turret_unknown, peer_obj, certified, certified and slot_projection or nil)
    if ammo_data == nil then
        entry.ammo_slots = entry.ammo_slots or {}
        entry.ammo_slots[selection_index] = nil
        if entry.weapon and entry.weapon.selection_index == selection_index then
            entry.weapon.ammo = nil
        end
        return
    end
    entry.ammo_slots = entry.ammo_slots or {}
    entry.ammo_slots[selection_index] = ammo_data
    if entry.weapon and entry.weapon.selection_index == selection_index then
        entry.weapon.ammo = ammo_data
    end
end

local function on_crew_weapon_selected(self, slot, selection_index)
    if (_mgr_txn_depth[self] or 0) > 0 then return end
    if selection_index ~= 1 and selection_index ~= 2 then return end
    for _, entry in pairs(_crew_entries) do
        if entry.slot == slot and crew_owner_current(entry) then
            local weapon = collect_equipped_weapon(entry._unit)
            if weapon and weapon.selection_index == selection_index then
                local hidden, unknown = false, false
                if not entry.ai then hidden, unknown = _pm_check_turret(entry.peer_id) end
                if not hidden then
                    weapon.ammo = not entry.ai and collect_human_ammo(entry.peer_id, selection_index, unknown, entry._identity_key) or nil
                    if unknown then entry.ammo_slots = nil end
                    entry.weapon = weapon
                else
                    entry.weapon = nil
                    entry.ammo_slots = nil
                end
            else
                entry.weapon = nil
                entry.ammo_slots = nil
            end
            return
        end
    end
end

local function on_pm_synced_deployable_equipment(self, peer, deployable, amount)
    local mgr = ACT._mgr
    if mgr then
        local depth = _mgr_txn_depth[mgr] or 0
        if depth > 0 then return end
    end
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if self ~= pm then return end
    local peer_id = nil
    if type(peer) == "table" or type(peer) == "userdata" then
        peer_id = safe_get(function() return peer:id() end)
    end
    if type(peer_id) ~= "number" then return end
    local peer_obj = peer
    if not _pm_verify_context(peer_obj) then return end
    _pm_update_crew_equipment(peer_id, peer_obj, "deployable")
end

local function on_pm_synced_ammo_info(self, peer_id, selection_index)
    local mgr = ACT._mgr
    if mgr then
        local depth = _mgr_txn_depth[mgr] or 0
        if depth > 0 then return end
    end
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if self ~= pm then return end
    if type(peer_id) ~= "number" then return end
    if type(selection_index) ~= "number" then return end
    local peer_obj = _pm_resolve_peer_obj(peer_id)
    if not _pm_verify_context(peer_obj) then return end
    _pm_update_crew_ammo(peer_id, selection_index, peer_obj, true)
end

local function on_pm_synced_cable_ties(self, peer_id, ...)
    local mgr = ACT._mgr
    if mgr then
        local depth = _mgr_txn_depth[mgr] or 0
        if depth > 0 then return end
    end
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if self ~= pm then return end
    if type(peer_id) ~= "number" then return end
    local peer_obj = _pm_resolve_peer_obj(peer_id)
    if not _pm_verify_context(peer_obj) then return end
    _pm_update_crew_equipment(peer_id, peer_obj, "cable_ties")
end

local function on_pm_synced_grenades(self, ...)
    local mgr = ACT._mgr
    if mgr then
        local depth = _mgr_txn_depth[mgr] or 0
        if depth > 0 then return end
    end
    local pm = safe_get(function()
        if type(managers) ~= "table" then return nil end
        return managers.player
    end)
    if self ~= pm then return end
    local args = {...}
    if #args < 1 then return end
    local peer_id = args[1]
    if type(peer_id) ~= "number" then return end
    local peer_obj = _pm_resolve_peer_obj(peer_id)
    if not _pm_verify_context(peer_obj) then return end
    _pm_update_crew_equipment(peer_id, peer_obj, "grenade")
end

kyohud.hud._installed_hooks = kyohud.hud._installed_hooks or {}

local function safe_post(class, method, id, fn)
    if type(class) ~= "table" then return end
    if kyohud.hud._installed_hooks[id] then return end
    if type(class[method]) ~= "function" then return end
    Hooks:PostHook(class, method, id, fn)
    kyohud.hud._installed_hooks[id] = true
end

local function safe_pre(class, method, id, fn)
    if type(class) ~= "table" then return end
    if kyohud.hud._installed_hooks[id] then return end
    if type(class[method]) ~= "function" then return end
    Hooks:PreHook(class, method, id, fn)
    kyohud.hud._installed_hooks[id] = true
end

if RequiredScript == REQUIRED_CONTEXT then
    safe_pre(HUDManager, "add_teammate_panel", "KyohHUD_Actors_AddPanel_Pre", on_add_panel_pre)
    safe_post(HUDManager, "add_teammate_panel", "KyohHUD_Actors_AddPanel_Post", on_add_panel_post)
    safe_post(HUDManager, "set_teammate_health", "KyohHUD_Actors_Health", on_health)
    safe_post(HUDManager, "set_teammate_armor", "KyohHUD_Actors_Armor", on_armor)
    safe_post(HUDManager, "set_teammate_revives", "KyohHUD_Actors_Revives", on_revives)
    safe_post(HUDManager, "set_teammate_condition", "KyohHUD_Actors_Condition", on_condition)
    safe_post(HUDManager, "pd_start_timer", "KyohHUD_Actors_PhaseTimer", sync_phase)
    safe_post(HUDManager, "set_ai_stopped", "KyohHUD_Actors_BotOrder", on_ai_stopped)
    safe_post(HUDManager, "set_teammate_delayed_damage", "KyohHUD_Actors_DelayedDamage", ACT._on_delayed_damage)
    safe_post(HUDManager, "set_stored_health", "KyohHUD_Actors_StoredHealth", ACT._on_stored_health)
    safe_post(HUDManager, "set_stored_health_max", "KyohHUD_Actors_StoredHealthMax", ACT._on_stored_health_max)
    safe_post(HUDManager, "set_absorb_active", "KyohHUD_Actors_Absorb", ACT._on_absorb)
    safe_post(HUDManager, "set_info_meter", "KyohHUD_Actors_InfoMeter", ACT._on_info_meter)
    safe_post(HUDManager, "set_copr_indicator", "KyohHUD_Actors_Copr", ACT._on_copr)
    safe_post(HUDManager, "set_teammate_custom_radial", "KyohHUD_Actors_CustomRadial", ACT._on_custom_radial)
    safe_post(HUDManager, "set_teammate_ability_radial", "KyohHUD_Actors_AbilityRadial", ACT._on_ability_radial)
    safe_post(HUDManager, "set_teammate_callsign", "KyohHUD_Actors_Callsign", on_set_callsign_post)
    safe_post(HUDManager, "teammate_progress", "KyohHUD_Actors_Progress", on_progress)
    safe_post(HUDManager, "_set_teammate_weapon_selected", "KyohHUD_Actors_WeaponSelected", on_crew_weapon_selected)
    safe_pre(HUDManager, "remove_teammate_panel", "KyohHUD_Actors_RemovePanel", on_remove_panel_pre)
    safe_post(HUDManager, "remove_teammate_panel", "KyohHUD_Actors_RemovePanel_Post", on_remove_panel_post)
end

if RequiredScript == REQUIRED_CONTEXT_PM then
    local PlayerManager = PlayerManager
    if type(PlayerManager) ~= "table" and type(managers) == "table" and type(managers.player) == "table" then
        PlayerManager = getmetatable(managers.player)
    end
    if type(PlayerManager) == "table" then
        safe_post(PlayerManager, "set_player_state", "KyohHUD_Actors_Phase", local_state_changed)
        safe_post(PlayerManager, "set_synced_deployable_equipment", "KyohHUD_Actors_PM_Deployable", on_pm_synced_deployable_equipment)
        safe_post(PlayerManager, "set_synced_ammo_info", "KyohHUD_Actors_PM_Ammo", on_pm_synced_ammo_info)
        safe_post(PlayerManager, "set_synced_cable_ties", "KyohHUD_Actors_PM_CableTies", on_pm_synced_cable_ties)
        safe_post(PlayerManager, "set_synced_grenades", "KyohHUD_Actors_PM_Grenades", on_pm_synced_grenades)
    end
end
