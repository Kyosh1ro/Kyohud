-- Standalone development mod. Nothing below is loaded by the shipped HUD.
if RequiredScript ~= "lib/managers/hudmanagerpd2" or not HUDManager or not Hooks then return end
local KD = rawget(_G, "KyoDebug") or { _kyodebug = true }
if type(KD) ~= "table" or KD._kyodebug ~= true or KD.profiler then return end
_G.KyoDebug = KD
KD.profiler = true

local WARMUP, WINDOW, MAX_FRAMES, MAX_CAPTURES = 3, 20, 12000, 12
local current, owner, warm, last, serial = nil, nil, nil, nil, 0
local PERIOD, COMBAT_INTERVAL, MAX_COMBAT = 120, 60, 2
local used = {}
local anchor, last_count, combat_windows
local blocked, next_check

-- Read once in KyoDebug's own loader context. No file = ordinary automatic
-- profiler. A malformed selection never silently starts the automatic windows.
local options = { arrival="enable_crew", vitals="enable_player", ability="enable_equipment",
    bag=true, vip="enable_assault", pnr="enable_alerts", reminder="enable_objectives",
    announcement="enable_hud_foundation", peer="enable_crew", interaction="enable_interaction_bar",
    flicker="enable_hud_foundation", chat="enable_wide_chat", zones="enable_buffs", impact="enable_killfeed" }
local function selection()
    if type(ModPath) ~= "string" or not io or type(io.open) ~= "function" then return end
    local f = io.open(ModPath .. "r12_capture.txt", "rb")
    if not f then return end
    local ok, value = pcall(f.read, f, 64)
    pcall(f.close, f)
    if not ok or not value or #value >= 64 then return false end
    local id = value:match("^%s*([a-z]+)%s*$")
    return options[id] and id or false
end
local selected, focus = pcall(selection)
if not selected or focus == false then return end
local focus_done, vital_health, vital_armor
local function active(kh)
    local s, h = kh.settings, kh.hud
    if not s or not h or not h.runtime._mounted or s.enable_hud_foundation ~= true then return false end
    if focus == "bag" then return s.enable_crew == true or s.enable_player == true end
    return s[options[focus]] == true
end

local function finite(x)
    return type(x) == "number" and x > -math.huge and x < math.huge
end

local function read_number(fn, ...)
    if type(fn) ~= "function" then return end
    local ok, x = pcall(fn, ...)
    if ok and finite(x) and x >= 0 then return x end
end

-- ModPath is shared and changes with the loader. Verify each callable separately.
local function owned(fn, file)
    if type(fn) ~= "function" or not debug or type(debug.getinfo) ~= "function" then return false end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if not ok or not info or type(info.source) ~= "string" then return false end
    local path = "/" .. info.source:lower():gsub("^[@=]", ""):gsub("\\", "/"):gsub("/+", "/")
    local suffix = "/mods/kyodev/lua/" .. file .. ".lua"
    return path:sub(-#suffix) == suffix and not path:find("/../", 1, true)
        and path:find("/mods/", 1, true) == #path - #suffix + 1
end

local function emit(kind, c, data)
    pcall(log, "[KyoDebug] PERF " .. kind .. " mods/kyodev/ id=" .. c.id .. " " .. data)
end

local function memory(c)
    local kb = read_number(collectgarbage, "count")
    if kb then c.peak = math.max(c.peak or kb, kb) end
    return kb
end

-- A temporary per-function bracket measures just kyodev, not all HUDManager hooks.
-- No pcall around the original: errors propagate, and nil holes/arity survive.
local function bucket(c, name)
    local row = { name = name, n = 0, valid = 0, sum = 0, peak = 0, slow = 0, slow5 = 0, slow10 = 0 }
    c.phases[#c.phases+1] = row
    return row
end

local function latest(kh)
    local kills = kh._kills
    return type(kills) == "table" and kills[#kills]
end

-- Attribute a whole draw to its newest entry, not to the current mission
-- mode. Mixed rows still count once. No game manager queries here.
local function feed_kind(kh)
    local last = latest(kh)
    if type(last) ~= "table" or not kh.settings or not kh.settings.enable_killfeed then return "idle" end
    if last.action == "pager_answered" then return "pager" end
    return last.stealth and "stealth" or "other"
end

local function feed_trigger(kh)
    if type(kh) ~= "table" or kh.hud or kh._debug_preview_active or (used.stealth and used.pager) then return end
    local kind = feed_kind(kh)
    if (kind == "stealth" or kind == "pager") and not used[kind] then return kind end
end

local function record(row, ms)
    row.n = row.n + 1
    if not ms or not finite(ms) then return end
    row.valid = row.valid + 1
    row.sum = row.sum + ms
    row.peak = math.max(row.peak, ms)
    if ms >= 2 - 1e-7 then row.slow = row.slow + 1 end
    if ms >= 5 - 1e-7 then row.slow5 = row.slow5 + 1 end
    if ms >= 10 - 1e-7 then row.slow10 = row.slow10 + 1 end
end

-- Classic only. Inspect method slots at the existing query, never call them.
-- Keep functions, not game objects. Resolve source tags after the timing window.
local MARKET = "lib/managers/blackmarketmanager"
local FACTORY = "lib/managers/weaponfactorymanager"
local SOURCES = {
    {"base", "damage_multiplier"},
    {"market", "damage_multiplier", MARKET},
    {"ignore", "ignore_damage_upgrades", MARKET},
    {"modified", "is_weapon_modified", MARKET},
    {"convert", "_convert_add_to_mul", MARKET},
    {"factory_id", "get_factory_id_by_weapon_id", FACTORY},
    {"ammo", "get_ammo_data_from_weapon", FACTORY},
    {"assembled", "get_assembled_blueprint", FACTORY},
    {"forbidden", "_get_forbidden_parts", FACTORY},
    {"override", "_get_override_parts", FACTORY},
    {"part", "_part_data", FACTORY},
    {"valid_part", "is_part_valid", FACTORY},
    {"clone", "deep_clone", "core/lib/utils/coretable"}
}

-- Do not invoke a custom __index. False = missing, true = opaque.
local function method(object, key)
    for _ = 1, 8 do
        if object == nil then return false end
        if type(object) ~= "table" then return true end
        local value = rawget(object, key)
        if value ~= nil then return type(value) == "function" and value or true end
        local mt = getmetatable(object)
        if mt == nil then return false end
        if type(mt) ~= "table" then return true end
        object = rawget(mt, "__index")
    end
    return true
end

local function inspect_sources(probe, base)
    if type(base) == "table" and type(rawget(base, "_blueprint")) == "table" then
        probe.bp = probe.bp + 1
    end
    local m = rawget(_G, "managers")
    for i, spec in ipairs(SOURCES) do
        local owner = _G
        if not spec[3] then owner = base
        elseif spec[3] == MARKET then owner = m and rawget(m, "blackmarket")
        elseif spec[3] == FACTORY then owner = m and rawget(m, "weapon_factory") end
        local fn = method(owner, spec[2])
        if probe[i] == nil then
            probe[i] = fn
        elseif fn ~= probe[i] and probe.changed[i] == nil then
            probe.changed[i] = fn
        end
    end
end

local function source_tag(fn, expected)
    if fn == false then return "missing" end
    if type(fn) ~= "function" or not debug then return "unknown" end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if not ok or not info or info.what ~= "Lua" or type(info.source) ~= "string"
            or #info.source > 256 then return "unknown" end
    local path = info.source:lower():gsub("^[@=]", ""):gsub("\\", "/"):gsub("%.lua$", "")
    if expected then return path == expected and "file" or "other" end
    if path == "lib/units/weapons/newraycastweaponbase" then return "new" end
    if path == "lib/units/weapons/raycastweaponbase" then return "ray" end
    return "other"
end

local function source_summary(probe)
    local fields = {string.format(" compat_n=%d compat_err=%d bp_table=%d compat_cap=%d",
        probe.n, probe.errors, probe.bp, probe.capped and 1 or 0)}
    if probe.n > 0 and probe.errors == 0 then
        for i, spec in ipairs(SOURCES) do
            local tag = source_tag(probe[i], spec[3])
            if probe.changed[i] ~= nil then tag = tag .. ">" .. source_tag(probe.changed[i], spec[3]) end
            fields[#fields+1] = "src_" .. spec[1] .. "=" .. tag
        end
    end
    return table.concat(fields, " ")
end

local function attach(c, object, key, original, name, split)
    local p = bucket(c, name)
    -- Native visibility inherits its methods: restore the original *slot*, including nil.
    p.object, p.key, p.original = object, key, rawget(object, key)
    local short = split and bucket(c, name .. "_short")
    local feed, impact
    local counted = focus == "impact" and name == "kill_event"
    if name == "killfeed" and (not c.rt or focus == "impact") then
        feed = {}
        for _, kind in ipairs({"idle", "other", "stealth", "pager", "build", "reuse"}) do
            feed[kind] = bucket(c, "feed_" .. kind)
        end
        if focus == "impact" then
            feed.single, feed.group = bucket(c, "feed_single"), bucket(c, "feed_group")
            feed.coexist = bucket(c, "feed_coexist")
        end
    elseif name == "impact_draw" then
        impact = {build=bucket(c, "impact_build"), reuse=bucket(c, "impact_reuse"),
            unretained=bucket(c, "impact_unretained")}
    end
    -- Only the vitals window wraps get_actor. Route by the requested channel,
    -- not by its return value: an absent source still needs a fresh lookup.
    local channels, edges
    local captures = focus == "vitals" and name == "player_capture"
    if captures then c.short_checked, c.short_full = 0, 0 end
    if name == "actor_snapshot" then
        channels = {custom_radial = bucket(c, "actor_dodge"), info_meter = bucket(c, "actor_meter")}
    elseif name == "dodge_apply" then
        edges = {start = bucket(c, "dodge_start"), clear = bucket(c, "dodge_clear"), idle = bucket(c, "dodge_idle")}
    end
    local function completed(start, previous, row, ...)
        if current == c then
            local stop = read_number(c.clock)
            local ms = start and stop and stop >= start and (stop - start) * 1000
            record(short and object._update_ran_now == false and short or row, ms)
            if focus then
                local result = ...
                if not result and (name == "announcement_open" or name == "announcement_frame") then
                    c.notice = c.notice or select(2, ...) or name
                end
                if (name == "native_read" and result == nil) or (result == false and (
                    name == "native_write" or name == "native_acquire" or name == "native_release"
                    or name == "assault_light" or name == "assault_full" or name == "pnr_check" or name == "player_repair"
                    or name == "items_carrier" or name == "crew_check" or name == "objective_check" or name == "backdrop_check")) then
                    c.refusals = c.refusals + 1
                    c.first_refusal = c.first_refusal or name
                end
            end
            if feed then
                record(feed[feed_kind(object)], ms)
                local row = object._killfeed_row
                if row and not row.retiring then record(previous == row and feed.reuse or feed.build, ms) end
                if feed.group then
                    if c.pending > 0 then record(c.pending > 1 and feed.group or feed.single, ms) end
                    c.pending = 0
                    local view = object._dynamic_feed or row
                    local banner, medal = object._feed_banner_view, object._feed_medal_view
                    if view and not view.retiring and banner and not banner.retiring and medal and not medal.retiring then
                        record(feed.coexist, ms)
                    end
                end
            elseif counted then
                -- Count accepted publications, not retained cards (the queue can be full).
                local entry = latest(object)
                if entry and entry ~= previous then c.pending = math.min(2, c.pending + 1) end
            elseif impact then
                local view = object._dynamic_feed
                if not view or view.retiring then record(impact.unretained, ms)
                else record(previous == view and impact.reuse or impact.build, ms) end
            end
        end
        return ...
    end
    function p.wrapper(...)
        if current ~= c then return original(...) end
        local previous = feed and object._killfeed_row
        if impact then previous = object._dynamic_feed elseif counted then previous = latest(object) end
        local row = channels and channels[select(3, ...)] or p
        -- Count requested paints on short frames, not successful certificates.
        -- Keep the actual verifier and the whole return tuple untouched.
        if captures and rawget(object, "_update_ran_now") == false then
            local checked = select(3, ...)
            if checked and checked == rawget(object, "_gauge") then
                c.short_checked = c.short_checked + 1
            else
                c.short_full = c.short_full + 1
            end
        end
        if edges then
            -- Classify the requested transition, not its eventual success.
            local ratio = select(2, ...)
            local shown = rawget(object, "_rendered_dodge_ratio") ~= nil
            if not finite(ratio) or ratio <= 0 then row = shown and edges.clear or edges.idle
            elseif not shown then row = edges.start end
        end
        local start = read_number(c.clock)
        return completed(start, previous, row, original(...))
    end
    if name == "damage_native" and not c.rt then
        local timed = p.wrapper
        c.sources = {n = 0, errors = 0, bp = 0, changed = {}}
        function p.wrapper(...)
            local probe = c.sources
            if current == c and not probe.capped then
                if probe.n < 96 then
                    probe.n = probe.n + 1
                    if not pcall(inspect_sources, probe, ...) then probe.errors = probe.errors + 1 end
                else
                    probe.capped = true
                end
            end
            return timed(...)
        end
    end
    rawset(object, key, p.wrapper)
    return p.wrapper
end

local function watch(c, object, key, file, name, split)
    if type(object) ~= "table" then return end
    local original = rawget(object, key)
    if owned(original, file) then return attach(c, object, key, original, name, split) end
end

-- Only inspect upvalues of the verified original, once per window.
-- No global debug hook, and no partial breakdown for stripped or unfamiliar chunks.
local STAT_IDS = { "passive_health_regen", "damage_increase", "damage_reduction",
    "melee_damage_increase", "total_dodge_chance" }

local function stat_cards(refresh)
    if not debug or type(debug.getupvalue) ~= "function" then return end
    local ids, cards
    for i = 1, 16 do
        local ok, key, value = pcall(debug.getupvalue, refresh, i)
        if not ok or not key then break end
        if key == "STAT_CARD_BUFF_IDS" then ids = value end
        if key == "STAT_CARD_VALUE_TEXT" then cards = value end
    end
    if type(ids) ~= "table" or type(cards) ~= "table" or #ids ~= #STAT_IDS then return end
    local seen, count = {}, 0
    for _ in next, cards do
        count = count + 1
        if count > #STAT_IDS then return end
    end
    for i, id in ipairs(STAT_IDS) do
        local card = rawget(cards, id)
        if rawget(ids, i) ~= id or type(card) ~= "table" or seen[card]
                or type(rawget(card, "neutral")) ~= "string"
                or not owned(rawget(card, "formatter"), "ky_buff_render") then return end
        seen[card] = true
    end
    return cards
end

local function watch_stats(c, kh)
    local refresh = rawget(kh, "RefreshCalculatedBuffValues")
    if not watch(c, kh, "RefreshCalculatedBuffValues", "ky_buff_render", "buff_values") then
        return "unavailable"
    end
    local cards = stat_cards(refresh)
    if not cards then return "aggregate" end
    c.cards = cards
    watch(c, kh, "ReadDamageMultiplier", "ky_buff_render", "damage_native")
    for _, id in ipairs(STAT_IDS) do
        local card = rawget(cards, id)
        attach(c, card, "formatter", rawget(card, "formatter"), id)
    end
    return "detail"
end

-- Only method slots looked up at call time. Do NOT wrap the identity-checked
-- player/equipment verifiers or the H5 acquisition primitive: doing so forces
-- another branch and would invalidate the comparison. Never edit Diesel objects.
local function watch_focus(c, hud)
    local function phase(module, key, label, split)
        local object = hud[module]
        local fn = method(object, key)
        if owned(fn, "hud/" .. module) then attach(c, object, key, fn, label, split) end
    end
    c.stats, c.refusals = "focused", 0
    phase("native_visibility", "_read_value", "native_read")
    phase("native_visibility", "_write_value", "native_write")
    phase("native_visibility", "acquire", "native_acquire")
    phase("native_visibility", "release", "native_release")
    phase("runtime", "_apply_native_priority", "priority")
    phase("runtime", "_coordinate_h5_native_duplicates", "coordination")
    if focus == "impact" then
        local kh, render = c.kh, "ky_killfeed_render"
        c.pending = 0
        c.draw = watch(c, kh, "draw", "core", "draw")
        watch(c, kh, "RefreshHUD", "core", "feed_refresh")
        watch(c, kh, "_record_feed_entry", "core", "feed_entry")
        watch(c, kh, "add_kill", "core", "kill_event")
        watch(c, kh, "render_killfeed", render, "killfeed")
        watch(c, kh, "render_dynamic_feed", render, "impact_draw")
        watch(c, kh, "animate_dynamic_feed", render, "impact_motion")
        watch(c, kh, "clear_dynamic_feed", render, "impact_retire")
        watch(c, kh, "animate_killfeed", render, "feed_motion")
        watch(c, kh, "clear_killfeed_row", render, "feed_retire")
        watch(c, kh, "render_feed_banner", render, "feed_banner")
        watch(c, kh, "render_feed_medal", render, "feed_medal")
        watch(c, kh, "animate_notices", render, "notice_motion")
        watch(c, kh, "animate_placement", render, "placement_motion")
        watch(c, kh, "DrawHeistScoreWidget", "ky_heist_score", "score_draw")
        phase("subtitles", "step", "subtitle_step")
        phase("suspicion", "paint", "suspicion_paint")
        phase("interaction", "_paint", "hold_paint")
    end
    if focus == "chat" or focus == "zones" then
        -- Observe only KyoHUD methods. Never wrap HUDChat itself, its
        -- receiver slot, the input callbacks or the message dispatcher.
        phase("chat", "layout", "chat_layout")
        phase("chat", "reserve", "chat_reserve")
        phase("chat", "refresh", "chat_refresh")
        phase("chat", "release", "chat_release")
        phase("chat", "_yield_layout", "chat_yield")
        -- The score and buffs share one footer sample. Count recovery redraws
        -- separately; a stable footer should not need one.
        phase("crew", "get_buff_exclusions", "crew_bounds")
        phase("crew", "_combat_conflict", "crew_conflict")
        watch(c, c.kh, "_yield_buffs_to_crew", "core", "buff_clearance")
        phase("crew", "_settle_combat_layout", "crew_settle")
        watch(c, c.kh, "DrawHeistScoreWidget", "ky_heist_score", "score_draw")
        watch(c, c.kh, "MeasureCombatInk", "core", "score_ink")
        -- Include page layout and contrast changes alongside projected anchors.
        phase("subtitles", "layout", "subtitle_layout")
        phase("chat", "sync_dialogue", "chat_dialogue")
        phase("subtitles", "publish", "subtitle_page")
        phase("subtitles", "step", "subtitle_step")
        phase("suspicion", "paint", "suspicion_paint")
        watch(c, c.kh, "chat_caption_y", "ky_killfeed_render", "chat_caption")
        watch(c, c.kh, "_hold_buffs", "ky_killfeed_render", "hold_buffs")
        watch(c, c.kh, "_read_subtitle_lane", "ky_killfeed_render", "subtitle_lane")
        watch(c, c.kh, "suspicion_top", "ky_killfeed_render", "suspicion_place")
        watch(c, c.kh, "RequestFeedLayout", "ky_killfeed_render", "feed_request")
        watch(c, c.kh, "ClassicOffset", "ky_killfeed_render", "combat_offset")
        watch(c, c.kh, "render_killfeed", "ky_killfeed_render", "killfeed")
        watch(c, c.kh, "animate_killfeed", "ky_killfeed_render", "feed_motion")
        watch(c, c.kh, "animate_placement", "ky_killfeed_render", "placement_motion")
    end
    if focus == "interaction" then
        -- Observe the owned rendering only. The identity of each manager
        -- relay and HUDInteraction writer is checked on every takeover.
        phase("interaction", "_paint", "hold_paint")
        watch(c, c.kh, "_hold_buffs", "ky_killfeed_render", "hold_buffs")
        phase("interaction", "_bind_icon", "hold_icon")
        phase("interaction", "_retire", "hold_retire")
        phase("interaction", "animate_end", "hold_fade")
        phase("interaction", "_open_rescue", "rescue_open")
        phase("interaction", "helper_changed", "rescue_helper")
        phase("interaction", "advance_rescue", "rescue_step")
        phase("suspicion", "feed", "suspicion_feed")
        phase("suspicion", "step", "suspicion_step")
        phase("suspicion", "paint", "suspicion_paint")
        watch(c, c.kh, "suspicion_top", "ky_killfeed_render", "suspicion_place")
        watch(c, c.kh, "render_killfeed", "ky_killfeed_render", "killfeed")
        watch(c, c.kh, "DrawHeistScoreWidget", "ky_heist_score", "score_draw")
    end
    if focus == "arrival" or focus == "bag" or focus == "vitals" or focus == "ability" or focus == "peer" or focus == "flicker" then
        phase("runtime", "_sync_local_backdrop", "backdrop")
        phase("runtime", "_verify_local_backdrop", "backdrop_check")
        phase("player", "update", "player", true)
        phase("player", "_capture_and_render", "player_capture")
        phase("player", "_create_primitives", "player_create")
        phase("player", "render", "player_render")
        phase("player", "sync_down_dock", "down_dock")
        phase("player", "sync_subtitle_condition", "condition_place")
        phase("actors", "refresh", "local_source")
        phase("actors", "refresh_crew", "crew_source")
        phase("actors", "write_crew_native_coverage", "crew_targets")
        phase("crew", "update", "crew", true)
        phase("crew", "_create_cards", "crew_create")
        phase("crew", "_present_cards", "crew_present")
        phase("crew", "_verify_render", "crew_check")
        phase("crew", "on_vital", "crew_vital")
        phase("actors", "crew_custody_totals", "custody_totals")
        phase("crew", "state_targets", "crew_state")
        if focus == "arrival" then
            phase("layout", "local_player", "layout_player")
            phase("actors", "project_bot", "bot_projection")
            phase("crew", "on_bot_signal", "bot_signal")
            phase("crew", "_use_bot_clock", "bot_clock")
        end
    end
    if focus == "peer" then
        phase("runtime", "_on_crew_ability", "peer_start")
        phase("runtime", "_sync_crew_perkdeck", "crew_deck")
        phase("actors", "crew_native_occupant", "crew_occupant")
    end
    if focus == "vitals" then
        phase("player", "on_phase", "phase_event")
        phase("player", "_repair_and_certify", "player_repair")
        phase("actors", "get_actor", "actor_snapshot")
        phase("actors", "crew_native_occupant", "crew_occupant")
        phase("runtime", "_sync_crew_perkdeck", "crew_deck")
        phase("runtime", "_sync_damage_feedback", "damage")
        phase("runtime", "_sync_delayed_replacement", "delayed")
        phase("runtime", "_delayed_source_state", "debt_source")
        phase("runtime", "_delayed_replacement_post_priority", "debt_post")
        phase("runtime", "_sync_reserve_replacement", "reserve")
        phase("runtime", "_sync_local_maniac", "maniac")
        -- Managed publications can repaint between two runtime updates.
        phase("runtime", "_perk_maniac_commit", "meter_commit")
        phase("runtime", "_perk_dodge_commit", "dodge_commit")
        -- The live gauge also runs on short updates outside the two commits.
        -- Shadow only this Lua instance, never its class or a verifier slot.
        local gauge = type(hud.player) == "table" and rawget(hud.player, "_gauge")
        if type(gauge) == "table" then
            for key, label in pairs({apply_dodge = "dodge_apply", apply_info_meter = "meter_apply", render = "gauge_render"}) do
                local fn = method(gauge, key)
                if owned(fn, "hud/components/gauge") then
                    c.gauge = gauge
                    attach(c, gauge, key, fn, label)
                end
            end
        end
        phase("runtime", "_sync_copr_replacement", "copr")
        phase("actors", "_on_absorb", "absorb_event")
        phase("actors", "_on_info_meter", "meter_event")
        phase("actors", "_on_copr", "copr_event")
    end
    if focus == "ability" then
        phase("layout", "local_loadout", "layout_loadout")
        phase("runtime", "sync_local_hacker_activity_event", "hacker_event")
        phase("runtime", "sync_local_kingpin_activity_event", "kingpin_event")
        phase("runtime", "_on_copr_publication", "copr_event")
        phase("runtime", "_sync_hacker_active", "radial")
        phase("runtime", "_hacker_active_post_priority", "radial_check")
        phase("equipment", "update", "equipment", true)
        phase("equipment", "_capture_activity", "ability_source")
        phase("equipment", "_capture_kingpin_activity", "kingpin_source")
        phase("equipment", "_present", "equipment_present")
        phase("equipment", "_present_kingpin_activity_event", "kingpin_present")
        phase("equipment", "_animate_recharge", "recharge")
        phase("equipment", "_throttle_hacker_activity", "hacker_short")
        phase("equipment", "_throttle_kingpin_activity", "kingpin_short")
    end
    if focus == "bag" then
        phase("pickups", "sync", "items_local")
        phase("pickups", "sync_crew", "items_crew")
        phase("pickups", "_place_peer", "items_carrier")
        phase("pickups", "_indexed_icon", "items_indexed")
        phase("pickups", "crew_height", "items_layout")
        phase("pickups", "release", "items_release")
        phase("pickups", "release_crew", "items_release_crew")
        phase("carry", "present", "bag_present")
        phase("carry", "local_label", "bag_local")
        phase("carry", "crew_label", "bag_crew")
        phase("carry", "sync_local", "bag_sync")
        phase("carry", "peer_badge_certified", "bag_check")
    end
    if focus == "vip" then
        phase("assault", "update", "assault")
        phase("assault", "_sync_vip_event", "vip_event")
        phase("assault", "_refresh_variants", "vip_source")
        phase("assault", "_ensure_primitives", "assault_ensure")
        phase("assault", "_sync_primitives", "assault_present")
        phase("assault", "_measure_text_w", "assault_ink")
        phase("assault", "_sync_vip_caption", "vip_caption")
        phase("assault", "_sync_title", "assault_title")
        phase("assault", "_update_title", "assault_motion")
        phase("assault", "_verify_render", "assault_full")
        phase("assault", "_verify_render_light", "assault_light")
        phase("assault", "_sync_native_visibility", "assault_cover")
        phase("assault", "_release_native", "assault_release")
    end
    if focus == "pnr" then
        phase("alerts", "update", "alerts")
        phase("alerts", "snapshot", "alerts_source")
        phase("alerts", "_resolve_native_targets", "pnr_targets")
        phase("alerts", "_ensure_primitives", "alerts_ensure")
        phase("alerts", "_resolve_timer_text", "pnr_time")
        phase("alerts", "_sync_primitives", "alerts_present")
        phase("alerts", "_verify_pnr_render", "pnr_check")
        phase("alerts", "_sync_pnr_native_visibility", "pnr_cover")
        phase("alerts", "_release_native", "alerts_release")
    end
    if focus == "reminder" then
        phase("objectives", "update", "objectives")
        phase("objectives", "snapshot", "objective_snapshot")
        phase("objectives", "_resolve_selected_active_id", "objective_source")
        phase("objectives", "_ensure_slot_prims", "objective_ensure")
        phase("objectives", "_compute_fitted_display", "objective_ink")
        phase("objectives", "_sync_primitives", "objective_present")
        phase("objectives", "_animate_reminder", "reminder_motion")
        phase("objectives", "_verify_render", "objective_check")
        phase("objectives", "_sync_native_visibility", "objective_cover")
        phase("objectives", "_release_native", "objective_release")
    end
    if focus == "reminder" or focus == "announcement" then
        local notices = hud.notifications
        if not notices or not notices.presenter_installed then c.notice = "no_hook" end
        phase("notifications", "open_announcement", "announcement_open")
        phase("notifications", "advance_announcement", "announcement_frame")
        phase("notifications", "layout_announcement", "announcement_layout")
        phase("notifications", "retry_edges", "announcement_edges")
        phase("notifications", "extend_margins", "announcement_margins")
    end
end

local function finish(reason)
    local c = current
    if not c then return end
    current = nil
    if focus then focus_done = true end
    if c.gauge then
        local player = c.kh.hud and c.kh.hud.player
        if type(player) ~= "table" or rawget(player, "_gauge") ~= c.gauge then c.stats = "partial" end
    end
    for _, p in ipairs(c.phases) do
        -- Never undo a subsequent redefinition or overwrite someone else's wrapper.
        if p.object then
            local ours = rawget(p.object, p.key) == p.wrapper
            if (p.key == "formatter" and (not ours or rawget(c.cards, p.name) ~= p.object))
                    or ((p.key == "RefreshCalculatedBuffValues" or p.key == "ReadDamageMultiplier") and not ours) then
                c.stats = "partial"
            end
            if focus and not ours then c.stats = "partial" end
            if ours then rawset(p.object, p.key, p.original) end
        end
    end
    local kb = memory(c)
    local delta = kb and c.heap and string.format("%.0f", kb - c.heap) or "?"
    local sources = ""
    if focus then
        sources = string.format(" first_refusal=%s refusals=%d", c.first_refusal or "none", c.refusals)
        if c.blocks then
            local f=c.blocks
            sources=sources..string.format(" player_drops=%d player_returns=%d crew_drops=%d crew_returns=%d local_held=%d->%d foundation=%d rebuilt=%d player_cert=%d",
                f.player_drops,f.player_returns,f.crew_drops,f.crew_returns,f.before,f.after,f.foundation,f.rebuilt,f.certified)
        end
        if c.short_checked then
            sources = sources .. string.format(" short_checked=%d short_full=%d", c.short_checked, c.short_full)
        end
        if focus == "reminder" or focus == "announcement" then
            sources = " notice=" .. (c.notice or "none") .. sources
        end
    end
    if c.sources then
        local ok, tags = pcall(source_summary, c.sources)
        c.sources = nil
        sources = ok and tags or " compat=unavailable"
    end
    local function times(p)
        if p.valid == 0 then return "?", "?" end
        return string.format("%.3f", p.sum / p.valid), string.format("%.3f", p.peak)
    end
    -- Keep nested vitals timings in the summary, within the reader's 48-phase limit.
    if focus == "vitals" then
        for _, p in ipairs(c.phases) do
            if p.name == "debt_source" or p.name == "debt_post" or p.name == "gauge_render"
                or p.name == "phase_event" then
                p.inline = true
                local avg, peak = times(p)
                sources = sources .. string.format(" %s_n=%d %s_valid=%d %s_avg_ms=%s %s_max_ms=%s",
                    p.name, p.n, p.name, p.valid, p.name, avg, p.name, peak)
            end
        end
    end
    emit("SUMMARY", c, string.format("triggers=%s stop=%s frames=%d gap33=%d gap50=%d gap_max_ms=%.2f heap_delta_kb=%s heap_peak_kb=%s",
        c.triggers, reason, c.frames, c.gap33, c.gap50, c.max_gap, delta,
        c.peak and string.format("%.0f", c.peak) or "?") .. " " .. c.context .. " stats=" .. c.stats .. sources)
    for _, p in ipairs(c.phases) do
        if not p.inline then
            local avg, peak = times(p)
            emit("PHASE", c, string.format("phase=%s n=%d valid=%d avg_ms=%s max_ms=%s slow2=%d slow5=%d slow10=%d",
                p.name, p.n, p.valid, avg, peak, p.slow, p.slow5, p.slow10))
        end
    end
end

-- A failed ownership check is not a measurement. Never log the rejected path.
local reported_refusal = false
local function source_problem(kh, rt)
    if not debug or type(debug.getinfo) ~= "function" then return "source_api_unavailable" end
    if not owned(kh.draw, "core") then return "draw_unverified" end
    if rt then
        if not owned(rt.update, "hud/runtime") then return "runtime_unverified" end
    else
        if not owned(kh.ensure_panel, "core") then return "panel_unverified" end
        if not owned(kh.hudlist.update, "hudlist") then return "provider_unverified" end
    end
end

local function start(kh, t, trigger)
    if used[trigger] or blocked or (not current and serial >= MAX_CAPTURES) then return end
    if current then
        -- Simultaneous events share one bracket; each can extend it only once.
        used[trigger] = true
        current.triggers = current.triggers .. "+" .. trigger
        current.until_t = t + WINDOW
        return
    end
    local rt = kh.hud and kh.hud.runtime
    local problem = source_problem(kh, rt)
    if problem then
        blocked = true
        if not focus and not reported_refusal then
            reported_refusal = true
            pcall(log, "[KyoDebug] CHECK reason=" .. problem)
        end
        return
    end
    if rt and rt._residual_probe then
        blocked = true
        if not focus then emit("SKIP", {id = 0}, "reason=manual_probe") end
        return
    end
    if trigger == "combat" then combat_windows = combat_windows + 1 end
    if trigger ~= "periodic" and trigger ~= "combat" then used[trigger] = true end
    anchor = t
    serial = serial + 1
    local c = { id = serial, kh = kh, rt = rt, triggers = trigger, until_t = t + WINDOW,
        frames = 0, gap33 = 0, gap50 = 0, max_gap = 0, next_heap = t + 1,
        phases = {}, clock = os and os.clock }
    current = c
    if focus then
        c.update = watch(c, rt, "update", "hud/runtime", "runtime")
        c.draw = kh.draw
        watch_focus(c, kh.hud)
    else
        if rt then
            c.update = watch(c, rt, "update", "hud/runtime", "runtime")
            watch(c, kh.hud.player, "update", "hud/player", "player", true)
            watch(c, kh.hud.crew, "update", "hud/crew", "crew", true)
            watch(c, kh.hud.subtitles, "publish", "hud/subtitles", "subtitle_page")
            watch(c, kh.hud.subtitles, "layout", "hud/subtitles", "subtitle_layout")
            watch(c, kh.hud.subtitles, "step", "hud/subtitles", "subtitle_step")
            watch(c, kh.hud.suspicion, "feed", "hud/suspicion", "suspicion_feed")
            watch(c, kh.hud.suspicion, "paint", "hud/suspicion", "suspicion_paint")
            watch(c, kh.hud.suspicion, "step", "hud/suspicion", "suspicion_step")
            watch(c, kh.team_tab_view, "create", "hud/team_tab_view", "tab_build")
            watch(c, kh.team_tab_view, "waves", "hud/team_tab_view", "tab_waves")
            watch(c, kh.team_tab_view, "ransom", "hud/team_tab_view", "tab_ransom")
            watch(c, kh.team_tab_view, "update", "hud/team_tab_view", "tab_update")
            watch(c, kh.team_tab_data, "close", "hud/team_tab_data", "tab_data_close")
        end
        c.draw = watch(c, kh, "draw", "core", "draw")
        c.provider = kh.hudlist
        c.poll = watch(c, c.provider, "update", "hudlist", "buff_provider")
        c.stats = watch_stats(c, kh)
        watch(c, c.provider, "_notify", "hudlist", "buff_notify")
        watch(c, kh, "_refresh_source_target", "ky_buff_render", "buff_target")
        watch(c, kh, "RefreshEquippedSkillCounters", "ky_buff_render", "buff_counters")
        watch(c, kh, "RefreshHackerPocketECMStatus", "ky_buff_render", "buff_hacker")
        watch(c, kh, "SyncGameInfoBuffs", "core", "buff_sync")
        watch(c, kh, "ensure_panel", "core", "panel")
        watch(c, kh, "DrawBuffCellFrame", "ky_buff_render", "buff_frame")
        watch(c, kh, "DrawTimedBuffProgress", "ky_buff_render", "buff_progress")
        watch(c, kh, "RecordScoredKill", "ky_killfeed", "kill_score")
        watch(c, kh, "_record_heist_score", "core", "score_event")
        watch(c, kh, "DrawHeistScoreWidget", "ky_heist_score", "score_draw")
        watch(c, kh, "MakeKillMedalCard", "ky_combat_medals", "medal_kill")
        watch(c, kh, "MakeSentryKillMedalCard", "ky_combat_medals", "medal_sentry")
        watch(c, kh, "MakeEventMedalCard", "ky_combat_medals", "medal_event")
        watch(c, kh, "_show_medal_card", "core", "medal_queue")
        watch(c, kh, "DrawMedalFrame", "ky_combat_medals", "medal_draw")
        watch(c, kh, "_show_special_banner", "core", "banner_queue")
        watch(c, kh, "DrawTacticalFrame", "ky_hud_banners", "banner_draw")
        watch(c, kh, "render_killfeed", "ky_killfeed_render", "killfeed")
        watch(c, kh, "animate_killfeed", "ky_killfeed_render", "feed_motion")
        watch(c, kh, "render_feed_banner", "ky_killfeed_render", "feed_banner")
        watch(c, kh, "render_feed_medal", "ky_killfeed_render", "feed_medal")
        watch(c, kh, "add_kill", "core", "kill_event")
    end
    c.context = (KD.context and KD.context() or "state=? role=?")
        .. (rt and " profile=redesign" or " profile=classic")
    emit("BEGIN", c, "trigger=" .. trigger .. " " .. c.context .. " stats=" .. c.stats)
    c.heap = memory(c)
end

local function live()
    local unit = managers.player:player_unit()
    return unit and alive(unit)
end

local function target(hud)
    local kh = rawget(_G, "kyohud")
    if type(kh) ~= "table" or kh._debug_preview_active then return end
    -- Both versions can declare 1.1.0. Never downgrade a partial redesign to classic.
    local rt
    if kh.hud ~= nil then
        if type(kh.hud) ~= "table" then return end
        rt = kh.hud.runtime
        if type(rt) ~= "table" or rt._manager ~= hud then return end
    elseif kh._draw_unprofiled or type(kh.hudlist) ~= "table" then
        return
    end
    if current and (kh ~= current.kh or rt ~= current.rt) then return end
    local ok, ready = pcall(live)
    if ok and ready then return kh end
end

-- These PreHooks bracket the KyoHUD work that follows the selected HUD
-- publication, not the native writer, transport, or events before a live HUD.
-- Never look up a panel or mutate a source to qualify the diagnostic.
local function qualifies(kh, hud, key, a, b, d, e)
    if focus == "zones" then
        local m = kh.hud.chat
        return a == true and not hud._chat_focus and m and not m.owner and m.stock_output
            and not kh.settings.enable_wide_chat and m.stock_chat == hud._hud_chat_ingame
            and hud._hud_chat == m.stock_chat and owned(method(m, "sync_dialogue"), "hud/chat")
    end
    if focus == "chat" then
        local m = kh.hud.chat
        return a == true and not hud._chat_focus and m and m.owner and hud._hud_chat == m.owner
            and hud._hud_chat_ingame == m.owner and owned(method(m, "layout"), "hud/chat")
    end
    if focus == "interaction" then
        if key == "pd_start_progress" and (a ~= 0 or d ~= "debug_interact_being_revived" or e ~= "interaction_help") then return false end
        return finite(a) and finite(b) and b > 0 and owned(method(kh.hud.interaction, "_paint"), "hud/interaction")
    end
    if focus == "vip" then return a == "vip" and b == true end
    if focus == "pnr" then return a == nil or a == "noreturn" end
    -- Both objectives and reminders call present_mid_text before the
    -- reminder relay. Only qualify the payload; never keep its text.
    if focus == "announcement" then
        return type(a) == "table" and type(a.text) == "string" and a.text ~= ""
    end
    if focus == "reminder" then
        local obj = hud._hud_objectives
        return a and managers.objectives and obj and obj._active_objective_id == a
    end
    if focus == "arrival" then
        if d ~= false or not finite(e) or e < 1 then return false end
        local session = managers.network:session()
        local me = session and session:local_peer()
        return me and me:id() ~= e and session:peer(e) ~= nil
    end
    if focus == "vitals" then
        if type(a) ~= "table" or not finite(a.current) or not finite(a.total)
                or a.current < 0 or a.total <= 0 then return false end
        -- An initial snapshot or a repeated absolute publication is not a hit.
        local old
        if key == "set_player_health" then old, vital_health = vital_health, a.current
        else old, vital_armor = vital_armor, a.current end
        return old ~= nil and old ~= a.current
    end
    if focus == "peer" then
        local entry = hud._teammate_panels and hud._teammate_panels[a]
        return a ~= HUDManager.PLAYER_PANEL and entry and entry._ai == false and entry._peer_id
            and finite(b) and b > 0 and finite(d) and d > 0
    end
    if focus == "ability" then
        if key == "set_copr_indicator" then return a == true end
        if not a or a ~= HUDManager.PLAYER_PANEL then return false end
        if key == "set_teammate_ability_radial" then
            if type(b) ~= "table" then return false end
            d, b = b.total, b.current
        end
        return finite(b) and b > 0 and (d == nil or (finite(d) and d > 0))
    end
    local local_id = HUDManager.PLAYER_PANEL
    if key == "temp_show_carry_bag" then a, b = local_id, a
    elseif key == "set_teammate_carry_info" and a == local_id then return false end
    local slot = hud._teammate_panels and hud._teammate_panels[a]
    if not slot or slot._ai then return false end
    local mine = a == local_id
    local h, s = kh.hud, kh.settings
    if (mine and s.enable_player ~= true) or (not mine and s.enable_crew ~= true) then return false end
    if key == "add_teammate_special_equipment" then
        local pm = managers.player._global
        local bags = pm and pm.synced_carry
        local id = slot._peer_id
        if mine then id = managers.network:session():local_peer():id() end
        local bag = bags and bags[id]
        return bag and type(bag.carry_id) == "string" and bag.carry_id ~= ""
            and type(b) == "table" and type(b.id) == "string" and b.id ~= ""
    end
    local row
    if mine then row = h.player and h.player._pickup_row
    else row = h.crew and h.crew._pickup_rows and h.crew._pickup_rows[a] end
    return type(b) == "string" and b ~= "" and row and row.items and #row.items > 0
        and (mine or row.peer_id == slot._peer_id)
end

local function arm(key)
    if type(HUDManager[key]) ~= "function" then return end
    Hooks:PreHook(HUDManager, key, "KyoDebug_Focus_" .. key, function(hud, ...)
        if focus_done or blocked or current or not last or owner ~= hud or not managers or managers.hud ~= hud then return end
        local kh = target(hud)
        if not kh or not active(kh) then return end
        local ok, matched = pcall(qualifies, kh, hud, key, ...)
        if ok and matched then start(kh, last, focus) end
    end)
end

local function tab(hud)
    if blocked or used.tab or hud ~= owner or not last or not managers or managers.hud ~= hud then return end
    local kh = target(hud)
    if kh and kh.hud and kh.settings and kh.settings.enable_team_tab and kh.team_tab_view then
        start(kh, last, "tab")
    end
end

-- Sample at the next HUD update boundary, never halfway through a hide /
-- restore pass. No clock, tree walk, names or log output while waiting.
local flicker
local function root_shown(p)
    return p and alive(p) and p:visible() and p:alpha()>0 or false
end
local function observe_blocks(kh, t)
    local h, rt = kh.hud, kh.hud.runtime
    if not flicker then
        if source_problem(kh, rt) then blocked=true; return end
        flicker = {until_t=t+600, samples=0, player_drops=0, player_returns=0, crew_drops=0, crew_returns=0}
    end
    local f=flicker
    if not current and (t>=f.until_t or f.samples>=90000) then focus_done=true; return end
    f.samples=f.samples+1
    if rt._disabled or rt._freeflight or not active(kh) then
        f.player,f.crew=nil,nil
        return
    end
    local base=root_shown(rt._root_panel)
    local player=base and root_shown(h.player and h.player._root)
    local crew=base and root_shown(h.crew and h.crew._root)
    local held=rt._h5_groups and rt._h5_groups.local_p_p and 1 or 0
    local lost_player=f.player and not player
    local lost_crew=f.crew and not crew
    if not current and (lost_player or lost_crew) then
        start(kh,t,"flicker")
        if not current then return end
        current.blocks=f
        f.before,f.after=f.held,held
        f.foundation=base and 1 or 0
        f.rebuilt=rt._generation~=f.generation and 1 or 0
        f.certified=h.player and h.player._render_verified and 1 or 0
    end
    if current then
        if lost_player then f.player_drops=f.player_drops+1 end
        if lost_crew then f.crew_drops=f.crew_drops+1 end
        if f.player==false and player then f.player_returns=f.player_returns+1 end
        if f.crew==false and crew then f.crew_returns=f.crew_returns+1 end
    end
    f.player,f.crew,f.held,f.generation=player,crew,held,rt._generation
end

-- Wake at the first HUD update with a live elimination. The opening kill
-- predates the bracket. No scans, timing reads or scoring hooks while waiting.
local impact_until, impact_samples = nil, 0
local function impact_ready(t)
    impact_until = impact_until or t + 600
    if t >= impact_until or impact_samples >= 90000 then focus_done = true; return end
    impact_samples = impact_samples + 1
    local kh = rawget(_G, "kyohud")
    local entry = type(kh) == "table" and latest(kh)
    return type(entry) == "table" and not entry.action and finite(entry.start_t)
        and entry.start_t <= t and finite(entry.t_end) and entry.t_end > t
end

local function update(hud, t)
    if focus_done then return end
    if not managers or managers.hud ~= hud then
        if hud == owner then finish("manager_changed") end
        return
    end
    if hud ~= owner then
        finish("manager_changed")
        if focus_done then return end
        vital_health, vital_armor = nil, nil
        owner, warm, last, next_check = hud, nil, nil, nil
        used, blocked, flicker = {}, false, nil
        anchor, last_count, combat_windows = nil, nil, 0
    end
    if blocked or (not current and serial >= MAX_CAPTURES) then return end
    if not finite(t) or (last and t < last) then
        finish("time_reset")
        vital_health, vital_armor = nil, nil
        last, warm, next_check = nil, nil, nil
        anchor, last_count = nil, nil
        return
    end
    last = t
    if current and t >= current.until_t then finish("elapsed") end
    if current and current.frames >= (focus and 1200 or MAX_FRAMES) then finish("frame_limit") end
    if focus_done then return end
    if focus and focus ~= "flicker" and not current then
        if focus ~= "impact" or not impact_ready(t) then return end
    end
    if not focus and not current then
        if serial >= MAX_CAPTURES then return end
        -- Waiting for a live player or a later combat event: no profiling clocks.
        if next_check and t < next_check and (not warm or used.start or t < warm + WARMUP) then
            -- The normal idle period exceeds a card intro. Wake on a new
            -- stealth/pager entry, then still validate target and provenance.
            if not warm or not used.start or not feed_trigger(rawget(_G, "kyohud")) then return end
        end
        next_check = t + .25
    end
    local kh = target(hud)
    if not kh then
        finish("player_lost")
        if flicker then flicker.player, flicker.crew = nil, nil end
        warm = nil
        return
    end
    if current and (kh.draw ~= current.draw or (current.rt and current.rt.update ~= current.update)
            or (current.poll and (kh.hudlist ~= current.provider or current.provider.update ~= current.poll))) then
        finish("target_changed")
        blocked = true
        return
    end
    if current and current.rt and current.rt._residual_probe then
        finish("manual_probe")
        blocked = true
        return
    end
    if focus then
        if focus == "flicker" then
            local ok=pcall(observe_blocks,kh,t)
            if not ok then finish("unreadable"); blocked=true; return end
        end
        if not active(kh) then finish("disabled"); return end
        if focus == "impact" and not current then start(kh, t, focus) end
    else
        warm = warm or t
        if not used.start and (not kh.hud or t - warm >= WARMUP) then start(kh, t, "start") end
        if not used.assault and kh._event_assault_active == true then start(kh, t, "assault") end
        local kills = (tonumber(kh._heist_kill_count) or 0) + (tonumber(kh._sentry_kill_count) or 0)
        if not used.kill and kills > 0 then start(kh, t, "kill") end
        local trigger = feed_trigger(kh)
        if trigger then start(kh, t, trigger) end
        -- One deadline per window, never catch up missed periods or extend on every kill.
        anchor = anchor or t
        if not current then
            if t - anchor >= PERIOD then
                start(kh, t, "periodic")
            elseif combat_windows < MAX_COMBAT and t - anchor >= COMBAT_INTERVAL
                    and last_count and kills > last_count then
                start(kh, t, "combat")
            end
        end
        last_count = kills
    end
    local c = current
    if not c then return end
    if c.last then
        local gap = (t - c.last) * 1000
        c.max_gap = math.max(c.max_gap, gap)
        -- Subtracting game timestamps can put an exact boundary just above it.
        if gap > 33.3 + 1e-7 then c.gap33 = c.gap33 + 1 end
        if gap > 50 + 1e-7 then c.gap50 = c.gap50 + 1 end
    end
    c.last, c.frames = t, c.frames + 1
    if t >= c.next_heap then memory(c); c.next_heap = t + 1 end
end

local function destroy(hud)
    if owner ~= hud then return end
    finish("destroy")
    owner, warm, last = nil, nil, nil
end

Hooks:PreHook(HUDManager, "update", "KyoDebug_Update", update)
if focus then
    local events = {
        impact = {}, chat = {"set_chat_focus"}, zones = {"set_chat_focus"}, flicker = {}, arrival = {"add_teammate_panel"}, vitals = {"set_player_health", "set_player_armor"},
        peer = {"activate_teammate_ability_radial"},
        ability = {"activate_teammate_ability_radial", "set_teammate_ability_radial", "set_copr_indicator"},
        bag = {"temp_show_carry_bag", "set_teammate_carry_info", "add_teammate_special_equipment"},
        vip = {"set_buff_enabled"}, pnr = {"show_point_of_no_return_timer"}, reminder = {"remind_objective"},
        announcement = {"present_mid_text"}, interaction = {"show_interaction_bar", "show_progress_timer_bar", "pd_start_progress"}
    }
    for _, key in ipairs(events[focus]) do arm(key) end
else
    Hooks:PreHook(HUDManager, "show_stats_screen", "KyoDebug_Tab", tab)
    pcall(log, "[KyoDebug] PROFILER version=0.3.4")
end
Hooks:PreHook(HUDManager, "destroy", "KyoDebug_Destroy", destroy)
