kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then
    Kyosh1roHUD = kyohud
end

kyohud.hud = kyohud.hud or {}

local L = {}

local REF_W = 1920
local REF_H = 1080
local MARGIN_FRAC = 0.02
local SCALE_MIN = 0.95
local SCALE_MAX = 1.05

local function finite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function posfinite(v)
    return finite(v) and v > 0
end

local function clamp_scale(s)
    if s == nil then return 1.0 end
    if type(s) == "string" then
        s = tonumber(s)
        if s == nil then return 1.0 end
    end
    if type(s) ~= "number" then return 1.0 end
    if s ~= s then return 1.0 end
    if s == math.huge then return 1.0 end
    if s <= 0 then return 1.0 end
    if s < SCALE_MIN then return SCALE_MIN end
    if s > SCALE_MAX then return SCALE_MAX end
    return s
end

local function uniform_scale(w, h)
    if not posfinite(w) or not posfinite(h) then return nil end
    return math.min(w / REF_W, h / REF_H)
end

function L.resolve(w, h, user_scale)
    local us = uniform_scale(w, h)
    if not us then
        return {
            valid = false,
            width = 0,
            height = 0,
            uniform_scale = 0,
            scale = clamp_scale(user_scale),
            margin_x = 0,
            margin_y = 0,
            available_x = 0,
            available_y = 0,
        }
    end
    local s = clamp_scale(user_scale)
    local mx = w * MARGIN_FRAC
    local my = h * MARGIN_FRAC
    return {
        valid = true,
        width = w,
        height = h,
        uniform_scale = us,
        scale = s,
        margin_x = mx,
        margin_y = my,
        available_x = math.max(0, w - 2 * mx),
        available_y = math.max(0, h - 2 * my),
    }
end

function L.anchor_rect(geom, x_pct, y_pct, ref_w, ref_h)
    if geom == nil or type(geom) ~= "table" then
        return { x = 0, y = 0, w = 0, h = 0 }
    end
    local ax = geom.available_x or 0
    local ay = geom.available_y or 0
    local mx = geom.margin_x or 0
    local my = geom.margin_y or 0
    local us = geom.uniform_scale or 0
    local sc = geom.scale or 1

    if not finite(x_pct) then x_pct = 0 end
    if not finite(y_pct) then y_pct = 0 end
    if x_pct < 0 then x_pct = 0 end
    if x_pct > 100 then x_pct = 100 end
    if y_pct < 0 then y_pct = 0 end
    if y_pct > 100 then y_pct = 100 end

    local rw = 0
    if finite(ref_w) and ref_w > 0 then
        rw = ref_w * us * sc
    end
    local rh = 0
    if finite(ref_h) and ref_h > 0 then
        rh = ref_h * us * sc
    end

    if rw > ax then rw = ax end
    if rh > ay then rh = ay end
    if rw < 0 then rw = 0 end
    if rh < 0 then rh = 0 end

    local x = mx + (x_pct / 100) * ax - rw * 0.5
    local y = my + (y_pct / 100) * ay - rh * 0.5

    if x < mx then x = mx end
    if y < my then y = my end
    if x + rw > mx + ax then x = mx + ax - rw end
    if y + rh > my + ay then y = my + ay - rh end
    if x < mx then x = mx end
    if y < my then y = my end

    return { x = x, y = y, w = rw, h = rh }
end

-- E reference coordinates; the native reservation below remains independent.
function L.mission_objectives(w, h, scale, mission, objectives, reserve_native)
    local g = L.resolve(w, h, scale)
    if not g.valid then return nil end
    local e = g.uniform_scale * g.scale
    local x, y = 40 * e, 36 * e
    if reserve_native then y = math.min(100, h) + y end
    local width = math.min(640 * e, w - 2 * x)
    -- Keep the native centered timer readable when Mission is disabled.
    if not mission then width = math.min(width, w * 0.5 - x - 80 * e) end
    local objective_y = y + (mission and (43 + 4) * e or 0)
    if width <= 0 or y + 43 * e > h or objective_y + 108 * e > h then return nil end
    return { e = e, x = x, y = y, w = width, mission_h = 43 * e,
        objectives_y = objective_y, row_h = 36 * e, content_h = 33 * e,
        objectives_h = 108 * e }
end

function L.objectives_region(w, h)
    if not posfinite(w) or not posfinite(h) then
        return nil
    end
    return {
        x = 0,
        y = 0,
        w = math.min(500, w),
        h = math.min(100, h),
    }
end

function L.assault_alerts(parent_w, parent_h, scale, variant)
    local g = L.resolve(parent_w, parent_h, scale)
    if not g.valid then return nil end
    local es = g.uniform_scale * g.scale
    local RIGHT_MARGIN = 40 * es
    local TOP = 36 * es
    local TICKER_W = 383 * es
    local TICKER_H = 40 * es
    local STATUS_W = 40 * es
    local STATUS_H = 40 * es
    local COUNTER_VGAP = 4 * es
    local COUNTER_H = 34 * es
    local ROOT_W = TICKER_W
    local ROOT_H = (variant == "casing") and TICKER_H or (TICKER_H + COUNTER_VGAP + COUNTER_H)
    local root_x = parent_w - RIGHT_MARGIN - ROOT_W
    local root_y = TOP
    if not finite(root_x) or not finite(root_y) then return nil end
    if root_x < 0 or root_y < 0 then return nil end
    if root_x + ROOT_W > parent_w or root_y + ROOT_H > parent_h then return nil end
    local obj = L.objectives_region(parent_w, parent_h)
    if obj and root_x < obj.w and root_y < obj.h then return nil end
    return {
        valid = true,
        es = es,
        root_x = root_x,
        root_y = root_y,
        root_w = ROOT_W,
        root_h = ROOT_H,
        ticker = { x = 0, y = 0, w = TICKER_W, h = TICKER_H },
        bg = { x = 0, y = 0, w = TICKER_W, h = TICKER_H },
        status = { x = TICKER_W - STATUS_W, y = 0, w = STATUS_W, h = STATUS_H },
        counter_y = TICKER_H + COUNTER_VGAP,
        counter_h = COUNTER_H,
        ticker_font = math.max(12, math.floor(20 * es)),
        counter_font = math.max(10, math.floor(22 * es)),
        cell_pad = 10 * es,
        icon_size = 24 * es,
        icon_gap = 6 * es,
        cell_gap = 3 * es,
    }
end

-- Bottom-anchored E player canvas and compact loadout. The spare canvas above
-- the drawn gauge accommodates conditions without moving its visible footer.
local DOWNS_CONTENT = 32
local DOWNS_RIGHT_PAD = 12
local DOWNS_COLUMN = DOWNS_CONTENT + DOWNS_RIGHT_PAD

-- Recompute from the live dimensions, but build only the requested descriptor.
local function player_rect(w, h, scale)
    local us = uniform_scale(w, h)
    if not us then return nil end
    local e = us * clamp_scale(scale)
    if not finite(e) or e < 0.35 then return nil end
    local rw = 380 * e
    local rh = (84 + 98 + 5 + 54) * e
    local x = w - 40 * e - rw
    local y = h - rh -- visible backdrop flush with the saferect
    if not finite(x) or not finite(y) then return nil end
    if x < 0 or y < 0 then return nil end
    if x + rw > w or y + rh > h then return nil end
    return x, y, rw, rh, e
end

function L.local_player(w, h, scale)
    local x, y, rw, rh, e = player_rect(w, h, scale)
    if not x then return nil end
    return { x = x, y = y, w = rw, h = rh, e = e, downs_column = DOWNS_COLUMN * e, parent_w = w, parent_h = h }
end

-- One 42-unit end cell and the same 2-unit gap as the equipment strip.
-- Extend left rather than taking space from the two measured ammo counters.
function L.local_loadout(w, h, scale, joined)
    local px, py, rw, _, e = player_rect(w, h, scale)
    if not px then return nil end
    local rh = (joined and 80 or 102) * e
    local downs = joined and DOWNS_COLUMN * e or 0
    local x = px - downs
    local y = py + (joined and 106 or 84) * e
    if not finite(x) or not finite(y) then return nil end
    if x < 0 or y < 0 then return nil end
    if x + rw > w or y + rh > h then return nil end
    -- Move space from the left inset into the join. Keep both the existing
    -- counter budget and the right anchor, including when a slot changes.
    return { x = x, y = y, w = rw, h = rh, e = e, joined = joined, downs = downs,
        inset = (joined and 8 or 40) * e, gutter = (joined and 36 or 4) * e, trailing = 14 * e }
end

-- Geometry only: the two faces share an axis, not a fixed canvas coordinate.
-- Temporary equipment rows extend above the join, never through the footer.
function L.local_backdrop(g, used, equipment, bottom)
    if not g or not finite(used) or not equipment or not finite(equipment.x)
        or not finite(equipment.y) or not finite(bottom) then return nil end
    local e = g.e
    local right = equipment.x - g.x
    local extra = g.y - equipment.y
    local upper = g.h - 4 * e
    local footer = extra + upper + 5 * e
    local height = bottom - equipment.y
    local slope, gap = 26 / upper * e, 7 * e
    if used <= 0 or right >= g.w or math.abs(right - used - g.gutter) > .05
        or right - used < upper * slope + gap or extra < 0 or height <= footer then return nil end
    return {
        x = g.x, y = equipment.y, w = g.w + g.downs + 2 * e, h = height, e = e,
        upper = upper, extra = extra, footer = footer, timer_x = right - 4 * e,
        -- Validate against the equipment above, but keep world-coordinate
        -- subtraction (and its rounding error) out of the mesh cache key.
        axis = used + g.gutter / 2, slope = slope, gap = gap, radius = 5 * e, stroke = e,
    }
end

kyohud.hud.layout = L
