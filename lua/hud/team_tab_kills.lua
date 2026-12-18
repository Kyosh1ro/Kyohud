-- Live native deaths are observations, not end-screen totals. No update hook,
-- roster poll, HUD write or networking here; roster events only invalidate cached gear.
local KH = rawget(_G, "kyohud") or rawget(_G, "Kyosh1roHUD") or {}
_G.kyohud, _G.Kyosh1roHUD = KH, KH
local K = KH.team_tab_kills
if not K then
    K = {}
    KH.team_tab_kills = K
    local session, heist
    local peers = {}
    -- Weak damage-extension keys outlive duplicate death notifications but do
    -- not retain victims/corpses. No numeric unit-key history or eviction race.
    local seen = setmetatable({}, {__mode = "k"})

    local function context(net, run)
        if net ~= session or run ~= heist then
            session, heist, peers = net, run, {}
            seen = setmetatable({}, {__mode = "k"})
        end
    end

    local function record(peer, id)
        local r = peers[id]
        if r and r.peer ~= peer then peers[id], r = nil, nil end
        return r
    end

    local function valid_id(id)
        return type(id) == "number" and id >= 1 and id <= 4 and id == math.floor(id)
    end

    local function observe(manager, victim, info)
        if not managers or manager ~= managers.enemy or type(info) ~= "table"
            or not info.result or info.result.type ~= "death" or not victim then return end
        local net = managers.network and managers.network:session()
        local stats = managers.statistics
        local run = stats and stats._global and stats._global.session
        context(net, run)
        if not net or not run then return end
        -- peer_by_unit walks the native peer list. Neither a missing attacker
        -- nor our own unit needs that lookup, even when a slot is being reused.
        local attacker = info.attacker_unit
        if not attacker or not alive(attacker) then return end
        local me = net:local_peer()
        if not me then return end
        local mine = me:unit()
        if attacker == mine then return end
        local my_id = me:id()
        if not valid_id(my_id) then return end
        local damage = victim:character_damage()
        if not damage or seen[damage] then return end
        local base = victim:base()
        local kind = base and base._tweak_table
        if type(kind) ~= "string" or kind == "" or not CopDamage
            or CopDamage.is_civilian(kind) then return end
        local ab = attacker:base()
        if not ab then return end
        if ab.thrower_unit then
            attacker = ab:thrower_unit()
            if attacker == mine or not alive(attacker) then return end
        elseif ab.sentry_gun then
            -- Use the same owner resolution as CopDamage. An unresolved owner
            -- or a converted/bot attacker is never assigned by elimination.
            attacker = ab:get_owner()
            if attacker == mine or not alive(attacker) then return end
        end
        local peer = net:peer_by_unit(attacker)
        local id = peer and peer:id()
        if not valid_id(id) or peer == me or id == my_id or net:peer(id) ~= peer or peer:unit() ~= attacker then return end
        local r = record(peer, id)
        if not r then r = {peer = peer, kills = 0}; peers[id] = r end
        local name = base._stats_name or kind
        local ids = stats.special_unit_ids
        local special
        if type(ids) == "table" and ids[1] and type(name) == "string" and name ~= "" then
            special = false
            for i = 1, #ids do
                if ids[i] == name then special = true; break end
            end
        end
        seen[damage] = true
        r.kills = r.kills + 1
        if special ~= nil then r.specials = (r.specials or 0) + (special and 1 or 0) end
    end

    function K:on_death(manager, victim, info)
        -- No protected reader or diagnostic clock when the feature is off.
        if not (KH.settings and KH.settings.enable_team_tab == true) or _G.IS_VR then return end
        local rt = KH.hud and KH.hud.runtime
        local p = rt and rt._residual_probe
        local start = p and p.active and not p.done and rt:_residual_stamp()
        -- Fragile native reads stay protected; the original callback is neither
        -- replaced nor replayed, and no statistics/gameplay record is mutated.
        pcall(observe, manager, victim, info)
        if start then rt:_residual_record("team_tab_kill_event", start) end
    end

    -- Pure join with the current TAB row, immediately after its live session,
    -- peer and ID checks. No second roster lookup or cached identity proof.
    function K:counts(net, run, peer, id)
        context(net, run)
        if not net or not run then return end
        local r = record(peer, id)
        if r then return r.kills, r.specials end
    end

    function K:depart(net, peer, id)
        if net ~= session then return end
        local r = peers[id]
        if r and r.peer == peer then peers[id] = nil end
        local data = KH.team_tab_data
        if data and data.forget_peer then data:forget_peer(net, peer, id) end
    end
end

-- Shared initialization must not suppress registration in a later context.
if RequiredScript == "lib/managers/criminalsmanager" then
    -- set_unit can reassign an AI loadout without replacing the unit (host or client).
    local function changed(manager)
        local data = KH.team_tab_data
        if data and managers and manager == managers.criminals then data.bots = nil end
    end
    for _, method in ipairs({"add_character", "set_unit", "_remove"}) do
        if type(CriminalsManager[method]) == "function" then
            Hooks:PostHook(CriminalsManager, method, "KyoHUD_TabRoster_" .. method, changed)
        end
    end
elseif RequiredScript == "lib/units/player_team/teamaimovement"
    or RequiredScript == "lib/units/player_team/huskteamaimovement" then
    -- The fallback inventory can be populated after the character was assigned.
    local movement, id = TeamAIMovement, "KyoHUD_TabBotWeapons"
    if RequiredScript == "lib/units/player_team/huskteamaimovement" then
        movement, id = HuskTeamAIMovement, "KyoHUD_TabHuskBotWeapons"
    end
    if movement and type(movement.add_weapons) == "function" then
        Hooks:PostHook(movement, "add_weapons", id, function(actor)
            local bots = KH.team_tab_data and KH.team_tab_data.bots
            if not bots or not actor._unit then return end
            for slot = 1, 4 do
                if bots[slot] and bots[slot].unit == actor._unit then bots[slot] = nil end
            end
        end)
    end
elseif RequiredScript == "lib/managers/enemymanager" then
    Hooks:PostHook(EnemyManager, "on_enemy_died", "KyoHUD_TeamTabDeath", function(manager, victim, info)
        K:on_death(manager, victim, info)
    end)
elseif RequiredScript == "lib/network/base/basenetworksession" then
    Hooks:PostHook(BaseNetworkSession, "remove_peer", "KyoHUD_TeamTabDeparture", function(net, peer, id)
        K:depart(net, peer, id)
    end)
end
