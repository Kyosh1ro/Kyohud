kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then Kyosh1roHUD = kyohud end

kyohud.hud = kyohud.hud or {}

local RT = kyohud.hud.runtime or {}
kyohud.hud.runtime = RT

RT._generation = RT._generation or 0
RT._heist_generation = RT._heist_generation or 0
RT._mounted = RT._mounted or false
RT._disabled = RT._disabled or false
RT._freeflight = RT._freeflight or false

RT._h5_owner = RT._h5_owner or "kyohud_h5"
RT._h5_generation = RT._h5_generation or 0
RT._h5_targets = RT._h5_targets
RT._h5_source_id = RT._h5_source_id

RT._priority_trace_emitted = RT._priority_trace_emitted or 0
RT._priority_trace_episode = RT._priority_trace_episode or false

if RT._stoic_trace_checked == nil then
    RT._stoic_trace_checked = true
    RT._stoic_trace_enabled = false
    RT._stoic_trace_emitted = RT._stoic_trace_emitted or 0
    local trace_path
    if type(ModPath) == "string" then
        trace_path = ModPath .. "KYO_STOIC_TRACE"
    end
    if trace_path ~= nil and type(io) == "table" and type(io.open) == "function" then
        local open_ok, handle = pcall(io.open, trace_path, "r")
        if open_ok and handle ~= nil then
            RT._stoic_trace_enabled = true
            pcall(function() handle:read("*a") end)
            pcall(function() handle:close() end)
        end
    end
end

local ROOT_NAME = "kyohud_root_panel"
local RECOVERY_INTERVAL = 0.5
local REQUIRED_CONTEXT = "lib/managers/hudmanagerpd2"

local BG_ROOT_NAME = "kyohud_shared_bg_panel"
-- Native screen flashes use -1. Keep the faces at 0, the rim at 1 and
-- the local cards above them without moving the shared HUD or native GUI.
local BG_LAYER = 0
local BG_THROTTLE = 0.05
local STOIC_TRACE_LIMIT = 40
local PRIORITY_TRACE_LIMIT = 16
local H5_HACKER_ACTIVE_GROUP = "local_p_hacker_active"
local H5_LOCAL_MANIAC_GROUP = "local_p_maniac"
local H5_LOCAL_DODGE_GROUP = "local_p_dodge"
local KINGPIN_LOCAL_SOURCE = "chico_injector_local"
local KINGPIN_TERMINAL_SOURCE = "chico_injector_terminal"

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

local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

local function lookup_and_invoke(obj, method_name, ...)
    local method = obj[method_name]
    if type(method) ~= "function" then return CALL_MISSING, nil end
    local result = method(obj, ...)
    return CALL_OK, result
end

local function safe_call(obj, method_name, ...)
    if obj == nil then return CALL_MISSING, nil end
    local ok, status, result = pcall(lookup_and_invoke, obj, method_name, ...)
    if not ok then return CALL_ERROR, nil end
    return status, result
end

-- Temporary opt-in residual diagnostic. It exists only when the runtime chunk
-- finds KYO_RESIDUAL_PERF under ModPath at load. An optional KYO_OBJECTIVES_PERF
-- is probed only after that general sentinel and selects completion capture
-- instead of the general warmup. There is no option, manifest or native field.
local detail_phases = {
    "player_actor", "objective_snapshot", "reserve_sync", "reserve_post", "objective_verify",
    "reserve_precheck", "reserve_final", "reserve_idle",
    "perk_exposure_fused", "h5_crew_source_reuse", "perk_ready", "perk_dodge_idle",
    "h5_proof", "h5_local", "h5_crew", "harmony_local_sync",
    "harmony_local_post", "harmony_crew_sync", "eq_cooldown", "eq_radial",
    "eq_kingpin", "eq_terminal", "eq_source", "eq_rows",
    "eq_recharge", "eq_refresh_flash", "eq_throttle_flash", "eq_throttle_activity",
    "eq_throttle_kingpin", "eq_event", "eq_prepare_kingpin", "eq_prepare_terminal",
    "eq_prepare_local", "recovery_mount", "weapon_poll", "weapon_render",
    "h5_player_targets", "h5_weapon_targets", "h5_equipment_targets", "h5_crew_targets",
    "priority_team", "crew_conflict", "recovery_mission", "recovery_objectives",
}

-- Optional "timeline" sentinel: sample selected synchronous scopes, not
-- the full residual tree. Six fixed buckets, no per-frame table or logging.
local Timeline = {}
Timeline.__index = Timeline

function Timeline:_residual_stamp()
    if self.invalid then return nil end
    local ok, now = pcall(os and os.clock)
    if not ok or not finite(now) or (self.clock and now < self.clock) then
        self.invalid = true
        return nil
    end
    self.clock = now
    return now
end

-- Match each synchronous TAB route with its own slowest nested phase.
-- Inventory notifications may re-enter an update. Never combine maxima
-- from different calls, or fold TAB into the runtime phase totals.
function Timeline:tab_stamp(route)
    local start = self:_residual_stamp()
    if start and route then
        local depth = self.depth + 1
        self.depth = depth
        if depth <= 8 then
            self.children[depth], self.costs[depth] = "none", 0
            self.pays[depth], self.estimates[depth] = 0, 0
        end
    end
    return start
end

local tab_routes = {team_tab_open=true, team_tab_close=true, team_tab_event=true,
    team_tab_refresh=true, team_tab_throttled=true}

function Timeline:tab_record(name, ms)
    local row, depth = self.row, self.depth
    -- Count only KyoHUD reads, never the native screen constructor.
    if name == "team_tab_payout" then
        row.pay_calls, row.pay_sum = row.pay_calls + 1, row.pay_sum + ms
    elseif name == "team_tab_payout_hit" then
        row.pay_hits = row.pay_hits + 1
    end
    if depth <= 8 and name == "team_tab_payout" then
        row.pay = math.max(row.pay, ms)
        self.pays[depth] = self.pays[depth] + ms
    elseif depth <= 8 and name == "team_tab_estimate" then
        row.xp = math.max(row.xp, ms)
        self.estimates[depth] = self.estimates[depth] + ms
    end
    if depth <= 0 then return end
    if tab_routes[name] then
        self.depth = depth - 1
        if depth > 8 then return end
        if name == "team_tab_open" then
            row.opens, row.open = row.opens + 1, math.max(row.open, ms)
            if ms >= 9.999999 then row.tab_seconds[self.second] = true end
        elseif name ~= "team_tab_close" then
            row.calls = row.calls + 1
            if ms >= 9.999999 then
                row.tab_slow = row.tab_slow + 1
                row.tab_seconds[self.second] = true
            end
            if ms > row.tab_ms then
                row.tab, row.tab_ms, row.tab_at = name, ms, self.elapsed
                row.child, row.child_ms = self.children[depth], self.costs[depth]
                row.at_pay, row.at_est = self.pays[depth], self.estimates[depth]
            end
        end
    elseif depth <= 8 and ms > self.costs[depth] then
        self.children[depth], self.costs[depth] = name, ms
    end
end

-- Consecutive boundaries partition only the outer update's Harmony pass.
-- Event-driven calls do not inherit this timer. No extra reads of HUD objects.
function Timeline:split(name)
    local now = self:_residual_stamp()
    if not now or not self.boundary then return end
    local ms = (now - self.boundary) * 1000
    if name == "local_sync" then self.sync_boundary = now end
    if name == "crew_sync" then
        self:sync_split("other", now)
        local row = self.row
        if ms > row.sync_ms then
            row.sync_ms, row.sync_at = ms, self.elapsed
            row.sync_phase, row.sync_cost = self.sync_phase, self.sync_cost
        end
    end
    self.boundary, self.spans[name] = now, ms
    if ms > self.hcost then self.hphase, self.hcost = name, ms end
end

-- Crew boundaries are independent of Harmony, including its peak selection.
function Timeline:crew_split(name, now)
    now = now or self:_residual_stamp()
    if not now or not self.boundary then return end
    local ms = (now - self.boundary) * 1000
    self.crew_parts[name] = ms
    if name == "paint" then
        local row = self.row
        row.paints, row.paint_ms = row.paints + 1, row.paint_ms + ms
        row.paint_max = math.max(row.paint_max, ms)
    end
    self.boundary = now
end

-- Partition only Harmony's remote sync (the full presentation is timed by
-- Crew). Repeated sections from multiple occupants belong to the same call.
function Timeline:sync_split(name, now)
    now = now or self:_residual_stamp()
    if not now or not self.sync_boundary then return end
    local ms = (now - self.sync_boundary) * 1000 + (self.sync_parts[name] or 0)
    self.sync_boundary, self.sync_parts[name] = now, ms
    if ms > self.sync_cost then self.sync_phase, self.sync_cost = name, ms end
end

function Timeline.summary(values, format)
    local fields = {}
    for key, value in pairs(values) do fields[#fields + 1] = string.format(format, key, value) end
    table.sort(fields)
    return table.concat(fields, ",")
end

function Timeline:_residual_record(name, start)
    if not start then return end
    local now = self:_residual_stamp()
    if not now then return end
    local ms = (now - start) * 1000
    local row = self.row
    if name == "crew" and self.crew_mode then
        if self.crew_mode == "full" then
            row.crew_full, row.crew_full_ms = row.crew_full + 1, row.crew_full_ms + ms
            self:crew_split("finish", now)
        else
            row.crew_limited, row.crew_limited_ms = row.crew_limited + 1, row.crew_limited_ms + ms
            self:crew_split("limited", now)
        end
    end
    if self.depth > 0 and name:sub(1, 9) == "team_tab_" then
        self:tab_record(name, ms)
    elseif name == "runtime" then
        -- Both samples are outside the timed interval. Net heap decreases
        -- include other Lua users and cannot identify the cause of a hitch.
        local after = self.heap_before and self.read_heap()
        if after then
            row.samples = row.samples + 1
            local drop = after < self.heap_before and 1 or 0
            row.drops = row.drops + drop
            if ms >= 9.999999 then
                row.slow_samples = row.slow_samples + 1
                row.slow_drops = row.slow_drops + drop
            end
        end
        row.frames = row.frames + 1
        if self.held then row.held = row.held + 1 end
        row.sum = row.sum + ms
        if ms >= 9.999999 then
            row.slow = row.slow + 1
            row.seconds[self.second] = true
            if self.limited then row.limited = row.limited + 1 end
            if self.crew_mode then
                local key = self.crew_mode == "full" and "slow_crew_full" or "slow_crew_limited"
                row[key] = row[key] + 1
                for name, duration in pairs(self.crew_parts) do
                    row.slow_c[name] = (row.slow_c[name] or 0) + duration
                end
            end
            if self.acquired then row.changes = row.changes + 1 end
            local groups = kyohud.hud.runtime._h5_groups
            local has_player = groups and groups.local_p_p ~= nil
            if self.had_player and not has_player then row.loss = row.loss + 1 end
            if has_player and not self.had_player then row.gain = row.gain + 1 end
            row.dominant[self.phase] = (row.dominant[self.phase] or 0) + 1
            for key, duration in pairs(self.spans) do
                row.slow_h[key] = (row.slow_h[key] or 0) + duration
            end
        end
        if ms > row.peak then
            row.peak, row.at = ms, self.elapsed
            row.hpeak, row.hcost = self.hphase, self.hcost
            row.phase, row.cost, row.with_tab = self.phase, self.cost, self.held
        end
    elseif ms > self.cost then
        self.phase, self.cost = name, ms
    end
end

-- Offsets are game seconds from capture start, not CPU or presentation time.
local function timeline_seconds(marks, bucket)
    local list = {}
    for s = 1, 30 do
        if marks[s] then list[#list + 1] = (bucket - 1) * 30 + s - 1 end
    end
    return table.concat(list, ",")
end

-- Damage belongs to the preceding combat callback, not RT:update. Bucket
-- against the last tick; never merge its clock or peak with a runtime sample.
function Timeline:record_damage(q)
    local now = self:_residual_stamp()
    if not now or not q.start then return end
    local d = self.row.damage
    local path = q.native and "native" or q.path or "direct"
    local reason = q.reason or "unknown"
    if q.slot then reason = reason .. ":" .. q.slot end
    if q.native then d.refusals[reason] = (d.refusals[reason] or 0) + 1 end
    local total = (now - q.start) * 1000
    local guard = ((q.checked or q.native or now) - q.start) * 1000
    local ammo = q.ammo_end and (q.ammo_end - q.ammo_start) * 1000 or 0
    local native = q.native and (now - q.native) * 1000 or 0
    local other = math.max(0, total - guard - ammo - native)
    d.count, d[path] = d.count + 1, d[path] + 1
    d.sum, d.parts = d.sum + total, d.parts + q.stock_parts
    d[path .. "_ms"] = d[path .. "_ms"] + total
    if total >= 9.999999 then
        d.slow = d.slow + 1
        d.guard, d.ammo = d.guard + guard, d.ammo + ammo
        d.fallback, d.other = d.fallback + native, d.other + other
    end
    if total > d.peak then
        d.peak, d.path, d.reason = total, path, q.native and reason or "none"
        d.check, d.lookup, d.stock, d.rest = guard, ammo, native, other
    end
end

function Timeline:report_damage(i, d)
    if d.count == 0 then return end
    local reasons = {}
    for key, count in pairs(d.refusals) do reasons[#reasons + 1] = key .. "=" .. count end
    table.sort(reasons)
    pcall(log, string.format("[KyoHUD][Timeline] damage_bucket=%d damage=%d plain=%d assembly=%d native=%d direct=%d stock_parts=%d refusals=%s" ..
        " total_ms=%.2f plain_total=%.2f assembly_total=%.2f native_total=%.2f direct_total=%.2f dslow=%d slow_guard=%.2f slow_ammo=%.2f slow_native=%.2f slow_other=%.2f" ..
        " dpeak=%s:%.2f refusal=%s guard_ms=%.2f ammo_ms=%.2f native_ms=%.2f other_ms=%.2f",
        i, d.count, d.plain, d.assembly, d.native, d.direct, d.parts, table.concat(reasons, ","),
        d.sum, d.plain_ms, d.assembly_ms, d.native_ms, d.direct_ms, d.slow, d.guard, d.ammo, d.fallback, d.other,
        d.path, d.peak, d.reason, d.check, d.lookup, d.stock, d.rest))
end

function Timeline:finish(rt, reason)
    rt._timeline = nil
    if not self.origin then return end
    for i, row in ipairs(self.buckets) do
        pcall(log, string.format("[KyoHUD][Timeline] bucket=%d stop=%s frames=%d slow10=%d sum_ms=%.2f runtime_ms=%.2f at=%.3f phase=%s:%.2f gap_ms=%.2f seconds=%s" ..
            " gap_seconds=%s tab_seconds=%s held=%d peak_tab=%s at_pay=%.2f at_est=%.2f opens=%d open_ms=%.2f calls=%d tab_slow=%d tab=%s:%.2f tab_at=%.3f child=%s:%.2f payout_ms=%.2f xp_ms=%.2f" ..
            " slow_limited=%d slow_h5_changes=%d slow_player_loss=%d slow_player_gain=%d slow_phases=%s hpeak=%s:%.2f slow_h_ms=%s" ..
            " crew_full=%d:%.2f crew_limited=%d:%.2f slow_crew_full=%d slow_crew_limited=%d slow_c_ms=%s" ..
            " sync_ms=%.2f sync_at=%.3f sync_peak=%s:%.2f heap_drop=%d/%d slow_drop=%d/%d" ..
            " paint_calls=%d paint_ms=%.2f paint_max=%.2f pay_calls=%d pay_hits=%d pay_sum=%.2f",
            i, reason, row.frames, row.slow, row.sum, row.peak, row.at,
            row.phase, row.cost, row.gap, timeline_seconds(row.seconds, i),
            timeline_seconds(row.gap_seconds, i), timeline_seconds(row.tab_seconds, i),
            row.held, tostring(row.with_tab), row.at_pay, row.at_est,
            row.opens, row.open, row.calls, row.tab_slow, row.tab, row.tab_ms, row.tab_at,
            row.child, row.child_ms, row.pay, row.xp,
            row.limited, row.changes, row.loss, row.gain, self.summary(row.dominant, "%s:%d"), row.hpeak, row.hcost,
            self.summary(row.slow_h, "%s:%.2f"), row.crew_full, row.crew_full_ms, row.crew_limited, row.crew_limited_ms,
            row.slow_crew_full, row.slow_crew_limited, self.summary(row.slow_c, "%s:%.2f"),
            row.sync_ms, row.sync_at, row.sync_phase, row.sync_cost, row.drops, row.samples, row.slow_drops, row.slow_samples,
            row.paints, row.paint_ms, row.paint_max, row.pay_calls, row.pay_hits, row.pay_sum))
        self:report_damage(i, row.damage)
    end
end

function Timeline:tick(rt, t)
    if self.invalid or not finite(t) or (self.last and t < self.last) then
        self:finish(rt, "clock")
        return
    end
    if kyohud.settings.enable_hud_foundation ~= true or not rt:_residual_player_alive() then
        if self.origin then self:finish(rt, "inactive") end
        self.warm, self.last = nil, nil
        return
    end
    local last = self.last
    self.last = t
    self.warm = self.warm or t
    if t - self.warm < 5 then return end
    if not self.origin then
        self.origin = t
        last = nil
    end
    local elapsed = t - self.origin
    if elapsed >= 180 or self.count >= 54000 then
        self:finish(rt, elapsed >= 180 and "elapsed" or "limit")
        return
    end
    self.count, self.elapsed = self.count + 1, elapsed
    self.row = self.buckets[math.floor(elapsed / 30) + 1]
    self.second = math.floor(elapsed) % 30 + 1
    if last then
        local gap = (t - last) * 1000
        self.row.gap = math.max(self.row.gap, gap)
        if gap > 16.7 then self.row.gap_seconds[self.second] = true end
    end
    self.held = kyohud.team_tab_hides_cards and kyohud:team_tab_hides_cards() == true or false
    self.phase, self.cost = "none", 0
    self.hphase, self.hcost = "none", 0
    self.crew_mode = nil
    self.sync_phase, self.sync_cost, self.sync_boundary = "none", 0, nil
    for name in pairs(self.sync_parts) do self.sync_parts[name] = nil end
    for name in pairs(self.crew_parts) do self.crew_parts[name] = nil end
    self.generation, self.limited, self.acquired = rt._h5_generation, false, false
    self.had_player = rt._h5_groups and rt._h5_groups.local_p_p ~= nil
    for name in pairs(self.spans) do self.spans[name] = nil end
    self.heap_before = self.read_heap()
    return self
end

function RT:_residual_load()
    self._timeline = nil
    self._residual_probe = nil
    if type(ModPath) ~= "string" or ModPath == "" then return end
    if type(io) ~= "table" or type(io.open) ~= "function" then return end
    local ok_open, handle = pcall(io.open, ModPath .. "KYO_RESIDUAL_PERF", "r")
    if not ok_open or not handle then return end
    -- An empty flag keeps the original one-shot contract. Only the explicit
    -- word "watch" requests bounded follow-ups after the normal report.
    local readable, flag = pcall(function() return handle:read(16) end)
    pcall(function() handle:close() end)
    local completion_mode = false
    local ok_objectives, objectives_handle = pcall(io.open, ModPath .. "KYO_OBJECTIVES_PERF", "r")
    if ok_objectives and objectives_handle then
        pcall(function() objectives_handle:close() end)
        completion_mode = true
    end
    local kingpin_mode = false
    if not completion_mode then
        local ok_kingpin, kingpin_handle = pcall(io.open, ModPath .. "KYO_KINGPIN_PERF", "r")
        if ok_kingpin and kingpin_handle then
            pcall(function() kingpin_handle:close() end)
            kingpin_mode = true
        end
    end
    local mode = completion_mode and "completion" or (kingpin_mode and "kingpin" or nil)
    if not mode then
        local ok, flag = pcall(io.open, ModPath .. "KYO_INTERACTION_PERF", "r")
        if ok and flag then
            pcall(function() flag:close() end)
            mode = "interaction"
        end
    end
    if not mode then
        local ok, flag = pcall(io.open, ModPath .. "KYO_ASSAULT_PERF", "r")
        if ok and flag then
            pcall(function() flag:close() end)
            mode = "assault"
        end
    end
    if not mode and readable and type(flag) == "string" and flag:match("^%s*timeline%s*$") then
        local buckets = {}
        for i = 1, 6 do
            buckets[i] = {frames=0, sum=0, slow=0, peak=0, at=0, phase="none", cost=0, gap=0, seconds={}, gap_seconds={}, tab_seconds={},
                crew_full=0, crew_limited=0, crew_full_ms=0, crew_limited_ms=0,
                pay_calls=0, pay_hits=0, pay_sum=0,
                paints=0, paint_ms=0, paint_max=0,
                samples=0, drops=0, slow_samples=0, slow_drops=0,
                sync_ms=0, sync_at=0, sync_phase="none", sync_cost=0,
                slow_crew_full=0, slow_crew_limited=0, slow_c={},
                limited=0, changes=0, loss=0, gain=0, dominant={}, slow_h={}, hpeak="none", hcost=0,
                damage={count=0, plain=0, assembly=0, native=0, direct=0, parts=0, refusals={},
                    sum=0, plain_ms=0, assembly_ms=0, native_ms=0, direct_ms=0, slow=0, guard=0,
                    ammo=0, fallback=0, other=0, path="none", peak=-1, reason="none"},
                opens=0, open=0, calls=0, tab_slow=0, tab="none", tab_ms=0, tab_at=0,
                child="none", child_ms=0, pay=0, xp=0, at_pay=0, at_est=0, held=0, with_tab=false}
        end
        self._timeline = setmetatable({buckets=buckets, spans={}, crew_parts={}, sync_parts={}, count=0, depth=0, children={}, costs={}, pays={}, estimates={}}, Timeline)
        return
    end
    self._residual_probe = {
        peak = mode == nil and {} or nil,
        mode = mode,
        active = false,
        done = false,
        aborted = false,
        warm_start = nil,
        capture_start = nil,
        last_t = nil,
        gap_16 = 0,
        gap_33 = 0,
        gap_50 = 0,
        gap_max = 0,
        kingpin_publication_depth = 0,
        kingpin_publication_pending = false,
        kingpin_publication_invalid = false,
        kingpin_publication_start = nil,
        kingpin_publication_manager = nil,
        phases = {
            alerts = {count = 0, sum = 0, max = 0},
            assault = {count = 0, sum = 0, max = 0},
            assault_verify = {count = 0, sum = 0, max = 0},
            assault_verify_full = {count = 0, sum = 0, max = 0},
            assault_verify_light = {count = 0, sum = 0, max = 0},
            assault_native = {count = 0, sum = 0, max = 0},
            assault_animation = {count = 0, sum = 0, max = 0},
            assault_idle = {count = 0, sum = 0, max = 0},
            alerts_pnr_sync = {count = 0, sum = 0, max = 0},
            alerts_verify_pnr = {count = 0, sum = 0, max = 0},
            alerts_casing_sync = {count = 0, sum = 0, max = 0},
            alerts_casing_tick = {count = 0, sum = 0, max = 0},
            alerts_verify_casing = {count = 0, sum = 0, max = 0},
            assault_wave = {count = 0, sum = 0, max = 0},
            assault_vip = {count = 0, sum = 0, max = 0},
            assault_variant_transition = {count = 0, sum = 0, max = 0},
            assault_variant_throttled = {count = 0, sum = 0, max = 0},
            player = {count = 0, sum = 0, max = 0},
            player_capture = {count = 0, sum = 0, max = 0},
            player_render = {count = 0, sum = 0, max = 0},
            player_verify = {count = 0, sum = 0, max = 0},
            player_native_acquire = {count = 0, sum = 0, max = 0},
            crew_native_acquire = {count = 0, sum = 0, max = 0},
            crew_native_color = {count = 0, sum = 0, max = 0},
            crew_deck_present = {count = 0, sum = 0, max = 0},
            crew_deck_throttled = {count = 0, sum = 0, max = 0},
            crew_deck_event = {count = 0, sum = 0, max = 0},
            crew_deck_collect_present = {count = 0, sum = 0, max = 0},
            crew_deck_collect_throttled = {count = 0, sum = 0, max = 0},
            crew_deck_collect_event = {count = 0, sum = 0, max = 0},
            weapons = {count = 0, sum = 0, max = 0},
            weapon_leaves_present = {count = 0, sum = 0, max = 0},
            weapon_leaves_throttled = {count = 0, sum = 0, max = 0},
            weapon_mode_hook = {count = 0, sum = 0, max = 0},
            equipment = {count = 0, sum = 0, max = 0},
            equipment_collect = {count = 0, sum = 0, max = 0},
            equipment_snapshot = {count = 0, sum = 0, max = 0},
            equipment_present = {count = 0, sum = 0, max = 0},
            equipment_verify = {count = 0, sum = 0, max = 0},
            equipment_throttled = {count = 0, sum = 0, max = 0},
            crew = {count = 0, sum = 0, max = 0},
            crew_card_present = {count = 0, sum = 0, max = 0},
            crew_skin_layout = {count = 0, sum = 0, max = 0},
            crew_inline_layout = {count = 0, sum = 0, max = 0},
            crew_edge_build = {count = 0, sum = 0, max = 0},
            crew_card_verify = {count = 0, sum = 0, max = 0},
            crew_vital_owner = {count = 0, sum = 0, max = 0},
            crew_pickup_event = {count = 0, sum = 0, max = 0},
            crew_pickup_layout = {count = 0, sum = 0, max = 0},
            crew_progress_event = {count = 0, sum = 0, max = 0},
            team_tab_kill_event = {count = 0, sum = 0, max = 0},
            crew_progress_check = {count = 0, sum = 0, max = 0},
            crew_progress_arrival = {count = 0, sum = 0, max = 0},
            crew_progress_native = {count = 0, sum = 0, max = 0},
            crew_progress_handoff = {count = 0, sum = 0, max = 0},
            crew_buff_clearance = {count = 0, sum = 0, max = 0},
            crew_recharge_event = {count = 0, sum = 0, max = 0},
            crew_state_read = {count = 0, sum = 0, max = 0},
            crew_clock_flash = {count = 0, sum = 0, max = 0},
            crew_transient_present = {count = 0, sum = 0, max = 0},
            crew_transient_throttled = {count = 0, sum = 0, max = 0},
            crew_transient_release = {count = 0, sum = 0, max = 0},
            crew_roster = {count = 0, sum = 0, max = 0},
            crew_snapshot = {count = 0, sum = 0, max = 0},
            carry_local_event = {count = 0, sum = 0, max = 0},
            carry_peer_event = {count = 0, sum = 0, max = 0},
            carry_local_layout = {count = 0, sum = 0, max = 0},
            carry_pickup_open = {count = 0, sum = 0, max = 0},
            carry_pickup_land = {count = 0, sum = 0, max = 0},
            mission_pickup_layout = {count = 0, sum = 0, max = 0},
            mission_pickup_event = {count = 0, sum = 0, max = 0},
            interaction_open = {count = 0, sum = 0, max = 0},
            notice_build = {count = 0, sum = 0, max = 0},
            notice_frame = {count = 0, sum = 0, max = 0},
            notice_release = {count = 0, sum = 0, max = 0},
            interaction_validity = {count = 0, sum = 0, max = 0},
            interaction_width = {count = 0, sum = 0, max = 0},
            interaction_release = {count = 0, sum = 0, max = 0},
            interaction_handoff = {count = 0, sum = 0, max = 0},
            harmony = {count = 0, sum = 0, max = 0},
            harmony_delayed_sync = {count = 0, sum = 0, max = 0},
            local_debt_write = {count = 0, sum = 0, max = 0},
            local_base_write = {count = 0, sum = 0, max = 0},
            perk_native_write = {count = 0, sum = 0, max = 0},
            perk_native_sync = {count = 0, sum = 0, max = 0},
            perk_native_txn = {count = 0, sum = 0, max = 0},
            perk_owned_verify = {count = 0, sum = 0, max = 0},
            perk_owned_apply = {count = 0, sum = 0, max = 0},
            harmony_priority = {count = 0, sum = 0, max = 0},
            harmony_delayed_post = {count = 0, sum = 0, max = 0},
            reserve = {count = 0, sum = 0, max = 0},
            copr = {count = 0, sum = 0, max = 0},
            hacker_active = {count = 0, sum = 0, max = 0},
            perk_event = {count = 0, sum = 0, max = 0},
            perk_present = {count = 0, sum = 0, max = 0},
            perk_throttled = {count = 0, sum = 0, max = 0},
        perk_timer = {count = 0, sum = 0, max = 0},
            kingpin_active = {count = 0, sum = 0, max = 0},
            kingpin_event_prepare = {count = 0, sum = 0, max = 0},
            kingpin_event_chain = {count = 0, sum = 0, max = 0},
            kingpin_event_priority = {count = 0, sum = 0, max = 0},
            kingpin_event_post = {count = 0, sum = 0, max = 0},
            kingpin_event_final = {count = 0, sum = 0, max = 0},
            kingpin_event_terminal = {count = 0, sum = 0, max = 0},
            kingpin_publication_total = {count = 0, sum = 0, max = 0},
            kingpin_publication_capture = {count = 0, sum = 0, max = 0},
            kingpin_throttle_full = {count = 0, sum = 0, max = 0},
            kingpin_prepare_attempt = {count = 0, sum = 0, max = 0},
            kingpin_prepare_fast = {count = 0, sum = 0, max = 0},
            kingpin_prepare_full = {count = 0, sum = 0, max = 0},
            kingpin_reject_dirty = {count = 0, sum = 0, max = 0},
            kingpin_reject_cache = {count = 0, sum = 0, max = 0},
            kingpin_reject_activation = {count = 0, sum = 0, max = 0},
            kingpin_reject_snapshot = {count = 0, sum = 0, max = 0},
            kingpin_reject_layout = {count = 0, sum = 0, max = 0},
            kingpin_reject_identity = {count = 0, sum = 0, max = 0},
            kingpin_reject_cooldown = {count = 0, sum = 0, max = 0},
            kingpin_reject_verify = {count = 0, sum = 0, max = 0},
            kingpin_reject_render = {count = 0, sum = 0, max = 0},
            kingpin_reject_source = {count = 0, sum = 0, max = 0},
            kingpin_reject_exception = {count = 0, sum = 0, max = 0},
            kingpin_reject_postverify = {count = 0, sum = 0, max = 0},
            kingpin_reject_other = {count = 0, sum = 0, max = 0},
            harmony_duplicates = {count = 0, sum = 0, max = 0},
            harmony_duplicates_sig = {count = 0, sum = 0, max = 0},
            harmony_duplicates_collect = {count = 0, sum = 0, max = 0},
            harmony_duplicates_validate = {count = 0, sum = 0, max = 0},
            backdrop_present = {count = 0, sum = 0, max = 0},
            backdrop_throttled = {count = 0, sum = 0, max = 0},
            backdrop_event = {count = 0, sum = 0, max = 0},
            backdrop_rebuild = {count = 0, sum = 0, max = 0},
            backdrop_dds = {count = 0, sum = 0, max = 0},
            backdrop_reuse = {count = 0, sum = 0, max = 0},
            deployable_zero_present = {count = 0, sum = 0, max = 0},
            deployable_zero_throttled = {count = 0, sum = 0, max = 0},
            deployable_color = {count = 0, sum = 0, max = 0},
            -- Nested render samples, not additional time on top of the owners.
            gauge_dds = {count = 0, sum = 0, max = 0},
            gauge_rects = {count = 0, sum = 0, max = 0},
            vitals_layout = {count = 0, sum = 0, max = 0},
            gear_dds = {count = 0, sum = 0, max = 0},
            gear_mesh = {count = 0, sum = 0, max = 0},
            counter_layout = {count = 0, sum = 0, max = 0},
            combat_draw = {count = 0, sum = 0, max = 0},
            combat_buff_layout = {count = 0, sum = 0, max = 0},
            buff_cells = {count = 0, sum = 0, max = 0},
            suspicion_banner_layout = {count = 0, sum = 0, max = 0},
            challenge_popup_event = {count = 0, sum = 0, max = 0},
            challenge_popup_layout = {count = 0, sum = 0, max = 0},
            subtitle_event = {count = 0, sum = 0, max = 0},
            subtitle_layout = {count = 0, sum = 0, max = 0},
            subtitle_place = {count = 0, sum = 0, max = 0},
            team_tab_open = {count = 0, sum = 0, max = 0},
            team_tab_close = {count = 0, sum = 0, max = 0},
            team_tab_event = {count = 0, sum = 0, max = 0},
            team_tab_refresh = {count = 0, sum = 0, max = 0},
            team_tab_throttled = {count = 0, sum = 0, max = 0},
            team_tab_roster = {count = 0, sum = 0, max = 0},
            team_tab_loot = {count = 0, sum = 0, max = 0},
            team_tab_xp = {count = 0, sum = 0, max = 0},
            team_tab_footer = {count = 0, sum = 0, max = 0},
            team_tab_grid_hit = {count = 0, sum = 0, max = 0},
            team_tab_grid_build = {count = 0, sum = 0, max = 0},
            team_tab_columns = {count = 0, sum = 0, max = 0},
            team_tab_weapon_render = {count = 0, sum = 0, max = 0},
            team_tab_armor_read = {count = 0, sum = 0, max = 0},
            team_tab_armor_render = {count = 0, sum = 0, max = 0},
            team_tab_profile = {count = 0, sum = 0, max = 0},
            team_tab_context = {count = 0, sum = 0, max = 0},
            team_tab_estimate_hit = {count = 0, sum = 0, max = 0},
            team_tab_estimate = {count = 0, sum = 0, max = 0},
            team_tab_payout_hit = {count = 0, sum = 0, max = 0},
            team_tab_payout = {count = 0, sum = 0, max = 0},
            team_tab_bot_read = {count = 0, sum = 0, max = 0},
            buff_damage_plain = {count = 0, sum = 0, max = 0},
            buff_damage_assembly = {count = 0, sum = 0, max = 0},
            buff_damage_fallback = {count = 0, sum = 0, max = 0},
            buff_provider_update = {count = 0, sum = 0, max = 0},
            buff_notify = {count = 0, sum = 0, max = 0},
            objectives_anim = {count = 0, sum = 0, max = 0},
            objectives_anim_idle = {count = 0, sum = 0, max = 0},
            objectives_anim_active = {count = 0, sum = 0, max = 0},
            objectives_callback = {count = 0, sum = 0, max = 0},
            recovery = {count = 0, sum = 0, max = 0},
            runtime = {count = 0, sum = 0, max = 0},
            mission_feed = {count = 0, sum = 0, max = 0},
            mission_sync = {count = 0, sum = 0, max = 0},
            mission_title_sync = {count = 0, sum = 0, max = 0},
            mission_layout = {count = 0, sum = 0, max = 0},
            mission_verify = {count = 0, sum = 0, max = 0},
            mission_labels_verify = {count = 0, sum = 0, max = 0},
            damage_feedback_exposure = {count = 0, sum = 0, max = 0},
            damage_feedback_verify = {count = 0, sum = 0, max = 0},
            damage_feedback_idle_clean = {count = 0, sum = 0, max = 0},
            damage_feedback_idle_write = {count = 0, sum = 0, max = 0},
            damage_feedback_active = {count = 0, sum = 0, max = 0},
        },
    }
    if mode == nil then
        if readable and type(flag) == "string" and flag:match("^%s*watch%s*$") then
            self._residual_probe.watch = {windows = 0}
        end
        local phases = self._residual_probe.phases
        for _, name in ipairs(detail_phases) do
            phases[name] = {count = 0, sum = 0, max = 0}
        end
    end
end
RT:_residual_load()

-- Temporary opt-in frame QPC capture. It arms only when the general residual
-- sentinel (KYO_RESIDUAL_PERF with no mode) coexists with a KYO_FRAME_QPC flag
-- file and a valid SavePath. It records QueryPerformanceCounter spans around
-- the runtime phase of each captured HUD update into a flat capped buffer and
-- flushes one CSV at probe finish. No option, manifest or native field, no IO
-- during updates, no output on abort and no QPC or write after the probe is
-- done. The os.clock phase quantization is left untouched.
function RT:_frame_qpc_diag(state, reason)
    if state == nil or state.diag_done then return end
    state.diag_done = true
    if type(log) == "function" then
        pcall(log, "[KyoHUD][FrameQPC] unavailable: " .. tostring(reason))
    end
end

function RT:_frame_qpc_load()
    self._frame_qpc = nil
    local p = self._residual_probe
    if not p or p.mode ~= nil then return end
    if type(SavePath) ~= "string" or SavePath == "" then return end
    if type(io) ~= "table" or type(io.open) ~= "function" then return end
    local ok_flag, flag_handle = pcall(io.open, ModPath .. "KYO_FRAME_QPC", "r")
    if not ok_flag or not flag_handle then return end
    pcall(function() flag_handle:close() end)
    -- No state or buffer allocation before the opt-in gates above pass.
    local state = {
        ready = false,
        disabled = false,
        flushed = false,
        diag_done = false,
        active = false,
        rows = 0,
        cap = 4096,
        hz = nil,
        buf = nil,
        kernel = nil,
        query_counter = nil,
        last_qpc = nil,
        start = nil,
        game_t = nil,
        baseline = {0, 0, 0, 0, 0, 0, 0, 0, 0},
        starts = {},
        ends = {},
        games = {},
        vals = {},
    }
    self._frame_qpc = state
    local ok_require, ffi = pcall(require, "ffi")
    if not ok_require or type(ffi) ~= "table" then
        self:_frame_qpc_diag(state, "ffi unavailable")
        return
    end
    if ffi.os ~= "Windows" then
        self:_frame_qpc_diag(state, "ffi.os is not Windows")
        return
    end
    local ok_cdef = pcall(ffi.cdef,
        "int __stdcall QueryPerformanceCounter(int64_t*); int __stdcall QueryPerformanceFrequency(int64_t*);")
    if not ok_cdef then
        self:_frame_qpc_diag(state, "ffi.cdef failed")
        return
    end
    local ok_new, buf = pcall(ffi.new, "int64_t[1]")
    if not ok_new or buf == nil then
        self:_frame_qpc_diag(state, "ffi.new failed")
        return
    end
    local ok_load, kernel = pcall(ffi.load, "kernel32")
    if not ok_load or kernel == nil then
        self:_frame_qpc_diag(state, "kernel32 load failed")
        return
    end
    local ok_syms, qpc, qpf = pcall(function()
        return kernel.QueryPerformanceCounter, kernel.QueryPerformanceFrequency
    end)
    if not ok_syms or qpc == nil or qpf == nil then
        self:_frame_qpc_diag(state, "kernel32 QueryPerformanceCounter/Frequency missing")
        return
    end
    state.buf = buf
    state.query_counter = qpc
    state.kernel = kernel
    local ok_qpf, qpf_ret = pcall(qpf, buf)
    if not ok_qpf or not qpf_ret or qpf_ret == 0 then
        self:_frame_qpc_diag(state, "QueryPerformanceFrequency failed")
        return
    end
    local hz = tonumber(buf[0])
    if not finite(hz) or hz ~= math.floor(hz) or hz <= 0 or hz > 9007199254740991 then
        self:_frame_qpc_diag(state, "invalid QueryPerformanceFrequency")
        return
    end
    state.hz = hz
    state.ready = true
    -- Frame buffers are preallocated only after the Windows setup succeeded.
    do
        for i = 1, state.cap do
            state.starts[i] = 0
            state.ends[i] = 0
            state.games[i] = 0
        end
        for i = 1, 9 * state.cap do
            state.vals[i] = 0
        end
    end
end

function RT:_frame_qpc_read(state)
    if not state.ready or state.disabled then return nil end
    local ok, qpc_ret = pcall(state.query_counter, state.buf)
    if not ok or not qpc_ret or qpc_ret == 0 then
        state.disabled = true
        return nil
    end
    local v = tonumber(state.buf[0])
    if not finite(v) or v ~= math.floor(v) or v < 0 or v > 9007199254740991 then
        state.disabled = true
        return nil
    end
    if state.last_qpc ~= nil and v < state.last_qpc then
        state.disabled = true
        return nil
    end
    state.last_qpc = v
    return v
end

function RT:_frame_qpc_row_begin(t)
    local state = self._frame_qpc
    if not state or state.disabled then return end
    if state.active then
        -- Reentry while a row is pending: disable QPC collection only and
        -- clear the pending row; the pending update is never bracketed.
        state.active = false
        state.start = nil
        state.game_t = nil
        state.disabled = true
        return
    end
    local p = self._residual_probe
    if not p or p.done or not p.active then return end
    if state.rows >= state.cap then return end
    if not finite(t) then return end
    if state.rows == 0 then
        local ph = p.phases
        if type(ph) ~= "table" then return end
        do
            local baseline = state.baseline
            baseline[1] = ph.player.sum
            baseline[2] = ph.harmony.sum
            baseline[3] = ph.player_verify.sum
            baseline[4] = ph.damage_feedback_verify.sum
            baseline[5] = ph.perk_owned_verify.sum
            baseline[6] = ph.perk_native_txn.sum
            baseline[7] = ph.harmony_duplicates.sum
            baseline[8] = ph.combat_draw.sum
            baseline[9] = ph.mission_feed.sum
        end
    end
    local now = self:_frame_qpc_read(state)
    if now == nil then return end
    state.active = true
    state.start = now
    state.game_t = t
end

function RT:_frame_qpc_row_end()
    local state = self._frame_qpc
    if not state or state.disabled or not state.active then return end
    state.active = false
    local start = state.start
    local game_t = state.game_t
    state.start = nil
    state.game_t = nil
    if start == nil then return end
    local p = self._residual_probe
    local ph = p and p.phases or nil
    if type(ph) ~= "table" then
        state.disabled = true
        return
    end
    local now = self:_frame_qpc_read(state)
    if now == nil or now < start then
        state.disabled = true
        return
    end
    local index = state.rows + 1
    local baseline = state.baseline
    do
        local offset = (index - 1) * 9
        state.vals[offset + 1] = (ph.player.sum - baseline[1]) * 1000
        state.vals[offset + 2] = (ph.harmony.sum - baseline[2]) * 1000
        state.vals[offset + 3] = (ph.player_verify.sum - baseline[3]) * 1000
        state.vals[offset + 4] = (ph.damage_feedback_verify.sum - baseline[4]) * 1000
        state.vals[offset + 5] = (ph.perk_owned_verify.sum - baseline[5]) * 1000
        state.vals[offset + 6] = (ph.perk_native_txn.sum - baseline[6]) * 1000
        state.vals[offset + 7] = (ph.harmony_duplicates.sum - baseline[7]) * 1000
        state.vals[offset + 8] = (ph.combat_draw.sum - baseline[8]) * 1000
        state.vals[offset + 9] = (ph.mission_feed.sum - baseline[9]) * 1000
    end
    baseline[1] = ph.player.sum
    baseline[2] = ph.harmony.sum
    baseline[3] = ph.player_verify.sum
    baseline[4] = ph.damage_feedback_verify.sum
    baseline[5] = ph.perk_owned_verify.sum
    baseline[6] = ph.perk_native_txn.sum
    baseline[7] = ph.harmony_duplicates.sum
    baseline[8] = ph.combat_draw.sum
    baseline[9] = ph.mission_feed.sum
    state.starts[index] = start
    state.ends[index] = now
    state.games[index] = game_t
    state.rows = index
    if index >= state.cap then
        state.disabled = true
    end
end

function RT:_frame_qpc_flush()
    local state = self._frame_qpc
    if not state or state.flushed or state.rows <= 0 then return end
    state.flushed = true
    state.disabled = true
    if type(SavePath) ~= "string" or SavePath == "" then return end
    if type(io) ~= "table" or type(io.open) ~= "function" then return end
    local parts
    do
        parts = {
            "qpc_hz,start_qpc,end_qpc,game_t,runtime_ms,player_ms,"
            .. "harmony_ms,player_verify_ms,damage_feedback_verify_ms,"
            .. "perk_owned_verify_ms,perk_native_txn_ms,"
            .. "harmony_duplicates_ms,combat_draw_ms,mission_feed_ms\n",
        }
        local hz = state.hz
        for i = 1, state.rows do
            local s = state.starts[i]
            local e = state.ends[i]
            local offset = (i - 1) * 9
            parts[#parts + 1] = string.format(
                "%.0f,%.0f,%.0f,%.6f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f\n",
                hz, s, e, state.games[i],
                (e - s) * 1000 / hz,
                state.vals[offset + 1], state.vals[offset + 2], state.vals[offset + 3],
                state.vals[offset + 4], state.vals[offset + 5], state.vals[offset + 6],
                state.vals[offset + 7], state.vals[offset + 8], state.vals[offset + 9])
        end
    end
    local ok_open, handle = pcall(io.open, SavePath .. "kyohud-frame-qpc.csv", "w")
    if not ok_open or not handle then
        self:_frame_qpc_diag(state, "csv open failed")
        return
    end
    local ok_payload, payload = pcall(table.concat, parts)
    local ok_write, write_ret, write_err
    if ok_payload then
        ok_write, write_ret, write_err = pcall(handle.write, handle, payload)
    end
    local ok_close = pcall(handle.close, handle)
    if not ok_payload then
        self:_frame_qpc_diag(state, "csv payload failed")
    elseif not ok_write or write_ret == nil or write_ret == false then
        self:_frame_qpc_diag(state, "csv write failed: " .. tostring(write_err or write_ret))
    elseif not ok_close then
        self:_frame_qpc_diag(state, "csv close failed")
    end
end

RT:_frame_qpc_load()

function RT:_residual_player_alive()
    local status, unit = safe_call(managers and managers.player or nil, "player_unit")
    if status ~= CALL_OK or unit == nil then return false end
    if type(alive) ~= "function" then return true end
    local ok_alive, is_alive = pcall(alive, unit)
    return ok_alive and is_alive == true
end

function RT:_residual_stamp()
    local p = self._residual_probe
    if not p or p.done or not p.active then return nil end
    if type(os) ~= "table" then return nil end
    local clock = os.clock
    if type(clock) ~= "function" then return nil end
    local ok, now = pcall(clock)
    if not ok or not finite(now) then return nil end
    return now
end

-- General capture only. Snapshot cumulative counters before timing the tick:
-- publications between ticks must not appear in the slowest update. Nested
-- phases overlap and must never be added together.
local peak_phases = {
    "player_capture", "player_render", "player_verify", "crew_deck_collect_throttled",
    "alerts", "assault", "player", "weapons", "equipment", "crew", "harmony",
    "harmony_priority", "harmony_duplicates", "perk_timer", "perk_owned_verify",
    "crew_deck_present", "crew_deck_throttled", "recovery",
    "equipment_snapshot", "equipment_present", "equipment_verify", "harmony_duplicates_sig",
    "harmony_duplicates_validate", "harmony_duplicates_collect", "player_native_acquire", "crew_native_acquire",
    "hacker_active", "kingpin_active", "perk_present", "perk_throttled",
    "backdrop_present", "backdrop_throttled",
    "reserve", "perk_native_txn", "crew_card_present", "crew_card_verify",
    "assault_verify_light", "assault_verify_full",
    "assault_native", "assault_animation", "counter_layout",
    "crew_roster", "crew_snapshot", "mission_verify", "mission_labels_verify",
    "mission_layout", "mission_sync", "objectives_anim",
}
for _, name in ipairs(detail_phases) do peak_phases[#peak_phases + 1] = name end

local function probe_heap()
    if type(collectgarbage) ~= "function" then return nil end
    local ok, value = pcall(collectgarbage, "count")
    if not ok or not finite(value) or value < 0 then return nil end
    return value
end
Timeline.read_heap = probe_heap

function RT:_residual_record(name, start, detail)
    local p = self._residual_probe
    if not p or p.done or not p.active then return end
    -- Close the QPC row even when the legacy os.clock stamp is unusable.
    if name == "runtime" then
        self:_frame_qpc_row_end()
    end
    if type(start) ~= "number" or not finite(start) then return end
    local phase = p.phases[name]
    if not phase then return end
    local now = self:_residual_stamp()
    if now == nil then return end
    local delta = now - start
    if not finite(delta) or delta < 0 then return end
    -- Attribute the same interval to its method without a second clock read.
    local method = detail and p.phases[detail]
    if method then
        method.count = method.count + 1
        method.sum = method.sum + delta
        if delta > method.max then method.max = delta end
    end
    phase.count = phase.count + 1
    phase.sum = phase.sum + delta
    if delta > phase.max then
        phase.max = delta
        local peak = p.peak
        if name == "runtime" and peak and peak.started then
            peak.time = delta
            peak.index = phase.count
            local hud = kyohud.hud
            peak.crew_full = hud.crew ~= nil and hud.crew._update_ran_now == true
            peak.player_full = hud.player ~= nil and hud.player._update_ran_now == true
            peak.equipment_full = hud.equipment ~= nil and hud.equipment._update_ran_now == true
            local heap = probe_heap()
            peak.heap_delta = heap and peak.heap and (heap - peak.heap) or nil
            for i = 1, #peak_phases do
                local part = p.phases[peak_phases[i]]
                part.at_peak = part.sum - part.before_update
            end
        end
    end
end

local function kingpin_new_bin()
    return {
        count = 0,
        events = 0,
        heap_drop_count = 0,
        heap_drop_kb = 0,
        clock_missing = 0,
        heap_missing = 0,
        max_gap_ms = nil,
        max_gap_clock_ms = nil,
        max_gap_heap_delta_kb = nil,
        max_gap_runtime_ms = nil,
        max_gap_prepare_ms = nil,
        max_gap_chain_ms = nil,
        max_gap_priority_ms = nil,
        max_gap_post_ms = nil,
        max_gap_final_ms = nil,
        runtime_ms = 0,
        prepare_ms = 0,
        chain_ms = 0,
        priority_ms = 0,
        post_ms = 0,
        final_ms = 0,
        clock_elapsed_ms = 0,
        clock_count = 0,
        heap_rise_kb = 0,
        heap_rise_count = 0,
        heap_drop_gap_max_ms = nil,
        publication_ms = 0,
        capture_ms = 0,
        throttle_ms = 0,
        max_gap_publication_ms = nil,
        max_gap_capture_ms = nil,
        max_gap_throttle_ms = nil,
    }
end

local function kingpin_read_clock()
    if type(os) ~= "table" or type(os.clock) ~= "function" then return nil end
    local ok, value = pcall(os.clock)
    if not ok or not finite(value) or value < 0 then return nil end
    return value
end

local function kingpin_report_int(value)
    if type(value) ~= "number" or not finite(value) then return "unknown" end
    return string.format("%d", value)
end

local function kingpin_report_num(value)
    if type(value) ~= "number" or not finite(value) then return "unknown" end
    return string.format("%.3f", value)
end

local function kingpin_format_bin(label, bin)
    return string.format(
        "[KyoHUD][KingpinIntervals]: bin=%s count=%s events=%s "
        .. "heap_drop_count=%s heap_drop_kb=%s clock_missing=%s "
        .. "heap_missing=%s max_gap_ms=%s max_gap_clock_ms=%s "
        .. "max_gap_heap_delta_kb=%s max_gap_runtime_ms=%s "
        .. "max_gap_prepare_ms=%s max_gap_chain_ms=%s "
        .. "max_gap_priority_ms=%s max_gap_post_ms=%s "
        .. "max_gap_final_ms=%s runtime_ms=%s prepare_ms=%s chain_ms=%s "
        .. "priority_ms=%s post_ms=%s final_ms=%s clock_elapsed_ms=%s "
        .. "clock_count=%s heap_rise_kb=%s heap_rise_count=%s "
        .. "heap_drop_gap_max_ms=%s publication_ms=%s capture_ms=%s throttle_ms=%s "
        .. "max_gap_publication_ms=%s max_gap_capture_ms=%s max_gap_throttle_ms=%s",
        label,
        kingpin_report_int(bin.count),
        kingpin_report_int(bin.events),
        kingpin_report_int(bin.heap_drop_count),
        kingpin_report_num(bin.heap_drop_kb),
        kingpin_report_int(bin.clock_missing),
        kingpin_report_int(bin.heap_missing),
        kingpin_report_num(bin.max_gap_ms),
        kingpin_report_num(bin.max_gap_clock_ms),
        kingpin_report_num(bin.max_gap_heap_delta_kb),
        kingpin_report_num(bin.max_gap_runtime_ms),
        kingpin_report_num(bin.max_gap_prepare_ms),
        kingpin_report_num(bin.max_gap_chain_ms),
        kingpin_report_num(bin.max_gap_priority_ms),
        kingpin_report_num(bin.max_gap_post_ms),
        kingpin_report_num(bin.max_gap_final_ms),
        kingpin_report_num(bin.runtime_ms),
        kingpin_report_num(bin.prepare_ms),
        kingpin_report_num(bin.chain_ms),
        kingpin_report_num(bin.priority_ms),
        kingpin_report_num(bin.post_ms),
        kingpin_report_num(bin.final_ms),
        kingpin_report_num(bin.clock_elapsed_ms),
        kingpin_report_int(bin.clock_count),
        kingpin_report_num(bin.heap_rise_kb),
        kingpin_report_int(bin.heap_rise_count),
        kingpin_report_num(bin.heap_drop_gap_max_ms),
        kingpin_report_num(bin.publication_ms),
        kingpin_report_num(bin.capture_ms),
        kingpin_report_num(bin.throttle_ms),
        kingpin_report_num(bin.max_gap_publication_ms),
        kingpin_report_num(bin.max_gap_capture_ms),
        kingpin_report_num(bin.max_gap_throttle_ms))
end

local function kingpin_emit(line)
    if type(log) == "function" then pcall(log, line) end
end

function RT:_kingpin_interval_sample(t)
    local p = self._residual_probe
    if not p or p.done or not p.active then return end
    if p.mode ~= "kingpin" then return end
    if type(t) ~= "number" or not finite(t) then return end
    local iv = p.kingpin_intervals
    if iv == nil then
        iv = {
            attempts = 0,
            capped = false,
            reported = false,
            bins = {
                published = kingpin_new_bin(),
                terminal = kingpin_new_bin(),
                no_publication = kingpin_new_bin(),
            },
            prev_t = nil,
            prev_clock = nil,
            prev_heap = nil,
            prev_terminal = 0,
            prev_prepare = 0,
            prev_runtime = 0,
            prev_event_prepare = 0,
            prev_event_chain = 0,
            prev_event_priority = 0,
            prev_event_post = 0,
            prev_event_final = 0,
        }
        p.kingpin_intervals = iv
    end
    if iv.capped then return end

    local clock_now = kingpin_read_clock()
    local heap_now = probe_heap()

    local attempts = (iv.attempts or 0) + 1
    iv.attempts = attempts
    if attempts >= 4096 then iv.capped = true end

    local ph = p.phases
    local cur_terminal = (ph.kingpin_event_terminal and ph.kingpin_event_terminal.count) or 0
    local cur_prepare = (ph.kingpin_prepare_attempt and ph.kingpin_prepare_attempt.count) or 0
    local cur_runtime = (ph.runtime and ph.runtime.sum) or 0
    local cur_event_prepare = (ph.kingpin_event_prepare and ph.kingpin_event_prepare.sum) or 0
    local cur_event_chain = (ph.kingpin_event_chain and ph.kingpin_event_chain.sum) or 0
    local cur_event_priority = (ph.kingpin_event_priority and ph.kingpin_event_priority.sum) or 0
    local cur_event_post = (ph.kingpin_event_post and ph.kingpin_event_post.sum) or 0
    local cur_event_final = (ph.kingpin_event_final and ph.kingpin_event_final.sum) or 0
    local cur_publication = (ph.kingpin_publication_total and ph.kingpin_publication_total.sum) or 0
    local cur_capture = (ph.kingpin_publication_capture and ph.kingpin_publication_capture.sum) or 0
    local cur_throttle = (ph.kingpin_throttle_full and ph.kingpin_throttle_full.sum) or 0

    if attempts == 1 then
        iv.prev_t = t
        iv.prev_clock = clock_now
        iv.prev_heap = heap_now
        iv.prev_terminal = cur_terminal
        iv.prev_prepare = cur_prepare
        iv.prev_runtime = cur_runtime
        iv.prev_event_prepare = cur_event_prepare
        iv.prev_event_chain = cur_event_chain
        iv.prev_event_priority = cur_event_priority
        iv.prev_event_post = cur_event_post
        iv.prev_event_final = cur_event_final
        iv.prev_publication = cur_publication
        iv.prev_capture = cur_capture
        iv.prev_throttle = cur_throttle
        return
    end

    local terminal_delta = cur_terminal - (iv.prev_terminal or 0)
    local prepare_delta = cur_prepare - (iv.prev_prepare or 0)
    local runtime_delta = cur_runtime - (iv.prev_runtime or 0)
    local event_prepare_delta = cur_event_prepare - (iv.prev_event_prepare or 0)
    local event_chain_delta = cur_event_chain - (iv.prev_event_chain or 0)
    local event_priority_delta = cur_event_priority - (iv.prev_event_priority or 0)
    local event_post_delta = cur_event_post - (iv.prev_event_post or 0)
    local event_final_delta = cur_event_final - (iv.prev_event_final or 0)
    local publication_delta = cur_publication - (iv.prev_publication or 0)
    local capture_delta = cur_capture - (iv.prev_capture or 0)
    local throttle_delta = cur_throttle - (iv.prev_throttle or 0)

    local bin
    if terminal_delta > 0 then
        bin = iv.bins.terminal
    elseif prepare_delta > 0 then
        bin = iv.bins.published
    else
        bin = iv.bins.no_publication
    end

    local gap_ms = nil
    if iv.prev_t ~= nil then
        local gap = (t - iv.prev_t) * 1000
        if finite(gap) and gap >= 0 then gap_ms = gap end
    end

    local clock_delta_ms = nil
    if clock_now ~= nil and iv.prev_clock ~= nil and clock_now >= iv.prev_clock then
        local delta = (clock_now - iv.prev_clock) * 1000
        if finite(delta) then clock_delta_ms = delta end
    end
    if clock_delta_ms == nil then
        bin.clock_missing = bin.clock_missing + 1
    else
        bin.clock_elapsed_ms = bin.clock_elapsed_ms + clock_delta_ms
        bin.clock_count = bin.clock_count + 1
    end

    local heap_delta_kb = nil
    if heap_now ~= nil and iv.prev_heap ~= nil then
        local delta = heap_now - iv.prev_heap
        if finite(delta) then heap_delta_kb = delta end
    end
    if heap_delta_kb == nil then
        bin.heap_missing = bin.heap_missing + 1
    elseif heap_delta_kb > 0 then
        bin.heap_rise_kb = bin.heap_rise_kb + heap_delta_kb
        bin.heap_rise_count = bin.heap_rise_count + 1
    elseif heap_delta_kb < 0 then
        bin.heap_drop_count = bin.heap_drop_count + 1
        bin.heap_drop_kb = bin.heap_drop_kb + (-heap_delta_kb)
        if gap_ms ~= nil and (bin.heap_drop_gap_max_ms == nil or gap_ms > bin.heap_drop_gap_max_ms) then
            bin.heap_drop_gap_max_ms = gap_ms
        end
    end

    bin.count = bin.count + 1
    bin.events = bin.events + terminal_delta + prepare_delta

    local runtime_ms = runtime_delta * 1000
    local event_prepare_ms = event_prepare_delta * 1000
    local event_chain_ms = event_chain_delta * 1000
    local event_priority_ms = event_priority_delta * 1000
    local event_post_ms = event_post_delta * 1000
    local event_final_ms = event_final_delta * 1000
    bin.runtime_ms = bin.runtime_ms + runtime_ms
    bin.prepare_ms = bin.prepare_ms + event_prepare_ms
    bin.chain_ms = bin.chain_ms + event_chain_ms
    bin.priority_ms = bin.priority_ms + event_priority_ms
    bin.post_ms = bin.post_ms + event_post_ms
    bin.final_ms = bin.final_ms + event_final_ms
    local publication_ms = publication_delta * 1000
    local capture_ms = capture_delta * 1000
    local throttle_ms = throttle_delta * 1000
    bin.publication_ms = (bin.publication_ms or 0) + publication_ms
    bin.capture_ms = (bin.capture_ms or 0) + capture_ms
    bin.throttle_ms = (bin.throttle_ms or 0) + throttle_ms

    if gap_ms ~= nil then
        if bin.max_gap_ms == nil or gap_ms > bin.max_gap_ms then
            bin.max_gap_ms = gap_ms
            bin.max_gap_clock_ms = clock_delta_ms
            bin.max_gap_heap_delta_kb = heap_delta_kb
            bin.max_gap_runtime_ms = runtime_ms
            bin.max_gap_prepare_ms = event_prepare_ms
            bin.max_gap_chain_ms = event_chain_ms
            bin.max_gap_priority_ms = event_priority_ms
            bin.max_gap_post_ms = event_post_ms
            bin.max_gap_final_ms = event_final_ms
            bin.max_gap_publication_ms = publication_ms
            bin.max_gap_capture_ms = capture_ms
            bin.max_gap_throttle_ms = throttle_ms
        end
    end

    iv.prev_t = t
    iv.prev_clock = clock_now
    iv.prev_heap = heap_now
    iv.prev_terminal = cur_terminal
    iv.prev_prepare = cur_prepare
    iv.prev_runtime = cur_runtime
    iv.prev_event_prepare = cur_event_prepare
    iv.prev_event_chain = cur_event_chain
    iv.prev_event_priority = cur_event_priority
    iv.prev_event_post = cur_event_post
    iv.prev_event_final = cur_event_final
    iv.prev_publication = cur_publication
    iv.prev_capture = cur_capture
    iv.prev_throttle = cur_throttle
end

function RT:_kingpin_interval_report(status)
    local p = self._residual_probe
    if not p or p.mode ~= "kingpin" then return end
    local iv = p.kingpin_intervals
    if type(iv) ~= "table" or iv.reported then return end
    iv.reported = true
    local bins = iv.bins
    local ok_pub, line_pub = pcall(kingpin_format_bin, "published", bins.published)
    if not ok_pub then line_pub = "[KyoHUD][KingpinIntervals]: bin=published format_failed" end
    local ok_term, line_term = pcall(kingpin_format_bin, "terminal", bins.terminal)
    if not ok_term then line_term = "[KyoHUD][KingpinIntervals]: bin=terminal format_failed" end
    local ok_nop, line_nop = pcall(kingpin_format_bin, "no_publication", bins.no_publication)
    if not ok_nop then line_nop = "[KyoHUD][KingpinIntervals]: bin=no_publication format_failed" end
    local ok_meta, line_meta = pcall(string.format,
        "[KyoHUD][KingpinIntervals]: meta attempts=%s capped=%s status=%s; "
        .. "Lua heap KB net; os.clock wall elapsed not CPU; "
        .. "HUD entry intervals not GPU and not presented frames; no_publication not inactive; "
        .. "publication_ms includes capture and event; throttle_ms includes verification and render; "
        .. "runtime/event scopes may overlap do not add; "
        .. "never add or subtract independent maxima; "
        .. "heap drop not GC cause; first partial and abort partial excluded",
        tostring(iv.attempts), tostring(iv.capped), tostring(status))
    if not ok_meta then line_meta = "[KyoHUD][KingpinIntervals]: meta format_failed" end
    kingpin_emit(line_pub)
    kingpin_emit(line_term)
    kingpin_emit(line_nop)
    kingpin_emit(line_meta)
end

function RT:_residual_abort(reason)
    local p = self._residual_probe
    if not p or p.done then return end
    p.watch = nil
    p.done = true
    p.active = false
    self:_kingpin_interval_report("abort")
    if p.aborted then return end
    p.aborted = true
    pcall(log, "[KyoHUD][ResidualProbe] aborted: " .. (reason or "invalid"))
end

-- A gap is an interval between HUD ticks, not the duration of a render.
-- The triggering interval precedes the sample: report it separately.
local function finish_watch(p, w)
    local ph, peak = p.phases, p.peak
    local function ms(name)
        return peak.time and string.format("%.3f", ph[name].at_peak * 1000) or "?"
    end
    local msg = string.format("[KyoHUD][HitchWatch] window=%d trigger=%s trigger_gap_ms=%.2f frames=%d runtime_total_ms=%.3f gap33=%d gap50=%d gap_max_ms=%.2f peak_update_ms=%s peak_vm_delta_kib=%s",
        w.windows, w.trigger, w.gap, ph.runtime.count, ph.runtime.sum * 1000,
        p.gap_33, p.gap_50, p.gap_max, peak.time and string.format("%.3f", peak.time * 1000) or "?",
        peak.heap_delta and string.format("%.2f", peak.heap_delta) or "?")
    for _, name in ipairs({"player", "crew", "equipment", "recovery", "harmony", "harmony_priority",
            "harmony_duplicates", "h5_local", "h5_crew", "reserve", "mission_verify", "assault",
            "assault_native", "assault_animation", "assault_verify_light", "assault_verify_full",
            "weapons", "weapon_poll", "counter_layout", "weapon_render",
            "h5_player_targets", "h5_weapon_targets", "h5_equipment_targets", "h5_crew_targets", "player_native_acquire", "h5_proof",
            "priority_team", "crew_conflict", "recovery_mount", "recovery_mission", "recovery_objectives",
            "player_capture", "player_render", "player_verify", "crew_deck_collect_throttled",
            "player_actor", "objective_snapshot", "reserve_sync", "reserve_post", "objective_verify",
            "crew_roster", "crew_snapshot", "crew_card_present", "crew_card_verify"}) do
        msg = msg .. " peak_" .. name .. "=" .. ms(name)
    end
    w.trigger, w.stop = nil, p.last_t
    if w.windows >= 24 then p.watch = nil end
    pcall(log, msg .. " full_player=" .. tostring(peak.player_full) .. " full_crew=" .. tostring(peak.crew_full)
        .. " full_equipment=" .. tostring(peak.equipment_full))
end

function RT:_residual_finish()
    local p = self._residual_probe
    if not p or p.done then return end
    p.done = true
    p.active = false
    local ph = p.phases
    if p.watch then
        if self._frame_qpc then
            p.watch = nil
        elseif p.watch.trigger then
            return finish_watch(p, p.watch)
        else
            p.watch.stop, p.watch.deadline = p.last_t, p.last_t + 3600
        end
    end
    local label = "HUD intervals, not GPU; os.clock quantized; runtime inclusive; nested under assault; mission_feed outside runtime; mission_sync/layout/verify inclusive all callers incl recovery; mission_title_sync inclusive title sync/fitting nested under mission_sync for all callers and mission_labels_verify is inclusive on all _verify_labels callers; since the layout optimization the _update_layout branch runs only when the state is not verified (_render_verified ~= true), so on stable certified feeds only the _verify_render call counts, neither pure text_rect nor translation time; do not add nested mission totals to module totals; objectives_anim runtime inclusive; objectives_anim_idle/active split eligible animate only (early returns unclassified) and the finishing frame counts active; objectives_callback nested/overlapping, no sum totals"
        .. "; harmony_delayed_sync/priority/delayed_post/duplicates nested under harmony but all callers count (overlaps possible); reserve aggregates pre-priority sync and post-priority release checks, nested under harmony, all callers count; copr aggregates pre-priority sync and post-priority release checks, nested under harmony, all callers count; hacker_active is nested-inclusive around the hacker-active event plus its pre-priority sync and post-priority checks for all callers and stays distinct from the separate harmony_priority checks; kingpin_active is nested-inclusive around the Kingpin activity event plus its pre-priority sync, post-priority checks and terminal/invalid branch for all callers, overlaps generic equipment phases, and is never summed with them; combat_draw outside runtime"
        .. "; backdrop_present/throttled/event start after H5; throttled is the gate only; rebuild and dds overlap whole passes rebuilding polygons or presenting a verified texture"
        .. "; equipment_collect/equipment_snapshot/equipment_present/equipment_verify are nested-inclusive overlapping equipment phases (snapshot and verify inside present, H5 certification verify, HUD transition callers included) and equipment_throttled counts equipment update throttle early returns; perk_timer covers the visible Tag Team/Leech timer refresh on those returns (including failed checks), not the separate pre/post priority checks; they overlap each other and the overall equipment bucket, so never sum them"
        .. "; player_capture/player_render/player_verify are nested inclusive overlapping player phases (render and verify nest under capture through the real player path) and player_native_acquire/crew_native_acquire time only the real _h5_acquire_group native acquisition for local_ prefixed and crew_ groups respectively, excluding coordination and target collection; never sum them"
        .. "; crew_deck_present/throttled/event measure the synchronous crew deck render and fresh proof per card, excluding collection and lease acquisition; crew_deck_collect_present/throttled/event measure the eligible card's native leaf collection before rendering, excluding identity resolution, render, proof and lease acquisition; event is a nil-time native batch, and present/throttled describe crew presentation, not GPU frames"
        .. "; crew_card_present measures the actor-card rendering loop (including reflows and retries), nested under crew, excluding the roster, coverage and full verifier; crew_card_verify measures the full crew verification, including failed attempts and repair retries; neither is the light check on throttled frames"
        .. "; crew_native_color covers admitted remote health/armor/ammo/revives writers and their single-leaf alpha readback, including deferred health resumes; it excludes unleased paths, proxy setup and the full crew coordination phase"
        .. "; perk_native_write remains the real intercepted native setter count; perk_native_txn counts outermost validated release+immediate reacquire transaction batches only, not nested setters; perk_owned_verify times only the fresh targeted player:verify_perk(kind) checks, nested under the perk native/sync scopes and never the whole-verifier calls; perk_owned_apply times alpha-only contour updates nested under native transactions, not full layout/render"
        .. "; kingpin_event_prepare/chain/priority/post/final/terminal are Kingpin event ONLY nested sub-phases counted solely inside the synchronous phase==kingpin_active seam plus its existing terminal/invalid branch; they exclude normal runtime/throttled phase detail (still in the old kingpin_active total), pre-seam native work, source qualification and GPU/GC and are never additive to module or kingpin_active totals; kingpin_event_priority/post/final are recorded only on non-stable events (first acquisition, new activation, re-acquired lease or released binding) and are legitimately zero on a stable continuation because the chain has just re-verified the held lease and the prepare has just certified the owned render, while the generic priority and the per-frame throttle verification still run every frame"
        .. "; kingpin_publication_total is nested-inclusive only around the native HUD set_player_ability_radial relay plus the nested set_teammate_ability_radial capture/seam it triggers; it excludes pre-call PlayerDamage work, later same-method PostHooks and outer wrappers; it is wall elapsed, not CPU or presented frames; overlapping inner scopes do not add"
        .. "; kingpin_publication_capture times only the two publication capture callbacks (_capture_activity and _capture_kingpin_activity), excluding the local rejection fallback, the pre-seam gate and the native setter/event seam; kingpin_throttle_full times the full throttled equipment update including render and all certification but not the equipment_throttled preamble; both are wall elapsed, not CPU or presented frames; publication includes capture/event and throttle includes verification/render; runtime/event scopes overlap and independent maxima must never be added or subtracted"
        .. "; kingpin_prepare_attempt/fast/full and kingpin_reject_dirty/cache/activation/snapshot/layout/identity/cooldown/verify/render/source/exception/postverify/other are count-only counters, not timings; only count is emitted, sum/max remain zero"
        .. "; harmony_duplicates_sig/collect/validate are nested-inclusive sub-phases under harmony_duplicates and are never additive: sig covers the crew coverage signature build, its prev/new compare and the memo store; collect covers every coordination target collection (crew per position plus the local player/weapons/equipment/cooldown collections); validate covers the per-position validation reads (card visibility, seen_slots, has_pos, owner_matches and entry_panel resolution) excluding collection and native acquisition"
        .. "; damage_feedback_verify is inclusive around the real pcall P.verify inside _sync_damage_feedback on every frame reaching it, throttled or not; damage_feedback_idle_clean covers the fresh pre-write root/edge certification of a stable zero-native-alpha frame where all 19 historical setters are skipped, read-only, no construction and no group acquisition; damage_feedback_idle_write covers the historical setter block plus its fresh certification for zero-native-alpha frames that wrote (transition to zero, idle resumes after mismatch, first mounts at zero), also including the failed pre-write certification when one exists, excluding construction and group acquisition; damage_feedback_active covers the same block for positive native alpha; the three write/clean buckets are mutually exclusive and nested under runtime; all damage_feedback buckets are nested under harmony_duplicates for every caller"
        .. "; damage_feedback_exposure times the bounded native ancestor checks before the owned verifier, including refusals and throttled updates"
    if p.mode == "completion" then
        label = label .. "; mode=completion"
    elseif p.mode == "interaction" then
        label = label .. "; mode=interaction; previous HUD tick anchor; open after qualification; handoff includes stock replay"
    elseif p.mode == "assault" then
        label = label .. "; mode=assault; first live HUD tick with an active wave; 20s window includes transitions, not GPU frames"
    elseif p.mode == "kingpin" then
        label = label .. "; mode=kingpin; capture anchored to previous validated update time; excludes pre-trigger and native work"
    end
    local inconclusive = ""
    if ph.runtime.sum == 0 then inconclusive = "; timing inconclusive" end
    local ok_format, message = pcall(string.format,
        "alerts %d %.3f %.3f; assault %d %.3f %.3f; "
        .. "assault_verify %d %.3f %.3f; assault_verify_full %d %.3f %.3f; assault_verify_light %d %.3f %.3f; "
        .. "assault_native %d %.3f %.3f; assault_animation %d %.3f %.3f; "
        .. "player %d %.3f %.3f; "
        .. "player_capture %d %.3f %.3f; player_render %d %.3f %.3f; "
        .. "player_verify %d %.3f %.3f; "
        .. "player_native_acquire %d %.3f %.3f; crew_native_acquire %d %.3f %.3f; crew_native_color %d %.3f %.3f; "
        .. "weapons %d %.3f %.3f; equipment %d %.3f %.3f; "
        .. "equipment_collect %d %.3f %.3f; equipment_snapshot %d %.3f %.3f; "
        .. "equipment_present %d %.3f %.3f; equipment_verify %d %.3f %.3f; "
        .. "equipment_throttled %d %.3f %.3f; "
        .. "crew %d %.3f %.3f; harmony %d %.3f %.3f; objectives_anim %d %.3f %.3f; "
        .. "objectives_anim_idle %d %.3f %.3f; objectives_anim_active %d %.3f %.3f; "
        .. "objectives_callback %d %.3f %.3f; "
        .. "recovery %d %.3f %.3f; runtime %d %.3f %.3f; "
        .. "mission_feed %d %.3f %.3f; mission_sync %d %.3f %.3f; "
        .. "mission_title_sync %d %.3f %.3f; "
        .. "mission_layout %d %.3f %.3f; mission_verify %d %.3f %.3f; "
        .. "mission_labels_verify %d %.3f %.3f; "
        .. "damage_feedback_exposure %d %.3f %.3f; "
        .. "damage_feedback_verify %d %.3f %.3f; "
        .. "damage_feedback_idle_clean %d %.3f %.3f; "
        .. "damage_feedback_idle_write %d %.3f %.3f; "
        .. "damage_feedback_active %d %.3f %.3f; "
        .. "perk_native_write %d %.3f %.3f; perk_native_sync %d %.3f %.3f; "
        .. "perk_native_txn %d %.3f %.3f; perk_owned_verify %d %.3f %.3f; perk_owned_apply %d %.3f %.3f; "
        .. "harmony_delayed_sync %d %.3f %.3f; harmony_priority %d %.3f %.3f; "
        .. "harmony_delayed_post %d %.3f %.3f; reserve %d %.3f %.3f; "
        .. "copr %d %.3f %.3f; hacker_active %d %.3f %.3f; "
        .. "kingpin_active %d %.3f %.3f; "
        .. "kingpin_event_prepare %d %.3f %.3f; kingpin_event_chain %d %.3f %.3f; "
        .. "kingpin_event_priority %d %.3f %.3f; kingpin_event_post %d %.3f %.3f; "
        .. "kingpin_event_final %d %.3f %.3f; kingpin_event_terminal %d %.3f %.3f; "
        .. "kingpin_publication_total %d %.3f %.3f; "
        .. "kingpin_publication_capture %d %.3f %.3f; kingpin_throttle_full %d %.3f %.3f; "
        .. "kingpin_prepare_attempt %d; kingpin_prepare_fast %d; kingpin_prepare_full %d; "
        .. "kingpin_reject_dirty %d; kingpin_reject_cache %d; kingpin_reject_activation %d; "
        .. "kingpin_reject_snapshot %d; kingpin_reject_layout %d; kingpin_reject_identity %d; "
        .. "kingpin_reject_cooldown %d; kingpin_reject_verify %d; kingpin_reject_render %d; "
        .. "kingpin_reject_source %d; kingpin_reject_exception %d; kingpin_reject_postverify %d; "
        .. "kingpin_reject_other %d; "
        .. "harmony_duplicates %d %.3f %.3f; "
        .. "harmony_duplicates_sig %d %.3f %.3f; "
        .. "harmony_duplicates_collect %d %.3f %.3f; "
        .. "harmony_duplicates_validate %d %.3f %.3f; "
        .. "crew_deck_present %d %.3f %.3f; crew_deck_throttled %d %.3f %.3f; crew_deck_event %d %.3f %.3f; "
        .. "crew_deck_collect_present %d %.3f %.3f; crew_deck_collect_throttled %d %.3f %.3f; crew_deck_collect_event %d %.3f %.3f; "
        .. "combat_draw %d %.3f %.3f; "
        .. "gaps >16.7ms %d >33.3ms %d >50ms %d max_ms %.3f; %s%s",
        ph.alerts.count, ph.alerts.sum * 1000, ph.alerts.max * 1000,
        ph.assault.count, ph.assault.sum * 1000, ph.assault.max * 1000,
        ph.assault_verify.count, ph.assault_verify.sum * 1000, ph.assault_verify.max * 1000,
        ph.assault_verify_full.count, ph.assault_verify_full.sum * 1000, ph.assault_verify_full.max * 1000,
        ph.assault_verify_light.count, ph.assault_verify_light.sum * 1000, ph.assault_verify_light.max * 1000,
        ph.assault_native.count, ph.assault_native.sum * 1000, ph.assault_native.max * 1000,
        ph.assault_animation.count, ph.assault_animation.sum * 1000, ph.assault_animation.max * 1000,
        ph.player.count, ph.player.sum * 1000, ph.player.max * 1000,
        ph.player_capture.count, ph.player_capture.sum * 1000, ph.player_capture.max * 1000,
        ph.player_render.count, ph.player_render.sum * 1000, ph.player_render.max * 1000,
        ph.player_verify.count, ph.player_verify.sum * 1000, ph.player_verify.max * 1000,
        ph.player_native_acquire.count, ph.player_native_acquire.sum * 1000, ph.player_native_acquire.max * 1000,
        ph.crew_native_acquire.count, ph.crew_native_acquire.sum * 1000, ph.crew_native_acquire.max * 1000,
        ph.crew_native_color.count, ph.crew_native_color.sum * 1000, ph.crew_native_color.max * 1000,
        ph.weapons.count, ph.weapons.sum * 1000, ph.weapons.max * 1000,
        ph.equipment.count, ph.equipment.sum * 1000, ph.equipment.max * 1000,
        ph.equipment_collect.count, ph.equipment_collect.sum * 1000, ph.equipment_collect.max * 1000,
        ph.equipment_snapshot.count, ph.equipment_snapshot.sum * 1000, ph.equipment_snapshot.max * 1000,
        ph.equipment_present.count, ph.equipment_present.sum * 1000, ph.equipment_present.max * 1000,
        ph.equipment_verify.count, ph.equipment_verify.sum * 1000, ph.equipment_verify.max * 1000,
        ph.equipment_throttled.count, ph.equipment_throttled.sum * 1000, ph.equipment_throttled.max * 1000,
        ph.crew.count, ph.crew.sum * 1000, ph.crew.max * 1000,
        ph.harmony.count, ph.harmony.sum * 1000, ph.harmony.max * 1000,
        ph.objectives_anim.count, ph.objectives_anim.sum * 1000, ph.objectives_anim.max * 1000,
        ph.objectives_anim_idle.count, ph.objectives_anim_idle.sum * 1000, ph.objectives_anim_idle.max * 1000,
        ph.objectives_anim_active.count, ph.objectives_anim_active.sum * 1000, ph.objectives_anim_active.max * 1000,
        ph.objectives_callback.count, ph.objectives_callback.sum * 1000, ph.objectives_callback.max * 1000,
        ph.recovery.count, ph.recovery.sum * 1000, ph.recovery.max * 1000,
        ph.runtime.count, ph.runtime.sum * 1000, ph.runtime.max * 1000,
        ph.mission_feed.count, ph.mission_feed.sum * 1000, ph.mission_feed.max * 1000,
        ph.mission_sync.count, ph.mission_sync.sum * 1000, ph.mission_sync.max * 1000,
        ph.mission_title_sync.count, ph.mission_title_sync.sum * 1000, ph.mission_title_sync.max * 1000,
        ph.mission_layout.count, ph.mission_layout.sum * 1000, ph.mission_layout.max * 1000,
        ph.mission_verify.count, ph.mission_verify.sum * 1000, ph.mission_verify.max * 1000,
        ph.mission_labels_verify.count, ph.mission_labels_verify.sum * 1000, ph.mission_labels_verify.max * 1000,
        ph.damage_feedback_exposure.count, ph.damage_feedback_exposure.sum * 1000, ph.damage_feedback_exposure.max * 1000,
        ph.damage_feedback_verify.count, ph.damage_feedback_verify.sum * 1000, ph.damage_feedback_verify.max * 1000,
        ph.damage_feedback_idle_clean.count, ph.damage_feedback_idle_clean.sum * 1000, ph.damage_feedback_idle_clean.max * 1000,
        ph.damage_feedback_idle_write.count, ph.damage_feedback_idle_write.sum * 1000, ph.damage_feedback_idle_write.max * 1000,
        ph.damage_feedback_active.count, ph.damage_feedback_active.sum * 1000, ph.damage_feedback_active.max * 1000,
        ph.perk_native_write.count, ph.perk_native_write.sum * 1000, ph.perk_native_write.max * 1000,
        ph.perk_native_sync.count, ph.perk_native_sync.sum * 1000, ph.perk_native_sync.max * 1000,
        ph.perk_native_txn.count, ph.perk_native_txn.sum * 1000, ph.perk_native_txn.max * 1000,
        ph.perk_owned_verify.count, ph.perk_owned_verify.sum * 1000, ph.perk_owned_verify.max * 1000,
        ph.perk_owned_apply.count, ph.perk_owned_apply.sum * 1000, ph.perk_owned_apply.max * 1000,
        ph.harmony_delayed_sync.count, ph.harmony_delayed_sync.sum * 1000, ph.harmony_delayed_sync.max * 1000,
        ph.harmony_priority.count, ph.harmony_priority.sum * 1000, ph.harmony_priority.max * 1000,
        ph.harmony_delayed_post.count, ph.harmony_delayed_post.sum * 1000, ph.harmony_delayed_post.max * 1000,
        ph.reserve.count, ph.reserve.sum * 1000, ph.reserve.max * 1000,
        ph.copr.count, ph.copr.sum * 1000, ph.copr.max * 1000,
        ph.hacker_active.count, ph.hacker_active.sum * 1000, ph.hacker_active.max * 1000,
        ph.kingpin_active.count, ph.kingpin_active.sum * 1000, ph.kingpin_active.max * 1000,
        ph.kingpin_event_prepare.count, ph.kingpin_event_prepare.sum * 1000, ph.kingpin_event_prepare.max * 1000,
        ph.kingpin_event_chain.count, ph.kingpin_event_chain.sum * 1000, ph.kingpin_event_chain.max * 1000,
        ph.kingpin_event_priority.count, ph.kingpin_event_priority.sum * 1000, ph.kingpin_event_priority.max * 1000,
        ph.kingpin_event_post.count, ph.kingpin_event_post.sum * 1000, ph.kingpin_event_post.max * 1000,
        ph.kingpin_event_final.count, ph.kingpin_event_final.sum * 1000, ph.kingpin_event_final.max * 1000,
        ph.kingpin_event_terminal.count, ph.kingpin_event_terminal.sum * 1000, ph.kingpin_event_terminal.max * 1000,
        ph.kingpin_publication_total.count, ph.kingpin_publication_total.sum * 1000, ph.kingpin_publication_total.max * 1000,
        ph.kingpin_publication_capture.count, ph.kingpin_publication_capture.sum * 1000, ph.kingpin_publication_capture.max * 1000,
        ph.kingpin_throttle_full.count, ph.kingpin_throttle_full.sum * 1000, ph.kingpin_throttle_full.max * 1000,
        ph.kingpin_prepare_attempt.count,
        ph.kingpin_prepare_fast.count,
        ph.kingpin_prepare_full.count,
        ph.kingpin_reject_dirty.count,
        ph.kingpin_reject_cache.count,
        ph.kingpin_reject_activation.count,
        ph.kingpin_reject_snapshot.count,
        ph.kingpin_reject_layout.count,
        ph.kingpin_reject_identity.count,
        ph.kingpin_reject_cooldown.count,
        ph.kingpin_reject_verify.count,
        ph.kingpin_reject_render.count,
        ph.kingpin_reject_source.count,
        ph.kingpin_reject_exception.count,
        ph.kingpin_reject_postverify.count,
        ph.kingpin_reject_other.count,
        ph.harmony_duplicates.count, ph.harmony_duplicates.sum * 1000, ph.harmony_duplicates.max * 1000,
        ph.harmony_duplicates_sig.count, ph.harmony_duplicates_sig.sum * 1000, ph.harmony_duplicates_sig.max * 1000,
        ph.harmony_duplicates_collect.count, ph.harmony_duplicates_collect.sum * 1000, ph.harmony_duplicates_collect.max * 1000,
        ph.harmony_duplicates_validate.count, ph.harmony_duplicates_validate.sum * 1000, ph.harmony_duplicates_validate.max * 1000,
        ph.crew_deck_present.count, ph.crew_deck_present.sum * 1000, ph.crew_deck_present.max * 1000,
        ph.crew_deck_throttled.count, ph.crew_deck_throttled.sum * 1000, ph.crew_deck_throttled.max * 1000,
        ph.crew_deck_event.count, ph.crew_deck_event.sum * 1000, ph.crew_deck_event.max * 1000,
        ph.crew_deck_collect_present.count, ph.crew_deck_collect_present.sum * 1000, ph.crew_deck_collect_present.max * 1000,
        ph.crew_deck_collect_throttled.count, ph.crew_deck_collect_throttled.sum * 1000, ph.crew_deck_collect_throttled.max * 1000,
        ph.crew_deck_collect_event.count, ph.crew_deck_collect_event.sum * 1000, ph.crew_deck_collect_event.max * 1000,
        ph.combat_draw.count, ph.combat_draw.sum * 1000, ph.combat_draw.max * 1000,
        p.gap_16, p.gap_33, p.gap_50, p.gap_max,
        label, inconclusive)
    if ok_format then
        -- Keep additional counters outside the large format call (LuaJIT register limit).
        for _, name in ipairs({"assault_wave", "assault_vip", "assault_variant_transition", "assault_variant_throttled",
            "assault_idle", "alerts_pnr_sync", "alerts_verify_pnr", "alerts_casing_sync", "alerts_casing_tick", "alerts_verify_casing",
            "perk_event", "perk_present", "perk_throttled", "perk_timer",
            "local_debt_write", "local_base_write", "weapon_leaves_present", "weapon_leaves_throttled", "weapon_mode_hook",
            "backdrop_present", "backdrop_throttled", "backdrop_event", "backdrop_rebuild", "backdrop_dds", "backdrop_reuse",
            "gauge_dds", "gauge_rects", "vitals_layout", "crew_skin_layout", "crew_inline_layout", "crew_edge_build", "gear_dds", "gear_mesh", "counter_layout",
            "deployable_zero_present", "deployable_zero_throttled", "deployable_color",
            "carry_local_event", "carry_peer_event", "carry_local_layout", "carry_pickup_open", "carry_pickup_land",
            "interaction_open", "interaction_validity", "interaction_width", "interaction_release", "interaction_handoff",
            "notice_build", "notice_frame", "notice_release",
            "mission_pickup_layout", "mission_pickup_event", "crew_vital_owner", "crew_pickup_event", "crew_pickup_layout",
            "crew_progress_event", "crew_progress_check", "crew_roster", "crew_snapshot",
            "team_tab_kill_event",
            "crew_progress_arrival", "crew_progress_native", "crew_progress_handoff",
            "crew_buff_clearance", "crew_recharge_event", "crew_state_read", "crew_clock_flash",
            "crew_transient_present", "crew_transient_throttled", "crew_transient_release",
            "combat_buff_layout", "buff_cells",
            "suspicion_banner_layout", "challenge_popup_event", "challenge_popup_layout",
            "subtitle_event", "subtitle_layout", "subtitle_place", "team_tab_open", "team_tab_close",
            "team_tab_event", "team_tab_refresh", "team_tab_throttled", "team_tab_roster", "team_tab_loot", "team_tab_xp",
            "team_tab_profile", "team_tab_context", "team_tab_estimate", "team_tab_estimate_hit", "team_tab_bot_read", "team_tab_payout", "team_tab_payout_hit",
            "buff_damage_plain", "buff_damage_assembly", "buff_damage_fallback",
            "team_tab_grid_build", "team_tab_grid_hit",
            "team_tab_footer", "team_tab_columns", "team_tab_weapon_render", "team_tab_armor_read", "team_tab_armor_render"}) do
            local phase = ph[name]
            message = message .. string.format("; %s %d %.3f %.3f", name, phase.count, phase.sum * 1000, phase.max * 1000)
        end
        local c, v = ph.crew_card_present, ph.crew_card_verify
        message = message .. string.format("; crew_card_present %d %.3f %.3f; crew_card_verify %d %.3f %.3f",
            c.count, c.sum * 1000, c.max * 1000, v.count, v.sum * 1000, v.max * 1000)
        local u, n = ph.buff_provider_update, ph.buff_notify
        message = message .. string.format("; buff_provider_update %d %.3f %.3f; buff_notify %d %.3f %.3f (all publications; may nest in update)",
            u.count, u.sum * 1000, u.max * 1000, n.count, n.sum * 1000, n.max * 1000)
        local peak = p.peak
        if peak then
            for _, name in ipairs(detail_phases) do
                local phase = ph[name]
                message = message .. string.format("; %s %d %.3f %.3f", name, phase.count, phase.sum * 1000, phase.max * 1000)
            end
        end
        if peak and peak.time then
            message = message .. string.format(
                "; peak_update_ms=%.3f peak_index=%d peak_player_full=%s peak_crew_full=%s peak_equipment_full=%s peak_vm_delta_kib=%s (same update, nested ms)",
                peak.time * 1000, peak.index, tostring(peak.player_full), tostring(peak.crew_full),
                tostring(peak.equipment_full), peak.heap_delta and string.format("%.2f", peak.heap_delta) or "?")
            for i = 1, #peak_phases do
                local name = peak_phases[i]
                message = message .. string.format(" peak_%s=%.3f", name, ph[name].at_peak * 1000)
            end
        end
        if p.world_layers then message = message .. p.world_layers end
        -- SuperBLT truncates long records. Split once at capture end, keeping
        -- phase tuples intact and reserving room for the prefix and numbering.
        local parts, first = {}, 1
        while #message - first + 1 > 1550 do
            local window = message:sub(first, first + 1549)
            local cut
            for j = #window, 1000, -1 do
                if window:byte(j) == 32 then
                    cut = cut or j
                    if window:byte(j - 1) == 59 then cut = j; break end
                end
            end
            parts[#parts + 1] = window:sub(1, cut and cut - 1 or 1550)
            first = first + (cut or 1550)
        end
        parts[#parts + 1] = message:sub(first)
        for i, body in ipairs(parts) do
            if not pcall(log, string.format("[KyoHUD][ResidualProbe] %d/%d %s", i, #parts, body)) then break end
        end
    end
    self:_kingpin_interval_report("finish")
    self:_frame_qpc_flush()
end

-- Idle monitoring uses game time only: no clock, heap, actor or panel reads.
-- At most 24 ten-second samples, spaced by at least 30 seconds of rest.
local function watch_tick(rt, p, t)
    local w = p.watch
    if not w or not w.stop then return end
    if not finite(t) or t < p.last_t or t >= w.deadline or kyohud.settings.enable_hud_foundation ~= true then
        p.watch = nil
        return
    end
    local gap, idle = t - p.last_t, t - w.stop
    p.last_t = t
    if idle < 30 or (idle < 120 and gap <= 0.0333) then return end
    if not rt:_residual_player_alive() then p.watch = nil; return end
    w.trigger = idle >= 120 and "periodic" or "gap"
    w.gap, w.windows = gap * 1000, w.windows + 1
    p.gap_16, p.gap_33, p.gap_50, p.gap_max = 0, 0, 0, 0
    for _, part in pairs(p.phases) do
        part.count, part.sum, part.max = 0, 0, 0
        part.before_update, part.at_peak = nil, nil
    end
    p.peak = {}
    p.capture_start, p.active, p.done = t, true, false
end

function RT:_residual_tick(t)
    local p = self._residual_probe
    if not p then return end
    -- An incomplete publication pair (including one unwound by a native error)
    -- must never be validated across a later tick.
    p.kingpin_publication_depth = 0
    p.kingpin_publication_pending = false
    p.kingpin_publication_invalid = false
    p.kingpin_publication_start = nil
    p.kingpin_publication_manager = nil
    if p.done then
        if p.watch then watch_tick(self, p, t) end
        return
    end

    if not p.active and kyohud.settings.enable_hud_foundation ~= true then
        p.warm_start = nil
        p.last_t = nil
        return
    end

    if type(t) ~= "number" or not finite(t) then
        if p.active then
            self:_residual_abort("invalid_t")
        else
            p.warm_start = nil
            p.last_t = nil
        end
        return
    end

    local live = self:_residual_player_alive()

    if p.active then
        if not live or (p.last_t ~= nil and t < p.last_t) then
            self:_residual_abort(not live and "player_lost" or "backward_t")
            return
        end
        if p.last_t ~= nil then
            local gap_ms = (t - p.last_t) * 1000
            if finite(gap_ms) and gap_ms >= 0 then
                if gap_ms > 16.7 then p.gap_16 = p.gap_16 + 1 end
                if gap_ms > 33.3 then p.gap_33 = p.gap_33 + 1 end
                if gap_ms > 50 then p.gap_50 = p.gap_50 + 1 end
                if gap_ms > p.gap_max then p.gap_max = gap_ms end
            end
        end
        self:_kingpin_interval_sample(t)
        p.last_t = t
        local duration = p.watch and p.watch.trigger and 10 or 20
        if p.capture_start ~= nil and (t - p.capture_start) >= duration then
            self:_residual_finish()
        end
        return
    end

    if not live then
        p.warm_start = nil
        p.last_t = nil
        return
    end
    if p.mode == "assault" then
        -- Wait through stealth/preparation without polling the game for a
        -- second wave snapshot. Start before the first eligible HUD update.
        local a = kyohud.hud.assault
        if kyohud.settings.enable_assault == true and self._mounted and not self._disabled
            and not self._freeflight and not is_vr() and self._manager and managers.hud == self._manager
            and a and a._mounted and a._manager == self._manager and a._state and a._state.active == true then
            p.active, p.capture_start, p.last_t = true, t, t
        end
        return
    end
    if p.mode == "interaction" then
        -- Wait for the first qualified local hold, however late in the heist.
        -- The SHOW relay starts capture; no clock reads or target scans here.
        if p.last_t and t < p.last_t then p.last_t = nil else p.last_t = t end
        return
    end
    if p.mode == "kingpin" then
        local mgr = self._manager
        local eligible = live
            and kyohud.settings.enable_hud_foundation == true
            and kyohud.settings.enable_equipment == true
            and self._disabled ~= true
            and self._freeflight ~= true
            and not is_vr()
            and mgr ~= nil
            and self._mounted == true
            and managers ~= nil
            and managers.hud == mgr
        if not eligible then
            p.last_t = nil
            return
        end
        if p.last_t ~= nil and t < p.last_t then
            p.last_t = nil
            return
        end
        p.last_t = t
        return
    end
    if p.mode == "completion" then
        local objectives = kyohud.hud.objectives
        local eligible = live
            and kyohud.settings.enable_objectives == true
            and objectives ~= nil
            and objectives._mounted == true
        if not eligible then
            p.last_t = nil
            return
        end
        if p.last_t ~= nil and t < p.last_t then
            p.last_t = t
            return
        end
        p.last_t = t
        return
    end
    if p.warm_start == nil then
        p.warm_start = t
        p.last_t = t
        return
    end
    if p.last_t ~= nil and t < p.last_t then
        p.warm_start = t
        p.last_t = t
        return
    end
    p.last_t = t
    if (t - p.warm_start) >= 5 then
        p.active = true
        p.capture_start = t
    end
end

function RT:_residual_note_completion()
    local p = self._residual_probe
    if not p or p.done or p.active then return end
    if p.mode ~= "completion" then return end
    local settings = kyohud.settings
    if settings.enable_hud_foundation ~= true then return end
    if settings.enable_objectives ~= true then return end
    local objectives = kyohud.hud.objectives
    if not objectives or objectives._mounted ~= true then return end
    if not self:_residual_player_alive() then return end
    local t = p.last_t
    if type(t) ~= "number" or not finite(t) then return end
    p.active = true
    p.capture_start = t
end

function RT:_kingpin_transition(stage, reason, prov)
    local p = self._residual_probe
    if not p then return end
    if p.mode ~= "kingpin" then return end
    if p.active ~= true then return end
    if p.done then return end
    local trace_count = p.trace_count or 0
    if type(trace_count) ~= "number" or trace_count >= 48 then return end

    local function read_field(obj, key)
        if obj == nil then return nil, false end
        local ok, value = pcall(function() return obj[key] end)
        if not ok then return nil, false end
        return value, true
    end

    local function scalar(value)
        if value == nil then return "unknown" end
        local value_type = type(value)
        if value_type == "boolean" then return value and "true" or "false" end
        if value_type == "number" then
            if not finite(value) then return "unknown" end
            return tostring(value)
        end
        if value_type == "string" then return value end
        return "unknown"
    end

    local function read_visible(obj)
        if obj == nil then return "unknown" end
        local method, ok = read_field(obj, "visible")
        if not ok or type(method) ~= "function" then return "unknown" end
        local called, value = pcall(method, obj)
        if not called then return "unknown" end
        if value == true or value == false then return value end
        return "unknown"
    end

    local function emit(record)
        local count = p.trace_count or 0
        if type(count) ~= "number" or count >= 48 then return false end
        p.trace_count = count + 1
        p.seq = (p.seq or 0) + 1
        pcall(function()
            local message = string.format(
                "[KyoHUD][KingpinTransition] seq=%s stage=%s t=%s anchor=%s app=%s publication=%s p_visible=%s p_verified=%s e_visible=%s native_parent_visible=%s meter_visible=%s icon_visible=%s p_ran=%s e_ran=%s reason=%s",
                scalar(p.seq),
                scalar(record.stage),
                scalar(record.t),
                scalar(record.anchor),
                scalar(record.ap),
                scalar(record.publication),
                scalar(record.p_visible),
                scalar(record.p_verified),
                scalar(record.e_visible),
                scalar(record.native_parent_visible),
                scalar(record.meter_visible),
                scalar(record.icon_visible),
                scalar(record.p_ran),
                scalar(record.e_ran),
                scalar(record.reason)
            )
            log(message)
        end)
        return true
    end

    local P = kyohud.hud.player
    local E = kyohud.hud.equipment
    local p_root
    local p_verified
    local p_ran
    if P ~= nil then
        p_root = read_field(P, "_root")
        p_verified = read_field(P, "_render_verified")
        p_ran = read_field(P, "_update_ran_now")
    end
    local e_root
    local e_ran
    if E ~= nil then
        e_root = read_field(E, "_root")
        e_ran = read_field(E, "_update_ran_now")
    end
    local p_visible = read_visible(p_root)
    local e_visible = read_visible(e_root)

    local binding = self._hacker_active_binding
    local binding_kind
    local leased = false
    if type(binding) == "table" then
        binding_kind = read_field(binding, "source_kind")
        local binding_leased = read_field(binding, "leased")
        leased = binding_kind == "chico_injector_local" and binding_leased == true
        if binding_kind == "chico_injector_local" then
            p._kingpin_native_parent = read_field(binding, "parent")
            local leaves = read_field(binding, "leaves")
            if type(leaves) == "table" then
                p._kingpin_native_meter = read_field(leaves, 1)
                p._kingpin_native_icon = read_field(leaves, 2)
            end
        end
    end
    local native_parent_visible = read_visible(p._kingpin_native_parent)
    local meter_visible = read_visible(p._kingpin_native_meter)
    local icon_visible = read_visible(p._kingpin_native_icon)

    local ap = "unknown"
    do
        local ok, value = pcall(function() return Application:time() end)
        if ok then ap = value end
    end

    local has_prov = type(prov) == "table" or type(prov) == "number"
    local raw_publication_stage = stage == "terminal_enter"
        or stage == "terminal_exit"
        or stage == "publication_rejected"
    local raw_remaining
    local raw_total
    if type(prov) == "table" then
        local remaining_value = read_field(prov, "remaining")
        raw_remaining = remaining_value
        if finite(remaining_value) then p._kingpin_remaining = remaining_value end
        local total_value = read_field(prov, "published_total")
        if not finite(total_value) then
            total_value = read_field(prov, "duration")
        end
        raw_total = total_value
        if finite(total_value) then p._kingpin_total = total_value end
    elseif type(prov) == "number" then
        raw_remaining = prov
        if finite(prov) then p._kingpin_remaining = prov end
    end
    local remaining
    local total
    if raw_publication_stage then
        remaining = raw_remaining
        total = raw_total
    else
        remaining = p._kingpin_remaining
        total = p._kingpin_total
    end
    local publication
    if raw_publication_stage then
        local remaining_text = finite(remaining) and tostring(remaining) or "unknown"
        local total_text = finite(total) and tostring(total) or "unknown"
        publication = remaining_text .. "/" .. total_text
    elseif finite(remaining) and finite(total) then
        publication = tostring(remaining) .. "/" .. tostring(total)
    elseif finite(remaining) then
        publication = tostring(remaining) .. "/unknown"
    elseif type(p._kingpin_publication) == "string" then
        publication = p._kingpin_publication
    else
        publication = "unknown"
    end
    if has_prov then
        if raw_publication_stage then
            if finite(raw_remaining) then p._kingpin_publication = publication end
        elseif finite(remaining) then
            p._kingpin_publication = publication
        end
    end

    local record = {
        stage = stage,
        reason = reason,
        t = p.last_t,
        anchor = "last_validated_update",
        ap = ap,
        publication = publication,
        p_visible = p_visible,
        p_verified = p_verified,
        e_visible = e_visible,
        native_parent_visible = native_parent_visible,
        meter_visible = meter_visible,
        icon_visible = icon_visible,
        p_ran = p_ran,
        e_ran = e_ran,
    }

    if stage == "positive" then
        p._kingpin_pending_positive = record
        return
    end

    if stage == "source_reject" or stage == "release_before" or stage == "terminal_enter"
        or stage == "publication_rejected" then
        local pending = p._kingpin_pending_positive
        if pending ~= nil then
            pending.stage = "last_positive"
            emit(pending)
            p._kingpin_pending_positive = nil
        end
    end

    if stage == "runtime_state" then
        local runtime_state = scalar(p_visible)
            .. "|" .. scalar(p_verified)
            .. "|" .. scalar(e_visible)
            .. "|" .. scalar(native_parent_visible)
            .. "|" .. scalar(meter_visible)
            .. "|" .. scalar(icon_visible)
            .. "|" .. scalar(leased)
        if runtime_state ~= p._kingpin_runtime_state then
            p._kingpin_runtime_state = runtime_state
            emit(record)
        end
    else
        emit(record)
    end
end

function RT:_residual_note_kingpin()
    local p = self._residual_probe
    if not p or p.done or p.active then return end
    if p.mode ~= "kingpin" then return end
    local settings = kyohud.settings
    if settings.enable_hud_foundation ~= true then return end
    if settings.enable_equipment ~= true then return end
    if self._disabled == true or self._freeflight == true then return end
    if is_vr() then return end
    local mgr = self._manager
    if not mgr or self._mounted ~= true or not managers or managers.hud ~= mgr then return end
    if not self:_residual_player_alive() then return end
    local E = kyohud.hud.equipment
    if type(E) ~= "table" or type(E.get_kingpin_activity_source) ~= "function" then return end
    local ok_source, source = pcall(E.get_kingpin_activity_source, E)
    if not ok_source or type(source) ~= "table" then return end
    if source.kind ~= "chico_injector_local" or source.active ~= true then return end
    local t = p.last_t
    if type(t) ~= "number" or not finite(t) then return end
    p.active = true
    p.capture_start = t
end

local function player_hud_script(manager)
    return manager:script(PlayerBase.PLAYER_INFO_HUD_PD2)
end

local function get_parent_panel(manager)
    if not manager then return nil end
    local ok, access = pcall(player_hud_script, manager)
    if not ok or type(access) ~= "table" then return nil end
    local p = access.panel
    if p == nil then return nil end
    if not panel_alive(p) then return nil end
    return p
end

local function create_root(parent)
    if not parent then return nil end
    local status, root = safe_call(parent, "panel", {name = ROOT_NAME})
    if status ~= CALL_OK or root == nil then return nil end
    return root
end

local function apply_visibility()
    local root = RT._root_panel
    if root == nil then return end
    if not panel_alive(root) then return end
    local should_show = (not RT._disabled) and (not RT._freeflight)
    local status, _ = safe_call(root, "set_visible", should_show)
    if status ~= CALL_OK then
        RT._needs_refresh = true
    end
end

function RT:_try_remove_root()
    local root = self._root_panel
    if not root then return true end
    if not panel_alive(root) then
        self._root_panel = nil
        return true
    end
    local parent = self._parent_panel
    if not parent or not panel_alive(parent) then return false end
    local status, result = safe_call(parent, "remove", root)
    if status ~= CALL_OK then return false end
    if result == false then return false end
    self._root_panel = nil
    return true
end

function RT:mount(manager)
    if kyohud.settings.enable_hud_foundation ~= true then return end
    if is_vr() then return end
    local mgr = manager or self._manager
    if not mgr then return end
    self._manager = mgr

    local parent = get_parent_panel(mgr)
    if not parent then return end

    if self._mounted and self._root_panel and panel_alive(self._root_panel) and self._parent_panel == parent then
        return
    end

    if self._root_panel and not panel_alive(self._root_panel) then
        self._root_panel = nil
    end

    local child_status, existing = safe_call(parent, "child", ROOT_NAME)
    if child_status ~= CALL_OK then
        return
    end
    if existing ~= nil and panel_alive(existing) then
        if self._root_panel ~= nil and existing == self._root_panel then
            self._parent_panel = parent
            self._mounted = true
            self:_do_refresh()
            self:_coordinate_mission("mount")
            self:_coordinate_objectives("mount")
            self:_coordinate_alerts("mount")
            self:_coordinate_assault("mount")
            self:_coordinate_player("mount")
            self:_coordinate_weapons("mount")
            self:_coordinate_equipment("mount")
            self:_coordinate_crew("mount")
            self:_sync_local_backdrop()
            return
        end
        return
    end

    if self._root_panel then
        if self._parent_panel ~= parent then
            local removed = self:_try_remove_root()
            if not removed then
                return
            end
        end
    end

    local root = create_root(parent)
    if not root then return end
    self._root_panel = root
    self._parent_panel = parent
    self._mounted = true
    self._generation = self._generation + 1
    if type(mgr.disabled) == "function" then
        local dok, dval = pcall(mgr.disabled, mgr)
        if dok then self._disabled = (dval == true) end
    end
    self:_do_refresh()
    self:_coordinate_mission("mount")
    self:_coordinate_objectives("mount")
    self:_coordinate_alerts("mount")
    self:_coordinate_assault("mount")
    self:_coordinate_player("mount")
    self:_coordinate_weapons("mount")
    self:_coordinate_equipment("mount")
    self:_coordinate_crew("mount")
    self:_sync_local_backdrop()
end

function RT:_coordinate_crew(method_name, ...)
    local crew = kyohud.hud.crew
    if crew and type(crew[method_name]) == "function" and self._manager then
        return crew[method_name](crew, self._manager, ...)
    end
end

-- Presentation-only handshake: vacate the native objective reservation before
-- any leaf is restored. No polling, source collection or new hook is involved.
function RT:set_objectives_covered(covered)
    covered = covered == true
    if self._objectives_covered == covered then return end
    self._objectives_covered = covered
    local mission = kyohud.hud.mission
    if mission and mission._mounted and panel_alive(mission._root_panel) then
        -- The anchor no longer moves with coverage. Keep the owned root in
        -- place; failure hides its leaves and restores the native timer.
        local retry = covered and mission._render_failed
        if retry then
            if not managers or self._manager ~= managers.hud or mission._manager ~= self._manager
                or kyohud.settings.enable_mission ~= true or kyohud.settings.enable_hud_foundation ~= true then return end
            mission._render_failed = false
        end
        mission:_update_layout()
        mission:_ensure_primitives()
        mission:_sync_primitives()
        if mission:_verify_render(not covered) then
            if retry and mission._timer_known and mission:_is_timer_enabled() then
                -- The opener may have replaced the timer after the pre-hook released it.
                local ok, text = pcall(function() return mission._manager._hud_heist_timer._timer_text:text() end)
                if not ok or text ~= mission._timer_text or not mission:_try_acquire_native() then
                    mission:_handle_render_failure()
                    return
                end
            end
            safe_call(mission._root_panel, "set_visible", true)
        else
            mission:_handle_render_failure()
        end
    end
end

function RT:_coordinate_mission(method_name, ...)
    local mission = kyohud.hud.mission
    if mission and type(mission[method_name]) == "function" and self._manager then
        mission[method_name](mission, self._manager, ...)
    end
end

function RT:_coordinate_objectives(method_name, ...)
    local objectives = kyohud.hud.objectives
    if objectives and type(objectives[method_name]) == "function" and self._manager then
        objectives[method_name](objectives, self._manager, ...)
    end
end

function RT:_coordinate_alerts(method_name, ...)
    local alerts = kyohud.hud.alerts
    if alerts and type(alerts[method_name]) == "function" and self._manager then
        alerts[method_name](alerts, self._manager, ...)
    end
end

function RT:_coordinate_assault(method_name, ...)
    local assault = kyohud.hud.assault
    if assault and type(assault[method_name]) == "function" and self._manager then
        assault[method_name](assault, self._manager, ...)
    end
end

function RT:_coordinate_player(method_name, ...)
    local player = kyohud.hud.player
    if player and type(player[method_name]) == "function" and self._manager then
        player[method_name](player, self._manager, ...)
    end
end

function RT:_coordinate_weapons(method_name, ...)
    local weapons = kyohud.hud.weapons
    if weapons and type(weapons[method_name]) == "function" and self._manager then
        weapons[method_name](weapons, self._manager, ...)
    end
end

function RT:_coordinate_equipment(method_name, ...)
    local equipment = kyohud.hud.equipment
    if equipment and type(equipment[method_name]) == "function" and self._manager then
        equipment[method_name](equipment, self._manager, ...)
    end
end

function RT:_do_refresh()
    if not self._root_panel then return end
    if not panel_alive(self._root_panel) then return end
    local parent = self._parent_panel
    if not parent then return end
    local failed = false
    local w_status, w = safe_call(parent, "w")
    local h_status, h = safe_call(parent, "h")
    if w_status ~= CALL_OK or h_status ~= CALL_OK then
        failed = true
    end
    if w and h then
        local shape_status, _ = safe_call(self._root_panel, "set_shape", 0, 0, w, h)
        if shape_status ~= CALL_OK then
            failed = true
        end
    end
    local layout = kyohud.hud.layout
    if layout and type(layout.resolve) == "function" then
        local scale = kyohud.settings.hud_scale or 1
        self._layout = layout.resolve(w or 0, h or 0, scale)
    end
    local should_show = (not self._disabled) and (not self._freeflight)
    local vis_status, _ = safe_call(self._root_panel, "set_visible", should_show)
    if vis_status ~= CALL_OK then
        failed = true
    end
    self._needs_refresh = failed or nil
end

function RT:unmount()
    self._local_radial_conflict = nil
    self:_release_delayed_replacement(true)
    self:_release_reserve_replacement(true)
    self:_release_copr_replacement(true)
    self:_release_h5()
    self:_coordinate_crew("unmount")
    self:_coordinate_mission("unmount")
    self:_coordinate_objectives("unmount")
    self:_coordinate_alerts("unmount")
    self:_coordinate_assault("unmount")
    self:_coordinate_player("unmount")
    self:_coordinate_weapons("unmount")
    self:_coordinate_equipment("unmount")
    self:_clear_local_backdrop()
    if not self._mounted and not self._root_panel then return true end
    if self._root_panel then
        local removed = self:_try_remove_root()
        if not removed then
            self._mounted = false
            return false
        end
    end
    self._parent_panel = nil
    self._mounted = false
    self._layout = nil
    return true
end

function RT:rebuild(manager)
    self:_release_delayed_replacement(true)
    self:_release_reserve_replacement(true)
    self:_release_copr_replacement(true)
    self:_release_h5()
    self:_coordinate_crew("unmount", true)
    self:_coordinate_mission("unmount")
    self:_coordinate_objectives("unmount")
    self:_coordinate_alerts("unmount")
    self:_coordinate_assault("unmount")
    self:_coordinate_player("unmount", true) -- graphical rebuild, not a handoff to vanilla
    self:_coordinate_weapons("unmount")
    self:_coordinate_equipment("unmount")
    self:_clear_local_backdrop()
    if self._root_panel then
        local removed = self:_try_remove_root()
        if not removed then
            self:_coordinate_mission("mount", manager)
            self:_coordinate_objectives("mount", manager)
            self:_coordinate_alerts("mount", manager)
            self:_coordinate_assault("mount", manager)
            self:_coordinate_player("mount", manager)
            self:_coordinate_weapons("mount", manager)
            self:_coordinate_equipment("mount", manager)
            self:_coordinate_crew("mount")
            self:_sync_local_backdrop()
            return
        end
    end
    self._mounted = false
    self:mount(manager)
    self:_coordinate_mission("rebuild", manager)
    self:_coordinate_objectives("rebuild", manager)
    self:_coordinate_alerts("rebuild", manager)
    self:_coordinate_assault("rebuild", manager)
    self:_coordinate_player("rebuild", manager)
    self:_coordinate_weapons("rebuild", manager)
    self:_coordinate_equipment("rebuild", manager)
    self:_coordinate_crew("rebuild")
    self:_sync_local_backdrop()
end

function RT:refresh_settings(manager)
    local interaction = kyohud.hud.interaction
    if interaction then interaction:refresh_settings(manager) end
    if kyohud.settings.enable_hud_foundation == true then
        if not self._mounted or not self._root_panel or not panel_alive(self._root_panel) then
            self:mount(manager)
            return
        end
        self:_do_refresh()
        self:_coordinate_mission("refresh_settings")
        self:_coordinate_objectives("refresh_settings")
        self:_coordinate_alerts("refresh_settings")
        self:_coordinate_assault("refresh_settings")
        self:_coordinate_player("refresh_settings")
        self:_coordinate_weapons("refresh_settings")
        self:_coordinate_equipment("refresh_settings")
        self:_coordinate_crew("refresh_settings")
        self:_sync_local_backdrop()
    else
        if self._mounted or self._root_panel then
            self:unmount()
        end
    end
end

function RT:on_heist_start(manager)
    local mgr = manager or self._manager
    if not mgr then return end
    self._manager = mgr
    if self._mounted_manager_id == mgr then return end
    self._heist_generation = self._heist_generation + 1
    self._mounted_manager_id = mgr
    self:_coordinate_player("on_heist_start")
    self:_coordinate_weapons("on_heist_start")
    self:_coordinate_equipment("on_heist_start")
    self:_coordinate_crew("on_heist_start")
end

function RT:destroy(manager)
    if manager and self._manager and manager ~= self._manager then
        return
    end
    if self._timeline then self._timeline:finish(self, "destroy") end
    if kyohud.hud.interaction then kyohud.hud.interaction:destroy() end
    if kyohud.hud.notifications then kyohud.hud.notifications:destroy() end
    self:_coordinate_mission("destroy", manager)
    self:_coordinate_objectives("destroy", manager)
    self:_coordinate_alerts("destroy", manager)
    self:_coordinate_assault("destroy", manager)
    self:_coordinate_player("destroy", manager)
    self:_coordinate_weapons("destroy", manager)
    self:_coordinate_equipment("destroy", manager)
    self:_coordinate_crew("destroy")
    self:unmount()
    self._mounted_manager_id = nil
end

function RT:update(manager, t, dt)
    local probe = self._residual_probe
    if probe then
        self:_residual_tick(t)
        if probe.active == true and probe.done ~= true and probe.mode == nil then
            if probe.peak then
                for i = 1, #peak_phases do
                    local part = probe.phases[peak_phases[i]]
                    part.before_update = part.sum
                end
                probe.peak.heap = probe_heap()
                probe.peak.started = true
            end
            self:_frame_qpc_row_begin(t)
        end
    end
    local timer = self._timeline and self._timeline:tick(self, t) or self
    local runtime_start
    if probe or timer ~= self then runtime_start = timer:_residual_stamp() end
    -- quality split approved 2026-11-10: a module whose update does not run on
    -- this frame must never retain the previous frame's ran/verified state.
    local P = kyohud.hud.player
    local W = kyohud.hud.weapons
    local E = kyohud.hud.equipment
    local C = kyohud.hud.crew
    if P then P._update_ran_now = false; P._verify_ok_now = false end
    if W then W._update_ran_now = false; W._verify_ok_now = false end
    if E then E._update_ran_now = false; E._verify_ok_now = false; E._kingpin_source_cache = nil end
    if C then C._update_ran_now = false; C._verify_ok_now = false end
    if not t then
        timer:_residual_record("runtime", runtime_start)
        return
    end

    if kyohud.settings.enable_hud_foundation == true then
        local phase_start = timer:_residual_stamp()
        self:_coordinate_alerts("update", t, dt)
        timer:_residual_record("alerts", phase_start)
        phase_start = timer:_residual_stamp()
        self:_coordinate_assault("update", t, dt)
        timer:_residual_record("assault", phase_start)
        -- Inclusive classifications of the existing bounded update, not
        -- additive timers. Only scalar history; no retained engine handles.
        if phase_start and probe then
            local assault = kyohud.hud.assault
            local wave = assault and assault._wave
            local vip = assault and assault._vip ~= nil or false
            local number = wave and wave.number
            local percent = vip and assault._vip.percent or nil
            local active = assault and assault._state and assault._state.active
            local shown = assault and assault._native_acquired
            if wave then timer:_residual_record("assault_wave", phase_start) end
            if vip then timer:_residual_record("assault_vip", phase_start) end
            if wave or vip or probe.wave_number or probe.vip then
                if probe.wave_number ~= number or probe.vip ~= vip or probe.wave_active ~= active
                    or probe.variant_shown ~= shown or probe.vip_percent ~= percent then
                    timer:_residual_record("assault_variant_transition", phase_start)
                elseif assault and assault._last_counter_time ~= t then
                    timer:_residual_record("assault_variant_throttled", phase_start)
                end
            end
            probe.vip_percent = percent
            probe.wave_number, probe.vip, probe.wave_active, probe.variant_shown = number, vip, active, shown
        end
        phase_start = timer:_residual_stamp()
        if self._stoic_trace_enabled == true then
            pcall(self._maniac_diag_poll, self, false)
            if self:_maniac_diag_live() then self._maniac_diag_phase = "player_render" end
        end
        self:_coordinate_player("update", t, dt)
        self._maniac_diag_phase = nil
        timer:_residual_record("player", phase_start)
        phase_start = timer:_residual_stamp()
        self:_coordinate_weapons("update", t, dt)
        timer:_residual_record("weapons", phase_start)
        phase_start = timer:_residual_stamp()
        self:_coordinate_equipment("update", t, dt)
        timer:_residual_record("equipment", phase_start)
        phase_start = timer:_residual_stamp()
        local timeline = timer ~= self and timer or nil
        if timeline then timeline.boundary = phase_start end
        local crew_receipt = self:_coordinate_crew("update", t, dt, timeline)
        timer:_residual_record("crew", phase_start)
        phase_start = timer:_residual_stamp()
        if timeline then timeline.boundary = phase_start end
        self:_sync_local_backdrop(t, crew_receipt, timeline)
        if timeline then timeline:split("backdrop") end
        if C and C._progress_routes then C:check_progress(t) end
        pcall(self._kingpin_transition, self, "runtime_state")
        if timeline then
            timeline:split("progress")
            timeline.limited = P and P._mounted and not P._update_ran_now
            timeline.acquired = timeline.generation ~= self._h5_generation
        end
        timer:_residual_record("harmony", phase_start)
    end

    if kyohud.settings.enable_hud_foundation == true and kyohud.settings.enable_objectives == true then
        local objectives = kyohud.hud.objectives
        if objectives and type(objectives.animate) == "function" and objectives._mounted then
            local phase_start = timer:_residual_stamp()
            objectives:animate(t, dt)
            timer:_residual_record("objectives_anim", phase_start)
        end
    end

    local recovery_start = timer:_residual_stamp()
    if self._last_recovery_time ~= nil and t >= self._last_recovery_time and (t - self._last_recovery_time) < RECOVERY_INTERVAL then
        timer:_residual_record("recovery", recovery_start)
        timer:_residual_record("runtime", runtime_start)
        return
    end

    local mgr = manager or self._manager
    self._last_recovery_time = t

    if kyohud.settings.enable_hud_foundation ~= true then
        self:_retry_pending_h5_releases()
        self:unmount()
        timer:_residual_record("recovery", recovery_start)
        timer:_residual_record("runtime", runtime_start)
        return
    end

    self:_retry_pending_h5_releases()

    local detail = recovery_start and probe and probe.mode == nil
    if self._needs_refresh and self._root_panel and panel_alive(self._root_panel) then
        self:_do_refresh()
    else
        if mgr and not self._manager then self._manager = mgr end
        local mount_start = detail and timer:_residual_stamp()
        self:mount(mgr)
        if mount_start then timer:_residual_record("recovery_mount", mount_start) end
    end
    local start = detail and timer:_residual_stamp()
    self:_coordinate_mission("update", t, dt)
    if start then timer:_residual_record("recovery_mission", start) end
    start = detail and timer:_residual_stamp()
    self:_coordinate_objectives("update", t, dt)
    if start then timer:_residual_record("recovery_objectives", start) end
    timer:_residual_record("recovery", recovery_start)
    timer:_residual_record("runtime", runtime_start)
end

-- quality split approved 2026-11-10: throttled frames read the live root
-- instead of running the full verifier. No value is cached across frames.
local function h5_light_root_ok(module)
    if not module then return false end
    local root = module._root
    if not root or not panel_alive(root) then return false end
    local vs, visible = safe_call(root, "visible")
    if vs ~= CALL_OK or visible ~= true then return false end
    local as, alpha = safe_call(root, "alpha")
    if as ~= CALL_OK or not finite(alpha) or alpha <= 0 then return false end
    return true
end

local function certify_local(module, c, slot)
    local ok
    if module._update_ran_now == true then
        ok = module._verify_ok_now == true
    else
        ok = h5_light_root_ok(module)
    end
    c[slot], c[slot + 1], c[slot + 2] = module, module._root, module._manager
    c[slot + 3], c[slot + 4] = module.verify, ok
    return ok
end

local function h5_light_crew_ok(module)
    if not h5_light_root_ok(module) then return false end
    local expected = module._expected_positions
    if type(expected) ~= "table" then return false end
    local cards = module._cards
    if type(cards) ~= "table" then return false end
    for i = 1, 3 do
        if expected[i] then
            local card = cards[i]
            local root = type(card) == "table" and card.root or nil
            return root ~= nil and panel_alive(root)
        end
    end
    return false
end

-- One flat receipt per synchronous pass. Each block contains the module,
-- root, manager, verifier and result as observed at certification time.
local PLAYER_CERT, WEAPONS_CERT, EQUIPMENT_CERT = 1, 6, 11
local function _module_verified(module, c, slot)
    if c and c[slot] == module then
        if c[slot + 1] == module._root and c[slot + 2] == module._manager
            and c[slot + 3] == module.verify then
            return c[slot + 4]
        end
        -- A replaced verifier invalidates the same-pass receipt only.
        local ok, result = pcall(module.verify, module)
        return ok and result == true
    end
    -- quality split approved 2026-11-10: a completed H5 pass without a receipt
    -- for this module fails closed instead of starting a new full verify.
    if c ~= nil then return false end
    local ok, result = pcall(module.verify, module)
    return ok and result == true
end

local function _backdrop_coverage(certifications)
    local settings = kyohud.settings
    if settings.enable_player ~= true then return false end
    if settings.enable_weapons ~= true then return false end
    if settings.enable_equipment ~= true then return false end
    local P = kyohud.hud.player
    local W = kyohud.hud.weapons
    local E = kyohud.hud.equipment
    if not P or not W or not E then return false end
    if not P._mounted or not W._mounted or not E._mounted then return false end
    if not _module_verified(P, certifications, PLAYER_CERT) then return false end
    if not _module_verified(W, certifications, WEAPONS_CERT) then return false end
    if not _module_verified(E, certifications, EQUIPMENT_CERT) then return false end
    local pv, pvis = safe_call(P._root, "visible")
    if pv ~= CALL_OK or pvis ~= true then return false end
    local wv, wvis = safe_call(W._root, "visible")
    if wv ~= CALL_OK or wvis ~= true then return false end
    local ev, evis = safe_call(E._root, "visible")
    if ev ~= CALL_OK or evis ~= true then return false end
    return true
end

local function read_shape(p)
    local shape = p.shape
    if shape ~= nil then
        if type(shape) ~= "function" then return end
        return shape(p)
    end
    return p:x(), p:y(), p:w(), p:h()
end

do
-- Capture the hook's path now: ModPath is not stable during HUD updates.
local asset_root = type(ModPath) == "string" and ModPath ~= "" and ModPath .. "assets/"
local player_surfaces = {
    join = {texture = "guis/textures/kyohud/player_join"},
    cells = {texture = "guis/textures/kyohud/player_cells"},
    skin = {texture = "guis/textures/kyohud/hud_skin"},
}

local function read_player_header(file)
    return file:read(128), file:seek("end")
end

local function valid_player_file(filename)
    -- SuperBLT's XML loader raises on missing files. Keep this trial optional
    -- and accept only the single BGRA8 level emitted by generate_player_join.py.
    local file = io.open(filename, "rb")
    if not file then return false end
    local ok, header, size = pcall(read_player_header, file)
    file:close()
    if not ok or size ~= 128 + 64 * 128 * 4 or not header or #header ~= 128 then return false end
    -- Header size/flags, dimensions, pitch, depth and mip count, then
    -- DDPIXELFORMAT (RGB + alpha, no FourCC, 32 bpp) and channel masks.
    return header:sub(1, 32) == "DDS " .. string.char(124,0,0,0, 15,16,0,0, 128,0,0,0, 64,0,0,0,
            0,1,0,0, 0,0,0,0, 1,0,0,0)
        and header:sub(77, 108) == string.char(32,0,0,0, 65,0,0,0, 0,0,0,0, 32,0,0,0,
            0,0,255,0, 0,255,0,0, 255,0,0,0, 0,0,0,255)
        and header:sub(109) == string.char(0,16,0,0) .. string.rep("\0", 16) -- plain 2D texture
end

local function register_surface(surface)
    local path, kind = Idstring(surface.texture), Idstring("texture")
    if not DB:has(kind, path) then
        local filename = asset_root .. surface.texture .. ".dds"
        if not valid_player_file(filename) then return nil end
        blt.ignoretweak(path, kind)
        BLT.AssetManager:CreateEntry(path, kind, filename)
        if not DB:has(kind, path) then return nil end
    end
    return type(path) == "string" and path or path:key()
end

local function matches_surface(surface, p, crop)
    local name = p:texture_name()
    if name ~= surface.texture and (not name or type(name) == "string" or name:key() ~= surface.key) then return false end
    if p:texture_width() ~= 64 or p:texture_height() ~= 128 then return false end
    -- Native Bitmap binds the crop at creation but has no rectangle getter.
    if crop and type(p.texture_rect) == "function" then
        local x,y,w,h = p:texture_rect()
        return x == crop[1] and y == crop[2] and w == crop[3] and h == crop[4]
    end
    return true
end

local function retire_bitmap(root, name, p)
    if not alive(root) then return false end
    if p and alive(p) then
        if root:child(name) ~= p or p:parent() ~= root then return false end
        root:remove(p)
    end
    return not root:child(name)
end

-- Resolve once per HUD generation, including a failed optional registration.
-- The caller checks live texture identity and dimensions under its verifier.
function RT:_player_dds(id)
    local surface = player_surfaces[id]
    if not surface or not asset_root or not BLT or not BLT.AssetManager or not DB or not blt then return nil end
    if surface.generation ~= self._generation then
        surface.generation, surface.resolved = self._generation, nil
        local ok, key = pcall(register_surface, surface)
        if ok and key then
            surface.resolved = {texture = surface.texture, key = key, matches = matches_surface, retire = retire_bitmap}
        end
    end
    return surface.resolved
end

-- One generation-scoped atlas. Only the owner of the primitives keeps their
-- handles. A failed binding invalidates this generation, never a native leaf.
local Skin = {}
Skin.__index = Skin
local crops = {
    cross = {0,0,32,32}, shield = {32,0,32,32}, notch = {40,114,12,12},
    cut_l = {0,34,20,82}, cut_r = {20,34,20,82},
    round_l = {40,34,12,31}, round_r = {52,34,12,31}, tile = {40,66,24,24},
    dot = {0,116,16,12}, rail = {18,117,20,10}, flat = {55,115,8,11},
    cap_l = {40,92,7,20}, cap_r = {47,92,7,20}, divider = {54,92,10,20},
}

function RT:_new_skin()
    local surface = self:_player_dds("skin")
    if surface then return setmetatable({surface=surface}, Skin) end
end

local function valid_binding(surface, b)
    local p = b.p
    return p and alive(p) and p:parent() == b.root and b.root:child(b.name) == p
        and surface:matches(p, b.crop)
end

function Skin:verify()
    for i = 1, #self do
        if not valid_binding(self.surface, self[i]) then return false end
    end
    return true
end

function Skin:valid()
    local ok, valid = pcall(self.verify, self)
    if ok and valid then return true end
    if player_surfaces.skin.resolved == self.surface then player_surfaces.skin.resolved = nil end
    return false
end

function Skin:bitmap(root, name, key, layer)
    local crop = crops[key]
    local b = {root=root, name=name, crop=crop}
    self[#self+1] = b
    b.p = root:bitmap({name=name, texture=self.surface.texture, texture_rect=crop, layer=layer, visible=false})
    if not valid_binding(self.surface, b) then error("invalid HUD skin") end
    return b.p
end

local parts = {
    {key = "_local_bg_body", name = "kyohud_shared_bg_body", r = 8, g = 9, b = 11, alpha = .86},
    {key = "_local_bg_cut", name = "kyohud_shared_bg_cut", mesh = "left", r = 18, g = 26, b = 34, alpha = .91},
    {key = "_local_bg_gear", name = "kyohud_shared_bg_gear", mesh = "right", r = 6, g = 10, b = 14, alpha = .88},
    {key = "_local_bg_rim", name = "kyohud_shared_bg_rim", mesh = "rim", layer = 1, r = 200, g = 218, b = 230, alpha = .32},
    {key = "_local_bg_timers", name = "kyohud_shared_bg_timers", timers = true, r = 6, g = 10, b = 14, alpha = .88},
}
local join_tint = {r = 255, g = 255, b = 255, alpha = 1}

for _, side in ipairs({"l", "r"}) do
    for _, band in ipairs({"upper", "footer"}) do
        local key = "_local_"..band.."_"..side
        local style = parts[band == "footer" and 1 or (side == "l" and 2 or 3)]
        parts[#parts+1] = {key=key, name="kyohud"..key, cap="round_"..side, upper=band=="upper",
            r=style.r, g=style.g, b=style.b, alpha=style.alpha}
    end
end

function RT:_clear_local_backdrop()
    self._local_caps = nil
    self._local_bg_panel = nil
    self._local_bg_dds = nil
    for _, part in ipairs(parts) do self[part.key] = nil end
    self._local_backdrop_verified = false
    self._local_bg_verts_cache = nil
    self._last_backdrop_sync = nil
end

-- Local coordinates only: moving the panel or extending the timer strip
-- doesn't invalidate the meshes. No trig (Diesel and LuaJIT differ on units).
local function same_mesh(cache, g)
    local old = cache and cache.geometry
    return old and old.w == g.w and old.upper == g.upper and old.axis == g.axis
        and old.slope == g.slope and old.gap == g.gap and old.radius == g.radius and old.stroke == g.stroke
end

local function join_mesh(g)
    local mesh = {geometry = g, left = {}, right = {}, rim = {}}
    local r, h, m = g.radius, g.upper, g.slope
    local length = math.sqrt(1 + m*m)
    local function face(vertices, side, outer)
        local anchor = Vector3(outer, 0, 0)
        local previous, inset
        local function triangle(list, a, b, c)
            if side < 0 then b,c = c,b end
            local n = #list
            list[n+1],list[n+2],list[n+3] = a,b,c
        end
        -- Centres are one radius inside the common sloping line. Interpolate
        -- unit normals to meet both horizontal tangents without a sharp tip.
        local function arc(cy, vertical)
            local cx = g.axis + (h/2-cy)*m - side*(g.gap/2 + r*length)
            for i = 0, 6 do
                local t = vertical < 0 and i/6 or 1-i/6
                local nx = side*t/length
                local ny = nx*m + vertical*(1-t)
                local norm = math.sqrt(nx*nx + ny*ny)
                nx,ny = nx/norm,ny/norm
                local p = Vector3(cx+r*nx, cy+r*ny, 0)
                local q = Vector3(cx+(r-g.stroke)*nx, cy+(r-g.stroke)*ny, 0)
                if previous then
                    triangle(vertices, anchor, previous, p)
                    triangle(mesh.rim, previous, p, q)
                    triangle(mesh.rim, previous, q, inset)
                end
                previous,inset = p,q
            end
        end
        arc(r, -1)
        arc(h-r, 1)
        triangle(vertices, anchor, previous, Vector3(outer, h, 0))
    end
    face(mesh.left, 1, 0)
    face(mesh.right, -1, g.w)
    return mesh
end

function RT:_local_backdrop_geometry()
    local P = kyohud.hud.player
    local W = kyohud.hud.weapons
    local E = kyohud.hud.equipment
    if not P or not W or not E then return nil end
    local parent = self._parent_panel
    if not parent or not panel_alive(parent) then return nil end
    local pw_s, pw = safe_call(parent, "w")
    local ph_s, ph = safe_call(parent, "h")
    if pw_s ~= CALL_OK or ph_s ~= CALL_OK then return nil end
    if type(pw) ~= "number" or type(ph) ~= "number" or pw <= 0 or ph <= 0 then return nil end
    local layout = kyohud.hud.layout
    if not layout or type(layout.local_loadout) ~= "function" or type(layout.local_backdrop) ~= "function" then return nil end
    local scale = kyohud.settings.hud_scale or 1
    local g = layout.local_loadout(pw, ph, scale, true)
    if not g then return nil end
    local bottom_ok, bottom = pcall(function()
        if not P._layout_cache then return nil end
        local dl = P:_desired_layout()
        if not dl then return nil end
        return P._layout_cache.y + dl.gauge.y + dl.gauge.h
    end)
    if not bottom_ok or type(bottom) ~= "number" then return nil end
    if not E._layout or not panel_alive(E._root) then return nil end
    local ys, y = safe_call(E._root, "y")
    if ys ~= CALL_OK or not finite(y) or math.abs(y - E._layout.y) > .05 then return nil end
    return layout.local_backdrop(g, W._used_width, E._layout, bottom)
end

local function bounds(part, g, dds, caps)
    local inset = caps and 18*g.e or 0
    if part.cap then
        local x = part.cap == "round_l" and 0 or g.w-inset
        if part.upper then return x,g.extra,inset,g.upper end
        return x,g.footer,inset,g.h-g.footer
    end
    if dds and part.mesh then
        local half = 24 * g.e
        if part.mesh == "left" then return inset, g.extra, g.axis-half-inset, g.upper end
        if part.mesh == "right" then return g.axis+half, g.extra, g.w-g.axis-half-inset, g.upper end
        return g.axis-half, g.extra, 2*half, g.upper
    end
    if part.mesh then return 0, g.extra, g.w, g.upper end
    if part.timers then return g.timer_x, 0, g.w-g.timer_x, g.extra end
    return inset, g.footer, g.w-2*inset, g.h-g.footer
end

local function owned(parent, name, p)
    if not panel_alive(p) then return false end
    local ps, owner = safe_call(p, "parent")
    local cs, child = safe_call(parent, "child", name)
    return ps == CALL_OK and owner == parent and cs == CALL_OK and child == p
end

local function chk_geom(prim, dx, dy, dw, dh)
    local ok, ax, ay, aw, ah = pcall(read_shape, prim)
    if not ok then return false end
    if not finite(ax) or not finite(ay) or not finite(aw) or not finite(ah) then return false end
    if not finite(dx) or not finite(dy) or not finite(dw) or not finite(dh) then return false end
    if math.abs(ax - dx) > 0.5 then return false end
    if math.abs(ay - dy) > 0.5 then return false end
    if math.abs(aw - dw) > 0.5 then return false end
    if math.abs(ah - dh) > 0.5 then return false end
    return true
end

local function verify_parts(self)
    local bg = self._local_bg_panel
    if not bg or not panel_alive(bg) then return false end
    local root = self._root_panel
    if not root or not panel_alive(root) then return false end
    if not owned(root, BG_ROOT_NAME, bg) then return false end
    local ls, layer = safe_call(bg, "layer")
    if ls ~= CALL_OK or not finite(layer) or math.abs(layer - BG_LAYER) > 0.01 then return false end
    local vs, vis = safe_call(bg, "visible")
    if vs ~= CALL_OK or vis ~= true then return false end
    local als, alpha = safe_call(bg, "alpha")
    if als ~= CALL_OK or not finite(alpha) or math.abs(alpha - 1) > 0.01 then return false end
    local geom = self:_local_backdrop_geometry()
    local dds = self._local_bg_dds
    if not geom or (not dds and not same_mesh(self._local_bg_verts_cache, geom)) then return false end
    if not chk_geom(bg, geom.x, geom.y, geom.w, geom.h) then return false end
    for _, part in ipairs(parts) do
        local p = self[part.key]
        local shown = (not part.timers or geom.extra > 0) and (not part.cap or self._local_caps ~= nil)
        if shown or p then
            if not owned(bg, part.name, p) then return false end
            local vs, visible = safe_call(p, "visible")
            if vs ~= CALL_OK or visible ~= shown then return false end
        end
        if shown then
            if not chk_geom(p, bounds(part, geom, dds, self._local_caps)) then return false end
            local ls, layer = safe_call(p, "layer")
            if ls ~= CALL_OK or not finite(layer) or math.abs(layer - (part.layer or 0)) > .01 then return false end
            local style = part
            if dds and part.mesh == "rim" then
                local ok, valid = pcall(dds.matches, dds, p)
                if not ok or not valid then return false end
                style = join_tint
            end
            local cs, c = safe_call(p, "color")
            if cs ~= CALL_OK or not c or not finite(c.r) or math.abs(c.r - style.r/255) >= .005
                or not finite(c.g) or math.abs(c.g - style.g/255) >= .005
                or not finite(c.b) or math.abs(c.b - style.b/255) >= .005 then return false end
            local as, a = safe_call(p, "alpha")
            if as ~= CALL_OK or not finite(a) or math.abs(a - style.alpha) >= .005 then return false end
        end
    end
    return not self._local_caps or self._local_caps:valid()
end

function RT:_verify_local_backdrop(certifications)
    self._local_backdrop_verified = false
    if not _backdrop_coverage(certifications) or not verify_parts(self) then return false end
    self._local_backdrop_verified = true
    return true
end

-- Polygon vertices are supplied at construction. Retire only our own named
-- children, and do not publish the new key until all obsolete faces are gone.
local function prepare_mesh(self, bg, g)
    if same_mesh(self._local_bg_verts_cache, g) then return true end
    for _, part in ipairs(parts) do
        if part.mesh then
            local p = self[part.key]
            if panel_alive(p) then
                if not owned(bg, part.name, p) or safe_call(bg, "remove", p) ~= CALL_OK then return false end
                -- A successful call can still leave the old child in place.
                -- Keep its handle for retry, never adopt a namesake.
                local status, remaining = safe_call(bg, "child", part.name)
                if status ~= CALL_OK or remaining == p then return false end
            end
            self[part.key] = nil
        end
    end
    self._local_bg_verts_cache = join_mesh(g)
    return true
end

local function draw_part(self, bg, part, g)
    local p = self[part.key]
    if panel_alive(p) then
        if not owned(bg, part.name, p) then return false end
    else
        self[part.key], p = nil, nil
    end
    if (part.timers and g.extra == 0) or (part.cap and not self._local_caps) then
        return not p or safe_call(p, "set_visible", false) == CALL_OK
    end
    local dds = self._local_bg_dds
    local bitmap = dds and part.mesh == "rim"
    local x,y,w,h = bounds(part, g, dds, self._local_caps)
    if w <= 0 or h <= 0 then return false end
    if not p then
        local cs, other = safe_call(bg, "child", part.name)
        if cs ~= CALL_OK or panel_alive(other) then return false end
        local cfg = {name = part.name, layer = part.layer or 0, x = x, y = y, w = w, h = h}
        local kind = "rect"
        if bitmap then
            kind, cfg.texture = "bitmap", dds.texture
        elseif part.mesh and not dds then
            kind, cfg.triangles = "polygon", self._local_bg_verts_cache[part.mesh]
        end
        local status, child
        if part.cap then
            local caps = self._local_caps
            status, child = pcall(caps.bitmap, caps, bg, part.name, part.cap, 0)
            if not status then self[part.key] = caps[#caps].p; return false end
        else
            status, child = safe_call(bg, kind, cfg)
            if status ~= CALL_OK or not panel_alive(child) then return false end
        end
        self[part.key], p = child, child
    end
    local style = bitmap and join_tint or part
    if not style.tint then style.tint = Color(1, style.r/255, style.g/255, style.b/255) end
    return safe_call(p, "set_shape", x,y,w,h) == CALL_OK
        and safe_call(p, "set_layer", part.layer or 0) == CALL_OK
        and safe_call(p, "set_color", style.tint) == CALL_OK
        and safe_call(p, "set_alpha", style.alpha) == CALL_OK
        and safe_call(p, "set_visible", true) == CALL_OK
end

local function present_parts(self, bg, g, certifications)
    if not self._local_bg_dds and not prepare_mesh(self, bg, g) then return false end
    for _, part in ipairs(parts) do
        if not draw_part(self, bg, part, g) then return false end
    end
    if safe_call(bg, "set_visible", true) ~= CALL_OK then return false end
    return self:_verify_local_backdrop(certifications)
end

function RT:_present_local_backdrop(certifications, probe_start)
    local previously_verified = self._local_backdrop_verified
    self._local_backdrop_verified = false
    if not _backdrop_coverage(certifications) then return false end
    -- Coverage is fresh for this read-only pass. After any writes present_parts
    -- must still recheck both the three owners and the live backdrop.
    if previously_verified and verify_parts(self) then
        self._local_backdrop_verified = true
        if probe_start then self:_residual_record("backdrop_reuse", probe_start) end
        return true
    end
    local root = self._root_panel
    if not panel_alive(root) then return false end
    local bg = self._local_bg_panel
    local g = self:_local_backdrop_geometry()
    if not g then return false end
    if not panel_alive(bg) then
        local cs, existing = safe_call(root, "child", BG_ROOT_NAME)
        if cs ~= CALL_OK or panel_alive(existing) then return false end
        local ps, panel = safe_call(root, "panel", {name = BG_ROOT_NAME, layer = BG_LAYER,
            x = g.x, y = g.y, w = g.w, h = g.h, visible = false})
        if ps ~= CALL_OK or not panel_alive(panel) then return false end
        bg = panel
        for _, part in ipairs(parts) do self[part.key] = nil end
        self._local_bg_verts_cache = nil
        self._local_bg_panel = bg
        self._local_bg_dds = self:_player_dds("join")
        self._local_caps = self._local_bg_dds and self:_new_skin() or nil
    end
    if not owned(root, BG_ROOT_NAME, bg) then return false end
    if safe_call(bg, "set_shape", g.x, g.y, g.w, g.h) ~= CALL_OK
        or safe_call(bg, "set_layer", BG_LAYER) ~= CALL_OK or safe_call(bg, "set_alpha", 1) ~= CALL_OK then return false end
    if present_parts(self, bg, g, certifications) then return true end
    if self._local_caps then
        self._local_caps = nil
        if present_parts(self, bg, g, certifications) then return true end
    end
    if not self._local_bg_dds then return false end
    -- Never leave an incomplete strip or retry a bad bitmap on every frame.
    -- The polygon path retires only our three upper pieces, not the footer.
    self._local_bg_dds = nil
    return present_parts(self, bg, g, certifications)
end
end

local NATIVE_DEPTH = 6
local SPECIAL_EQUIP_MAX = 64
local COPR_CHILD_MAX = 64
local CREW_DECK_MAX = 3
local CREW_DECK_GROUP_PREFIX = "crew_deck_"

local READ_SLOTS = {visible = 1, alpha = 2, parent = 3, x = 4, y = 5, w = 6, h = 7, text = 8}
local READ_NIL, READ_MISSING, READ_ERROR = {}, {}, {}

-- Only this read-only pass owns the cache. A hidden leaf usually needs no
-- table. Other nodes store one value per property, with distinct sentinels
-- for a nil result, absent method or failed call. Never cache across writes.
local function _pass_read(cache, obj, method)
    local slot = READ_SLOTS[method]
    if not cache or not obj or not slot then return safe_call(obj, method) end
    local entry = cache[obj]
    if entry == false then
        if slot == 1 then return CALL_OK, false end
        entry = {false}
        cache[obj] = entry
    elseif entry then
        local value = entry[slot]
        if value ~= nil then
            if value == READ_NIL then return CALL_OK, nil end
            if value == READ_MISSING then return CALL_MISSING, nil end
            if value == READ_ERROR then return CALL_ERROR, nil end
            return CALL_OK, value
        end
    end
    local status, value = safe_call(obj, method)
    if not entry then
        if slot == 1 and status == CALL_OK and value == false then
            cache[obj] = false
            return status, value
        end
        -- H5 only reads visible, alpha and parent. Priority also needs bounds and text.
        entry = cache.exposure_only and {nil, nil, nil} or {nil, nil, nil, nil, nil, nil, nil, nil}
        cache[obj] = entry
    end
    if value ~= nil then entry[slot] = value
    elseif status == CALL_OK then entry[slot] = READ_NIL
    elseif status == CALL_MISSING then entry[slot] = READ_MISSING
    else entry[slot] = READ_ERROR end
    return status, value
end

local function _effective_visible(panel, cache)
    if not panel_alive(panel) then return false end
    local vis_s, vis = _pass_read(cache, panel, "visible")
    if vis_s ~= CALL_OK then return nil end
    if vis ~= true then return false end
    local depth = 0
    local current = panel
    while depth < NATIVE_DEPTH do
        local ps, parent = _pass_read(cache, current, "parent")
        if ps ~= CALL_OK then return nil end
        if not parent then break end
        if not panel_alive(parent) then return false end
        local pvs, pvis = _pass_read(cache, parent, "visible")
        if pvs ~= CALL_OK then return nil end
        if pvis ~= true then return false end
        current = parent
        depth = depth + 1
    end
    return true
end

local function _effective_alpha(panel, cache)
    if not panel_alive(panel) then return 0 end
    local als, alpha = _pass_read(cache, panel, "alpha")
    if als ~= CALL_OK then return nil end
    if not finite(alpha) then return nil end
    if alpha <= 0 then return 0 end
    local cumulative = alpha
    local depth = 0
    local current = panel
    while depth < NATIVE_DEPTH and cumulative > 0 do
        local ps, parent = _pass_read(cache, current, "parent")
        if ps ~= CALL_OK then return nil end
        if not parent then break end
        if not panel_alive(parent) then return 0 end
        local pas, palpha = _pass_read(cache, parent, "alpha")
        if pas ~= CALL_OK then return nil end
        if not finite(palpha) then return nil end
        cumulative = cumulative * palpha
        current = parent
        depth = depth + 1
    end
    if not finite(cumulative) then return nil end
    if cumulative <= 0 then return 0 end
    return cumulative
end

-- Walk at most six edges once. H5 shares property reads across eligible
-- roots and retains the live check before alpha; standalone calls have no memo.
-- Keep the left-to-right alpha product: individually positive factors
-- can still underflow to zero or overflow the finite range.
local function root_exposed(panel, reads)
    local cumulative = 1
    for depth = 0, NATIVE_DEPTH do
        if not panel_alive(panel) then return false end
        local vs, visible = _pass_read(reads, panel, "visible")
        if vs ~= CALL_OK or visible ~= true then return false end
        if reads and not panel_alive(panel) then return false end
        local als, alpha = _pass_read(reads, panel, "alpha")
        if als ~= CALL_OK or not finite(alpha) or alpha <= 0 then return false end
        cumulative = cumulative * alpha
        if depth == NATIVE_DEPTH then break end
        local ps, parent = _pass_read(reads, panel, "parent")
        if ps ~= CALL_OK then return false end
        if not parent then break end
        panel = parent
    end
    return finite(cumulative) and cumulative > 0
end

local function _bounds_in_common(panel, common_parent, cache)
    if not panel_alive(panel) or not panel_alive(common_parent) then return nil end
    if panel == common_parent then
        local ws, w = _pass_read(cache, panel, "w")
        local hs, h = _pass_read(cache, panel, "h")
        if ws ~= CALL_OK or hs ~= CALL_OK then return nil end
        if not finite(w) or not finite(h) then return nil end
        return { x = 0, y = 0, w = w, h = h }
    end
    local depth = 0
    local current = panel
    local ox, oy = 0, 0
    while depth < NATIVE_DEPTH do
        local xs, x = _pass_read(cache, current, "x")
        local ys, y = _pass_read(cache, current, "y")
        if xs ~= CALL_OK or ys ~= CALL_OK then return nil end
        if not finite(x) or not finite(y) then return nil end
        ox = ox + x
        oy = oy + y
        local ps, parent = _pass_read(cache, current, "parent")
        if ps ~= CALL_OK then return nil end
        if not parent then return nil end
        if not panel_alive(parent) then return nil end
        if parent == common_parent then
            local ws, w = _pass_read(cache, panel, "w")
            local hs, h = _pass_read(cache, panel, "h")
            if ws ~= CALL_OK or hs ~= CALL_OK then return nil end
            if not finite(w) or not finite(h) then return nil end
            return { x = ox, y = oy, w = w, h = h }
        end
        current = parent
        depth = depth + 1
    end
    return nil
end

function RT:_present_local_carry(player, hidden, t, opening)
    local carry = kyohud.hud.carry
    if carry then return carry:sync_local(player, self, hidden, _bounds_in_common, t, opening) end
end

local function _aabb_overlap(a, b)
    return a.x < b.x + b.w and a.x + a.w > b.x
       and a.y < b.y + b.h and a.y + a.h > b.y
end

local function _player_visible_union(P, cache)
    if not P then return nil end
    local common_parent = kyohud.hud.runtime._parent_panel
    if not common_parent or not panel_alive(common_parent) then return nil end
    local union = nil
    local unknown = false
    local function try_add(prim, text_only)
        if not prim or not panel_alive(prim) then return end
        local ev = _effective_visible(prim, cache)
        if ev == false then return end
        if ev ~= true then unknown = true; return end
        local ea = _effective_alpha(prim, cache)
        if ea == nil then unknown = true; return end
        if ea <= 0 then return end
        if text_only then
            local st, text = _pass_read(cache, prim, "text")
            if st ~= CALL_OK or type(text) ~= "string" then unknown = true; return end
            if text == "" then return end
        end
        local b = _bounds_in_common(prim, common_parent, cache)
        if not b then unknown = true; return end
        if union == nil then
            union = { x = b.x, y = b.y, w = b.w, h = b.h }
        else
            local x1 = math.min(union.x, b.x)
            local y1 = math.min(union.y, b.y)
            local x2 = math.max(union.x + union.w, b.x + b.w)
            local y2 = math.max(union.y + union.h, b.y + b.h)
            union = { x = x1, y = y1, w = x2 - x1, h = y2 - y1 }
        end
    end
    local gauge = P._gauge
    if gauge then
        try_add(gauge.root)
        -- The gauge now owns the full footer footprint even without the backdrop.
    end
    for _, fname in ipairs({"_downs_bg", "_downs_text", "_downs_icon", "_condition_text"}) do
        try_add(P[fname], fname == "_condition_text")
    end
    if unknown then return nil end
    return union
end

local H5_CHILD_INDEX_MAX = 128

local function h5_child_index_reset()
    RT._h5_child_index = nil
end

local function h5_child_index_current()
    local index = RT._h5_child_index
    if index and index.generation ~= RT._generation then
        RT._h5_child_index = nil
        index = nil
    end
    return index
end

-- Bind only (parent, name) -> child lookups, never native values. A binding is
-- reused only while the child is alive and its immediate parent is still the
-- requested panel; any other outcome falls back to the existing fresh lookup.
local function h5_child_index_get(parent, name)
    if parent == nil or name == nil then return nil end
    local index = h5_child_index_current()
    if not index then return nil end
    local by_name = index.parents[parent]
    if not by_name then return nil end
    local child = by_name[name]
    if not child then return nil end
    if not panel_alive(child) then return nil end
    local status, immediate = safe_call(child, "parent")
    if status ~= CALL_OK or immediate ~= parent then return nil end
    return child
end

local function h5_child_index_set(parent, name, child)
    if parent == nil or name == nil then return end
    local index = h5_child_index_current()
    if child == nil then
        if not index then return end
        local by_name = index.parents[parent]
        if not by_name then return end
        if by_name[name] ~= nil then
            by_name[name] = nil
            index.count = index.count - 1
            if index.count <= 0 then h5_child_index_reset() end
        end
        return
    end
    if not index then
        index = {generation = RT._generation, parents = {}, count = 0}
        RT._h5_child_index = index
    end
    local by_name = index.parents[parent]
    if not by_name then
        by_name = {}
        index.parents[parent] = by_name
    end
    if by_name[name] == nil then
        if index.count >= H5_CHILD_INDEX_MAX then
            h5_child_index_reset()
            index = {generation = RT._generation, parents = {}, count = 0}
            RT._h5_child_index = index
            by_name = {}
            index.parents[parent] = by_name
        end
        index.count = index.count + 1
    end
    by_name[name] = child
end

-- Share readers, never their results. Each priority pass (including a
-- re-entrant release) owns its roots, read cache and first conflict.
local inspect_priority
do
    local function color_channels(color)
        return color.r, color.g, color.b, color.a
    end

    local function path_of(S, prefix, rel)
        if not S.collect or S._priority_first ~= nil or not prefix then return nil end
        return prefix .. "/" .. rel
    end

    local function set_hide_local(S, cause, leaf, native_bounds, owned_bounds,
        effective_visible, effective_alpha)
        S.hide_local = true
        if not S.collect or S._priority_first ~= nil then return end
        S._priority_first = {
            cause = cause,
            leaf = leaf,
            native_bounds = native_bounds,
            owned_bounds = owned_bounds,
            slot = S.active_slot,
            effective_visible = effective_visible,
            effective_alpha = effective_alpha,
        }
    end
    local function known_child(S, parent, name, fresh, child_path)
        if not parent or not panel_alive(parent) then return nil end
        if not fresh then
            local cached = h5_child_index_get(parent, name)
            if cached then return cached end
        end
        local st, child = safe_call(parent, "child", name)
        if st == CALL_OK then
            if child and panel_alive(child) then
                if not fresh then h5_child_index_set(parent, name, child) end
                return child
            end
            if not fresh then h5_child_index_set(parent, name, nil) end
            return nil
        end
        if not fresh then h5_child_index_set(parent, name, nil) end
        S.hide_crew = true
        set_hide_local(S, "child_lookup", child_path, nil, nil)
        return nil
    end
    -- The COPR binding may replace the legacy container check only while it is
    -- an exact, certified lease of this local dedicated panel: every recreated
    -- numeric notch must still be an immediate child with alpha 0. Anything else
    -- keeps the historical container observation unchanged.
    local function local_copr_replaced_leaves(S, entry_panel, radial)
        local self, reads = S.runtime, S.reads
        local binding = self._copr_binding
        if not binding or binding.leased ~= true or binding.certified ~= true then
            return nil
        end
        if binding.radial ~= radial or binding.entry_panel ~= entry_panel then
            return nil
        end
        local copr = binding.copr
        if not copr or not panel_alive(copr) then return nil end
        local cps, cparent = _pass_read(reads, copr, "parent")
        if cps ~= CALL_OK or cparent ~= radial then return nil end
        local leaves = binding.leaves
        if type(leaves) ~= "table" then return nil end
        local count = #leaves
        if count < 1 or count > COPR_CHILD_MAX then return nil end
        for i = 1, count do
            local leaf = leaves[i]
            if not leaf or not panel_alive(leaf) then return nil end
            local lps, lparent = _pass_read(reads, leaf, "parent")
            if lps ~= CALL_OK or lparent ~= copr then return nil end
            local als, alpha = _pass_read(reads, leaf, "alpha")
            if als ~= CALL_OK or not finite(alpha) or math.abs(alpha) > 0.0001 then
                return nil
            end
        end
        return leaves
    end
    -- Remote crew COPR: the crew port leases only the numeric notch leaves, so
    -- the container itself stays natively visible. Treat it as replaced only
    -- while the exact crew binding for this slot still holds every numeric
    -- child at alpha 0. Any mismatch falls back to the historical container
    -- observation.
    local function crew_copr_replaced_leaves(S, entry_panel, radial, copr, slot)
        local self = S.runtime
        local decks = self._crew_perkdeck
        local binding = type(decks) == "table" and decks[slot] or nil
        if type(binding) ~= "table" or binding.leased ~= true then return nil end
        if binding.entry_panel ~= entry_panel or binding.radial ~= radial then
            return nil
        end
        local data = binding.data
        if type(data) ~= "table" or type(data.copr) ~= "table"
            or data.copr.active ~= true then
            return nil
        end
        local leaves = binding.leaves
        if type(leaves) ~= "table" then return nil end
        local leased = {}
        for i = 1, #leaves do leased[leaves[i]] = true end
        local replaced = {}
        local leased_any = false
        local index = 0
        while index < COPR_CHILD_MAX do
            local child = known_child(S, copr, tostring(index), true, nil)
            if not child or not panel_alive(child) then break end
            local ps, parent = safe_call(child, "parent")
            if ps ~= CALL_OK or parent ~= copr then return nil end
            local as, alpha = safe_call(child, "alpha")
            if as ~= CALL_OK or not finite(alpha)
                or math.abs(alpha) > 0.0001 then
                return nil
            end
            if leased[child] == true then leased_any = true end
            replaced[#replaced + 1] = child
            index = index + 1
        end
        if not leased_any then return nil end
        return replaced
    end
    -- Local Hacker ACTIVE: replace only the native radial_ability container
    -- observation with its two owned, held bitmap leaves. Everything is proved
    -- fresh on every call; any invalid proof restores the leaves and falls back
    -- to the original container guard.
    local function local_hacker_replaced_leaves(S, entry, entry_panel, radial, parent)
        local self, mgr, reads, common_parent = S.runtime, S.manager, S.reads, S.common_parent
        local binding = self._hacker_active_binding
        if not binding or binding.certified ~= true or binding.release_pending == true then
            return nil
        end
        if binding.manager ~= mgr or binding.root_gen ~= self._generation then return nil end
        if binding.entry ~= entry or binding.entry_panel ~= entry_panel
            or binding.radial ~= radial or binding.parent ~= parent then
            return nil
        end
        local E = kyohud.hud.equipment
        if not E then return nil end
        if binding.terminal == true then
            if binding.source_kind ~= KINGPIN_LOCAL_SOURCE then return nil end
            local proof_ok, proved = pcall(self._terminal_proof, self, binding)
            if not proof_ok or proved ~= true then return nil end
            return binding.leaves
        end
        local src_ok, source = pcall(E.get_local_ability_activity_source, E)
        if not src_ok or type(source) ~= "table" or source.active ~= true
            or source.event_id ~= binding.source_event_id
            or source.kind ~= binding.source_kind then
            return nil
        end
        local verify_ok, verified = pcall(E._verify_local_ability_activity, E, source)
        if not verify_ok or verified ~= true then return nil end
        local leaves = binding.leaves
        if type(leaves) ~= "table" or #leaves ~= 2 then return nil end
        local ms, meter = safe_call(parent, "child", "ability_meter")
        local is, icon = safe_call(parent, "child", "ability_icon")
        if ms ~= CALL_OK or is ~= CALL_OK or not meter or not icon
            or not panel_alive(meter) or not panel_alive(icon)
            or meter ~= leaves[1] or icon ~= leaves[2] then
            return nil
        end
        local chs, children = safe_call(parent, "children")
        if chs ~= CALL_OK or type(children) ~= "table" then return nil end
        local saw_meter, saw_icon = false, false
        for _, child in pairs(children) do
            if child == meter and not saw_meter then saw_meter = true
            elseif child == icon and not saw_icon then saw_icon = true
            else return nil end
        end
        if not saw_meter or not saw_icon or meter == icon then return nil end
        local parent_visible = _effective_visible(parent, reads)
        local parent_alpha = _effective_alpha(parent, reads)
        if parent_visible ~= true or parent_alpha == nil or parent_alpha <= 0 then
            return nil
        end
        local parent_bounds = _bounds_in_common(parent, common_parent, reads)
        if not parent_bounds or parent_bounds.w <= 0 or parent_bounds.h <= 0 then
            return nil
        end
        for i = 1, 2 do
            local leaf = leaves[i]
            local lp, leaf_parent = _pass_read(reads, leaf, "parent")
            local lv, leaf_visible = _pass_read(reads, leaf, "visible")
            if lp ~= CALL_OK or leaf_parent ~= parent then return nil end
            if lv ~= CALL_OK or leaf_visible ~= false then return nil end
            if self:_h5_group_holds_visible(H5_HACKER_ACTIVE_GROUP, leaf) ~= true then
                return nil
            end
            local leaf_bounds = _bounds_in_common(leaf, common_parent, reads)
            if not leaf_bounds or leaf_bounds.w <= 0 or leaf_bounds.h <= 0 then
                return nil
            end
            local leaf_alpha = _effective_alpha(leaf, reads)
            if leaf_alpha == nil or leaf_alpha <= 0 then return nil end
        end
        local cs, color = safe_call(meter, "color")
        if cs ~= CALL_OK or color == nil then return nil end
        local color_ok, r, g, b, a = pcall(color_channels, color)
        if not color_ok then return nil end
        if not finite(r) or r < 0 or r > 1 then return nil end
        if not finite(g) or not finite(b) or not finite(a) then return nil end
        return leaves
    end
    -- Local Maniac (radial_info_meter / radial_info_meter_bg): the owned gauge
    -- info meter leases both exact leaves through H5_LOCAL_MANIAC_GROUP. Replace
    -- the historical blind leaf observation only while the exact certified
    -- binding still holds the same immediate children at alpha 0. Any mismatch
    -- falls back to the original per-leaf guard (fail closed).
    local function local_maniac_replaced_leaves(S, entry, entry_panel, radial, rim, rimbg)
        local self, mgr = S.runtime, S.manager
        local binding = self._maniac_binding
        if not binding or binding.leased ~= true or binding.certified ~= true then
            return nil
        end
        if binding.manager ~= mgr or binding.entry ~= entry
            or binding.entry_panel ~= entry_panel or binding.radial ~= radial then
            return nil
        end
        local state = self._h5_groups and self._h5_groups[H5_LOCAL_MANIAC_GROUP]
        if not state or state._release_pending == true
            or (state.property or "alpha") ~= "alpha" then
            return nil
        end
        if state.manager ~= mgr or state.entry_panel ~= entry_panel
            or state.root_gen ~= self._generation then
            return nil
        end
        local leaves = binding.leaves
        if type(leaves) ~= "table" or #leaves < 1 then return nil end
        local expected = {}
        if rim and panel_alive(rim) then expected[#expected + 1] = rim end
        if rimbg and panel_alive(rimbg) then expected[#expected + 1] = rimbg end
        if #expected ~= #leaves then return nil end
        if type(state.targets) ~= "table" or #state.targets ~= #leaves then
            return nil
        end
        for i = 1, #leaves do
            if expected[i] ~= leaves[i] or state.targets[i] ~= leaves[i] then
                return nil
            end
        end
        for i = 1, #leaves do
            local leaf = leaves[i]
            if not leaf or not panel_alive(leaf) then return nil end
            local ap, parent = safe_call(leaf, "parent")
            if ap ~= CALL_OK or parent ~= radial then return nil end
            local aa, alpha = safe_call(leaf, "alpha")
            if aa ~= CALL_OK or not finite(alpha) or math.abs(alpha) > 0.0001 then
                return nil
            end
        end
        return leaves
    end
    local function check_leaf(S, leaf_panel, leaf_path)
        local reads, common_parent = S.reads, S.common_parent
        local crew_root, player_root = S.crew_root, S.player_root
        local weapons_root, equipment_root = S.weapons_root, S.equipment_root
        -- Guard direct leaves here, before any property read, not twice at dispatch.
        if not leaf_panel or not panel_alive(leaf_panel) then return end
        if S.hide_crew and S.hide_local then return end
        local ev = _effective_visible(leaf_panel, reads)
        if ev == false then return end
        local ea = _effective_alpha(leaf_panel, reads)
        if ea == 0 then return end
        if ev == nil or ea == nil then
            S.hide_crew = true
            set_hide_local(S, ev == nil and "unknown_visibility" or "unknown_alpha",
                leaf_path, nil, nil, ev, ea)
            return
        end
        local nb = _bounds_in_common(leaf_panel, common_parent, reads)
        if not nb then
            S.hide_crew = true
            set_hide_local(S, "unknown_geometry", leaf_path, nil, nil, ev, ea)
            return
        end
        if S.any_crew and not S.hide_crew then
            if not S._cb then
                S._cb = _bounds_in_common(crew_root, common_parent, reads)
            end
            if not S._cb then
                S.hide_crew = true
            elseif _aabb_overlap(nb, S._cb) then
                S.hide_crew = true
            end
        end
        if S.any_local and not S.hide_local then
            if player_root and panel_alive(player_root) then
                if not S._pb then
                    S._pb = _player_visible_union(S.player, reads)
                end
                if not S._pb then
                    set_hide_local(S, "unknown_player_union", leaf_path, nb, nil, ev, ea)
                elseif _aabb_overlap(nb, S._pb) then
                    set_hide_local(S, "overlap_player_union", leaf_path, nb, S._pb, ev, ea)
                end
            end
            if not S.hide_local and weapons_root and panel_alive(weapons_root) then
                if not S._wb then
                    S._wb = _bounds_in_common(weapons_root, common_parent, reads)
                end
                if not S._wb then
                    set_hide_local(S, "unknown_weapons_bounds", leaf_path, nb, nil, ev, ea)
                elseif _aabb_overlap(nb, S._wb) then
                    set_hide_local(S, "overlap_weapons", leaf_path, nb, S._wb, ev, ea)
                end
            end
            if not S.hide_local and equipment_root and panel_alive(equipment_root) then
                if not S._eb then
                    S._eb = _bounds_in_common(equipment_root, common_parent, reads)
                end
                if not S._eb then
                    set_hide_local(S, "unknown_equipment_bounds", leaf_path, nb, nil, ev, ea)
                elseif _aabb_overlap(nb, S._eb) then
                    set_hide_local(S, "overlap_equipment", leaf_path, nb, S._eb, ev, ea)
                end
            end
        end
    end
    local function inspect_teammate_entry(S, entry, slot, prefix)
        local self, mgr, collect = S.runtime, S.manager, S.collect
        if type(entry) ~= "table" then return end
        local entry_panel = entry._panel
        if entry_panel and panel_alive(entry_panel) then
            local pp_path = path_of(S, prefix, "player")
            local pp = known_child(S, entry_panel, "player", nil, pp_path)
            if pp and panel_alive(pp) then
                -- Transient utility leaves (carry/interact) no longer yield the
                -- owned block: they are centred on the radial health panel and
                -- their AABB overlap with the bottom block is a false positive;
                -- the radial health-effect leaves below still yield.
                local radial_path = path_of(S, prefix, "player/radial_health_panel")
                local radial = known_child(S, pp, "radial_health_panel", nil, radial_path)
                if radial and panel_alive(radial) then
                    -- radial_custom (dodge indicator) no longer yields the owned
                    -- block: it is transient per-deck info our HUD does not
                    -- replace, and its AABB overlap is a false positive.
                    local ra_path = path_of(S, prefix, "player/radial_health_panel/radial_ability")
                    local ra = known_child(S, radial, "radial_ability", nil, ra_path)
                    if ra and panel_alive(ra) then
                        local replaced = local_hacker_replaced_leaves(S, entry, entry_panel, radial, ra)
                        if replaced then
                            for i, leaf in ipairs(replaced) do
                                local leaf_path
                                if collect and S._priority_first == nil then
                                    leaf_path = "player/radial_health_panel/radial_ability/"
                                        .. (i == 1 and "ability_meter" or "ability_icon")
                                end
                                check_leaf(S, leaf, leaf_path)
                            end
                        else
                            local active_binding = self._hacker_active_binding
                            if active_binding and active_binding.manager == mgr
                                and active_binding.entry == entry
                                and active_binding.entry_panel == entry_panel then
                                self:_release_hacker_active(true)
                            end
                            check_leaf(S, ra, ra_path)
                        end
                    end
                    local rr_path = path_of(S, prefix, "player/radial_health_panel/radial_rip")
                    local rr = known_child(S, radial, "radial_rip", nil, rr_path)
                    if rr then check_leaf(S, rr, rr_path) end
                    local rrb_path = path_of(S, prefix, "player/radial_health_panel/radial_rip_bg")
                    local rrb = known_child(S, radial, "radial_rip_bg", nil, rrb_path)
                    if rrb then check_leaf(S, rrb, rrb_path) end
                    local ras_path = path_of(S, prefix, "player/radial_health_panel/radial_absorb_shield_active")
                    local ras = known_child(S, radial, "radial_absorb_shield_active", nil, ras_path)
                    if ras then check_leaf(S, ras, ras_path) end
                    local rah_path = path_of(S, prefix, "player/radial_health_panel/radial_absorb_health_active")
                    local rah = known_child(S, radial, "radial_absorb_health_active", nil, rah_path)
                    if rah then check_leaf(S, rah, rah_path) end
                    local rim_path = path_of(S, prefix, "player/radial_health_panel/radial_info_meter")
                    local rim = known_child(S, radial, "radial_info_meter", nil, rim_path)
                    local rimbg_path = path_of(S, prefix, "player/radial_health_panel/radial_info_meter_bg")
                    local rimbg = known_child(S, radial, "radial_info_meter_bg", nil, rimbg_path)
                    local maniac_replaced = local_maniac_replaced_leaves(S,
                        entry, entry_panel, radial, rim, rimbg)
                    if maniac_replaced then
                        for i, leaf in ipairs(maniac_replaced) do
                            local leaf_path
                            if collect and S._priority_first == nil then
                                leaf_path = "player/radial_health_panel/"
                                    .. (leaf == rim and "radial_info_meter"
                                        or "radial_info_meter_bg")
                            end
                            check_leaf(S, leaf, leaf_path)
                        end
                    else
                        if rim then check_leaf(S, rim, rim_path) end
                        if rimbg then check_leaf(S, rimbg, rimbg_path) end
                    end
                    local rdd_path = path_of(S, prefix, "player/radial_health_panel/radial_delayed_damage")
                    local rdd = known_child(S, radial, "radial_delayed_damage", nil, rdd_path)
                    if rdd and panel_alive(rdd) then
                        local rdda_path = path_of(S, prefix, "player/radial_health_panel/radial_delayed_damage/radial_delayed_damage_armor")
                        local rdda = known_child(S, rdd, "radial_delayed_damage_armor", nil, rdda_path)
                        if rdda then check_leaf(S, rdda, rdda_path) end
                        local rddh_path = path_of(S, prefix, "player/radial_health_panel/radial_delayed_damage/radial_delayed_damage_health")
                        local rddh = known_child(S, rdd, "radial_delayed_damage_health", nil, rddh_path)
                        if rddh then check_leaf(S, rddh, rddh_path) end
                    end
                    local copr_path = path_of(S, prefix, "player/radial_health_panel/copr_overlay_panel")
                    local copr = known_child(S, radial, "copr_overlay_panel", nil, copr_path)
                    if copr and panel_alive(copr) then
                        -- copr_overlay_panel is created visible while empty and the
                        -- native creates/destroys its numeric "0" child: never serve
                        -- this population from the binding index, re-consult the parent.
                        local c0_path = path_of(S, prefix, "player/radial_health_panel/copr_overlay_panel/0")
                        local c0 = known_child(S, copr, "0", true, c0_path)
                        if c0 and panel_alive(c0) then
                            local replaced = local_copr_replaced_leaves(S, entry_panel, radial)
                            if not replaced then
                                replaced = crew_copr_replaced_leaves(S,
                                    entry_panel, radial, copr, slot)
                            end
                            if replaced then
                                -- Observe each replaced notch instead of the now-empty
                                -- dedicated parent, which stays natively visible.
                                for i, leaf in ipairs(replaced) do
                                    local leaf_path
                                    if collect and S._priority_first == nil then
                                        leaf_path = "player/radial_health_panel/copr_overlay_panel/"
                                            .. tostring(i - 1)
                                    end
                                    check_leaf(S, leaf, leaf_path)
                                end
                            else
                                check_leaf(S, copr, copr_path)
                            end
                        end
                    end
                end
            end
            -- Transient utility leaf (condition_timer) no longer yields the owned
            -- block: it is centred on the radial health panel and its AABB
            -- overlap with the bottom block is a false positive; the radial
            -- health-effect leaves still yield.
        end
        -- Transient utility leaves (special equipment) no longer yield the owned
        -- block: they are centred on the radial health panel and their AABB
        -- overlap with the bottom block is a false positive; the radial
        -- health-effect leaves still yield.
    end

    local function inspect_interaction_prompt(panel, name, state, collect)
        if type(name) ~= "string" then return end
        local path
        if collect and state._priority_first == nil then
            path = "_hud_interaction/_hud_panel/" .. name
        end
        local child = known_child(state, panel, name, nil, path)
        if child then check_leaf(state, child, path) end
    end

    inspect_priority = function(S)
        local mgr, collect = S.manager, S.collect
        local probe = S.runtime._residual_probe
        local team_start = probe and probe.active and probe.mode == nil and S.runtime:_residual_stamp()
        local teammate_panels = mgr._teammate_panels
        if type(teammate_panels) == "table" then
            for i = 1, 4 do
                S.active_slot = i
                local prefix = collect and ("teammate_panels[" .. i .. "]") or nil
                inspect_teammate_entry(S, teammate_panels[i], i, prefix)
            end
            S.active_slot = nil
        end
        if team_start then S.runtime:_residual_record("priority_team", team_start) end
        -- Transient utility leaves (_hud_temp: bag_panel/throw_instruction) no longer
        -- yield the owned block: they are centred on the radial health panel and
        -- their AABB overlap with the bottom block is a false positive; the radial
        -- health-effect leaves still yield.
        local hud_interaction = mgr._hud_interaction
        if type(hud_interaction) == "table" then
            local ip = hud_interaction._hud_panel
            if ip and panel_alive(ip) then
                -- The native fields are independent; a missing primary name must not hide the secondary one.
                local prompt_name = hud_interaction._child_name_text
                local invalid_name = hud_interaction._child_ivalid_name_text
                inspect_interaction_prompt(ip, prompt_name, S, collect)
                if invalid_name ~= prompt_name then
                    inspect_interaction_prompt(ip, invalid_name, S, collect)
                end
            end
        end
    end
end

function RT:_apply_native_priority_unprofiled(t, post_release)
    if self._stoic_trace_enabled == true then pcall(self._maniac_diag_priority, self) end
    local trace = self._stoic_trace_enabled == true
        and (self._priority_trace_emitted or 0) < PRIORITY_TRACE_LIMIT
    local collect = trace and self._priority_trace_episode ~= true
    local mgr = self._manager
    if not mgr then return end
    local common_parent = self._parent_panel
    if not common_parent or not panel_alive(common_parent) then return end
    local crew = kyohud.hud.crew
    local player = kyohud.hud.player
    local weapons = kyohud.hud.weapons
    local equipment = kyohud.hud.equipment
    local crew_root = crew and crew._root
    local player_root = player and player._root
    local weapons_root = weapons and weapons._root
    local equipment_root = equipment and equipment._root
    local any_crew = crew_root and panel_alive(crew_root)
    local any_local = (player_root and panel_alive(player_root))
        or (weapons_root and panel_alive(weapons_root))
        or (equipment_root and panel_alive(equipment_root))
    if not any_crew and not any_local then
        if trace and not post_release then
            self._priority_trace_episode = false
        end
        return
    end
    local S = {
        runtime = self, manager = mgr, player = player, common_parent = common_parent,
        collect = collect, reads = {},
        any_crew = any_crew,
        any_local = any_local,
        crew_root = crew_root,
        player_root = player_root,
        weapons_root = weapons_root,
        equipment_root = equipment_root,
        hide_crew = false,
        hide_local = false,
    }
    inspect_priority(S)
    if S.hide_crew and crew_root and panel_alive(crew_root) then
        safe_call(crew_root, "set_visible", false)
    end
    if S.hide_local then
        if player_root and panel_alive(player_root) then
            safe_call(player_root, "set_visible", false)
        end
        if weapons_root and panel_alive(weapons_root) then
            safe_call(weapons_root, "set_visible", false)
        end
        if equipment_root and panel_alive(equipment_root) then
            safe_call(equipment_root, "set_visible", false)
        end
        if self._local_bg_panel and panel_alive(self._local_bg_panel) then
            safe_call(self._local_bg_panel, "set_visible", false)
        end
    end
    -- Place the actual pickup rows before docking the bag above them. Neither
    -- is a child of the fixed player canvas; both follow the priority decision.
    if player and player._pickup_row then kyohud.hud.pickups:sync(player, S.hide_local) end
    if player and (player._carry_text or (player._carry_badge and not player._carry_badge.hidden)) then
        self:_present_local_carry(player, S.hide_local, t)
    end
    local kingpin_probe = self._residual_probe
    if kingpin_probe and kingpin_probe.mode == "kingpin"
        and kingpin_probe.active == true and not kingpin_probe.done then
        if S.hide_local then
            if kingpin_probe._kingpin_hide_latch ~= true then
                kingpin_probe._kingpin_hide_latch = true
                pcall(self._kingpin_transition, self, "priority_hide")
            end
        else
            kingpin_probe._kingpin_hide_latch = nil
        end
    end
    if trace then
        if S.hide_local then
            if self._priority_trace_episode ~= true then
                self._priority_trace_episode = true
                if S._priority_first ~= nil then
                    self:_priority_trace_record(S._priority_first, t)
                end
            end
        elseif not post_release then
            self._priority_trace_episode = false
        end
    end
end

local H5_PLAYER_ID_LEAVES = {"name", "name_bg", "callsign", "callsign_bg"}
local H5_RADIAL_LEAVES = {"radial_bg", "radial_health", "radial_shield"}
local H5_REVIVE_LEAVES = {"revive_bg", "revive_amount", "revive_arrow"}
local H5_WEAPON_BG_LEAVES = {"bg", "ammo_clip", "ammo_total"}
local H5_WEAPON_SEL_BITMAP = "weapon_selection"
local H5_WEAPON_MODE_ATLASES = {
    ["guis/textures/pd2/hud_fireselector"] = true,
    ["guis/dlcs/pxp2/textures/pd2/hud_fireselector_volley"] = true,
    ["guis/dlcs/pxp4/textures/pd2/hud_fireselector_supernova"] = true,
}
local H5_EQUIP_DEPLOY_LEAVES = {"bg", "equipment", "amount"}
local H5_EQUIP_TIES_LEAVES = {"bg", "cable_ties", "amount"}
local H5_EQUIP_GREN_LEAVES = {"bg", "grenades_icon", "amount"}
local H5_COOLDOWN_GROUP = "local_p_cooldown"
local H5_DAMAGE_GROUP = "local_p_damage"
local H5_FLASH_GROUP = "local_p_grenade_flash"
local H5_VISIBLE_GROUPS = {
    local_p_w_selector = true,
    local_p_cooldown = true,
    local_p_damage = true,
    local_p_grenade_flash = true,
    local_p_hacker_active = true,
    crew_recharge_1 = true, crew_recharge_2 = true, crew_recharge_3 = true,
}
local DAMAGE_FEEDBACK_ROOT_NAME = "kyohud_damage_feedback"
local DAMAGE_FEEDBACK_EDGE_NAMES = {
    "kyohud_damage_feedback_top",
    "kyohud_damage_feedback_bottom",
    "kyohud_damage_feedback_left",
    "kyohud_damage_feedback_right",
}
local DAMAGE_FEEDBACK_ROOT_LAYER = 40
local DAMAGE_FEEDBACK_EDGE_LAYER = 41
local DAMAGE_FEEDBACK_ALPHA_FACTOR = 0.65
local DAMAGE_FEEDBACK_THICKNESS = 2
local MAX_H5_SLOTS = 4
local H5_LOCAL_ID_NAME = "kyohud_local_id_text"


local function h5_child(panel, name)
    if not panel or not panel_alive(panel) then return nil end
    local cached = h5_child_index_get(panel, name)
    if cached then return cached, true end
    local status, child = safe_call(panel, "child", name)
    if status == CALL_OK and child and panel_alive(child) then
        h5_child_index_set(panel, name, child)
        return child
    end
    h5_child_index_set(panel, name, nil)
    return nil
end

local function h5_child_verified(parent, name)
    local child, parent_checked = h5_child(parent, name)
    if not child then return nil end
    -- Index hit: h5_child_index_get already read the live parent() and required
    -- equality before returning the child, so no second read is needed here.
    if parent_checked then return child end
    local status, immediate = safe_call(child, "parent")
    -- Distinguish an absent optional leaf from a conflicting live binding.
    if status ~= CALL_OK or immediate ~= parent then return nil, "parent" end
    return child
end

local function h5_player_slot()
    if type(HUDManager) == "table" and type(HUDManager.PLAYER_PANEL) == "number" then
        return HUDManager.PLAYER_PANEL
    end
    return 4
end

local function h5_player_downs_known(P)
    if not P then return false end
    local exp = P._exp_downs_text
    if not finite(tonumber(exp)) then return false end
    local dt = P._downs_text
    if not dt then return false end
    local vis_s, vis = safe_call(dt, "visible")
    return vis_s == CALL_OK and vis == true
end

local function converted_armor_current(P, actors, entry_panel)
    local r = P._delayed_source_receipt
    local unit, cd = r and r.unit, r and r.damage
    local mgr = RT._manager
    local entry = mgr._teammate_panels[h5_player_slot()]
    if not cd or not entry or entry ~= r.entry or entry._panel ~= entry_panel or r.manager ~= mgr
        or r.generation ~= RT._generation or r.runtime_root ~= RT._root_panel or r.root ~= P._root
        or r.armor_current ~= 0 or r.armor_total ~= 0 or not panel_alive(unit) then return false end
    local _, live = safe_call(managers.player, "player_unit")
    if live ~= unit then return false end
    local _, damage = safe_call(unit, "character_damage")
    if damage ~= cd then return false end
    local _, hp = safe_call(cd, "get_real_health")
    local _, total = safe_call(cd, "_max_health")
    if not finite(hp) or hp ~= r.health_current or total ~= r.health_total then return false end
    local _, current = safe_call(cd, "get_real_armor")
    local _, maximum = safe_call(cd, "_max_armor")
    return actors:local_armor_converted(mgr, unit, cd, current, maximum)
        and P._render_verified == true and P:verify_perk("vitals")
end

function RT:_local_condition_leaf(entry, P, slot, r)
    local label = P._condition_text
    if not entry._main_player or entry._id ~= slot or entry._ai or r._condition_owner ~= entry
        or type(r.condition_text) ~= "string" or r.condition_text == "" or P._exp_condition_text ~= r.condition_text
        or not panel_alive(label) or label:parent() ~= P._root or not label:visible() or label:alpha() ~= 1
        or label:text() ~= r.condition_text or not P:verify() then return end
    local icon = h5_child_verified(entry._panel, "condition_icon")
    if icon and icon == entry._condition_icon and icon == r._condition_leaf and icon:visible()
        and kyohud.hud.crew_card.local_condition_matches(icon, r.condition_icon) then return icon end
end

local function h5_collect_player_targets(entry_panel, P, scratch)
    local targets = scratch or {}
    if not entry_panel or not panel_alive(entry_panel) then return targets end
    -- Only called for the certified, effectively visible local player. Its
    -- layout deliberately omits the name. Keep the existing reversible H5
    -- lease; a foreign/legacy mirror or unreadable source stays native.
    local status, existing = safe_call(P._root, "child", H5_LOCAL_ID_NAME)
    local name = h5_child_verified(entry_panel, "name")
    local ns, text = safe_call(name, "text")
    if status == CALL_OK and not existing and ns == CALL_OK and type(text) == "string" and text ~= "" then
        targets[#targets + 1] = name
        for i = 2, #H5_PLAYER_ID_LEAVES do
            local leaf = h5_child_verified(entry_panel, H5_PLAYER_ID_LEAVES[i])
            if leaf then targets[#targets + 1] = leaf end
        end
    end
    local player = h5_child_verified(entry_panel, "player")
    if player then
        local radial = h5_child_verified(player, "radial_health_panel")
        if radial then
            -- Read the live actor registry directly instead of re-snapshotting
            -- it: the player module already ran ACT:refresh/get_actor this frame
            -- and these booleans are always observed fresh, never retained.
            local ACT = kyohud.hud.actors
            local actor_reg = ACT and ACT._store and ACT._store[h5_player_slot()] or nil
            local health_valid = actor_reg ~= nil
                and actor_reg.health ~= nil and actor_reg.health.valid == true
            local armor_valid = actor_reg ~= nil
                and actor_reg.armor ~= nil and actor_reg.armor.valid == true
            local rendered = P._gauge and P._gauge._armor
            if rendered and rendered.converted then
                armor_valid = health_valid and actor_reg.armor and actor_reg.armor.current == 0
                    and actor_reg.armor.total == 0
                    and converted_armor_current(P, ACT, entry_panel)
                health_valid = armor_valid
            end
            for _, name in ipairs(H5_RADIAL_LEAVES) do
                if name == "radial_health" and not health_valid then
                elseif name == "radial_shield" and not armor_valid then
                elseif name == "radial_bg" and not (health_valid and armor_valid) then
                else
                    local leaf = h5_child_verified(radial, name)
                    if leaf then targets[#targets + 1] = leaf end
                end
            end
        end
        if P and P._root and panel_alive(P._root) and h5_player_downs_known(P) then
            local revive = h5_child(player, "revive_panel")
            if revive then
                for _, name in ipairs(H5_REVIVE_LEAVES) do
                    local leaf = h5_child(revive, name)
                    if leaf then targets[#targets + 1] = leaf end
                end
            end
        end
    end
    return targets
end

local function h5_stock_fire_selector(leaf)
    local status, tex = safe_call(leaf, "texture_name")
    if status ~= CALL_OK or not tex then return false end
    if type(tex) == "string" then return H5_WEAPON_MODE_ATLASES[tex] == true end
    local ks, key = safe_call(tex, "key")
    if ks ~= CALL_OK or key == nil then return false end
    -- Cache the three constant asset keys, never a bitmap or its current texture.
    if not RT._weapon_atlas_keys then
        local keys = {}
        for path in pairs(H5_WEAPON_MODE_ATLASES) do
            local ok, id = pcall(Idstring, path)
            if not ok then return false end
            local s, k = safe_call(id, "key")
            if s ~= CALL_OK or k == nil then return false end
            keys[k] = true
        end
        RT._weapon_atlas_keys = keys
    end
    return RT._weapon_atlas_keys[key] == true
end

-- The module root can still be visible on a throttled frame with neither
-- badge drawn. Only check the selected card and label below that verified root.
local function h5_mode_badge_drawn(root, card)
    if not card or card._selected ~= true then return false end
    local row, label = card._root, card._mode_text
    if not panel_alive(row) or not panel_alive(label)
        or row:parent() ~= root or label:parent() ~= row
        or not row:visible() or not label:visible() then return false end
    local row_alpha, alpha = row:alpha(), label:alpha()
    return finite(row_alpha) and row_alpha > 0 and finite(alpha) and alpha > 0
        and type(card._last_mode) == "string" and card._last_mode ~= "" and label:text() == card._last_mode
end

local function h5_collect_weapon_targets(entry, W, counters, tabs)
    local modes
    local player = h5_child_verified(entry._panel, "player")
    local weapons = h5_child_verified(player, "weapons_panel")
    if not weapons then return end
    local tracked = W._native_mode_writer ~= nil and entry.set_weapon_firemode == W._native_mode_writer
        and entry._main_player == true and entry._player_panel == player
    local snap = W._current_snapshot
    if tracked then
        local ok, drawn = pcall(h5_mode_badge_drawn, W._root, snap and W._cards and W._cards[snap.selected])
        tracked = ok and drawn
    end
    local snap_slots = snap and snap.slots
    for slot_idx = 1, 2 do
        local slot_data = snap_slots and snap_slots[slot_idx]
        local data_ok = slot_data
            and slot_data.present == true
            and finite(slot_data.current_clip)
            and finite(slot_data.total_raw)
            and slot_data.coherent ~= false
        if data_ok then
            local slot_name = slot_idx == 1 and "secondary_weapon_panel" or "primary_weapon_panel"
            local slot_panel = h5_child_verified(weapons, slot_name)
            if slot_panel then
                if counters then
                    for _, name in ipairs(H5_WEAPON_BG_LEAVES) do
                        local leaf = h5_child(slot_panel, name)
                        if leaf then counters[#counters + 1] = leaf end
                    end
                end
                local sel_container = h5_child_verified(slot_panel, H5_WEAPON_SEL_BITMAP)
                if sel_container then
                    if tabs then
                        local tab = h5_child_verified(sel_container, H5_WEAPON_SEL_BITMAP)
                        if tab then tabs[#tabs + 1] = tab end
                    end
                    local fire_mode = slot_data.fire_mode
                    local mode_known = fire_mode == "single"
                        or fire_mode == "auto"
                        or fire_mode == "burst"
                        or fire_mode == "volley"
                    if tracked and mode_known then
                        local single = h5_child_verified(sel_container, "firemode_single")
                        local auto = h5_child_verified(sel_container, "firemode_auto")
                        if h5_stock_fire_selector(single) and h5_stock_fire_selector(auto) then
                            modes = modes or {}
                            modes[#modes + 1] = single
                            modes[#modes + 1] = auto
                        end
                    end
                end
            end
        end
    end
    return modes
end

local function h5_after_weapon_mode_write(self, mgr, entry)
    local W = kyohud.hud.weapons
    if self._disabled or self._freeflight or not self._mounted or is_vr()
        or kyohud.settings.enable_hud_foundation ~= true or kyohud.settings.enable_weapons ~= true
        or not W or not W._mounted or W._manager ~= mgr or not W._layout_cache
        or not root_exposed(W._root) then return end
    W:refresh(mgr)
    if not W._current_snapshot then return end
    W:_apply()
    W:_render()
    if W._verify_ok_now ~= true or not h5_light_root_ok(W) then return end
    local modes = h5_collect_weapon_targets(entry, W)
    if modes then
        self:_h5_acquire_group("local_p_w_selector", modes,
            {entry_panel = entry._panel, manager = mgr, root_gen = self._generation}, "visible")
    end
    return true
end

-- Restore before the native setter, including its legitimate false values.
-- Reacquire from the real result, not from a guessed SINGLE/AUTO/ALT mapping.
function RT:_on_weapon_mode_write(entry, before)
    local mgr = self._manager
    if not mgr or mgr ~= managers.hud or not mgr._teammate_panels
        or mgr._teammate_panels[h5_player_slot()] ~= entry then return end
    local start = self._residual_probe and self:_residual_stamp()
    if before then
        self:_h5_release_group("local_p_w_selector")
    elseif not h5_after_weapon_mode_write(self, mgr, entry) then
        self:_h5_release_group("local_p_w")
        self:_h5_release_group("local_p_w_tabs")
    end
    if start then self:_residual_record("weapon_mode_hook", start) end
end

local function h5_collect_equipment_targets(entry_panel, E, scratch)
    local targets = scratch or {}
    if not entry_panel or not panel_alive(entry_panel) then return targets end
    local player = h5_child_verified(entry_panel, "player")
    if not player then return targets end
    local snap = E and E._snapshot
    local snap_valid = snap and snap.source_known == true and not snap.unsupported
    local deploy = h5_child_verified(player, "deployable_equipment_panel")
    if deploy then
        local deploy_ok = false
        local amount
        if snap_valid and snap.selected_effective then
            local sel_entry = snap.deployables and snap.deployables[snap.selected_effective]
            if sel_entry then
                local quantities = sel_entry.quantities or {}
                local all_known_qty = #quantities > 0
                for _, q in ipairs(quantities) do
                    if q.known ~= true then all_known_qty = false; break end
                end
                if all_known_qty or (sel_entry.amount_text and sel_entry.amount_text ~= "") then
                    deploy_ok = true
                end
            end
        elseif snap_valid and E._depleted_record then
            local text = E:depleted_deployable_text()
            if text then
                amount = h5_child_verified(deploy, "amount")
                local status, native = safe_call(amount, "text")
                deploy_ok = status == CALL_OK and (native == text or (text == "0" and native == "00"))
            end
        end
        if deploy_ok then
            -- An amount-only layout is valid, but conflicting ancestry on
            -- any live leaf disqualifies the whole deployable, not ties/charges.
            for _, name in ipairs(H5_EQUIP_DEPLOY_LEAVES) do
                local leaf, conflict
                if name == "amount" and amount then leaf = amount
                else leaf, conflict = h5_child_verified(deploy, name) end
                if conflict then
                    for j = #targets, 1, -1 do targets[j] = nil end
                    break
                end
                if leaf then targets[#targets + 1] = leaf end
            end
        end
    end
    local ties = h5_child(player, "cable_ties_panel")
    if ties then
        local ties_ok = snap_valid and snap.cables and snap.cables.known == true
        if ties_ok then
            for _, name in ipairs(H5_EQUIP_TIES_LEAVES) do
                local leaf = h5_child(ties, name)
                if leaf then targets[#targets + 1] = leaf end
            end
        end
    end
    local gren = h5_child(player, "grenades_panel")
    if gren then
        local gren_ok = false
        if snap_valid and snap.projectile then
            local proj = snap.projectile
            local kind_ok = proj.kind == "ability" or proj.kind == "throwable"
            local charges_ok = proj.charges and proj.charges.known == true
            if kind_ok and charges_ok then gren_ok = true end
        end
        if gren_ok then
            for _, name in ipairs(H5_EQUIP_GREN_LEAVES) do
                local leaf = h5_child(gren, name)
                if leaf then targets[#targets + 1] = leaf end
            end
        end
    end
    return targets
end

local function h5_collect_cooldown_targets(entry_panel)
    local targets = {}
    if not entry_panel or not panel_alive(entry_panel) then return targets end
    local player = h5_child_verified(entry_panel, "player")
    if not player then return targets end
    local grenades = h5_child_verified(player, "grenades_panel")
    if not grenades then return targets end
    local radial = h5_child_verified(grenades, "grenades_radial")
    if radial then targets[1] = radial end
    return targets
end

local function h5_local_peer_id()
    local status, session = safe_call(managers and managers.network or nil, "session")
    if status ~= CALL_OK or session == nil then return nil end
    local peer_status, peer = safe_call(session, "local_peer")
    if peer_status ~= CALL_OK or peer == nil then return nil end
    local id_status, peer_id = safe_call(peer, "id")
    if id_status ~= CALL_OK then return nil end
    return peer_id
end

local function h5_equipment_integrated_row_ok(E, cooldown, charges)
    if type(E.integrated_recharge_text) ~= "function" then return false end
    local expected_text = E:integrated_recharge_text(cooldown, charges)
    if type(expected_text) ~= "string" then return false end
    local remaining = cooldown.remaining
    local duration = cooldown.duration
    if not finite(remaining) or remaining <= 0 then return false end
    if not finite(duration) or duration <= 0 then return false end
    if remaining > duration then return false end
    if type(E._visible_rows) ~= "table" or E._visible_rows[4] ~= true then return false end
    local row = type(E._rows) == "table" and E._rows[4] or nil
    if not row or row._verified ~= true or not row._value or not row._root then return false end
    local root_status, row_visible = safe_call(row._root, "visible")
    if root_status ~= CALL_OK or row_visible ~= true then return false end
    local text_status, text = safe_call(row._value, "text")
    if text_status ~= CALL_OK or text ~= expected_text then return false end
    local progress = math.min(1, math.max(0, 1 - remaining / duration))
    if not finite(row._progress) or math.abs(row._progress - progress) > 0.02 then return false end
    local reveal = row._recharge_reveal
    if not reveal or not panel_alive(reveal) then return false end
    local parent_status, reveal_parent = safe_call(reveal, "parent")
    if parent_status ~= CALL_OK or reveal_parent ~= row._root then return false end
    local layer_status, layer = safe_call(reveal, "layer")
    if layer_status ~= CALL_OK or not finite(layer) or math.abs(layer - 1) > 0.01 then return false end
    local visible_status, reveal_visible = safe_call(reveal, "visible")
    if visible_status ~= CALL_OK or reveal_visible ~= true then return false end
    local row_w_status, row_w = safe_call(row._root, "w")
    local row_h_status, row_h = safe_call(row._root, "h")
    if row_w_status ~= CALL_OK or row_h_status ~= CALL_OK then return false end
    if not finite(row_w) or not finite(row_h) then return false end
    local rx_status, rx = safe_call(reveal, "x")
    local ry_status, ry = safe_call(reveal, "y")
    local rw_status, rw = safe_call(reveal, "w")
    local rh_status, rh = safe_call(reveal, "h")
    if rx_status ~= CALL_OK or ry_status ~= CALL_OK
        or rw_status ~= CALL_OK or rh_status ~= CALL_OK then return false end
    if not finite(rx) or not finite(ry) or not finite(rw) or not finite(rh) then return false end
    if math.abs(rx) > 0.05 or math.abs(ry - row_h * (1 - progress)) > 0.05 then return false end
    if math.abs(rw - row_w) > 0.05 or math.abs(rh - row_h * progress) > 0.05 then return false end
    return true
end

local function h5_equipment_cooldown_ok(E)
    if not E or type(E.verify) ~= "function" or type(E.get_snapshot) ~= "function" then return false end
    if E._player_manager ~= (managers and managers.player) then return false end
    local local_peer_id = h5_local_peer_id()
    if local_peer_id == nil or E._peer_id ~= local_peer_id then return false end
    local snap_ok, snap = pcall(E.get_snapshot, E, "cooldown")
    if not snap_ok or type(snap) ~= "table" then return false end
    if snap.source_known ~= true or snap.unsupported == true then return false end
    if snap.source_generation ~= E._source_generation then return false end
    local projectile = snap.projectile
    if type(projectile) ~= "table" then return false end
    if type(projectile.projectile_id) ~= "string" or projectile.projectile_id == "" then return false end
    if projectile.kind ~= "ability" and projectile.kind ~= "throwable" then return false end
    if not (projectile.charges and projectile.charges.known == true) then return false end
    local cooldown = snap.cooldown
    if type(cooldown) ~= "table" or cooldown.known ~= true or cooldown.active ~= true then return false end
    if not finite(cooldown.remaining) or cooldown.remaining <= 0 then return false end
    if cooldown.integrated == true then
        if not h5_equipment_integrated_row_ok(E, cooldown, projectile.charges) then return false end
    else
        if type(E._visible_rows) ~= "table" or E._visible_rows[5] ~= true then return false end
        local row = type(E._rows) == "table" and E._rows[5] or nil
        if not row or row._verified ~= true or not row._label or not row._root then return false end
        local root_status, row_visible = safe_call(row._root, "visible")
        if root_status ~= CALL_OK or row_visible ~= true then return false end
        local expected_text = E._texts and E._texts.cooldown or "RECHARGE"
        local text_status, text = safe_call(row._label, "text")
        if text_status ~= CALL_OK or text ~= expected_text then return false end
    end
    local verify_ok, verified = pcall(E.verify, E)
    if not verify_ok or verified ~= true then return false end
    return true
end

local function h5_equipment_grenade_flash_ok(E, mgr)
    if not E or type(E._verify_grenade_flash) ~= "function" then return false, nil end
    if E._grenade_flash_ok ~= true then return false, nil end
    local source = E._grenade_flash_source
    if type(source) ~= "table" then return false, nil end
    if source.manager ~= mgr then return false, nil end
    if type(source.targets) ~= "table" or #source.targets ~= 2 then return false, nil end
    if type(source.bases) ~= "table" or #source.bases ~= 2 then return false, nil end
    local verify_ok, verified = pcall(E._verify_grenade_flash, E)
    if not verify_ok or verified ~= true then return false, nil end
    return true, source
end

local H5_CREW_KEYS = {"crew_1", "crew_2", "crew_3"}
local H5_CREW_PUBLICATIONS = {"deployable", "cable_ties", "grenade"}
local H5_CREW_WEAPONS = {"secondary_weapon_panel", "primary_weapon_panel"}
local H5_CREW_CHANNELS = {
    carry = {"bag", "value", "bg"},
    {"revive_panel", "downs", H5_REVIVE_LEAVES},
    {"deployable_equipment_panel", "deployable", H5_EQUIP_DEPLOY_LEAVES},
    {"cable_ties_panel", "cables", H5_EQUIP_TIES_LEAVES},
    {"grenades_panel", "projectile", H5_EQUIP_GREN_LEAVES},
}

local function h5_append_crew_targets(targets, parent, names)
    if not parent then return end
    for _, name in ipairs(names) do
        local leaf = h5_child(parent, name)
        if leaf then targets[#targets + 1] = leaf end
    end
end

local function h5_collect_crew_targets(entry_panel, current, shown, scratch, card)
    local targets = scratch or {}
    if current.name and shown.name then h5_append_crew_targets(targets, entry_panel, H5_PLAYER_ID_LEAVES) end
    local health = current.health and shown.health
    local armor = current.armor and shown.armor
    local ammo = not current.ai and ((current.ammo1 and shown.ammo1) or (current.ammo2 and shown.ammo2))
    -- Name-only coverage lives outside player. Resolve the subtree lazily,
    -- including when the first covered item is an equipment channel.
    local player
    if health or armor or ammo then
        player = h5_child(entry_panel, "player")
        if not player then return targets end
    end
    local radial = (health or armor) and h5_child(player, "radial_health_panel")
    if radial then
        if health then
            local leaf = h5_child(radial, "radial_health")
            if leaf then targets[#targets + 1] = leaf end
        end
        if armor then
            local leaf = h5_child(radial, "radial_shield")
            if leaf then targets[#targets + 1] = leaf end
        end
        if health and (current.ai or armor) then
            local leaf = h5_child(radial, "radial_bg")
            if leaf then targets[#targets + 1] = leaf end
        end
    end
    if not current.ai then
        local weapons = ammo and h5_child(player, "weapons_panel")
        if weapons then
            for i = 1, 2 do
                local key = i == 1 and "ammo1" or "ammo2"
                if current[key] and shown[key] then
                    local weapon = h5_child(weapons, H5_CREW_WEAPONS[i])
                    h5_append_crew_targets(targets, weapon, H5_WEAPON_BG_LEAVES)
                    local selector = weapon and h5_child(weapon, H5_WEAPON_SEL_BITMAP)
                    local bitmap = selector and h5_child(selector, H5_WEAPON_SEL_BITMAP)
                    if bitmap then targets[#targets + 1] = bitmap end
                end
            end
        end
        for _, channel in ipairs(H5_CREW_CHANNELS) do
            if current[channel[2]] and shown[channel[2]] then
                player = player or h5_child(entry_panel, "player")
                if not player then return targets end
                h5_append_crew_targets(targets, h5_child(player, channel[1]), channel[3])
            end
        end
        -- Suppress only the exact stock carry leaves when the owned peer badge is
        -- currently certified. The carry_panel itself and any sibling stay native.
        local carry = kyohud.hud.carry
        if type(card) == "table" and carry and type(carry.peer_badge_certified) == "function"
            and carry:peer_badge_certified(card) then
            player = h5_child_verified(entry_panel, "player")
            local carry_panel = player and h5_child_verified(player, "carry_panel")
            if carry_panel then
                for _, name in ipairs(H5_CREW_CHANNELS.carry) do
                    local leaf = h5_child_verified(carry_panel, name)
                    if leaf then targets[#targets + 1] = leaf end
                end
            end
        end
    end
    return targets
end

local function h5_same_targets(a, b)
    if a == b then return true end
    if not a or not b then return false end
    if #a ~= #b then return false end
    for i = 1, #a do
        if a[i] ~= b[i] then return false end
    end
    return true
end

function RT:_h5_group_holds_visible(group_key, obj)
    if type(group_key) ~= "string" or obj == nil then return false end
    local state = self._h5_groups and self._h5_groups[group_key]
    if not state or state._release_pending or state.property ~= "visible" then return false end
    if type(state.targets) ~= "table" then return false end
    local target = false
    for i = 1, #state.targets do
        if state.targets[i] == obj then target = true; break end
    end
    if not target then return false end
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv._entries) ~= "table" then return false end
    if type(nv._holds_hidden_visible) == "function" then
        return nv:_holds_hidden_visible(state.owner, state.generation, obj)
    end
    -- Older visibility services do not expose the indexed lookup.
    for _, entry in ipairs(nv._entries) do
        if entry.object == obj and entry.property == "visible"
            and entry.owner == state.owner and entry.generation == state.generation then
            return entry.old_value == true and entry.applied_value == false
        end
    end
    return false
end

local function h5_cooldown_handoff_keep(rt, E, mgr, entry_panel, e_ok, e_vis, flash_source)
    local state = rt._h5_groups and rt._h5_groups[H5_COOLDOWN_GROUP]
    if not state then return false end
    local base = nil
    if type(state.targets) == "table" and #state.targets == 1 then
        base = state.targets[1]
    end
    local function trace(reason, handoff_eligible)
        if not E or type(E._grenade_flash_trace_ready) ~= "function" then return end
        if not E:_grenade_flash_trace_ready("cooldown_handoff", reason) then return end
        local visible_text, progress_text = "unknown", "unknown"
        if base then
            local v_ok, visible = safe_call(base, "visible")
            if v_ok == CALL_OK and (visible == true or visible == false) then
                visible_text = tostring(visible)
            end
            local r_ok, progress = pcall(function() return base:color().r end)
            if r_ok and finite(progress) then
                progress_text = string.format("%.17g", progress)
            end
        end
        E:_trace_grenade_flash("cooldown_handoff", reason,
            "native_progress_r=" .. progress_text
            .. " base_visible=" .. visible_text
            .. " handoff_eligible=" .. (handoff_eligible and "true" or "false"))
    end
    local function fail(reason)
        if state._cooldown_handoff == true then
            trace(reason, false)
            state._cooldown_handoff = nil
        end
        return false
    end
    if not base then return fail("coverage_lost") end
    if e_ok ~= true or e_vis ~= true then return fail("coverage_lost") end
    if not E or E._manager ~= mgr or E._hud_manager ~= mgr then
        return fail("coverage_lost")
    end
    if type(flash_source) ~= "table" or flash_source.event_mode ~= true then
        return fail("coverage_lost")
    end
    local bases = flash_source.bases
    local targets = flash_source.targets
    if type(bases) ~= "table" or #bases ~= 2 or bases[1] ~= base
        or type(targets) ~= "table" or #targets ~= 2 then
        return fail("coverage_lost")
    end
    local cooldown_targets = h5_collect_cooldown_targets(entry_panel)
    if #cooldown_targets ~= 1 or cooldown_targets[1] ~= base then
        return fail("coverage_lost")
    end
    if state.manager ~= mgr or state.entry_panel ~= entry_panel
        or state.root_gen ~= rt._generation
        or (state.property or "alpha") ~= "visible"
        or state._release_pending then
        return fail("coverage_lost")
    end
    local visible_ok, visible = safe_call(base, "visible")
    if visible_ok ~= CALL_OK or visible ~= false then
        return fail("coverage_lost")
    end
    if rt:_h5_group_holds_visible(H5_COOLDOWN_GROUP, base) ~= true then
        return fail("coverage_lost")
    end
    local color_ok, progress, green, blue, tint = pcall(function()
        local color = base:color()
        return color.r, color.g, color.b, color.a
    end)
    if color_ok ~= true or not finite(progress) then
        return fail("coverage_lost")
    end
    if progress == 0 then return fail("native_reset") end
    if progress < 0 or progress > 1
        or not finite(green) or math.abs(green - 1) > .001
        or not finite(blue) or math.abs(blue - 1) > .001
        or not finite(tint) or math.abs(tint - .5) > .001 then
        return fail("coverage_lost")
    end
    local alpha_ok, base_alpha = pcall(function() return base:alpha() end)
    if alpha_ok ~= true or not finite(base_alpha) or base_alpha <= 0 then
        return fail("coverage_lost")
    end
    local flash_state = rt._h5_groups and rt._h5_groups[H5_FLASH_GROUP]
    if not flash_state or flash_state._release_pending
        or (flash_state.property or "alpha") ~= "visible"
        or not h5_same_targets(flash_state.targets, targets) then
        return fail("coverage_lost")
    end
    for i = 1, 2 do
        local ghost = targets[i]
        if not panel_alive(ghost) then return fail("coverage_lost") end
        local ghost_ok, ghost_visible = safe_call(ghost, "visible")
        if ghost_ok ~= CALL_OK or ghost_visible ~= false then
            return fail("coverage_lost")
        end
        if rt:_h5_group_holds_visible(H5_FLASH_GROUP, ghost) ~= true then
            return fail("coverage_lost")
        end
    end
    local verify_ok, verified = pcall(E.verify, E)
    if verify_ok ~= true or verified ~= true then return fail("coverage_lost") end
    local flash_verify_ok, flash_verified = pcall(E._verify_grenade_flash, E)
    if flash_verify_ok ~= true or flash_verified ~= true then
        return fail("coverage_lost")
    end
    local snap_ok, snap = pcall(E.get_snapshot, E)
    if snap_ok ~= true or type(snap) ~= "table" or snap.source_known ~= true
        or snap.unsupported == true then
        return fail("coverage_lost")
    end
    local cooldown = snap.cooldown
    if type(cooldown) ~= "table" or cooldown.known ~= true
        or cooldown.active == true then
        return fail("coverage_lost")
    end
    local event = E._grenade_flash_event
    if type(event) ~= "table" or event.invalid == true
        or event.expired == true then
        return fail("coverage_lost")
    end
    local fresh_ok, fresh = pcall(E._read_grenade_flash_event_source, E, snap)
    if fresh_ok ~= true or type(fresh) ~= "table" or fresh.event_mode ~= true
        or type(fresh.bases) ~= "table" or fresh.bases[1] ~= base
        or not h5_same_targets(fresh.targets, targets) then
        return fail("coverage_lost")
    end
    state._cooldown_handoff = true
    trace("held", true)
    return true
end

local function h5_flash_bounds(panel)
    local ok, x, y, w, h = pcall(read_shape, panel)
    if not ok then return nil end
    if not finite(x) or not finite(y) or not finite(w) or not finite(h) then return nil end
    return x, y, w, h
end

local function h5_flash_trace_bool(value)
    if value == true then return "true" end
    if value == false then return "false" end
    return "unknown"
end

local function h5_flash_lease_detail(rt, group_gen, targets, visible, held, failure, E,
    owned_root_visible, owned_flash_ok, fallback_phase)
    local detail = "groupgen="
        .. (finite(group_gen) and string.format("%.17g", group_gen) or "unknown")
        .. " failure=" .. tostring(failure or "none")
    for i = 1, 2 do
        local ghost = type(targets) == "table" and targets[i] or nil
        local vis = visible and visible[i]
        local hold = held and held[i]
        local vis_from = vis == nil and fallback_phase or "acquisition_readback"
        local held_from = hold == nil and fallback_phase or "acquisition_readback"
        if ghost ~= nil and vis == nil then
            local vs, actual = safe_call(ghost, "visible")
            if vs == CALL_OK and (actual == true or actual == false) then
                vis = actual
            end
        end
        if ghost ~= nil and hold == nil then
            local vs, actual = safe_call(ghost, "visible")
            if vs == CALL_OK and actual == false then
                local ok_held, value = pcall(rt._h5_group_holds_visible, rt,
                    H5_FLASH_GROUP, ghost)
                hold = ok_held and value == true
            else
                hold = false
            end
        end
        detail = detail .. " ghost" .. i .. "_visible=" .. h5_flash_trace_bool(vis)
            .. " ghost" .. i .. "_visible_observation=" .. tostring(vis_from)
            .. " ghost" .. i .. "_held=" .. h5_flash_trace_bool(hold)
            .. " ghost" .. i .. "_held_observation=" .. tostring(held_from)
    end
    if E then
        local owned_value = owned_flash_ok
        if owned_value == nil then owned_value = E._grenade_flash_ok end
        detail = detail .. " owned_ok=" .. h5_flash_trace_bool(owned_value)
            .. " owned_root_visible=" .. h5_flash_trace_bool(owned_root_visible)
            .. " owned_source=" .. tostring(type(E._grenade_flash_source) == "table")
        local row = type(E._rows) == "table" and E._rows[4] or nil
        if row then
            detail = detail .. " flash_active=" .. h5_flash_trace_bool(row._flash_active)
        end
    end
    return detail
end

-- Terminal completion is only recognized when both exact leased ghosts are
-- alpha 0 at the baseline geometry and native has written visible=false. This
-- rewrites only this group's held restore intent before release; a timeout or a
-- bare lease value never qualifies.
local function h5_flash_terminal(state)
    local source = state and state.flash_source
    if type(source) ~= "table" then return false end
    local parent = source.parent
    local targets = state.targets
    local bases = source.bases
    local ghost_names = source.ghost_names
    local base_names = source.base_names
    if not panel_alive(parent) or type(targets) ~= "table" or #targets ~= 2
        or type(bases) ~= "table" or #bases ~= 2
        or type(ghost_names) ~= "table" or #ghost_names ~= 2
        or type(base_names) ~= "table" or #base_names ~= 2 then return false end
    for i = 1, 2 do
        local ghost = targets[i]
        local base = bases[i]
        if not panel_alive(ghost) or not panel_alive(base) then return false end
        local gps, ghost_parent = safe_call(ghost, "parent")
        local bps, base_parent = safe_call(base, "parent")
        if gps ~= CALL_OK or ghost_parent ~= parent
            or bps ~= CALL_OK or base_parent ~= parent then return false end
        local gcs, ghost_child = safe_call(parent, "child", ghost_names[i])
        local bcs, base_child = safe_call(parent, "child", base_names[i])
        if gcs ~= CALL_OK or ghost_child ~= ghost
            or bcs ~= CALL_OK or base_child ~= base then return false end
        local vs, visible = safe_call(ghost, "visible")
        local as, alpha = safe_call(ghost, "alpha")
        if vs ~= CALL_OK or visible ~= false
            or as ~= CALL_OK or not finite(alpha) then
            return false
        end
        local cs, color = safe_call(ghost, "color")
        if cs ~= CALL_OK or color == nil then return false end
        if not finite(color.r) or math.abs(color.r - 1) > 0.001
            or not finite(color.g) or math.abs(color.g - 1) > 0.001
            or not finite(color.b) or math.abs(color.b - 1) > 0.001 then
            return false
        end
        if not finite(color.a) or math.abs(color.a) > 0.0001 then return false end
        local gx, gy, gw, gh = h5_flash_bounds(ghost)
        local bx, by, bw, bh = h5_flash_bounds(base)
        if gx == nil or bx == nil then return false end
        if math.abs(gx - bx) > 0.05 or math.abs(gy - by) > 0.05
            or math.abs(gw - bw) > 0.05 or math.abs(gh - bh) > 0.05 then
            return false
        end
    end
    return true
end

local function h5_reconcile_flash_terminal(state)
    if not state or state.property ~= "visible" then return end
    if not h5_flash_terminal(state) then return end
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv._entries) ~= "table" then return end
    for _, entry in ipairs(nv._entries) do
        if entry.owner == state.owner and entry.generation == state.generation
            and entry.property == "visible" and entry.old_value == true then
            for i = 1, #state.targets do
                if entry.object == state.targets[i] then
                    entry.old_value = false
                    break
                end
            end
        end
    end
end

local function h5_group_pending(nv, owner, generation)
    if not nv or not nv._entries then return false end
    for _, entry in pairs(nv._entries) do
        if type(entry) == "table" and entry.owner == owner and entry.generation == generation then
            return true
        end
    end
    return false
end

-- Private unique sentinel returned by _h5_acquire_group exclusively on the
-- h5_consume_sync_receipt readback path (the branch that proves the lease
-- without writing). Identity-compare only; never persisted or cached.
local H5_SYNC_RECEIPT_OK = {}

-- Consume the seam's single-use sync receipt only while the canonical NV
-- ledger still proves the exact lease ready() just validated. Any mismatch
-- discards the receipt and the caller falls through to the original strict
-- nv:acquire path, so a foreign alpha or owner change is never laundered.
local function h5_consume_sync_receipt(rt, group_key, old, property, value, nv)
    local receipt = rt._perk_sync_receipt
    if receipt == nil then return false end
    rt._perk_sync_receipt = nil
    if type(receipt) ~= "table" then return false end
    if group_key ~= H5_LOCAL_MANIAC_GROUP and group_key ~= "local_p_absorption" then
        return false
    end
    if type(nv) ~= "table" or type(nv._entries) ~= "table"
        or type(nv._get_entry_index) ~= "function"
        or type(nv._read_value) ~= "function"
        or type(nv._is_allowed) ~= "function" then
        return false
    end
    if receipt.group_key ~= group_key or receipt.state ~= old
        or receipt.owner ~= old.owner or receipt.generation ~= old.generation
        or receipt.property ~= property then
        return false
    end
    if receipt.entries ~= nv._entries or receipt.count ~= #nv._entries then
        return false
    end
    local records = receipt.records
    local requests = old.requests
    if type(records) ~= "table" or type(requests) ~= "table"
        or #records ~= #requests or #records == 0 then
        return false
    end
    local index = nv:_get_entry_index()
    local by_property = index[property]
    if not by_property then return false end
    for i, req in ipairs(requests) do
        local leaf = req.id
        if req.property ~= property or req.value ~= value then return false end
        if not nv:_is_allowed(leaf, property) then return false end
        -- Exact NV liveness policy: a successful alive() call must report true;
        -- a missing or throwing alive() keeps NV's permissive fallback.
        if type(alive) == "function" then
            local alive_ok, is_alive = pcall(alive, leaf)
            if alive_ok and is_alive ~= true then return false end
        end
        local actual, read_err = nv:_read_value(leaf, property)
        if read_err or actual ~= value then return false end
        local record = by_property[leaf]
        if record == nil or record ~= records[i]
            or record.object ~= leaf or record.property ~= property
            or record.owner ~= old.owner or record.generation ~= old.generation
            or record.applied_value ~= value then
            return false
        end
        if nv._entries[index.positions[record]] ~= record then return false end
    end
    return true
end

function RT:_h5_release_group(group_key)
    local state = self._h5_groups and self._h5_groups[group_key]
    if not state then return true end
    local stamp = (state.recharge_card or state.crew_clock) and self._residual_probe and self:_residual_stamp()
    if state.recharge_card then
        pcall(state.recharge_card.hide_recharge, state.recharge_card)
    end
    -- Any real release (or failed acquisition, which funnels here) invalidates
    -- the coordination memo so the next pass re-collects fresh targets instead
    -- of reusing a cached leaf set that may contain a dead primitive.
    self._h5_coord_cache = nil
    if group_key == H5_FLASH_GROUP then h5_reconcile_flash_terminal(state) end
    local nv = kyohud.hud.native_visibility
    if state.generation > 0 and nv and type(nv.release) == "function" then
        nv:release(state.owner, state.generation)
    end
    if h5_group_pending(nv, state.owner, state.generation) then
        state._release_pending = true
        if stamp then self:_residual_record("crew_transient_release", stamp) end
        return false
    end
    local added = state.added
    if added and nv and nv._whitelist then
        for leaf, previous in pairs(added) do
            local allowed = nv._whitelist[leaf]
            if allowed then
                local property = previous.property
                if property == nil then
                    property = "alpha"
                    allowed[property] = previous.alpha
                else
                    allowed[property] = previous.allowed
                end
                if not next(allowed) then
                    nv._whitelist[leaf] = nil
                end
            end
        end
    end
    self._h5_groups[group_key] = nil
    if stamp then self:_residual_record("crew_transient_release", stamp) end
    if group_key == H5_HACKER_ACTIVE_GROUP then
        self._hacker_active_binding = nil
    end
    return true
end

-- Release alone must not make a foreign alpha eligible on the next frame.
function RT:_local_radial_refusal(state, leaf, name)
    if not self._h5_groups or self._h5_groups.local_p_p ~= state then return end
    if leaf then
        self._local_radial_conflict = {leaf = leaf, name = name, generation = state.root_gen}
    end
    self:_h5_release_group("local_p_p")
    local P = kyohud.hud.player
    if P then safe_call(P._root, "set_visible", false) end
    self:_release_delayed_replacement(false)
end

function RT:_h5_acquire_group(group_key, targets, source_id, property)
    property = property or "alpha"
    if property ~= "alpha" and property ~= "visible" then return end
    if property == "visible" and H5_VISIBLE_GROUPS[group_key] ~= true then return end
    local value = 0
    if property == "visible" then
        value = false
    end
    if not targets or #targets == 0 then return end
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv.acquire) ~= "function" then return end
    local old = self._h5_groups and self._h5_groups[group_key]
    if old then
        local same_source = h5_same_targets(old.targets, targets)
            and old.entry_panel == source_id.entry_panel
            and old.manager == source_id.manager
            and old.root_gen == source_id.root_gen
            and (old.property or "alpha") == property
        if same_source then
            if group_key == H5_FLASH_GROUP then old.flash_source = source_id end
            -- Only a local HUDTeammate is covered by the color adapters.
            -- Once identified, losing its fields must not turn a conflict
            -- into an ordinary H5 release/requalification on this group.
            if group_key == "local_p_p" and source_id.local_radial_writer then old.local_radial_writer = true end
            if not old._release_pending then
                if h5_consume_sync_receipt(self, group_key, old, property, value, nv) then
                    return H5_SYNC_RECEIPT_OK
                end
                local ok = nv:acquire(old.owner, old.generation, old.requests)
                if not ok then
                    if group_key == "local_p_p" and old.local_radial_writer then
                        local player = h5_child_verified(old.entry_panel, "player")
                        local radial = player and h5_child_verified(player, "radial_health_panel")
                        for _, name in ipairs(H5_RADIAL_LEAVES) do
                            local leaf = radial and h5_child_verified(radial, name)
                            if leaf and nv:_held_native_alpha(old.owner, old.generation, leaf) ~= nil then
                                local _, alpha = safe_call(leaf, "alpha")
                                if finite(alpha) and alpha ~= 0 then
                                    return self:_local_radial_refusal(old, leaf, name)
                                end
                            end
                        end
                    end
                    self:_h5_release_group(group_key)
                end
                return
            end
        end
        if old._release_pending then
            old._source_changed = true
            return
        end
        local released = self:_h5_release_group(group_key)
        if not released then
            old = self._h5_groups and self._h5_groups[group_key]
            if old then old._source_changed = true end
            return
        end
    end
    self._h5_groups = self._h5_groups or {}
    self._h5_generation = self._h5_generation + 1
    local new_gen = self._h5_generation
    local owner = self._h5_owner .. "_" .. group_key
    local requests = {}
    local added = {}
    for i, leaf in ipairs(targets) do
        if nv._whitelist then
            local allowed = nv._whitelist[leaf]
            if not allowed then allowed = {}; nv._whitelist[leaf] = allowed end
            if allowed[property] ~= true then
                added[leaf] = {property = property, allowed = allowed[property]}
                allowed[property] = true
            end
        end
        requests[i] = {id = leaf, property = property, value = value}
    end
    local state = {
        owner = owner,
        generation = new_gen,
        targets = targets,
        entry_panel = source_id.entry_panel,
        manager = source_id.manager,
        root_gen = source_id.root_gen,
        property = property,
        added = added,
        requests = requests,
        local_radial_writer = group_key == "local_p_p" and source_id.local_radial_writer,
        flash_source = group_key == H5_FLASH_GROUP and source_id or nil,
    }
    self._h5_groups[group_key] = state
    local ok = nv:acquire(owner, new_gen, requests)
    if ok then
        return
    end
    self:_h5_release_group(group_key)
end

-- Opt-in residual phase probe: time the real native H5 group acquisition only.
-- The wrapper is reinstalled after each fresh definition and never wraps twice.
if RT._h5_acquire_group ~= RT._residual_h5_acquire_wrapper then
    local raw_acquire_group = RT._h5_acquire_group
    local function h5_acquire_phase(group_key)
        if type(group_key) ~= "string" then return nil end
        if group_key:sub(1, 6) == "local_" then return "player_native_acquire" end
        if group_key:sub(1, 5) == "crew_" then return "crew_native_acquire" end
        return nil
    end
    local wrapped = function(self, group_key, targets, source_id, property)
        local probe = self._residual_probe
        if not probe or probe.done or not probe.active then
            return raw_acquire_group(self, group_key, targets, source_id, property)
        end
        local phase = h5_acquire_phase(group_key)
        local start
        if phase ~= nil and type(self._residual_stamp) == "function" then
            start = self:_residual_stamp()
        end
        local result = raw_acquire_group(self, group_key, targets, source_id, property)
        if phase ~= nil and start ~= nil and type(self._residual_record) == "function" then
            self:_residual_record(phase, start)
        end
        if result ~= nil then return result end
    end
    RT._residual_h5_acquire_wrapper = wrapped
    RT._h5_acquire_group = wrapped
end

-- Called only inside a protected reader. Match safe_call's method contract.
local function live_scalar(obj, key)
    local method = obj[key]
    if type(method) ~= "function" then return nil end
    return (method(obj))
end

local function df_bounds(prim)
    if not prim or not panel_alive(prim) then return nil end
    local ok, x, y, w, h = pcall(read_shape, prim)
    if not ok then return nil end
    if not finite(x) or not finite(y) or not finite(w) or not finite(h) then return nil end
    return x, y, w, h
end

local function df_shape_matches(prim, x, y, w, h, tol)
    local ax, ay, aw, ah = df_bounds(prim)
    if ax == nil then return false end
    if tol == nil then tol = 0.51 end
    return math.abs(ax - x) <= tol and math.abs(ay - y) <= tol
        and math.abs(aw - w) <= tol and math.abs(ah - h) <= tol
end

local DF_IDLE_TOLERANCE = 0.001

local function df_read_edge(edge, expected_alpha, idle_strict)
    local layer = live_scalar(edge, "layer")
    if not finite(layer) or math.abs(layer - DAMAGE_FEEDBACK_EDGE_LAYER) > 0.01 then return false end
    if live_scalar(edge, "visible") ~= true then return false end
    local color = live_scalar(edge, "color")
    if not color then return false end
    local red = color.r
    if not finite(red) or math.abs(red - 1) > 0.001 then return false end
    local green = color.g
    if not finite(green) or math.abs(green) > 0.001 then return false end
    local blue = color.b
    if not finite(blue) or math.abs(blue) > 0.001 then return false end
    local alpha = live_scalar(edge, "alpha")
    if not finite(alpha) then return false end
    if idle_strict then return alpha == 0 end
    return math.abs(alpha - expected_alpha) <= 0.001
end

local function df_edge_ok(root, edge, name, sx, sy, sw, sh, expected_alpha, idle_strict)
    if not idle_strict then
        if not edge or not panel_alive(edge) then return false end
        local ps, parent = safe_call(edge, "parent")
        if ps ~= CALL_OK or parent ~= root then return false end
        local cs, child = safe_call(root, "child", name)
        if cs ~= CALL_OK or child ~= edge then return false end
    end
    if not df_shape_matches(edge, sx, sy, sw, sh, idle_strict and DF_IDLE_TOLERANCE or nil) then return false end
    local ok, valid = pcall(df_read_edge, edge, expected_alpha, idle_strict)
    return ok and valid
end

local function df_root_ok(P, root, x, y, w, h, expected_alpha, idle_strict)
    if not idle_strict then
        if not root or not panel_alive(root) then return false end
        local ps, parent = safe_call(root, "parent")
        if ps ~= CALL_OK or parent ~= P._root then return false end
        local cs, child = safe_call(P._root, "child", DAMAGE_FEEDBACK_ROOT_NAME)
        if cs ~= CALL_OK or child ~= root then return false end
    end
    if not df_shape_matches(root, x, y, w, h, idle_strict and DF_IDLE_TOLERANCE or nil) then return false end
    local ls, layer = safe_call(root, "layer")
    if ls ~= CALL_OK or not finite(layer)
        or math.abs(layer - DAMAGE_FEEDBACK_ROOT_LAYER) > 0.01 then return false end
    local vs, visible = safe_call(root, "visible")
    if vs ~= CALL_OK or visible ~= (expected_alpha > 0) then return false end
    return true
end

local function df_edge_shape(i, w, h, thickness)
    if i == 1 then
        return 0, 0, w, thickness
    elseif i == 2 then
        return 0, h - thickness, w, thickness
    elseif i == 3 then
        return 0, 0, thickness, h
    else
        return w - thickness, 0, thickness, h
    end
end

local function df_idle_clean(P, root, edges, bx, by, bw, bh, thickness, expected_alpha)
    if not root then return false end
    if not df_root_ok(P, root, bx, by, bw, bh, expected_alpha, true) then return false end
    for i = 1, 4 do
        local edge = edges[i]
        if not edge then return false end
        local sx, sy, sw, sh = df_edge_shape(i, bw, bh, thickness)
        if not df_edge_ok(root, edge, DAMAGE_FEEDBACK_EDGE_NAMES[i], sx, sy, sw, sh, expected_alpha, true) then return false end
    end
    return true
end

local function damage_feedback_hide_owned()
    local P = kyohud.hud.player
    local feedback = P and P._damage_feedback
    local root = feedback and feedback.root
    if root and panel_alive(root) then
        safe_call(root, "set_visible", false)
    end
end

-- The three exposure walks share this native chain, but each original
-- alpha product starts at its own node and covers at most NATIVE_DEPTH parents.
local function df_native_exposed(entry_panel, player, radial)
    local current = radial
    local radial_alpha, player_alpha, entry_alpha = 1, 1, 1
    for depth = 0, NATIVE_DEPTH + 2 do
        if not panel_alive(current) then return false end
        local vs, visible = safe_call(current, "visible")
        if vs ~= CALL_OK or visible ~= true then return false end
        local als, alpha = safe_call(current, "alpha")
        if als ~= CALL_OK or not finite(alpha) or alpha <= 0 then return false end
        if depth <= NATIVE_DEPTH then
            radial_alpha = radial_alpha * alpha
            if not finite(radial_alpha) or radial_alpha <= 0 then return false end
        end
        if depth >= 1 and depth <= NATIVE_DEPTH + 1 then
            player_alpha = player_alpha * alpha
            if not finite(player_alpha) or player_alpha <= 0 then return false end
        end
        if depth >= 2 then
            entry_alpha = entry_alpha * alpha
            if not finite(entry_alpha) or entry_alpha <= 0 then return false end
        end
        if depth == NATIVE_DEPTH + 2 then return true end
        local ps, parent = safe_call(current, "parent")
        if ps ~= CALL_OK then return false end
        if (depth == 0 and parent ~= player) or (depth == 1 and parent ~= entry_panel) then
            return false
        end
        if not parent then return true end
        current = parent
    end
    return false
end

local function df_release(self, handled_keys)
    damage_feedback_hide_owned()
    self:_h5_release_group(H5_DAMAGE_GROUP)
    handled_keys[H5_DAMAGE_GROUP] = true
end

function RT:_sync_damage_feedback(p_ok, p_vis, mgr, entry, handled_keys)
    local P = kyohud.hud.player
    if not P or not P._root or not panel_alive(P._root) then df_release(self, handled_keys); return end
    if not (p_ok and p_vis) then df_release(self, handled_keys); return end
    if type(entry) ~= "table" or entry._ai == true then df_release(self, handled_keys); return end
    local panels = mgr and mgr._teammate_panels
    if type(panels) ~= "table" or panels[h5_player_slot()] ~= entry then df_release(self, handled_keys); return end
    local entry_panel = entry._panel
    if not entry_panel or not panel_alive(entry_panel) then df_release(self, handled_keys); return end
    local player = h5_child_verified(entry_panel, "player")
    if not player then df_release(self, handled_keys); return end
    local radial = h5_child_verified(player, "radial_health_panel")
    if not radial then df_release(self, handled_keys); return end
    local indicator = h5_child_verified(radial, "damage_indicator")
    if not indicator then df_release(self, handled_keys); return end
    local capturing = self._residual_probe and not self._residual_probe.done
        and self._residual_probe.active
        and type(self._residual_record) == "function"
    local exposure_start = capturing and self:_residual_stamp() or nil
    local exposed = df_native_exposed(entry_panel, player, radial)
    if exposure_start ~= nil then self:_residual_record("damage_feedback_exposure", exposure_start) end
    if not exposed then df_release(self, handled_keys); return end
    local als, native_alpha = safe_call(indicator, "alpha")
    if als ~= CALL_OK or not finite(native_alpha)
        or native_alpha < 0 or native_alpha > 1 then df_release(self, handled_keys); return end
    if type(P.verify) ~= "function" then df_release(self, handled_keys); return end
    local verify_start
    if capturing then verify_start = self:_residual_stamp() end
    local verify_ok, verified = pcall(P.verify, P)
    if capturing and verify_start ~= nil then
        self:_residual_record("damage_feedback_verify", verify_start)
    end
    if not verify_ok or verified ~= true then df_release(self, handled_keys); return end
    local gauge = P._gauge
    local gauge_root = gauge and gauge.root
    local gps, gauge_parent = safe_call(gauge_root, "parent")
    if gps ~= CALL_OK or gauge_parent ~= P._root then df_release(self, handled_keys); return end
    local gx, gy, gw, gh = df_bounds(gauge_root)
    if not gx or gw <= 0 or gh <= 0 then df_release(self, handled_keys); return end
    local armor_bg = gauge._armor_track_poly or gauge._armor_bg
    if not armor_bg or not panel_alive(armor_bg) then df_release(self, handled_keys); return end
    local aps, armor_parent = safe_call(armor_bg, "parent")
    if aps ~= CALL_OK or armor_parent ~= gauge_root then df_release(self, handled_keys); return end
    local ax, ay, aw, ah = df_bounds(armor_bg)
    if not ax or aw <= 0 or ah <= 0 then df_release(self, handled_keys); return end
    local bx = gx + ax
    local by = gy + ay
    local bw = aw
    local bh = ah
    local rws, root_w = safe_call(P._root, "w")
    if rws ~= CALL_OK or not finite(root_w) or root_w <= 0 then df_release(self, handled_keys); return end
    local thickness = math.min(DAMAGE_FEEDBACK_THICKNESS * P._layout_cache.e, bh / 3)
    if thickness <= 0 or thickness > bw or thickness > bh then df_release(self, handled_keys); return end
    local expected_alpha = native_alpha * DAMAGE_FEEDBACK_ALPHA_FACTOR
    local feedback = P._damage_feedback
    local root = feedback and feedback.root
    local edges = feedback and feedback.edges
    local reusable = false
    if root and type(edges) == "table" and #edges == 4 and panel_alive(root) then
        local rp_s, rp = safe_call(root, "parent")
        local rc_s, rc = safe_call(P._root, "child", DAMAGE_FEEDBACK_ROOT_NAME)
        if rp_s == CALL_OK and rp == P._root and rc_s == CALL_OK and rc == root then
            reusable = true
            for i = 1, 4 do
                local edge = edges[i]
                if not edge or not panel_alive(edge) then reusable = false; break end
                local ep_s, ep = safe_call(edge, "parent")
                local ec_s, ec = safe_call(root, "child", DAMAGE_FEEDBACK_EDGE_NAMES[i])
                if ep_s ~= CALL_OK or ep ~= root
                    or ec_s ~= CALL_OK or ec ~= edge then
                    reusable = false
                    break
                end
            end
        end
    end
    if not reusable then
        local existing_s, existing = safe_call(P._root, "child", DAMAGE_FEEDBACK_ROOT_NAME)
        if existing_s ~= CALL_OK or existing ~= nil then df_release(self, handled_keys); return end
        if feedback and feedback.root and panel_alive(feedback.root) then
            safe_call(feedback.root, "set_visible", false)
        end
        P._damage_feedback = nil
        local build_ok, built = pcall(function()
            local new_root = P._root:panel({
                name = DAMAGE_FEEDBACK_ROOT_NAME,
                layer = DAMAGE_FEEDBACK_ROOT_LAYER,
            })
            new_root:set_shape(bx, by, bw, bh)
            new_root:set_layer(DAMAGE_FEEDBACK_ROOT_LAYER)
            new_root:set_visible(false)
            local new_edges = {}
            for i = 1, 4 do
                local edge = new_root:rect({
                    name = DAMAGE_FEEDBACK_EDGE_NAMES[i],
                    layer = DAMAGE_FEEDBACK_EDGE_LAYER,
                })
                edge:set_shape(df_edge_shape(i, bw, bh, thickness))
                edge:set_color(Color(1, 1, 0, 0))
                edge:set_alpha(0)
                edge:set_visible(true)
                new_edges[i] = edge
            end
            return {root = new_root, edges = new_edges}
        end)
        if not build_ok or type(built) ~= "table" or not built.root
            or type(built.edges) ~= "table" or #built.edges ~= 4 then
            if type(built) == "table" and built.root and panel_alive(built.root) then
                safe_call(built.root, "set_visible", false)
            end
            df_release(self, handled_keys)
            return
        end
        local check_s, check = safe_call(P._root, "child", DAMAGE_FEEDBACK_ROOT_NAME)
        if check_s ~= CALL_OK or check ~= built.root then
            safe_call(built.root, "set_visible", false)
            df_release(self, handled_keys)
            return
        end
        P._damage_feedback = built
        feedback = built
        root = built.root
        edges = built.edges
    end
    local idle_start
    if capturing and reusable and native_alpha == 0 then
        idle_start = self:_residual_stamp()
    end
    -- Idle skips duplicate ownership checks: reusable was freshly validated
    -- this same update for root and all four edges, with no mutation in between.
    local idle_clean = reusable and native_alpha == 0
        and df_idle_clean(P, root, edges, bx, by, bw, bh, thickness, expected_alpha)
    if idle_clean then
        if capturing and idle_start ~= nil then
            self:_residual_record("damage_feedback_idle_clean", idle_start)
        end
    else
        local write_start
        if capturing then
            write_start = idle_start ~= nil and idle_start or self:_residual_stamp()
        end
        safe_call(root, "set_shape", bx, by, bw, bh)
        safe_call(root, "set_layer", DAMAGE_FEEDBACK_ROOT_LAYER)
        safe_call(root, "set_visible", expected_alpha > 0)
        for i = 1, 4 do
            local edge = edges[i]
            safe_call(edge, "set_shape", df_edge_shape(i, bw, bh, thickness))
            safe_call(edge, "set_layer", DAMAGE_FEEDBACK_EDGE_LAYER)
            safe_call(edge, "set_alpha", expected_alpha)
            safe_call(edge, "set_visible", true)
        end
        local certified = df_root_ok(P, root, bx, by, bw, bh, expected_alpha)
        if certified then
            for i = 1, 4 do
                local ex, ey, ew, eh = df_edge_shape(i, bw, bh, thickness)
                if not df_edge_ok(root, edges[i], DAMAGE_FEEDBACK_EDGE_NAMES[i],
                    ex, ey, ew, eh, expected_alpha) then
                    certified = false
                    break
                end
            end
        end
        if capturing and write_start ~= nil then
            self:_residual_record(native_alpha == 0
                and "damage_feedback_idle_write" or "damage_feedback_active", write_start)
        end
        if not certified then
            safe_call(root, "set_visible", false)
            self:_h5_release_group(H5_DAMAGE_GROUP)
            handled_keys[H5_DAMAGE_GROUP] = true
            return
        end
    end
    local targets = {indicator}
    self:_h5_acquire_group(H5_DAMAGE_GROUP, targets, {
        entry_panel = entry_panel,
        manager = mgr,
        root_gen = self._generation,
    }, "visible")
    local state = self._h5_groups and self._h5_groups[H5_DAMAGE_GROUP]
    if not state or state._release_pending or not h5_same_targets(state.targets, targets) then
        safe_call(root, "set_visible", false)
        self:_h5_release_group(H5_DAMAGE_GROUP)
    end
    handled_keys[H5_DAMAGE_GROUP] = true
end

do
-- Keep the cursor local to the caller, including across nested engine reads.
-- A closure capturing the buffer, cursor and sentinel would allocate every pass.
local function push(sig, n, nil_token, value)
    if value == nil then value = nil_token end
    sig[n + 1] = value
    return n + 1
end

-- Crew coverage memo key. Rebuilt from fresh live fields on every update: the
-- roster entries, the actor registry generations and the publication records
-- that write_crew_native_coverage consumes. Equal signatures mean the cached
-- row set is still authoritative for this update.
function RT:_h5_crew_coverage_signature()
    local nil_token = self._h5_sig_nil
    if not nil_token then
        nil_token = {}
        self._h5_sig_nil = nil_token
    end
    local sig_a = self._h5_sig_a
    if not sig_a then
        sig_a = {}
        self._h5_sig_a = sig_a
    end
    local sig_b = self._h5_sig_b
    if not sig_b then
        sig_b = {}
        self._h5_sig_b = sig_b
    end
    local prev = self._h5_coord_cache and self._h5_coord_cache.crew_sig or nil
    local sig
    if prev == sig_a then
        sig = sig_b
    elseif prev == sig_b then
        sig = sig_a
    else
        local alt = not self._h5_sig_alt
        self._h5_sig_alt = alt
        sig = alt and sig_b or sig_a
    end
    local n = 0
    local ACT = kyohud.hud.actors
    local C = kyohud.hud.crew
    n = push(sig, n, nil_token, ACT)
    n = push(sig, n, nil_token, C)
    n = push(sig, n, nil_token, self._manager)
    if not ACT then
        local tail = #sig
        for i = n + 1, tail do sig[i] = nil end
        return sig
    end
    n = push(sig, n, nil_token, ACT._crew_source_session)
    n = push(sig, n, nil_token, ACT._crew_source_criminals)
    n = push(sig, n, nil_token, ACT._crew_source_mgr)
    local net = managers and managers.network or nil
    local session_ok, live_session = safe_call(net, "session")
    if session_ok ~= CALL_OK then live_session = nil end
    n = push(sig, n, nil_token, live_session)
    n = push(sig, n, nil_token, managers and managers.criminals)
    n = push(sig, n, nil_token, managers and managers.hud)
    local entries = ACT._crew_entries
    local reg = ACT._store
    local player_mgr = managers and managers.player or nil
    local pm_global = nil
    if type(player_mgr) == "table" or type(player_mgr) == "userdata" then
        pm_global = player_mgr._global
    end
    -- Wholesale replacement of the live sources consumed by
    -- crew_publication_current must change this key even when the per-peer
    -- records are kept: the player manager itself and the four live registry
    -- tables it exposes. The writer maps nil to the shared nil token.
    n = push(sig, n, nil_token, player_mgr)
    n = push(sig, n, nil_token, pm_global)
    n = push(sig, n, nil_token, pm_global and pm_global.synced_deployables)
    n = push(sig, n, nil_token, pm_global and pm_global.synced_cable_ties)
    n = push(sig, n, nil_token, pm_global and pm_global.synced_grenades)
    n = push(sig, n, nil_token, pm_global and pm_global.synced_ammo_info)
    for pos = 1, 3 do
        local live = entries and entries[pos]
        if not live then
            n = push(sig, n, nil_token, false)
        else
            n = push(sig, n, nil_token, true)
            n = push(sig, n, nil_token, live.occupant_token)
            n = push(sig, n, nil_token, live.slot)
            n = push(sig, n, nil_token, live.peer_id)
            n = push(sig, n, nil_token, live.ai == true)
            n = push(sig, n, nil_token, live.name ~= nil)
            n = push(sig, n, nil_token, live.position)
            n = push(sig, n, nil_token, live._identity_key)
            n = push(sig, n, nil_token, live.phase)
            n = push(sig, n, nil_token, live.health and live.health.valid == true)
            n = push(sig, n, nil_token, live.bleedout and live.bleedout.valid == true)
            local w = live.weapon
            n = push(sig, n, nil_token, w and w.selection_index)
            n = push(sig, n, nil_token, w and w.unit_id)
            local ammo = w and w.ammo
            n = push(sig, n, nil_token, ammo and ammo.current_clip)
            n = push(sig, n, nil_token, ammo and ammo.total_raw)
            n = push(sig, n, nil_token, ammo and ammo.reserve)
            local slots = live.ammo_slots
            for si = 1, 2 do
                local sa = slots and slots[si]
                n = push(sig, n, nil_token, sa and sa.current_clip)
                n = push(sig, n, nil_token, sa and sa.total_raw)
                n = push(sig, n, nil_token, sa and sa.reserve)
            end
            local eq = live.equipment
            local dep = eq and eq.deployable
            n = push(sig, n, nil_token, dep and dep.id)
            n = push(sig, n, nil_token, dep and dep.amount)
            local ties = eq and eq.cable_ties
            n = push(sig, n, nil_token, ties and ties.amount)
            local proj = eq and eq.projectile
            n = push(sig, n, nil_token, proj and proj.id)
            n = push(sig, n, nil_token, proj and proj.amount)
            n = push(sig, n, nil_token, proj and proj.kind)
            local r = reg and reg[live.slot]
            if r then
                n = push(sig, n, nil_token, r.generation)
                n = push(sig, n, nil_token, r.peer_id)
                n = push(sig, n, nil_token, r.ai == true)
                n = push(sig, n, nil_token, r.health and r.health.valid == true)
                n = push(sig, n, nil_token, r.health and r.health.provenance)
                n = push(sig, n, nil_token, r.armor and r.armor.valid == true)
                n = push(sig, n, nil_token, r.armor and r.armor.provenance)
                n = push(sig, n, nil_token, r.downs)
                n = push(sig, n, nil_token, r.condition_icon)
            else
                for _ = 1, 9 do n = push(sig, n, nil_token, false) end
            end
            if live.ai ~= true and type(live.peer_id) == "number" then
                local peer_id = live.peer_id
                local peer_ok, live_peer = safe_call(live_session, "peer", peer_id)
                if peer_ok ~= CALL_OK then live_peer = nil end
                n = push(sig, n, nil_token, live_peer)
                local published = ACT._pm_published
                for _, channel in ipairs(H5_CREW_PUBLICATIONS) do
                    local rec = published and published[channel] and published[channel][peer_id]
                    n = push(sig, n, nil_token, rec and rec.record)
                    n = push(sig, n, nil_token, rec and rec.registry_source)
                    n = push(sig, n, nil_token, rec and rec.session)
                    n = push(sig, n, nil_token, rec and rec.pm)
                    n = push(sig, n, nil_token, rec and rec.peer_obj)
                end
                for si = 1, 2 do
                    local rec = published and published.ammo
                        and published.ammo[peer_id * 1000 + si]
                    n = push(sig, n, nil_token, rec and rec.record)
                    n = push(sig, n, nil_token, rec and rec.registry_source)
                    n = push(sig, n, nil_token, rec and rec.session)
                    n = push(sig, n, nil_token, rec and rec.pm)
                    n = push(sig, n, nil_token, rec and rec.peer_obj)
                end
                if pm_global then
                    n = push(sig, n, nil_token, pm_global.synced_deployables and pm_global.synced_deployables[peer_id])
                    n = push(sig, n, nil_token, pm_global.synced_cable_ties and pm_global.synced_cable_ties[peer_id])
                    n = push(sig, n, nil_token, pm_global.synced_grenades and pm_global.synced_grenades[peer_id])
                    local ammo_info = pm_global.synced_ammo_info and pm_global.synced_ammo_info[peer_id]
                    n = push(sig, n, nil_token, ammo_info and ammo_info[1])
                    n = push(sig, n, nil_token, ammo_info and ammo_info[2])
                else
                    for _ = 1, 5 do n = push(sig, n, nil_token, false) end
                end
            end
        end
    end
    local tail = #sig
    for i = n + 1, tail do sig[i] = nil end
    return sig
end
end

local function h5_yield_crew_state(card)
    local ok, yielded = pcall(card.yield_state, card)
    if not ok or not yielded then safe_call(card.root, "set_visible", false) end
end

local function h5_yield_unmatched_states(C)
    if not C or not C._cards then return end
    for pos = 1, 3 do
        local card = C._cards[pos]
        if card and card._transient then h5_yield_crew_state(card) end
    end
end

-- Called only inside the position/occupant/slot and rendered-card gate.
-- Never drive a cooldown from the active perk meter or from another slot.
function RT:_h5_crew_transient(C, pos, card, native, current, shown, targets, handled)
    local route = C._recharges and C._recharges[pos]
    if not route and not card._transient then return end
    local stamp = self._residual_probe and self:_residual_stamp()
    if route then
        local key = route.key
        local held = self._h5_groups and self._h5_groups[key]
        -- Release the previous binding before painting its successor: a
        -- release also hides the bar, which may be the very same primitive.
        if held and (held.targets[1] ~= route.targets[1] or held.recharge_card ~= card
            or held.entry_panel ~= native._panel or held.root_gen ~= self._generation
            or held.manager ~= self._manager or held.recharge_token ~= route.token) then
            self:_h5_release_group(key)
            held = nil
        end
        local ok, ready = pcall(C.recharge_target, C, pos, card, native, current, shown,
            held and held.targets[1] == route.targets[1] and not held._release_pending)
        if ok and ready then
            self:_h5_acquire_group(key, route.targets, route, "visible")
            held = self._h5_groups and self._h5_groups[key]
            if held and not held._release_pending and held.targets[1] == route.targets[1] then
                handled[key] = true
                held.recharge_card = card
                held.recharge_token = route.token
            end
        end
        if not handled[key] then pcall(card.hide_recharge, card) end
    end
    local state = card._transient
    local state_icon
    if state then
        local ok, icon, clock, one, two, revive = pcall(C.state_targets, C, card, native, current, shown)
        if ok and icon then
            state_icon = icon
            targets[#targets + 1] = icon
            if revive then targets[#targets + 1] = revive end
            if one and two then
                targets[#targets + 1] = one
                targets[#targets + 1] = two
            end
            if clock then
                local key = state.clock_key
                local old = self._h5_groups and self._h5_groups[key]
                -- A reused slot may retain the same native text. Never carry
                -- its restoration value or flash authority to another peer.
                if old and old.crew_clock ~= state.token then
                    self:_h5_release_group(key)
                end
                self:_h5_acquire_group(key, state.clock_targets, state)
                local held = self._h5_groups and self._h5_groups[key]
                if held and not held._release_pending and held.targets[1] == clock then
                    held.crew_clock = state.token
                    handled[key] = true
                else
                    card:yield_timer(clock, old and old.crew_clock == state.token
                        and old.targets[1] == clock and not old._release_pending)
                end
            end
        else
            h5_yield_crew_state(card)
        end
    end
    if stamp then
        self:_residual_record(C._update_ran_now and "crew_transient_present" or "crew_transient_throttled", stamp)
    end
    return state_icon
end

-- Share identity within one pass only, never targets, readbacks or receipts.
local function h5_local_source(source, panel, manager, generation)
    if source and source.root_gen == generation then return source end
    return {entry_panel = panel, manager = manager, root_gen = generation}
end

local h5_root_exposed = root_exposed

do
-- Only reclaim a discarded candidate, never the array owned by a lease
-- (including a pending release). A wrapped collector may retain its input.
local function recycle_targets(rt, key, targets)
    local held = rt._h5_groups and rt._h5_groups[key]
    if not held or held.targets == targets or rt._h5_acquire_group ~= rt._residual_h5_acquire_wrapper then
        return nil
    end
    for i = #targets, 1, -1 do targets[i] = nil end
    return targets
end

function RT:_coordinate_h5_native_duplicates_unprofiled(crew_receipt, timeline)
    local probe = self._residual_probe
    local sub = probe and not probe.done and probe.active
        and type(self._residual_stamp) == "function"
        and type(self._residual_record) == "function"
    local mgr = self._manager
    if not mgr then return {} end
    if self._disabled or self._freeflight then
        self:_release_all_h5()
        return {}
    end
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv.acquire) ~= "function" then
        damage_feedback_hide_owned()
        return {}
    end

    local cache_pass = self._h5_coord_cache_pass == true
    if not cache_pass then
        self._h5_coord_cache = nil
    end

    local P = kyohud.hud.player
    local W = kyohud.hud.weapons
    local E = kyohud.hud.equipment
    local C = kyohud.hud.crew
    local ACT = kyohud.hud.actors

    local detail = sub and probe.mode == nil
    local section = detail and self:_residual_stamp() or nil
    local p_enabled = kyohud.settings.enable_player == true
    local w_enabled = kyohud.settings.enable_weapons == true
    local e_enabled = kyohud.settings.enable_equipment == true
    local c_enabled = kyohud.settings.enable_crew == true

    local p_ok = p_enabled and P and P._mounted and P._manager == mgr
        and self._mounted and panel_alive(P._root)
    local w_ok = w_enabled and W and W._mounted and W._manager == mgr
        and self._mounted and panel_alive(W._root)
    local e_ok = e_enabled and E and E._mounted and E._manager == mgr
        and self._mounted and panel_alive(E._root)
    local c_ok = c_enabled and C and C._mounted and C._manager == mgr
        and self._mounted and panel_alive(C._root)

    -- Coordination memo: only ever reused while every structural source keeps
    -- the identity it had when the memo was taken. Real group releases (and
    -- failed acquisitions, which release) clear it unconditionally.
    local coord_cache = cache_pass and self._h5_coord_cache or nil
    if coord_cache then
        if coord_cache.manager ~= mgr
            or coord_cache.disabled ~= (self._disabled == true)
            or coord_cache.freeflight ~= (self._freeflight == true)
            or coord_cache.p_enabled ~= p_enabled
            or coord_cache.w_enabled ~= w_enabled
            or coord_cache.e_enabled ~= e_enabled
            or coord_cache.c_enabled ~= c_enabled
            or coord_cache.root_gen ~= self._generation
            or coord_cache.p_root ~= (P and P._root)
            or coord_cache.p_manager ~= (P and P._manager)
            or coord_cache.p_mounted ~= (P ~= nil and P._mounted == true)
            or coord_cache.w_root ~= (W and W._root)
            or coord_cache.w_manager ~= (W and W._manager)
            or coord_cache.w_mounted ~= (W ~= nil and W._mounted == true)
            or coord_cache.e_root ~= (E and E._root)
            or coord_cache.e_manager ~= (E and E._manager)
            or coord_cache.e_mounted ~= (E ~= nil and E._mounted == true)
            or coord_cache.c_root ~= (C and C._root)
            or coord_cache.c_manager ~= (C and C._manager)
            or coord_cache.c_mounted ~= (C ~= nil and C._mounted == true)
        then
            coord_cache = nil
            self._h5_coord_cache = nil
        end
    end
    if cache_pass and not coord_cache then
        coord_cache = {
            manager = mgr,
            disabled = self._disabled == true,
            freeflight = self._freeflight == true,
            p_enabled = p_enabled,
            w_enabled = w_enabled,
            e_enabled = e_enabled,
            c_enabled = c_enabled,
            root_gen = self._generation,
            p_root = P and P._root,
            p_manager = P and P._manager,
            p_mounted = P ~= nil and P._mounted == true,
            w_root = W and W._root,
            w_manager = W and W._manager,
            w_mounted = W ~= nil and W._mounted == true,
            e_root = E and E._root,
            e_manager = E and E._manager,
            e_mounted = E ~= nil and E._mounted == true,
            c_root = C and C._root,
            c_manager = C and C._manager,
            c_mounted = C ~= nil and C._mounted == true,
        }
        self._h5_coord_cache = coord_cache
    end

    -- Receipts belong only to this synchronous H5 -> backdrop pass. They are
    -- never retained across frames. Backdrop writes do not mutate P/W/E content.
    -- quality split approved 2026-11-10: a module that already ran in this same
    -- synchronous pass certifies with its own result. A throttled module gets a
    -- live light root read. The damage-feedback mirror separately requires the
    -- real player verifier before it leases the native indicator visibility.
    local certifications
    if p_ok or w_ok or e_ok then
        certifications = {nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, nil, nil}
        if p_ok then p_ok = certify_local(P, certifications, PLAYER_CERT) end
        if w_ok then w_ok = certify_local(W, certifications, WEAPONS_CERT) end
        if e_ok then e_ok = certify_local(E, certifications, EQUIPMENT_CERT) end
    else
        certifications = {}
    end
    if c_ok then
        local receipt_valid = false
        if type(crew_receipt) == "table" and crew_receipt.ok == true
            and crew_receipt.module == C and crew_receipt.root == C._root
            and crew_receipt.manager == C._manager
            and crew_receipt.verifier == C._verify_render then
            local rv_s, rv = safe_call(C._root, "visible")
            local ra_s, ra = safe_call(C._root, "alpha")
            if rv_s == CALL_OK and rv == true and ra_s == CALL_OK and ra == 1 then
                receipt_valid = true
            end
        end
        if not receipt_valid then
            local ok
            if C._update_ran_now == true then
                ok = C._verify_ok_now == true
            else
                ok = h5_light_crew_ok(C)
            end
            if not ok then c_ok = false end
        end
    end

    -- Only multiple eligible roots can share ancestry. Keep this cache local
    -- to the read-only H5 pass; a single root needs no per-node tables.
    local shared = (p_ok and (w_ok or e_ok or c_ok)) or (w_ok and (e_ok or c_ok)) or (e_ok and c_ok)
    local visibility_reads = shared and {exposure_only = true} or nil
    local p_vis = p_ok and h5_root_exposed(P._root, visibility_reads) or false
    local w_vis = w_ok and h5_root_exposed(W._root, visibility_reads) or false
    local e_vis = e_ok and h5_root_exposed(E._root, visibility_reads) or false
    local c_vis = c_ok and h5_root_exposed(C._root, visibility_reads) or false
    local cooldown_ok = false
    local flash_ok, flash_source = false, nil
    if e_ok and e_vis then
        cooldown_ok = h5_equipment_cooldown_ok(E)
        flash_ok, flash_source = h5_equipment_grenade_flash_ok(E, mgr)
    end

    local teammate_panels = mgr._teammate_panels
    if type(teammate_panels) ~= "table" then
        if c_vis then h5_yield_unmatched_states(C) end
        self:_release_all_h5()
        return certifications
    end
    if section then self:_residual_record("h5_proof", section) end
    if timeline then timeline:split("h5_proof") end

    section = detail and self:_residual_stamp() or nil
    local player_slot = h5_player_slot()
    -- Nested coordination must never see the outer pass's handled groups.
    -- Scratch carries no target, source or certification into the next pass.
    local handled_keys = self._h5_handled_scratch or {}
    self._h5_handled_scratch = nil
    local scratch = self._h5_target_scratch
    self._h5_target_scratch = nil
    local local_entry = teammate_panels[player_slot]
    local conflict = self._local_radial_conflict
    if conflict and p_ok then
        -- Use the same ancestry as collection. Losing a writer's temporary
        -- panel reference does not prove that the conflicting leaf changed.
        local player = h5_child_verified(local_entry and local_entry._panel, "player")
        local radial = player and h5_child_verified(player, "radial_health_panel")
        local current = radial and h5_child_verified(radial, conflict.name)
        if self._generation == conflict.generation and (not current or current == conflict.leaf) then
            safe_call(P._root, "set_visible", false)
            self:_release_delayed_replacement(false)
            p_vis = false
        else
            self._local_radial_conflict = nil
        end
    end
    self:_sync_damage_feedback(p_ok, p_vis, mgr, local_entry, handled_keys)

    if p_ok or w_ok or e_ok then
        local entry = local_entry
        if type(entry) == "table" then
            local entry_panel = entry._panel
            if entry_panel and panel_alive(entry_panel) then
                local source
                if p_ok and p_vis then
                    local s0 = sub and self:_residual_stamp() or nil
                    local p_targets = h5_collect_player_targets(entry_panel, P, scratch)
                    local actors = kyohud.hud.actors
                    local r = actors and actors._store and actors._store[player_slot]
                    if r and r.condition_icon and r.condition_icon ~= "mugshot_normal" then
                        local ok, leaf = pcall(self._local_condition_leaf, self, entry, P, player_slot, r)
                        if ok and leaf then p_targets[#p_targets+1] = leaf end
                    end
                    if s0 then self:_residual_record("harmony_duplicates_collect", s0, detail and "h5_player_targets") end
                    if #p_targets > 0 then
                        source = {
                            entry_panel = entry_panel,
                            manager = mgr,
                            root_gen = self._generation,
                            local_radial_writer = entry._main_player == true and entry._id == player_slot,
                        }
                        self:_h5_acquire_group("local_p_p", p_targets, source)
                        scratch = recycle_targets(self, "local_p_p", p_targets)
                    else
                        self:_h5_release_group("local_p_p")
                    end
                else
                    self:_h5_release_group("local_p_p")
                end
                handled_keys["local_p_p"] = true
                if w_ok and w_vis then
                    local s0 = sub and self:_residual_stamp() or nil
                    local w_targets, tabs = scratch or {}, {}
                    local modes = h5_collect_weapon_targets(entry, W, w_targets, tabs)
                    if s0 then self:_residual_record("harmony_duplicates_collect", s0, detail and "h5_weapon_targets") end
                    source = h5_local_source(source, entry_panel, mgr, self._generation)
                    if #w_targets > 0 then
                        self:_h5_acquire_group("local_p_w", w_targets, source)
                        scratch = recycle_targets(self, "local_p_w", w_targets)
                    else
                        self:_h5_release_group("local_p_w")
                    end
                    -- Ammo recolours must not release the tabs. Only the four
                    -- stock mul bitmaps need to leave the draw tree altogether.
                    if #tabs > 0 then
                        self:_h5_acquire_group("local_p_w_tabs", tabs, source)
                        handled_keys.local_p_w_tabs = true
                    end
                    if modes then
                        self:_h5_acquire_group("local_p_w_selector", modes, source, "visible")
                        handled_keys.local_p_w_selector = true
                    end
                    if s0 then
                        self:_residual_record(W._update_ran_now and "weapon_leaves_present" or "weapon_leaves_throttled", s0)
                    end
                else
                    self:_h5_release_group("local_p_w")
                end
                handled_keys["local_p_w"] = true
                if e_ok and e_vis then
                    local s0 = sub and self:_residual_stamp() or nil
                    local e_targets = h5_collect_equipment_targets(entry_panel, E, scratch)
                    if s0 then self:_residual_record("harmony_duplicates_collect", s0, detail and "h5_equipment_targets") end
                    if s0 and E._depleted_record then
                        self:_residual_record(E._update_ran_now and "deployable_zero_present" or "deployable_zero_throttled", s0)
                    end
                    if #e_targets > 0 then
                        source = h5_local_source(source, entry_panel, mgr, self._generation)
                        self:_h5_acquire_group("local_p_e", e_targets, source)
                        scratch = recycle_targets(self, "local_p_e", e_targets)
                    else
                        self:_h5_release_group("local_p_e")
                    end
                else
                    self:_h5_release_group("local_p_e")
                end
                handled_keys["local_p_e"] = true
                if cooldown_ok then
                    local s0 = sub and self:_residual_stamp() or nil
                    local cooldown_targets = h5_collect_cooldown_targets(entry_panel)
                    if s0 then self:_residual_record("harmony_duplicates_collect", s0) end
                    if #cooldown_targets > 0 then
                        source = h5_local_source(source, entry_panel, mgr, self._generation)
                        self:_h5_acquire_group(H5_COOLDOWN_GROUP, cooldown_targets, source, "visible")
                        handled_keys[H5_COOLDOWN_GROUP] = true
                    else
                        self:_h5_release_group(H5_COOLDOWN_GROUP)
                    end
                else
                    handled_keys[H5_COOLDOWN_GROUP] = true
                end
                if flash_ok and flash_source then
                    local flash_targets = flash_source.targets
                    local flash_acquired = false
                    local flash_failure = nil
                    local lease_generation = nil
                    local flash_visible1, flash_visible2
                    local flash_held1, flash_held2
                    if type(flash_targets) == "table" and #flash_targets == 2 then
                        self:_h5_acquire_group(H5_FLASH_GROUP, flash_targets, {
                            entry_panel = entry_panel,
                            manager = mgr,
                            root_gen = self._generation,
                            parent = flash_source.parent,
                            bases = flash_source.bases,
                            ghost_names = flash_source.ghost_names,
                            base_names = flash_source.base_names,
                        }, "visible")
                        local state = self._h5_groups and self._h5_groups[H5_FLASH_GROUP]
                        lease_generation = state and state.generation or nil
                        if state and not state._release_pending
                            and state.property == "visible"
                            and h5_same_targets(state.targets, flash_targets) then
                            flash_acquired = true
                            for i = 1, 2 do
                                local ghost = flash_targets[i]
                                local vs, visible = safe_call(ghost, "visible")
                                local held = false
                                if vs == CALL_OK and visible == false then
                                    held = self:_h5_group_holds_visible(H5_FLASH_GROUP, ghost)
                                end
                                if vs == CALL_OK and (visible == true or visible == false) then
                                    if i == 1 then
                                        flash_visible1 = visible
                                    else
                                        flash_visible2 = visible
                                    end
                                end
                                if i == 1 then
                                    flash_held1 = held
                                else
                                    flash_held2 = held
                                end
                                if vs ~= CALL_OK or visible ~= false or not held then
                                    if vs ~= CALL_OK then
                                        flash_failure = "ghost_visible_unknown"
                                    elseif visible ~= false then
                                        flash_failure = "ghost_visible"
                                    else
                                        flash_failure = "ghost_not_held"
                                    end
                                    flash_acquired = false
                                    break
                                end
                            end
                        elseif not state then
                            flash_failure = "state_missing"
                        elseif state._release_pending then
                            flash_failure = "release_pending"
                        elseif state.property ~= "visible" then
                            flash_failure = "property"
                        else
                            flash_failure = "targets_changed"
                        end
                    else
                        flash_failure = "targets_invalid"
                    end
                    if not flash_acquired then
                        local had_lease = self._h5_groups
                            and self._h5_groups[H5_FLASH_GROUP] ~= nil
                        self:_h5_release_group(H5_FLASH_GROUP)
                        local row = E and type(E._rows) == "table" and E._rows[4] or nil
                        if row and type(row._hide_grenade_flash) == "function" then
                            row:_hide_grenade_flash()
                        end
                        if E then
                            E._grenade_flash_ok = false
                            E._grenade_flash_source = nil
                        end
                        if E and type(E._grenade_flash_trace_ready) == "function"
                            and E:_grenade_flash_trace_ready("lease", "acquire_failed") then
                            local flash_visible = {flash_visible1, flash_visible2}
                            local flash_held = {flash_held1, flash_held2}
                            E:_trace_grenade_flash("lease", "acquire_failed",
                                h5_flash_lease_detail(self, lease_generation,
                                    flash_targets, flash_visible, flash_held,
                                    flash_failure, E, e_vis, flash_ok,
                                    "post_release"))
                        end
                        if had_lease and E
                            and type(E._grenade_flash_trace_ready) == "function"
                            and E:_grenade_flash_trace_ready("lease", "released") then
                            E:_trace_grenade_flash("lease", "released",
                                "from=acquire_failed")
                        end
                    elseif E and type(E._grenade_flash_trace_ready) == "function"
                        and E:_grenade_flash_trace_ready("lease", "acquired") then
                        local flash_visible = {flash_visible1, flash_visible2}
                        local flash_held = {flash_held1, flash_held2}
                        E:_trace_grenade_flash("lease", "acquired",
                            h5_flash_lease_detail(self, lease_generation,
                                flash_targets, flash_visible, flash_held,
                                flash_failure, E, e_vis, flash_ok,
                                "post_acquire"))
                    end
                else
                    local had_lease = self._h5_groups
                        and self._h5_groups[H5_FLASH_GROUP] ~= nil
                    self:_h5_release_group(H5_FLASH_GROUP)
                    if had_lease and E
                        and type(E._grenade_flash_trace_ready) == "function"
                        and E:_grenade_flash_trace_ready("lease", "released") then
                        E:_trace_grenade_flash("lease", "released",
                            "from=source_unavailable")
                    end
                end
                handled_keys[H5_FLASH_GROUP] = true
                if not cooldown_ok then
                    if not h5_cooldown_handoff_keep(self, E, mgr, entry_panel,
                        e_ok, e_vis, flash_source) then
                        self:_h5_release_group(H5_COOLDOWN_GROUP)
                    end
                    handled_keys[H5_COOLDOWN_GROUP] = true
                end
            end
        end
    else
        self:_h5_release_group("local_p_p")
        self:_h5_release_group("local_p_w")
        self:_h5_release_group("local_p_e")
        self:_h5_release_group(H5_COOLDOWN_GROUP)
        self:_h5_release_group(H5_FLASH_GROUP)
    end
    if section then self:_residual_record("h5_local", section) end
    if timeline then timeline:split("h5_local") end

    section = detail and self:_residual_stamp() or nil
    if c_ok and c_vis and ACT and type(ACT.write_crew_native_coverage) == "function" then
        -- Recompute the row set only when the fresh signature differs from the
        -- one that produced the memoized rows. The per-position validation,
        -- card visibility and acquisition loop below always runs.
        local s0 = sub and self:_residual_stamp() or nil
        local crew_cache = self._h5_coord_cache
        local crew_sig = self:_h5_crew_coverage_signature()
        local rows = crew_cache and crew_cache.crew_rows
        local crew_hit = false
        if crew_cache and rows and self._h5_crew_coverage == rows then
            local previous = crew_cache.crew_sig
            if type(previous) == "table" and #previous == #crew_sig then
                crew_hit = true
                for i = 1, #crew_sig do
                    if previous[i] ~= crew_sig[i] then crew_hit = false; break end
                end
            end
        end
        if not crew_hit then
            self._h5_crew_coverage = self._h5_crew_coverage or {}
            local snap_ok, written = pcall(ACT.write_crew_native_coverage, ACT, self._h5_crew_coverage)
            if snap_ok and type(written) == "table" then
                rows = written
                if crew_cache then
                    crew_cache.crew_sig = crew_sig
                    crew_cache.crew_rows = written
                end
            else
                rows = nil
                if crew_cache then
                    crew_cache.crew_sig = nil
                    crew_cache.crew_rows = nil
                end
            end
        end
        if s0 then self:_residual_record("harmony_duplicates_sig", s0) end
        if timeline then timeline:split("h5_sig") end
        if type(rows) == "table" then
            -- At most two earlier slots can precede this position.
            local first_slot, second_slot
            for pos = 1, 3 do
                local current = rows[pos]
                local shown = C._native_coverage and C._native_coverage[pos]
                local pending = C._cards and C._cards[pos]
                local s0 = sub and self:_residual_stamp() or nil
                if current and current.valid and shown and shown.valid
                    and current.occupant_token == shown.occupant_token and current.slot == shown.slot then
                    local slot = current.slot
                    if finite(slot) and slot == math.floor(slot) and slot >= 1 and slot <= 4
                        and slot ~= player_slot and slot ~= first_slot and slot ~= second_slot then
                        if not first_slot then first_slot = slot else second_slot = slot end
                        local has_pos = C._expected_positions and C._expected_positions[pos] == true
                        local card = has_pos and pending
                        if card and card.root and panel_alive(card.root) then
                            local status, visible = safe_call(card.root, "visible")
                            if status == CALL_OK and visible == true and C._render_verified == true then
                                local native = teammate_panels[slot]
                                local owner_matches = type(native) == "table"
                                    and ((current.ai and native._ai == true)
                                        or (not current.ai and native._ai ~= true and native._peer_id == current.peer_id))
                                local entry_panel = owner_matches and native._panel
                                if entry_panel and panel_alive(entry_panel) then
                                    local key = H5_CREW_KEYS[pos]
                                    handled_keys[key] = true
                                    if s0 then self:_residual_record("harmony_duplicates_validate", s0) end
                                    local s0 = sub and self:_residual_stamp() or nil
                                    local targets = h5_collect_crew_targets(entry_panel, current, shown, scratch, card)
                                    local state_icon
                                    if not current.ai and (card._transient or (C._recharges and C._recharges[pos])) then
                                        state_icon = self:_h5_crew_transient(C, pos, card, native, current, shown, targets, handled_keys)
                                        pending = nil
                                    end
                                    if s0 then self:_residual_record("harmony_duplicates_collect", s0, detail and "h5_crew_targets") end
                                    if #targets > 0 then
                                        -- Only the canonical acquisition copies these scalar
                                        -- fields. Detach across callbacks and never pool targets.
                                        local canonical = self._h5_acquire_group == self._residual_h5_acquire_wrapper
                                        local source = canonical and self._h5_crew_source_scratch
                                        local reuse = source and detail and self:_residual_stamp()
                                        if canonical then self._h5_crew_source_scratch = nil end
                                        source = source or {}
                                        source.entry_panel, source.manager, source.root_gen = entry_panel, mgr, self._generation
                                        self:_h5_acquire_group(key, targets, source)
                                        if canonical then
                                            source.entry_panel, source.manager, source.root_gen = nil, nil, nil
                                            self._h5_crew_source_scratch = source
                                        end
                                        if reuse then self:_residual_record("h5_crew_source_reuse", reuse) end
                                        scratch = recycle_targets(self, key, targets)
                                    else
                                        self:_h5_release_group(key)
                                    end
                                    if state_icon then
                                        local held = self._h5_groups and self._h5_groups[key]
                                        local status, alpha = safe_call(state_icon, "alpha")
                                        local owned = held and not held._release_pending and held.property == "alpha"
                                            and nv:_held_native_alpha(held.owner, held.generation, state_icon) ~= nil
                                        if not owned or status ~= CALL_OK or alpha ~= 0 then
                                            local s = card._transient
                                            if s then
                                                self:_h5_release_group(s.clock_key)
                                                handled_keys[s.clock_key] = nil
                                            end
                                            h5_yield_crew_state(card)
                                        end
                                    end
                                end
                            end
                        end
                    end
                end
                -- A slot/peer replacement can skip the transient gate entirely
                -- on a throttled frame, just as the old native leases return.
                if pending and pending._transient then h5_yield_crew_state(pending) end
            end
        else
            h5_yield_unmatched_states(C)
        end
    elseif c_vis then
        h5_yield_unmatched_states(C)
    end
    if section then self:_residual_record("h5_crew", section) end
    if timeline then timeline:split("h5_crew") end


    if self._h5_groups and self._h5_groups[H5_HACKER_ACTIVE_GROUP] then
        local hacker_state = self._h5_groups[H5_HACKER_ACTIVE_GROUP]
        local hacker_binding = self._hacker_active_binding
        if hacker_binding and hacker_binding.leased == true
            and hacker_state._release_pending ~= true
            and hacker_state.generation == hacker_binding.lease_gen
            and h5_same_targets(hacker_state.targets, hacker_binding.leaves) then
            handled_keys[H5_HACKER_ACTIVE_GROUP] = true
        end
    end
    -- Local deck groups are acquired by the dedicated Maniac/dodge syncs that
    -- run before the priority guard. Keep them leased exactly while their own
    -- certified bindings still hold the same targets; otherwise release.
    local absorption_state = self._h5_groups and self._h5_groups["local_p_absorption"]
    local absorption_binding = self._absorption_binding
    if absorption_state and absorption_state._release_pending ~= true
        and absorption_binding and absorption_binding.leased == true
        and absorption_binding.certified == true
        and absorption_state.manager == mgr
        and absorption_state.root_gen == self._generation
        and absorption_state.entry_panel == absorption_binding.entry_panel
        and h5_same_targets(absorption_state.targets, absorption_binding.leaves) then
        handled_keys["local_p_absorption"] = true
    end
    local maniac_state = self._h5_groups and self._h5_groups[H5_LOCAL_MANIAC_GROUP]
    local maniac_binding = self._maniac_binding
    if maniac_state and maniac_state._release_pending ~= true and maniac_binding
        and maniac_binding.leased == true
        and maniac_binding.group_key == H5_LOCAL_MANIAC_GROUP
        and maniac_state.manager == maniac_binding.manager
        and maniac_state.entry_panel == maniac_binding.entry_panel
        and maniac_state.root_gen == maniac_binding.root_gen
        and h5_same_targets(maniac_state.targets, maniac_binding.leaves) then
        handled_keys[H5_LOCAL_MANIAC_GROUP] = true
    end
    local dodge_state = self._h5_groups and self._h5_groups[H5_LOCAL_DODGE_GROUP]
    local dodge_binding = self._dodge_binding
    if dodge_state and dodge_state._release_pending ~= true and dodge_binding
        and dodge_binding.leased == true
        and dodge_binding.group_key == H5_LOCAL_DODGE_GROUP
        and dodge_state.manager == dodge_binding.manager
        and dodge_state.entry_panel == dodge_binding.entry_panel
        and dodge_state.root_gen == dodge_binding.root_gen
        and h5_same_targets(dodge_state.targets, dodge_binding.leaves) then
        handled_keys[H5_LOCAL_DODGE_GROUP] = true
    end
    if self._h5_groups then
        local crew_decks = self._crew_perkdeck
        if crew_decks then
            for _, binding in pairs(crew_decks) do
                if binding and binding.leased == true and binding.group_key then
                    handled_keys[binding.group_key] = true
                end
            end
        end
        for key, state in pairs(self._h5_groups) do
            if not handled_keys[key] then
                self:_h5_release_group(key)
            end
        end
    end
    for key in pairs(handled_keys) do handled_keys[key] = nil end
    self._h5_handled_scratch = handled_keys
    self._h5_target_scratch = scratch
    return certifications
end
end

function RT:_retry_pending_h5_releases()
    local delayed = self._delayed_binding
    if delayed and delayed.release_pending then
        self:_release_delayed_replacement(false)
    end
    local reserve = self._reserve_binding
    if reserve and reserve.release_pending then
        self:_release_reserve_replacement(false)
    end
    local copr = self._copr_binding
    if copr and copr.release_pending then
        self:_release_copr_replacement(false)
    end
    if not self._h5_groups then return end
    local any_remaining = false
    for key, state in pairs(self._h5_groups) do
        if state._release_pending then
            local released = self:_h5_release_group(key)
            if not released then
                any_remaining = true
            end
        end
    end
    if not any_remaining then
        local has_any = false
        for _ in pairs(self._h5_groups) do
            has_any = true
            break
        end
        if not has_any then
            self._h5_groups = nil
        end
    end
end

function RT:_release_all_h5()
    self._h5_target_scratch = nil
    self._h5_handled_scratch = nil
    h5_child_index_reset()
    damage_feedback_hide_owned()
    -- The dedicated local Maniac/dodge leases are released with the H5 groups;
    -- drop their bindings so a later mount re-qualifies from fresh leaves.
    self._maniac_binding = nil
    self._dodge_binding = nil
    self._absorption_binding = nil
    self._perk_native_records = nil
    self._maniac_publication = nil
    local gauge = kyohud.hud.player and kyohud.hud.player._gauge
    if gauge then
        gauge._absorb_pulse_armor = nil
        gauge._absorb_pulse_health = nil
        if type(gauge.apply_info_meter) == "function" then
            pcall(gauge.apply_info_meter, gauge, nil)
        end
    end
    self:_release_crew_perkdeck()
    if not self._h5_groups then
        local hacker_binding = self._hacker_active_binding
        if not hacker_binding or hacker_binding.release_pending ~= true then
            self._hacker_active_binding = nil
        end
        self._hacker_active_conflict_event = nil
        self._hacker_active_conflict_targets = nil
        return
    end
    local any_pending = false
    for key, state in pairs(self._h5_groups) do
        if state._release_pending then
            any_pending = true
        else
            local released = self:_h5_release_group(key)
            if not released then any_pending = true end
        end
    end
    if not any_pending then
        self._h5_groups = nil
    end
    if not (self._h5_groups and self._h5_groups[H5_HACKER_ACTIVE_GROUP]) then
        local hacker_binding = self._hacker_active_binding
        if not hacker_binding or hacker_binding.release_pending ~= true then
            self._hacker_active_binding = nil
        end
    end
    self._hacker_active_conflict_event = nil
    self._hacker_active_conflict_targets = nil
end

function RT:_release_h5()
    self:_release_all_h5()
end

-- Local native delayed-damage replacement. Native update_delayed_damage owns
-- visible/color; native_visibility owns only the alpha leases on these exact
-- two local leaves. Priority stays unchanged and naturally stops blocking once
-- the qualified duplicates are alpha 0.
local DELAYED_OWNER = "kyohud_delayed_replacement"
local DELAYED_DEPTH = 16
local RESERVE_OWNER = "kyohud_reserve_replacement"
local COPR_OWNER = "kyohud_copr_replacement"

local function dr_near(a, b, eps)
    return finite(a) and finite(b) and math.abs(a - b) <= (eps or 0.001)
end

local function dr_ratio(current, maximum)
    if not finite(current) or not finite(maximum) or maximum < 0 then return nil end
    if maximum == 0 then
        if current == 0 then return 0 end
        return nil
    end
    if current < 0 then return nil end
    if current > maximum then
        -- Presentation-only envelope: tolerate a positive maximum exceeded by
        -- at most a relative single-precision-sized bound (maximum * 2^-23),
        -- capped by the existing absolute receipt comparison tolerance used by
        -- dr_near. Raw health/armor values stay untouched; this does not claim
        -- a digest implementation nor prove an actual engine cause.
        local envelope = math.min(0.001, maximum * 2^-23)
        if current - maximum <= envelope then return 1 end
        return nil
    end
    return current / maximum
end

local function dr_read_number(obj, method)
    local status, value = safe_call(obj, method)
    if status ~= CALL_OK or not finite(value) then return nil end
    return value
end

local function dr_read_ratio_color(panel)
    if not panel_alive(panel) then return nil end
    local ok, color = pcall(function() return panel:color() end)
    if not ok or color == nil then return nil end
    local rok, r = pcall(function() return color.r end)
    if not rok or not finite(r) or r < 0 or r > 1 then return nil end
    return r
end

local function dr_root_visible(P)
    if not P or not P._root or not panel_alive(P._root) then return false end
    local status, visible = safe_call(P._root, "visible")
    return status == CALL_OK and visible == true
end

-- Return scalars: each native write needs independent before/after reads.
-- Only base writers can validate an idle source; debt repair needs activity.
local function dr_live_source(P, mgr, include_idle)
    local receipt = P and P._delayed_source_receipt
    if type(receipt) ~= "table" then return nil end
    if receipt.manager ~= mgr or receipt.root ~= P._root
        or receipt.runtime_root ~= RT._root_panel
        or receipt.generation ~= RT._generation then
        return nil
    end
    local us, unit = safe_call(managers and managers.player or nil, "player_unit")
    if us ~= CALL_OK or unit == nil then return nil end
    local cds, damage = safe_call(unit, "character_damage")
    if cds ~= CALL_OK or damage == nil then return nil end
    if receipt.unit ~= unit or receipt.damage ~= damage then return nil end
    local debt = dr_read_number(damage, "remaining_delayed_damage")
    if debt == nil or debt < 0 or (not include_idle and debt == 0) then return nil end
    local health = dr_read_number(damage, "get_real_health")
    local health_max = dr_read_number(damage, "_max_health")
    local armor = dr_read_number(damage, "get_real_armor")
    local armor_max = dr_read_number(damage, "_max_armor")
    local health_ratio = dr_ratio(health, health_max)
    local armor_ratio = dr_ratio(armor, armor_max)
    if health_ratio == nil or armor_ratio == nil then return nil end
    return health, health_max, health_ratio, armor, armor_max, armor_ratio, debt
end

local function dr_receipt_stale(P, health, health_max, health_ratio, armor, armor_max, armor_ratio, debt)
    local receipt = P and P._delayed_source_receipt
    if health == nil then return false end -- no valid source to refresh from
    if type(receipt) ~= "table" then return true end
    local armor_ratio_ok
    if armor_max == 0 then
        armor_ratio_ok = receipt.armor_ratio == nil
            or dr_near(receipt.armor_ratio, 0)
    else
        armor_ratio_ok = dr_near(receipt.armor_ratio, armor_ratio)
    end
    return not dr_near(receipt.health_current, health)
        or not dr_near(receipt.health_total, health_max)
        or not dr_near(receipt.health_ratio, health_ratio)
        or not dr_near(receipt.armor_current, armor)
        or not dr_near(receipt.armor_total, armor_max)
        or not armor_ratio_ok
        or receipt.delayed_known ~= true
        or not dr_near(receipt.delayed_amount, debt)
end

-- Local Ex-President reserve replacement. The native set_stored_health_max /
-- set_stored_health paths only write visible/color, never alpha, so the two
-- duplicate radial leaves are hidden through alpha leases only. Reservation
-- reads use the same bounded common ancestry helpers as the delayed replacement.
local function reserve_ratio(current, maximum)
    if not finite(current) or not finite(maximum) or maximum < 0 then return nil end
    if current < 0 then return nil end
    if maximum == 0 then
        if current == 0 then return 0 end
        return nil
    end
    local ratio = current / maximum
    if ratio < 0 then return nil end
    if ratio > 1 then ratio = 1 end
    return ratio
end

local function reserve_live_source(P, mgr)
    local receipt = P and P._reserve_source_receipt
    if type(receipt) ~= "table" then return nil end
    if receipt.manager ~= mgr or receipt.root ~= P._root
        or receipt.runtime_root ~= RT._root_panel
        or receipt.generation ~= RT._generation then
        return nil
    end
    local us, unit = safe_call(managers and managers.player or nil, "player_unit")
    if us ~= CALL_OK or unit == nil then return nil end
    local cds, damage = safe_call(unit, "character_damage")
    if cds ~= CALL_OK or damage == nil then return nil end
    if receipt.unit ~= unit or receipt.damage ~= damage then return nil end
    local max_health = dr_read_number(damage, "_max_health")
    local stored = dr_read_number(damage, "armor_stored_health")
    local max_stored = dr_read_number(damage, "max_armor_stored_health")
    if max_health == nil or max_health <= 0 then return nil end
    if stored == nil or max_stored == nil then return nil end
    local stock_ratio = reserve_ratio(stored, max_health)
    local capacity_ratio = reserve_ratio(max_stored, max_health)
    if stock_ratio == nil or capacity_ratio == nil then return nil end
    return stock_ratio, capacity_ratio
end

local function reserve_receipt_stale(P, stock_ratio, capacity_ratio)
    local receipt = P and P._reserve_source_receipt
    if type(receipt) ~= "table" or receipt.stored_known ~= true then return true end
    return not dr_near(receipt.stored_ratio, stock_ratio)
        or not dr_near(receipt.stored_max_ratio, capacity_ratio)
end

-- Local COPR replacement source. The native overlay exposes an effective
-- temporary upgrade flag plus the real static damage ratio; the owned gauge
-- markers also derive from that ratio and the real local health. Unknown or
-- unsupported sources stay native instead of being masked.
local function copr_live_source(P, mgr)
    local receipt = P and P._copr_source_receipt
    if type(receipt) ~= "table" then return nil end
    if receipt.manager ~= mgr or receipt.root ~= P._root
        or receipt.runtime_root ~= RT._root_panel
        or receipt.generation ~= RT._generation then
        return nil
    end
    local pm = managers and managers.player or nil
    local as, active = safe_call(pm, "has_activate_temporary_upgrade",
        "temporary", "copr_ability")
    if as ~= CALL_OK or active ~= true then return nil end
    local rs, ratio = safe_call(pm, "upgrade_value",
        "player", "copr_static_damage_ratio", 0)
    if rs ~= CALL_OK or not finite(ratio) or ratio <= 0 or ratio > 1 then
        return nil
    end
    local us, unit = safe_call(managers and managers.player or nil, "player_unit")
    if us ~= CALL_OK or unit == nil then return nil end
    local cds, damage = safe_call(unit, "character_damage")
    if cds ~= CALL_OK or damage == nil then return nil end
    if receipt.unit ~= unit or receipt.damage ~= damage then return nil end
    local health = dr_read_number(damage, "get_real_health")
    local health_max = dr_read_number(damage, "_max_health")
    if health == nil or health_max == nil or health_max <= 0 then return nil end
    local health_ratio = dr_ratio(health, health_max)
    if health_ratio == nil then return nil end
    local raw_n = 1 / ratio
    if not finite(raw_n) or raw_n < 1 then return nil end
    local n = math.ceil(raw_n)
    if n < 1 or n > COPR_CHILD_MAX then return nil end
    return {
        active = true,
        ratio = ratio,
        n = n,
        health = health,
        health_max = health_max,
        health_ratio = health_ratio,
        unit = unit,
        damage = damage,
    }
end

local function copr_receipt_stale(P, live)
    local receipt = P and P._copr_source_receipt
    if type(receipt) ~= "table" or receipt.copr_active ~= true then return true end
    return not dr_near(receipt.copr_ratio, live.ratio)
        or not dr_near(receipt.health_current, live.health)
        or not dr_near(receipt.health_total, live.health_max)
        or not dr_near(receipt.health_ratio, live.health_ratio)
end

function RT:_stoic_trace_record()
    if self._stoic_trace_enabled ~= true then return end
    local reason = self._stoic_trace_stage_override_reason
        or self._stoic_trace_stage_reason or "unknown"
    local detail = self._stoic_trace_stage_override_detail
        or self._stoic_trace_stage_detail
    if self._stoic_trace_last_reason == nil then
        self._stoic_trace_last_reason = reason
        return
    end
    if reason == self._stoic_trace_last_reason then
        return
    end
    if (self._stoic_trace_emitted or 0) >= STOIC_TRACE_LIMIT then return end
    self._stoic_trace_last_reason = reason
    local label
    if reason == "covered" then
        label = "COVERED"
    elseif reason == "inactive" or reason == "unknown" then
        label = "STATE"
    elseif self._stoic_trace_first_fail_emitted ~= true then
        self._stoic_trace_first_fail_emitted = true
        label = "FIRSTFAIL"
    else
        label = "REFUSAL"
    end
    self._stoic_trace_emitted = (self._stoic_trace_emitted or 0) + 1
    pcall(function()
        local parts = {"[KyoHUD][StoicTrace]", label, "reason=" .. tostring(reason)}
        if type(detail) == "table" then
            local order = {
                "hp", "hp_max", "armor", "armor_max", "debt",
                "real_hp_ratio", "real_armor_ratio",
                "native_hp", "native_hp_max", "native_armor", "native_armor_max",
                "native_entry_hp_ratio", "native_entry_armor_ratio",
                "native_hp_ratio", "native_armor_ratio",
                "health_color", "shield_color",
            }
            for i = 1, #order do
                local key = order[i]
                local value = detail[key]
                if type(value) == "number" and value == value
                    and value ~= math.huge and value ~= -math.huge then
                    parts[#parts + 1] = key .. "=" .. string.format("%.17g", value)
                end
            end
        end
        local log_fn = _G.log
        if type(log_fn) == "function" then
            log_fn(table.concat(parts, " "))
        end
    end)
end

function RT:_priority_trace_record(first, t)
    if self._stoic_trace_enabled ~= true then return end
    if type(first) ~= "table" then return end
    if (self._priority_trace_emitted or 0) >= PRIORITY_TRACE_LIMIT then return end
    self._priority_trace_emitted = (self._priority_trace_emitted or 0) + 1
    local function tuple(bounds)
        if type(bounds) ~= "table" then return "unknown" end
        if not (finite(bounds.x) and finite(bounds.y)
            and finite(bounds.w) and finite(bounds.h)) then
            return "unknown"
        end
        return string.format("%.6f,%.6f,%.6f,%.6f",
            bounds.x, bounds.y, bounds.w, bounds.h)
    end
    local function visible_text(value)
        if value == true then return "true" end
        if value == false then return "false" end
        return "unknown"
    end
    local function alpha_text(value)
        if finite(value) then return tostring(value) end
        return "unknown"
    end
    local function local_text(slot)
        if type(HUDManager) == "table"
            and type(HUDManager.PLAYER_PANEL) == "number"
            and type(slot) == "number" then
            if slot == HUDManager.PLAYER_PANEL then return "true" end
            return "false"
        end
        return "unknown"
    end
    pcall(function()
        local slot = first.slot
        if slot == nil then slot = "?" end
        local line = "[KyoHUD][StoicTrace] PRIORITY cause="
            .. tostring(first.cause or "unknown")
            .. " leaf=" .. tostring(first.leaf or "unknown")
            .. " native_bounds=" .. tuple(first.native_bounds)
            .. " owned_bounds=" .. tuple(first.owned_bounds)
            .. " slot=" .. tostring(slot)
            .. " local=true"
            .. " effective_visible=" .. visible_text(first.effective_visible)
            .. " effective_alpha=" .. alpha_text(first.effective_alpha)
            .. " source_local=" .. local_text(first.slot)
        line = line .. " coord_space=runtime_parent"
        if finite(t) then
            line = line .. " time=" .. tostring(t)
        end
        local log_fn = _G.log
        if type(log_fn) == "function" then
            log_fn(line)
        end
    end)
end

local function dr_active_container(panel)
    if not panel_alive(panel) then return false end
    local vs, visible = safe_call(panel, "visible")
    if vs ~= CALL_OK or visible ~= true then return false end
    local as, alpha = safe_call(panel, "alpha")
    return as == CALL_OK and finite(alpha) and alpha > 0
end

-- Keep short-circuit order, including for a failing Diesel getter. No per-leaf
-- method list, and no sharing the result with later exposure/lease checks.
local function dr_read_leaf(leaf)
    local shape = leaf.shape
    if shape ~= nil then
        if type(shape) ~= "function" then return false end
        local x, y, w, h = shape(leaf)
        if not finite(x) or not finite(y) or not finite(w) or not finite(h)
            or not finite(live_scalar(leaf, "alpha")) then return false end
    else
        if not finite(live_scalar(leaf, "x")) or not finite(live_scalar(leaf, "y")) or not finite(live_scalar(leaf, "w"))
            or not finite(live_scalar(leaf, "h")) or not finite(live_scalar(leaf, "alpha")) then return false end
    end
    local visible = live_scalar(leaf, "visible")
    return visible == true or visible == false
end

local function dr_leaf_readable(leaf)
    if not panel_alive(leaf) then return false end
    local ok, readable = pcall(dr_read_leaf, leaf)
    return ok and readable
end

local function dr_reaches(panel, common)
    if not panel_alive(panel) or not panel_alive(common) then return false end
    if panel == common then return true end
    local current = panel
    local depth = 0
    while depth < DELAYED_DEPTH do
        local status, parent = safe_call(current, "parent")
        if status ~= CALL_OK or parent == nil or not panel_alive(parent) then
            return false
        end
        if parent == common then return true end
        current = parent
        depth = depth + 1
    end
    return false
end

local function dr_reaches_exposed(panel, common)
    if not panel_alive(panel) or not panel_alive(common) then return false end
    local current = panel
    local depth = 0
    while depth < DELAYED_DEPTH do
        if not dr_active_container(current) then return false end
        local status, parent = safe_call(current, "parent")
        if status ~= CALL_OK or parent == nil or not panel_alive(parent) then
            return false
        end
        if parent == common then return true end
        current = parent
        depth = depth + 1
    end
    return false
end

local function dr_pending(nv, owner, generation)
    if not nv or type(nv._entries) ~= "table" then return false end
    for _, entry in ipairs(nv._entries) do
        if entry.owner == owner and entry.generation == generation then
            return true
        end
    end
    return false
end

local function dr_restore_added(binding, nv)
    if not binding.added or not nv or type(nv._whitelist) ~= "table" then return end
    for leaf, previous in pairs(binding.added) do
        local entry = nv._whitelist[leaf]
        if entry then
            entry.alpha = previous.alpha
            if not next(entry) then nv._whitelist[leaf] = nil end
        end
    end
    binding.added = nil
end

function RT:_release_delayed_replacement(clear_binding)
    local binding = self._delayed_binding
    if not binding then return end
    local nv = kyohud.hud.native_visibility
    if binding.leased or binding.release_pending then
        if nv and type(nv.release) == "function" then
            nv:release(DELAYED_OWNER, binding.lease_gen)
        end
        if dr_pending(nv, DELAYED_OWNER, binding.lease_gen) then
            binding.release_pending = true
            if clear_binding then binding.clear_on_release = true end
            return
        end
        binding.release_pending = false
        dr_restore_added(binding, nv)
        binding.leased = false
        binding.lease_gen = nil
    end
    if clear_binding or binding.clear_on_release then
        binding.clear_on_release = nil
        if not dr_pending(nv, DELAYED_OWNER, binding.lease_gen) then
            self._delayed_binding = nil
        end
    end
end

function RT:_delayed_native_chain(mgr)
    if not mgr or type(mgr._teammate_panels) ~= "table" then return nil end
    local entry = mgr._teammate_panels[h5_player_slot()]
    if type(entry) ~= "table" then return nil end
    local entry_panel = entry._panel
    if not entry_panel or not panel_alive(entry_panel) then return nil end
    local common = self._parent_panel
    if not common or not panel_alive(common) then return nil end
    if not dr_reaches_exposed(entry_panel, common) then return nil end

    local js, player_panel = safe_call(entry_panel, "child", "player")
    if js ~= CALL_OK or not player_panel or not panel_alive(player_panel) then return nil end
    local ps, player_parent = safe_call(player_panel, "parent")
    if ps ~= CALL_OK or player_parent ~= entry_panel then return nil end

    local rs, radial = safe_call(player_panel, "child", "radial_health_panel")
    if rs ~= CALL_OK or not radial or not panel_alive(radial) then return nil end
    local rp, radial_parent = safe_call(radial, "parent")
    if rp ~= CALL_OK or radial_parent ~= player_panel then return nil end

    local ds, delayed = safe_call(radial, "child", "radial_delayed_damage")
    if ds ~= CALL_OK or not delayed or not panel_alive(delayed) then return nil end
    local dp, delayed_parent = safe_call(delayed, "parent")
    if dp ~= CALL_OK or delayed_parent ~= radial then return nil end

    local as, armor_leaf = safe_call(delayed, "child", "radial_delayed_damage_armor")
    if as ~= CALL_OK or not armor_leaf or not panel_alive(armor_leaf) then return nil end
    local hs, health_leaf = safe_call(delayed, "child", "radial_delayed_damage_health")
    if hs ~= CALL_OK or not health_leaf or not panel_alive(health_leaf) then return nil end
    local ap, armor_parent = safe_call(armor_leaf, "parent")
    local hp, health_parent = safe_call(health_leaf, "parent")
    if ap ~= CALL_OK or armor_parent ~= delayed then return nil end
    if hp ~= CALL_OK or health_parent ~= delayed then return nil end

    local rhs, radial_health = safe_call(radial, "child", "radial_health")
    if rhs ~= CALL_OK or not radial_health or not panel_alive(radial_health) then return nil end
    local shs, radial_shield = safe_call(radial, "child", "radial_shield")
    if shs ~= CALL_OK or not radial_shield or not panel_alive(radial_shield) then return nil end
    local rhp, radial_health_parent = safe_call(radial_health, "parent")
    local shp, radial_shield_parent = safe_call(radial_shield, "parent")
    if rhp ~= CALL_OK or radial_health_parent ~= radial then return nil end
    if shp ~= CALL_OK or radial_shield_parent ~= radial then return nil end

    if not dr_active_container(entry_panel) or not dr_active_container(player_panel)
        or not dr_active_container(radial) or not dr_active_container(delayed) then
        return nil
    end
    if not dr_leaf_readable(armor_leaf) or not dr_leaf_readable(health_leaf) then
        return nil
    end
    for _, node in ipairs({player_panel, radial, delayed, armor_leaf, health_leaf}) do
        if not dr_reaches(node, common) then return nil end
    end

    return {
        entry = entry,
        entry_panel = entry_panel,
        player = player_panel,
        radial = radial,
        delayed = delayed,
        armor_leaf = armor_leaf,
        health_leaf = health_leaf,
        radial_health = radial_health,
        radial_shield = radial_shield,
    }
end

function RT:_delayed_source_state(mgr, chain, finishing_tick)
    local trace = self._stoic_trace_enabled == true
    local P = kyohud.hud.player
    if not P or not P._root or not P._gauge or not panel_alive(P._root) then
        return nil, "unknown", nil
    end
    local receipt = P._delayed_source_receipt
    if type(receipt) ~= "table" then return nil, "receipt_stale", nil end
    if receipt.manager ~= mgr or receipt.root ~= P._root
        or receipt.runtime_root ~= self._root_panel
        or receipt.generation ~= self._generation then
        return nil, "source_changed", nil
    end

    local us, unit = safe_call(managers and managers.player or nil, "player_unit")
    if us ~= CALL_OK or unit == nil then return nil, "live_data_invalid", nil end
    local cds, damage = safe_call(unit, "character_damage")
    if cds ~= CALL_OK or damage == nil then return nil, "live_data_invalid", nil end
    if receipt.unit ~= unit or receipt.damage ~= damage then
        return nil, "source_changed", nil
    end

    local health = dr_read_number(damage, "get_real_health")
    local health_max = dr_read_number(damage, "_max_health")
    local armor = dr_read_number(damage, "get_real_armor")
    local armor_max = dr_read_number(damage, "_max_armor")
    local debt = dr_read_number(damage, "remaining_delayed_damage")
    if chain.entry._main_player == false or chain.entry._ai == true then return nil, "source_changed", nil end
    if chain.entry._main_player and (receipt.entry ~= chain.entry or damage._unit ~= unit
        or not panel_alive(unit) or chain.entry._id ~= h5_player_slot()
        or (armor_max == 0 and not kyohud.hud.actors:local_armor_converted(mgr, unit, damage, armor, armor_max))) then
        return nil, "source_changed", nil
    end
    local health_ratio = dr_ratio(health, health_max)
    local armor_ratio = dr_ratio(armor, armor_max)
    if armor_ratio == nil and finite(armor) and finite(armor_max)
        and armor_max > 0 and armor > armor_max then
        -- Client transient armor overshoot above its max is not corruption:
        -- clamp the ratio to full instead of rejecting the delayed source.
        armor_ratio = 1
    end
    local detail
    if trace then
        detail = {
            hp = health,
            hp_max = health_max,
            armor = armor,
            armor_max = armor_max,
            debt = debt,
            real_hp_ratio = health_ratio,
            real_armor_ratio = armor_ratio,
        }
    end
    if health_ratio == nil or armor_ratio == nil then
        return nil, "live_data_invalid", detail
    end
    if debt == nil or debt < 0 or (debt == 0 and not finishing_tick) then return nil, "inactive", detail end

    local receipt_armor_ratio_ok
    if armor_max == 0 then
        receipt_armor_ratio_ok = receipt.armor_ratio == nil
            or dr_near(receipt.armor_ratio, 0)
    else
        receipt_armor_ratio_ok = dr_near(receipt.armor_ratio, armor_ratio)
    end
    if not dr_near(receipt.health_current, health)
        or not dr_near(receipt.health_total, health_max)
        or not dr_near(receipt.health_ratio, health_ratio)
        or not dr_near(receipt.armor_current, armor)
        or not dr_near(receipt.armor_total, armor_max)
        or not receipt_armor_ratio_ok
        or receipt.delayed_known ~= true
        or not dr_near(receipt.delayed_amount, debt) then
        return nil, "receipt_stale", detail
    end

    local gauge = P._gauge
    local guage_health = gauge._health
    local gauge_armor = gauge._armor
    local effects = gauge._health_effects
    local gd = effects and effects.delayed_damage or nil
    if type(guage_health) ~= "table" or guage_health.valid ~= true
        or not dr_near(guage_health.current, health)
        or not dr_near(guage_health.total, health_max)
        or not dr_near(guage_health.ratio, health_ratio) then
        return nil, "rendered_data_mismatch", detail
    end
    if type(gauge_armor) ~= "table" or not dr_near(gauge_armor.current, armor)
        or not dr_near(gauge_armor.total, armor_max) then
        return nil, "rendered_data_mismatch", detail
    end
    if armor_max > 0 then
        if gauge_armor.valid ~= true or not dr_near(gauge_armor.ratio, armor_ratio) then
            return nil, "rendered_data_mismatch", detail
        end
    end
    if type(gd) ~= "table" or gd.known ~= true or not dr_near(gd.amount, debt) then
        return nil, "rendered_data_mismatch", detail
    end

    local common = self._parent_panel
    if not common or not panel_alive(common) then
        return nil, "owned_ancestry", detail
    end
    local prs, root_parent = safe_call(P._root, "parent")
    if prs ~= CALL_OK or root_parent ~= self._root_panel then
        return nil, "owned_ancestry", detail
    end
    if not dr_reaches_exposed(P._root, common) then
        return nil, "owned_exposure", detail
    end
    local gauge_root = gauge.root
    if not gauge_root or not panel_alive(gauge_root) then
        return nil, "owned_ancestry", detail
    end
    local grs, gauge_parent = safe_call(gauge_root, "parent")
    if grs ~= CALL_OK or gauge_parent ~= P._root then
        return nil, "owned_ancestry", detail
    end
    if not dr_reaches_exposed(gauge_root, common) then
        return nil, "owned_exposure", detail
    end
    local health_fill = gauge.health_fill
    if not health_fill or not panel_alive(health_fill) then
        return nil, "owned_ancestry", detail
    end
    local hrs, fill_parent = safe_call(health_fill, "parent")
    if hrs ~= CALL_OK or fill_parent ~= gauge_root then
        return nil, "owned_ancestry", detail
    end
    if not dr_reaches_exposed(health_fill, common) then
        return nil, "owned_exposure", detail
    end
    local delayed_armor = gauge._delayed_armor
    if not delayed_armor or not panel_alive(delayed_armor) then
        return nil, "owned_ancestry", detail
    end
    local das, armor_parent = safe_call(delayed_armor, "parent")
    if das ~= CALL_OK or armor_parent ~= gauge_root then
        return nil, "owned_ancestry", detail
    end
    if not dr_reaches(delayed_armor, common) then
        return nil, "owned_ancestry", detail
    end
    for i = 1, 4 do
        local rect = gauge._delayed_health and gauge._delayed_health[i]
        if not rect or not panel_alive(rect) then
            return nil, "owned_ancestry", detail
        end
        local rps, rect_parent = safe_call(rect, "parent")
        if rps ~= CALL_OK or rect_parent ~= health_fill then
            return nil, "owned_ancestry", detail
        end
        if not dr_reaches(rect, common) then
            return nil, "owned_ancestry", detail
        end
    end

    local entry_health = chain.entry._health_data
    local entry_armor = chain.entry._armor_data
    if type(entry_health) ~= "table" or type(entry_armor) ~= "table" then
        return nil, "native_data_unknown", detail
    end
    local native_health_ratio = dr_ratio(entry_health.current, entry_health.total)
    local native_armor_ratio = dr_ratio(entry_armor.current, entry_armor.total)
    if native_health_ratio == nil or native_armor_ratio == nil then
        return nil, "native_data_unknown", detail
    end
    if trace then
        detail.native_hp = entry_health.current
        detail.native_hp_max = entry_health.total
        detail.native_armor = entry_armor.current
        detail.native_armor_max = entry_armor.total
        detail.native_entry_hp_ratio = native_health_ratio
        detail.native_entry_armor_ratio = native_armor_ratio
    end
    -- Native presentation may be smoothed independently of the real source.
    -- It must stay numeric/coherent and share the real maxima, but its current
    -- values and color animation are not required to equal the real source.
    if not dr_near(entry_health.total, health_max)
        or not dr_near(entry_armor.total, armor_max) then
        return nil, "native_split_mismatch", detail
    end
    local health_color = dr_read_ratio_color(chain.radial_health)
    local shield_color = dr_read_ratio_color(chain.radial_shield)
    if trace then
        detail.health_color = health_color
        detail.shield_color = shield_color
        detail.native_hp_ratio = health_color
        detail.native_armor_ratio = shield_color
    end
    if health_color == nil or shield_color == nil then
        return nil, "native_color_unknown", detail
    end

    local vs, visible = safe_call(P._root, "visible")
    if vs ~= CALL_OK or visible ~= true then
        return nil, "owned_exposure", detail
    end
    if not root_exposed(P._root) then
        return nil, "owned_exposure", detail
    end

    return {health_ratio = health_ratio, armor_ratio = armor_ratio, debt = debt},
        "covered", detail
end

-- The manager PostHook has not run yet. Read PlayerDamage, not the previous
-- event or a tween colour. Never expose a hidden root or repair corruption
-- from a native writer, even if the gameplay value changed in the meantime.
function RT:_local_vitals_for_write(entry, refresh)
    local P, mgr = kyohud.hud.player, self._manager
    if not P or not P._mounted or P._manager ~= mgr or managers.hud ~= mgr
        or not mgr or not mgr._teammate_panels or mgr._teammate_panels[h5_player_slot()] ~= entry
        or entry._ai == true or not entry._main_player or entry._id ~= h5_player_slot()
        or not dr_reaches_exposed(P._root, self._parent_panel) then return false end
    local hp, max_hp, hr, ar, max_ar, ratio, debt = dr_live_source(P, mgr, true)
    local receipt = P._delayed_source_receipt
    if hp == nil or not receipt or receipt.entry ~= entry or not panel_alive(receipt.unit)
        or not receipt.damage or receipt.damage._unit ~= receipt.unit
        or not P._render_verified or not P:verify_perk("vitals") then return false end
    if dr_receipt_stale(P, hp, max_hp, hr, ar, max_ar, ratio, debt) then
        if not refresh then return false end
        -- A changed source still goes through the full post-render verifier.
        P:_capture_and_render(mgr, P._gauge)
        local updated = P._delayed_source_receipt
        if not P._render_verified or not updated or updated.entry ~= entry or updated.unit ~= receipt.unit
            or updated.damage ~= receipt.damage or dr_receipt_stale(P, hp, max_hp, hr, ar, max_ar, ratio, debt) then return false end
    end
    local gauge = P._gauge
    local armor, health = gauge._armor, gauge._health
    if not armor or not health or not health.valid or not dr_near(health.current, hp)
        or not dr_near(health.total, max_hp) or not dr_near(armor.current, ar)
        or not dr_near(armor.total, max_ar) then return false end
    if max_ar == 0 then
        return armor.converted == true and kyohud.hud.actors:local_armor_converted(
            mgr, receipt.unit, receipt.damage, ar, max_ar)
    end
    return armor.valid == true
end

function RT:_new_delayed_binding(mgr, chain)
    return {
        manager = mgr, entry = chain.entry, entry_panel = chain.entry_panel,
        root_gen = self._generation, player = chain.player, radial = chain.radial,
        delayed = chain.delayed, armor_leaf = chain.armor_leaf, health_leaf = chain.health_leaf,
        owner = DELAYED_OWNER, leased = false,
    }
end

function RT:_delayed_acquire(binding)
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv.acquire) ~= "function" then return false end
    local added = binding.added
    if not binding.leased or type(added) ~= "table" then
        added = {}
        if type(nv._whitelist) == "table" then
            for _, leaf in ipairs({binding.armor_leaf, binding.health_leaf}) do
                local entry = nv._whitelist[leaf]
                if not entry then entry = {}; nv._whitelist[leaf] = entry end
                if entry.alpha ~= true then
                    added[leaf] = {alpha = entry.alpha}
                    entry.alpha = true
                end
            end
        end
    end
    local generation = binding.lease_gen
    if not binding.leased or generation == nil then
        self._delayed_lease_generation = (self._delayed_lease_generation or 0) + 1
        generation = self._delayed_lease_generation
    end
    -- Record the attempted lease ownership before the call so a partial or
    -- failed acquire can release/retry the exact generation and retain the
    -- whitelist markers while any NV entry remains.
    binding.lease_gen = generation
    binding.added = added
    binding.release_pending = true
    local requests = binding.requests or {
        {id = binding.armor_leaf, property = "alpha", value = 0},
        {id = binding.health_leaf, property = "alpha", value = 0},
    }
    binding.requests = requests
    local ok = nv:acquire(DELAYED_OWNER, generation, requests)
    if ok then
        binding.leased = true
        binding.release_pending = false
        return true
    end
    if binding.leased then
        for _, request in ipairs(requests) do
            local status, actual = safe_call(request.id, "alpha")
            if status == CALL_OK and finite(actual) and actual ~= 0 then binding.conflict = true end
        end
    end
    binding.leased = false
    binding.release_pending = true
    return false
end

function RT:_sync_delayed_replacement_unprofiled(mgr)
    local trace = self._stoic_trace_enabled == true
    if trace then
        self._stoic_trace_stage_reason = nil
        self._stoic_trace_stage_detail = nil
        self._stoic_trace_stage_override_reason = nil
        self._stoic_trace_stage_override_detail = nil
    end
    local P = kyohud.hud.player
    local settings = kyohud.settings
    if not mgr or kyohud.settings.enable_hud_foundation ~= true
        or settings.enable_player ~= true or is_vr()
        or self._disabled or self._freeflight or not self._mounted
        or not P or not P._mounted or P._manager ~= mgr then
        if trace then self._stoic_trace_stage_reason = "runtime_inactive" end
        self:_release_delayed_replacement(true)
        return
    end

    local binding = self._delayed_binding
    if binding and binding.release_pending then
        if trace then self._stoic_trace_stage_reason = "pending_release" end
        self:_release_delayed_replacement(false)
        binding = self._delayed_binding
        if binding and binding.release_pending then return end
    end

    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    local entry_panel = type(entry) == "table" and entry._panel or nil
    if binding and (binding.manager ~= mgr or binding.entry ~= entry
        or binding.entry_panel ~= entry_panel
        or binding.root_gen ~= self._generation) then
        if trace then
            if binding.manager ~= mgr or binding.entry ~= entry
                or binding.entry_panel ~= entry_panel then
                self._stoic_trace_stage_reason = "source_changed"
            else
                self._stoic_trace_stage_reason = "generation_changed"
            end
        end
        self:_release_delayed_replacement(true)
        binding = self._delayed_binding
        if binding then return end
    end

    -- PlayerDamage publishes zero even on decks with no delayed damage.
    -- Nothing to acquire or restore: avoid walking the native hierarchy and
    -- verifying the player again on throttled frames. Never use a cached
    -- zero alone: the next live tick can precede its HUD publication.
    if not trace and entry_panel and entry._main_player == true and entry._delayed_damage == 0
        and (not binding or (not binding.leased and not binding.release_pending
            and not binding.conflict and not binding.lease_gen)) then
        local r = P._delayed_source_receipt
        if r and r.entry == entry and r.manager == mgr and r.generation == self._generation
            and r.runtime_root == self._root_panel and r.root == P._root
            and r.delayed_known == true and r.delayed_amount == 0 then
            local us, unit = safe_call(managers and managers.player, "player_unit")
            if us == CALL_OK and unit == r.unit and panel_alive(unit) then
                local ds, damage = safe_call(unit, "character_damage")
                if ds == CALL_OK and damage and damage == r.damage and damage._unit == unit
                    and dr_read_number(damage, "remaining_delayed_damage") == 0 then return end
            end
        end
    end

    local chain = self:_delayed_native_chain(mgr)
    if not chain then
        if trace then self._stoic_trace_stage_reason = "chain_invalid" end
        if binding then self:_release_delayed_replacement(false) end
        return
    end
    if binding then
        if binding.armor_leaf ~= chain.armor_leaf
            or binding.health_leaf ~= chain.health_leaf
            or binding.delayed ~= chain.delayed
            or binding.radial ~= chain.radial
            or binding.player ~= chain.player
            or binding.entry_panel ~= chain.entry_panel then
            if trace then self._stoic_trace_stage_reason = "chain_changed" end
            self:_release_delayed_replacement(false)
            return
        end
    end

    if binding and binding.conflict then
        if trace then self._stoic_trace_stage_reason = "external_write" end
        return
    end
    local fresh_ok = P._update_ran_now == true
        and P._verify_ok_now == true and P._render_verified == true
    if not fresh_ok then
        local stale = dr_receipt_stale(P, dr_live_source(P, mgr))
        local hidden = not dr_root_visible(P)
        if stale then
            -- A throttled player frame lagged behind a valid live source change.
            -- Capture and certify through the existing player seam before any
            -- native mask is authorized; the repair seam also restores a root
            -- hidden by a prior native-priority pass.
            local repair_ok, repaired = pcall(P._repair_and_certify, P, mgr)
            if not repair_ok or repaired ~= true then
                if trace then
                    self._stoic_trace_stage_reason = "uncertified_owned_render"
                end
                if binding then self:_release_delayed_replacement(false) end
                return
            end
        elseif not (hidden and P._render_verified == true) then
            local verify_ok, verified = pcall(P.verify, P)
            if not verify_ok or verified ~= true then
                if trace then
                    self._stoic_trace_stage_reason = "uncertified_owned_render"
                end
                if binding then self:_release_delayed_replacement(false) end
                return
            end
        end
    end

    local state, reason, detail = self:_delayed_source_state(mgr, chain)
    if not state and reason == "owned_exposure"
        and P._render_verified == true and not dr_root_visible(P)
        and dr_live_source(P, mgr) ~= nil then
        -- Only the exposure failed and the root is hidden by a prior native
        -- priority pass. Reuse the certified repair seam once; ancestry,
        -- alpha, primitive and corruption failures are not repaired here.
        local repair_ok, repaired = pcall(P._repair_and_certify, P, mgr)
        if repair_ok and repaired == true then
            state, reason, detail = self:_delayed_source_state(mgr, chain)
        end
    end
    if trace then
        self._stoic_trace_stage_reason = reason or "unknown"
        self._stoic_trace_stage_detail = detail
    end
    if not state then
        if binding then self:_release_delayed_replacement(false) end
        return
    end

    if not binding then
        binding = self:_new_delayed_binding(mgr, chain)
        self._delayed_binding = binding
    end

    binding.amount = state.debt
    if not self:_delayed_acquire(binding) then
        if trace then
            self._stoic_trace_stage_reason = "acquisition_failed"
            self._stoic_trace_stage_detail = nil
        end
        self:_release_delayed_replacement(false)
    end
end

function RT:_delayed_replacement_post_priority_unprofiled(t)
    local trace = self._stoic_trace_enabled == true
    local binding = self._delayed_binding
    if not binding or not binding.leased or binding.release_pending then return end
    local released = false
    local release_reason
    local function release(reason)
        if released then return end
        released = true
        release_reason = reason
        self:_release_delayed_replacement(false)
    end
    local P = kyohud.hud.player
    if not P or not P._root or not panel_alive(P._root) then
        release("released_by_visibility")
    else
        local vs, visible = safe_call(P._root, "visible")
        if vs ~= CALL_OK or visible ~= true then
            release("released_by_visibility")
        end
    end
    if not released then
        local as, armor_alpha = safe_call(binding.armor_leaf, "alpha")
        local hs, health_alpha = safe_call(binding.health_leaf, "alpha")
        local ap, armor_parent = safe_call(binding.armor_leaf, "parent")
        local hp, health_parent = safe_call(binding.health_leaf, "parent")
        if ap ~= CALL_OK or armor_parent ~= binding.delayed
            or hp ~= CALL_OK or health_parent ~= binding.delayed
            or as ~= CALL_OK or armor_alpha ~= 0
            or hs ~= CALL_OK or health_alpha ~= 0 then
            if ap ~= CALL_OK or hp ~= CALL_OK
                or armor_parent ~= binding.delayed
                or health_parent ~= binding.delayed then
                release("released_by_parent")
            else
                if (as == CALL_OK and finite(armor_alpha) and armor_alpha ~= 0)
                    or (hs == CALL_OK and finite(health_alpha) and health_alpha ~= 0) then
                    binding.conflict = true
                end
                release("released_by_alpha")
            end
        end
    end
    if not released then
        if not root_exposed(P._root) then
            release("released_by_exposure")
        end
    end
    if trace and released then
        local stage_reason = self._stoic_trace_stage_reason
        if stage_reason == nil or stage_reason == "covered" then
            self._stoic_trace_stage_override_reason = release_reason or "released"
            self._stoic_trace_stage_override_detail = nil
        end
    end
    if released and t ~= nil
        and kyohud.settings.enable_hud_foundation == true then
        -- Restored native leaves must participate in this same frame's priority
        -- decision instead of waiting for the next harmony pass.
        self:_apply_native_priority(t, true)
    end
end

function RT:_release_reserve_replacement(clear_binding)
    local binding = self._reserve_binding
    if not binding then return end
    local nv = kyohud.hud.native_visibility
    if binding.leased or binding.release_pending then
        if nv and type(nv.release) == "function" then
            nv:release(RESERVE_OWNER, binding.lease_gen)
        end
        if dr_pending(nv, RESERVE_OWNER, binding.lease_gen) then
            binding.release_pending = true
            if clear_binding then binding.clear_on_release = true end
            return
        end
        binding.release_pending = false
        dr_restore_added(binding, nv)
        binding.leased = false
        binding.lease_gen = nil
    end
    if clear_binding or binding.clear_on_release then
        binding.clear_on_release = nil
        if not dr_pending(nv, RESERVE_OWNER, binding.lease_gen) then
            self._reserve_binding = nil
        end
    end
end

function RT:_reserve_native_chain(mgr)
    if not mgr or type(mgr._teammate_panels) ~= "table" then return nil end
    local entry = mgr._teammate_panels[h5_player_slot()]
    if type(entry) ~= "table" then return nil end
    local entry_panel = entry._panel
    if not entry_panel or not panel_alive(entry_panel) then return nil end
    local common = self._parent_panel
    if not common or not panel_alive(common) then return nil end
    if not dr_reaches_exposed(entry_panel, common) then return nil end

    local js, player_panel = safe_call(entry_panel, "child", "player")
    if js ~= CALL_OK or not player_panel or not panel_alive(player_panel) then return nil end
    local ps, player_parent = safe_call(player_panel, "parent")
    if ps ~= CALL_OK or player_parent ~= entry_panel then return nil end

    local rs, radial = safe_call(player_panel, "child", "radial_health_panel")
    if rs ~= CALL_OK or not radial or not panel_alive(radial) then return nil end
    local rp, radial_parent = safe_call(radial, "parent")
    if rp ~= CALL_OK or radial_parent ~= player_panel then return nil end

    local irs, rip = safe_call(radial, "child", "radial_rip")
    if irs ~= CALL_OK or not rip or not panel_alive(rip) then return nil end
    local ibs, rip_bg = safe_call(radial, "child", "radial_rip_bg")
    if ibs ~= CALL_OK or not rip_bg or not panel_alive(rip_bg) then return nil end
    local irp, rip_parent = safe_call(rip, "parent")
    local ibp, rip_bg_parent = safe_call(rip_bg, "parent")
    if irp ~= CALL_OK or rip_parent ~= radial then return nil end
    if ibp ~= CALL_OK or rip_bg_parent ~= radial then return nil end

    if not dr_active_container(entry_panel) or not dr_active_container(player_panel)
        or not dr_active_container(radial) then
        return nil
    end
    if not dr_leaf_readable(rip) or not dr_leaf_readable(rip_bg) then
        return nil
    end
    if not dr_reaches(player_panel, common) or not dr_reaches(radial, common)
        or not dr_reaches(rip, common) or not dr_reaches(rip_bg, common) then return nil end

    -- Publish these freshly verified handles before priority runs: a replaced
    -- but still-alive leaf keeps its old immediate parent, so a stale binding
    -- would otherwise make priority inspect the previous named child.
    h5_child_index_set(entry_panel, "player", player_panel)
    h5_child_index_set(player_panel, "radial_health_panel", radial)
    h5_child_index_set(radial, "radial_rip", rip)
    h5_child_index_set(radial, "radial_rip_bg", rip_bg)

    return entry_panel, player_panel, radial, rip, rip_bg
end

function RT:_reserve_source_state(mgr)
    local P = kyohud.hud.player
    if not P or not P._root or not P._gauge or not panel_alive(P._root) then
        return nil, "unknown"
    end
    local stock_ratio, capacity_ratio = reserve_live_source(P, mgr)
    if not stock_ratio then return nil, "live_data_invalid" end
    if capacity_ratio <= 0 then return nil, "capacity_loss" end
    if reserve_receipt_stale(P, stock_ratio, capacity_ratio) then return nil, "receipt_stale" end

    local gauge = P._gauge
    local effects = gauge._health_effects
    local stored = type(effects) == "table" and effects.stored_health or nil
    if type(stored) ~= "table" or stored.known ~= true then
        return nil, "rendered_data_mismatch"
    end
    if not dr_near(stored.ratio, stock_ratio)
        or not dr_near(stored.max_ratio, capacity_ratio) then
        return nil, "rendered_data_mismatch"
    end

    local common = self._parent_panel
    if not common or not panel_alive(common) then return nil, "owned_ancestry" end
    local prs, root_parent = safe_call(P._root, "parent")
    if prs ~= CALL_OK or root_parent ~= self._root_panel then
        return nil, "owned_ancestry"
    end
    if not dr_reaches_exposed(P._root, common) then
        return nil, "owned_exposure"
    end
    local gauge_root = gauge.root
    if not gauge_root or not panel_alive(gauge_root) then
        return nil, "owned_ancestry"
    end
    local grs, gauge_parent = safe_call(gauge_root, "parent")
    if grs ~= CALL_OK or gauge_parent ~= P._root then
        return nil, "owned_ancestry"
    end
    if not dr_reaches_exposed(gauge_root, common) then
        return nil, "owned_exposure"
    end
    local bg = gauge._stored_health_bg
    local fill = gauge._stored_health_fill
    -- ipairs would stop at a missing background and skip both checks.
    if not bg or not fill then return nil, "owned_ancestry" end
    for i = 1, 2 do
        local prim = i == 1 and bg or fill
        if not panel_alive(prim) then return nil, "owned_ancestry" end
        local ps, parent = safe_call(prim, "parent")
        if ps ~= CALL_OK or parent ~= gauge_root then
            return nil, "owned_ancestry"
        end
        if not dr_reaches(prim, common) then return nil, "owned_ancestry" end
        local vs, visible = safe_call(prim, "visible")
        if vs ~= CALL_OK or visible ~= true then
            return nil, "rendered_data_mismatch"
        end
    end

    local vs, visible = safe_call(P._root, "visible")
    if vs ~= CALL_OK or visible ~= true then
        return nil, "owned_exposure"
    end
    if not root_exposed(P._root) then
        return nil, "owned_exposure"
    end

    return true, "covered"
end

function RT:_reserve_acquire(binding)
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv.acquire) ~= "function" then return false end
    local added = binding.added
    if not binding.leased or type(added) ~= "table" then
        added = {}
        if type(nv._whitelist) == "table" then
            for _, leaf in ipairs({binding.rip, binding.rip_bg}) do
                local entry = nv._whitelist[leaf]
                if not entry then entry = {}; nv._whitelist[leaf] = entry end
                if entry.alpha ~= true then
                    added[leaf] = {alpha = entry.alpha}
                    entry.alpha = true
                end
            end
        end
    end
    local generation = binding.lease_gen
    if not binding.leased or generation == nil then
        self._reserve_lease_generation = (self._reserve_lease_generation or 0) + 1
        generation = self._reserve_lease_generation
    end
    binding.lease_gen = generation
    binding.added = added
    binding.release_pending = true
    local requests = binding.requests or {
        {id = binding.rip, property = "alpha", value = 0},
        {id = binding.rip_bg, property = "alpha", value = 0},
    }
    binding.requests = requests
    local ok = nv:acquire(RESERVE_OWNER, generation, requests)
    if ok then
        binding.leased = true
        binding.release_pending = false
        return true
    end
    binding.leased = false
    binding.release_pending = true
    return false
end

function RT:_sync_reserve_replacement_unprofiled(mgr, probe_start)
    local P = kyohud.hud.player
    local settings = kyohud.settings
    if not mgr or kyohud.settings.enable_hud_foundation ~= true
        or settings.enable_player ~= true or is_vr()
        or self._disabled or self._freeflight or not self._mounted
        or not P or not P._mounted or P._manager ~= mgr then
        self:_release_reserve_replacement(true)
        return
    end

    local binding = self._reserve_binding
    if binding and binding.release_pending then
        self:_release_reserve_replacement(false)
        binding = self._reserve_binding
        if binding and binding.release_pending then return end
    end

    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    local entry_panel = type(entry) == "table" and entry._panel or nil
    if binding and (binding.manager ~= mgr or binding.entry ~= entry
        or binding.entry_panel ~= entry_panel
        or binding.root_gen ~= self._generation) then
        self:_release_reserve_replacement(true)
        binding = self._reserve_binding
        if binding then return end
    end

    local panel, player, radial, rip, rip_bg = self:_reserve_native_chain(mgr)
    if not panel then
        if binding then self:_release_reserve_replacement(false) end
        return
    end
    if binding then
        if binding.rip ~= rip or binding.rip_bg ~= rip_bg
            or binding.radial ~= radial
            or binding.player ~= player
            or binding.entry_panel ~= panel then
            self:_release_reserve_replacement(true)
            return
        end
    end

    local fresh_ok = P._update_ran_now == true
        and P._verify_ok_now == true and P._render_verified == true
    if not fresh_ok then
        local stock, capacity = reserve_live_source(P, mgr)
        local stale = stock ~= nil and reserve_receipt_stale(P, stock, capacity)
        -- No replacement to protect on this throttled pass. A stale receipt
        -- still needs repair (including a capacity drop); an existing binding
        -- must always go through release/restore. Never skip for zero stock
        -- alone: a positive capacity still owns the empty track.
        if not binding and not stale and (stock == nil or capacity == 0) then
            if probe_start then self:_residual_record("reserve_idle", probe_start) end
            return
        end
        local hidden = not dr_root_visible(P)
        if stale then
            local repair_ok, repaired = pcall(P._repair_and_certify, P, mgr)
            if not repair_ok or repaired ~= true then
                if binding then self:_release_reserve_replacement(false) end
                return
            end
        elseif not (hidden and P._render_verified == true) then
            local probe = self._residual_probe
            local stamp = probe and probe.peak and self:_residual_stamp()
            local verify_ok, verified = pcall(P.verify, P)
            if stamp then self:_residual_record("reserve_precheck", stamp) end
            if not verify_ok or verified ~= true then
                if binding then self:_release_reserve_replacement(false) end
                return
            end
        end
    end

    local state, reason = self:_reserve_source_state(mgr)
    if not state and reason == "owned_exposure"
        and P._render_verified == true and not dr_root_visible(P)
        and reserve_live_source(P, mgr) ~= nil then
        local repair_ok, repaired = pcall(P._repair_and_certify, P, mgr)
        if repair_ok and repaired == true then
            state, reason = self:_reserve_source_state(mgr)
        end
    end
    if not state then
        if binding then self:_release_reserve_replacement(false) end
        return
    end

    if not binding then
        binding = {
            manager = mgr,
            entry = entry,
            entry_panel = panel,
            root_gen = self._generation,
            player = player,
            radial = radial,
            rip = rip,
            rip_bg = rip_bg,
            leased = false,
        }
        self._reserve_binding = binding
    end

    if not self:_reserve_acquire(binding) then
        self:_release_reserve_replacement(false)
        return
    end
    -- The lease is only authorized for a render that still certifies after the
    -- native alpha writes; otherwise fail closed and let priority take over.
    local probe = self._residual_probe
    local stamp = probe and probe.peak and self:_residual_stamp()
    local verify_ok, verified = pcall(P.verify, P)
    if stamp then self:_residual_record("reserve_final", stamp) end
    if not verify_ok or verified ~= true then
        self:_release_reserve_replacement(false)
    end
end

function RT:_reserve_replacement_post_priority_unprofiled(t)
    local binding = self._reserve_binding
    if not binding or not binding.leased then return end
    local P = kyohud.hud.player
    local released = not P or not P._root or not panel_alive(P._root)
    if not released then
        local vs, visible = safe_call(P._root, "visible")
        released = vs ~= CALL_OK or visible ~= true
    end
    if not released then
        local ar, rip_alpha = safe_call(binding.rip, "alpha")
        local ab, rip_bg_alpha = safe_call(binding.rip_bg, "alpha")
        local pr, rip_parent = safe_call(binding.rip, "parent")
        local pbg, rip_bg_parent = safe_call(binding.rip_bg, "parent")
        local vr, rip_visible = safe_call(binding.rip, "visible")
        local vbg, rip_bg_visible = safe_call(binding.rip_bg, "visible")
        if pr ~= CALL_OK or rip_parent ~= binding.radial
            or pbg ~= CALL_OK or rip_bg_parent ~= binding.radial
            or ar ~= CALL_OK or not dr_near(rip_alpha, 0, 0.0001)
            or ab ~= CALL_OK or not dr_near(rip_bg_alpha, 0, 0.0001)
            or vr ~= CALL_OK or (rip_visible ~= true and rip_visible ~= false)
            or vbg ~= CALL_OK or (rip_bg_visible ~= true and rip_bg_visible ~= false) then
            released = true
        end
    end
    if released or not root_exposed(P._root) then
        self:_release_reserve_replacement(false)
        released = true
    end
    if released and t ~= nil
        and kyohud.settings.enable_hud_foundation == true then
        self:_apply_native_priority(t, true)
    end
end

function RT:_release_copr_replacement(clear_binding)
    local binding = self._copr_binding
    if not binding then return end
    local nv = kyohud.hud.native_visibility
    if binding.leased or binding.release_pending then
        if nv and type(nv.release) == "function" then
            nv:release(COPR_OWNER, binding.lease_gen)
        end
        if dr_pending(nv, COPR_OWNER, binding.lease_gen) then
            binding.release_pending = true
            binding.certified = false
            if clear_binding then binding.clear_on_release = true end
            return
        end
        binding.release_pending = false
        dr_restore_added(binding, nv)
        binding.leased = false
        binding.certified = false
        binding.lease_gen = nil
    end
    if clear_binding or binding.clear_on_release then
        binding.clear_on_release = nil
        if not dr_pending(nv, COPR_OWNER, binding.lease_gen) then
            self._copr_binding = nil
        end
    end
end

function RT:_copr_native_chain(mgr, n)
    if not mgr or type(mgr._teammate_panels) ~= "table" then return nil end
    if type(n) ~= "number" or n < 1 or n > COPR_CHILD_MAX then return nil end
    local entry = mgr._teammate_panels[h5_player_slot()]
    if type(entry) ~= "table" then return nil end
    local entry_panel = entry._panel
    if not entry_panel or not panel_alive(entry_panel) then return nil end
    local common = self._parent_panel
    if not common or not panel_alive(common) then return nil end
    if not dr_reaches_exposed(entry_panel, common) then return nil end

    local js, player_panel = safe_call(entry_panel, "child", "player")
    if js ~= CALL_OK or not player_panel or not panel_alive(player_panel) then return nil end
    local ps, player_parent = safe_call(player_panel, "parent")
    if ps ~= CALL_OK or player_parent ~= entry_panel then return nil end

    local rs, radial = safe_call(player_panel, "child", "radial_health_panel")
    if rs ~= CALL_OK or not radial or not panel_alive(radial) then return nil end
    local rp, radial_parent = safe_call(radial, "parent")
    if rp ~= CALL_OK or radial_parent ~= player_panel then return nil end

    local cs, copr = safe_call(radial, "child", "copr_overlay_panel")
    if cs ~= CALL_OK or not copr or not panel_alive(copr) then return nil end
    local cp, copr_parent = safe_call(copr, "parent")
    if cp ~= CALL_OK or copr_parent ~= radial then return nil end

    if not dr_active_container(entry_panel) or not dr_active_container(player_panel)
        or not dr_active_container(radial) or not dr_active_container(copr) then
        return nil
    end
    if not dr_reaches(copr, common) then return nil end

    -- Recreate the native population from the parent every update: the native
    -- panel clears and rebuilds exactly the numeric children 0..n-1.
    local leaves = {}
    for i = 0, n - 1 do
        local name = tostring(i)
        local ls, leaf = safe_call(copr, "child", name)
        if ls ~= CALL_OK or not leaf or not panel_alive(leaf) then return nil end
        local lp, leaf_parent = safe_call(leaf, "parent")
        if lp ~= CALL_OK or leaf_parent ~= copr then return nil end
        if not dr_leaf_readable(leaf) then return nil end
        if not dr_reaches(leaf, common) then return nil end
        leaves[i + 1] = leaf
    end

    -- The census is required and must contain exactly the individually
    -- qualified leaves, matched by object identity, with no duplicate or extra
    -- child. This holds for table and Diesel userdata leaves, and for both
    -- string-key maps and native arrays.
    local chs, children = safe_call(copr, "children")
    if chs ~= CALL_OK or type(children) ~= "table" then return nil end
    local leaf_set = {}
    for i = 1, n do
        leaf_set[leaves[i]] = true
    end
    local seen = {}
    local count = 0
    for _, child in pairs(children) do
        count = count + 1
        if count > n then return nil end
        if not leaf_set[child] then return nil end
        if seen[child] then return nil end
        seen[child] = true
    end
    if count ~= n then return nil end

    return {
        entry = entry,
        entry_panel = entry_panel,
        player = player_panel,
        radial = radial,
        copr = copr,
        leaves = leaves,
    }
end

function RT:_copr_source_state(mgr, chain, live)
    local P = kyohud.hud.player
    if not P or not P._root or not P._gauge or not panel_alive(P._root) then
        return nil, "unknown"
    end
    live = live or copr_live_source(P, mgr)
    if not live then return nil, "live_data_invalid" end
    if type(chain) ~= "table" or type(chain.leaves) ~= "table"
        or #chain.leaves ~= live.n then
        return nil, "native_count_mismatch"
    end
    if copr_receipt_stale(P, live) then return nil, "receipt_stale" end

    local gauge = P._gauge
    local health_state = gauge._health
    if type(health_state) ~= "table" or health_state.valid ~= true
        or not dr_near(health_state.current, live.health)
        or not dr_near(health_state.total, live.health_max)
        or not dr_near(health_state.ratio, live.health_ratio) then
        return nil, "rendered_data_mismatch"
    end
    local effects = gauge._health_effects
    local copr = type(effects) == "table" and effects.copr or nil
    if type(copr) ~= "table" or copr.known ~= true or copr.active ~= true
        or not dr_near(copr.static_damage_ratio, live.ratio) then
        return nil, "rendered_data_mismatch"
    end

    local common = self._parent_panel
    if not common or not panel_alive(common) then return nil, "owned_ancestry" end
    local prs, root_parent = safe_call(P._root, "parent")
    if prs ~= CALL_OK or root_parent ~= self._root_panel then
        return nil, "owned_ancestry"
    end
    if not dr_reaches_exposed(P._root, common) then
        return nil, "owned_exposure"
    end
    local gauge_root = gauge.root
    if not gauge_root or not panel_alive(gauge_root) then
        return nil, "owned_ancestry"
    end
    local grs, gauge_parent = safe_call(gauge_root, "parent")
    if grs ~= CALL_OK or gauge_parent ~= P._root then
        return nil, "owned_ancestry"
    end
    if not dr_reaches_exposed(gauge_root, common) then
        return nil, "owned_exposure"
    end
    local health_fill = gauge.health_fill
    if not health_fill or not panel_alive(health_fill) then
        return nil, "owned_ancestry"
    end
    local hrs, fill_parent = safe_call(health_fill, "parent")
    if hrs ~= CALL_OK or fill_parent ~= gauge_root then
        return nil, "owned_ancestry"
    end
    if not dr_reaches(health_fill, common) then return nil, "owned_ancestry" end
    local markers = gauge._copr_markers
    if type(markers) ~= "table" then return nil, "owned_ancestry" end
    for i = 1, #markers do
        local marker = markers[i]
        if not marker or not panel_alive(marker) then
            return nil, "owned_ancestry"
        end
        local mps, marker_parent = safe_call(marker, "parent")
        if mps ~= CALL_OK or marker_parent ~= health_fill then
            return nil, "owned_ancestry"
        end
        if not dr_reaches(marker, common) then return nil, "owned_ancestry" end
    end

    local vs, visible = safe_call(P._root, "visible")
    if vs ~= CALL_OK or visible ~= true then
        return nil, "owned_exposure"
    end
    if not root_exposed(P._root) then
        return nil, "owned_exposure"
    end

    return {ratio = live.ratio, n = live.n, health_ratio = live.health_ratio},
        "covered"
end

function RT:_copr_acquire(binding)
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv.acquire) ~= "function" then return false end
    local leaves = binding.leaves
    if type(leaves) ~= "table" or #leaves < 1 or #leaves > COPR_CHILD_MAX then
        return false
    end
    local added = binding.added
    if not binding.leased or type(added) ~= "table" then
        added = {}
        if type(nv._whitelist) == "table" then
            for i = 1, #leaves do
                local leaf = leaves[i]
                local entry = nv._whitelist[leaf]
                if not entry then entry = {}; nv._whitelist[leaf] = entry end
                if entry.alpha ~= true then
                    added[leaf] = {alpha = entry.alpha}
                    entry.alpha = true
                end
            end
        end
    end
    local generation = binding.lease_gen
    if not binding.leased or generation == nil then
        self._copr_lease_generation = (self._copr_lease_generation or 0) + 1
        generation = self._copr_lease_generation
    end
    binding.lease_gen = generation
    binding.added = added
    binding.release_pending = true
    local requests = {}
    for i = 1, #leaves do
        requests[i] = {id = leaves[i], property = "alpha", value = 0}
    end
    local ok = nv:acquire(COPR_OWNER, generation, requests)
    if ok then
        binding.leased = true
        binding.release_pending = false
        return true
    end
    binding.leased = false
    binding.release_pending = true
    return false
end

function RT:_sync_copr_replacement_unprofiled(mgr)
    local P = kyohud.hud.player
    local settings = kyohud.settings
    if not mgr or kyohud.settings.enable_hud_foundation ~= true
        or settings.enable_player ~= true or is_vr()
        or self._disabled or self._freeflight or not self._mounted
        or not P or not P._mounted or P._manager ~= mgr then
        self:_release_copr_replacement(true)
        return
    end

    local binding = self._copr_binding
    if binding and binding.release_pending then
        self:_release_copr_replacement(false)
        binding = self._copr_binding
        if binding and binding.release_pending then return end
    end

    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    local entry_panel = type(entry) == "table" and entry._panel or nil
    if binding and (binding.manager ~= mgr or binding.entry ~= entry
        or binding.entry_panel ~= entry_panel
        or binding.root_gen ~= self._generation) then
        self:_release_copr_replacement(true)
        binding = self._copr_binding
        if binding then return end
    end

    local live = copr_live_source(P, mgr)
    if not live then
        if binding then self:_release_copr_replacement(false) end
        return
    end

    local fresh_ok = P._update_ran_now == true
        and P._verify_ok_now == true and P._render_verified == true
    if not fresh_ok then
        local stale = copr_receipt_stale(P, live)
        local hidden = not dr_root_visible(P)
        if stale then
            local repair_ok, repaired = pcall(P._repair_and_certify, P, mgr)
            if not repair_ok or repaired ~= true then
                if binding then self:_release_copr_replacement(false) end
                return
            end
            live = copr_live_source(P, mgr)
            if not live then
                if binding then self:_release_copr_replacement(false) end
                return
            end
        elseif not (hidden and P._render_verified == true) then
            local verify_ok, verified = pcall(P.verify, P)
            if not verify_ok or verified ~= true then
                if binding then self:_release_copr_replacement(false) end
                return
            end
        end
    end

    if binding and (binding.source_unit ~= live.unit
        or binding.source_damage ~= live.damage) then
        -- The effective source object changed: restore every exact notch first,
        -- then reacquire only on a later certified update.
        self:_release_copr_replacement(true)
        return
    end
    local chain = self:_copr_native_chain(mgr, live.n)
    if not chain then
        if binding then self:_release_copr_replacement(false) end
        return
    end
    if binding then
        local same = binding.copr == chain.copr
            and binding.radial == chain.radial
            and binding.player == chain.player
            and binding.entry_panel == chain.entry_panel
            and type(binding.leaves) == "table"
            and #binding.leaves == #chain.leaves
        if same then
            for i = 1, #chain.leaves do
                if binding.leaves[i] ~= chain.leaves[i] then same = false; break end
            end
        end
        if not same then
            self:_release_copr_replacement(true)
            binding = self._copr_binding
            if binding then return end
        end
    end

    local state, reason = self:_copr_source_state(mgr, chain, live)
    if not state and reason == "owned_exposure"
        and P._render_verified == true and not dr_root_visible(P)
        and copr_live_source(P, mgr) ~= nil then
        local repair_ok, repaired = pcall(P._repair_and_certify, P, mgr)
        if repair_ok and repaired == true then
            state, reason = self:_copr_source_state(mgr, chain, live)
            chain = self:_copr_native_chain(mgr, live.n)
            if chain and binding then
                local same = binding.copr == chain.copr
                    and binding.radial == chain.radial
                    and binding.player == chain.player
                    and binding.entry_panel == chain.entry_panel
                    and type(binding.leaves) == "table"
                    and #binding.leaves == #chain.leaves
                if same then
                    for i = 1, #chain.leaves do
                        if binding.leaves[i] ~= chain.leaves[i] then same = false; break end
                    end
                end
                if not same then state = nil end
            elseif not chain then
                state = nil
            end
        end
    end
    if not state then
        if binding then self:_release_copr_replacement(false) end
        return
    end

    if not binding then
        binding = {
            manager = mgr,
            entry = entry,
            entry_panel = chain.entry_panel,
            root_gen = self._generation,
            player = chain.player,
            radial = chain.radial,
            copr = chain.copr,
            leaves = chain.leaves,
            source_unit = live.unit,
            source_damage = live.damage,
            leased = false,
            certified = false,
        }
        self._copr_binding = binding
    else
        binding.leaves = chain.leaves
        binding.copr = chain.copr
        binding.player = chain.player
        binding.radial = chain.radial
        binding.entry_panel = chain.entry_panel
    end
    binding.certified = false

    if not self:_copr_acquire(binding) then
        self:_release_copr_replacement(false)
        return
    end
    -- The lease is only authorized for a render that still certifies after the
    -- native alpha writes; otherwise fail closed and let priority take over.
    local verify_ok, verified = pcall(P.verify, P)
    if not verify_ok or verified ~= true then
        self:_release_copr_replacement(false)
        return
    end
    binding.certified = true
end

function RT:_copr_replacement_post_priority_unprofiled(t)
    local binding = self._copr_binding
    if not binding or not binding.leased then return end
    local released = false
    local function release()
        if released then return end
        released = true
        self:_release_copr_replacement(false)
    end
    local P = kyohud.hud.player
    if not P or not P._root or not panel_alive(P._root) then
        release()
    else
        local vs, visible = safe_call(P._root, "visible")
        if vs ~= CALL_OK or visible ~= true then
            release()
        end
    end
    if not released then
        local copr = binding.copr
        local cp, copr_parent = safe_call(copr, "parent")
        local leaves = binding.leaves
        if cp ~= CALL_OK or copr_parent ~= binding.radial
            or type(leaves) ~= "table"
            or #leaves < 1 or #leaves > COPR_CHILD_MAX then
            release()
        else
            for i = 1, #leaves do
                local leaf = leaves[i]
                local ap, leaf_parent = safe_call(leaf, "parent")
                local aa, alpha = safe_call(leaf, "alpha")
                local av, vis = safe_call(leaf, "visible")
                if ap ~= CALL_OK or leaf_parent ~= copr
                    or aa ~= CALL_OK or not dr_near(alpha, 0, 0.0001)
                    or av ~= CALL_OK or (vis ~= true and vis ~= false) then
                    release()
                    break
                end
            end
        end
    end
    if not released then
        if not root_exposed(P._root) then
            release()
        end
    end
    if released and t ~= nil
        and kyohud.settings.enable_hud_foundation == true then
        self:_apply_native_priority(t, true)
    end
end

local function local_deck_binding_group_ok(rt, key, leaves, binding)
    if type(binding) ~= "table" then return false end
    if binding.group_key ~= key then return false end
    local state = rt._h5_groups and rt._h5_groups[key]
    if not state or state._release_pending == true then return false end
    if (state.property or "alpha") ~= "alpha" then return false end
    if state.manager ~= binding.manager or state.entry_panel ~= binding.entry_panel
        or state.root_gen ~= binding.root_gen then
        return false
    end
    return h5_same_targets(state.targets, leaves)
end

-- Temporary opt-in engine diagnostic. These fields are observation only, never
-- render certificates. The reserved lifetime budget survives chunk reloads.
if RT._stoic_trace_enabled == true then
    RT._maniac_diag_emitted = RT._maniac_diag_emitted or 0
    RT._maniac_diag_observed = RT._maniac_diag_observed or 0
end

function RT:_maniac_diag_live()
    return self._stoic_trace_enabled == true and self._maniac_diag_active == true
        and self._maniac_diag_done ~= true
end

-- Only exact local paths; no traversal of the native HUD population.
local function maniac_diag_positive(self)
    local P = kyohud.hud.player
    if not P or P._mounted ~= true or P._manager ~= self._manager
        or not kyohud.settings.enable_player or not self._mounted then return false end
    local panels = self._manager and self._manager._teammate_panels
    local entry = panels and panels[h5_player_slot()]
    local player = entry and h5_child_verified(entry._panel, "player")
    local radial = player and h5_child_verified(player, "radial_health_panel")
    for i = 1, 2 do
        local name = i == 1 and "radial_info_meter_bg" or "radial_info_meter"
        local leaf = radial and h5_child_verified(radial, name)
        if leaf then
            local s, visible = safe_call(leaf, "visible")
            local cs, c = safe_call(leaf, "color")
            if s == CALL_OK and visible == true and cs == CALL_OK
                and c and finite(c.r) and c.r > 0 then return true end
        end
    end
    return false
end

function RT:_maniac_diag_poll(count_pass)
    if self._stoic_trace_enabled ~= true or self._maniac_diag_done == true then return end
    if self._maniac_diag_observed >= 120 then self._maniac_diag_done = true; return end
    if self._maniac_diag_active ~= true then
        local ok, positive = pcall(maniac_diag_positive, self)
        if not ok or positive ~= true then return end
        self._maniac_diag_active = true
    end
    if count_pass then
        if self._maniac_diag_observed >= 120 then
            self._maniac_diag_done = true
            return
        end
        self._maniac_diag_observed = self._maniac_diag_observed + 1
    end
end

local function maniac_diag_value(value)
    local kind = type(value)
    if kind == "string" then return value:gsub("%s", "_"):sub(1, 120) end
    if kind == "number" or kind == "boolean" then return tostring(value) end
    return kind == "nil" and "unknown" or kind
end

function RT:_maniac_diag_report(verifier, predicate, property, expected, actual, index, detail)
    if not self:_maniac_diag_live() then return end
    local phase = self._maniac_diag_phase or "pre_priority"
    local line = "phase=" .. phase .. " kind=maniac verifier=" .. verifier
        .. " predicate=" .. predicate .. " property=" .. tostring(property or "unknown")
        .. " expected=" .. maniac_diag_value(expected) .. " actual=" .. maniac_diag_value(actual)
        .. " index=" .. tostring(index or "unknown")
    if detail then line = line .. " " .. detail end
    local seen = self._maniac_diag_seen
    if not seen then seen = {}; self._maniac_diag_seen = seen end
    if seen[line] then return end
    seen[line] = true
    -- Snapshot once per new refusal, never on deduplicated steady failures.
    -- Cache flags below describe observed data, NOT validated source proof.
    local P = kyohud.hud.player
    local _, root_visible = safe_call(P and P._root, "visible")
    local _, root_alpha = safe_call(P and P._root, "alpha")
    local g = P and P._gauge
    local effects = g and g._health_effects
    local im = type(effects) == "table" and effects.info_meter or nil
    local pub = g and g._info_meter_publication
    line = line .. " root_visible=" .. maniac_diag_value(root_visible)
        .. " root_alpha=" .. maniac_diag_value(root_alpha)
        .. " source_cache_known=" .. tostring(type(im) == "table" and im.known == true)
        .. " publication_known=" .. tostring(type(pub) == "table" and pub.known == true)
    self._maniac_diag_emitted = self._maniac_diag_emitted + 1
    if phase == "sync" then self._maniac_diag_pending = true end
    if type(log) == "function" then pcall(log, "[KyoHUD][ManiacDiag] " .. line) end
    if self._maniac_diag_emitted >= 12 then self._maniac_diag_done = true end
end

function RT:_maniac_diag_priority()
    if not self:_maniac_diag_live() or not self._maniac_diag_pending then return end
    self._maniac_diag_pending = nil
    local P = kyohud.hud.player
    local root = P and P._root
    local _, visible = safe_call(root, "visible")
    local exposed = root_exposed(root)
    local previous = self._maniac_diag_phase
    self._maniac_diag_phase = "priority"
    self:_maniac_diag_report("sync", "before_native_priority", "root_exposed", true, exposed, nil,
        "root_visible=" .. tostring(visible) .. " root_exposed=" .. tostring(exposed))
    self._maniac_diag_phase = previous
end

local function local_deck_root_exposed(P)
    return P and root_exposed(P._root) or false
end

-- Reuse the per-frame player certification when the main update already ran;
-- event-driven backdrop passes without a fresh update fall back to one real
-- verifier call, never to a guess. A valid perk kind routes to that channel's
-- fresh targeted verifier after the same root exposure eligibility; the caller
-- flags are never promoted.
local LOCAL_DECK_PERK_KINDS = {maniac = true, absorption = true, dodge = true}

local function local_deck_owned_verified(P, kind)
    -- Only the installed player verifier implements the cumulative exposure
    -- test. Interposed methods and first-refusal diagnostics keep both walks.
    local fused = P and LOCAL_DECK_PERK_KINDS[kind] and type(P.verify_perk) == "function"
        and P.verify_perk == P._exposure_verifier and not RT:_maniac_diag_live()
    if not fused and not local_deck_root_exposed(P) then
        if kind == "maniac" and RT:_maniac_diag_live() then
            -- Read only the failing owned ancestry, before priority can hide it.
            local ancestor = P and P._root
            for hop = 1, 32 do
                local vs, visible = safe_call(ancestor, "visible")
                local als, alpha = safe_call(ancestor, "alpha")
                if vs ~= CALL_OK or visible ~= true or als ~= CALL_OK
                    or not finite(alpha) or alpha <= 0 then
                    RT:_maniac_diag_report("sync", "root_exposure", "visible_alpha",
                        "true_positive", visible, hop, "ancestor_alpha=" .. tostring(alpha))
                    break
                end
                local ps, parent = safe_call(ancestor, "parent")
                if ps ~= CALL_OK or parent == nil then
                    RT:_maniac_diag_report("sync", "root_exposure", "parent_chain", "exposed", ps, hop)
                    break
                end
                ancestor = parent
            end
        end
        return false
    end
    if kind ~= nil then
        if LOCAL_DECK_PERK_KINDS[kind] ~= true then return false end
        if type(P.verify_perk) ~= "function" then return false end
        local stamp = RT:_residual_stamp()
        local ok, verified
        if fused then
            ok, verified = pcall(P.verify_perk, P, kind, NATIVE_DEPTH)
        else
            ok, verified = pcall(P.verify_perk, P, kind)
        end
        if stamp then RT:_residual_record("perk_owned_verify", stamp, fused and "perk_exposure_fused" or nil) end
        return ok and verified == true
    end
    if P._update_ran_now == true then
        return P._verify_ok_now == true and P._render_verified == true
    end
    if P._render_verified ~= true then return false end
    local ok, verified = pcall(P.verify, P)
    return ok and verified == true
end

function RT:_perk_owned_verified(kind)
    return local_deck_owned_verified(kyohud.hud.player, kind)
end

-- Fresh detached copy of a real actors info-meter capture, validated for the
-- managed Maniac publication commit.
local function local_maniac_fresh(fresh)
    if type(fresh) ~= "table" or fresh.known ~= true then return nil end
    local current, total, max = fresh.current, fresh.total, fresh.max
    if not finite(current) or current < 0 then return nil end
    if not finite(total) or total < 0 then return nil end
    if not finite(max) or max <= 0 then return nil end
    return {known = true, current = current, total = total, max = max}
end

-- The owned Maniac source: a real managed publication bound to the current
-- manager/entry/radial/root generation wins over the possibly stale
-- health-effects cache; the legacy cache remains only the unmanaged fallback.
local function local_maniac_data(P, rt, entry, radial)
    local gauge = P and P._gauge
    local pub = gauge and gauge._info_meter_publication or nil
    if type(pub) == "table" and pub.known == true then
        local stamp = rt and rt._maniac_publication or nil
        if type(stamp) == "table" and stamp.manager == rt._manager
            and stamp.root_gen == rt._generation
            and stamp.entry == entry and stamp.radial == radial
            and stamp.entry_panel == entry._panel then
            if not finite(pub.current) or pub.current < 0 then
                if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_invalid_publication", "current", "finite_valid", pub.current) end
                return nil
            end
            if not finite(pub.total) or pub.total < 0 then
                if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_invalid_publication", "total", "finite_valid", pub.total) end
                return nil
            end
            if not finite(pub.max) or pub.max <= 0 then
                if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_invalid_publication", "max", "finite_valid", pub.max) end
                return nil
            end
            if pub.total <= 0 and pub.current <= 0 then
                if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_inactive_publication", "current_total", "positive", 0) end
                return nil
            end
            return pub
        end
    end
    local effects = gauge and gauge._health_effects
    local im = type(effects) == "table" and effects.info_meter or nil
    if type(im) ~= "table" or im.known ~= true then
        if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_unknown", "known", true, type(im) == "table" and im.known) end
        return nil
    end
    if not finite(im.current) or im.current < 0 then
        if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_invalid_cache", "current", "finite_valid", im.current) end
        return nil
    end
    if not finite(im.total) or im.total < 0 then
        if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_invalid_cache", "total", "finite_valid", im.total) end
        return nil
    end
    if not finite(im.max) or im.max <= 0 then
        if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_invalid_cache", "max", "finite_valid", im.max) end
        return nil
    end
    if im.total <= 0 and im.current <= 0 then
        if rt:_maniac_diag_live() then rt:_maniac_diag_report("sync", "source_inactive_cache", "current_total", "positive", 0) end
        return nil
    end
    return im
end

local function local_dodge_fresh(fresh)
    if type(fresh) ~= "table" or fresh.known ~= true then return nil end
    local current, total, ratio = fresh.current, fresh.total, fresh.ratio
    if not finite(current) or current < 0 then return nil end
    if not finite(total) or total < 0 then return nil end
    if not finite(ratio) or ratio < 0 or ratio > 1 then return nil end
    if total > 0 then
        local expected = current / total
        if expected < 0 then expected = 0 elseif expected > 1 then expected = 1 end
        if math.abs(ratio - expected) > 1e-6 then return nil end
    elseif current > 0 then
        return nil
    end
    return {known = true, current = current, total = total, ratio = ratio}
end

local function local_dodge_data(P, f)
    if f then return f end
    local gauge = P and P._gauge
    local effects = gauge and gauge._health_effects
    local cr = type(effects) == "table" and effects.custom_radial or nil
    if type(cr) ~= "table" or cr.known ~= true then return nil end
    if not finite(cr.current) or cr.current < 0 then return nil end
    if not finite(cr.total) or cr.total <= 0 then return nil end
    if not finite(cr.ratio) or cr.ratio < 0 or cr.ratio > 1 then return nil end
    local expected = cr.current / cr.total
    if not finite(expected) then return nil end
    if expected < 0 then expected = 0 elseif expected > 1 then expected = 1 end
    if math.abs(cr.ratio - expected) > 1e-6 then return nil end
    if cr.ratio <= 0 then return nil end
    return cr
end

-- Read the native radial_custom leaf without mutating it. Visibility, alpha and
-- the shader progress color are the only dodge source the runtime needs once
-- the captured custom_radial channel is unavailable.
local function local_dodge_leaf_state(leaf, held)
    if not leaf or not panel_alive(leaf) then return nil end
    local vs, visible = safe_call(leaf, "visible")
    local as, alpha = safe_call(leaf, "alpha")
    if vs ~= CALL_OK or as ~= CALL_OK then return nil end
    if visible ~= true or (not held and (not finite(alpha) or alpha <= 0.0001)) then return false end
    local ratio
    local cs, color = safe_call(leaf, "color")
    if cs == CALL_OK and color ~= nil then
        local ok, r = pcall(function() return color.r end)
        if ok and finite(r) and r >= 0 and r <= 1 then ratio = r end
    end
    return true, ratio
end

function RT:_release_local_maniac()
    if self._h5_groups and self._h5_groups[H5_LOCAL_MANIAC_GROUP] then
        self:_h5_release_group(H5_LOCAL_MANIAC_GROUP)
    end
    local binding = self._maniac_binding
    if binding then
        binding.leased = false
        binding.certified = false
    end
    if not (self._h5_groups and self._h5_groups[H5_LOCAL_MANIAC_GROUP]) then
        self._maniac_binding = nil
    end
    -- An actual source/identity release also drops the managed publication
    -- binding and the gauge's owned publication, so a stale applied source can
    -- never outlive the lease it was proven against.
    if self._maniac_publication ~= nil then
        self._maniac_publication = nil
        local gauge = kyohud.hud.player and kyohud.hud.player._gauge
        if gauge and type(gauge.apply_info_meter) == "function" then
            pcall(gauge.apply_info_meter, gauge, nil)
        end
    end
end

function RT:_release_local_dodge()
    if self._h5_groups and self._h5_groups[H5_LOCAL_DODGE_GROUP] then
        self:_h5_release_group(H5_LOCAL_DODGE_GROUP)
    end
    local binding = self._dodge_binding
    if binding then
        binding.leased = false
        binding.certified = false
    end
    if not (self._h5_groups and self._h5_groups[H5_LOCAL_DODGE_GROUP]) then
        self._dodge_binding = nil
    end
    -- The runtime owns the blue bar: a release always hides it so a stale
    -- visible rectangle can never outlive the native lease.
    local gauge = kyohud.hud.player and kyohud.hud.player._gauge
    if gauge and type(gauge.apply_dodge) == "function" then
        pcall(gauge.apply_dodge, gauge, nil)
    end
end

-- Local Maniac: the owned gauge info meter replaces radial_info_meter and
-- radial_info_meter_bg. The two native leaves are leased alpha 0 through the
-- local H5 group only after the exact owned primitives are visible and the
-- player render certifies. Any proof failure releases the group and fails
-- closed to the unchanged native-priority guard.
function RT:_sync_local_maniac()
    local P = kyohud.hud.player
    local settings = kyohud.settings
    local mgr = self._manager
    if not P or P._mounted ~= true or P._manager ~= mgr
        or kyohud.settings.enable_hud_foundation ~= true
        or settings.enable_player ~= true or is_vr()
        or self._disabled or self._freeflight or not self._mounted then
        if self:_maniac_diag_live() then self:_maniac_diag_report("sync", "player_eligibility", "eligibility", true, false) end
        self:_release_local_maniac()
        return
    end
    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    local entry_panel = type(entry) == "table" and entry._panel or nil
    if not entry_panel or not panel_alive(entry_panel) then
        if self:_maniac_diag_live() then self:_maniac_diag_report("sync", "native_entry", "eligibility", true, false) end
        self:_release_local_maniac()
        return
    end
    local player = h5_child_verified(entry_panel, "player")
    local radial = player and h5_child_verified(player, "radial_health_panel") or nil
    if not radial or not panel_alive(radial) then
        if self:_maniac_diag_live() then self:_maniac_diag_report("sync", "native_radial", "eligibility", true, false) end
        self:_release_local_maniac()
        return
    end
    local gauge = P._gauge
    local bg = gauge and gauge._info_meter_bg or nil
    local fill = gauge and gauge._info_meter_fill or nil
    if not bg or not panel_alive(bg) or not fill or not panel_alive(fill) then
        if self:_maniac_diag_live() then self:_maniac_diag_report("sync", "owned_info_primitives", "eligibility", true, false) end
        self:_release_local_maniac()
        return
    end
    local bs, bg_visible = safe_call(bg, "visible")
    local fs, fill_visible = safe_call(fill, "visible")
    if bs ~= CALL_OK or bg_visible ~= true
        or fs ~= CALL_OK or fill_visible ~= true then
        if self:_maniac_diag_live() then
            if bs ~= CALL_OK or bg_visible ~= true then
                self:_maniac_diag_report("sync", "owned_info_visibility", "info_bg_visible", true, bg_visible)
            else
                self:_maniac_diag_report("sync", "owned_info_visibility", "info_fill_visible", true, fill_visible)
            end
        end
        self:_release_local_maniac()
        return
    end
    -- The publication binding needs the current entry/radial identity, so the
    -- source read happens after the exact panel chain is resolved.
    local im = local_maniac_data(P, self, entry, radial)
    if not im then
        self:_release_local_maniac()
        return
    end
    local leaves = {}
    local rim = h5_child_verified(radial, "radial_info_meter")
    if rim then leaves[#leaves + 1] = rim end
    local rimbg = h5_child_verified(radial, "radial_info_meter_bg")
    if rimbg then leaves[#leaves + 1] = rimbg end
    if #leaves < 1 then
        if self:_maniac_diag_live() then self:_maniac_diag_report("sync", "native_info_leaves", "eligibility", true, false) end
        self:_release_local_maniac()
        return
    end
    if not local_deck_owned_verified(P, "maniac") then
        self:_release_local_maniac()
        return
    end

    local binding = self._maniac_binding
    if binding and (binding.manager ~= mgr or binding.entry ~= entry
        or binding.entry_panel ~= entry_panel or binding.radial ~= radial
        or binding.root_gen ~= self._generation
        or not h5_same_targets(binding.leaves, leaves)) then
        self:_release_local_maniac()
        binding = nil
    end
    if not binding then
        binding = {
            manager = mgr,
            entry = entry,
            entry_panel = entry_panel,
            root_gen = self._generation,
            player = player,
            radial = radial,
            leaves = leaves,
            group_key = H5_LOCAL_MANIAC_GROUP,
            leased = false,
            certified = false,
        }
        self._maniac_binding = binding
    else
        binding.manager = mgr
        binding.entry = entry
        binding.entry_panel = entry_panel
        binding.root_gen = self._generation
        binding.player = player
        binding.radial = radial
        binding.leaves = leaves
    end
    -- Always reassert the lease: this readbacks the exact alpha 0 and fails
    -- closed if a third party rewrote the native value.
    local acquired = self:_h5_acquire_group(H5_LOCAL_MANIAC_GROUP, leaves, {
        entry_panel = entry_panel,
        manager = mgr,
        root_gen = self._generation,
    })
    if not local_deck_binding_group_ok(self, H5_LOCAL_MANIAC_GROUP, leaves, binding) then
        self:_release_local_maniac()
        return
    end
    -- Skip the second local verify only when the exact receipt readback path
    -- already proved this same-frame lease (pre-verify ran above); every
    -- acquire/fallback path still runs the full second verify.
    if acquired ~= H5_SYNC_RECEIPT_OK and not local_deck_owned_verified(P, "maniac") then
        self:_release_local_maniac()
        return
    end
    binding.leased = true
    binding.certified = true
end

-- Local dodge: radial_custom is excluded from the priority scan. This sync is
-- the single driver of the owned blue gauge bar: it reads the native
-- radial_custom leaf, renders and certifies the owned primitives from that
-- state, and only then leases the native leaf alpha 0. The lease is never gated
-- on a previous gauge frame; any inactive/lost/held-mismatched leaf releases,
-- hides the owned bar and restores the exact native alpha.
function RT:_sync_local_dodge(fresh)
    local P = kyohud.hud.player
    local settings = kyohud.settings
    local mgr = self._manager
    if not P or P._mounted ~= true or P._manager ~= mgr
        or kyohud.settings.enable_hud_foundation ~= true
        or settings.enable_player ~= true or is_vr()
        or self._disabled or self._freeflight or not self._mounted then
        self:_release_local_dodge()
        return
    end
    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    local entry_panel = type(entry) == "table" and entry._panel or nil
    if not entry_panel or not panel_alive(entry_panel) then
        self:_release_local_dodge()
        return
    end
    local player = h5_child_verified(entry_panel, "player")
    local radial = player and h5_child_verified(player, "radial_health_panel") or nil
    if not radial or not panel_alive(radial) then
        self:_release_local_dodge()
        return
    end
    local custom = h5_child_verified(radial, "radial_custom")
    if not custom then
        self:_release_local_dodge()
        return
    end
    local probe = self._residual_probe
    local stamp = probe and probe.peak and self:_residual_stamp()
    -- Validate the previous lease before rendering anything: a stale binding is
    -- dropped here so a later harness/render change cannot hide the owned bar
    -- after it was already applied for this frame.
    local binding = self._dodge_binding
    if binding and (binding.manager ~= mgr or binding.entry ~= entry
        or binding.entry_panel ~= entry_panel or binding.radial ~= radial
        or binding.root_gen ~= self._generation
        or type(binding.leaves) ~= "table" or #binding.leaves ~= 1 or binding.leaves[1] ~= custom) then
        self:_release_local_dodge()
        binding = nil
    end
    local held = binding ~= nil and binding.leased == true
    local active, shader_ratio = local_dodge_leaf_state(custom, held)
    if not active then
        self:_release_local_dodge()
        if stamp then self:_residual_record("perk_dodge_idle", stamp) end
        return
    end
    local gauge = P._gauge
    if not gauge or type(gauge.apply_dodge) ~= "function" then
        self:_release_local_dodge()
        return
    end
    local fresh_data = local_dodge_fresh(fresh)
    -- A validated fresh source is authoritative. An ordinary tick without one
    -- must never overwrite the last authoritative publication with a stale gauge
    -- cache; fail closed instead so the owned bar cannot resurrect a superseded
    -- ratio after the real publication that replaced it.
    if fresh_data == nil and gauge._dodge_fresh_authoritative == true then
        self:_release_local_dodge()
        return
    end
    -- Prefer the fresh managed channel; otherwise the live captured ratio. A
    -- validated zero shader source releases the owned bar instead of falling
    -- back to the last held ratio.
    local cr = local_dodge_data(P, fresh_data)
    if cr ~= nil and finite(cr.ratio) and cr.ratio <= 0 then
        self:_release_local_dodge()
        return
    end
    local ratio = 1
    if cr ~= nil and finite(cr.ratio) and cr.ratio > 0 then
        ratio = cr.ratio
    elseif finite(shader_ratio) and shader_ratio > 0 then
        ratio = shader_ratio
    elseif held and finite(binding.ratio) and binding.ratio > 0 then
        ratio = binding.ratio
    end
    local apply_ok, applied, changed = pcall(gauge.apply_dodge, gauge, ratio,
        fresh_data ~= nil)
    if not apply_ok or applied ~= true then
        self:_release_local_dodge()
        return
    end
    if changed then
        local verify_ok, verified = pcall(P.verify, P)
        if not verify_ok or verified ~= true then
            self:_release_local_dodge()
            return
        end
    end
    if not local_deck_owned_verified(P, "dodge") then
        self:_release_local_dodge()
        return
    end
    local leaves = {custom}
    if not binding then
        binding = {
            manager = mgr,
            entry = entry,
            entry_panel = entry_panel,
            root_gen = self._generation,
            player = player,
            radial = radial,
            leaves = leaves,
            group_key = H5_LOCAL_DODGE_GROUP,
            leased = false,
            certified = false,
        }
        self._dodge_binding = binding
    else
        binding.manager = mgr
        binding.entry = entry
        binding.entry_panel = entry_panel
        binding.root_gen = self._generation
        binding.player = player
        binding.radial = radial
        binding.leaves = leaves
    end
    binding.ratio = ratio
    -- Always reassert the lease: this readbacks the exact alpha 0 and fails
    -- closed if a third party rewrote the native value.
    self:_h5_acquire_group(H5_LOCAL_DODGE_GROUP, leaves, {
        entry_panel = entry_panel,
        manager = mgr,
        root_gen = self._generation,
    })
    if not local_deck_binding_group_ok(self, H5_LOCAL_DODGE_GROUP, leaves, binding) then
        self:_release_local_dodge()
        return
    end
    if not local_deck_owned_verified(P, "dodge") then
        self:_release_local_dodge()
        return
    end
    binding.leased = true
    binding.certified = true
end

-- Managed publication commit: render and certify the owned bar from the fresh
-- actors source only. Native acquisition stays in the seam transaction exit so
-- the exact leaves are re-masked once, after this proof succeeds.
function RT:_perk_dodge_commit(rec, fresh)
    local P = kyohud.hud.player
    if not P or type(rec) ~= "table" or rec.kind ~= "dodge" then return false end
    if rec.generation ~= self._generation then return false end
    local radial = rec.radial
    if not radial or not panel_alive(radial) then return false end
    local f = local_dodge_fresh(fresh)
    if not f then return false end
    local gauge = P._gauge
    if not gauge or type(gauge.apply_dodge) ~= "function" then return false end
    if f.ratio <= 0 then
        pcall(gauge.apply_dodge, gauge, nil)
        rec._dodge_outcome = "zero"
        rec._dodge_ratio = nil
        return true
    end
    local ok, applied = pcall(gauge.apply_dodge, gauge, f.ratio, true)
    if not ok or applied ~= true then return false end
    -- Re-prove the owned render from the real panel state on every positive
    -- publication, even when the applied ratio is unchanged: a same-ratio event
    -- may otherwise reuse a stale owned proof before the native leaves are
    -- re-masked. The fresh targeted certifier is never cached; never assume it.
    if not local_deck_owned_verified(P, "dodge") then return false end
    rec._dodge_outcome = "ok"
    rec._dodge_ratio = f.ratio
    return true
end

-- Managed Maniac publication commit: apply the fresh actors capture as the
-- owned info-meter publication bound to the committing entry/generation,
-- refresh the real owned gauge through the real capture path so the gauge
-- cache and the publication agree, then certify with the fresh targeted
-- verifier. Native acquisition stays in the seam transaction exit so the
-- exact leaves are re-masked once, after this proof succeeds. The gauge cache
-- is never hand-written here and the publication is never a certificate.
function RT:_perk_maniac_commit(rec, fresh)
    local P = kyohud.hud.player
    if not P or type(rec) ~= "table" or rec.kind ~= "maniac" then return false end
    if rec.generation ~= self._generation then return false end
    local radial = rec.radial
    if not radial or not panel_alive(radial) then return false end
    local f = local_maniac_fresh(fresh)
    if not f then return false end
    local gauge = P._gauge
    if not gauge or type(gauge.apply_info_meter) ~= "function" then return false end
    local ok, applied = pcall(gauge.apply_info_meter, gauge, f)
    if not ok or applied ~= true then return false end
    self._maniac_publication = {
        manager = rec.manager,
        entry = rec.entry,
        entry_panel = rec.entry and rec.entry._panel or nil,
        radial = radial,
        root_gen = rec.generation,
    }
    if type(P._capture_and_render) == "function" then
        local captured = pcall(P._capture_and_render, P, rec.manager)
        if not captured then return false end
    end
    return local_deck_owned_verified(P, "maniac") == true
end

local function local_deck_post_priority(rt, t, key, binding)
    if not binding or binding.leased ~= true then return end
    local released = false
    local function release()
        if released then return end
        released = true
        if key == H5_LOCAL_MANIAC_GROUP then
            rt:_release_local_maniac()
        elseif key == "local_p_absorption" then
            rt:_release_local_absorption()
        else
            rt:_release_local_dodge()
        end
    end
    local P = kyohud.hud.player
    if not P or not P._root or not panel_alive(P._root) then
        release()
    else
        local vs, visible = safe_call(P._root, "visible")
        if vs ~= CALL_OK or visible ~= true then release() end
    end
    if not released then
        local state = rt._h5_groups and rt._h5_groups[key]
        if not state or state._release_pending == true
            or state.property ~= "alpha" then
            release()
        end
    end
    if not released then
        local leaves = binding.leaves
        if type(leaves) ~= "table" or #leaves < 1 then
            release()
        else
            for i = 1, #leaves do
                local leaf = leaves[i]
                local ap, parent = safe_call(leaf, "parent")
                local aa, alpha = safe_call(leaf, "alpha")
                if ap ~= CALL_OK or parent ~= binding.radial
                    or aa ~= CALL_OK or not dr_near(alpha, 0, 0.0001) then
                    release()
                    break
                end
            end
        end
    end
    if not released then
        if not root_exposed(P._root) then
            release()
        end
    end
    if released and t ~= nil
        and kyohud.settings.enable_hud_foundation == true then
        rt:_apply_native_priority(t, true)
    end
end

function RT:_local_maniac_post_priority(t)
    local_deck_post_priority(self, t, H5_LOCAL_MANIAC_GROUP, self._maniac_binding)
    local_deck_post_priority(self, t, "local_p_absorption", self._absorption_binding)
end

function RT:_local_dodge_post_priority(t)
    local_deck_post_priority(self, t, H5_LOCAL_DODGE_GROUP, self._dodge_binding)
end

function RT:_hacker_active_allowed(mgr, E)
    if kyohud.settings.enable_hud_foundation ~= true
        or kyohud.settings.enable_equipment ~= true then return false end
    if is_vr() or self._disabled == true or self._freeflight == true
        or self._mounted ~= true then return false end
    if not mgr or not managers or managers.hud ~= mgr then return false end
    if type(E) ~= "table" or E._mounted ~= true
        or E._manager ~= mgr or E._hud_manager ~= mgr then return false end
    if not E._root or not panel_alive(E._root) then return false end
    return true
end

function RT:_hacker_native_bounds(panel)
    if not panel_alive(panel) then return nil end
    local x, y, w, h = h5_flash_bounds(panel)
    if x == nil or w <= 0 or h <= 0 then return nil end
    return x, y, w, h
end

function RT:_hacker_native_color(panel)
    local cs, color = safe_call(panel, "color")
    if cs ~= CALL_OK or color == nil then return nil end
    local ok, r, g, b, a = pcall(function()
        return color.r, color.g, color.b, color.a
    end)
    if not ok then return nil end
    if not finite(r) or r < 0 or r > 1 then return nil end
    if not finite(g) or not finite(b) or not finite(a) then return nil end
    return r, g, b, a
end

function RT:_hacker_foreign_conflict(leaves)
    local nv = kyohud.hud.native_visibility
    if not nv or type(nv._entries) ~= "table" then return false end
    local owner = self._h5_owner .. "_" .. H5_HACKER_ACTIVE_GROUP
    for i = 1, 2 do
        local leaf = leaves[i]
        for _, entry in ipairs(nv._entries) do
            if entry.object == leaf and entry.property == "visible"
                and entry.owner ~= owner then
                return true
            end
        end
    end
    return false
end

local function h5_idstring_key(value)
    if value == nil then return nil end
    if type(value) == "string" then return value end
    local ok, key = pcall(function() return value:key() end)
    if ok and key ~= nil then return key end
    return nil
end

local function h5_texture_matches(actual, expected)
    if type(expected) ~= "string" or expected == "" then return false end
    if type(actual) == "string" then
        if actual == expected then return true end
        local ok_actual, actual_id = pcall(Idstring, actual)
        local ok_expected, expected_id = pcall(Idstring, expected)
        if not ok_actual or not ok_expected
            or actual_id == nil or expected_id == nil then return false end
        local actual_key = h5_idstring_key(actual_id)
        local expected_key = h5_idstring_key(expected_id)
        return actual_key ~= nil and actual_key == expected_key
    end
    local ok_expected, expected_id = pcall(Idstring, expected)
    if not ok_expected or expected_id == nil then return false end
    local actual_key = h5_idstring_key(actual)
    local expected_key = h5_idstring_key(expected_id)
    return actual_key ~= nil and actual_key == expected_key
end

-- The terminal path trusts a render verifier only while it is still the exact
-- aggregate wrapper installed by the module itself. A replaced or missing
-- verifier fails closed; it is never called to fabricate a proof.
local function h5_equipment_verifier_identity(E)
    if type(E) ~= "table" then return false end
    local wrappers = E._residual_phase_wrappers
    if type(wrappers) ~= "table" then return false end
    local installed = wrappers.verify
    if type(installed) ~= "function" then return false end
    return type(E.verify) == "function" and E.verify == installed
end

local function h5_player_verifier_identity(P)
    if type(P) ~= "table" then return false end
    local installed = P._residual_phase_player_verify
    if type(installed) ~= "function" then return false end
    return type(P.verify) == "function" and P.verify == installed
end

-- Read-only terminal Kingpin proof shared by the priority scanner and the
-- post-priority check. It never presents, repairs, acquires or releases anything:
-- it only re-proves the terminal source, the exact native subtree/census, the
-- last published meter ratio and icon, the held two-leaf lease and the fresh
-- inactive P/E renders. Any uncertainty is false.
function RT:_terminal_proof(binding, allow_unset)
    if type(binding) ~= "table" then return false end
    if binding.terminal ~= true and allow_unset ~= true then return false end
    if binding.leased ~= true or binding.release_pending == true then return false end
    if binding.source_kind ~= KINGPIN_LOCAL_SOURCE then return false end
    if type(binding.leaves) ~= "table" or #binding.leaves ~= 2 then return false end
    local mgr = self._manager
    local E = kyohud.hud.equipment
    if not self:_hacker_active_allowed(mgr, E) then return false end
    if not h5_equipment_verifier_identity(E) then return false end
    if binding.manager ~= mgr or binding.root_gen ~= self._generation then return false end
    if binding.entry_panel == nil or not panel_alive(binding.entry_panel) then return false end
    if kyohud.settings.enable_player ~= true then return false end
    local src_ok, source = pcall(E.get_kingpin_terminal_source, E)
    if not src_ok or type(source) ~= "table"
        or source.kind ~= KINGPIN_TERMINAL_SOURCE
        or source.active ~= false then return false end
    if binding.source_event_id ~= source.event_id then return false end
    if self._hacker_active_conflict_event == source.event_id
        and h5_same_targets(self._hacker_active_conflict_targets, binding.leaves) then
        return false
    end
    if self:_hacker_foreign_conflict(binding.leaves) then return false end
    local state = self._h5_groups and self._h5_groups[H5_HACKER_ACTIVE_GROUP]
    if not state or state._release_pending == true
        or state.property ~= "visible"
        or state.generation ~= binding.lease_gen
        or not h5_same_targets(state.targets, binding.leaves) then
        return false
    end
    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    if type(entry) ~= "table" or entry._ai == true then return false end
    if entry ~= binding.entry then return false end
    local entry_panel = entry._panel
    if entry_panel ~= binding.entry_panel or not panel_alive(entry_panel) then return false end
    local common = self._parent_panel
    if not common or not panel_alive(common) then return false end
    if not dr_reaches_exposed(entry_panel, common) then return false end
    local ps, player = safe_call(entry_panel, "child", "player")
    if ps ~= CALL_OK or player ~= binding.player or not panel_alive(player) then return false end
    local pp, player_parent = safe_call(player, "parent")
    if pp ~= CALL_OK or player_parent ~= entry_panel then return false end
    local rs, radial = safe_call(player, "child", "radial_health_panel")
    if rs ~= CALL_OK or radial ~= binding.radial or not panel_alive(radial) then return false end
    local rp, radial_parent = safe_call(radial, "parent")
    if rp ~= CALL_OK or radial_parent ~= player then return false end
    local abs, parent = safe_call(radial, "child", "radial_ability")
    if abs ~= CALL_OK or parent ~= binding.parent or not panel_alive(parent) then return false end
    local ap, ability_parent = safe_call(parent, "parent")
    if ap ~= CALL_OK or ability_parent ~= radial then return false end
    local ms, meter = safe_call(parent, "child", "ability_meter")
    local is, icon = safe_call(parent, "child", "ability_icon")
    if ms ~= CALL_OK or is ~= CALL_OK or meter ~= binding.leaves[1]
        or icon ~= binding.leaves[2]
        or not panel_alive(meter) or not panel_alive(icon) then return false end
    local mp, meter_parent = safe_call(meter, "parent")
    local ip, icon_parent = safe_call(icon, "parent")
    if mp ~= CALL_OK or meter_parent ~= parent then return false end
    if ip ~= CALL_OK or icon_parent ~= parent then return false end
    local chs, children = safe_call(parent, "children")
    if chs ~= CALL_OK or type(children) ~= "table" then return false end
    local count = 0
    local seen = {}
    for _, child in pairs(children) do
        count = count + 1
        if count > 2 then return false end
        if child ~= meter and child ~= icon then return false end
        if seen[child] then return false end
        seen[child] = true
    end
    if count ~= 2 then return false end
    if not dr_active_container(entry_panel) or not dr_active_container(player)
        or not dr_active_container(radial) or not dr_active_container(parent) then
        return false
    end
    if not dr_reaches(parent, common) or not dr_reaches(meter, common)
        or not dr_reaches(icon, common) then return false end
    if not self:_hacker_native_bounds(parent) then return false end
    if not self:_hacker_native_bounds(meter) then return false end
    if not self:_hacker_native_bounds(icon) then return false end
    local pv, parent_visible = safe_call(parent, "visible")
    if pv ~= CALL_OK or parent_visible ~= true then return false end
    local pa, parent_alpha = safe_call(parent, "alpha")
    if pa ~= CALL_OK or not finite(parent_alpha) or parent_alpha <= 0 then return false end
    local published_remaining = source.published_remaining
    local published_total = source.published_total
    if not finite(published_remaining) or not finite(published_total)
        or published_remaining <= 0 or published_total <= 0 then return false end
    if published_remaining > published_total + 0.001 then return false end
    local ratio = published_remaining / published_total
    local meter_r, meter_g, meter_b, meter_a = self:_hacker_native_color(meter)
    if not finite(meter_r) or math.abs(meter_r - ratio) > 0.001 then return false end
    if not finite(meter_g) or math.abs(meter_g - 1) > 0.001 then return false end
    if not finite(meter_b) or math.abs(meter_b - 1) > 0.001 then return false end
    if not finite(meter_a) or math.abs(meter_a - 1) > 0.001 or meter_a <= 0 then
        return false
    end
    local tex_ok, texture = safe_call(icon, "texture_name")
    local expected_texture = type(source.icon) == "table" and source.icon.texture or nil
    if tex_ok ~= CALL_OK or not h5_texture_matches(texture, expected_texture) then
        return false
    end
    for i = 1, 2 do
        local leaf = binding.leaves[i]
        local v_ok, visible = safe_call(leaf, "visible")
        if v_ok ~= CALL_OK or visible ~= false then return false end
        if self:_h5_group_holds_visible(H5_HACKER_ACTIVE_GROUP, leaf) ~= true then
            return false
        end
        local leaf_alpha = _effective_alpha(leaf)
        if not finite(leaf_alpha) or leaf_alpha <= 0 then return false end
    end
    local P = kyohud.hud.player
    if type(P) ~= "table" or P._mounted ~= true or P._manager ~= mgr
        or not P._root or not panel_alive(P._root) then return false end
    if not h5_player_verifier_identity(P) then return false end
    local p_verify_ok, p_verified = pcall(P.verify, P)
    if not p_verify_ok or p_verified ~= true then return false end
    if not root_exposed(P._root) then return false end
    if not E._root or not panel_alive(E._root) then return false end
    if not root_exposed(E._root) then return false end
    local e_verify_ok, e_verified = pcall(E._verify_kingpin_terminal, E, source)
    if not e_verify_ok or e_verified ~= true then return false end
    return true
end

function RT:_hacker_active_chain()
    local mgr = self._manager
    local E = kyohud.hud.equipment
    if not self:_hacker_active_allowed(mgr, E) then return nil end
    local source = E:get_local_ability_activity_source()
    if type(source) ~= "table" or source.active ~= true then return nil end
    local source_kind = source.kind
    if source.manager ~= mgr or source.hud_manager ~= mgr then return nil end
    if source.generation ~= E._source_generation then return nil end
    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[h5_player_slot()] or nil
    if type(entry) ~= "table" or entry._ai == true then return nil end
    local entry_panel = entry._panel
    if not entry_panel or not panel_alive(entry_panel) then return nil end
    local common = self._parent_panel
    if not common or not panel_alive(common) then return nil end
    if not dr_reaches_exposed(entry_panel, common) then return nil end
    local ps, player = safe_call(entry_panel, "child", "player")
    if ps ~= CALL_OK or not player or not panel_alive(player) then return nil end
    local pp, player_parent = safe_call(player, "parent")
    if pp ~= CALL_OK or player_parent ~= entry_panel then return nil end
    local rs, radial = safe_call(player, "child", "radial_health_panel")
    if rs ~= CALL_OK or not radial or not panel_alive(radial) then return nil end
    local rp, radial_parent = safe_call(radial, "parent")
    if rp ~= CALL_OK or radial_parent ~= player then return nil end
    local abs, parent = safe_call(radial, "child", "radial_ability")
    if abs ~= CALL_OK or not parent or not panel_alive(parent) then return nil end
    local ap, parent_parent = safe_call(parent, "parent")
    if ap ~= CALL_OK or parent_parent ~= radial then return nil end
    local ms, meter = safe_call(parent, "child", "ability_meter")
    local is, icon = safe_call(parent, "child", "ability_icon")
    if ms ~= CALL_OK or is ~= CALL_OK or not meter or not icon
        or not panel_alive(meter) or not panel_alive(icon) then return nil end
    local mp, meter_parent = safe_call(meter, "parent")
    local ip, icon_parent = safe_call(icon, "parent")
    if mp ~= CALL_OK or meter_parent ~= parent then return nil end
    if ip ~= CALL_OK or icon_parent ~= parent then return nil end
    local chs, children = safe_call(parent, "children")
    if chs ~= CALL_OK or type(children) ~= "table" then return nil end
    local count = 0
    local seen = {}
    for _, child in pairs(children) do
        count = count + 1
        if count > 2 then return nil end
        if child ~= meter and child ~= icon then return nil end
        if seen[child] then return nil end
        seen[child] = true
    end
    if count ~= 2 then return nil end
    if not dr_active_container(entry_panel) or not dr_active_container(player)
        or not dr_active_container(radial) or not dr_active_container(parent) then
        return nil
    end
    if not dr_reaches(parent, common) or not dr_reaches(meter, common)
        or not dr_reaches(icon, common) then return nil end
    if not self:_hacker_native_bounds(parent) then return nil end
    if not self:_hacker_native_bounds(meter) then return nil end
    if not self:_hacker_native_bounds(icon) then return nil end
    local meter_r, meter_g, meter_b, meter_a = self:_hacker_native_color(meter)
    if not finite(meter_r) then return nil end
    if source_kind == "chico_injector_local" then
        local progress = source.remaining / source.duration
        if not finite(progress) or progress < 0 or progress > 1 then return nil end
        local ratio_ok = math.abs(meter_r - progress) <= .001
            and math.abs(meter_g - 1) <= .001
        if not ratio_ok or math.abs(meter_b - 1) > .001
            or math.abs(meter_a - 1) > .001 or meter_a <= 0 then
            return nil
        end
        local tex_ok, texture = safe_call(icon, "texture_name")
        local expected_texture = type(source.icon) == "table" and source.icon.texture or nil
        if tex_ok ~= CALL_OK or not h5_texture_matches(texture, expected_texture) then
            return nil
        end
    end
    local defer_full_verify = false
    if (source_kind == KINGPIN_LOCAL_SOURCE or source_kind == "tag_team_local"
        or source_kind == "copr_ability_local") and h5_equipment_verifier_identity(E) then
        local exposed_ok, exposed = pcall(E._hacker_root_exposed, E)
        defer_full_verify = exposed_ok and exposed == true
    end
    -- Defer the initial full render check to the FINAL full check below, which
    -- runs on a fresh source read; this reuses no cached result or prior proof.
    if not defer_full_verify then
        local verify_ok, verified = pcall(E._verify_local_ability_activity, E, source)
        if not verify_ok or verified ~= true then
            local recover = false
            if E._update_ran_now == true then
                local exposed_ok, exposed = pcall(E._hacker_root_exposed, E)
                recover = exposed_ok and exposed == false
            end
            if not recover then return nil end
            local prep_ok, prepared = pcall(E.prepare_local_ability_activity_event, E)
            if not prep_ok or prepared ~= true then return nil end
        end
    end
    local fresh = E:get_local_ability_activity_source()
    if type(fresh) ~= "table" or fresh.event_id ~= source.event_id
        or fresh.kind ~= source_kind then return nil end
    local fresh_ok, fresh_verified = pcall(E._verify_local_ability_activity, E, fresh)
    if not fresh_ok or fresh_verified ~= true then return nil end
    return {
        entry = entry,
        entry_panel = entry_panel,
        player = player,
        radial = radial,
        parent = parent,
        meter = meter,
        icon = icon,
        leaves = {meter, icon},
        source = fresh,
    }
end

function RT:_release_hacker_active(clear_binding)
    local binding = self._hacker_active_binding
    local trace_kingpin = type(binding) == "table"
        and binding.source_kind == "chico_injector_local"
        and (binding.leased == true or binding.release_pending == true)
    if trace_kingpin then
        pcall(self._kingpin_transition, self, "release_before")
    end
    local released = self:_h5_release_group(H5_HACKER_ACTIVE_GROUP)
    if not binding then return released end
    if not released then
        binding.release_pending = true
        binding.certified = false
        binding.terminal = nil
        binding.terminal_event_id = nil
        binding.terminal_receipt = nil
        if clear_binding then binding.clear_on_release = true end
        if trace_kingpin then
            pcall(self._kingpin_transition, self, "release_after", "restore_failed")
        end
        return false
    end
    binding.leased = false
    binding.lease_gen = nil
    binding.certified = false
    binding.release_pending = false
    binding.terminal = nil
    binding.terminal_event_id = nil
    binding.terminal_receipt = nil
    if clear_binding or binding.clear_on_release then
        binding.clear_on_release = nil
        self._hacker_active_binding = nil
    end
    if trace_kingpin then
        pcall(self._kingpin_transition, self, "release_after")
    end
    return true
end

function RT:_acquire_hacker_active(mgr, chain)
    if type(chain) ~= "table" or type(chain.leaves) ~= "table"
        or #chain.leaves ~= 2 then return false end
    local binding = self._hacker_active_binding
    if binding and binding.release_pending == true then
        self:_release_hacker_active(false)
        binding = self._hacker_active_binding
        if binding and binding.release_pending == true then return false end
    end
    if self._hacker_active_conflict_event == chain.source.event_id
        and h5_same_targets(self._hacker_active_conflict_targets, chain.leaves) then
        return false
    end
    if self:_hacker_foreign_conflict(chain.leaves) then
        self._hacker_active_conflict_event = chain.source.event_id
        self._hacker_active_conflict_targets = {chain.leaves[1], chain.leaves[2]}
        self:_release_hacker_active(true)
        return false
    end
    self:_h5_acquire_group(H5_HACKER_ACTIVE_GROUP, chain.leaves, {
        entry_panel = chain.entry_panel,
        manager = mgr,
        root_gen = self._generation,
    }, "visible")
    local state = self._h5_groups and self._h5_groups[H5_HACKER_ACTIVE_GROUP]
    local lease_gen = state and state.generation or nil
    local acquired = state ~= nil and state._release_pending ~= true
        and state.property == "visible"
        and h5_same_targets(state.targets, chain.leaves)
    if acquired then
        for i = 1, 2 do
            local leaf = chain.leaves[i]
            local v_ok, visible = safe_call(leaf, "visible")
            local held = false
            if v_ok == CALL_OK and visible == false then
                held = self:_h5_group_holds_visible(H5_HACKER_ACTIVE_GROUP, leaf)
            end
            if v_ok ~= CALL_OK or visible ~= false or held ~= true then
                acquired = false
                break
            end
        end
    end
    if not acquired then
        self:_release_hacker_active(true)
        return false
    end
    self._hacker_active_conflict_event = nil
    self._hacker_active_conflict_targets = nil
    binding = self._hacker_active_binding
    if not binding or binding.source_event_id ~= chain.source.event_id
        or binding.source_kind ~= chain.source.kind
        or binding.lease_gen ~= lease_gen
        or binding.entry_panel ~= chain.entry_panel
        or binding.parent ~= chain.parent then
        binding = {
            manager = mgr,
            entry = chain.entry,
            entry_panel = chain.entry_panel,
            root_gen = self._generation,
            player = chain.player,
            radial = chain.radial,
            parent = chain.parent,
            leaves = {chain.leaves[1], chain.leaves[2]},
            source_event_id = chain.source.event_id,
            source_kind = chain.source.kind,
            lease_gen = lease_gen,
            leased = true,
            certified = true,
            release_pending = false,
            clear_on_release = false,
        }
        self._hacker_active_binding = binding
    else
        binding.manager = mgr
        binding.entry = chain.entry
        binding.entry_panel = chain.entry_panel
        binding.root_gen = self._generation
        binding.player = chain.player
        binding.radial = chain.radial
        binding.parent = chain.parent
        binding.leaves = {chain.leaves[1], chain.leaves[2]}
        binding.lease_gen = lease_gen
        binding.leased = true
        binding.certified = true
        binding.release_pending = false
    end
    return true
end

-- Qualified Kingpin terminal continuation. It can only continue the already-held
-- exact local binding/group/lease; it never acquires a missing lease or
-- reacquires after release. The inactive owned equipment is prepared and both
-- renders are freshly certified before the terminal receipt is marked.
function RT:_continue_kingpin_terminal(mgr, E)
    local binding = self._hacker_active_binding
    if type(binding) ~= "table" or binding.leased ~= true
        or binding.release_pending == true then return false end
    if binding.source_kind ~= KINGPIN_LOCAL_SOURCE then return false end
    if type(binding.leaves) ~= "table" or #binding.leaves ~= 2 then return false end
    if not self:_hacker_active_allowed(mgr, E) then return false end
    if binding.manager ~= mgr or binding.root_gen ~= self._generation then return false end
    if kyohud.settings.enable_player ~= true then return false end
    local src_ok, source = pcall(E.get_kingpin_terminal_source, E)
    if not src_ok or type(source) ~= "table"
        or source.kind ~= KINGPIN_TERMINAL_SOURCE then return false end
    if source.event_id ~= binding.source_event_id then return false end
    if self._hacker_active_conflict_event == source.event_id
        and h5_same_targets(self._hacker_active_conflict_targets, binding.leaves) then
        return false
    end
    if self:_hacker_foreign_conflict(binding.leaves) then
        self._hacker_active_conflict_event = source.event_id
        self._hacker_active_conflict_targets = {binding.leaves[1], binding.leaves[2]}
        return false
    end
    if binding.terminal ~= true then
        local P = kyohud.hud.player
        if type(P) ~= "table" or P._mounted ~= true or P._manager ~= mgr
            or not P._root or not panel_alive(P._root) then return false end
        if not E._root or not panel_alive(E._root) then return false end
        if not h5_player_verifier_identity(P) then return false end
        if not h5_equipment_verifier_identity(E) then return false end
        -- No P repair/show here: a render loss must release, not be hidden by a
        -- repair that makes the terminal qualification pass.
        local p_ok, p_verified = pcall(P.verify, P)
        if not p_ok or p_verified ~= true then return false end
        if not root_exposed(P._root) then return false end
        local e_ok, e_verified = pcall(E.verify, E)
        if not e_ok or e_verified ~= true then return false end
        if not root_exposed(E._root) then return false end
        local prep_ok, prepared = pcall(E._prepare_kingpin_terminal_event, E, source)
        if not prep_ok or prepared ~= true then return false end
        local fresh_ok, fresh = pcall(E.get_kingpin_terminal_source, E)
        if not fresh_ok or type(fresh) ~= "table"
            or fresh.kind ~= KINGPIN_TERMINAL_SOURCE
            or fresh.event_id ~= source.event_id then return false end
        source = fresh
    end
    local proof_ok, proved = pcall(self._terminal_proof, self, binding,
        binding.terminal ~= true)
    if not proof_ok or proved ~= true then return false end
    if binding.terminal ~= true then
        binding.terminal = true
        binding.terminal_event_id = source.event_id
        binding.terminal_receipt = {
            event_id = source.event_id,
            generation = source.generation,
            lease_gen = binding.lease_gen,
            expire_time = source.expire_time,
            published_remaining = source.published_remaining,
            published_total = source.published_total,
        }
        binding.certified = true
        pcall(self._kingpin_transition, self, "terminal_hold", "qualified", {
            remaining = source.published_remaining,
            published_total = source.published_total,
        })
    end
    return true
end

function RT:_sync_hacker_active()
    local mgr = self._manager
    local E = kyohud.hud.equipment
    if not self:_hacker_active_allowed(mgr, E) then
        self:_release_hacker_active(true)
        self._hacker_active_conflict_event = nil
        self._hacker_active_conflict_targets = nil
        return false
    end
    local binding = self._hacker_active_binding
    if binding and binding.release_pending == true then
        self:_release_hacker_active(false)
        binding = self._hacker_active_binding
        if binding and binding.release_pending == true then return false end
    end
    local source = E:get_local_ability_activity_source()
    if type(source) ~= "table" then
        if self:_continue_kingpin_terminal(mgr, E) then return true end
        self:_release_hacker_active(true)
        return false
    end
    if binding and binding.terminal == true then
        binding.terminal = nil
        binding.terminal_event_id = nil
        binding.terminal_receipt = nil
    end
    if self._hacker_active_conflict_event ~= source.event_id then
        self._hacker_active_conflict_event = nil
        self._hacker_active_conflict_targets = nil
    end
    if binding and binding.leased == true and source.active == true
        and binding.source_kind ~= source.kind then
        self:_release_hacker_active(true)
        binding = self._hacker_active_binding
    end
    if binding and binding.leased == true and source.active == true
        and binding.source_event_id == source.event_id
        and binding.source_kind == source.kind
        and type(binding.leaves) == "table" and #binding.leaves == 2 then
        local state = self._h5_groups and self._h5_groups[H5_HACKER_ACTIVE_GROUP]
        local lost = state == nil or state._release_pending == true
            or state.property ~= "visible"
            or state.generation ~= binding.lease_gen
            or not h5_same_targets(state.targets, binding.leaves)
        if not lost then
            for i = 1, 2 do
                local leaf = binding.leaves[i]
                local v_ok, visible = safe_call(leaf, "visible")
                if v_ok ~= CALL_OK or visible ~= false
                    or self:_h5_group_holds_visible(H5_HACKER_ACTIVE_GROUP, leaf) ~= true then
                    lost = true
                    break
                end
            end
        end
        if lost then
            self._hacker_active_conflict_event = binding.source_event_id
            self._hacker_active_conflict_targets = {binding.leaves[1], binding.leaves[2]}
            self:_release_hacker_active(true)
            return false
        end
    end
    local chain = self:_hacker_active_chain()
    if not chain then
        self:_release_hacker_active(true)
        return false
    end
    return self:_acquire_hacker_active(mgr, chain)
end

function RT:_hacker_active_post_priority(t)
    local binding = self._hacker_active_binding
    if not binding or binding.leased ~= true then return end
    local mgr = self._manager
    local E = kyohud.hud.equipment
    local ok = false
    local terminal_hold = false
    if binding.terminal == true then
        local proof_ok, proved = pcall(self._terminal_proof, self, binding)
        terminal_hold = proof_ok and proved == true
        ok = terminal_hold
    elseif self:_hacker_active_allowed(mgr, E) then
        local src_ok, source = pcall(E.get_local_ability_activity_source, E)
        if src_ok and type(source) == "table"
            and source.event_id == binding.source_event_id
            and source.kind == binding.source_kind then
            local verify_ok, verified = pcall(E._verify_local_ability_activity, E, source)
            local fresh_ok, fresh = pcall(E.get_local_ability_activity_source, E)
            ok = verify_ok and verified == true
                and fresh_ok and type(fresh) == "table"
                and fresh.event_id == source.event_id
                and fresh.kind == source.kind
                and root_exposed(E._root)
        end
    end
    if terminal_hold then return end
    if ok then
        local state = self._h5_groups and self._h5_groups[H5_HACKER_ACTIVE_GROUP]
        if state and state._release_pending ~= true
            and state.generation == binding.lease_gen
            and state.property == "visible"
            and h5_same_targets(state.targets, binding.leaves) then
            local held = true
            for i = 1, 2 do
                local leaf = binding.leaves[i]
                local v_ok, visible = safe_call(leaf, "visible")
                if v_ok ~= CALL_OK or visible ~= false
                    or self:_h5_group_holds_visible(H5_HACKER_ACTIVE_GROUP, leaf) ~= true then
                    held = false
                    break
                end
            end
            if held then return end
        end
    end
    self:_release_hacker_active(true)
    if t ~= nil and kyohud.settings.enable_hud_foundation == true then
        self:_apply_native_priority(t, true)
    end
end

local function crew_deck_clamp01(v)
    if not finite(v) then return 1 end
    if v < 0 then return 0 end
    if v > 1 then return 1 end
    return v
end

-- Read one remote native leaf without mutating it. The color red channel is the
-- native radial progress for meter-shaped leaves; it stays readable while the
-- alpha lease hides the leaf.
local function crew_deck_color_red(leaf)
    local color = live_scalar(leaf, "color")
    if color ~= nil then return color.r end
end

local function crew_deck_exposure(leaf)
    local vs, visible = lookup_and_invoke(leaf, "visible")
    local as, alpha = lookup_and_invoke(leaf, "alpha")
    if vs == CALL_OK and as == CALL_OK then
        return visible == true, finite(alpha) and alpha or 0
    end
end

local function crew_deck_leaf_read(leaf, read_ratio)
    if not leaf or not panel_alive(leaf) then return nil end
    local ok, visible, alpha = pcall(crew_deck_exposure, leaf)
    if not ok or visible == nil then return nil end
    local ratio
    if read_ratio and visible then
        local valid, red = pcall(crew_deck_color_red, leaf)
        if valid and finite(red) and red >= 0 and red <= 1 then ratio = red end
    end
    -- nil visibility means unreadable, false means read successfully but hidden.
    return visible, alpha, ratio
end

local function crew_deck_leaf_active(visible, alpha, held)
    return visible == true and (alpha > 0 or held == true)
end

local function crew_deck_held(binding, leaf)
    if type(binding) ~= "table" or binding.leased ~= true
        or type(binding.leaves) ~= "table" or leaf == nil then
        return false
    end
    for i = 1, #binding.leaves do
        if binding.leaves[i] == leaf then return true end
    end
    return false
end

local function crew_deck_child_fresh(parent, name)
    if not parent or not panel_alive(parent) then return nil end
    local st, child = safe_call(parent, "child", name)
    if st ~= CALL_OK or not child or not panel_alive(child) then return nil end
    local ps, immediate = safe_call(child, "parent")
    if ps ~= CALL_OK or immediate ~= parent then return nil end
    return child
end

local function crew_deck_push(leaves, seen, leaf)
    if leaf == nil or not panel_alive(leaf) then return false end
    if seen[leaf] then return false end
    seen[leaf] = true
    leaves[#leaves + 1] = leaf
    return true
end

-- Alpha belongs to the lease; only the live vertex colour encodes progress.
local function crew_progress(binding, leaves, seen, parent, name)
    local leaf = h5_child_verified(parent, name)
    local visible, alpha, ratio = crew_deck_leaf_read(leaf, true)
    if ratio and ratio > 0 and crew_deck_leaf_active(visible, alpha,
        crew_deck_held(binding, leaf)) and crew_deck_push(leaves, seen, leaf) then
        return ratio
    end
end

local function crew_percent(ratio)
    return {active = true, ratio = ratio, text = math.floor(ratio * 100 + 0.5) .. "%"}
end

function RT:_release_crew_perkdeck(slot)
    if slot == nil then self._crew_deck_scratch = nil end
    local decks = self._crew_perkdeck
    if not decks then return end
    if slot ~= nil then
        local binding = decks[slot]
        if binding then
            if binding.group_key then self:_h5_release_group(binding.group_key) end
            decks[slot] = nil
        end
        return
    end
    for key, binding in pairs(decks) do
        if binding and binding.group_key then
            self:_h5_release_group(binding.group_key)
        end
        decks[key] = nil
    end
    self._crew_perkdeck = nil
end

-- Port the local per-deck H5 replacement subsystems to every remote crew card.
-- Native leaves are read first, the owned deck primitives are rendered and
-- certified on the exact card, and only then is their alpha leased through the
-- H5 group. The priority guard is unchanged: it still inspects the same leaves,
-- but a certified alpha-0 lease makes them non-blocking exactly like the local
-- delayed/reserve/COPR groups. Any proof failure releases and fails closed.
function RT:_sync_crew_perkdeck(mgr, t, incoming, timeline)
    if t ~= nil and self._crew_deck_last_t == t then return end
    if t ~= nil then self._crew_deck_last_t = t end
    local C = kyohud.hud.crew
    local settings = kyohud.settings
    if not mgr or settings.enable_hud_foundation ~= true
        or settings.enable_crew ~= true or is_vr()
        or self._disabled or self._freeflight or not self._mounted
        or not C or C._mounted ~= true or C._manager ~= mgr then
        self:_release_crew_perkdeck()
        return
    end
    local panels = mgr._teammate_panels
    if type(panels) ~= "table" then
        self:_release_crew_perkdeck()
        return
    end
    local coverage = C._native_coverage
    local ACT = kyohud.hud.actors
    local probe = self._residual_probe
    local timed = probe and probe.active and not probe.done
    -- Detach before any more callbacks. Nested events get their own empty
    -- workspace; published bindings, data and leaf arrays are never recycled.
    local scratch = self._crew_deck_scratch
    self._crew_deck_scratch = nil
    local claimed = scratch and scratch.claimed
    for pos = 1, CREW_DECK_MAX do
        local card = C._cards and C._cards[pos]
        -- A native HUD slot is not a card index. Resolve the slot of the exact
        -- remote human this card last presented, and require the live roster
        -- to still place that same occupant here; the lease stays keyed by the
        -- native slot that owns the leaves. Anything else keeps the native leaf.
        local slot, peer_id = nil, nil
        local shown = coverage and coverage[pos]
        if type(shown) == "table" and shown.valid == true and shown.ai == false
            and finite(shown.slot) and shown.slot >= 1 and shown.slot <= MAX_H5_SLOTS
            and shown.slot == math.floor(shown.slot)
            and ACT and type(ACT.crew_native_occupant) == "function" then
            local live_pos, live_token = ACT:crew_native_occupant(shown.slot, shown.peer_id)
            if live_pos == pos and live_token ~= nil and live_token == shown.occupant_token then
                slot, peer_id = shown.slot, shown.peer_id
            end
        end
        local binding = slot and self._crew_perkdeck and self._crew_perkdeck[slot] or nil
        local group_key = slot and (CREW_DECK_GROUP_PREFIX .. slot) or nil
        local card_ready = false
        if slot and card ~= nil and type(card._all_live) == "function" then
            local live_ok, live_now = pcall(card._all_live, card)
            card_ready = live_ok and live_now == true
        end
        -- The local player's dedicated panel is owned by the local per-deck
        -- subsystems and is never treated as a remote crew slot.
        if slot == h5_player_slot() then card_ready = false end
        if card_ready then
            if not scratch then
                scratch = {claimed = {}, seen = {}, source = {}}
                claimed = scratch.claimed
            end
            claimed[slot] = true
        end
        if not card_ready then
            if card and type(card.set_perkdeck) == "function" then
                card:set_perkdeck(nil)
                pcall(card._render_perkdeck, card)
            end
        else
            local entry = panels[slot]
            local entry_panel = type(entry) == "table" and entry._panel or nil
            local player_panel
            local radial
            if entry_panel and panel_alive(entry_panel) then
                player_panel = h5_child_verified(entry_panel, "player")
                if player_panel then
                    radial = h5_child_verified(player_panel, "radial_health_panel")
                end
            end
            local data = {active = false}
            -- Only a positively identified remote human is replaced. Unknown
            -- occupancy (nil AI flag) and bots keep the native leaf untouched,
            -- so the existing fail-closed guard behavior is preserved.
            local eligible = type(entry) == "table" and entry._ai == false
                and entry._peer_id == peer_id
            if not eligible or not radial or not panel_alive(radial) then
                if binding then self:_release_crew_perkdeck(slot) end
                card:set_perkdeck(data)
                pcall(card._render_perkdeck, card)
            else
                if timeline then timeline:sync_split("prepare") end
                local leaves, seen = {}, scratch.seen
                local collect_start = timed and self:_residual_stamp() or nil
                -- Shared ability animation: the panel's default colour is not progress.
                local ability = h5_child_verified(radial, "radial_ability")
                if ability then
                    local visible, alpha = crew_deck_leaf_read(ability)
                    if crew_deck_leaf_active(visible, alpha, crew_deck_held(binding, ability)) then
                        local meter = h5_child_verified(ability, "ability_meter")
                        local shown, opacity, ratio = crew_deck_leaf_read(meter, true)
                        if shown and opacity > 0 and ratio and crew_deck_push(leaves, seen, ability) then
                            data.active = true
                            data.hacker = crew_percent(ratio)
                        end
                    end
                end

                -- Shared absorption is not evidence of a particular specialization.
                local shield = crew_progress(binding, leaves, seen, radial, "radial_absorb_shield_active")
                local absorbed_hp = crew_progress(binding, leaves, seen, radial, "radial_absorb_health_active")
                if shield or absorbed_hp then
                    data.active = true
                    data.absorption = {shield = shield, health = absorbed_hp}
                end

                -- Vanilla Swan Song uses this shared channel. No deck or dodge inference.
                local custom = crew_progress(binding, leaves, seen, radial, "radial_custom")
                if custom then
                    data.active = true
                    data.dodge = crew_percent(custom)
                end

                -- Maniac damage stacks (radial_info_meter foreground/background).
                local info_meter = h5_child_verified(radial, "radial_info_meter")
                local info_meter_bg = h5_child_verified(radial, "radial_info_meter_bg")
                local info_vis, info_alpha, info_ratio = crew_deck_leaf_read(info_meter, true)
                local info_bg_vis, info_bg_alpha, info_bg_ratio = crew_deck_leaf_read(info_meter_bg, true)
                local current_active = crew_deck_leaf_active(info_vis, info_alpha, crew_deck_held(binding, info_meter))
                local total_active = crew_deck_leaf_active(info_bg_vis, info_bg_alpha, crew_deck_held(binding, info_meter_bg))
                local current = current_active and info_ratio or nil
                local total = total_active and info_bg_ratio or nil
                -- A visible but unqualified meter must keep both native leaves.
                -- Read the existing encoded ratios; never infer progress from
                -- shared absorption or substitute a full bar for unreadable data.
                if (not info_meter or info_vis ~= nil) and (not info_meter_bg or info_bg_vis ~= nil)
                    and (current_active or total_active)
                    and (not current_active or (current and current > 0))
                    and (not total_active or (total and total > 0)) then
                    if current_active then crew_deck_push(leaves, seen, info_meter) end
                    if total_active then crew_deck_push(leaves, seen, info_meter_bg) end
                    data.active = true
                    data.maniac = {active = true, ratio = current, total_ratio = total}
                end

                -- Ex-President: capacity and stored health are distinct ratios.
                local stored = crew_progress(binding, leaves, seen, radial, "radial_rip")
                local capacity = crew_progress(binding, leaves, seen, radial, "radial_rip_bg")
                if stored or capacity then
                    data.active = true
                    data.stoic = stored and crew_percent(stored) or {}
                    data.stoic.capacity = capacity
                end

                -- COPR polygons are black, not progress meters. The existing remote
                -- guard requires every numeric child held. Yield an incomplete set
                -- instead of leasing hidden notches or fabricating a health value.
                local copr = h5_child_verified(radial, "copr_overlay_panel")
                if copr then
                    local visible, alpha = crew_deck_leaf_read(copr)
                    if visible and alpha > 0 then
                        local first = #leaves
                        for i = 0, COPR_CHILD_MAX - 1 do
                            local notch = crew_deck_child_fresh(copr, tostring(i))
                            if not notch then break end
                            local shown, opacity = crew_deck_leaf_read(notch)
                            if not crew_deck_leaf_active(shown, opacity, crew_deck_held(binding, notch))
                                or not crew_deck_push(leaves, seen, notch) then
                                for j = #leaves, first + 1, -1 do
                                    seen[leaves[j]], leaves[j] = nil, nil
                                end
                                break
                            end
                        end
                        local count = #leaves - first
                        if count > 0 then
                            data.active = true
                            data.copr = {active = true, text = count .. "/" .. count}
                        end
                    end
                end

                -- Delayed damage armor/health leaves.
                local delayed = h5_child_verified(radial, "radial_delayed_damage")
                if delayed then
                    local armor = crew_progress(binding, leaves, seen, delayed, "radial_delayed_damage_armor")
                    local health = crew_progress(binding, leaves, seen, delayed, "radial_delayed_damage_health")
                    if armor or health then
                        data.active = true
                        data.delayed = {active = true, armor = armor, health = health}
                    end
                end

                -- Damage feedback rim (damage_indicator alpha). The native
                -- leaf can stay visible while its alpha animates, so a bounded
                -- retention avoids leaving a permanent remote edge.
                local indicator = h5_child_verified(radial, "damage_indicator")
                local indicator_visible, indicator_alpha = crew_deck_leaf_read(indicator)
                local indicator_held = crew_deck_held(binding, indicator)
                local native_alpha = indicator_alpha
                -- While the lease masks the rim, its mediated native writes keep
                -- the alpha the animation asked for as the lease's restore value.
                if indicator_held and native_alpha == 0 then
                    local held_state = self._h5_groups and self._h5_groups[group_key]
                    local nv = kyohud.hud.native_visibility
                    if held_state and held_state._release_pending ~= true
                        and nv and type(nv._held_native_alpha) == "function" then
                        local held_alpha = nv:_held_native_alpha(
                            held_state.owner, held_state.generation, indicator)
                        if finite(held_alpha) then native_alpha = held_alpha end
                    end
                end
                -- A real health sample can precede the first shield publication.
                -- Only the impact frame uses it, never the native shield lease.
                local damage_active = card._exp and card._exp.impact_source == true
                    and crew_deck_leaf_active(indicator_visible, indicator_alpha, indicator_held)
                if damage_active and incoming then
                    -- Crew's pre-paint sync still sees the previous body. Use
                    -- its already-collected incoming source too: a unit change
                    -- may have invalidated armor before that body is repainted.
                    -- No incoming walk for an idle/unsupported damage channel.
                    local actor
                    for i = 1, #incoming do
                        if incoming[i].position == pos then actor = incoming[i]; break end
                    end
                    local sample = actor and actor.armor
                    if not (sample and sample.valid == true) then sample = actor and actor.health end
                    damage_active = actor and actor.slot == slot and actor.peer_id == peer_id
                        and actor.occupant_token == shown.occupant_token and sample and sample.valid == true
                        and finite(sample.ratio) and sample.ratio >= 0 and sample.ratio <= 1 or false
                end
                local damage_alpha = 1
                local damage_until = binding and binding.damage_until or nil
                local damage_last_alpha = binding and binding.damage_alpha or nil
                if native_alpha and native_alpha > 0 then
                    damage_alpha = crew_deck_clamp01(native_alpha)
                    if finite(t) then
                        damage_until = t + 0.5
                        damage_last_alpha = damage_alpha
                    end
                elseif damage_active and indicator_held then
                    if finite(t) and finite(damage_until) and t <= damage_until
                        and finite(damage_last_alpha) then
                        damage_alpha = crew_deck_clamp01(damage_last_alpha)
                    elseif not finite(t) and finite(damage_last_alpha) then
                        damage_alpha = crew_deck_clamp01(damage_last_alpha)
                    else
                        damage_active = false
                        damage_until = nil
                        damage_last_alpha = nil
                    end
                end
                if damage_active then
                    crew_deck_push(leaves, seen, indicator)
                    data.active = true
                    data.damage = {active = true, alpha = damage_alpha}
                end

                for leaf in pairs(seen) do seen[leaf] = nil end
                if collect_start then
                    local phase = t == nil and "crew_deck_collect_event"
                        or (C._update_ran_now == true and "crew_deck_collect_present" or "crew_deck_collect_throttled")
                    self:_residual_record(phase, collect_start)
                end
                card:set_perkdeck(data)
                local start = timed and self:_residual_stamp() or nil
                if timeline then timeline:sync_split("collect") end
                local certified = kyohud.hud.crew_card._render_and_verify_deck(card)
                if timeline then timeline:sync_split("render") end
                if start then
                    local phase = t == nil and "crew_deck_event"
                        or (C._update_ran_now == true and "crew_deck_present" or "crew_deck_throttled")
                    self:_residual_record(phase, start)
                end

                local acquired = false
                if certified and #leaves > 0 then
                    -- Only our own acquisition copies these three fields. A
                    -- wrapper may retain the source, so give it a private one.
                    local source = self._h5_acquire_group == self._residual_h5_acquire_wrapper
                        and scratch.source or {}
                    source.entry_panel, source.manager, source.root_gen = entry_panel, mgr, self._generation
                    self:_h5_acquire_group(group_key, leaves, source)
                    if source == scratch.source then
                        source.entry_panel, source.manager, source.root_gen = nil, nil, nil
                    end
                    local state = self._h5_groups and self._h5_groups[group_key]
                    acquired = state ~= nil and state._release_pending ~= true
                        and state.property == "alpha"
                        and h5_same_targets(state.targets, leaves)
                    if acquired then
                        for i = 1, #leaves do
                            local as, alpha = safe_call(leaves[i], "alpha")
                            if as ~= CALL_OK or not finite(alpha) or alpha > 0.0001 then
                                acquired = false
                                break
                            end
                        end
                    end
                    if not acquired then
                        self:_h5_release_group(group_key)
                    end
                else
                    if binding then self:_h5_release_group(group_key) end
                end

                if acquired then
                    self._crew_perkdeck = self._crew_perkdeck or {}
                    self._crew_perkdeck[slot] = {
                        manager = mgr,
                        entry_panel = entry_panel,
                        player = player_panel,
                        radial = radial,
                        leaves = leaves,
                        group_key = group_key,
                        data = data,
                        damage_until = damage_until,
                        damage_alpha = damage_last_alpha,
                        -- The occupant this lease was certified for. Remote
                        -- native writes are mediated only for that occupant.
                        position = pos,
                        occupant_token = shown.occupant_token,
                        peer_id = peer_id,
                        leased = true,
                    }
                else
                    if self._crew_perkdeck then self._crew_perkdeck[slot] = nil end
                end
                if timeline then timeline:sync_split("lease") end
            end
        end
    end
    -- A slot no card claimed in this pass (occupant gone, moved, replaced or
    -- no longer presented) returns its leaves to the native HUD.
    local decks = self._crew_perkdeck
    if decks then
        for held_slot in pairs(decks) do
            if not (claimed and claimed[held_slot]) then
                self:_release_crew_perkdeck(held_slot)
            end
        end
    end
    if claimed then
        for slot in pairs(claimed) do claimed[slot] = nil end
        self._crew_deck_scratch = scratch
    end
end

function RT:_sync_local_backdrop(t, crew_receipt, timeline)
    local diag_previous_phase = self._maniac_diag_phase
    if self._stoic_trace_enabled == true then
        pcall(self._maniac_diag_poll, self, true)
        if self:_maniac_diag_live() then self._maniac_diag_phase = "sync" end
    end
    local probe = self._residual_probe
    local timed = probe and not probe.done and probe.active
        and type(self._residual_stamp) == "function"
        and type(self._residual_record) == "function"
    local detail = timed and probe.mode == nil
    local section = detail and self:_residual_stamp() or nil
    self:_sync_delayed_replacement(self._manager)
    self:_sync_reserve_replacement(self._manager)
    self:_sync_copr_replacement(self._manager)
    self:_sync_local_maniac()
    self:_sync_local_dodge()
    if section then self:_residual_record("harmony_local_sync", section) end
    local E = kyohud.hud.equipment
    local binding = self._hacker_active_binding
    local active_phase = "hacker_active"
    if (type(E) == "table" and E._projectile_id == "chico_injector")
        or (binding and binding.source_kind == "chico_injector_local") then
        active_phase = "kingpin_active"
    elseif timed and E and E.uses_shared_radial and E:uses_shared_radial() then
        active_phase = E._update_ran_now and "perk_present" or "perk_throttled"
    end
    local hacker_start = timed and self:_residual_stamp() or nil
    self:_sync_hacker_active()
    if timed then self:_residual_record(active_phase, hacker_start) end
    section = detail and self:_residual_stamp() or nil
    if timeline then timeline:split("local_sync") end
    self:_sync_crew_perkdeck(self._manager, t, nil, timeline)
    if section then self:_residual_record("harmony_crew_sync", section) end
    if timeline then timeline:split("crew_sync") end
    self:_apply_native_priority(t)
    if timeline then timeline:split("priority") end
    if self:_maniac_diag_live() then self._maniac_diag_phase = "post_priority" end
    section = detail and self:_residual_stamp() or nil
    self:_delayed_replacement_post_priority(t)
    self:_reserve_replacement_post_priority(t)
    self:_copr_replacement_post_priority(t)
    self:_local_maniac_post_priority(t)
    self:_local_dodge_post_priority(t)
    if section then self:_residual_record("harmony_local_post", section) end
    local hacker_post_start = timed and self:_residual_stamp() or nil
    self:_hacker_active_post_priority(t)
    if timed then self:_residual_record(active_phase, hacker_post_start) end
    if self._stoic_trace_enabled == true then self:_stoic_trace_record() end
    -- Only a real timed update pass may reuse the coordination memo. Direct or
    -- event-driven coordination invocations keep the full fresh certification.
    self._h5_coord_cache_pass = t ~= nil
    if timeline then timeline:split("post") end
    local certifications = self:_coordinate_h5_native_duplicates(crew_receipt, timeline)
    if timeline then timeline:split("h5_tail") end
    self._h5_coord_cache_pass = false
    self._maniac_diag_phase = diag_previous_phase
    local backdrop_start = timed and self:_residual_stamp() or nil
    if t ~= nil then
        if self._last_backdrop_sync ~= nil and t >= self._last_backdrop_sync
            and (t - self._last_backdrop_sync) < BG_THROTTLE then
            if timed then self:_residual_record("backdrop_throttled", backdrop_start) end
            return
        end
        self._last_backdrop_sync = t
    end
    local old_mesh = timed and self._local_bg_verts_cache
    if not self:_present_local_backdrop(certifications, backdrop_start) then
        self._local_backdrop_verified = false
        if panel_alive(self._local_bg_panel) then safe_call(self._local_bg_panel, "set_visible", false) end
    end
    if timed then
        self:_residual_record(t == nil and "backdrop_event" or "backdrop_present", backdrop_start)
        if self._local_bg_dds and self._local_backdrop_verified then
            self:_residual_record("backdrop_dds", backdrop_start)
        end
        if self._local_bg_verts_cache and old_mesh ~= self._local_bg_verts_cache then
            self:_residual_record("backdrop_rebuild", backdrop_start)
        end
        -- One observation per opt-in capture, after the timed backdrop work.
        -- Relative layer() alone cannot report Diesel's inherited offsets.
        if not probe.world_layers and self._local_backdrop_verified then
            local function world(part)
                if not panel_alive(part) then return "?" end
                local status, layer = safe_call(part, "world_layer")
                if status == CALL_OK and finite(layer) then return tostring(layer) end
                return "?"
            end
            local mission, objectives = kyohud.hud.mission, kyohud.hud.objectives
            local slot = objectives and objectives._slot_prims and objectives._slot_prims[1]
            probe.world_layers = string.format("; world_layers left=%s right=%s base=%s join=%s mission=%s objective=%s",
                world(self._local_bg_cut), world(self._local_bg_gear), world(self._local_bg_body), world(self._local_bg_rim),
                world(mission and mission._backgrounds and mission._backgrounds.timer), world(slot and slot.bg))
        end
    end
end

-- Synchronous local grenade-flash event seam. The native PostHook calls this
-- after the unchanged original, once the owned event is captured. It only runs
-- on a mounted, enabled, non-VR, non-disabled foundation with a live matching
-- equipment source. It presents and certifies the owned bitmap first, then
-- reuses the ordinary native-priority -> backdrop -> H5 order with a freshly
-- observed equipment verification (never a stale receipt). The reentrancy
-- latch is always released; native original/returns are never touched.
function RT:sync_local_grenade_flash_event()
    if kyohud.settings.enable_hud_foundation ~= true
        or kyohud.settings.enable_equipment ~= true then return false end
    if _G.IS_VR == true or self._disabled == true or self._freeflight == true then
        return false
    end
    local mgr = self._manager
    if not mgr or self._mounted ~= true
        or not managers or managers.hud ~= mgr then return false end
    local E = kyohud.hud.equipment
    if type(E) ~= "table" or E._mounted ~= true
        or E._manager ~= mgr or E._hud_manager ~= mgr then return false end
    if not E._root or not panel_alive(E._root) then return false end
    local event = E._grenade_flash_event
    if type(event) ~= "table" or event.invalid == true or event.expired == true
        or event.generation ~= E._source_generation
        or event.manager ~= mgr then return false end
    if self._local_flash_event_sync == true then return false end
    self._local_flash_event_sync = true
    local prev_ran = E._update_ran_now
    local prev_ok = E._verify_ok_now
    local probe = self._residual_probe
    local timed = probe and not probe.done and probe.active
        and type(self._residual_stamp) == "function"
        and type(self._residual_record) == "function"
    local start = timed and self:_residual_stamp() or nil
    local ok, result = pcall(function()
        self:_h5_release_group(H5_FLASH_GROUP)
        E:_present()
        local verified = E:verify() == true
        E._update_ran_now = true
        E._verify_ok_now = verified
        if not verified or E._grenade_flash_ok ~= true
            or type(E._grenade_flash_source) ~= "table" then
            self:_sync_local_backdrop(nil)
            return false
        end
        self:_sync_local_backdrop(nil)
        return E._grenade_flash_ok == true
            and E:_verify_grenade_flash() == true
    end)
    self._local_flash_event_sync = false
    E._update_ran_now = prev_ran
    E._verify_ok_now = prev_ok
    if timed and start ~= nil then self:_residual_record("harmony", start) end
    if not ok or result ~= true then
        self:_h5_release_group(H5_FLASH_GROUP)
        local row = type(E._rows) == "table" and E._rows[4] or nil
        if row and type(row._hide_grenade_flash) == "function" then
            row:_hide_grenade_flash()
        end
        E._grenade_flash_ok = false
        E._grenade_flash_source = nil
        return false
    end
    return true
end

-- Kingpin shares the one exclusive lease arbiter and synchronous seam while its
-- source is valid. A terminal/invalid publication releases only a Kingpin-owned
-- lease, republishes the inactive owned equipment and restores the original
-- native priority for any visible remaining container. A Hacker binding is never
-- disturbed here and no native parent is written.
function RT:sync_local_kingpin_activity_event(terminal_zero, publication_current, publication_total)
    local terminal_prov
    if terminal_zero == true then
        local probe = self._residual_probe
        local trace_count = probe and probe.trace_count or 0
        if probe and probe.mode == "kingpin" and probe.active == true and not probe.done
            and type(trace_count) == "number" and trace_count < 48 then
            terminal_prov = { remaining = publication_current, published_total = publication_total }
        end
        pcall(self._kingpin_transition, self, "terminal_enter", nil, terminal_prov)
    end
    local E = kyohud.hud.equipment
    local source
    if type(E) == "table" and type(E.get_local_ability_activity_source) == "function" then
        local ok, got = pcall(E.get_local_ability_activity_source, E)
        if ok then source = got end
    end
    if type(source) == "table" and source.kind == "chico_injector_local"
        and source.active == true then
        self:_residual_note_kingpin()
        pcall(self._kingpin_transition, self, "positive", nil, source)
        local result = self:sync_local_hacker_activity_event("kingpin_active")
        if result ~= true and self:_hacker_active_allowed(self._manager, E) then
            pcall(self._apply_native_priority, self, nil)
        end
        return result
    end
    local probe = self._residual_probe
    local timed = probe and not probe.done and probe.active
        and type(self._residual_stamp) == "function"
        and type(self._residual_record) == "function"
    local start = timed and self:_residual_stamp() or nil
    if publication_current ~= nil and publication_current ~= 0 then
        local trace_count = probe and probe.trace_count or 0
        if probe and probe.mode == "kingpin" and probe.active == true and not probe.done
            and type(trace_count) == "number" and trace_count < 48 then
            local reject_prov = { remaining = publication_current, published_total = publication_total }
            pcall(self._kingpin_transition, self, "publication_rejected", "source_unqualified", reject_prov)
        end
    end
    local binding = self._hacker_active_binding
    if binding and binding.source_kind == "chico_injector_local" then
        self:_release_hacker_active(true)
    end
    local mgr = self._manager
    if type(E) ~= "table" or not self:_hacker_active_allowed(mgr, E) then
        if timed then
            self:_residual_record("kingpin_active", start)
            self:_residual_record("kingpin_event_terminal", start)
        end
        if terminal_zero == true then
            pcall(self._kingpin_transition, self, "terminal_exit", "runtime_ineligible", terminal_prov)
        end
        return false
    end
    local prev_ran = E._update_ran_now
    local prev_ok = E._verify_ok_now
    local ok, result = pcall(function()
        E:_present()
        local repaired = false
        if terminal_zero == true and kyohud.settings.enable_player == true then
            local P = kyohud.hud.player
            if type(P) == "table" and P._mounted == true and P._manager == mgr
                and P._root and panel_alive(P._root) and P._render_verified == true then
                local vs, visible = safe_call(P._root, "visible")
                if vs == CALL_OK and visible == false then
                    local repair_ok, repair_result = pcall(P._repair_and_certify, P, mgr)
                    repaired = repair_ok and repair_result == true
                    if not repaired then
                        safe_call(P._root, "set_visible", false)
                    end
                end
            end
        end
        self:_apply_native_priority(nil)
        if repaired then
            self:_sync_local_backdrop(nil)
        end
        return true
    end)
    E._update_ran_now = prev_ran
    E._verify_ok_now = prev_ok
    if timed then
        self:_residual_record("kingpin_active", start)
        self:_residual_record("kingpin_event_terminal", start)
    end
    if terminal_zero == true then
        pcall(self._kingpin_transition, self, "terminal_exit", nil, terminal_prov)
    end
    return ok and result == true
end

-- Synchronous local Hacker ACTIVE seam. Runs after the unchanged native
-- activation original and after the equipment event capture. It presents and
-- certifies the owned ACTIVE row, proves the exact two native bitmap leaves,
-- then acquires only those two visible leaves. No parent write and no global
-- radial_ability bypass; failures release and keep the original priority.
function RT:sync_local_hacker_activity_event(phase)
    if kyohud.settings.enable_hud_foundation ~= true
        or kyohud.settings.enable_equipment ~= true then return false end
    if is_vr() or self._disabled == true or self._freeflight == true then return false end
    local mgr = self._manager
    if not mgr or self._mounted ~= true or not managers or managers.hud ~= mgr then
        return false
    end
    local E = kyohud.hud.equipment
    if not self:_hacker_active_allowed(mgr, E) then return false end
    if self._local_hacker_activity_sync == true then return false end
    local source = E:get_local_ability_activity_source()
    local shared = E.uses_shared_radial and E:uses_shared_radial()
    if shared then phase = "perk_event" end
    if type(source) ~= "table" and not (shared and self._hacker_active_binding) then return false end
    self._local_hacker_activity_sync = true
    local prev_ran = E._update_ran_now
    local prev_ok = E._verify_ok_now
    local probe = self._residual_probe
    local timed = probe and not probe.done and probe.active
        and type(self._residual_stamp) == "function"
        and type(self._residual_record) == "function"
    local start = timed and self:_residual_stamp() or nil
    -- Timed event sub-phases only for the Kingpin seam. An exception inside the
    -- protected closure may omit later sub-phase records; pcall handling, call
    -- order, return values and early returns stay unchanged.
    local event_timed = timed and phase == "kingpin_active"
    local ok, result = pcall(function()
        if not source then
            -- Explicit end or lost provenance. Repaint from the inactive
            -- snapshot and give both native leaves back before hook return.
            self:_release_hacker_active(true)
            E:_present()
            self:_apply_native_priority(nil)
            return true
        end
        local ev_start = event_timed and self:_residual_stamp() or nil
        local prepared = E:prepare_local_ability_activity_event()
        if event_timed then self:_residual_record("kingpin_event_prepare", ev_start) end
        if prepared ~= true then return false end
        local binding_before = self._hacker_active_binding
        local stable_before = binding_before ~= nil
            and binding_before.leased == true
            and binding_before.release_pending ~= true
            and binding_before.source_event_id ~= nil
            and type(binding_before.lease_gen) == "number"
        ev_start = event_timed and self:_residual_stamp() or nil
        local chained = self:_sync_hacker_active()
        if event_timed then self:_residual_record("kingpin_event_chain", ev_start) end
        if chained ~= true then return false end
        local binding_after = self._hacker_active_binding
        local stable_lease = stable_before
            and binding_after ~= nil and binding_after.leased == true
            and binding_after.source_event_id == binding_before.source_event_id
            and binding_after.lease_gen == binding_before.lease_gen
        if stable_lease then
            -- Throttle-skip marker, paired with M:_throttle_kingpin_activity in
            -- lua/hud/equipment.lua (E is the kyohud.hud.equipment singleton).
            E._kingpin_stable_event_seq = (E._kingpin_stable_event_seq or 0) + 1
            return true
        end
        ev_start = event_timed and self:_residual_stamp() or nil
        self:_apply_native_priority(nil)
        if event_timed then self:_residual_record("kingpin_event_priority", ev_start) end
        ev_start = event_timed and self:_residual_stamp() or nil
        self:_hacker_active_post_priority(nil)
        if event_timed then self:_residual_record("kingpin_event_post", ev_start) end
        ev_start = event_timed and self:_residual_stamp() or nil
        local binding = self._hacker_active_binding
        local src_ok, current = pcall(E.get_local_ability_activity_source, E)
        local exposed = false
        if src_ok and type(current) == "table" and current.active == true
            and binding and binding.leased == true
            and binding.release_pending ~= true
            and binding.source_event_id == current.event_id
            and binding.source_kind == current.kind
            and type(binding.leaves) == "table" and #binding.leaves == 2
            and root_exposed(E._root) then
            local verify_ok, verified = pcall(E._verify_local_ability_activity, E, current)
            if verify_ok and verified == true then
                exposed = true
                for i = 1, 2 do
                    local leaf = binding.leaves[i]
                    local v_ok, visible = safe_call(leaf, "visible")
                    if v_ok ~= CALL_OK or visible ~= false
                        or self:_h5_group_holds_visible(H5_HACKER_ACTIVE_GROUP, leaf) ~= true then
                        exposed = false
                        break
                    end
                end
            end
        end
        if event_timed then self:_residual_record("kingpin_event_final", ev_start) end
        if exposed then return true end
        local hidden = not root_exposed(E._root)
        self:_release_hacker_active(true)
        if hidden then self:_apply_native_priority(nil) end
        return false
    end)
    self._local_hacker_activity_sync = false
    E._update_ran_now = prev_ran
    E._verify_ok_now = prev_ok
    if timed and start ~= nil then
        self:_residual_record(phase or "hacker_active", start)
    end
    if not ok or result ~= true then
        self:_release_hacker_active(true)
        return false
    end
    return true
end

-- Opt-in timing wrappers for the four harmony scopes. Each original body was
-- renamed with the _unprofiled suffix and left byte-for-byte intact; these
-- public methods only add the probe stamp/record around it. A public scope
-- called outside harmony still counts (overlaps possible), and backdrop work
-- after _coordinate_h5_native_duplicates remains unclassified residue. Errors
-- from the original body propagate unchanged.
function RT:_sync_delayed_replacement(mgr)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_sync_delayed_replacement_unprofiled(mgr)
    end
    local start = self:_residual_stamp()
    self:_sync_delayed_replacement_unprofiled(mgr)
    self:_residual_record("harmony_delayed_sync", start)
end

function RT:_apply_native_priority(t, post_release)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_apply_native_priority_unprofiled(t, post_release)
    end
    local start = self:_residual_stamp()
    self:_apply_native_priority_unprofiled(t, post_release)
    self:_residual_record("harmony_priority", start)
end

function RT:_delayed_replacement_post_priority(t)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_delayed_replacement_post_priority_unprofiled(t)
    end
    local start = self:_residual_stamp()
    self:_delayed_replacement_post_priority_unprofiled(t)
    self:_residual_record("harmony_delayed_post", start)
end

-- Aggregate reserve phase: pre-priority acquisition and post-priority release
-- checks share one bounded counter; both calls are nested under harmony.
function RT:_sync_reserve_replacement(mgr)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_sync_reserve_replacement_unprofiled(mgr)
    end
    local start = self:_residual_stamp()
    self:_sync_reserve_replacement_unprofiled(mgr, probe.peak and start)
    self:_residual_record("reserve", start, "reserve_sync")
end

function RT:_reserve_replacement_post_priority(t)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_reserve_replacement_post_priority_unprofiled(t)
    end
    local start = self:_residual_stamp()
    self:_reserve_replacement_post_priority_unprofiled(t)
    self:_residual_record("reserve", start, "reserve_post")
end

-- Aggregate COPR phase: pre-priority acquisition and post-priority release
-- checks share one bounded counter; both calls are nested under harmony.
function RT:_sync_copr_replacement(mgr)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_sync_copr_replacement_unprofiled(mgr)
    end
    local start = self:_residual_stamp()
    self:_sync_copr_replacement_unprofiled(mgr)
    self:_residual_record("copr", start)
end

function RT:_copr_replacement_post_priority(t)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_copr_replacement_post_priority_unprofiled(t)
    end
    local start = self:_residual_stamp()
    self:_copr_replacement_post_priority_unprofiled(t)
    self:_residual_record("copr", start)
end

function RT:_coordinate_h5_native_duplicates(crew_receipt, timeline)
    local probe = self._residual_probe
    if not probe or probe.done or not probe.active
        or type(self._residual_stamp) ~= "function"
        or type(self._residual_record) ~= "function" then
        return self:_coordinate_h5_native_duplicates_unprofiled(crew_receipt, timeline)
    end
    local start = self:_residual_stamp()
    local certifications = self:_coordinate_h5_native_duplicates_unprofiled(crew_receipt)
    self:_residual_record("harmony_duplicates", start)
    return certifications
end

kyohud.hud._installed_hooks = kyohud.hud._installed_hooks or {}

local function safe_hook(class, method, id, fn)
    if type(class) ~= "table" then return end
    if kyohud.hud._installed_hooks[id] then return end
    if type(class[method]) ~= "function" then return end
    Hooks:PostHook(class, method, id, fn)
    kyohud.hud._installed_hooks[id] = true
end

local function safe_pre_hook(class, method, id, fn)
    if type(class) ~= "table" then return end
    if kyohud.hud._installed_hooks[id] then return end
    if type(class[method]) ~= "function" then return end
    Hooks:PreHook(class, method, id, fn)
    kyohud.hud._installed_hooks[id] = true
end

if RequiredScript == REQUIRED_CONTEXT then
    local function cb_mount(self)
        local mission = kyohud.hud.mission
        if mission then mission:on_heist_start(self) end
        local objectives = kyohud.hud.objectives
        if objectives then objectives:on_heist_start(self) end
        local alerts = kyohud.hud.alerts
        if type(alerts) == "table" and type(alerts.on_heist_start) == "function" then
            alerts:on_heist_start(self)
        end
        local assault = kyohud.hud.assault
        if type(assault) == "table" then
            assault:on_heist_start(self)
        end
        kyohud.hud.runtime:on_heist_start(self)
        kyohud.hud.runtime:mount(self)
    end
    local function cb_rebuild(self)
        if kyohud.hud.runtime._mounted and kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime:rebuild(self)
        end
    end
    local function cb_refresh(self)
        if kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime:refresh_settings(self)
        end
    end
    local function cb_disabled(self)
        if kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime._disabled = true
            apply_visibility()
        end
    end
    local function cb_enabled(self)
        if kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime._disabled = false
            apply_visibility()
        end
    end
    local function cb_ff_disabled(self)
        if kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime._freeflight = true
            apply_visibility()
        end
    end
    local function cb_ff_enabled(self)
        if kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime._freeflight = false
            apply_visibility()
        end
    end
    local function cb_update(self, t, dt)
        if kyohud.hud.runtime._manager == self then
            kyohud.hud.runtime:update(self, t, dt)
        end
    end
    local function cb_destroy(self)
        kyohud.hud.runtime:destroy(self)
    end

    safe_hook(HUDManager, "init_finalize", "KyohHUD_Runtime_InitFinalize", cb_mount)
    safe_hook(HUDManager, "_setup_player_info_hud_pd2", "KyohHUD_Runtime_SetupPlayerInfo", cb_rebuild)
    safe_hook(HUDManager, "resolution_changed", "KyohHUD_Runtime_ResolutionChanged", cb_refresh)
    safe_hook(HUDManager, "set_disabled", "KyohHUD_Runtime_SetDisabled", cb_disabled)
    safe_hook(HUDManager, "set_enabled", "KyohHUD_Runtime_SetEnabled", cb_enabled)
    safe_hook(HUDManager, "set_freeflight_disabled", "KyohUD_Runtime_FFDisabled", cb_ff_disabled)
    safe_hook(HUDManager, "set_freeflight_enabled", "KyohUD_Runtime_FFEnabled", cb_ff_enabled)
    safe_hook(HUDManager, "update", "KyohHUD_Runtime_Update", cb_update)
    safe_pre_hook(HUDManager, "destroy", "KyohHUD_Runtime_Destroy", cb_destroy)
end
