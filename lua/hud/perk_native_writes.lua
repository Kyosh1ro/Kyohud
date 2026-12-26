-- Preserve native bodies and receivers while mediating their exact leaf writes.
local script = RequiredScript
if script and script ~= "lib/managers/hud/hudteammate"
    and script ~= "lib/managers/hudmanagerpd2" then return end
kyohud = kyohud or {}
Kyosh1roHUD = kyohud
kyohud.hud = kyohud.hud or {}
local H = kyohud.hud
local S = H.perk_native_writes or {}
H.perk_native_writes = S
local unpack = unpack
local function pack(...) return {n = select("#", ...), ...} end
local function runtime()
    local r = H.runtime
    if r and type(r._perk_native_before) == "function" then return r end
end
local names = {
    radial_info_meter = "maniac", radial_info_meter_bg = "maniac",
    radial_custom = "dodge",
    radial_absorb_shield_active = "absorption", radial_absorb_health_active = "absorption",
}
local setters = {set_color = true, set_alpha = true, set_visible = true}
-- Bridge an engine-driven animate callback so every resume batch is released
-- once before the native body runs and re-acquired before control returns to
-- the renderer. The original callback keeps its own coroutine and arity.
local function animate_leaf(entry, panel, kind, leaf, fn, ...)
    local args = pack(...)
    local callback = args[1]
    if type(callback) ~= "function" then return fn(leaf, ...) end
    local function bridged(o, ...)
        local co = coroutine.create(callback)
        local inner = pack(o, ...)
        while true do
            local rt = runtime()
            local token = rt and rt._perk_batch_begin
                and rt:_perk_batch_begin(entry, panel, kind) or nil
            local result = pack(coroutine.resume(co, unpack(inner, 1, inner.n)))
            if token and rt then
                rt:_perk_batch_end(token, result[1])
            elseif S.crew_deck_after_batch then
                S.crew_deck_after_batch(entry, panel)
            end
            if not result[1] then error(result[2], 0) end
            if coroutine.status(co) == "dead" then
                return unpack(result, 2, result.n)
            end
            inner = pack(coroutine.yield(unpack(result, 2, result.n)))
        end
    end
    local rest = {}
    for i = 2, args.n do rest[i - 1] = args[i] end
    return fn(leaf, bridged, unpack(rest, 1, args.n - 1))
end
local function panel_proxy(entry, panel)
    local children = {}
    return setmetatable({}, {__index = function(_, key)
        if key == "child" then
            return function(_, name)
                local leaf = panel:child(name)
                local kind = names[name]
                if not leaf or not kind then return leaf end
                local cached = children[name]
                if cached and cached.leaf == leaf then return cached.proxy end
                local methods = {}
                local proxy = setmetatable({}, {__index = function(_, method)
                    local fn = leaf[method]
                    if type(fn) ~= "function" then return fn end
                    if not methods[method] then
                        methods[method] = function(_, ...)
                            if method == "animate" then
                                return animate_leaf(entry, panel, kind, leaf, fn, ...)
                            end
                            if not setters[method] then return fn(leaf, ...) end
                            local rt = runtime()
                            local token
                            if rt then
                                token = rt:_perk_native_before(entry, panel, leaf, kind)
                            end
                            local result
                            if rt and not token and S.crew_deck_write then
                                -- Not the managed local panel: a remote human slot
                                -- mediates only its own held deck leaves, else writes plainly.
                                result = pack(pcall(S.crew_deck_write, entry, panel, panel,
                                    name, leaf, method, fn, ...))
                            else
                                result = pack(pcall(fn, leaf, ...))
                            end
                            if token and rt then
                                rt:_perk_native_after(token, result[1])
                            end
                            if not result[1] then error(result[2], 0) end
                            return unpack(result, 2, result.n)
                        end
                    end
                    return methods[method]
                end})
                children[name] = {leaf = leaf, proxy = proxy}
                return proxy
            end
        end
        local fn = panel[key]
        if type(fn) == "function" then
            return function(_, ...) return fn(panel, ...) end
        end
        return fn
    end})
end
local function eligible(entry)
    local rt = runtime()
    local settings = kyohud.settings or {}
    local mgr = rt and rt._manager
    local slot = HUDManager and HUDManager.PLAYER_PANEL
    return rt and rt._mounted and not rt._disabled and not rt._freeflight
        and settings.enable_hud_foundation == true and settings.enable_player == true
        and _G.IS_VR ~= true
        and mgr and type(mgr._teammate_panels) == "table"
        and mgr._teammate_panels[slot] == entry
        and entry._radial_health_panel ~= nil
end
function S:install(class)
    if type(class) ~= "table" then return end
    self._installed = self._installed or setmetatable({}, {__mode = "k"})
    local installed = self._installed[class] or {}
    self._installed[class] = installed
    -- Remote cooldowns go directly from UnitNetworkHandler to HUDTeammate.
    -- Track only the event; the game keeps its animation and heist clock.
    if not installed.crew_recharge and type(class.set_grenade_cooldown) == "function"
        and Hooks and type(Hooks.PostHook) == "function" then
        Hooks:PostHook(class, "set_grenade_cooldown", "KyoHUD_CrewRecharge", function(entry, data)
            local crew = H.crew
            if crew and crew._mounted and crew.on_recharge and not entry._main_player then
                crew:on_recharge(entry, data)
            end
        end)
        installed.crew_recharge = true
    end
    local info = class.set_info_meter
    if type(info) == "function" and not installed.info then
        local function wrapped(entry, ...)
            local panel = entry._radial_health_panel
            if panel == nil then return info(entry, ...) end
            local proxy = panel_proxy(entry, panel)
            entry._radial_health_panel = proxy
            local rt = runtime()
            local token = rt and rt._perk_batch_begin
                and rt:_perk_batch_begin(entry, panel, "maniac") or nil
            local result = pack(pcall(info, entry, ...))
            if entry._radial_health_panel == proxy then entry._radial_health_panel = panel end
            if token and rt then
                rt:_perk_batch_end(token, result[1])
            elseif S.crew_deck_after_batch then
                S.crew_deck_after_batch(entry, panel)
            end
            if not result[1] then error(result[2], 0) end
            return unpack(result, 2, result.n)
        end
        installed.info = wrapped
        class.set_info_meter = wrapped
    end
    local absorb = class._animate_update_absorb
    if type(absorb) == "function" and not installed.absorb then
        local function wrapped(entry, o, shield, health, variable, blink, ...)
            if shield ~= "radial_absorb_shield_active"
                or health ~= "radial_absorb_health_active" then
                return absorb(entry, o, shield, health, variable, blink, ...)
            end
            -- No temporary field survives a yield. The original body retains its
            -- captured leaf proxies, including after the warm-up yield.
            local co = coroutine.create(absorb)
            local args = pack(entry, o, shield, health, variable, blink, ...)
            local real_panel, proxy
            while true do
                local panel = entry._radial_health_panel
                if panel ~= nil then
                    if real_panel ~= panel then
                        real_panel = panel
                        proxy = panel_proxy(entry, panel)
                    end
                    entry._radial_health_panel = proxy
                end
                local rt = runtime()
                local token = rt and real_panel ~= nil and rt._perk_batch_begin
                    and rt:_perk_batch_begin(entry, real_panel, "absorption") or nil
                local result = pack(coroutine.resume(co, unpack(args, 1, args.n)))
                if entry._radial_health_panel == proxy then entry._radial_health_panel = panel end
                if token and rt then
                    rt:_perk_batch_end(token, result[1])
                elseif real_panel ~= nil and S.crew_deck_after_batch then
                    S.crew_deck_after_batch(entry, real_panel)
                end
                if not result[1] then error(result[2], 0) end
                if coroutine.status(co) == "dead" then
                    return unpack(result, 2, result.n)
                end
                args = pack(coroutine.yield(unpack(result, 2, result.n)))
            end
        end
        installed.absorb = wrapped
        class._animate_update_absorb = wrapped
    end
end
S:install(HUDTeammate)

local GROUPS = {maniac = "local_p_maniac", absorption = "local_p_absorption", dodge = "local_p_dodge"}
local LEAVES = {
    maniac = {"radial_info_meter", "radial_info_meter_bg"},
    absorption = {"radial_absorb_shield_active", "radial_absorb_health_active"},
    dodge = {"radial_custom"},
}
local function invoke_optional(obj, key, ...)
    local fn = obj[key]
    if type(fn) == "function" then return fn(obj, ...) end
end

local function read(obj, key, ...)
    if obj == nil then return nil end
    local ok, value = pcall(invoke_optional, obj, key, ...)
    if ok then return value end
end
local function finite(v)
    return type(v) == "number" and v == v and v > -math.huge and v < math.huge
end
local function read_rgba(color)
    return color.r, color.g, color.b, color.a
end
local SNAPSHOT_CHANNELS = {"alpha", "r", "g", "b", "a"}
-- Transient checks need identities and alpha only. Still read and validate
-- every channel, but materialize tables only for independent publications.
local function inspect_leaves(radial, kind, retain)
    local out = retain and {} or nil
    local first, second, alpha1, alpha2
    for i, name in ipairs(LEAVES[kind]) do
        local leaf = read(radial, "child", name)
        if not leaf or read(leaf, "parent") ~= radial then return nil end
        local alpha, visible = read(leaf, "alpha"), read(leaf, "visible")
        local color = read(leaf, "color")
        if not finite(alpha) or type(visible) ~= "boolean" or not color then return nil end
        local ok, r, g, b, a = pcall(read_rgba, color)
        if not ok or not finite(r) or not finite(g) or not finite(b) or not finite(a) then return nil end
        if out then
            out[i] = {leaf = leaf, alpha = alpha, visible = visible, r = r, g = g, b = b, a = a}
        end
        if i == 1 then first, alpha1 = leaf, alpha else second, alpha2 = leaf, alpha end
    end
    return first, second, alpha1, alpha2, out
end
local function snapshot(radial, kind)
    local _, _, _, _, out = inspect_leaves(radial, kind, true)
    return out
end
local function same(a, b)
    if not a or not b or #a ~= #b then return false end
    for i, v in ipairs(a) do
        local w = b[i]
        if v.leaf ~= w.leaf or v.visible ~= w.visible then return false end
        for _, k in ipairs(SNAPSHOT_CHANNELS) do
            if math.abs(v[k] - w[k]) > 0.00001 then return false end
        end
    end
    return true
end
-- Drop the managed Maniac publication binding and the gauge's owned
-- publication with it, so a stale applied source can never outlive the
-- identity it was proven against.
local function clear_maniac_publication(rt, withdraw)
    if rt._maniac_publication == nil and not withdraw then return end
    rt._maniac_publication = nil
    local gauge = H.player and H.player._gauge
    if gauge and type(gauge.apply_info_meter) == "function" then
        pcall(gauge.apply_info_meter, gauge, nil, withdraw)
    end
end
local function context(rt, entry, radial, kind)
    if not eligible(entry) or rt ~= runtime() or entry._panel == nil then return nil end
    local player = read(entry._panel, "child", "player")
    if read(player, "child", "radial_health_panel") ~= radial then return nil end
    rt._perk_native_records = rt._perk_native_records or {}
    local rec = rt._perk_native_records[kind]
    -- At most two leaves per kind. Keep the identities local until the
    -- binding changes; never reuse a pending publication or its values.
    local names = LEAVES[kind]
    local first = read(radial, "child", names[1])
    local second
    if names[2] then second = read(radial, "child", names[2]) end
    local changed = not rec or rec.radial ~= radial or rec.generation ~= rt._generation
        or rec.entry ~= entry or rec.manager ~= rt._manager
        or type(rec.leaves) ~= "table" or rec.leaves[1] ~= first or rec.leaves[2] ~= second
        or #rec.leaves > #names
    if changed then
        if rec and not rt:_h5_release_group(GROUPS[kind]) then return nil end
        if kind == "maniac" then clear_maniac_publication(rt) end
        rec = {entry = entry, radial = radial, kind = kind, leaves = {first, second},
            generation = rt._generation, manager = rt._manager}
        rt._perk_native_records[kind] = rec
    end
    return rec
end
-- The manager can fail a final proof or lose the lease *after* applying
-- the new ratio. Never leave a duplicate behind on this same publication;
-- an obsolete transaction must not retire another player's replacement.
local function withdraw_publication(rt, rec)
    if not rt._perk_native_records or rt._perk_native_records[rec.kind] ~= rec
        or rt._generation ~= rec.generation or rt._manager ~= rec.manager then return end
    if rec.kind == "maniac" then
        rec._maniac_source_unconfirmed = true
        clear_maniac_publication(rt, true)
    elseif rec.kind == "dodge" then
        local gauge = H.player and H.player._gauge
        if gauge and type(gauge.apply_dodge) == "function" then
            pcall(gauge.apply_dodge, gauge, nil)
        end
        rec._dodge_ratio = nil
    end
end
local function invalidate(rt, rec)
    rec.blocked = true
    rec.pending = nil
    rec.txn = nil
    rec.stable = nil
    rt:_h5_release_group(GROUPS[rec.kind])
    withdraw_publication(rt, rec)
    local binding = rec.kind == "maniac" and rt._maniac_binding or nil
    if rec.kind == "absorption" then binding = rt._absorption_binding end
    if rec.kind == "dodge" then binding = rt._dodge_binding end
    if binding then
        binding.leased = false
        binding.certified = false
    end
end
local function ready(rt, rec)
    if rec.blocked then return false end
    local first, second, a1, a2, now = inspect_leaves(rec.radial, rec.kind, rec.pending ~= nil)
    if not first then invalidate(rt, rec); return false end
    local state = rt._h5_groups and rt._h5_groups[GROUPS[rec.kind]]
    if state then
        local nv = H.native_visibility
        if state._release_pending or state.manager ~= rt._manager
            or state.root_gen ~= rt._generation or state.entry_panel ~= rec.entry._panel
            or #state.targets ~= #LEAVES[rec.kind]
            or state.targets[1] ~= first or math.abs(a1) > 0.00001
            or (second and (state.targets[2] ~= second or math.abs(a2) > 0.00001)) then
            invalidate(rt, rec); return false
        end
        if not nv or nv:acquire(state.owner, state.generation, state.requests) ~= true then
            invalidate(rt, rec); return false
        end
    elseif rec.pending and not same(rec.pending, now) then
        invalidate(rt, rec); return false
    end
    return true
end
local function binding_for(rt, kind)
    if kind == "maniac" then return rt._maniac_binding end
    if kind == "absorption" then return rt._absorption_binding end
    if kind == "dodge" then return rt._dodge_binding end
end
local function same_leaves(list, leaves)
    if type(list) ~= "table" or type(leaves) ~= "table" or #list ~= #leaves then return false end
    for i = 1, #leaves do
        if list[i] ~= leaves[i] then return false end
    end
    return true
end
local function read_absorb_amount(entry)
    return entry._absorb_active_amount
end
local function source_fresh(rt, rec)
    local P = H.player
    if not P or P._mounted ~= true or P._manager ~= rec.manager
        or rt._manager ~= rec.manager then
        return false
    end
    local gauge = P._gauge
    if rec.kind == "maniac" then
        -- A real managed publication is the authoritative owned source. The
        -- stamped binding must still match this exact record; otherwise the
        -- possibly stale health-effects cache remains the unmanaged fallback.
        local im = gauge and gauge._info_meter_publication or nil
        local stamp = rt._maniac_publication
        if not (type(im) == "table" and im.known == true
            and type(stamp) == "table" and stamp.manager == rec.manager
            and stamp.entry == rec.entry and stamp.radial == rec.radial
            and stamp.root_gen == rt._generation) then
            local effects = gauge and gauge._health_effects
            im = type(effects) == "table" and effects.info_meter or nil
            if type(im) ~= "table" or im.known ~= true then return false end
        end
        if not finite(im.current) or im.current < 0 then return false end
        if not finite(im.total) or im.total < 0 then return false end
        local A = H.actors
        local read_ratios = A and A._read_local_maniac_ratios
        if type(read_ratios) ~= "function" then return false end
        local current, total = read_ratios(managers and managers.player)
        return current ~= nil and math.abs(current - im.current) <= 0.00001
            and math.abs(total - im.total) <= 0.00001
    end
    local effects = gauge and gauge._health_effects
    if type(effects) ~= "table" then return false end
    if rec.kind == "absorption" then
        local ab = effects.absorption
        if type(ab) ~= "table" or ab.known ~= true then return false end
        if not finite(ab.amount) or ab.amount < 0 then return false end
        local amount_ok, amount = pcall(read_absorb_amount, rec.entry)
        if not amount_ok then return false end
        if not finite(amount) or amount < 0 then return false end
        if math.abs(amount - ab.amount) > 0.00001 then return false end
        return true
    end
    return false
end
-- A transaction is only started from an already certified exact source. This
-- keeps the cached certificate honest: primitive identities, source binding and
-- root generation are all re-checked here, never inferred from a bare boolean.
local function stable_source(rt, rec)
    local binding = binding_for(rt, rec.kind)
    if type(binding) ~= "table" or binding.leased ~= true
        or binding.certified ~= true then
        return false
    end
    if binding.manager ~= rec.manager or binding.entry ~= rec.entry
        or binding.radial ~= rec.radial or binding.entry_panel ~= rec.entry._panel
        or binding.root_gen ~= rt._generation then
        return false
    end
    return same_leaves(binding.leaves, rec.leaves)
end
local function clear_binding(rt, rec)
    local binding = binding_for(rt, rec.kind)
    if binding then
        binding.leased = false
        binding.certified = false
    end
end
-- One validated release at the outer boundary, nested setters write directly.
local function enter_txn(rt, rec, leaf)
    if rec.blocked then return false end
    if rec.txn then
        local pending = rec.pending
        if not pending then return false end
        local found = false
        for _, v in ipairs(pending) do
            if v.leaf == leaf then found = true; break end
        end
        if not found then return false end
        rec.txn = rec.txn + 1
        return true
    end
    if not ready(rt, rec) then return false end
    if not stable_source(rt, rec) then return false end
    local first, second = inspect_leaves(rec.radial, rec.kind)
    if not first then invalidate(rt, rec); return false end
    if leaf ~= first and leaf ~= second then return false end
    -- Strict validation precedes release: an external write is never
    -- laundered into a native publication by the next animation resume.
    if not rt:_h5_release_group(GROUPS[rec.kind]) then
        invalidate(rt, rec); return false
    end
    rec.pending = snapshot(rec.radial, rec.kind)
    if not rec.pending then invalidate(rt, rec); return false end
    rec.stable = stable_source(rt, rec)
    clear_binding(rt, rec)
    rec.txn = 1
    if rec.kind == "dodge" then
        rec._dodge_outcome = nil
        rec._dodge_ratio = nil
    end
    if rec.kind == "maniac" then
        rec._maniac_outcome = nil
    end
    return true
end
-- Immediate certified re-acquisition before control returns to the renderer.
local function exit_txn(rt, rec, succeeded)
    if type(rec) ~= "table" then return end
    if not rec.txn then return end
    if not succeeded or rec.generation ~= rt._generation then
        invalidate(rt, rec)
        return
    end
    rec.txn = rec.txn - 1
    if rec.txn > 0 then return end
    rec.txn = nil
    if rec.kind == "dodge" then
        local outcome = rec._dodge_outcome
        if outcome == "zero" or outcome == "fallback" then
            if rt._h5_groups and rt._h5_groups[GROUPS.dodge] then
                rt:_h5_release_group(GROUPS.dodge)
            end
            local binding = rt._dodge_binding
            if binding then
                binding.leased = false
                binding.certified = false
            end
            if outcome == "fallback" then withdraw_publication(rt, rec) end
            rec.pending = nil
            rec.stable = nil
            rec._dodge_ratio = nil
            return
        end
        if outcome ~= "ok" then
            invalidate(rt, rec)
            return
        end
    end
    if rec.kind == "maniac" then
        local outcome = rec._maniac_outcome
        rec._maniac_outcome = nil
        if outcome == "fallback" then
            if rt._h5_groups and rt._h5_groups[GROUPS.maniac] then
                rt:_h5_release_group(GROUPS.maniac)
            end
            local binding = rt._maniac_binding
            if binding then
                binding.leased = false
                binding.certified = false
            end
            withdraw_publication(rt, rec)
            rec.pending = nil
            rec.stable = nil
            return
        end
    end
    -- The post-write check publishes identities and pulse alphas only.
    -- inspect_leaves still validates every live colour and visibility.
    local first, second, alpha1, alpha2 = inspect_leaves(rec.radial, rec.kind)
    if not first then
        invalidate(rt, rec)
        return
    end
    if rec.kind == "absorption" and not source_fresh(rt, rec) then
        clear_binding(rt, rec)
        rec.pending = nil
        rec.stable = nil
        return
    end
    local targets = {first, second}
    local P = H.player
    if rec.kind == "absorption" then
        local gauge = P and P._gauge
        local applied_ok, applied = false, false
        if gauge and type(gauge.apply_absorption_pulse) == "function" then
            applied_ok, applied = pcall(gauge.apply_absorption_pulse, gauge,
                alpha1, alpha2)
        end
        if not applied_ok or applied ~= true then
            clear_binding(rt, rec)
            rec.pending = nil
            rec.stable = nil
            return
        end
    end
    local verify_ok, verify_value = false, nil
    if P and type(P.verify_perk) == "function" then
        verify_ok, verify_value = pcall(P.verify_perk, P, rec.kind)
    end
    if not verify_ok or verify_value ~= true then
        clear_binding(rt, rec)
        withdraw_publication(rt, rec)
        rec.pending = nil
        rec.stable = nil
        return
    end
    if rec.kind ~= "dodge" and not source_fresh(rt, rec) then
        if rec.kind == "maniac" then
            -- The lease was returned before the native write. Until a fresh
            -- source agrees again, ordinary sync must not re-mask using the
            -- last player snapshot (including updates without a new capture).
            withdraw_publication(rt, rec)
            rt:_release_local_maniac()
        else
            clear_binding(rt, rec)
        end
        rec.pending = nil
        rec.stable = nil
        return
    end
    rt:_h5_acquire_group(GROUPS[rec.kind], targets, {
        manager = rec.manager, entry_panel = rec.entry._panel,
        root_gen = rt._generation})
    local state = rt._h5_groups and rt._h5_groups[GROUPS[rec.kind]]
    if not state or state._release_pending then
        invalidate(rt, rec)
        return
    end
    local stable = rec.stable
    if rec.kind == "dodge" then stable = true end
    if stable then
        local binding = binding_for(rt, rec.kind)
        if rec.kind == "dodge" then
            if not binding or binding.manager ~= rec.manager or binding.entry ~= rec.entry
                or binding.radial ~= rec.radial
                or binding.entry_panel ~= rec.entry._panel
                or binding.root_gen ~= rt._generation
                or not same_leaves(binding.leaves, targets) then
                binding = {manager = rec.manager, entry = rec.entry,
                    entry_panel = rec.entry._panel, radial = rec.radial,
                    leaves = targets, group_key = GROUPS.dodge,
                    root_gen = rt._generation, leased = false, certified = false}
                rt._dodge_binding = binding
            end
        end
        if binding and binding.manager == rec.manager and binding.entry == rec.entry
            and binding.radial == rec.radial
            and binding.entry_panel == rec.entry._panel
            and binding.root_gen == rt._generation
            and same_leaves(binding.leaves, targets) then
            binding.leased = true
            binding.certified = true
            if rec.kind == "dodge" then binding.ratio = rec._dodge_ratio end
        end
    end
    rec.pending = nil
    rec.stable = nil
    if rec.kind == "dodge" then rec._dodge_ratio = nil end
end
local function owned_verified(kind)
    local rt = runtime()
    return rt and rt:_perk_owned_verified(kind) == true
end
-- Drop the live single-use token and scrub every native/service/state/record
-- reference the scratch may still hold. The scratch table itself stays reusable
-- but is never itself the active token after this returns.
local function clear_sync_receipt(rt)
    rt._perk_sync_receipt = nil
    local scratch = rt._perk_sync_scratch
    if type(scratch) ~= "table" then return end
    local records = scratch.records
    if type(records) == "table" then
        for i = #records, 1, -1 do records[i] = nil end
    end
    scratch.group_key = nil
    scratch.state = nil
    scratch.owner = nil
    scratch.generation = nil
    scratch.property = nil
    scratch.entries = nil
    scratch.trim_epoch = nil
    scratch.count = nil
end
-- Prove that ready()'s strict nv:acquire just validated and holds this exact
-- group, then hand the runtime a single-use receipt. The runtime only skips
-- the redundant same-group nv:acquire while the canonical ledger still matches
-- these captured records; otherwise it discards the receipt and re-runs the
-- original strict acquisition. The receipt never outlives the synchronous sync
-- stack and is cleared by the caller on every return path. The scratch and its
-- records array are allocated once per runtime and repopulated in place so the
-- steady path performs no receipt allocation.
local function publish_sync_receipt(rt, group_key, state, property)
    local nv = H.native_visibility
    if not nv or type(nv._entries) ~= "table"
        or type(nv._get_entry_index) ~= "function"
        or type(nv._is_allowed) ~= "function" then
        return false
    end
    local requests = state and state.requests
    if type(requests) ~= "table" or #requests == 0 then return false end
    local index = nv:_get_entry_index()
    local by_property = index[property]
    if not by_property then return false end
    local scratch = rt._perk_sync_scratch
    if type(scratch) ~= "table" then
        scratch = {records = {}}
        rt._perk_sync_scratch = scratch
    end
    local records = scratch.records
    if type(records) ~= "table" then
        records = {}
        scratch.records = records
    end
    local filled = 0
    for i, req in ipairs(requests) do
        local obj = req.id
        if req.property ~= property or not nv:_is_allowed(obj, property) then
            clear_sync_receipt(rt)
            return false
        end
        local record = by_property[obj]
        if record == nil or record.object ~= obj or record.property ~= property
            or record.owner ~= state.owner
            or record.generation ~= state.generation
            or record.applied_value ~= req.value
            or nv._entries[index.positions[record]] ~= record then
            clear_sync_receipt(rt)
            return false
        end
        filled = i
        records[i] = record
    end
    for i = filled + 1, #records do records[i] = nil end
    scratch.group_key = group_key
    scratch.state = state
    scratch.owner = state.owner
    scratch.generation = state.generation
    scratch.property = property
    scratch.entries = nv._entries
    scratch.trim_epoch = nv._trim_epoch
    scratch.count = #nv._entries
    rt._perk_sync_receipt = scratch
    return true
end
local function managed_dodge_enabled(rt)
    local settings = kyohud.settings or {}
    return rt ~= nil and rt._mounted == true and not rt._disabled and not rt._freeflight
        and settings.enable_hud_foundation == true and settings.enable_player == true
        and _G.IS_VR ~= true
end

local function managed_maniac_enabled(rt)
    local settings = kyohud.settings or {}
    return rt ~= nil and rt._mounted == true and not rt._disabled and not rt._freeflight
        and settings.enable_hud_foundation == true and settings.enable_player == true
        and _G.IS_VR ~= true
end
-- Sticky source policy: an actual managed publication proved the authoritative
-- actors channel for this exact dodge record. The marker is not a render
-- certificate; it only forces later ordinary syncs to keep failing closed while
-- that channel is temporarily missing or invalid. Identity changes create a
-- fresh record and therefore a fresh policy.
local function dodge_source_policy(rt)
    if not managed_dodge_enabled(rt) then return false end
    local slot = HUDManager and HUDManager.PLAYER_PANEL
    local mgr = rt._manager
    if slot == nil or not mgr or type(mgr._teammate_panels) ~= "table" then
        return false
    end
    local entry = mgr._teammate_panels[slot]
    local panel = type(entry) == "table" and entry._panel or nil
    if panel == nil then return false end
    local player = read(panel, "child", "player")
    local radial = player and read(player, "child", "radial_health_panel") or nil
    local rec = rt._perk_native_records and rt._perk_native_records.dodge
    if not radial or type(rec) ~= "table" or rec.blocked
        or rec._dodge_source_policy ~= true then
        return false
    end
    if rec.entry ~= entry or rec.radial ~= radial
        or rec.manager ~= rt._manager or rec.generation ~= rt._generation then
        return false
    end
    local leaves = rec.leaves
    return type(leaves) == "table" and leaves[1] ~= nil
        and leaves[1] == read(radial, "child", "radial_custom")
end
-- Fresh detached copy of the real actors custom-radial channel. The source is
-- read through the public getter on every managed boundary; the stale player
-- gauge cache is never treated as a publication receipt.
local function fresh_dodge_source()
    local A = H.actors
    local slot = HUDManager and HUDManager.PLAYER_PANEL
    if type(A) ~= "table" or type(A.get_actor) ~= "function" or slot == nil then return nil end
    local ok, actor = pcall(A.get_actor, A, slot, "custom_radial")
    if not ok or type(actor) ~= "table" then return nil end
    local effects = actor.health_effects
    local cr = type(effects) == "table" and effects.custom_radial or nil
    if type(cr) ~= "table" or cr.known ~= true then return nil end
    local current, total, ratio = cr.current, cr.total, cr.ratio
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
-- Fresh detached copy of the real actors info-meter channel. The capture is
-- written by the registered actors PostHook that runs after the native
-- teammate body inside the same manager relay call; the stale player gauge
-- cache is never treated as a publication receipt.
local function fresh_maniac_source(slot)
    local A = H.actors
    if type(A) ~= "table" or type(A.get_actor) ~= "function" or slot == nil then return nil end
    local ok, actor = pcall(A.get_actor, A, slot, "info_meter")
    if not ok or type(actor) ~= "table" then return nil end
    local effects = actor.health_effects
    local im = type(effects) == "table" and effects.info_meter or nil
    if type(im) ~= "table" or im.known ~= true then return nil end
    local current, total, max = im.current, im.total, im.max
    if not finite(current) or current < 0 then return nil end
    if not finite(total) or total < 0 then return nil end
    if not finite(max) or max <= 0 then return nil end
    return {known = true, current = current, total = total, max = max}
end
local function maniac_matches(fresh, data)
    if type(fresh) ~= "table" or type(data) ~= "table" then return false end
    if not finite(data.current) or data.current < 0 then return false end
    if not finite(data.total) or data.total < 0 then return false end
    if not finite(data.max) or data.max <= 0 then return false end
    return math.abs(fresh.current - data.current) <= 0.00001
        and math.abs(fresh.total - data.total) <= 0.00001
        and math.abs(fresh.max - data.max) <= 0.00001
end
local function publication_ratio(data)
    if type(data) ~= "table" then return nil end
    local current, total = data.current, data.total
    if not finite(current) or current < 0 then return nil end
    if not finite(total) or total < 0 then return nil end
    if total > 0 then
        local ratio = current / total
        if ratio < 0 then ratio = 0 elseif ratio > 1 then ratio = 1 end
        return ratio
    end
    if current > 0 then return nil end
    return 0
end
local function find_publication(...)
    for i = 1, select("#", ...) do
        local value = select(i, ...)
        if type(value) == "table" and finite(value.current) and finite(value.total) then
            return value
        end
    end
end
local function dodge_matches(fresh, ratio)
    if type(fresh) ~= "table" or type(ratio) ~= "number" then return false end
    return math.abs(fresh.ratio - ratio) <= 0.00001
end
local function dodge_payload_ok(radial, ratio, current)
    local leaf = read(radial, "child", "radial_custom")
    if not leaf then return false end
    local visible = read(leaf, "visible")
    local alpha = read(leaf, "alpha")
    local color = read(leaf, "color")
    if type(visible) ~= "boolean" or not finite(alpha) or not color then return false end
    local ok, r = pcall(function() return color.r end)
    if not ok or not finite(r) then return false end
    if ratio <= 0 then
        return visible == false and math.abs(r) <= 0.00001
    end
    if visible ~= true then return false end
    if math.abs(r - ratio) <= 0.00001 then return true end
    return finite(current) and math.abs(r - current) <= 0.00001
end
-- A manager publication body is the only place where the actors PostHook that
-- captures the new ratio runs after the teammate setter. Mark that exact
-- synchronous scope on the transaction token so the nested teammate call may
-- mediate the new payload before the actors source reflects it. Outside this
-- scope the teammate seam keeps requiring an already-fresh actors source.
local function dodge_manager_enter(rec, entry, radial, rt)
    if type(rec) ~= "table" then return nil end
    local scope = rec._dodge_manager_scope
    if type(scope) ~= "table" then
        scope = {depth = 0}
        rec._dodge_manager_scope = scope
    end
    if scope.depth == 0 then
        scope.root_gen = rt._generation
        scope.entry = entry
        scope.radial = radial
    end
    scope.depth = scope.depth + 1
    return scope
end
local function dodge_manager_leave(scope)
    if type(scope) ~= "table" then return end
    scope.depth = scope.depth - 1
    if scope.depth <= 0 then
        scope.depth = 0
        scope.root_gen = nil
        scope.entry = nil
        scope.radial = nil
    end
end
local function dodge_manager_scope_active(rt, entry)
    local rec = rt and rt._perk_native_records and rt._perk_native_records.dodge
    if type(rec) ~= "table" or rec.entry ~= entry then return false end
    local scope = rec._dodge_manager_scope
    if type(scope) ~= "table" or scope.depth <= 0 then return false end
    return scope.root_gen == rt._generation and rec.manager == rt._manager
end
-- Direct HUDTeammate publication is mediated only when the actual actors
-- channel already holds the exact publication value, or when the call is nested
-- inside the exact validated manager publication for this entry/root. Otherwise
-- the native body runs untouched; the seam never fabricates the missing capture.
local function dodge_teammate_call(original, entry, ...)
    local rt = runtime()
    local panel = type(entry) == "table" and entry._radial_health_panel or nil
    if panel ~= nil and S.crew_deck_remote and S.crew_deck_remote(entry) then
        -- A remote human slot: the untouched native body runs against the
        -- proxy so its exact held radial_custom leaf stays masked.
        local proxy = panel_proxy(entry, panel)
        entry._radial_health_panel = proxy
        local result = pack(pcall(original, entry, ...))
        if entry._radial_health_panel == proxy then entry._radial_health_panel = panel end
        S.crew_deck_after_batch(entry, panel)
        if not result[1] then error(result[2], 0) end
        return unpack(result, 2, result.n)
    end
    if not managed_dodge_enabled(rt) or panel == nil then
        return original(entry, ...)
    end
    local data = find_publication(...)
    local ratio = publication_ratio(data)
    if ratio == nil then return original(entry, ...) end
    if not dodge_manager_scope_active(rt, entry)
        and not dodge_matches(fresh_dodge_source(), ratio) then
        return original(entry, ...)
    end
    local rec = context(rt, entry, panel, "dodge")
    if not rec then return original(entry, ...) end
    local token = rt:_perk_batch_begin(entry, panel, "dodge")
    if not token then return original(entry, ...) end
    local outer = token.txn == 1
    local proxy = panel_proxy(entry, panel)
    entry._radial_health_panel = proxy
    local result = pack(pcall(original, entry, ...))
    if entry._radial_health_panel == proxy then entry._radial_health_panel = panel end
    local ok = result[1]
    if ok and outer then
        local after = fresh_dodge_source()
        local source_valid = dodge_matches(after, ratio)
            and dodge_payload_ok(panel, ratio, data and data.current)
        if source_valid then rec._dodge_source_policy = true end
        if not (source_valid and rt:_perk_dodge_commit(token, after) == true) then
            token._dodge_outcome = "fallback"
        end
    end
    if not ok then token._dodge_outcome = "fallback" end
    rt:_perk_batch_end(token, ok)
    if not ok then error(result[2], 0) end
    return unpack(result, 2, result.n)
end
-- Outer manager boundary: the original body includes the registered actors
-- PostHook, so the actual capture is only read after the native publication and
-- must match both the published argument and the resulting native payload.
local function dodge_manager_call(rt, current, mgr, peer, data, ...)
    local slot = HUDManager and HUDManager.PLAYER_PANEL
    local effective_slot = peer or slot
    if not managed_dodge_enabled(rt) or slot == nil or effective_slot ~= slot
        or rt._manager ~= mgr then
        return current(mgr, peer, data, ...)
    end
    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[effective_slot] or nil
    local panel = type(entry) == "table" and entry._panel or nil
    local player = panel and read(panel, "child", "player") or nil
    local radial = player and read(player, "child", "radial_health_panel") or nil
    local ratio = publication_ratio(data)
    if not radial or ratio == nil then return current(mgr, peer, data, ...) end
    local rec = context(rt, entry, radial, "dodge")
    if not rec then return current(mgr, peer, data, ...) end
    local token = rt:_perk_batch_begin(entry, radial, "dodge")
    if not token then return current(mgr, peer, data, ...) end
    local scope = dodge_manager_enter(token, entry, radial, rt)
    local result = pack(pcall(current, mgr, peer, data, ...))
    dodge_manager_leave(scope)
    local ok = result[1]
    local committed = false
    if ok then
        local fresh = fresh_dodge_source()
        local source_valid = dodge_matches(fresh, ratio)
            and dodge_payload_ok(radial, ratio, data.current)
        -- The actual managed publication proved the authoritative channel,
        -- including zero and failed owned-render fallbacks. Remember that policy
        -- even when the render commit below does not succeed.
        if source_valid then rec._dodge_source_policy = true end
        if source_valid and rt:_perk_dodge_commit(token, fresh) == true then
            committed = true
        end
    end
    if not committed then token._dodge_outcome = "fallback" end
    rt:_perk_batch_end(token, ok)
    if not ok then error(result[2], 0) end
    return unpack(result, 2, result.n)
end
local function install_manager(rt)
    local class = HUDManager
    if type(class) ~= "table" or type(class.set_teammate_custom_radial) ~= "function" then
        return
    end
    S._manager_installed = S._manager_installed or setmetatable({}, {__mode = "k"})
    local installed = S._manager_installed[class]
    local current = class.set_teammate_custom_radial
    if installed and (installed.current == current or installed.wrapped == current) then
        return
    end
    local function wrapped(mgr, ...)
        return dodge_manager_call(rt, current, mgr, ...)
    end
    S._manager_installed[class] = {current = current, wrapped = wrapped}
    class.set_teammate_custom_radial = wrapped
end
-- Outer Maniac manager boundary: the original body includes the registered
-- actors PostHook, so the actual info-meter capture is only readable after the
-- native publication returns and must match the published argument exactly.
local function maniac_manager_call(rt, current, mgr, peer, data, ...)
    local slot = HUDManager and HUDManager.PLAYER_PANEL
    local effective_slot = peer or slot
    if not managed_maniac_enabled(rt) or slot == nil or effective_slot ~= slot
        or rt._manager ~= mgr or type(data) ~= "table"
        or not finite(data.current) or data.current < 0
        or not finite(data.total) or data.total < 0
        or not finite(data.max) or data.max <= 0 then
        return current(mgr, peer, data, ...)
    end
    local panels = mgr._teammate_panels
    local entry = type(panels) == "table" and panels[effective_slot] or nil
    local panel = type(entry) == "table" and entry._panel or nil
    local player = panel and read(panel, "child", "player") or nil
    local radial = player and read(player, "child", "radial_health_panel") or nil
    if not radial then return current(mgr, peer, data, ...) end
    local rec = context(rt, entry, radial, "maniac")
    if not rec then return current(mgr, peer, data, ...) end
    local token = rt:_perk_batch_begin(entry, radial, "maniac")
    if not token then
        local result = pack(pcall(current, mgr, peer, data, ...))
        if not result[1] then error(result[2], 0) end
        local slot_now = HUDManager and HUDManager.PLAYER_PANEL
        local panels_now = slot_now ~= nil and mgr._teammate_panels or nil
        local entry_now = type(panels_now) == "table" and panels_now[slot_now] or nil
        local panel_now = type(entry_now) == "table" and entry_now._panel or nil
        local player_now = panel_now ~= nil and read(panel_now, "child", "player") or nil
        local radial_now = player_now ~= nil
            and read(player_now, "child", "radial_health_panel") or nil
        local fresh = entry_now == entry and radial_now == radial
            and fresh_maniac_source(slot_now) or nil
        if fresh and maniac_matches(fresh, data) and type(rec) == "table" and not rec.blocked
            and rec.entry == entry and rec.radial == radial and rec.manager == mgr
            and rec.generation == rt._generation
            and rt._perk_native_records ~= nil and rt._perk_native_records.maniac == rec
            and type(rec.leaves) == "table" then
            local values = snapshot(radial, "maniac")
            if values and values[1].alpha == 1 and values[2].alpha == 1
                and values[1].leaf == rec.leaves[1] and values[2].leaf == rec.leaves[2] then
                local ratio = data.total / data.max
                if ratio < 0 then ratio = 0 elseif ratio > 1 then ratio = 1 end
                if finite(values[2].r) and math.abs(values[2].r - ratio) <= 0.00001
                    and type(rt._perk_maniac_commit) == "function"
                    and rt:_perk_maniac_commit(rec, fresh) == true then
                    rec._maniac_source_unconfirmed = true
                    rt:_sync_local_maniac()
                end
            end
        end
        -- No prior lease: a failed first paint or acquisition never reaches
        -- exit_txn. Retire only this record's owned rectangles here as well.
        local state = rt._h5_groups and rt._h5_groups[GROUPS.maniac]
        if entry_now == entry and radial_now == radial and (not state or state._release_pending) then
            withdraw_publication(rt, rec)
        end
        return unpack(result, 2, result.n)
    end
    local result = pack(pcall(current, mgr, peer, data, ...))
    local ok = result[1]
    if ok then
        -- The registered actors PostHook ran inside current: the fresh capture
        -- must reflect this exact publication, and only the certified commit
        -- (publication apply + real capture refresh + targeted verify) lets
        -- the transaction exit below re-mask the exact leaves before return.
        local fresh = fresh_maniac_source(slot)
        local committed = false
        if maniac_matches(fresh, data)
            and type(rt._perk_maniac_commit) == "function" then
            committed = rt:_perk_maniac_commit(token, fresh) == true
        end
        if not committed then token._maniac_outcome = "fallback" end
    end
    rt:_perk_batch_end(token, ok)
    if not ok then error(result[2], 0) end
    return unpack(result, 2, result.n)
end
local function install_info_manager(rt)
    local class = HUDManager
    if type(class) ~= "table" or type(class.set_info_meter) ~= "function" then
        return
    end
    S._info_manager_installed = S._info_manager_installed or setmetatable({}, {__mode = "k"})
    local installed = S._info_manager_installed[class]
    local current = class.set_info_meter
    if installed and (installed.current == current or installed.wrapped == current) then
        return
    end
    local function wrapped(mgr, ...)
        return maniac_manager_call(rt, current, mgr, ...)
    end
    S._info_manager_installed[class] = {current = current, wrapped = wrapped}
    class.set_info_meter = wrapped
end
local function install_manager_after_mount(rt)
    if not rt then return end
    if type(rt.mount) == "function" and rt._perk_mount_wrapper ~= true then
        local mount = rt.mount
        rt.mount = function(self, ...)
            local result = pack(mount(self, ...))
            install_manager(self)
            install_info_manager(self)
            return unpack(result, 1, result.n)
        end
        rt._perk_mount_wrapper = true
    end
    if rt._mounted then
        install_manager(rt)
        install_info_manager(rt)
    end
end
function S:install_custom(class)
    if type(class) ~= "table" then return end
    local original = class.set_custom_radial
    if type(original) ~= "function" then return end
    self._custom_installed = self._custom_installed or setmetatable({}, {__mode = "k"})
    local installed = self._custom_installed[class]
    if installed and (installed.original == original or installed.wrapped == original) then
        return
    end
    local function wrapped(entry, ...)
        return dodge_teammate_call(original, entry, ...)
    end
    self._custom_installed[class] = {original = original, wrapped = wrapped}
    class.set_custom_radial = wrapped
end
S:install_custom(HUDTeammate)
function S:attach(rt)
    if not rt then return end
    install_manager_after_mount(rt)
    if rt._sync_local_maniac == rt._perk_native_maniac_wrapper then return end
    function rt:_release_local_absorption()
        self:_h5_release_group(GROUPS.absorption)
        self._absorption_binding = nil
        local gauge = H.player and H.player._gauge
        if gauge then
            gauge._absorb_pulse_armor = nil
            gauge._absorb_pulse_health = nil
        end
    end
    function rt:_perk_native_before(entry, radial, leaf, kind)
        local rec = context(self, entry, radial, kind)
        if not rec then return nil end
        if not enter_txn(self, rec, leaf) then return nil end
        return rec
    end
    function rt:_perk_native_after(rec, succeeded)
        exit_txn(self, rec, succeeded)
    end
    function rt:_perk_batch_begin(entry, radial, kind)
        local rec = context(self, entry, radial, kind)
        if not rec then return nil end
        if not rec.leaves or not rec.leaves[1] then return nil end
        if not enter_txn(self, rec, rec.leaves[1]) then return nil end
        return rec
    end
    function rt:_perk_batch_end(rec, succeeded)
        exit_txn(self, rec, succeeded)
    end
    function rt:_sync_local_absorption()
        clear_sync_receipt(self)
        local key = GROUPS.absorption
        local mgr = self._manager
        local entry = mgr and mgr._teammate_panels and mgr._teammate_panels[HUDManager.PLAYER_PANEL]
        local player = entry and read(entry._panel, "child", "player")
        local radial = player and read(player, "child", "radial_health_panel")
        local rec = entry and radial and context(self, entry, radial, "absorption")
        local P = H.player
        local gauge = P and P._gauge
        local effects = gauge and gauge._health_effects
        local amount = effects and effects.absorption
        if not rec or not P or P._mounted ~= true or P._manager ~= mgr
            or not amount or amount.known ~= true or not finite(amount.amount)
            or amount.amount < 0 or gauge._absorption_render_known ~= true
            or gauge._absorption_render_amount ~= amount.amount
            or not owned_verified("absorption") or not ready(self, rec) then
            self:_release_local_absorption()
            return
        end
        local shield, health = inspect_leaves(radial, "absorption")
        if not shield then self:_release_local_absorption(); return end
        -- Reuse identities only, never certification. A foreign acquisition
        -- may retain arguments, so it always receives its own array.
        local old = self._absorption_binding
        local reuse = self._h5_acquire_group == self._builtin_h5_acquire_group
            and old and old.manager == mgr and old.entry == entry and old.radial == radial
            and old.entry_panel == entry._panel and old.root_gen == self._generation
            and old.leased == true and old.certified == true and type(old.leaves) == "table"
            and #old.leaves == 2 and rawequal(old.leaves[1], shield) and rawequal(old.leaves[2], health)
        local targets = reuse and old.leaves or {shield, health}
        local held = self._h5_groups and self._h5_groups[key]
        if held and not held._release_pending then
            local publish_ok, published = pcall(publish_sync_receipt, self, key, held, "alpha")
            if not publish_ok then
                clear_sync_receipt(self)
                error(published, 0)
            end
            if not published then clear_sync_receipt(self) end
        end
        local ok, err = pcall(self._h5_acquire_group, self, key, targets, {
            manager = mgr, entry_panel = entry._panel, root_gen = self._generation})
        clear_sync_receipt(self)
        if not ok then error(err, 0) end
        local state = self._h5_groups and self._h5_groups[key]
        if state and not state._release_pending then
            rec.pending = nil
            if reuse and self._absorption_binding == old and old.leased and old.certified
                and old.leaves == targets and targets[1] == shield and targets[2] == health then return end
            self._absorption_binding = {manager = mgr, entry = entry,
                entry_panel = entry._panel, radial = radial, leaves = targets,
                root_gen = self._generation, leased = true, certified = true}
        else
            self._absorption_binding = nil
        end
    end
    local sync = rt._sync_local_maniac
    function rt:_sync_local_maniac(...)
        if managed_maniac_enabled(self) then install_info_manager(self) end
        local mgr = self._manager
        local entry = mgr and mgr._teammate_panels and mgr._teammate_panels[HUDManager.PLAYER_PANEL]
        local player = entry and read(entry._panel, "child", "player")
        local radial = player and read(player, "child", "radial_health_panel")
        local rec = entry and radial and context(self, entry, radial, "maniac")
        if rec and (not ready(self, rec) or (rec._maniac_source_unconfirmed
            and not source_fresh(self, rec))) then
            self:_release_local_maniac()
        else
            local held = rec and self._h5_groups and self._h5_groups[GROUPS.maniac]
            if held and not held._release_pending then
                local publish_ok, published = pcall(publish_sync_receipt, self, GROUPS.maniac, held, "alpha")
                if not publish_ok then
                    clear_sync_receipt(self)
                    error(published, 0)
                end
                if not published then clear_sync_receipt(self) end
            end
            local ok, err = pcall(sync, self, ...)
            clear_sync_receipt(self)
            if not ok then error(err, 0) end
            local state = self._h5_groups and self._h5_groups[GROUPS.maniac]
            if rec and state and not state._release_pending then
                rec.pending = nil
                if rec._maniac_source_unconfirmed then rec._maniac_source_unconfirmed = nil end
            end
        end
        self:_sync_local_absorption()
    end
    rt._perk_native_maniac_wrapper = rt._sync_local_maniac
    local dodge_sync = rt._sync_local_dodge
    if type(dodge_sync) == "function"
        and rt._perk_native_dodge_wrapper ~= dodge_sync then
        function rt:_sync_local_dodge(...)
            local managed = managed_dodge_enabled(self)
            if managed then install_manager(self) end
            local rec = self._perk_native_records and self._perk_native_records.dodge
            if rec and rec.blocked then
                self:_release_local_dodge()
                return
            end
            local fresh = managed and fresh_dodge_source() or nil
            -- Once a real managed publication proved the authoritative channel,
            -- an ordinary sync with a missing/invalid source must keep failing
            -- closed on every pass instead of resurrecting the stale gauge cache.
            -- Only an exact current entry/radial/root record consults the marker.
            if managed and fresh == nil and dodge_source_policy(self) then
                self:_release_local_dodge()
                return
            end
            local result = dodge_sync(self, fresh)
            return result
        end
        rt._perk_native_dodge_wrapper = rt._sync_local_dodge
    end
end
S:attach(H.runtime)

-- Remote base-HUD writers reset alpha through set_color(), including every
-- resume of the health tween. Mediate only already leased leaves; neither
-- the native containers nor their visibility are owned here.
local CREW_COLOR_KEYS = {"crew_1", "crew_2", "crew_3"}
local CREW_COLOR_RADIAL = {radial_health = true, radial_shield = true}
local CREW_COLOR_AMMO = {ammo_clip = true, ammo_total = true}
local CREW_COLOR_REVIVES = "revive_panel"

local function crew_color_position(rt, entry)
    local settings = kyohud.settings
    if not rt or not rt._mounted or rt._disabled or rt._freeflight or _G.IS_VR == true
        or not settings or settings.enable_hud_foundation ~= true or settings.enable_crew ~= true then
        return nil
    end
    local slots = rt._manager and rt._manager._teammate_panels
    local slot, peer_id = entry._id, entry._peer_id
    if type(slots) ~= "table" or not finite(slot) or slot < 1 or slot > 4
        or not HUDManager or slot == HUDManager.PLAYER_PANEL or slots[slot] ~= entry
        or entry._ai ~= false or not finite(peer_id) or peer_id <= 0 then return nil end
    local A = H.actors
    if A and type(A.crew_native_occupant) == "function" then
        return A:crew_native_occupant(slot, peer_id)
    end
end

local function crew_color_source(entry)
    local rt = runtime()
    local pos, token = crew_color_position(rt, entry)
    local key = pos and CREW_COLOR_KEYS[pos]
    if not key or token == nil then return nil end
    -- Keep only source identity across a deferred native animation, never a
    -- lease or a verification. Those are read anew at every native write.
    return {entry = entry, entry_panel = entry._panel,
        rt = rt, manager = rt._manager, generation = rt._generation,
        pos = pos, token = token, key = key}
end

local function crew_roots_exposed(card, crew, foundation)
    if not card or not crew or not foundation or card:parent() ~= crew or crew:parent() ~= foundation
        or card:visible() ~= true or crew:visible() ~= true or foundation:visible() ~= true then
        return false
    end
    local ca, ra, fa = card:alpha(), crew:alpha(), foundation:alpha()
    return finite(ca) and ca > 0 and ra == 1 and finite(fa) and fa > 0
end

local function crew_color_group(source)
    local rt, entry = source.rt, source.entry
    local groups = rt._h5_groups
    local state = groups and groups[source.key]
    if not state or state._release_pending or state.property ~= "alpha"
        or runtime() ~= rt or rt._manager ~= source.manager or rt._generation ~= source.generation
        or state.manager ~= source.manager or state.root_gen ~= source.generation
        or state.entry_panel ~= source.entry_panel or entry._panel ~= source.entry_panel then return nil end
    local C = H.crew
    local pos = source.pos
    local shown = C and C._native_coverage and C._native_coverage[pos]
    local card = C and C._cards and C._cards[pos]
    if not C or C._mounted ~= true or C._manager ~= source.manager or C._render_verified ~= true
        or not shown or shown.valid ~= true or shown.ai ~= false or shown.slot ~= entry._id
        or shown.peer_id ~= entry._peer_id or shown.occupant_token ~= source.token
        or not card or not C._expected_positions or C._expected_positions[pos] ~= true then return nil end
    local live_pos, live_token = crew_color_position(rt, entry)
    if live_pos ~= pos or live_token ~= source.token then return nil end
    local ok, exposed = pcall(crew_roots_exposed, card.root, C._root, rt._root_panel)
    if not ok or not exposed then return nil end
    if source.clock then
        local s = card._transient
        if state.crew_clock ~= source.token or state.targets[1] ~= source.clock
            or not s or s.kind ~= "mugshot_downed" or s.token ~= source.token
            or not s.seconds or not s.clock_targets or s.clock_targets[1] ~= source.clock
            or s.icon ~= entry._condition_icon then return nil end
        local checked, displayed = pcall(card.state_displayed, card, C._root, s)
        if not checked or not displayed then return nil end
    end
    return state, card.root
end

local function crew_color_check_chain(source, panel, branch, name, leaf)
    local entry = source.entry
    if branch == "identity" then
        return name == "name" and entry._panel == panel and alive(panel) and alive(leaf)
            and panel:child(name) == leaf and leaf:parent() == panel
    end
    if source.clock then
        return entry._panel == panel and alive(panel) and alive(leaf)
            and panel:child(name) == leaf and leaf:parent() == panel and leaf:visible()
            and finite(entry._timer) and entry._timer < 11
    end
    local entry_panel, player = entry._panel, entry._player_panel
    if not entry_panel or not player or entry_panel:child("player") ~= player
        or player:parent() ~= entry_panel then return false end
    if branch == CREW_COLOR_REVIVES then
        if player:child(branch) ~= panel or panel:parent() ~= player then return false end
    elseif branch then
        local weapons = player:child("weapons_panel")
        if not weapons or weapons:parent() ~= player or weapons:child(branch) ~= panel
            or panel:parent() ~= weapons then return false end
    else
        -- During the synchronous native call the Lua field can be proxied;
        -- the Diesel tree, including this canonical parent, never changes.
        if player:child("radial_health_panel") ~= panel or panel:parent() ~= player then return false end
    end
    return panel:child(name) == leaf and leaf:parent() == panel
end

local function crew_color_leaf_current(source, panel, branch, name, leaf)
    local ok, matches = pcall(crew_color_check_chain, source, panel, branch, name, leaf)
    return ok and matches == true
end

local function crew_finish_color(source, panel, branch, name, leaf, state, root, nv, record, ok, ...)
    local rt = source.rt
    local current = rt._h5_groups and rt._h5_groups[source.key]
    if ok and select(1, ...) ~= false and current == state and H.native_visibility == nv then
        local pos, token = crew_color_position(rt, source.entry)
        if pos == source.pos and token == source.token and rt._generation == source.generation
            and crew_color_leaf_current(source, panel, branch, name, leaf)
            and not nv:_finish_native_color(record) then
            -- A refused clock write need not take down the rest of the card.
            if source.clock then
                local card = H.crew and H.crew._cards and H.crew._cards[pos]
                if card and card.root == root then card:yield_timer(leaf, false) end
            else
                read(root, "set_visible", false)
            end
            rt:_h5_release_group(source.key)
        end
    end
    if not ok then error((...), 0) end
    return ...
end

local function crew_call_color_writer(source, panel, branch, name, leaf, fn, receiver, ...)
    local state, root = crew_color_group(source)
    local nv = H.native_visibility
    if state and nv and type(nv._begin_native_color) == "function"
        and type(nv._finish_native_color) == "function"
        and crew_color_leaf_current(source, panel, branch, name, leaf) then
        local record = nv:_begin_native_color(state.owner, state.generation, leaf)
        if record then
            return crew_finish_color(source, panel, branch, name, leaf, state, root, nv, record,
                pcall(fn, receiver, ...))
        end
    end
    return fn(receiver, ...)
end

local function crew_color_proxy(source, panel, names, weapon)
    local children = {}
    -- Retain forwarding functions, not a result or a native property. Resolve
    -- the child and its current setter again on every lookup, including heals.
    return setmetatable({}, {__index = function(object, key)
        if key == "child" then
            local function child(_, name)
                local leaf = panel:child(name)
                if not leaf or not names[name] then return leaf end
                local cached = children[name]
                if cached and rawequal(cached.leaf, leaf) then return cached.proxy end
                local proxy = setmetatable({}, {__index = function(object, method)
                    local fn = leaf[method]
                    if type(fn) ~= "function" then return fn end
                    if method == "set_color" then
                        local item = children[name]
                        if item and item.proxy == object and item.setter == fn then return item.forward end
                        local forward
                        if source.local_writer then
                            forward = function(_, ...) return source.local_writer(source, name, leaf, fn, ...) end
                        else
                            forward = function(_, ...)
                                return crew_call_color_writer(source, panel, weapon, name, leaf, fn, leaf, ...)
                            end
                        end
                        if source.field == "_armor_data" and item and item.proxy == object then
                            item.setter, item.forward = fn, forward
                        end
                        return forward
                    end
                    return function(_, ...) return fn(leaf, ...) end
                end})
                children[name] = {leaf = leaf, proxy = proxy}
                return proxy
            end
            if source.field == "_armor_data" then rawset(object, "child", child) end
            return child
        end
        local fn = panel[key]
        if type(fn) == "function" then return function(_, ...) return fn(panel, ...) end end
        return fn
    end})
end

local function crew_restore_radial(entry, panel, proxy, ok, ...)
    if entry._radial_health_panel == proxy then entry._radial_health_panel = panel end
    if not ok then error((...), 0) end
    return ...
end

local local_radial_call
local function install_crew_radial_color(class, installed, key)
    local native = class[key]
    if type(native) ~= "function" or installed[key] then return end
    local function wrapped(entry, data, ...)
        local panel = entry._radial_health_panel
        if panel and entry._main_player and HUDManager and entry._id == HUDManager.PLAYER_PANEL
            and type(data) == "table" and local_radial_call then
            return local_radial_call(native, entry, panel, key, data, ...)
        end
        if not panel or type(data) ~= "table" or not finite(data.current) or data.current < 0
            or not finite(data.total) or data.total <= 0 then return native(entry, data, ...) end
        local source = crew_color_source(entry)
        if not source then return native(entry, data, ...) end
        local proxy = crew_color_proxy(source, panel, CREW_COLOR_RADIAL)
        entry._radial_health_panel = proxy
        -- The setter schedules (does not yield). Its own callback retains
        -- the leaf proxy, while the entry retains only the original panel.
        return crew_restore_radial(entry, panel, proxy, pcall(native, entry, data, ...))
    end
    installed[key] = wrapped
    class[key] = wrapped
end

local function install_crew_revives_color(class, installed)
    local native = class.set_revives_amount
    if type(native) ~= "function" or installed.set_revives_amount then return end
    local function wrapped(entry, amount, ...)
        local source = finite(amount) and crew_color_source(entry)
        local panel = source and read(entry._player_panel, "child", CREW_COLOR_REVIVES)
        local bg = panel and read(panel, "child", "revive_bg")
        if not bg then return native(entry, amount, ...) end
        -- The synchronous native body writes the amount text and the colour
        -- of this background. Preserve both, but keep the exact held alpha:
        -- exposing the background would make H5 release the whole crew group.
        return crew_call_color_writer(source, panel, CREW_COLOR_REVIVES, "revive_bg", bg,
            native, entry, amount, ...)
    end
    installed.set_revives_amount = wrapped
    class.set_revives_amount = wrapped
end

-- The native flash captures the timer, then writes a different Color on each
-- resume. A PostHook runs too late. Bracket only those resumes, without
-- swapping the panel or retaining a lease across yields. Tail calls forward
-- nils and avoid allocating argument/result tables on each animation frame.
local function forward_clock_flash(source, co, ok, ...)
    if not ok then error((...), 0) end
    if coroutine.status(co) == "dead" then return ... end
    return forward_clock_flash(source, co, crew_call_color_writer(source, source.entry_panel,
        nil, "condition_timer", source.clock, coroutine.resume, co, coroutine.yield(...)))
end

local function install_crew_clock(class, installed)
    local native = class._animate_timer_flash
    if type(native) ~= "function" or installed.crew_clock then return end
    local function wrapped(entry, ...)
        local source = not entry._main_player and crew_color_source(entry)
        local clock = source and read(source.entry_panel, "child", "condition_timer")
        if not clock then return native(entry, ...) end
        source.clock, source.key = clock, "crew_clock_" .. source.pos
        local co = coroutine.create(native)
        return forward_clock_flash(source, co, coroutine.resume(co, entry, ...))
    end
    installed.crew_clock = wrapped
    class._animate_timer_flash = wrapped
end

-- set_cheater writes Color on the existing name leaf (including alpha).
-- PostHook alone cannot distinguish that write from a third-party conflict.
local function install_peer_signal(class, installed)
    local native = class.set_cheater
    if type(native) ~= "function" or installed.set_cheater then return end
    local function wrapped(entry, marked, ...)
        local source = marked == true and crew_color_source(entry)
        local panel = source and source.entry_panel
        local name = panel and alive(panel) and read(panel, "child", "name")
        if not name or not H.actors:crew_peer_marked(source.pos, source.token) then
            return native(entry, marked, ...)
        end
        local state, root = crew_color_group(source)
        if not state then return native(entry, marked, ...) end
        local card = H.crew._cards[source.pos]
        local ok, shown = pcall(card.sync_peer_mark, card, true)
        if not ok or not shown then
            read(root, "set_visible", false)
            source.rt:_h5_release_group(source.key)
            return native(entry, marked, ...)
        end
        return crew_call_color_writer(source, panel, "identity", "name", name, native, entry, marked, ...)
    end
    installed.set_cheater = wrapped
    class.set_cheater = wrapped
end

local function install_crew_color(class)
    local installed = S._installed and S._installed[class]
    if not installed then return end
    install_crew_radial_color(class, installed, "set_health")
    install_crew_radial_color(class, installed, "set_armor")
    install_crew_revives_color(class, installed)
    install_peer_signal(class, installed)
    install_crew_clock(class, installed)
    local ammo = class.set_ammo_amount_by_type
    if type(ammo) ~= "function" or installed.crew_ammo then return end
    -- Check the delegate once at installation, never on a shot. Only the
    -- desktop writer has the synchronous two-colour contract below.
    local stock = false
    if debug and type(debug.getinfo) == "function" then
        local ok, info = pcall(debug.getinfo, ammo, "S")
        stock = ok and info and type(info.source) == "string"
            and info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "") == "lib/managers/hud/hudteammate"
    end
    local function wrapped(entry, kind, max_clip, clip, total, max, ...)
        if entry._main_player == true and HUDManager and entry._id == HUDManager.PLAYER_PANEL then
            local w = H.weapons
            local rt = H.runtime
            local held = rt and rt._h5_groups and rt._h5_groups.local_p_w
            if held and w and w._native_ammo_write and (kind == "secondary" or kind == "primary") then
                return w:_native_ammo_write(rt, held, ammo, stock, entry, kind, max_clip, clip, total, max, ...)
            end
            return ammo(entry, kind, max_clip, clip, total, max, ...)
        end
        local panel = ...
        local source
        if (kind == "secondary" or kind == "primary") and finite(clip) and clip >= 0
            and finite(total) and total >= clip then source = crew_color_source(entry) end
        if source then
            local weapon = kind .. "_weapon_panel"
            local weapons = read(entry._player_panel, "child", "weapons_panel")
            local exact = read(weapons, "child", weapon)
            if exact and (panel == nil or panel == exact) then
                return ammo(entry, kind, max_clip, clip, total, max,
                    crew_color_proxy(source, exact, CREW_COLOR_AMMO, weapon), select(2, ...))
            end
        end
        return ammo(entry, kind, max_clip, clip, total, max, ...)
    end
    installed.crew_ammo = wrapped
    class.set_ammo_amount_by_type = wrapped
end

install_crew_color(HUDTeammate)

-- Remote deck writers. The native panel of a remote human keeps rewriting the
-- leaves its owned crew card holds at alpha 0: the Maniac relay and its tween,
-- the per-frame absorption blink, the three-second damage flash, the custom
-- radial and the delayed-damage leaves. Each write is mediated only while the
-- exact leaf belongs to the crew_deck lease of the occupant that is still live
-- in that slot; nothing is cached across writes. Whether the card is shown
-- stays the deck sync's decision: keeping a held leaf at 0 never exposes or
-- hides anything that sync did not already settle.
local CREW_DECK_DELAYED = {
    radial_delayed_damage_armor = "armor", radial_delayed_damage_health = "health",
}
local CREW_DECK_DIRTY_MAX = 32
local crew_deck_dirty, crew_deck_channels, crew_deck_dirty_n = {}, {}, 0

local function crew_deck_check_chain(entry, radial, parent, name, leaf)
    local entry_panel, player = entry._panel, entry._player_panel
    if not entry_panel or not player or entry_panel:child("player") ~= player
        or player:parent() ~= entry_panel
        or player:child("radial_health_panel") ~= radial or radial:parent() ~= player then
        return false
    end
    if parent ~= radial and (radial:child("radial_delayed_damage") ~= parent
        or parent:parent() ~= radial) then
        return false
    end
    return parent:child(name) == leaf and leaf:parent() == parent
end

local function crew_deck_leaf_current(entry, radial, parent, name, leaf)
    local ok, matches = pcall(crew_deck_check_chain, entry, radial, parent, name, leaf)
    return ok and matches == true
end

-- A heal retains the health child in a closure, not the HUDTeammate field.
-- Retain only its source identity, never an old lease or a render verdict.
local function base_current(s, rt, state, name, leaf, refresh)
    local entry = s.entry
    local r = H.player and H.player._delayed_source_receipt
    local valid = eligible(entry) and rt._manager == s.mgr and r and r.unit == s.unit and r.damage == s.damage
        and not state._release_pending and state.manager == s.mgr and state.root_gen == rt._generation
        and state.entry_panel == entry._panel and s.panel == entry._panel
        and entry[s.field] == s.data and s.name == name and finite(s.data.current) and s.data.current >= 0
        and finite(s.data.total) and s.data.total == r[s.total]
        and crew_deck_leaf_current(entry, s.radial, s.radial, name, leaf)
        and rt:_local_vitals_for_write(entry, refresh)
    return valid
end

local function base_done(s, rt, state, name, leaf, nv, record, ok, ...)
    if not ok or select(1, ...) == false or not record or H.native_visibility ~= nv
        or not rt._h5_groups or rt._h5_groups.local_p_p ~= state
        or record.owner ~= state.owner or record.generation ~= state.generation
        or not base_current(s, rt, state, name, leaf, false)
        or not nv:_finish_native_color(record, nil, 1) then
        local actual = read(leaf, "alpha")
        local conflict = finite(actual) and actual ~= 0 and actual ~= 1
        rt:_local_radial_refusal(state, conflict and leaf, name)
    end
    if not ok then error((...), 0) end
    return ...
end

local function base_color(s, name, leaf, fn, ...)
    if not s.entry then return fn(leaf, ...) end
    s.wrote = true
    local rt, nv = runtime(), H.native_visibility
    local state = rt and rt._h5_groups and rt._h5_groups.local_p_p
    if not state or state.entry_panel ~= s.panel or not nv then return fn(leaf, ...) end
    local record = nv:_begin_native_color(state.owner, state.generation, leaf)
    if not record then
        -- An unknown armor channel has no lease at all. A held but changed
        -- alpha, on the other hand, must not be laundered by the next colour.
        if nv:_held_native_alpha(state.owner, state.generation, leaf) ~= nil then
            local actual = read(leaf, "alpha")
            rt:_local_radial_refusal(state, finite(actual) and actual ~= 0 and leaf, name)
        end
        return fn(leaf, ...)
    end
    if not base_current(s, rt, state, name, leaf, true) then record = nil end
    return base_done(s, rt, state, name, leaf, nv, record, pcall(fn, leaf, ...))
end

local function restore_base(s, proxy, ok, ...)
    local entry = s.entry
    if entry._radial_health_panel == proxy then entry._radial_health_panel = s.radial end
    -- A scheduled heal may not write a single colour until the next resume.
    if not s.wrote and eligible(entry) then
        local rt = runtime()
        local state = rt._h5_groups and rt._h5_groups.local_p_p
        if state and (not ok or not base_current(s, rt, state, s.name, read(s.radial, "child", s.name), true)) then
            rt:_local_radial_refusal(state)
        end
    end
    if s.field == "_armor_data" then
        s.entry, s.mgr, s.unit, s.damage, s.panel, s.data, s.wrote = nil, nil, nil, nil, nil, nil, nil
    end
    if not ok then error((...), 0) end
    return ...
end

local BASE_SOURCE = {}
local_radial_call = function(native, entry, panel, key, data, ...)
    -- Shield interpolation is synchronous. Reuse its forwarding objects only
    -- within this group's lifetime, never a proof, a reentrant call or a heal
    -- (the latter retains its own source until the final animation resume).
    local health = key == "set_health"
    local rt = not health and runtime()
    local group = rt and rt._h5_groups and rt._h5_groups.local_p_p
    local proxy = group and group.shield_proxy
    local s = proxy and rawget(proxy, BASE_SOURCE)
    if not s or s.radial ~= panel or s.entry then
        local reusable = group and group.entry_panel == entry._panel and not (s and s.entry)
        s = {radial = panel, field = health and "_health_data" or "_armor_data",
            name = health and "radial_health" or "radial_shield",
            total = health and "health_total" or "armor_total", local_writer = base_color}
        proxy = crew_color_proxy(s, panel, CREW_COLOR_RADIAL)
        proxy[BASE_SOURCE] = s
        if reusable then group.shield_proxy = proxy end
    end
    s.entry, s.mgr, s.panel, s.data = entry, managers and managers.hud, entry._panel, data
    s.unit = read(managers and managers.player, "player_unit")
    s.damage = read(s.unit, "character_damage")
    entry._radial_health_panel = proxy
    return restore_base(s, proxy, pcall(native, entry, data, ...))
end

-- Cheap ownership first (is this leaf in the slot's binding at all?), then the
-- live identity of the occupant, then the exact H5 group. Read anew per write.
local function crew_deck_state(entry, radial, leaf)
    local rt = runtime()
    local decks = rt and rt._crew_perkdeck
    local binding = decks and decks[entry._id]
    if type(binding) ~= "table" or binding.leased ~= true or type(binding.leaves) ~= "table"
        or binding.entry_panel ~= entry._panel or binding.radial ~= radial then return nil end
    local held = false
    for i = 1, #binding.leaves do
        if binding.leaves[i] == leaf then held = true; break end
    end
    if not held then return nil end
    local pos, token = crew_color_position(rt, entry)
    if not pos or token == nil or binding.position ~= pos or binding.occupant_token ~= token
        or binding.manager ~= rt._manager then return nil end
    local state = rt._h5_groups and rt._h5_groups[binding.group_key]
    if not state or state._release_pending or state.property ~= "alpha"
        or state.manager ~= rt._manager or state.root_gen ~= rt._generation
        or state.entry_panel ~= entry._panel then return nil end
    return state, rt
end

local function crew_deck_finish(entry, radial, parent, name, leaf, state, rt, nv, record, alpha, ok, ...)
    if ok and select(1, ...) ~= false and H.native_visibility == nv
        and crew_deck_state(entry, radial, leaf) == state
        and crew_deck_leaf_current(entry, radial, parent, name, leaf)
        and not nv:_finish_native_color(record, alpha) then
        -- The exact owned-alpha readback failed: hand the whole deck lease back
        -- so the native leaf, not a half-masked one, is what remains.
        rt:_release_crew_perkdeck(entry._id)
    end
    if not ok then error((...), 0) end
    return ...
end

-- The absorption blink and the damage fade call set_alpha on every frame. On a
-- leaf this slot's lease already masks, that call only names the alpha the
-- native wants back: keep it as the lease's restore value. Nothing reaches the
-- engine, so there is no identity to prove, nothing to re-mask and no garbage.
local function crew_deck_defer_alpha(entry, radial, leaf, alpha)
    local nv = H.native_visibility
    local rt = runtime()
    local decks = rt and rt._crew_perkdeck
    local binding = decks and decks[entry._id]
    if not nv or type(nv._defer_native_alpha) ~= "function" or type(binding) ~= "table"
        or binding.leased ~= true or type(binding.leaves) ~= "table"
        or binding.entry_panel ~= entry._panel or binding.radial ~= radial then return false end
    local state = rt._h5_groups and rt._h5_groups[binding.group_key]
    if not state or state._release_pending or state.property ~= "alpha" then return false end
    return nv:_defer_native_alpha(state.owner, state.generation, leaf, alpha) == true
end

local function crew_deck_write(entry, radial, parent, name, leaf, method, fn, ...)
    local settings = kyohud.settings
    if not settings or settings.enable_crew ~= true then return fn(leaf, ...) end
    if method == "set_alpha" and crew_deck_defer_alpha(entry, radial, leaf, (...)) then return end
    if method ~= "set_visible" and crew_deck_dirty_n < CREW_DECK_DIRTY_MAX then
        crew_deck_dirty_n = crew_deck_dirty_n + 1
        crew_deck_dirty[crew_deck_dirty_n] = leaf
        crew_deck_channels[crew_deck_dirty_n] = name == "radial_custom" and "custom" or CREW_DECK_DELAYED[name]
    end
    if method ~= "set_color" and method ~= "set_alpha" then return fn(leaf, ...) end
    local state, rt = crew_deck_state(entry, radial, leaf)
    local nv = H.native_visibility
    if state and nv and type(nv._begin_native_color) == "function"
        and type(nv._finish_native_color) == "function"
        and crew_deck_leaf_current(entry, radial, parent, name, leaf) then
        local record = nv:_begin_native_color(state.owner, state.generation, leaf)
        if record then
            -- set_alpha names the exact alpha the native wants back later,
            -- including 0; set_color resets it through the colour's own alpha.
            local alpha = nil
            if method == "set_alpha" then alpha = (...) end
            return crew_deck_finish(entry, radial, parent, name, leaf, state, rt, nv, record,
                alpha, pcall(fn, leaf, ...))
        end
    end
    return fn(leaf, ...)
end

-- Custom and debt setters can change a hidden-by-lease ratio or end it
-- without exposing a single leaf. Compare with the last displayed scalar;
-- this is a dirty signal only, never a substitute for live certification.
local function red_channel(c) return c.r end
local function crew_deck_after_batch(entry, radial)
    local n = crew_deck_dirty_n
    if n == 0 then return end
    crew_deck_dirty_n = 0
    local rt = runtime()
    local decks = rt and rt._crew_perkdeck
    local binding = decks and decks[entry._id]
    local data = binding and binding.radial == radial and binding.data
    local changed = false
    for i = 1, n do
        local leaf, channel = crew_deck_dirty[i], crew_deck_channels[i]
        crew_deck_dirty[i], crew_deck_channels[i] = nil, nil
        if not changed then
            local shown = read(leaf, "visible") == true
            if shown then
                local alpha = read(leaf, "alpha")
                changed = not finite(alpha) or alpha > 0
            end
            if not changed and channel and data then
                local old = channel == "custom" and data.dodge and data.dodge.ratio
                    or data.delayed and data.delayed[channel]
                if old then
                    if not shown then changed = true
                    else
                        local ok, r = pcall(red_channel, read(leaf, "color"))
                        changed = not ok or r ~= old
                    end
                end
            end
        end
    end
    if not changed then
        return
    end
    local pos, token = crew_color_position(rt, entry)
    if not pos or token == nil or type(rt._sync_crew_perkdeck) ~= "function" then return end
    pcall(rt._sync_crew_perkdeck, rt, rt._manager, nil)
end

-- A remote human slot that the live roster currently presents on a card.
local function crew_deck_remote(entry)
    if type(entry) ~= "table" then return false end
    local pos, token = crew_color_position(runtime(), entry)
    return pos ~= nil and token ~= nil
end

-- Never the dedicated local panel (its own seams own it), a bot or an unknown
-- occupant. Ownership itself is still proved lazily at every write.
local function crew_deck_candidate(entry)
    if type(entry) ~= "table" or entry._ai ~= false or not HUDManager
        or not finite(entry._id) or entry._id == HUDManager.PLAYER_PANEL then return false end
    local settings = kyohud.settings
    return settings ~= nil and settings.enable_hud_foundation == true
        and settings.enable_crew == true and _G.IS_VR ~= true
end

S.crew_deck_write = crew_deck_write
S.crew_deck_after_batch = crew_deck_after_batch
S.crew_deck_remote = crew_deck_remote

-- Run an engine-driven native animation body in its own coroutine so every
-- resume ends on the batch boundary. Receiver, arguments and yields are kept.
local function crew_deck_resume_batches(entry, radial, body, ...)
    local co = coroutine.create(body)
    local inner = pack(...)
    while true do
        local result = pack(coroutine.resume(co, unpack(inner, 1, inner.n)))
        crew_deck_after_batch(entry, radial)
        if not result[1] then error(result[2], 0) end
        if coroutine.status(co) == "dead" then
            return unpack(result, 2, result.n)
        end
        inner = pack(coroutine.yield(unpack(result, 2, result.n)))
    end
end

local function crew_deck_leaf_proxy(entry, radial, parent, name, leaf)
    local methods = {}
    return setmetatable({}, {__index = function(_, method)
        local fn = leaf[method]
        if type(fn) ~= "function" then return fn end
        local bound = methods[method]
        if not bound then
            if setters[method] then
                bound = function(_, ...)
                    return crew_deck_write(entry, radial, parent, name, leaf, method, fn, ...)
                end
            else
                bound = function(_, ...) return fn(leaf, ...) end
            end
            methods[method] = bound
        end
        return bound
    end})
end

local function crew_deck_real_radial(entry)
    local radial = read(entry._player_panel, "child", "radial_health_panel")
    if radial ~= nil and read(radial, "parent") == entry._player_panel then return radial end
end

-- The damage flash receives its leaf as an argument, not through the panel
-- field: hand the native body a proxy of that exact leaf instead.
local function install_crew_damage(class, installed)
    local native = class._animate_damage_taken
    if type(native) ~= "function" or installed.crew_damage then return end
    local function wrapped(entry, indicator, ...)
        local radial = crew_deck_candidate(entry) and indicator ~= nil
            and crew_deck_real_radial(entry) or nil
        if not radial or read(radial, "child", "damage_indicator") ~= indicator then
            return native(entry, indicator, ...)
        end
        local proxy = crew_deck_leaf_proxy(entry, radial, radial, "damage_indicator", indicator)
        return crew_deck_resume_batches(entry, radial, native, entry, proxy, ...)
    end
    installed.crew_damage = wrapped
    class._animate_damage_taken = wrapped
end

-- update_delayed_damage reads its two leaves under their own container. Only
-- that container is proxied; every other child keeps whatever the panel field
-- already resolves to (the real panel, or the health/armor colour proxy).
local function delayed_proxy(entry, radial, inner, make_leaf)
    local leaves = {}
    local container_proxy, container_real
    local function leaf_child(_, leaf_name)
        local leaf = container_real:child(leaf_name)
        if not leaf or not CREW_DECK_DELAYED[leaf_name] then return leaf end
        local cached = leaves[leaf_name]
        if not cached or cached.leaf ~= leaf then
            cached = {leaf = leaf, proxy = make_leaf(
                entry, radial, container_real, leaf_name, leaf)}
            leaves[leaf_name] = cached
        end
        return cached.proxy
    end
    local function child(_, name)
        if name ~= "radial_delayed_damage" then return inner:child(name) end
        local container = radial:child(name)
        if not container then return container end
        if container_real ~= container then
            container_real = container
            leaves = {}
            container_proxy = setmetatable({}, {__index = function(_, key)
                if key == "child" then return leaf_child end
                local fn = container[key]
                if type(fn) == "function" then
                    return function(_, ...) return fn(container, ...) end
                end
                return fn
            end})
        end
        return container_proxy
    end
    return setmetatable({}, {__index = function(_, key)
        if key == "child" then return child end
        local fn = inner[key]
        if type(fn) == "function" then return function(_, ...) return fn(inner, ...) end end
        return fn
    end})
end

-- Local update_delayed_damage writes both colours even if one of the two
-- leaves is invisible. Intercept only those exact calls, not visible(),
-- damage_indicator, the reserve, or arbitrary setters on the userdata.
local function debt_color_done(rt, b, nv, record, name, ok, ...)
    local leaf = record.object
    if not ok or select(1, ...) == false or rt._delayed_binding ~= b or not b.leased
        or H.native_visibility ~= nv or record.owner ~= b.owner or record.generation ~= b.lease_gen
        or not crew_deck_leaf_current(b.entry, b.radial, b.delayed, name, leaf)
        or not nv:_finish_native_color(record, nil, 1) then
        if rt._delayed_binding == b then
            local actual = read(leaf, "alpha")
            if finite(actual) and actual ~= 0 and actual ~= 1 then b.conflict = true end
            rt:_release_delayed_replacement(false)
        end
    end
    if not ok then error((...), 0) end
    return ...
end

local function local_debt_leaf(entry, radial, panel, name, leaf)
    local function color(_, ...)
        local rt, nv = runtime(), H.native_visibility
        local b = rt and rt._delayed_binding
        if b and b.leased and not b.release_pending and b.entry == entry and b.radial == radial
            and b.delayed == panel and (leaf == b.armor_leaf or leaf == b.health_leaf)
            and b.root_gen == rt._generation and b.manager == rt._manager and eligible(entry)
            and crew_deck_leaf_current(entry, radial, panel, name, leaf) then
            local record = nv and nv:_begin_native_color(b.owner, b.lease_gen, leaf)
            if record then
                return debt_color_done(rt, b, nv, record, name, pcall(leaf.set_color, leaf, ...))
            end
            if (read(leaf, "alpha") or 0) ~= 0 then b.conflict = true end
            rt:_release_delayed_replacement(false)
        end
        return leaf:set_color(...)
    end
    return setmetatable({set_color = color}, {__index = function(_, k)
        local fn = leaf[k]
        if type(fn) == "function" then return function(_, ...) return fn(leaf, ...) end end
        return fn
    end})
end

local function end_local_debt(rt, entry, current, proxy, gen, first, ok, ...)
    if proxy and entry._radial_health_panel == proxy then entry._radial_health_panel = current end
    local b = rt._delayed_binding
    local valid = ok and gen ~= false and entry._radial_health_panel == current and eligible(entry)
        and (not gen or (b and b.leased and b.lease_gen == gen and not b.release_pending))
        and H.player._render_verified == true and H.player:verify_perk("vitals")
    if valid and gen then
        -- Re-read both records after the last setter. A held pair needs no
        -- acquisition, but does need the same live chain/source predicates.
        local chain = rt:_delayed_native_chain(rt._manager)
        local nv = H.native_visibility
        -- PlayerDamage removes the final chunk *before* damage_simple
        -- publishes HP. Only this nested rewrite of the last known amount
        -- can bridge to the following zero publication. Never acquire at 0.
        local source = type(current) == "table" and rawget(current, BASE_SOURCE)
        local finishing = source and source.entry == entry and source.radial == b.radial
            and source.data == entry[source.field] and b.amount == entry._delayed_damage
        valid = chain and chain.entry == entry and chain.entry_panel == b.entry_panel
            and chain.player == b.player and chain.radial == b.radial and chain.delayed == b.delayed
            and chain.armor_leaf == b.armor_leaf and chain.health_leaf == b.health_leaf
            and rt:_delayed_source_state(rt._manager, chain, finishing) ~= nil
            and nv and nv:_begin_native_color(b.owner, gen, b.armor_leaf)
            and nv:_begin_native_color(b.owner, gen, b.health_leaf)
        if valid then b.amount = H.player._delayed_source_receipt.delayed_amount end
    elseif valid and first then
        -- No lease existed when this native call began. Reject a third
        -- alpha before acquisition can mistake it for a restore value.
        local a, h = read(first.armor_leaf, "alpha"), read(first.health_leaf, "alpha")
        if (a ~= first.a and a ~= 1) or (h ~= first.h and h ~= 1) then
            valid = false
            if not b then
                b = rt:_new_delayed_binding(rt._manager, first)
                rt._delayed_binding = b
            end
            b.conflict = true
        end
    end
    if valid and not gen then
        rt:_sync_delayed_replacement(rt._manager)
        b = rt._delayed_binding
        valid = b and b.leased and not b.release_pending
    end
    if not valid then
        rt:_release_delayed_replacement(false)
        if (entry._delayed_damage or 0) ~= 0 then
            rt:_apply_native_priority(nil)
            rt:_coordinate_h5_native_duplicates()
        end
    end
    if not ok then error((...), 0) end
    return ...
end

local function local_debt_call(native, entry, current, proxies, ...)
    local rt = runtime()
    local b = rt and rt._delayed_binding
    if not eligible(entry) or (not (b and b.leased) and (entry._delayed_damage or 0) == 0) then
        return native(entry, ...)
    end
    local radial = crew_deck_real_radial(entry)
    local outer = type(current) == "table" and rawget(current, BASE_SOURCE)
    if not radial or (current ~= radial and not (outer and outer.entry == entry and outer.radial == radial))
        or (b and (b.release_pending or b.conflict or b.radial ~= radial or b.entry ~= entry))
        or not rt:_local_vitals_for_write(entry, true) then
        rt:_release_delayed_replacement(false)
        return end_local_debt(rt, entry, current, nil, false, nil, pcall(native, entry, ...))
    end
    local proxy, first
    local gen = b and b.leased and b.lease_gen or nil
    if gen then
        local cached = proxies[entry]
        if not cached or cached.radial ~= radial then
            -- The nested writer only reads the two base colours. Reuse the
            -- same proxy as the direct publication, never the outer closure.
            cached = {radial = radial, proxy = delayed_proxy(entry, radial, radial, local_debt_leaf)}
            proxies[entry] = cached
        end
        proxy = cached.proxy
        entry._radial_health_panel = proxy
    else
        first = rt:_delayed_native_chain(rt._manager)
        if first and first.entry == entry and first.radial == radial then
            first.a, first.h = read(first.armor_leaf, "alpha"), read(first.health_leaf, "alpha")
        end
        if not first or not finite(first.a) or not finite(first.h) then gen = false end
    end
    return end_local_debt(rt, entry, current, proxy, gen, first, pcall(native, entry, ...))
end

local function crew_deck_restore_delayed(entry, radial, current, proxy, ok, ...)
    if entry._radial_health_panel == proxy then entry._radial_health_panel = current end
    crew_deck_after_batch(entry, radial)
    if not ok then error((...), 0) end
    return ...
end

local function install_crew_delayed(class, installed)
    local native = class.update_delayed_damage
    if type(native) ~= "function" or installed.crew_delayed then return end
    -- One proxy per entry while it wraps the same real panel: the native calls
    -- this on every resume of the health tween, with the panel field restored.
    local proxies = setmetatable({}, {__mode = "k"})
    local function wrapped(entry, ...)
        local current = type(entry) == "table" and entry._radial_health_panel or nil
        if current and entry._main_player and HUDManager and entry._id == HUDManager.PLAYER_PANEL then
            return local_debt_call(native, entry, current, proxies, ...)
        end
        local radial = current ~= nil and crew_deck_candidate(entry)
            and crew_deck_real_radial(entry) or nil
        if not radial then return native(entry, ...) end
        local cached = proxies[entry]
        if not cached or cached.radial ~= radial or cached.inner ~= current then
            cached = {radial = radial, inner = current,
                proxy = delayed_proxy(entry, radial, current, crew_deck_leaf_proxy)}
            -- Only the steady state is worth keeping; a nested colour proxy
            -- lives for one native call.
            if current == radial then proxies[entry] = cached end
        end
        local proxy = cached.proxy
        entry._radial_health_panel = proxy
        return crew_deck_restore_delayed(entry, radial, current, proxy, pcall(native, entry, ...))
    end
    installed.crew_delayed = wrapped
    class.update_delayed_damage = wrapped
end

local function install_crew_deck(class)
    local installed = S._installed and S._installed[class]
    if not installed then return end
    install_crew_damage(class, installed)
    install_crew_delayed(class, installed)
    -- UnitNetworkHandler publishes directly to this entry. At zero the
    -- animation stops writing colour before it clears its last positive arc.
    if not installed.crew_absorb_end and type(class.set_absorb_active) == "function"
        and Hooks and type(Hooks.PostHook) == "function" then
        Hooks:PostHook(class, "set_absorb_active", "KyoHUD_CrewAbsorbEnd", function(entry, amount)
            if amount ~= 0 or entry._absorb_active_amount ~= 0 or entry._main_player then return end
            local rt = runtime()
            local binding = rt and rt._crew_perkdeck and rt._crew_perkdeck[entry._id]
            if not binding or not binding.leased or not binding.data.absorption
                or binding.entry_panel ~= entry._panel or binding.manager ~= rt._manager then return end
            local pos, token = crew_color_position(rt, entry)
            if pos and token and pos == binding.position and token == binding.occupant_token then
                rt:_sync_crew_perkdeck(rt._manager)
            end
        end)
        installed.crew_absorb_end = true
    end
end

install_crew_deck(HUDTeammate)
