-- Independent of the HUD profiler: either script can load first.
if RequiredScript ~= "lib/managers/menumanager" then return end
local KD = rawget(_G, "KyoDebug") or { _kyodebug = true }
if type(KD) ~= "table" or KD._kyodebug ~= true or KD.mark then return end
local seen = {}
local errors, distinct, dropped, marks = 0, 0, 0, 0
local MAX_ERRORS, MAX_MARKS = 24, 64

local function state()
    return game_state_machine:current_state_name()
end

local function role()
    if not managers.network:session() then return "none" end
    local server = Network:is_server()
    if server == true then return "host" end
    if server == false then return "client" end
end

local function context()
    local state_ok, current = pcall(state)
    local role_ok, network = pcall(role)
    return "state=" .. (state_ok and type(current) == "string" and current:sub(1, 64):gsub("%c", " ") or "?")
        .. " role=" .. (role_ok and network or "?")
end

-- Only an explicit key press times the two context reads, not the log write.
function KD:mark()
    if marks >= MAX_MARKS then return end
    marks = marks + 1
    local clock = os and os.clock
    local start = clock and clock()
    local info = context()
    local elapsed = start and string.format("%.3f", (clock() - start) * 1000) or "?"
    pcall(log, string.format("[KyoDebug] MARK #%d %s errors=%d distinct=%d dropped=%d collect_ms=%s",
        marks, info, errors, distinct, dropped, elapsed))
end

local function record(label, err)
    errors = errors + 1
    local source = type(label) == "string" and label:sub(1, 80):gsub("%c", " ") or "?"
    local message = type(err) == "string" and err:sub(1, 640):gsub("%c", " ") or ("<" .. type(err) .. ">")
    local key = source .. "\0" .. message
    if seen[key] then return end
    if distinct >= MAX_ERRORS then
        dropped = dropped + 1
        return
    end
    seen[key] = true
    distinct = distinct + 1
    local trace = ""
    if debug and type(debug.traceback) == "function" then
        local ok, stack = pcall(debug.traceback, "", 3)
        if ok and type(stack) == "string" then trace = stack:sub(1, 2048) end
    end
    log("[ERROR] [KyoDebug] " .. source .. " " .. context() .. " | " .. message .. trace)
end

-- Opt-in pcall semantics. Observe before stack unwinding; never replace the error object.
function KD:call(label, fn, ...)
    local function on_error(err)
        pcall(record, label, err)
        return err
    end
    return xpcall(fn, on_error, ...)
end

KD.context = context
_G.KyoDebug = KD
pcall(log, "[KyoDebug] READY")
