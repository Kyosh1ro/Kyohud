-- Heist-local counts, not the end-screen peer statistics (sent at mission end).
local D = {}
local CHANNEL = "KyoHUD_TeamTab_v1"
local MOD_NAME = "KyoHUD - Killfeed & Combat Score"
local INTERVAL, MAX_AGE = 5, 12
local active, session, heist, seq = nil, nil, nil, 0
local peers = {}

local function integer(n)
    return type(n) == "number" and n >= 0 and n <= 9999999 and n == math.floor(n) and n or nil
end

local function get(obj, name, ...)
    local fn = obj and obj[name]
    if type(fn) ~= "function" then return nil end
    local ok, value = pcall(fn, obj, ...)
    if ok then return value end
end

local function source()
    local net = managers and get(managers.network, "session")
    local stats = managers and managers.statistics
    local rec = stats and stats._global and stats._global.session
    if session ~= net or heist ~= rec then
        session, heist, peers = net, rec, {}
        D.estimate, D.payout, D.bots, D.tab_grid = nil, nil, nil, nil
    end
    return net, stats
end

local function counts(stats)
    local rev = heist and heist.revives
    local players, ai = integer(rev and rev.player_count), integer(rev and rev.npc_count)
    return integer(get(stats, "session_total_kills")), integer(get(stats, "session_total_specials_kills")),
        players and ai and integer(players + ai) or nil
end

local function enabled()
    return kyohud.settings and kyohud.settings.enable_team_tab == true and not _G.IS_VR
end

local function supported(peer)
    if not peer or not get(peer, "synched") or not get(peer, "ip_verified") then return false end
    local mods = get(peer, "synced_mods")
    if type(mods) == "table" then
        for _, entry in ipairs(mods) do
            if type(entry) == "table" and entry.name == MOD_NAME then return true end
        end
    end
    return false
end

local function record(id, peer)
    local r = peers[id]
    if not r or r.peer ~= peer then r = {peer = peer}; peers[id] = r end
    return r
end

local tree_letters = {"M", "E", "T", "G", "F"}
local function allocation(points)
    if type(points) ~= "table" or #points ~= 15 then return end
    local groups = {}
    for i, initial in ipairs(tree_letters) do
        local offset = (i-1)*3
        local a, b, c = tonumber(points[offset+1]), tonumber(points[offset+2]), tonumber(points[offset+3])
        if not integer(a) or not integer(b) or not integer(c) or a > 99 or b > 99 or c > 99 then return end
        groups[i] = string.format("%s:%02d %02d %02d", initial, a, b, c)
    end
    return table.concat(groups, "  ")
end

local function perk_from_deck(deck)
    if type(deck) ~= "table" or type(deck.name_id) ~= "string" then return end
    local name = get(managers.localization, "text", deck.name_id)
    if type(name) == "string" and name ~= "" and name ~= deck.name_id and not name:match("^ERROR:") then return name end
end

local function decode_build(r, token, trees, decks)
    local build = get(trees, "unpack_from_string", token)
    if type(build) ~= "table" then
        r.build_pending = "source"
        return
    end
    r.build_pending = nil
    local points, spec = token:match("^([^%-]*)%-?(.*)$")
    -- The game's split drops empty fields. Never shift a missing subtree into
    -- its neighbour, even if a modded string contains extra fields at the end.
    if points:match("^%d[%d_]*%d$") and not points:find("__", 1, true) then r.skills = allocation(build.skills) end
    local id = spec:match("^(%d+)_%d+$")
    local deck = id and decks and decks[tonumber(id)]
    if type(deck) == "table" and type(deck.name_id) == "string" then
        local perk = perk_from_deck(deck)
        if perk then
            r.perk = perk
        else
            r.build_pending, r.build_deck = "name", deck
        end
    end
end

-- NetworkPeer:skills reads just the skill slot of the native outfit. Do not
-- resolve weapons, send a build request, or decode an unchanged outfit again.
-- Source and translation failures are transient: retry them at most once per
-- second while open. A malformed token or spec id is permanent and never
-- retried; unknown fields stay nil either way.
local function read_build(r, peer, now)
    local outfit = get(peer, "profile", "outfit_string")
    local trees = managers.skilltree
    local decks = tweak_data and tweak_data.skilltree and tweak_data.skilltree.specializations
    if outfit ~= r.outfit or trees ~= r.trees or decks ~= r.decks then
        r.outfit, r.trees, r.decks, r.skills, r.perk = outfit, trees, decks, nil, nil
        r.w_outfit, r.w_pi, r.w_si, r.w_parsed, r.primary_factory, r.secondary_factory = nil, nil, nil, nil, nil, nil
        r.build_pending, r.next_build_try, r.build_deck = nil, nil, nil
        if type(outfit) ~= "string" or #outfit == 0 or #outfit > 32768 or not trees then return end
    else
        if not r.build_pending or not now then return end
        if r.next_build_try and now < r.next_build_try then return end
    end
    r.next_build_try = (now or 0) + 1
    if r.build_pending == "name" then
        local perk = perk_from_deck(r.build_deck)
        if perk then
            r.perk = perk
            r.build_pending = nil
        end
        return -- no repeated unpack while only the name lookup is pending
    end
    local token = get(peer, "skills")
    if token == nil then
        r.build_pending = "source"
        return
    end
    if type(token) ~= "string" or #token == 0 or #token > 128 then
        r.build_pending = nil
        return
    end
    decode_build(r, token, trees, decks)
end

-- Humans use their published loadout, never their currently drawn weapon.
-- Crafted inventory getters can sell/acquire equipment; avoid them entirely.
local PRIMARY_SEL, SECONDARY_SEL = 2, 1
local FACTORY_CACHE_MAX = 96
local factory_cache, factory_order = {}, {}
local factory_manager, factory_weapon_table, factory_definitions, factory_lookup
local outfit_primary_index, outfit_secondary_index

local function is_alive(u)
    if type(u) ~= "table" and type(u) ~= "userdata" then return false end
    local ok, v = pcall(alive, u)
    return ok and v == true
end

local function lookup(obj, name) return obj[name] end

local function field(obj, name)
    if obj == nil then return nil end
    local ok, v = pcall(lookup, obj, name)
    if ok then return v end
end

-- outfit_string prefixes the mask with one space; outfit_string_from_list does not.
-- Skip only that separator, keeping empty fields inside either form in their slots.
local function outfit_field(outfit, index)
    if not integer(index) then return nil end
    local n, start = 1, outfit:sub(1, 1) == " " and 2 or 1
    while true do
        local sep = outfit:find(" ", start, true)
        if not sep then return n == index and outfit:sub(start) or nil end
        if n == index then return outfit:sub(start, sep - 1) end
        n, start = n + 1, sep + 1
    end
end

local function outfit_indexes()
    if outfit_primary_index then return outfit_primary_index, outfit_secondary_index end
    local bm = managers and managers.blackmarket
    local p = get(bm, "outfit_string_index", "primary")
    local s = get(bm, "outfit_string_index", "secondary")
    if integer(p) and integer(s) then outfit_primary_index, outfit_secondary_index = p, s end
    return outfit_primary_index, outfit_secondary_index
end

local function valid_weapon(weapon_id)
    if type(weapon_id) ~= "string" or weapon_id == "" then return false end
    local w = tweak_data and tweak_data.weapon
    local entry = type(w) == "table" and w[weapon_id] or nil
    return type(entry) == "table" and type(entry.name_id) == "string" or false
end

local function selection_index_of(weapon_id)
    local w = tweak_data and tweak_data.weapon
    local entry = w and w[weapon_id]
    local ud = entry and entry.use_data
    local si = ud and ud.selection_index
    if integer(si) and (si == 1 or si == 2) then return si end
end

-- The upgrade lookup scans every weapon upgrade, so both resolved ids and
-- stable misses are cached by factory, bounded FIFO. The cache is invalidated
-- on upgrades manager, weapon tweak table, native definitions table and
-- lookup function identity, and reset on heist change. An absent manager, a
-- missing lookup function or a thrown call is transient: nothing is cached
-- and the lookup is retried. A successful call without a usable weapon id is
-- a stable miss cached explicitly as false. Malformed or oversized factories
-- and missing sources are never looked up, and a cached miss is returned
-- explicitly as nil.
local function resolve_factory(factory)
    if type(factory) ~= "string" or factory == "" or #factory > 128 then return nil end
    local upgrades = managers and managers.upgrades
    local w = tweak_data and tweak_data.weapon
    if type(w) ~= "table" or not upgrades then return nil end
    local fn = upgrades.weapon_upgrade_by_factory_id
    if type(fn) ~= "function" then return nil end
    local ud = tweak_data.upgrades
    local definitions = type(ud) == "table" and ud.definitions or nil
    if upgrades ~= factory_manager or w ~= factory_weapon_table
        or definitions ~= factory_definitions or fn ~= factory_lookup then
        factory_manager, factory_weapon_table = upgrades, w
        factory_definitions, factory_lookup = definitions, fn
        factory_cache, factory_order = {}, {}
    end
    local hit = factory_cache[factory]
    if hit ~= nil then return hit or nil end
    local ok, upgrade = pcall(fn, upgrades, factory)
    local weapon_id
    if ok and type(upgrade) == "table" then weapon_id = upgrade.weapon_id end
    if not valid_weapon(weapon_id) then weapon_id = nil end
    if not ok then return nil end
    if factory_cache[factory] == nil then
        factory_order[#factory_order + 1] = factory
        if #factory_order > FACTORY_CACHE_MAX then
            factory_cache[table.remove(factory_order, 1)] = nil
        end
    end
    factory_cache[factory] = weapon_id or false
    return weapon_id
end

-- Raw factory tokens come from r.outfit (set by read_build; never a second
-- peer profile fetch), reparsed only when the outfit or the two native outfit
-- indexes change. Missing indexes are never final: parsing is retried until
-- the blackmarket indexes arrive. Tokens are resolved through the bounded
-- shared factory cache with current source identity on every read, so a late
-- upgrades manager or changed native definitions never leave stale ids. Empty
-- fields and literal "nil" tokens stay absent, and a resolved weapon whose
-- selection index contradicts its slot is dropped.
local function published_loadout(r)
    local pi, si = outfit_indexes()
    if not (r.w_parsed and r.w_outfit == r.outfit and r.w_pi == pi and r.w_si == si) and pi and si then
        r.w_outfit, r.w_pi, r.w_si, r.w_parsed = r.outfit, pi, si, true
        local outfit = r.outfit
        local function token(index)
            local t = type(outfit) == "string" and #outfit > 0 and #outfit <= 32768
                and outfit_field(outfit, index) or nil
            if type(t) == "string" and t ~= "" and t ~= "nil" then return t end
        end
        r.primary_factory, r.secondary_factory = token(pi), token(si)
    end
    local primary = r.primary_factory and resolve_factory(r.primary_factory) or nil
    local secondary = r.secondary_factory and resolve_factory(r.secondary_factory) or nil
    if primary then
        local sel = selection_index_of(primary)
        if sel and sel ~= PRIMARY_SEL then primary = nil end
    end
    if secondary then
        local sel = selection_index_of(secondary)
        if sel and sel ~= SECONDARY_SEL then secondary = nil end
    end
    return primary, secondary
end

-- Unit name fallback: a canonical playable id is confirmed first, and the
-- factory resolver is only tried when the name is not itself a weapon id.
local function weapon_id_from_name(name_id)
    if type(name_id) ~= "string" or name_id == "" then return nil end
    if name_id:find("crew", 1, true) then return nil end
    if valid_weapon(name_id) then return name_id end
    return resolve_factory(name_id)
end

-- A native _factory_id is authoritative. If present but unsupported the result
-- is nil; it is never substituted with a generic NPC get_name_id. Without a
-- factory, the non-NPC name is preferred over the generic crew default.
local function unit_weapon_id(unit)
    local base = get(unit, "base")
    if not base then return nil end
    local factory = field(base, "_factory_id")
    if type(factory) == "string" and factory ~= "" then
        return resolve_factory(factory:gsub("_npc$", ""))
    end
    return weapon_id_from_name(get(base, "non_npc_name_id") or get(base, "get_name_id"))
end

-- AI has no peer profile. Resolve one real slot on arrival/replacement and
-- invalidate on add_weapons rather than polling an incomplete inventory.
local function bot_weapon(unit)
    local inv = get(unit, "inventory")
    if inv then
        for slot = PRIMARY_SEL, SECONDARY_SEL, -1 do
            local weapon = get(inv, "unit_by_selection", slot)
            local id = is_alive(weapon) and unit_weapon_id(weapon)
            if id then return id end
        end
    end
end

-- Both TeamAIBase and HuskTeamAIBase receive this loadout from the host.
-- HUD slots do not identify the local blackmarket's henchman presets.
local function bot_loadout(unit)
    if not is_alive(unit) then return end
    local loadout = field(get(unit, "base"), "_loadout")
    if type(loadout) ~= "table" then loadout = nil end
    local factory = loadout and loadout.primary
    local primary
    if type(factory) == "string" and factory ~= "" then
        primary = resolve_factory(factory:gsub("_npc$", ""))
    end
    primary = primary or bot_weapon(unit)
    local upgrades = tweak_data and tweak_data.upgrades
    if not loadout or not upgrades then return primary, factory end
    local ability = upgrades.crew_ability_definitions and upgrades.crew_ability_definitions[loadout.ability]
    local boost = upgrades.crew_skill_definitions and upgrades.crew_skill_definitions[loadout.skill]
    return primary, factory, ability and ability.icon, boost and boost.icon
end

local function published_field(bm, raw, key)
    local value = outfit_field(raw, get(bm, "outfit_string_index", key))
    if value and value ~= "" and value ~= "nil" then return value end
    return nil
end

-- As in the vanilla peer HUD, detection belongs to the whole outfit. Never
-- call the local weapon getters to compute it; those can modify an inventory.
local function protection(r, peer, me, primary, secondary, team_bonus, lerp, now)
    local bm, raw = managers.blackmarket, r.outfit
    local catalog = tweak_data and tweak_data.blackmarket
    local armors = catalog and catalog.armors
    if not bm or type(armors) ~= "table" then r.armor_market = nil; return end
    local weapons = tweak_data.weapon
    if r.armor_market == bm and r.armor_catalog == armors and r.armor_weapons == weapons
        and r.armor_primary == primary and r.armor_secondary == secondary
        and r.armor_outfit == raw and r.armor_bonus == team_bonus and r.armor_lerp == lerp
        and (not r.armor_retry or not now or now < r.armor_retry) then
        return r.worn, r.risk
    end
    r.armor_sample = now
    r.armor_market, r.armor_catalog, r.armor_weapons = bm, armors, weapons
    r.armor_primary, r.armor_secondary = primary, secondary
    r.armor_outfit, r.armor_bonus, r.armor_lerp = raw, team_bonus, lerp
    local id, offset
    local local_fallback = peer == me and (raw == nil or raw == "")
    if local_fallback then
        id = get(bm, "equipped_armor", true, true)
        local unit = get(managers.player, "player_unit")
        local settings = is_alive(unit) and get(get(unit, "base"), "suspicion_settings")
        offset = settings and settings.hud_offset
    elseif type(raw) == "string" and #raw > 0 and #raw <= 32768 then
        -- Native string.split drops empty fields. A gap after the armor cannot
        -- change its ID, but must not shift later equipment into the risk calculation.
        local gap = raw:find("  ", 1, true)
        if not gap or published_field(bm, raw:sub(1, gap - 1), "armor") then
            id = get(peer, "armor_id", true) -- current state, not the selected armor or its skin
        end
        local factories = weapons and weapons.factory
        if not gap and armors[id] and primary and secondary and factories and factories[r.primary_factory] and factories[r.secondary_factory]
            and published_field(bm, raw, "primary_blueprint") and published_field(bm, raw, "secondary_blueprint") then
            -- The decoder supplies defaults for absent equipment. Only ask for
            -- the native risk when both published weapons and the rest are known.
            local melee = published_field(bm, raw, "melee_weapon")
            local modifier = tonumber(published_field(bm, raw, "concealment_modifier"))
            if catalog.melee_weapons and catalog.melee_weapons[melee] and modifier and math.abs(modifier) < math.huge then
                offset = get(bm, "get_suspicion_offset_of_peer", peer, lerp)
            end
        end
    end
    r.worn = type(armors[id]) == "table" and id or nil
    r.risk = r.worn and type(offset) == "number" and offset >= 0 and offset <= lerp and math.round(offset * 100) or nil
    r.armor_retry = (local_fallback or not r.risk) and ((now or 0) + 1) or nil
    return r.worn, r.risk
end

local function latency(r, peer, now)
    if not now then return end
    if not r.next_ping or now >= r.next_ping then
        r.next_ping = now + 1
        local qos = get(peer, "qos")
        local n = type(qos) == "table" and qos.ping
        r.ping = type(n) == "number" and n >= 0 and n < math.huge and math.floor(n) or nil
    end
    return r.ping
end

local function ask(r, id, peer, now)
    if not heist or not now then return end
    if LuaNetworking and LuaNetworking.SendToPeer and (not r.next_request or now >= r.next_request) then
        r.next_request = now + INTERVAL
        if supported(peer) then
            seq = seq % 99999999 + 1
            r.pending = tostring(seq)
            LuaNetworking:SendToPeer(id, CHANNEL, "Q:" .. r.pending)
        end
    end
    if r.received and now >= r.received and now - r.received <= MAX_AGE then return r.kills, r.specials, r.revives end
end

-- Totals and observations overlap: never add them. A stale total remains a
-- lower bound, as do locally seen deaths (including a drop-in's first death).
-- Keep a per-occupant floor so expiry or an older reply cannot move backwards.
local function remote_counts(r, id, peer, now)
    local observed = kyohud.team_tab_kills
    if observed then
        local k, s = observed:counts(session, heist, peer, id)
        if k and (not r.floor_k or k > r.floor_k) then r.floor_k = k end
        if s and (not r.floor_s or s > r.floor_s) then r.floor_s = s end
    end
    local k, s, v = ask(r, id, peer, now)
    local fk, fs = r.floor_k, r.floor_s
    return fk, fs, v, fk ~= nil and k ~= fk or nil, fs ~= nil and s ~= fs or nil
end

local function receive(payload, sender)
    if not enabled() or type(payload) ~= "string" or #payload > 44 or not integer(sender) or sender < 1 or sender > 4 then return end
    local net, stats = source()
    if not net or not heist or not LuaNetworking.SendToPeer then return end
    local me = net:local_peer()
    local my_id = me and integer(me:id())
    if not my_id or my_id < 1 or my_id > 4 or my_id == sender then return end
    local peer = net:peer(sender)
    if not peer or peer == me or peer:id() ~= sender then return end
    local now = get(Application, "time")
    if not now then return end
    local r = record(sender, peer)
    local token = payload:match("^Q:(%d+)$")
    if token then
        if #token > 8 or (r.next_reply and now < r.next_reply) or not supported(peer) then return end
        r.next_reply = now + INTERVAL
        local k, s, v = counts(stats)
        LuaNetworking:SendToPeer(sender, CHANNEL, table.concat({"R", token, k or "-", s or "-", v or "-"}, ":"))
        return
    end
    if not active or not r.pending or not r.next_request or now > r.next_request or not supported(peer) then return end
    local nonce, k, s, v = payload:match("^R:(%d+):([%d%-]+):([%d%-]+):([%d%-]+)$")
    if nonce ~= r.pending then return end
    local function valid(n) return n == "-" or (#n <= 7 and n:match("^%d+$")) end
    if not valid(k) or not valid(s) or not valid(v) then return end
    k, s = tonumber(k), tonumber(s)
    if k and s and s > k then return end
    r.received, r.pending = now, nil
    r.kills, r.specials, r.revives = k, s, tonumber(v)
    -- A response can arrive between the last refresh and key release.
    if k and (not r.floor_k or k > r.floor_k) then r.floor_k = k end
    if s and (not r.floor_s or s > r.floor_s) then r.floor_s = s end
end

if LuaNetworking and type(LuaNetworking.AddReceiveHook) == "function" then
    LuaNetworking:AddReceiveHook(CHANNEL, "KyoHUD_HeistTeamStats", function(payload, sender)
        pcall(receive, payload, sender) -- a peer may leave during a network callback
    end)
end

function D:open(hud)
    source()
    if self.bot_hud ~= hud then
        self.estimate, self.payout, self.tab_grid = nil, nil, nil
        self.bots, self.bot_hud = nil, hud
    end
    active = hud
end
function D:forget_peer(net, peer, id)
    if session == net and peers[id] and peers[id].peer == peer then peers[id] = nil end
end
function D:close(hud)
    if active ~= hud then return end
    active = nil
    for _, r in pairs(peers) do
        r.pending, r.next_ping, r.ping = nil, nil, nil
        r.reopening = true
    end
end

function D:reset(hud)
    if active and active ~= hud then return end
    active, session, heist, peers = nil, nil, nil, {}
    self.estimate, self.payout, self.bots, self.bot_hud, self.tab_grid = nil, nil, nil, nil, nil
    factory_cache, factory_order = {}, {}
    factory_manager, factory_weapon_table, factory_definitions, factory_lookup = nil, nil, nil, nil
    outfit_primary_index, outfit_secondary_index = nil, nil
end

-- A view owns its scratch space for one press. Public callers without a
-- buffer still get detached snapshots. Never reuse an occupant's values.
function D:rows(hud, report, stamp, buffer)
    local net, stats = source()
    local me = net and net:local_peer()
    local list = managers and get(managers.criminals, "characters")
    if not net or not me or type(list) ~= "table" then
        if report then report(not net and "roster.session" or not me and "roster.local_peer" or "roster.characters") end
        return nil
    end
    local my_id, now = me:id(), get(Application, "time")
    local showing = active == hud and enabled()
    local force = not buffer or buffer.force or buffer.session ~= net or buffer.heist ~= heist
        or buffer.market ~= managers.blackmarket or buffer.me ~= me
    -- Four loadouts keyed by occupant identity across presses, never panels or render receipts.
    if not self.bots or self.bots.manager ~= managers.criminals or self.bots.me ~= me
        or self.bots.market ~= managers.blackmarket
        or (buffer and buffer.force) then
        self.bots = {manager = managers.criminals, me = me, market = managers.blackmarket}
    end
    local bots = self.bots
    local slow = force or not now or not buffer.now or now < buffer.now or now >= buffer.next_static
    local team_bonus
    if slow then
        team_bonus = showing and get(managers.blackmarket, "team_visibility_modifiers")
        if buffer then
            buffer.next_static, buffer.force = (now or 0) + 1, nil
            buffer.session, buffer.heist, buffer.me = net, heist, me
            buffer.market, buffer.bonus = managers.blackmarket, team_bonus
        end
    else
        team_bonus = buffer.bonus
    end
    local player_tweak = tweak_data and tweak_data.player
    local lerp = player_tweak and player_tweak.SUSPICION_OFFSET_LERP or .75
    local colors = tweak_data and tweak_data.chat_colors or {}
    local rows = buffer and buffer.rows or {}
    if buffer then
        buffer.now = now
        rows[1], rows[2], rows[3], rows[4] = nil, nil, nil, nil
    end
    for _, rec in ipairs(list) do
        local data = rec.taken and rec.data
        local slot = data and integer(data.panel_id)
        -- Local mugshots return before assigning panel_id; the HUD reserves PLAYER_PANEL.
        if data and data.panel_id == nil and data.ai ~= true and rec.peer_id == my_id
            and integer(my_id) and my_id >= 1 and my_id <= 4 then
            slot = integer(HUDManager and HUDManager.PLAYER_PANEL)
        end
        if slot and slot >= 1 and slot <= 4 then
            local ai, id = data.ai == true, rec.peer_id
            local peer = not ai and id and (id == my_id and me or net:peer(id))
            local row = buffer and buffer[slot] or {}
            local same = not force and row.rec == rec and row.peer == peer and row.ai == ai
                and row.character == rec.name and row.unit == rec.unit and row.data == data
            local bot = ai and showing and bots[slot]
            if bot and (bot.rec ~= rec or bot.data ~= data or bot.unit ~= rec.unit or bot.character ~= rec.name
                or bot.upgrades ~= tweak_data.upgrades or bot.weapons ~= tweak_data.weapon) then bot = nil end
            local refresh = not same or (ai and not bot) or (not ai and slow)
            local name = not refresh and row.name
            if not name then name = ai and managers.localization:text("menu_" .. rec.name) or get(peer, "name") end
            if name and name ~= "" then
                local k, s, v, kp, sp, skills, perk, ping
                local r
                if peer == me then k, s, v = counts(stats) end
                if showing and peer and integer(id) and id >= 1 and id <= 4 and peer:id() == id then
                    r = record(id, peer)
                    if peer ~= me then k, s, v, kp, sp = remote_counts(r, id, peer, now) end
                    -- Native profile is a change hint, never a substitute for the
                    -- peer getter. Custom providers get a periodic refresh too.
                    local profile = type(peer) == "table" and rawget(peer, "_profile")
                    local hint = type(profile) == "table" and rawget(profile, "outfit_string")
                    if refresh or hint ~= r.raw_outfit then
                        local rt, start
                        if stamp then rt, start = stamp() end
                        read_build(r, peer, now)
                        r.raw_outfit = hint
                        if start then rt:_residual_record("team_tab_profile", start) end
                    end
                    skills, perk, ping = r.skills, r.perk, peer == me and 0 or latency(r, peer, now)
                end
                local primary_weapon, secondary_weapon, armor, risk
                if showing then
                    if ai then
                        if not bot then
                            local rt, start
                            if stamp then rt, start = stamp() end
                            bot = {rec=rec, data=data, unit=rec.unit, character=rec.name,
                                upgrades=tweak_data.upgrades, weapons=tweak_data.weapon}
                            bot.primary, bot.factory, bot.ability, bot.boost = bot_loadout(rec.unit)
                            bots[slot] = bot
                            if start then rt:_residual_record("team_tab_bot_read", start) end
                        end
                        primary_weapon, row.bot_factory = bot.primary, bot.factory
                        row.bot_ability, row.bot_boost = bot.ability, bot.boost
                    elseif r then
                        local upgrades = tweak_data and tweak_data.upgrades
                        local definitions = upgrades and upgrades.definitions
                        if refresh or row.outfit ~= r.outfit or row.definitions ~= definitions
                            or row.upgrades ~= managers.upgrades or row.catalog ~= tweak_data.weapon then
                            primary_weapon, secondary_weapon = published_loadout(r)
                            if buffer then
                                row.outfit, row.definitions = r.outfit, definitions
                                row.upgrades, row.catalog = managers.upgrades, tweak_data.weapon
                            end
                        else
                            primary_weapon, secondary_weapon = row.primary_weapon, row.secondary_weapon
                        end
                        local rt, start
                        if stamp then rt, start = stamp() end
                        -- A quick reopen may reuse a complete published reading, never a
                        -- fallback or a retry. The full outfit/bonus key still has to match.
                        if r.reopening then
                            r.reopening = nil
                            if r.armor_retry or not now or not r.armor_sample or now < r.armor_sample
                                or now - r.armor_sample >= (peer == me and 1 or 3) then r.armor_market = nil end
                        end
                        armor, risk = protection(r, peer, me, primary_weapon, secondary_weapon, team_bonus, lerp, now)
                        if start then rt:_residual_record("team_tab_armor_read", start) end
                    end
                end
                if buffer then
                    row.bot_source = ai and bots[slot] or nil
                    buffer[slot] = row
                    row.rec, row.peer, row.character, row.unit, row.data = rec, peer, rec.name, rec.unit, data
                end
                row.name, row.ai, row.kills, row.specials, row.revives = name, ai, k, s, v
                row.kills_partial, row.specials_partial = kp, sp
                row.skills, row.perk, row.ping = skills, perk, ping
                row.armor, row.detection_risk = armor, risk
                row.detection_maxed = risk ~= nil and risk == math.round(lerp * 100)
                if not showing or not ai then row.bot_factory, row.bot_ability, row.bot_boost = nil, nil, nil end
                row.primary_weapon, row.secondary_weapon = primary_weapon, secondary_weapon
                row.color = colors[ai and #colors or id] or Color.white
                rows[slot] = row
            end
        end
    end
    for slot = 1, 4 do
        if not rows[slot] or not rows[slot].ai then bots[slot] = nil end
        if buffer and not rows[slot] then buffer[slot] = nil end
    end
    return rows
end

kyohud.team_tab_data = D
return D
