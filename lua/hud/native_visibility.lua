kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then Kyosh1roHUD = kyohud end

kyohud.hud = kyohud.hud or {}

local NV = {}
NV.__index = NV

function NV:new(whitelist)
    local inst = setmetatable({}, NV)
    inst._whitelist = whitelist or {}
    inst._entries = {}
    return inst
end

function NV:_invalidate_entry_index()
    self._entry_index = nil
    self._indexed_entries = nil
    self._indexed_count = nil
end

function NV:_is_allowed(obj, property)
    if property ~= "visible" and property ~= "alpha" then return false end
    local wl = self._whitelist[obj]
    if not wl then return false end
    return wl[property] == true
end

local function is_finite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function is_valid_value(property, value)
    if property == "visible" then
        return value == true or value == false
    end
    if property == "alpha" then
        return is_finite(value)
    end
    return false
end

local function is_obj_alive(obj)
    if type(alive) == "function" then
        local ok, a = pcall(alive, obj)
        if ok then return a == true end
    end
    return true
end

-- A missing method is not a Diesel exception. Keep that distinction while
-- protecting both the dynamic lookup and the invocation in one scope.
local function read_property(obj, key)
    local fn = obj[key]
    if type(fn) == "function" then return (fn(obj)) end
end

function NV:_read_value(obj, property)
    if property ~= "visible" and property ~= "alpha" then return nil, false end
    local ok, val = pcall(read_property, obj, property)
    if not ok then return nil, true end
    if property == "visible" then
        if type(val) ~= "boolean" then return nil, false end
    elseif not is_finite(val) then
        return nil, false
    end
    return val, false
end

local function write_property(obj, key, value)
    local fn = obj[key]
    return type(fn) == "function" and fn(obj, value) ~= false
end

function NV:_write_value(obj, property, value)
    local setter_key
    if property == "visible" then
        setter_key = "set_visible"
    elseif property == "alpha" then
        setter_key = "set_alpha"
    else
        return false
    end
    local ok, result = pcall(write_property, obj, setter_key, value)
    return ok and result
end

function NV:_find_entry(object, property)
    for i, e in ipairs(self._entries) do
        if e.object == object and e.property == property then
            return i, e
        end
    end
    return nil
end

function NV:_restore_one(entry)
    local obj = entry.object

    if not is_obj_alive(obj) then return true end

    local current, getter_errored = self:_read_value(obj, entry.property)
    if getter_errored then return false end
    if current == nil then return false end

    if current == entry.old_value then return true end

    if current ~= entry.applied_value then return true end

    if entry.old_value == nil then return true end

    local written = self:_write_value(obj, entry.property, entry.old_value)
    if not written then return false end

    local readback, rb_err = self:_read_value(obj, entry.property)
    if rb_err then return false end
    if readback == nil then return false end
    if readback == entry.old_value then return true end
    if readback == entry.applied_value then return false end
    return true
end

function NV:_rollback_applied(applied)
    if not applied then return end
    local restored_set = {}
    for i = #applied, 1, -1 do
        local a = applied[i]
        if self:_restore_one(a) then
            restored_set[a] = true
        end
    end
    if next(restored_set) then
        local kept = {}
        for _, e in ipairs(self._entries) do
            if not restored_set[e] then
                table.insert(kept, e)
            end
        end
        self._entries = kept
        self:_invalidate_entry_index()
    end
end

function NV:_restore_old_generations(owner, new_generation)
    local needs_restore = false
    local entries = self._entries
    for i = 1, #entries do
        local entry = entries[i]
        if entry.owner == owner and entry.generation ~= new_generation then
            needs_restore = true
            break
        end
    end
    if not needs_restore then return true end
    local kept = {}
    local failed = {}
    for _, e in ipairs(self._entries) do
        if e.owner == owner and e.generation ~= new_generation then
            if not self:_restore_one(e) then
                table.insert(failed, e)
            end
        else
            table.insert(kept, e)
        end
    end
    for _, f in ipairs(failed) do
        table.insert(kept, f)
    end
    self._entries = kept
    self:_invalidate_entry_index()
    return #failed == 0
end

local function make_record(obj, prop, old, applied, owner, generation)
    return {
        object = obj, property = prop,
        old_value = old,
        applied_value = applied,
        owner = owner, generation = generation,
    }
end

-- Cache lease bindings only, never native values or verification results.
-- Stable generations keep their registry; structural changes invalidate it.
local function index_entries(entries)
    local index = {alpha = {}, visible = {}, positions = {}}
    for i, entry in ipairs(entries) do
        local by_property = index[entry.property]
        if by_property then
            local object = entry.object
            if object ~= nil and by_property[object] == nil then
                by_property[object] = entry
                index.positions[entry] = i
            end
        end
    end
    return index
end

function NV:_get_entry_index()
    if not self._entry_index or self._indexed_entries ~= self._entries
        or self._indexed_count ~= #self._entries then
        self._entry_index = index_entries(self._entries)
        self._indexed_entries = self._entries
        self._indexed_count = #self._entries
    end
    return self._entry_index
end

local function indexed_entry(service, index, object, property)
    local by_property = index[property]
    if not by_property or object == nil then return nil end
    local entry = by_property[object]
    if entry and entry.object == object and entry.property == property
        and service._entries[index.positions[entry]] == entry then
        return entry
    end
    -- Preserve native __eq aliases and detect same-length record replacements.
    if entry then index.positions[entry] = nil end
    local i, found = service:_find_entry(object, property)
    by_property[object] = nil
    if found then
        -- Keep only the canonical record binding, not every transient wrapper.
        local canonical = found.object
        if canonical ~= nil then by_property[canonical] = found end
        index.positions[found] = i
    end
    return found
end

-- Around a known native colour write, not a way to acquire or repair a lease.
-- An external change before the native call is never treated as writer intent.
function NV:_begin_native_color(owner, generation, leaf)
    if not self:_is_allowed(leaf, "alpha") or not is_obj_alive(leaf) then return nil end
    local record = indexed_entry(self, self:_get_entry_index(), leaf, "alpha")
    if not record or record.owner ~= owner or record.generation ~= generation
        or record.applied_value ~= 0 then return nil end
    local actual, err = self:_read_value(leaf, "alpha")
    if not err and actual == 0 then return record end
end

function NV:_finish_native_color(record, native_alpha, expected_alpha)
    local leaf = record.object
    if not self:_is_allowed(leaf, "alpha") or not is_obj_alive(leaf) or record.applied_value ~= 0
        or indexed_entry(self, self:_get_entry_index(), leaf, "alpha") ~= record then
        return false
    end
    local actual, err = self:_read_value(leaf, "alpha")
    if err or not is_valid_value("alpha", actual) then return false end
    -- Some setters preserve alpha. Keep the prior restore value in that case,
    -- unless the caller names the exact alpha the native writer just asked for.
    if actual == 0 then
        if native_alpha == 0 then record.old_value = 0 end
        return true
    end
    -- For writers with an explicit colour alpha, any other nonzero value
    -- cannot be explained by that call. Leave it to the external owner.
    if expected_alpha ~= nil and actual ~= expected_alpha then return false end
    record.old_value = actual
    if not self:_write_value(leaf, "alpha", 0) then return false end
    local after, read_error = self:_read_value(leaf, "alpha")
    return not read_error and after == 0
end

-- A known native writer asked for this alpha on a leaf this exact lease masks.
-- Keep it as the restore value without touching the engine: the leaf stays at
-- the applied 0, so there is nothing to write, re-mask or verify.
function NV:_defer_native_alpha(owner, generation, leaf, alpha)
    if not is_valid_value("alpha", alpha) then return false end
    local record = indexed_entry(self, self:_get_entry_index(), leaf, "alpha")
    if not record or record.owner ~= owner or record.generation ~= generation
        or record.applied_value ~= 0 then return false end
    record.old_value = alpha
    return true
end

-- The alpha a known native writer last asked for on a leaf this exact lease
-- keeps at 0. Read-only: never a way to acquire, repair or verify a lease.
function NV:_held_native_alpha(owner, generation, leaf)
    if not self:_is_allowed(leaf, "alpha") then return nil end
    local record = indexed_entry(self, self:_get_entry_index(), leaf, "alpha")
    if record and record.owner == owner and record.generation == generation
        and record.applied_value == 0 and is_finite(record.old_value) then
        return record.old_value
    end
end

-- Resolve only the binding through the index. Read the actual record on
-- every call, including after a same-length replacement or owner change.
function NV:_holds_hidden_visible(owner, generation, leaf)
    local entry = indexed_entry(self, self:_get_entry_index(), leaf, "visible")
    return entry ~= nil and entry.owner == owner and entry.generation == generation
        and entry.old_value == true and entry.applied_value == false
end

function NV:acquire(owner, generation, requests)
    if type(requests) ~= "table" then return false end

    local entry_index = self:_get_entry_index()
    local batch_map = nil
    for _, req in ipairs(requests) do
        if type(req) ~= "table" then return false end
        local obj = req.id
        local prop = req.property
        local val = req.value
        if not self:_is_allowed(obj, prop) then return false end
        if not is_valid_value(prop, val) then return false end
        if not is_obj_alive(obj) then return false end

        local existing = indexed_entry(self, entry_index, obj, prop)
        if existing then
            if existing.owner ~= owner then return false end
            if existing.generation == generation and existing.applied_value ~= val then
                return false
            end
        end
        -- An already held same-generation property has one permitted value;
        -- conflicting duplicates were rejected above. Allocate duplicate maps
        -- only for genuinely new/changed leases, not every stable frame.
        if not existing or existing.generation ~= generation then
            batch_map = batch_map or {}
            local obj_map = batch_map[obj]
            if not obj_map then obj_map = {}; batch_map[obj] = obj_map end
            if obj_map[prop] ~= nil and obj_map[prop] ~= val then return false end
            obj_map[prop] = val
        end
    end

    if not self:_restore_old_generations(owner, generation) then
        return false
    end

    entry_index = self:_get_entry_index()
    -- Stable leases still require readback, but have no writes to undo.
    local applied
    for _, req in ipairs(requests) do
        local obj = req.id
        local prop = req.property
        local val = req.value

        local existing = indexed_entry(self, entry_index, obj, prop)
        if existing and existing.owner == owner and existing.generation == generation then
            if existing.applied_value == val then
                local actual, ae = self:_read_value(obj, prop)
                if not ae and actual == val then
                    goto continue
                end
            end
            self:_rollback_applied(applied)
            return false
        end
        -- A preflighted renewal has no new bindings. A reentrant getter
        -- may have replaced a later record; never turn that into a write.
        if not batch_map then return false end

        local old, getter_err = self:_read_value(obj, prop)
        if getter_err or old == nil then
            self:_rollback_applied(applied)
            return false
        end

        local record = make_record(obj, prop, old, val, owner, generation)

        local written = self:_write_value(obj, prop, val)
        if written then
            local readback, rb_err = self:_read_value(obj, prop)
            if not rb_err and readback == val then
                applied = applied or {}
                table.insert(applied, record)
                table.insert(self._entries, record)
                entry_index[prop][obj] = record
                entry_index.positions[record] = #self._entries
                self._indexed_count = #self._entries
            elseif not rb_err and readback == old then
                self:_rollback_applied(applied)
                return false
            else
                table.insert(self._entries, record)
                self:_rollback_applied(applied)
                return false
            end
        else
            local post, post_err = self:_read_value(obj, prop)
            if post_err or post == nil or post ~= old then
                table.insert(self._entries, record)
            end
            self:_rollback_applied(applied)
            return false
        end
        ::continue::
    end
    return true
end

function NV:release(owner, generation)
    local entries, index = self._entries, self._entry_index
    local first, kept
    for i, e in ipairs(entries) do
        if e.owner == owner and e.generation == generation and self:_restore_one(e) then
            first = first or i
        elseif first then
            -- A survivor after a successful release needs compaction. This
            -- includes failed restores: retain them for the next retry.
            if not kept then
                kept = {}
                for j = 1, first - 1 do kept[j] = entries[j] end
            end
            kept[#kept + 1] = e
        end
    end
    -- Only a fully restored suffix with a verified index may be truncated.
    -- Keep native callbacks out of the mutation pass. A receipt must notice
    -- even a trim followed by a refill to exactly the previous length.
    if first and first > 1 and not kept and index and index == self._entry_index
        and entries == self._entries and entries == self._indexed_entries and #entries == self._indexed_count then
        for i = first, #entries do
            local e = entries[i]
            local map = index[e.property]
            if not map or map[e.object] ~= e or index.positions[e] ~= i then
                index = nil
                break
            end
        end
        if index then
            for i = #entries, first, -1 do
                local e = entries[i]
                index[e.property][e.object], index.positions[e], entries[i] = nil, nil, nil
            end
            self._indexed_count = first - 1
            self._trim_epoch = (self._trim_epoch or 0) + 1
            return
        end
    end
    if not kept then
        kept = {}
        for i = 1, first and first - 1 or #entries do kept[i] = entries[i] end
    end
    self._entries = kept
    self:_invalidate_entry_index()
end

function NV:release_all()
    local kept = {}
    for _, e in ipairs(self._entries) do
        if not self:_restore_one(e) then
            table.insert(kept, e)
        end
    end
    self._entries = kept
    self:_invalidate_entry_index()
end

kyohud.hud.native_visibility = kyohud.hud.native_visibility or NV:new({})
