-- hudlist.lua — autonomous KyoHUD buff-state provider

if not kyohud then kyohud = Kyosh1roHUD or {} end
Kyosh1roHUD = kyohud

local KH = kyohud
if not KH.hudlist_catalog then
    dofile(ModPath .. "lua/hudlist_catalog.lua")
end
local Catalog = assert(KH.hudlist_catalog, "KyoHUD HUDList catalog is missing")
local Provider = KH.hudlist or {}
KH.hudlist = Provider

Provider._buffs = Provider._buffs or {}
Provider._listeners = Provider._listeners or {}
Provider._arrival_order = Provider._arrival_order or {}
Provider._team_sources = Provider._team_sources or {}
Provider._sources = Provider._sources or {}
Provider._composite_sources = Provider._composite_sources or {}
Provider._next_stack_id = Provider._next_stack_id or 0
Provider._smoke_order = Provider._smoke_order or {}

local function finite_number(value)
    value = tonumber(value)
    if not value or value ~= value or value == math.huge or value == -math.huge then
        return nil
    end
    return value
end

local function read_game_time() return TimerManager:game():time() end
local function read_app_time() return Application:time() end

local function application_time()
    local ok, value = pcall(read_app_time)
    return ok and finite_number(value) or nil
end

local function game_time()
    local ok, value = pcall(read_game_time)
    return ok and finite_number(value) or nil
end

local function read_player_time() return managers.player:player_timer():time() end
local function player_time()
    local ok, value = pcall(read_player_time)
    return ok and finite_number(value) or nil
end
KH.BuffPlayerTime = player_time

local function event_time(data, clock)
    local t = finite_number(data.t)
    if clock == "player" then return t or player_time(), "player" end
    if clock == "application" then return t or application_time(), "application" end
    t = t or game_time()
    if t or clock or data.expire_t then return t, "game" end
    -- A legacy relative duration can start on either clock, but its expiry
    -- must then stay on that clock. Never rebase an absolute native deadline.
    return application_time(), "application"
end

function Provider:get_buffs()
    return self._buffs
end

local function copy_table(source)
    if type(source) ~= "table" then return source end
    local result = {}
    for key, value in pairs(source) do
        if key == "stacks" and type(value) == "table" then
            result[key] = {}
            for index, stack in ipairs(value) do result[key][index] = copy_table(stack) end
        elseif key ~= "team_sources" then
            result[key] = value
        end
    end
    return result
end

function Provider:get_buff(id)
    return copy_table(self._buffs[id])
end

function Provider:get_arrival_order()
    return self._arrival_order
end

function Provider:resolve_mapping(category, upgrade, level)
    return Catalog:resolve(category, upgrade, level)
end

function Provider:resolve_mapping_info(category, upgrade, level)
    return Catalog:resolve_info(category, upgrade, level)
end

function Provider:resolve_team_mapping(category, upgrade, level)
    return Catalog:resolve_team(category, upgrade, level)
end

function Provider:resolve_team_mapping_info(category, upgrade, level)
    return Catalog:resolve_team_info(category, upgrade, level)
end

function Provider:register_listener(id, source, event, callback)
    if type(event) == "function" and callback == nil then
        callback = event
        event = nil
    end
    if type(id) ~= "string" or type(callback) ~= "function" then return false end
    self._listeners[id .. ":" .. tostring(source) .. ":" .. tostring(event)] = {
        source = source,
        event = event,
        callback = callback,
    }
    return true
end

-- A listener can issue a newer publication before the next listener runs.
-- Track the specific field: e.g. a nested value update must not cancel the
-- activation that registers the same buff with the bridge.
local revision_key = {
    activate = "_activation_revision", set_stack_count = "_count_revision",
    set_value = "_value_revision", set_duration = "_duration_revision", set_progress = "_progress_revision",
}

function Provider:_notify(source, event, id, data)
    local key = revision_key[event]
    local revision
    if key then
        revision = (data[key] or 0) + 1
        data[key] = revision
    end
    for _, listener in pairs(self._listeners) do
        if listener.source == source and (not listener.event or listener.event == event) then
            listener.callback(event, id, data)
            if event == "deactivate" then
                if self._buffs[id] then break end
            elseif self._buffs[id] ~= data or (key and revision ~= data[key]) then
                break
            end
        end
    end
end

function Provider:get_player_actions()
    return {}
end

function Provider:reset()
    self._maniac_retry, self._maniac_session = nil, nil
    self._grinder_owner, self._armor_break_owner = nil, nil
    self._uppers_owner = nil
    self._passive_owner, self._passive_ratio = nil, nil
    self._passive_retry = nil
    self._buffs = {}
    self._arrival_order = {}
    self._team_sources = {}
    self._sources = {}
    self._composite_sources = {}
    self._next_stack_id = 0
    self._next_position_buff_check_t = 0
    self._active_grenade_cooldown_id = nil
    self._sicario_manager, self._smoke_winner = nil, nil
    self._smoke_order = {}
    if KH._sixth_sense_cache then
        for k in pairs(KH._sixth_sense_cache) do KH._sixth_sense_cache[k] = nil end
    end
end

function Provider:get_composite_source_count(id)
    local count = 0
    for _ in pairs(self._composite_sources[id] or {}) do count = count + 1 end
    return count
end

function Provider:_recalculate_composite(id)
    local sources = self._composite_sources[id]
    if not sources or not next(sources) then
        self._composite_sources[id] = nil
        self:_deactivate("buff", id, { reason = "last_composite_source_removed" })
        return
    end

    local definition = Catalog.definitions[id]
    local operation = definition and definition.composite_operation
    local value = operation == "multiply" and 1 or nil
    for _, contribution in pairs(sources) do
        if operation == "multiply" then
            value = value * contribution.value
        elseif operation == "replace" then
            value = contribution.value
        end
    end

    local entry = self._buffs[id]
    if not entry then
        entry = { id = id, source = "buff", active = true }
        self._buffs[id] = entry
        self._arrival_order[#self._arrival_order + 1] = id
    end
    entry.value = value
    entry.value_kind = definition.value_kind
    entry.source_count = self:get_composite_source_count(id)
    self:_notify("buff", "activate", id, entry)
end

function Provider:set_composite_contribution(id, source_id, operation, value)
    local definition = type(id) == "string" and Catalog.definitions[id]
    value = finite_number(value)
    if not definition or definition.state ~= "composite"
            or definition.composite_operation ~= operation
            or type(source_id) ~= "string" or source_id == ""
            or value == nil then
        return false
    end
    local sources = self._composite_sources[id] or {}
    self._composite_sources[id] = sources
    sources[source_id] = { value = value }
    self:_recalculate_composite(id)
    return true
end

function Provider:remove_composite_contribution(id, source_id)
    local sources = type(id) == "string" and self._composite_sources[id]
    if not sources or type(source_id) ~= "string" or not sources[source_id] then
        return false
    end
    sources[source_id] = nil
    self:_recalculate_composite(id)
    return true
end

function Provider:get_source_count(id)
    local count = 0
    for _ in pairs(self._sources[id] or {}) do count = count + 1 end
    return count
end

function Provider:_recalculate_sources(id)
    local sources = self._sources[id]
    if not sources or not next(sources) then
        self._sources[id] = nil
        self:_deactivate("buff", id, { reason = "last_source_removed" })
        return
    end

    local count, expire_t, start_t, value = 0, nil, nil, nil
    local has_jamming, has_feedback = false, false
    for _, source in pairs(sources) do
        count = count + 1
        if not expire_t or source.expire_t > expire_t
                or (source.expire_t == expire_t and source.t < start_t) then
            expire_t, start_t = source.expire_t, source.t
        end
        value = not value and source.value
            or source.value and math.max(value, source.value) or value
        has_jamming = has_jamming or source.mode == "jamming"
        has_feedback = has_feedback or source.mode == "feedback"
    end
    local entry = self._buffs[id]
    if not entry then
        entry = { id = id, source = "buff", active = true }
        self._buffs[id] = entry
        self._arrival_order[#self._arrival_order + 1] = id
    end
    entry.source_count = count
    entry.clock = "game" -- pocket ECM uses TimerManager:game()
    entry.t, entry.expire_t = start_t, expire_t
    entry.duration = expire_t - start_t
    entry.value = value
    entry.mode = has_jamming and has_feedback and "mixed"
        or has_jamming and "jamming" or has_feedback and "feedback" or nil
    self:_notify("buff", "activate", id, entry)
end

function Provider:set_source(id, key, data)
    if type(id) ~= "string" or type(key) ~= "string" or type(data) ~= "table" then
        return false
    end
    if not Catalog.definitions[id] then return false end
    local expire_t = finite_number(data.expire_t)
    local t = expire_t and game_time()
    if not t or expire_t <= t then return false end
    local sources = self._sources[id] or {}
    self._sources[id] = sources
    local previous = sources[key]
    local value = finite_number(data.value)
    local mode = (data.mode == "jamming" or data.mode == "feedback") and data.mode or nil
    if previous and previous.expire_t == expire_t then
        if self._buffs[id] and previous.value == value and previous.mode == mode then return true end
        t = previous.t
    end
    sources[key] = { t = t, expire_t = expire_t, value = value, mode = mode }
    self:_recalculate_sources(id)
    return true
end

function Provider:remove_source(id, key)
    local sources = type(id) == "string" and self._sources[id]
    if not sources or type(key) ~= "string" or not sources[key] then return false end
    sources[key] = nil
    self:_recalculate_sources(id)
    return true
end

function Provider:get_team_source_count(id)
    id = Catalog:resolve_alias(id)
    local count = 0
    for _ in pairs(self._team_sources[id] or {}) do
        count = count + 1
    end
    return count
end

local function team_source_key(peer, category, upgrade)
    return tostring(peer) .. ":" .. category .. ":" .. upgrade
end

function Provider:add_timed_stack(id, data)
    if type(id) ~= "string" or id == "" or type(data) ~= "table" then return false end
    local definition = Catalog.definitions[id]
    if not definition or definition.state ~= "timed_stack" then return false end
    local t, clock = event_time(data, data.clock)
    if not t then return false end
    local expire_t = finite_number(data.expire_t)
    local duration = finite_number(data.duration)
    if not expire_t then
        if not duration or duration < 0 then return false end
        expire_t = t + duration
    end
    if expire_t <= t then return false end
    local entry = self._buffs[id]
    local created = entry == nil
    if not entry then
        entry = { id = id, source = "buff", active = true, stacks = {}, clock = clock }
        self._buffs[id] = entry
        self._arrival_order[#self._arrival_order + 1] = id
    elseif not entry.stacks or entry.clock ~= clock then
        return false -- deadlines from different clocks cannot be sorted together
    end
    self._next_stack_id = self._next_stack_id + 1
    -- Appending is the usual case. Shift only later deadlines, preserving
    -- insertion order for equal timestamps without re-sorting the whole list.
    local stacks = entry.stacks
    local index = #stacks + 1
    while index > 1 and stacks[index - 1].expire_t > expire_t do
        stacks[index] = stacks[index - 1]
        index = index - 1
    end
    stacks[index] = {
        stack_id = self._next_stack_id, t = t, expire_t = expire_t,
        producer = type(data.producer) == "string" and data.producer or nil,
    }
    entry.stack_count, entry.t = #stacks, stacks[1].t
    local last = stacks[#stacks]
    entry.expire_t, entry.duration = last.expire_t, last.expire_t - last.t
    if created then
        self:_notify("buff", "activate", id, entry)
        if self._buffs[id] ~= entry or entry._count_revision then return true end
    end
    self:_notify("buff", "set_stack_count", id, entry)
    return true
end

function Provider:_recalculate_team(id)
    local sources = self._team_sources[id]
    if not sources or not next(sources) then
        self._team_sources[id] = nil
        self:_deactivate("buff", id, { reason = "last_team_contributor_removed" })
        return
    end
    local best_level, best_value, count = nil, nil, 0
    for _, contribution in pairs(sources) do
        count = count + 1
        if not best_level or contribution.level > best_level then
            best_level, best_value = contribution.level, contribution.value
        elseif contribution.level == best_level and contribution.value ~= nil
                and (best_value == nil or contribution.value > best_value) then
            best_value = contribution.value
        end
    end
    local entry = self._buffs[id]
    if not entry then
        entry = { id = id, source = "buff", active = true }
        self._buffs[id] = entry
        self._arrival_order[#self._arrival_order + 1] = id
    end
    entry.team_level = best_level
    entry.value = best_value
    entry.contributor_count = count
    entry.stack_count = nil
    self:_notify("buff", "activate", id, entry)
end

function Provider:activate_team_source(peer, category, upgrade, level, value, defer)
    if type(category) ~= "string" or type(upgrade) ~= "string" then return false end
    peer = finite_number(peer)
    level = finite_number(level)
    if not peer or peer < 0 or peer % 1 ~= 0 or not level or level % 1 ~= 0 then
        return false
    end
    local id = Catalog:resolve_team_public(category, upgrade, level)
    if not id then return false end

    local sources = self._team_sources[id] or {}
    self._team_sources[id] = sources
    local key = team_source_key(peer, category, upgrade)
    local prior = sources[key]
    value = finite_number(value)
    if prior and prior.level == level and prior.value == value and self._buffs[id] then return true end
    sources[key] = {peer = peer, level = level, value = value}
    if not defer then self:_recalculate_team(id) end
    return true
end

function Provider:deactivate_team_source(peer, category, upgrade, level)
    peer = finite_number(peer)
    level = finite_number(level)
    local id = peer and level and Catalog:resolve_team_public(category, upgrade, level)
    local sources = id and self._team_sources[id]
    if not sources then return false end

    sources[team_source_key(peer, category, upgrade)] = nil
    self:_recalculate_team(id)
    return true
end

function Provider:remove_team_sources_for_peer(peer)
    peer = finite_number(peer)
    if not peer or peer < 0 or peer % 1 ~= 0 then return 0 end
    local removed, affected = 0, {}
    for id, sources in pairs(self._team_sources) do
        for key, contribution in pairs(sources) do
            if contribution.peer == peer then
                sources[key] = nil
                removed = removed + 1
                affected[id] = true
            end
        end
    end
    for id in pairs(affected) do self:_recalculate_team(id) end
    return removed
end

function Provider:_deactivate(source, id, data)
    if not self._buffs[id] then return false end
    self._buffs[id] = nil
    if id == "grinder" then self._grinder_owner = nil end
    if id == "uppers_debuff" then self._uppers_owner = nil end
    for index, active_id in ipairs(self._arrival_order) do
        if active_id == id then
            table.remove(self._arrival_order, index)
            break
        end
    end
    self:_notify(source, "deactivate", id, data or {})
    return true
end

local function sampled_time(clock, t, app_t, player_t)
    if clock == "application" then return app_t end
    if clock == "player" then return player_t end
    return t
end

local function local_damage(manager)
    local player = manager:player_unit()
    return alive(player) and player:character_damage()
end

-- The upgrade's Application deadline is the cooldown. PlayerDamage writes
-- the actual protection timer after the upgrade callback, and ticks it by dt.
-- Observe it only during this window, without creating a second countdown.
local function update_armor_protection(provider, damage)
    local ok, current = pcall(local_damage, managers and managers.player)
    local remaining = ok and current == damage and finite_number(damage._can_take_dmg_timer)
    if not remaining or remaining <= 0 then
        provider._armor_break_owner = nil
        provider:_deactivate("buff", "armor_break_invulnerable")
    elseif not provider._buffs.armor_break_invulnerable then
        provider:event("buff", "activate", "armor_break_invulnerable")
    end
end

function Provider:update(t, app_t, player_t)
    if self._passive_retry then self:restore_player_passives(self._passive_retry) end
    if self._maniac_retry then self:_retry_maniac() end
    if self._armor_break_owner then update_armor_protection(self, self._armor_break_owner) end
    -- Explicit single-time calls simulate all clocks. Live HUD updates supply
    -- no overrides: nil means not sampled yet, false means unavailable this tick.
    if t ~= nil then t = finite_number(t) or false end
    if app_t ~= nil then app_t = finite_number(app_t) or false else app_t = t end
    if player_t ~= nil then player_t = finite_number(player_t) or false else player_t = t end
    local source_changes
    for id, sources in pairs(self._sources) do
        if t == nil then t = game_time() or false end
        for key, source in pairs(sources) do
            if t and source.expire_t <= t then
                sources[key] = nil
                source_changes = source_changes or {}
                source_changes[id] = sources
            end
        end
    end
    if source_changes then
        for id, previous in pairs(source_changes) do
            if self._sources[id] == previous then self:_recalculate_sources(id) end
        end
    end
    local expired, changed_stacks
    for _, entry in pairs(self._buffs) do
        local entry_t
        if entry.expire_t or entry.stacks then
            if entry.clock == "application" then
                if app_t == nil then app_t = application_time() or false end
                entry_t = app_t
            elseif entry.clock == "player" then
                if player_t == nil then player_t = player_time() or false end
                entry_t = player_t
            else
                if t == nil then t = game_time() or false end
                entry_t = t
            end
        end
        local stacks = entry.stacks
        -- Stacks are in deadline order. Stable ticks need only the first one.
        if stacks and entry_t and stacks[1] and stacks[1].expire_t <= entry_t then
            local write = 1
            for read = 2, #stacks do
                if stacks[read].expire_t > entry_t then
                    stacks[write] = stacks[read]
                    write = write + 1
                end
            end
            for index = #stacks, write, -1 do stacks[index] = nil end
            entry.stack_count = #stacks
            if stacks[1] then
                entry.t = stacks[1].t
                changed_stacks = changed_stacks or {}
                changed_stacks[entry] = entry._count_revision or 0
            else
                expired = expired or {}
                expired[#expired + 1] = entry
            end
        elseif not stacks and entry_t and entry.expire_t and entry.expire_t <= entry_t then
            expired = expired or {}
            expired[#expired + 1] = entry
        end
    end
    -- Publish only once every stack is current and the registry can be mutated.
    if changed_stacks then
        for entry, revision in pairs(changed_stacks) do
            if self._buffs[entry.id] == entry and (entry._count_revision or 0) == revision then
                self:_notify("buff", "set_stack_count", entry.id, entry)
            end
        end
    end
    if not expired then return end
    -- An earlier expiry callback may replace an entry, renew it in place or refill its stacks.
    for _, entry in ipairs(expired) do
        local id = entry.id
        if self._buffs[id] == entry then
            local entry_t = sampled_time(entry.clock, t, app_t, player_t)
            if entry_t and ((entry.stacks and #entry.stacks == 0)
                    or (not entry.stacks and entry.expire_t and entry.expire_t <= entry_t)) then
                self:_deactivate("buff", id, { reason = "expired", t = entry_t, clock = entry.clock })
            end
        end
    end
end

function Provider:event(source, event, id, data)
    if source ~= "buff" or type(id) ~= "string" or id == "" then return end

    data = type(data) == "table" and data or {}
    if data.value ~= nil and finite_number(data.value) == nil then return end
    local entry = self._buffs[id]
    if event == "deactivate" then
        self:_deactivate(source, id, data)
        return
    end
    if event ~= "activate" and not entry then return end

    local field
    if event == "set_value" then field = "value"
    elseif event == "set_progress" then field = "progress"
    elseif event == "set_stack_count" and not entry.stacks then field = "stack_count" end
    if field then
        local value = finite_number(data[field])
        if entry[field] == value then return end
        entry[field] = value
        self:_notify(source, event, id, entry)
        return
    end

    if event ~= "activate" and event ~= "set_duration" then return end

    if event == "set_duration" and entry.stacks then return end

    local duration, expire_t, t, clock
    if not entry or not entry.stacks then
        local requested_clock = data.clock or (event == "set_duration" and entry.clock or nil)
        duration = finite_number(data.duration)
        expire_t = finite_number(data.expire_t)
        if expire_t or duration then
            t, clock = event_time(data, requested_clock)
            if not t then return end
            expire_t = expire_t or t + duration
            duration = duration or math.max(0, expire_t - t)
        else
            -- Removing a deadline, or publishing a passive value, needs no clock.
            t, clock = finite_number(data.t), requested_clock or "game"
        end
    end

    if event == "set_duration" and entry.clock == clock
            and entry.expire_t == expire_t and entry.duration == duration and entry.t == t then return end
    if not entry then
        entry = { id = id, source = source }
        self._buffs[id] = entry
        self._arrival_order[#self._arrival_order + 1] = id
    end
    entry.active = true
    if not entry.stacks then
        entry.clock = clock
        entry.t = t
        entry.duration = duration
        entry.expire_t = expire_t
    end
    if event == "activate" then
        entry.value = finite_number(data.value)
        entry.category = data.category
        entry.upgrade = data.upgrade
        entry.level = data.level
        entry.progress = finite_number(data.progress)
        if not entry.stacks then
            entry.stack_count = finite_number(data.stack_count)
        end
        entry.best_peer = finite_number(data.best_peer)
        entry.provenance = data.provenance
        entry.source_count = finite_number(data.source_count)
        entry.interval = finite_number(data.interval)
        entry.value_kind = data.value_kind
    end
    self:_notify(source, event, id, entry)
end

local function mapped_temporary_id(category, upgrade, level)
    return Catalog:resolve(category, upgrade, level)
end

local function emit_temporary_upgrade(manager, category, upgrade, level)
    level = finite_number(level)
    if not level or level % 1 ~= 0 then return end
    local id = mapped_temporary_id(category, upgrade, level)
    if not id then return end

    local category_state = manager._temporary_upgrades and manager._temporary_upgrades[category]
    local state = category_state and category_state[upgrade]
    local expire_t = state and finite_number(state.expire_time)
    local t = expire_t and application_time()
    if not t or expire_t <= t then return end

    local ok, value = pcall(function()
        return manager:temporary_upgrade_value(category, upgrade, 0)
    end)
    Provider:event("buff", "activate", id, {
        clock = "application",
        t = t,
        expire_t = expire_t,
        value = ok and finite_number(value) or nil,
        category = category,
        upgrade = upgrade,
        level = level,
    })

    if id == "armor_break_invulnerable_debuff" and managers and manager == managers.player then
        local found, damage = pcall(local_damage, manager)
        if found and damage then Provider._armor_break_owner = damage end
    end
end

local function temporary_property_id(manager, property)
    local player = managers and managers.player
    if player and player._temporary_properties and player._temporary_properties ~= manager then return end
    return Catalog:resolve("property", property, 1)
end

local function emit_temporary_property(manager, property)
    local id = temporary_property_id(manager, property)
    if not id then return end

    local state = manager._properties and manager._properties[property]
    local value = state and finite_number(state[1])
    local expire_t = state and finite_number(state[2])
    local entry = Provider._buffs[id]
    if entry and entry.upgrade == property and entry.category == "property"
            and entry.clock == "application" and expire_t and entry.expire_t == expire_t then
        if entry.value ~= value then Provider:event("buff", "set_value", id, { value = value }) end
        return
    end
    local t = expire_t and application_time()
    if not t or expire_t <= t then return end

    Provider:event("buff", "activate", id, {
        clock = "application",
        t = t,
        expire_t = expire_t,
        value = value,
        category = "property",
        upgrade = property,
        level = 1,
    })
end

local function emit_cooldown_upgrade(manager, category, upgrade)
    local ok, level = pcall(function()
        return manager:upgrade_level(category, upgrade, 1)
    end)
    level = ok and finite_number(level) or 1
    if not level or level % 1 ~= 0 then return end
    local id = Catalog:resolve("cooldown", upgrade, level)
    if not id then return end

    local categories = manager._global and manager._global.cooldown_upgrades
    local category_state = categories and categories[category]
    local state = category_state and category_state[upgrade]
    local expire_t = state and finite_number(state.cooldown_time)
    local t = expire_t and application_time()
    if not t or expire_t <= t then return end

    Provider:event("buff", "activate", id, {
        clock = "application",
        t = t,
        expire_t = expire_t,
        category = category,
        upgrade = upgrade,
        level = level,
    })
end

local function emit_player_property(manager, property)
    local id = Catalog:resolve("property", property, 1)
    if not id then return end

    local properties = manager._properties and manager._properties._properties
    local value = properties and finite_number(properties[property])
    if value == nil then return end

    Provider:event("buff", "activate", id, {
        value = value,
        category = "property",
        upgrade = property,
        level = 1,
    })
end

-- The team level selects an upgrade value, not the deck tier used by
-- the presentation. team_upgrade_value can return another peer's bonus.
local function team_rank(category, upgrade)
    local group = Catalog.mappings.team[category]
    local mapping = group and group[upgrade]
    if mapping then return mapping.level end
end

local function publish_team(manager, peer, category, upgrade, level, defer)
    local rank = team_rank(category, upgrade)
    if not rank then return end
    local values = tweak_data and tweak_data.upgrades and tweak_data.upgrades.values
    local group = values and values.team and values.team[category]
    local levels = group and group[upgrade]
    local value
    if type(levels) == "table" then
        value = levels[level]
        if value == nil then return end
    elseif level == 1 then
        -- During initialization the common first level can precede tweak data.
        local ok, current = pcall(function() return manager:team_upgrade_value(category, upgrade, 0) end)
        if ok then value = current end
    else
        return
    end
    Provider:activate_team_source(peer, category, upgrade, rank, value, defer == true)
end

local function direct_id(id)
    local literals = Catalog.direct_ids and Catalog.direct_ids.literals
    return type(id) == "string" and literals and literals[id] and id or nil
end

local function update_partner_in_crime(manager)
    local count = finite_number(manager._local_player_minions) or 0
    local function update(id, upgrade)
        if not direct_id(id) then return end
        local ok, owned = pcall(function()
            return manager:has_category_upgrade("player", upgrade)
        end)
        local event = count > 0 and ok and owned and "activate" or "deactivate"
        Provider:event("buff", event, id, { stack_count = count })
    end
    update("partner_in_crime", "minion_master_speed_multiplier")
    update("partner_in_crime_aced", "minion_master_health_multiplier")
end

local function update_messiah(manager)
    local id = direct_id("messiah")
    local charges = finite_number(manager._messiah_charges)
    if not id or not charges then return end
    if charges <= 0 then
        Provider:event("buff", "deactivate", id)
        return
    end
    Provider:event("buff", "activate", id)
    Provider:event("buff", "set_stack_count", id, { stack_count = charges })
end

local function maniac_sample(manager, expected)
    local network = managers and managers.network
    local session = network and network:session()
    if expected and session and session ~= expected then return false end
    local me = session and session:local_peer()
    local id = me and finite_number(me:id())
    if not id then return end
    local amount, owner = manager:get_best_cocaine_damage_absorption(id)
    return session, id, finite_number(amount), finite_number(owner)
end

local function update_maniac(manager, retry)
    Provider._maniac_retry = nil
    local ok, session, local_peer_id, absorption, best_peer = pcall(maniac_sample, manager, retry and retry.session)
    if ok and session == false then return end
    if not ok or not absorption or (absorption > 0 and not best_peer) then
        Provider:_deactivate("buff", "maniac")
        local stacks = manager._global and manager._global.synced_cocaine_stacks
        if type(stacks) == "table" and next(stacks) and managers and managers.player == manager then
            retry = retry or {manager = manager, stacks = stacks, session = Provider._maniac_session}
            retry.due = (game_time() or 0) + 0.5
            Provider._maniac_retry = retry
        end
        return
    end
    Provider._maniac_session = session

    if absorption > 0 then
        local max_ok, maximum = pcall(function()
            return manager:get_local_cocaine_damage_absorption_max()
        end)
        maximum = max_ok and finite_number(maximum) or nil
        local progress = maximum and maximum > 0
            and math.max(0, math.min(1, absorption / maximum)) or nil
        local provenance = best_peer == local_peer_id and "local" or "synchronized"
        local current = Provider._buffs.maniac
        if not current or current.value ~= absorption or current.progress ~= progress
                or current.best_peer ~= best_peer or current.provenance ~= provenance then
            Provider:event("buff", "activate", "maniac", {
                value = absorption, progress = progress, best_peer = best_peer, provenance = provenance,
            })
        end
    else
        Provider:event("buff", "deactivate", "maniac")
    end

    local expire_t = finite_number(manager._damage_dealt_to_cops_decay_t)
    local decay = Provider._buffs.maniac_debuff
    if decay and decay.expire_t == expire_t then return end
    local t = expire_t and game_time()
    if t and expire_t > t then
        Provider:event("buff", "activate", "maniac_debuff", { t = t, expire_t = expire_t })
    end
end

-- Setup finalizes PlayerManager before the HUD. Local team upgrades persist
-- across levels; _setup replaces both synchronized registries. Rebuild only
-- from this manager after the heist reset, never from previous notifications.
local function seed_team(manager, peer, categories)
    if type(categories) ~= "table" then return end
    for category, group in pairs(categories) do
        if Catalog.mappings.team[category] and type(group) == "table" then
            for upgrade, level in pairs(group) do
                publish_team(manager, peer, category, upgrade, level, true)
            end
        end
    end
end

function Provider:restore_team_buffs()
    local manager = managers and managers.player
    local state = manager and manager._global
    if type(state) ~= "table" then return end
    seed_team(manager, 0, state.team_upgrades)
    if type(state.synced_team_upgrades) == "table" then
        for peer, categories in pairs(state.synced_team_upgrades) do
            if type(peer) == "number" and peer > 0 then seed_team(manager, peer, categories) end
        end
    end
    -- Several cards and several peers can feed the same badge. Only expose
    -- the final level, not each intermediate choice during initialization.
    for id in pairs(self._team_sources) do self:_recalculate_team(id) end
    local stacks = state.synced_cocaine_stacks
    if type(stacks) == "table" and next(stacks) then update_maniac(manager) end
end

-- Only an interrupted read needs another sample. Do not poll stable stacks
-- or import a previous session's records when the manager is recycled.
function Provider:_retry_maniac()
    local retry = self._maniac_retry
    local manager = managers and managers.player
    if manager ~= retry.manager or not manager._global or manager._global.synced_cocaine_stacks ~= retry.stacks then
        self._maniac_retry = nil
        return
    end
    local now = game_time()
    if now and now >= retry.due then update_maniac(manager, retry) end
end

local function sicario_duration(manager)
    local upgrade = manager:upgrade_value("player", "dodge_shot_gain")
    if type(upgrade) ~= "table" then
        local values = tweak_data and tweak_data.upgrades and tweak_data.upgrades.values
        local dodge = values and values.player and values.player.dodge_shot_gain
        upgrade = dodge and dodge[1]
    end
    return type(upgrade) == "table" and finite_number(upgrade[2]) or nil
end

-- Smoke screens use movement coordinates, unlike FirstAidKitBase. Read the position
-- once for the whole collection, and never query inactive effects.
local function smoke_state(manager, unit, order)
    local screens = manager:smoke_screens()
    if not next(screens) then return 0, 0 end
    unit = unit or manager:player_unit()
    local position = alive(unit) and unit:movement():m_pos()
    if not position then return end

    local personal, count, value, longest = 0, 0, 0, 0
    local winner, duration, changed
    for _, smoke in pairs(screens) do
        local left = smoke:alive() and finite_number(smoke._timer)
        if left and left > 0 then
            local inside, _, data = smoke:is_in_smoke(position)
            if inside then
                count = count + 1
                local mine, bonus = smoke:mine()
                if mine then
                    personal = personal + 1
                else
                    bonus = finite_number(smoke:dodge_bonus())
                    if not bonus then return end
                    value = value + bonus
                end
                -- Equal totals can hide a change in the order of native additions
                -- and multipliers. Track only poll inputs, never the dodge result.
                if order then
                    local step = mine and true or bonus
                    if order[count] ~= step then order[count], changed = step, true end
                    if count == 1 then
                        local chance = data and data.dodge_chance
                        if order.chance ~= chance then order.chance, changed = chance, true end
                    end
                end
                if left > longest then
                    longest, winner = left, smoke
                    duration = data and finite_number(data.duration)
                end
            end
        end
    end
    return personal, count, value, longest, duration, winner, changed
end

local function sicario_multiplier(manager)
    return manager:upgrade_value("player", "sicario_multiplier", 1)
end

local function show_sicario_gain(manager, personal)
    local entry = Provider._buffs.sicario_dodge
    local gain = personal and finite_number(manager._dodge_shot_gain_value)
    if gain and personal > 0 then
        local ok, multiplier = pcall(sicario_multiplier, manager)
        multiplier = ok and finite_number(multiplier)
        gain = multiplier and finite_number(gain * multiplier ^ personal)
    end
    if not gain or gain <= 0 then
        if entry then Provider:event("buff", "deactivate", "sicario_dodge") end
    elseif not entry then
        Provider:event("buff", "activate", "sicario_dodge", { value = gain })
    elseif entry.value ~= gain then
        Provider:event("buff", "set_value", "sicario_dodge", { value = gain })
    end
end

local function update_sicario(manager, gain_value)
    -- skill_dodge_chance calls this getter too. Only writes (including zero) count.
    if not gain_value then return end
    local gain = finite_number(manager._dodge_shot_gain_value)
    if gain == nil then return end
    Provider._sicario_manager = gain > 0 and manager or nil
    if gain <= 0 then
        Provider:event("buff", "deactivate", "sicario_dodge")
        return
    end

    -- An accepted hit can precede the next position poll. Never move its deadline.
    local personal = 0
    if manager.smoke_screens then
        local ok, count = pcall(smoke_state, manager)
        personal = ok and count or nil
    end
    show_sicario_gain(manager, personal)

    local valid, duration = pcall(sicario_duration, manager)
    if valid and duration and duration > 0 then
        Provider:event("buff", "activate", "sicario_dodge_debuff", {
            clock = "game", duration = duration,
        })
    end
end

local function update_copycat_headshot(manager)
    local expire_t = finite_number(manager._on_headshot_dealt_t)
    -- on_headshot_dealt also runs on rejected hits during the same lockout.
    local active = Provider._buffs.copycat_health_shot_debuff
    if active and active.expire_t == expire_t then return end
    local t = expire_t and application_time()
    if not t or expire_t <= t then return end
    local ok, value = pcall(function()
        return manager:upgrade_value("player", "headshot_regen_health_bonus", 0)
    end)
    value = ok and finite_number(value) or nil
    if not value or value <= 0 then return end
    Provider:event("buff", "activate", "copycat_health_shot_debuff", {
        clock = "application", t = t, expire_t = expire_t, value = value,
    })
end

local function equipped_grenade_id()
    local ok, id = pcall(function() return managers.blackmarket:equipped_grenade() end)
    return ok and type(id) == "string" and id or nil
end

local function update_grenade_cooldown(manager)
    local public_id = Catalog:resolve_dynamic("grenade", equipped_grenade_id())
    if Provider._active_grenade_cooldown_id
            and Provider._active_grenade_cooldown_id ~= public_id then
        Provider:event("buff", "deactivate", Provider._active_grenade_cooldown_id)
        Provider._active_grenade_cooldown_id = nil
    end
    if not public_id then return end

    local timer = manager._timers and manager._timers.replenish_grenades
    local expire_t = timer and finite_number(timer.t)
    local t = expire_t and game_time()
    if not t or expire_t <= t then return end
    Provider:event("buff", "activate", public_id, { t = t, expire_t = expire_t })
    Provider._active_grenade_cooldown_id = public_id
end

local function end_grenade_cooldown(manager)
    if Provider._active_grenade_cooldown_id then
        -- _update_timers removes the old timer BEFORE invoking the callback.
        -- A nested replenish_grenades can already have published the next one.
        local timer = manager and manager._timers and manager._timers.replenish_grenades
        local deadline = timer and finite_number(timer.t)
        local active = Provider._buffs[Provider._active_grenade_cooldown_id]
        if deadline and active and active.expire_t == deadline
            and Catalog:resolve_dynamic("grenade", equipped_grenade_id()) == Provider._active_grenade_cooldown_id then
            return
        end
        Provider:event("buff", "deactivate", Provider._active_grenade_cooldown_id)
        Provider._active_grenade_cooldown_id = nil
    end
end

local function update_custom_cooldown(manager, category, upgrade)
    local public_id = Catalog:resolve_dynamic("custom", upgrade)
    if not public_id or type(category) ~= "string" then return end
    local timer = manager._timers and manager._timers[category .. "_" .. upgrade]
    local expire_t = timer and finite_number(timer.t)
    local t = expire_t and game_time()
    if not t or expire_t <= t then return end
    Provider:event("buff", "activate", public_id, { t = t, expire_t = expire_t })
end

local function pocket_ecm_source_key(inventory, mode)
    return tostring(inventory) .. ":" .. mode
end

local function start_pocket_ecm(inventory, expected_mode)
    local data = inventory._jammer_data
    if type(data) ~= "table" or data.effect ~= expected_mode then return end
    Provider:set_source("pocket_ecm_jammer",
        pocket_ecm_source_key(inventory, expected_mode), {
            expire_t = data.t,
            mode = expected_mode,
        })
end

local function stop_pocket_ecm(inventory, expected_mode)
    local data = inventory._jammer_data
    if type(data) ~= "table" or data.effect ~= expected_mode then return end
    Provider:remove_source("pocket_ecm_jammer",
        pocket_ecm_source_key(inventory, expected_mode))
end

local function update_smoke(manager, unit, t)
    local personal, count, value, longest, duration, winner, changed
    if unit then
        local ok
        ok, personal, count, value, longest, duration, winner, changed =
            pcall(smoke_state, manager, unit, Provider._smoke_order)
        if not ok then personal = nil end
    end
    -- Movement may change an existing gain, but cannot create one or restart its timer.
    if Provider._sicario_manager == manager then
        show_sicario_gain(manager, personal)
    elseif Provider._sicario_manager then
        Provider._sicario_manager = nil
        Provider:event("buff", "deactivate", "sicario_dodge")
    end

    local entry = Provider._buffs.smoke_screen_grenade
    if not count or count == 0 then
        local previous = Provider._smoke_winner
        Provider._smoke_winner = nil
        if entry then
            Provider:event("buff", "deactivate", "smoke_screen_grenade")
        elseif previous then
            -- The projected deadline can precede native removal by one tick.
            KH._dodge_refresh_due = true
        end
        return
    end
    local provenance = personal == 0 and "allied" or personal == count and "local" or "mixed"
    local deadline = t + longest
    if deadline <= t then return end
    -- The native countdown subtracts dt; tolerate rounding noise only for the
    -- same live effect. Metadata changes must not restart its perimeter.
    if entry and Provider._smoke_winner == winner and entry.expire_t and entry.expire_t > t
            and math.abs(entry.expire_t - deadline) < 0.0001 then
        if entry.source_count == count and entry.value == value and entry.provenance == provenance then
            if changed then KH._dodge_refresh_due = true end
            return
        end
        deadline, duration = entry.expire_t, entry.duration
    end
    duration = math.max(longest, duration or 0)
    Provider._smoke_winner = winner
    Provider:event("buff", "activate", "smoke_screen_grenade", {
        clock = "game", t = deadline - duration, expire_t = deadline, duration = duration,
        value = value, source_count = count, provenance = provenance,
    })
end

local function position_unit(manager) return manager:player_unit() end
local function nearby_kit(unit) return FirstAidKitBase.GetFirstAidKit(unit:position()) end

local function update_position_buffs(manager, t)
    t = finite_number(t) or game_time()
    if not t then return end
    if t < (Provider._next_position_buff_check_t or 0) then
        -- PlayerManager has just removed the last effect. No position scan or kit poll.
        local last = Provider._smoke_winner
        if last and not last._timer and type(manager._smoke_screen_effects) == "table"
                and not next(manager._smoke_screen_effects) then
            local ok, unit = pcall(position_unit, manager)
            update_smoke(manager, ok and alive(unit) and unit, t)
        end
        return
    end
    Provider._next_position_buff_check_t = t + 0.25

    local unit_ok, unit = pcall(position_unit, manager)
    if not unit_ok or not alive(unit) then
        Provider:event("buff", "deactivate", "uppers")
        update_smoke(manager, nil, t)
        return
    end

    if FirstAidKitBase and FirstAidKitBase.GetFirstAidKit then
        local kit_ok, kit = pcall(nearby_kit, unit)
        Provider:event("buff", kit_ok and kit and "activate" or "deactivate", "uppers")
    else
        Provider:event("buff", "deactivate", "uppers")
    end
    update_smoke(manager, unit, t)
end

local function live_player(manager)
    local unit = manager and manager.player_unit and manager:player_unit()
    return unit and alive(unit) and unit
end

local function bound_damage(unit)
    local damage = unit and unit:character_damage()
    return damage and damage._unit == unit and damage
end

local function current_damage(manager)
    return bound_damage(live_player(manager))
end

local function is_current_damage(damage)
    local ok, current = pcall(current_damage, managers and managers.player)
    return ok and current == damage
end

-- The kit cooldown and healing stacks live on PlayerDamage. The separate
-- Grinder lockout lives on PlayerManager (_next_allowed_doh_t) across spawns.
local function retire_damage_buffs(current)
    if Provider._grinder_owner and Provider._grinder_owner ~= current then
        Provider:_deactivate("buff", "grinder")
    end
    if Provider._uppers_owner and Provider._uppers_owner ~= current then
        Provider:_deactivate("buff", "uppers_debuff")
    end
end

local uppers_snapshots = setmetatable({}, { __mode = "k" })
local function snapshot_uppers(damage)
    uppers_snapshots[damage] = finite_number(damage._uppers_elapsed)
end

local function update_uppers_cooldown(damage)
    local before = uppers_snapshots[damage]
    uppers_snapshots[damage] = nil
    local elapsed = finite_number(damage._uppers_elapsed)
    local duration = finite_number(damage._UPPERS_COOLDOWN)
    if not before or not elapsed or elapsed <= before or not duration or duration <= 0 then return end
    if not is_current_damage(damage) then return end
    Provider._uppers_owner = damage
    Provider:event("buff", "activate", "uppers_debuff", {
        clock = "application", t = elapsed, duration = duration,
    })
end

local biker_snapshots = setmetatable({}, { __mode = "k" })
local function snapshot_biker(manager)
    local t = application_time()
    if not t then biker_snapshots[manager] = nil; return end
    local counts = {}
    for _, deadline in ipairs(manager._wild_kill_triggers or {}) do
        deadline = finite_number(deadline)
        if deadline and deadline > t then counts[deadline] = (counts[deadline] or 0) + 1 end
    end
    biker_snapshots[manager] = { t = t, counts = counts }
end

local function emit_new_biker_stacks(manager)
    local snapshot = biker_snapshots[manager]
    if not snapshot then return end
    biker_snapshots[manager] = nil
    for _, deadline in ipairs(manager._wild_kill_triggers or {}) do
        deadline = finite_number(deadline)
        if deadline and deadline > snapshot.t then
            local old_count = snapshot.counts[deadline] or 0
            if old_count > 0 then
                snapshot.counts[deadline] = old_count - 1
            else
                Provider:add_timed_stack("biker", { clock = "application", t = snapshot.t, expire_t = deadline,
                    producer = "chk_wild_kill_counter" })
            end
        end
    end
end

local function purge_grinder(damage)
    if Provider._grinder_owner ~= damage then return end
    local stacks = damage._damage_to_hot_stack
    if not stacks or not stacks[1] then
        Provider._grinder_owner = nil
        Provider:_deactivate("buff", "grinder")
    end
end

local grinder_snapshots = setmetatable({}, { __mode = "k" })
local function snapshot_grinder(damage)
    local entries = {}
    for _, stack in ipairs(damage._damage_to_hot_stack or {}) do entries[stack] = true end
    grinder_snapshots[damage] = entries
end

local function emit_new_grinder_stacks(damage)
    local stacks = damage._damage_to_hot_stack or {}
    local old_entries = grinder_snapshots[damage] or {}
    grinder_snapshots[damage] = nil
    if not is_current_damage(damage) then return end
    local added = false
    local tick_time = finite_number(damage._doh_data and damage._doh_data.tick_time) or 1
    for _, native in ipairs(stacks) do
        if not old_entries[native] then
        local next_tick = finite_number(native and native.next_tick)
        local ticks_left = finite_number(native and native.ticks_left)
        if next_tick and ticks_left and ticks_left > 0 then
            if Provider._grinder_owner ~= damage then
                Provider:_deactivate("buff", "grinder")
                Provider._grinder_owner = damage
            end
            Provider:add_timed_stack("grinder", { clock = "game",
                expire_t = next_tick + (ticks_left - 1) * tick_time,
                producer = "add_damage_to_hot" })
            added = true
        end
        end
    end
    if not added then return end
    local data = tweak_data and tweak_data.upgrades and tweak_data.upgrades.damage_to_hot_data
    local cooldown = finite_number(data and data.stacking_cooldown)
    if cooldown and cooldown >= 0 then
        Provider:event("buff", "activate", "grinder_debuff", {
            clock = "application", duration = cooldown,
        })
    end
end

local PASSIVE_REGEN_INTERVAL = 5

local function set_passive_value(id, value, data)
    value = finite_number(value)
    if not value or value <= 0 then
        Provider:event("buff", "deactivate", id)
        return
    end
    data = data or {}
    local expire_t = finite_number(data.expire_t)
    local current = Provider._buffs[id]
    local same_expiry = current and ((current.expire_t == nil and expire_t == nil)
        or (current.expire_t and expire_t
            and math.abs(current.expire_t - expire_t) <= 0.001))
    if current and current.value == value and same_expiry
            and current.interval == data.interval then
        return
    end
    data.value = value
    data.value_kind = Catalog.definitions[id].value_kind
    Provider:event("buff", "activate", id, data)
end

local function player_upgrade(manager, upgrade, default)
    local owned_ok, owned = pcall(function()
        return manager:has_category_upgrade("player", upgrade)
    end)
    if not owned_ok or not owned then return nil, owned_ok end
    local value_ok, value = pcall(function()
        return manager:upgrade_value("player", upgrade, default)
    end)
    value = value_ok and finite_number(value) or nil
    return value, value ~= nil
end

local function clear_ratio_values()
    Provider._passive_ratio = nil
    for _, id in ipairs({ "berserker", "berserker_aced", "yakuza_recovery", "yakuza_speed" }) do
        Provider:event("buff", "deactivate", id)
    end
end

local function clear_passive_values()
    Provider._passive_owner, Provider._passive_retry = nil, nil
    clear_ratio_values()
    for _, id in ipairs({ "muscle_regen", "hostage_taker", "crew_health_regen" }) do
        Provider:event("buff", "deactivate", id)
    end
end

local function update_health_ratio_buffs(damage)
    local ratio_ok, ratio = pcall(function() return damage:health_ratio() end)
    ratio = ratio_ok and finite_number(ratio) or nil
    local manager = managers and managers.player
    local downed_ok, downed = pcall(function() return damage:need_revive() end)
    if not manager or not ratio or ratio < 0 or ratio > 1 or not downed_ok or downed then
        clear_ratio_values()
        return
    end
    if Provider._passive_ratio == ratio then return end
    Provider._passive_ratio = ratio

    local function update(id, upgrade, category)
        local multiplier, complete = player_upgrade(manager, upgrade, 0)
        local ratio_value
        if multiplier then
            local ok, value = pcall(function()
                return manager:get_damage_health_ratio(ratio, category)
            end)
            ratio_value = ok and finite_number(value) or nil
            complete = ratio_value ~= nil
        end
        if not complete then Provider._passive_ratio = nil end
        set_passive_value(id, ratio_value and multiplier * ratio_value or nil)
    end
    update("berserker", "melee_damage_health_ratio_multiplier", "melee")
    update("berserker_aced", "damage_health_ratio_multiplier", "damage")
    update("yakuza_recovery", "armor_regen_damage_health_ratio_multiplier", "armor_regen")
    update("yakuza_speed", "movement_speed_damage_health_ratio_multiplier", "movement_speed")
end

local function update_passive_regen(damage)
    if Provider._passive_owner ~= damage then return end
    local downed_ok, downed = pcall(function() return damage:need_revive() end)
    if not downed_ok or downed then
        set_passive_value("muscle_regen", nil)
        set_passive_value("hostage_taker", nil)
        set_passive_value("crew_health_regen", nil)
        return
    end
    local health_ok, health, maximum = pcall(function()
        return damage:get_real_health(), damage:_max_health()
    end)
    health, maximum = finite_number(health), finite_number(maximum)
    local maximum_reduction = finite_number(damage._max_health_reduction) or 1
    local effective_maximum = maximum and maximum * maximum_reduction or nil
    local full_tolerance = effective_maximum
        and math.max(0.001, effective_maximum * 0.000001) or 0
    if not health_ok or not health or not maximum or maximum <= 0
            or not effective_maximum or effective_maximum <= 0
            or health <= 0 or health >= effective_maximum - full_tolerance then
        set_passive_value("muscle_regen", nil)
        set_passive_value("hostage_taker", nil)
        set_passive_value("crew_health_regen", nil)
        return
    end
    local manager = managers and managers.player
    if not manager then return end
    local timer = finite_number(damage._health_regen_update_timer)
    local t = timer and game_time()
    if timer and not t then return end
    local data = {
        interval = PASSIVE_REGEN_INTERVAL,
        t = t, expire_t = t and t + math.max(0, timer) or nil,
    }
    set_passive_value("muscle_regen",
        player_upgrade(manager, "passive_health_regen", 0), data)
    local hostage_owned = player_upgrade(manager, "hostage_health_regen_addend", 0)
    local hostage_ok, hostage_value = pcall(function()
        return manager:get_hostage_bonus_addend("health_regen")
    end)
    set_passive_value("hostage_taker",
        hostage_owned and hostage_ok and finite_number(hostage_value) or nil, data)
    local fixed_ok, fixed = pcall(function()
        if manager.fixed_health_regen then return manager:fixed_health_regen(health / maximum) end
        return manager:team_upgrade_value("team", "crew_health_regen", 0)
    end)
    set_passive_value("crew_health_regen", fixed_ok and finite_number(fixed) or nil, data)
end

local function update_passive_health(damage)
    if Provider._passive_owner ~= damage then
        -- PlayerDamage:init can run before spawned_player has bound the unit.
        -- Spawn samples the live owner; ignore late writes by its predecessor.
        if not is_current_damage(damage) then return end
        retire_damage_buffs(damage)
        Provider._passive_retry = nil
        Provider._passive_owner, Provider._passive_ratio = damage, nil
    end
    update_health_ratio_buffs(damage)
    update_passive_regen(damage)
end

-- A live unit can briefly lack its extension during HUD or skill setup. Retry
-- only that binding on at most three HUD updates. Never replay an old timer:
-- _upd_health_regen has already advanced the native countdown when it ran.
function Provider:restore_player_passives(retry)
    self._passive_retry = nil
    local manager = managers and managers.player
    if retry and retry.manager ~= manager then return end
    local ok, unit = pcall(live_player, manager)
    if not ok or not unit or (retry and retry.unit ~= unit) then
        if self._passive_owner then clear_passive_values() end
        return
    end
    local ok, damage = pcall(bound_damage, unit)
    if ok and damage then
        retire_damage_buffs(damage)
        self._passive_owner, self._passive_ratio = damage, nil
        update_passive_health(damage)
    else
        if self._passive_owner then clear_passive_values() end
        retry = retry or { manager = manager, unit = unit, remaining = 3 }
        if retry.remaining > 0 then
            retry.remaining = retry.remaining - 1
            self._passive_retry = retry
        end
    end
end

KH._hudlist_loaded_scripts = KH._hudlist_loaded_scripts or {}
if RequiredScript == "lib/managers/playermanager"
        and not KH._hudlist_loaded_scripts[RequiredScript] then
    KH._hudlist_loaded_scripts[RequiredScript] = true

    Hooks:PreHook(PlayerManager, "chk_wild_kill_counter",
        "KyoHUD_HUDList_BikerSnapshot", snapshot_biker)
    Hooks:PostHook(PlayerManager, "chk_wild_kill_counter",
        "KyoHUD_HUDList_BikerEmit", emit_new_biker_stacks)

    Hooks:PostHook(PlayerManager, "activate_temporary_upgrade",
        "KyoHUD_HUDList_ActivateTemporaryUpgrade", function(manager, category, upgrade)
            local ok, level = pcall(function()
                return manager:upgrade_level(category, upgrade, 1)
            end)
            emit_temporary_upgrade(manager, category, upgrade, ok and level or 1)
        end)

    Hooks:PostHook(PlayerManager, "activate_temporary_upgrade_by_level",
        "KyoHUD_HUDList_ActivateTemporaryUpgradeByLevel", function(manager, category, upgrade, level)
            emit_temporary_upgrade(manager, category, upgrade, level)
        end)

    Hooks:PostHook(PlayerManager, "disable_cooldown_upgrade",
        "KyoHUD_HUDList_DisableCooldownUpgrade", function(manager, category, upgrade)
            emit_cooldown_upgrade(manager, category, upgrade)
        end)

    Hooks:PostHook(PlayerManager, "set_property",
        "KyoHUD_HUDList_SetPlayerProperty", function(manager, property)
            emit_player_property(manager, property)
        end)

    Hooks:PostHook(PlayerManager, "remove_property",
        "KyoHUD_HUDList_RemovePlayerProperty", function(manager, property)
            local id = Catalog:resolve("property", property, 1)
            local properties = manager._properties and manager._properties._properties
            if id and (not properties or properties[property] == nil) then
                Provider:event("buff", "deactivate", id, {
                    category = "property",
                    upgrade = property,
                    level = 1,
                })
            end
        end)

    Hooks:PostHook(PlayerManager, "aquire_team_upgrade",
        "KyoHUD_HUDList_AquireTeamUpgrade", function(manager, upgrade)
            if type(upgrade) ~= "table" then return end
            publish_team(manager, 0, upgrade.category, upgrade.upgrade, upgrade.value)
        end)

    Hooks:PostHook(PlayerManager, "unaquire_team_upgrade",
        "KyoHUD_HUDList_UnaquireTeamUpgrade", function(manager, upgrade)
            if type(upgrade) ~= "table" then return end
            local categories = manager._global and manager._global.team_upgrades
            local category_state = categories and categories[upgrade.category]
            local remaining = category_state and category_state[upgrade.upgrade]
            if remaining then
                publish_team(manager, 0, upgrade.category, upgrade.upgrade, remaining)
            else
                Provider:deactivate_team_source(0, upgrade.category, upgrade.upgrade,
                    team_rank(upgrade.category, upgrade.upgrade))
            end
        end)

    Hooks:PostHook(PlayerManager, "add_synced_team_upgrade",
        "KyoHUD_HUDList_AddSyncedTeamUpgrade", publish_team)

    -- BaseNetworkSession destroys the peer after this returns. Only here
    -- have both synced_team_upgrades and synced_cocaine_stacks been erased.
    Hooks:PostHook(PlayerManager, "peer_dropped_out",
        "KyoHUD_HUDList_PeerDroppedOut", function(manager, peer)
            local ok, peer_id = pcall(function() return peer:id() end)
            if ok then Provider:remove_team_sources_for_peer(peer_id) end
            if Provider._buffs.maniac or Provider._maniac_retry then update_maniac(manager) end
        end)

    Hooks:PostHook(PlayerManager, "count_up_player_minions",
        "KyoHUD_HUDList_CountUpPlayerMinions", function(manager)
            update_partner_in_crime(manager)
        end)

    Hooks:PostHook(PlayerManager, "count_down_player_minions",
        "KyoHUD_HUDList_CountDownPlayerMinions", function(manager)
            update_partner_in_crime(manager)
        end)

    Hooks:PostHook(PlayerManager, "check_skills",
        "KyoHUD_HUDList_CheckMessiahCharges", function(manager)
            update_messiah(manager)
            if managers and manager == managers.player then Provider:restore_player_passives() end
        end)

    if type(PlayerManager.spawned_player) == "function" then
        Hooks:PostHook(PlayerManager, "spawned_player", "KyoHUD_HUDList_PlayerSpawn", function(manager, id)
            if id == 1 and manager == managers.player then Provider:restore_player_passives() end
        end)
    end
    if type(PlayerManager.player_destroyed) == "function" then
        Hooks:PostHook(PlayerManager, "player_destroyed", "KyoHUD_HUDList_PlayerExit", function(manager, id)
            if id == 1 and manager == managers.player then
                clear_passive_values()
                retire_damage_buffs(nil)
            end
        end)
    end

    Hooks:PostHook(PlayerManager, "use_messiah_charge",
        "KyoHUD_HUDList_UseMessiahCharge", function(manager)
            update_messiah(manager)
        end)

    Hooks:PostHook(PlayerManager, "_on_messiah_recharge_event",
        "KyoHUD_HUDList_RechargeMessiah", function(manager)
            update_messiah(manager)
        end)

    Hooks:PostHook(PlayerManager, "set_synced_cocaine_stacks",
        "KyoHUD_HUDList_UpdateManiac", function(manager) update_maniac(manager) end)

    Hooks:PostHook(PlayerManager, "_dodge_shot_gain",
        "KyoHUD_HUDList_UpdateSicario", update_sicario)

    Hooks:PostHook(PlayerManager, "on_headshot_dealt",
        "KyoHUD_HUDList_CopycatHeadshot", update_copycat_headshot)

    Hooks:PostHook(PlayerManager, "replenish_grenades",
        "KyoHUD_HUDList_StartGrenadeCooldown", update_grenade_cooldown)

    Hooks:PostHook(PlayerManager, "speed_up_grenade_cooldown",
        "KyoHUD_HUDList_ChangeGrenadeCooldown", update_grenade_cooldown)

    Hooks:PostHook(PlayerManager, "_on_grenade_cooldown_end",
        "KyoHUD_HUDList_EndGrenadeCooldown", end_grenade_cooldown)

    Hooks:PostHook(PlayerManager, "update",
        "KyoHUD_HUDList_UpdatePositionBuffs", update_position_buffs)

    Hooks:PostHook(PlayerManager, "start_custom_cooldown",
        "KyoHUD_HUDList_StartCustomCooldown", update_custom_cooldown)

    Hooks:PreHook(PlayerManager, "deactivate_temporary_upgrade",
        "KyoHUD_HUDList_DeactivateTemporaryUpgrade", function(manager, category, upgrade)
            local ok, level = pcall(function()
                return manager:upgrade_level(category, upgrade, 1)
            end)
            local id = mapped_temporary_id(category, upgrade, ok and level or 1)
            if id then
                Provider:event("buff", "deactivate", id, {
                    category = category,
                    upgrade = upgrade,
                    level = ok and level or 1,
                })
            end
        end)
elseif RequiredScript == "lib/utils/temporarypropertymanager"
        and not KH._hudlist_loaded_scripts[RequiredScript] then
    KH._hudlist_loaded_scripts[RequiredScript] = true

    Hooks:PostHook(TemporaryPropertyManager, "activate_property",
        "KyoHUD_HUDList_ActivateTemporaryProperty", function(manager, property)
            emit_temporary_property(manager, property)
        end)

    -- add_to_property calls activate_property on first use, but extends an
    -- existing property in place (notably Bullet Storm).
    if type(TemporaryPropertyManager.add_to_property) == "function" then
        Hooks:PostHook(TemporaryPropertyManager, "add_to_property",
            "KyoHUD_HUDList_AddTemporaryProperty", emit_temporary_property)
    end

    if type(TemporaryPropertyManager.mul_to_property) == "function" then
        Hooks:PostHook(TemporaryPropertyManager, "mul_to_property",
            "KyoHUD_HUDList_MultiplyTemporaryProperty", emit_temporary_property)
    end
    if type(TemporaryPropertyManager.set_time) == "function" then
        Hooks:PostHook(TemporaryPropertyManager, "set_time",
            "KyoHUD_HUDList_SetTemporaryPropertyTime", emit_temporary_property)
    end

    Hooks:PostHook(TemporaryPropertyManager, "remove_property",
        "KyoHUD_HUDList_RemoveTemporaryProperty", function(manager, property)
            local id = temporary_property_id(manager, property)
            if id and (not manager._properties or not manager._properties[property]) then
                Provider:event("buff", "deactivate", id, {
                    category = "property",
                    upgrade = property,
                    level = 1,
                })
            end
        end)
elseif RequiredScript == "lib/units/beings/player/playerdamage"
        and not KH._hudlist_loaded_scripts[RequiredScript] then
    KH._hudlist_loaded_scripts[RequiredScript] = true
    Hooks:PreHook(PlayerDamage, "add_damage_to_hot",
        "KyoHUD_HUDList_GrinderSnapshot", snapshot_grinder)
    Hooks:PostHook(PlayerDamage, "add_damage_to_hot",
        "KyoHUD_HUDList_GrinderEmit", emit_new_grinder_stacks)
    Hooks:PostHook(PlayerDamage, "set_health",
        "KyoHUD_HUDList_UpdatePassiveHealth", update_passive_health)
    Hooks:PostHook(PlayerDamage, "_upd_health_regen",
        "KyoHUD_HUDList_UpdatePassiveRegen", update_passive_regen)
    Hooks:PreHook(PlayerDamage, "_check_bleed_out",
        "KyoHUD_HUDList_BleedoutSnapshot", snapshot_uppers)
    Hooks:PostHook(PlayerDamage, "_check_bleed_out",
        "KyoHUD_HUDList_UppersCooldown", function(damage)
            purge_grinder(damage)
            update_uppers_cooldown(damage)
        end)
    Hooks:PostHook(PlayerDamage, "on_downed", "KyoHUD_HUDList_GrinderDown", function(damage)
        -- Zero HP can precede a deferred fall (Swan Song, Leech, movement).
        -- Conversely, a Taser calls on_downed before setting _incapacitated.
        if Provider._passive_owner == damage then clear_passive_values() end
        purge_grinder(damage)
    end)
elseif RequiredScript == "lib/units/beings/player/playermovement"
        and not KH._hudlist_loaded_scripts[RequiredScript] then
    KH._hudlist_loaded_scripts[RequiredScript] = true

    -- Inspire morale boost received from an ally: PlayerMovement:on_morale_boost
    -- fires when a teammate with the Inspire basic skill shouts at the local
    -- player. The buff grants move speed, reload speed and suppression resistance
    -- for tweak_data.upgrades.morale_boost_time seconds (10 s default).
    -- This is NOT a temporary upgrade, so activate_temporary_upgrade hooks miss it.
    Hooks:PostHook(PlayerMovement, "on_morale_boost",
        "KyoHUD_HUDList_InspireMoraleBoost", function()
            local ok_td, duration = pcall(function()
                return tweak_data.upgrades.morale_boost_time
            end)
            duration = ok_td and finite_number(duration) or nil
            if not duration or duration <= 0 then duration = 10 end
            Provider:event("buff", "activate", "inspire", {
                clock = "game", duration = duration,
            })
        end)

    Hooks:PostHook(PlayerMovement, "clbk_morale_boost_expire",
        "KyoHUD_HUDList_InspireMoraleExpire", function()
            Provider:event("buff", "deactivate", "inspire")
        end)

elseif RequiredScript == "lib/units/beings/player/states/playerstandard"
        and not KH._hudlist_loaded_scripts[RequiredScript] then
    KH._hudlist_loaded_scripts[RequiredScript] = true

    -- The local Inspire basic cooldown is stored only in rally_skill_data.
    -- The resolved interaction type is the reliable distinction between a
    -- successful boost/revive shout and an ordinary teammate command.
    Hooks:PostHook(PlayerStandard, "_do_action_intimidate",
        "KyoHUD_HUDList_InspireMoraleCooldown",
        function(state, _, interact_type)
            if interact_type ~= "cmd_gogo" and interact_type ~= "cmd_get_up" then return end
            local t = player_time()
            if not t then return end
            local ok, rally = pcall(function() return state._ext_movement:rally_skill_data() end)
            local deadline = ok and rally and finite_number(rally.morale_boost_delay_t)
            local duration = ok and rally and finite_number(rally.morale_boost_cooldown_t)
            if deadline and deadline <= t then return end
            if not duration then
                local valid, base = pcall(function()
                    return tweak_data.upgrades.morale_boost_base_cooldown
                        * managers.player:upgrade_value("player", "morale_boost_cooldown_multiplier", 1)
                end)
                duration = valid and finite_number(base) or nil
            end
            if not duration or duration <= 0 then duration = 3.5 end
            Provider:event("buff", "activate", "inspire_debuff", {
                clock = "player", t = t, expire_t = deadline, duration = duration,
            })
        end)

    KH._sixth_sense_cache = KH._sixth_sense_cache or {}

    local function sixth_sense_cache_for(self)
        local cache = KH._sixth_sense_cache[self]
        if not cache then
            cache = {}
            KH._sixth_sense_cache[self] = cache
        end
        return cache
    end

    local function sixth_sense_clear_cache(cache)
        cache.ready = nil
        cache.count = nil
        cache.last_emitted_value = nil
        cache.last_emitted_active = nil
        cache.prev_deadline = nil
        cache.prev_pos_exists = nil
        cache.scan_was_due = nil
    end

    Hooks:PreHook(PlayerStandard, "_update_omniscience",
        "KyoHUD_HUDList_SixthSensePreObserve",
        function(self, t, dt)
            local cache = sixth_sense_cache_for(self)
            local state_data = self and self._state_data
            if type(state_data) ~= "table" then
                cache.prev_deadline = nil
                cache.prev_pos_exists = false
                cache.scan_was_due = false
                return
            end
            cache.prev_deadline = state_data.omniscience_t
            cache.prev_pos_exists = state_data.omniscience_pos ~= nil
            local t_num = finite_number(t)
            cache.scan_was_due = cache.prev_pos_exists
                and cache.prev_deadline ~= nil
                and t_num ~= nil
                and t_num >= cache.prev_deadline
        end)

    Hooks:PostHook(PlayerStandard, "_update_omniscience",
        "KyoHUD_HUDList_SixthSenseObserve",
        function(self, t, dt)
            local settings = KH.settings
            if type(settings) == "table" and settings.sixth_sense == false then
                if Provider._buffs.sixth_sense then
                    Provider:event("buff", "deactivate", "sixth_sense")
                end
                local cache = KH._sixth_sense_cache[self]
                if cache then sixth_sense_clear_cache(cache) end
                return
            end

            local state_data = self and self._state_data
            if type(state_data) ~= "table" then
                if Provider._buffs.sixth_sense then
                    Provider:event("buff", "deactivate", "sixth_sense")
                end
                local cache = KH._sixth_sense_cache[self]
                if cache then sixth_sense_clear_cache(cache) end
                return
            end

            local cache = sixth_sense_cache_for(self)
            local new_deadline = state_data.omniscience_t
            if new_deadline == nil then
                if cache.last_emitted_active ~= false then
                    Provider:event("buff", "deactivate", "sixth_sense")
                end
                sixth_sense_clear_cache(cache)
                cache.last_emitted_active = false
                return
            end

            local t_current = finite_number(t) or player_time()
            if not t_current then return end
            if cache.prev_deadline == nil then
                cache.ready = false
                if cache.last_emitted_active ~= true or cache.last_emitted_value ~= 0 then
                    Provider:event("buff", "activate", "sixth_sense", {
                        t = t_current,
                        value = 0,
                    })
                    cache.last_emitted_value = 0
                    cache.last_emitted_active = true
                end
                return
            end

            if cache.scan_was_due and new_deadline ~= cache.prev_deadline then
                cache.ready = true
            end

            local count
            if cache.ready then
                count = 0
                local units_detected = state_data.omniscience_units_detected
                if type(units_detected) == "table" then
                    for _, expire_t in pairs(units_detected) do
                        local expire = finite_number(expire_t)
                        if expire and expire > t_current then
                            count = count + 1
                        end
                    end
                end
                cache.count = count
            else
                count = 0
                cache.count = 0
            end

            if cache.last_emitted_value ~= count or cache.last_emitted_active ~= true then
                Provider:event("buff", "activate", "sixth_sense", {
                    t = t_current,
                    value = count,
                })
                cache.last_emitted_value = count
                cache.last_emitted_active = true
            end
        end)

    if type(PlayerStandard.exit) == "function" then
        Hooks:PostHook(PlayerStandard, "exit",
            "KyoHUD_HUDList_SixthSenseExit",
            function(self, state_data, new_state_name)
                if Provider._buffs.sixth_sense then
                    Provider:event("buff", "deactivate", "sixth_sense")
                end
                KH._sixth_sense_cache[self] = nil
            end)
    end

elseif RequiredScript == "lib/units/beings/player/playerinventory"
        and not KH._hudlist_loaded_scripts[RequiredScript] then
    KH._hudlist_loaded_scripts[RequiredScript] = true
    Hooks:PostHook(PlayerInventory, "_start_jammer_effect",
        "KyoHUD_HUDList_StartPocketECMJammer", function(inventory)
            start_pocket_ecm(inventory, "jamming")
        end)
    Hooks:PreHook(PlayerInventory, "_stop_jammer_effect",
        "KyoHUD_HUDList_StopPocketECMJammer", function(inventory)
            stop_pocket_ecm(inventory, "jamming")
        end)
    Hooks:PostHook(PlayerInventory, "_start_feedback_effect",
        "KyoHUD_HUDList_StartPocketECMFeedback", function(inventory)
            start_pocket_ecm(inventory, "feedback")
        end)
    Hooks:PreHook(PlayerInventory, "_stop_feedback_effect",
        "KyoHUD_HUDList_StopPocketECMFeedback", function(inventory)
            stop_pocket_ecm(inventory, "feedback")
        end)
end
