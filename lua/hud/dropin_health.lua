-- The native drop-in data sync has no dedicated health replay. Keep the
-- bootstrap in the HUD; the native set_health RPC also fires player_damaged.
if RequiredScript ~= "lib/network/base/networkpeer"
    and RequiredScript ~= "lib/network/handlers/unitnetworkhandler" then return end

kyohud = kyohud or {}
Kyosh1roHUD = kyohud
kyohud.hud = kyohud.hud or {}
kyohud.hud._installed_hooks = kyohud.hud._installed_hooks or {}
local hook_id = "KyohHUD_DropInHealth"
local installed = kyohud.hud._installed_hooks

local message_id = "KyoHUD_DropInHealth_v1"
local mod_name = "KyoHUD - Killfeed & Combat Score"

local function enabled()
    local settings = kyohud.settings
    return settings and settings.enable_hud_foundation == true and settings.enable_crew == true
        and _G.IS_VR ~= true
end

local function finite(n)
    return type(n) == "number" and n == n and n > -math.huge and n < math.huge
end

local function session_now()
    return managers and managers.network and managers.network:session()
end

-- HUDManager receives only a slot. Keep the unit for the duration of the
-- actual RPC so late messages cannot be attributed to its next occupant.
-- An accepted event with no panel_id never reaches that relay (the stock
-- mugshot path can also do nothing). Retain only the last sample per channel.
if RequiredScript == "lib/network/handlers/unitnetworkhandler" then
    if not Hooks or not Hooks.PreHook or not Hooks.PostHook or type(UnitNetworkHandler) ~= "table" then return end
    local hud = kyohud.hud
    local function early(self, unit, value, maximum, sender, key)
        if not alive(unit) or not self._verify_gamestate(self._gamestate_filter.any_ingame) then return end
        local peer, session = self._verify_sender(sender), session_now()
        local criminals, manager = managers.criminals, managers.hud
        if not session or not peer or not criminals or not manager or peer == session:local_peer()
            or peer:unit() ~= unit or session:peer(peer:id()) ~= peer then return end
        local id = peer:id()
        local data = criminals:character_data_by_peer_id(id)
        if (data and data.panel_id) or not finite(value) or value < 0 then return end
        if key ~= "downs" then
            if value > 100 or not finite(maximum) or maximum <= 0 or not finite(100 * maximum) then return end
            value = {current = value * maximum, total = 100 * maximum}
        end
        local samples = hud._early_vitals
        if not samples then samples = {}; hud._early_vitals = samples end
        local pending = samples[id]
        if not pending or pending.unit ~= unit or pending.peer ~= peer or pending.session ~= session
            or pending.manager ~= manager or pending.criminals ~= criminals then
            pending = {unit = unit, peer = peer, session = session, manager = manager, criminals = criminals}
            samples[id] = pending
        end
        pending[key] = value
    end
    local function install(method, key)
        local id = "KyohHUD_VitalRPC_" .. key
        if installed[id] or type(UnitNetworkHandler[method]) ~= "function" then return end
        Hooks:PreHook(UnitNetworkHandler, method, id .. "_Pre", function(self, unit)
            hud._vital_unit, hud._vital_relay = unit, nil
        end)
        Hooks:PostHook(UnitNetworkHandler, method, id, function(self, unit, value, maximum, sender)
            local forwarded = hud._vital_relay
            hud._vital_unit, hud._vital_relay = nil, nil
            if not forwarded and enabled() then pcall(early, self, unit, value, maximum, sender, key) end
        end)
        installed[id] = true
    end
    install("set_health", "health")
    install("set_armor", "armor")
    install("set_revives", "downs")
    return
end

if installed[hook_id] or type(NetworkPeer) ~= "table" or type(NetworkPeer.spawn_unit) ~= "function"
    or not LuaNetworking or type(LuaNetworking.AddReceiveHook) ~= "function"
    or not Hooks or type(Hooks.GetReturn) ~= "function" then return end

local function publish(peer, spawned)
    local session = session_now()
    if not session or peer == session:local_peer() or not alive(spawned)
        or spawned ~= peer:unit() or not peer:synched() or not peer:ip_verified() then return end
    local id = peer:id()
    if session:peer(id) ~= peer then return end
    local mods = peer:synced_mods()
    if type(mods) ~= "table" then return end
    local supported = false
    for _, mod in ipairs(mods) do
        if type(mod) == "table" and mod.name == mod_name then
            supported = true
            break
        end
    end
    if not supported then return end

    local unit = managers.player and managers.player:player_unit()
    if not alive(unit) or session:local_peer():unit() ~= unit then return end
    local damage = unit:character_damage()
    local unit_id = unit:id()
    if not damage or not finite(unit_id) or unit_id < 0 or unit_id ~= math.floor(unit_id) then return end
    local current, max = damage:get_real_health(), damage:_max_health()
    if not finite(current) or not finite(max) or max <= 0 or current < 0 then return end
    local percent = math.floor(math.min(1, current / max) * 100 + 0.5)
    local max_mul = math.min(max / 100, 1)
    LuaNetworking:SendToPeer(id, message_id, string.format("%d,%d,%.6f", unit_id, percent, max_mul))
end

local function receive(data, sender)
    if not enabled() or not Network or not Network:is_client() or type(data) ~= "string" or #data > 32 then return end
    local unit_id, percent, multiplier = data:match("^(%d+),(%d+),([01]%.%d%d%d%d%d%d)$")
    unit_id, percent, multiplier = tonumber(unit_id), tonumber(percent), tonumber(multiplier)
    if not finite(unit_id) or not percent or percent > 100 or not multiplier or multiplier <= 0 or multiplier > 1 then return end

    -- Require the active host, the exact live unit and its existing HUD slot.
    -- If the native value arrived first (including zero), never overwrite it.
    pcall(function()
        local session = session_now()
        local host = session and session:server_peer()
        if not host or sender ~= host:id() or session:peer(sender) ~= host or not host:ip_verified() then return end
        local unit = host:unit()
        local criminals, hud = managers.criminals, managers.hud
        if not alive(unit) or unit:id() ~= unit_id or not criminals or not hud
            or criminals:character_unit_by_peer_id(sender) ~= unit then return end
        local data = criminals:character_data_by_peer_id(sender)
        local slot = data and data.panel_id
        if not slot or slot == HUDManager.PLAYER_PANEL then return end
        local panel = hud._teammate_panels and hud._teammate_panels[slot]
        if not panel or panel._ai ~= false or panel._peer_id ~= sender then return end
        local known = panel._health_data
        if type(known) == "table" and finite(known.total) and known.total > 0 then return end
        hud:set_teammate_health(slot, {current = percent * multiplier, total = 100 * multiplier, max = 100 * multiplier})
    end)
end

Hooks:PostHook(NetworkPeer, "spawn_unit", hook_id, function(peer, spawn_point_id, is_drop_in)
    if is_drop_in ~= true or not enabled() or not Network or not Network:is_server()
        or type(LuaNetworking.SendToPeer) ~= "function" then return end
    local spawned = Hooks:GetReturn()
    if spawned then pcall(publish, peer, spawned) end
end)
LuaNetworking:AddReceiveHook(message_id, hook_id, receive)
installed[hook_id] = true
