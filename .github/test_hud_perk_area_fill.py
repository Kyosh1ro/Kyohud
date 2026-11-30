"""Desired-contract regression: local Maniac and dodge fill the armor area.

TEST ONLY. No production file is modified.

The owned gauge currently draws the Maniac info primitives and the dodge bar as
thin two-pixel strips. This slice pins the desired contract for the owned
overlay while the native leaves keep their lease:

- both Maniac primitives reuse the full armor-track x/y/height, with the
  capacity width driven by total/max and the fill width by current/max
  independently;
- both Maniac primitives are blue with distinct brightness and distinct
  positive sub-1 alpha so the underlying armor stays visible;
- the dodge track/indicator reuse the full armor-track x/y/height, the indicator
  width follows its ratio, and the indicator is a translucent blue;
- every owned overlay layer sits strictly above ``armor_fill`` and strictly
  below ``health_fill`` so the HP ink stays legible;
- the armor geometry/color/alpha/visibility and the overlay primitive
  identities survive a decrease, a zero, an unknown release and the return;
- the actual ``G:apply_info_meter`` / ``G:apply_dodge`` paths are the only
  drivers and the actual ``verify_perk`` is the only certifier: corrupting a
  required primitive makes it return false, restoring it returns true.

The fixture, native relay and source installation are reused from the existing
native-write suite. No test-side verifier, publication seed or expected table is
written here.
"""
import unittest

from test_hud_perk_native_writes import fixture


AREA_SCRIPT = r'''
local P = _P
local G = P._gauge
assert(G ~= nil, "owned player gauge must exist")

local function near(a, b, eps)
    return type(a) == "number" and type(b) == "number"
        and math.abs(a - b) <= (eps or 0.0001)
end

local function props(p)
    local c = p:color() or {}
    return {
        x = p:x(), y = p:y(), w = p:w(), h = p:h(),
        vis = p:visible(), a = p:alpha(),
        r = c.r or 0, g = c.g or 0, b = c.b or 0,
    }
end

local function same_props(a, b)
    return near(a.x, b.x) and near(a.y, b.y)
        and near(a.w, b.w) and near(a.h, b.h)
        and a.vis == b.vis and near(a.a, b.a)
        and near(a.r, b.r) and near(a.g, b.g) and near(a.b, b.b)
end

local track = G._armor_bg
local armor = G.armor_fill
local health = G.health_fill
local info_bg = G._info_meter_bg
local info_fill = G._info_meter_fill
local dodge_bg = G._dodge_bg
local dodge_fill = G._dodge_indicator
assert(track and armor and health,
    "owned armor track and fills must exist")
assert(info_bg and info_fill,
    "owned Maniac info primitives must exist")
assert(dodge_bg and dodge_fill,
    "owned dodge primitives must exist")

local armor_before = props(armor)
local track_before = props(track)

local function check_armor_and_identity(label)
    assert(G.armor_fill == armor,
        label .. ": armor_fill identity must stay stable")
    assert(G._armor_bg == track,
        label .. ": armor track identity must stay stable")
    assert(same_props(props(armor), armor_before),
        label .. ": armor geometry/color/alpha/visibility must be preserved")
    assert(same_props(props(track), track_before),
        label .. ": armor track geometry/color/alpha/visibility must be preserved")
    assert(G._info_meter_bg == info_bg and G._info_meter_fill == info_fill,
        label .. ": Maniac primitive identities must stay stable")
    assert(G._dodge_bg == dodge_bg and G._dodge_indicator == dodge_fill,
        label .. ": dodge primitive identities must stay stable")
end

local function check_full_track(p, ratio, label)
    assert(near(p:x(), track:x()),
        label .. ": x must equal the armor track x")
    assert(near(p:y(), track:y()),
        label .. ": y must equal the armor track y")
    assert(near(p:h(), track:h()),
        label .. ": must span the full armor track height")
    assert(near(p:w(), track:w() * ratio),
        label .. ": width must be the armor track width times its own ratio")
end

local function check_layer(p, label)
    assert(p:layer() > armor:layer(),
        label .. ": layer must sit above armor_fill")
    assert(p:layer() < health:layer(),
        label .. ": layer must sit below health_fill so HP stays legible")
end

local function check_blue(p, label)
    local c = p:color()
    assert(type(c) == "table", label .. ": must expose a color")
    assert(c.b > c.g, label .. ": must be blue family (b > g)")
    assert(c.g > c.r, label .. ": must be blue family (g > r)")
end

-- Positive publication through the actual owned paths.
assert(G:apply_info_meter({known = true, current = .6, total = .8, max = 1}) == true,
    "actual apply_info_meter must accept the positive .6/.8/1 source")
assert(G:apply_dodge(.55, true) == true,
    "actual apply_dodge must accept the positive .55 source")
check_armor_and_identity("positive")

assert(P:verify_perk("maniac") == true,
    "actual P:verify_perk(maniac) must certify the positive Maniac render")
assert(P:verify_perk("dodge") == true,
    "actual P:verify_perk(dodge) must certify the positive dodge render")

check_full_track(info_bg, .8, "maniac capacity")
check_full_track(info_fill, .6, "maniac current")
check_full_track(dodge_bg, 1, "dodge track")
check_full_track(dodge_fill, .55, "dodge indicator")

check_layer(info_bg, "maniac capacity")
check_layer(info_fill, "maniac current")
check_layer(dodge_bg, "dodge track")
check_layer(dodge_fill, "dodge indicator")

check_blue(info_bg, "maniac capacity")
check_blue(info_fill, "maniac current")
check_blue(dodge_fill, "dodge indicator")

local bg_c, fill_c = info_bg:color(), info_fill:color()
assert(math.abs((fill_c.r + fill_c.g + fill_c.b)
    - (bg_c.r + bg_c.g + bg_c.b)) > .1,
    "maniac capacity and current must have distinct brightness")
local bg_a, fill_a = info_bg:alpha(), info_fill:alpha()
assert(bg_a > 0 and bg_a < 1,
    "maniac capacity alpha must be positive and below 1 to preserve armor")
assert(fill_a > 0 and fill_a < 1,
    "maniac current alpha must be positive and below 1 to preserve armor")
assert(math.abs(fill_a - bg_a) > .05,
    "maniac capacity and current must have distinct alpha")
local dodge_a = dodge_fill:alpha()
assert(dodge_a > 0 and dodge_a < 1,
    "dodge indicator alpha must be positive and below 1 (translucent blue)")

-- Decrease: current drops while capacity stays; widths stay independent.
assert(G:apply_info_meter({known = true, current = .2, total = .8, max = 1}) == true,
    "actual apply_info_meter must accept the decreased .2/.8/1 source")
assert(G:apply_dodge(.25, true) == true,
    "actual apply_dodge must accept the decreased .25 source")
check_armor_and_identity("decrease")
assert(near(info_bg:w(), track:w() * .8),
    "decrease: capacity width must track total/max independently")
assert(near(info_fill:w(), track:w() * .2),
    "decrease: current width must track current/max independently")
assert(info_fill:w() < info_bg:w(),
    "decrease: current/max fill must be narrower than the total/max capacity")
assert(near(dodge_fill:w(), track:w() * .25),
    "decrease: dodge width must track its own ratio")

-- Zero release: both channels hide and collapse while the armor stays intact.
assert(G:apply_info_meter({known = true, current = 0, total = 0, max = 1}) == true,
    "actual apply_info_meter must accept the zero source")
assert(G:apply_dodge(0) == true,
    "actual apply_dodge must accept the zero ratio")
check_armor_and_identity("zero")
assert(info_bg:visible() == false and info_fill:visible() == false,
    "zero Maniac source must hide both info primitives")
assert(near(info_bg:w(), 0) and near(info_fill:w(), 0),
    "zero Maniac source must collapse both info widths")
assert(dodge_bg:visible() == false and dodge_fill:visible() == false,
    "zero dodge ratio must hide both dodge primitives")

-- Unknown release: the actual release paths clear the owned publications.
assert(G:apply_info_meter(nil) == true,
    "actual apply_info_meter(nil) must release the Maniac publication")
assert(G:apply_dodge(nil) == true,
    "actual apply_dodge(nil) must release the dodge bar")
check_armor_and_identity("unknown release")
assert(G._info_meter_publication == nil,
    "unknown Maniac release must clear the owned publication")
assert(dodge_bg:visible() == false and dodge_fill:visible() == false,
    "unknown dodge release must keep the owned bar hidden")

-- Return: the same primitives render the full area again.
assert(G:apply_info_meter({known = true, current = .6, total = .8, max = 1}) == true,
    "actual apply_info_meter must re-accept the returning source")
assert(G:apply_dodge(.55, true) == true,
    "actual apply_dodge must re-accept the returning ratio")
check_armor_and_identity("return")
check_full_track(info_bg, .8, "returned maniac capacity")
check_full_track(info_fill, .6, "returned maniac current")
check_full_track(dodge_fill, .55, "returned dodge indicator")
assert(P:verify_perk("maniac") == true and P:verify_perk("dodge") == true,
    "the returned full-area render must recertify on the actual verifier")

-- Corruption must fail the actual targeted verifier; restoration must pass.
local function corrupt(p, label)
    local before = props(p)
    p:set_shape(before.x + 3, before.y, before.w, before.h)
    assert(not near(p:x(), before.x),
        "corruption must actually move the " .. label .. " primitive")
    return before
end

local function restore(p, before, label)
    p:set_shape(before.x, before.y, before.w, before.h)
    assert(near(p:x(), before.x) and near(p:y(), before.y)
        and near(p:w(), before.w) and near(p:h(), before.h),
        "restoration must exactly restore the " .. label .. " geometry")
end

local maniac_before = corrupt(info_fill, "maniac current")
assert(P:verify_perk("maniac") == false,
    "actual P:verify_perk(maniac) must reject the corrupted current primitive")
assert(G:verify_perk("maniac") == false,
    "actual G:verify_perk(maniac) must reject the corrupted current primitive")
restore(info_fill, maniac_before, "maniac current")
assert(G._info_meter_fill == info_fill,
    "maniac current identity must stay stable across corruption")
assert(P:verify_perk("maniac") == true and G:verify_perk("maniac") == true,
    "restoring the maniac current primitive must recertify")

local dodge_before = corrupt(dodge_fill, "dodge indicator")
assert(P:verify_perk("dodge") == false,
    "actual P:verify_perk(dodge) must reject the corrupted indicator")
assert(G:verify_perk("dodge") == false,
    "actual G:verify_perk(dodge) must reject the corrupted indicator")
restore(dodge_fill, dodge_before, "dodge indicator")
assert(G._dodge_indicator == dodge_fill,
    "dodge indicator identity must stay stable across corruption")
assert(P:verify_perk("dodge") == true and G:verify_perk("dodge") == true,
    "restoring the dodge indicator must recertify")
'''


SCALE_SCRIPT = r'''
local P = _P
local G = P._gauge
local track = G._armor_bg
assert(track ~= nil, "owned armor track must exist")

local function near(a, b)
    return type(a) == "number" and type(b) == "number"
        and math.abs(a - b) <= 0.0001
end

assert(G:apply_info_meter({known = true, current = .6, total = .8, max = 1}) == true,
    "actual apply_info_meter must accept the scaled source")
assert(G:apply_dodge(.55, true) == true,
    "actual apply_dodge must accept the scaled ratio")

assert(near(G._info_meter_bg:h(), track:h()),
    "scaled maniac capacity must span the armor track height")
assert(near(G._info_meter_fill:h(), track:h()),
    "scaled maniac current must span the armor track height")
assert(near(G._dodge_bg:h(), track:h()),
    "scaled dodge track must span the armor track height")
assert(near(G._dodge_indicator:h(), track:h()),
    "scaled dodge indicator must span the armor track height")
assert(near(G._info_meter_bg:w(), track:w() * .8),
    "scaled maniac capacity width must track total/max")
assert(near(G._info_meter_fill:w(), track:w() * .6),
    "scaled maniac current width must track current/max")
assert(near(G._dodge_indicator:w(), track:w() * .55),
    "scaled dodge width must track its ratio")
'''


INFO_METER_PERF_SCRIPT = r'''
local P = _P
local G = P._gauge
assert(G ~= nil, "owned player gauge must exist")

local bg = G._info_meter_bg
local fill = G._info_meter_fill
assert(bg ~= nil and fill ~= nil,
    "owned Maniac info primitives must exist")

local SRC = {known = true, current = .6, total = .8, max = 1}
local SETTERS = {"set_shape", "set_visible", "set_color", "set_alpha", "set_layer"}
local counters = {bg = {total = 0}, fill = {total = 0}}

local function reset()
    for _, key in ipairs({"bg", "fill"}) do
        counters[key].total = 0
        for _, name in ipairs(SETTERS) do counters[key][name] = 0 end
    end
end

local function wrap(p, key, label)
    for _, name in ipairs(SETTERS) do
        local raw = p[name]
        assert(type(raw) == "function", label .. " must expose " .. name)
        p[name] = function(self, ...)
            counters[key].total = counters[key].total + 1
            counters[key][name] = counters[key][name] + 1
            return raw(self, ...)
        end
    end
end

local function detail()
    local parts = {}
    for _, key in ipairs({"bg", "fill"}) do
        for _, name in ipairs(SETTERS) do
            if counters[key][name] > 0 then
                parts[#parts + 1] = key .. "." .. name .. "=" .. counters[key][name]
            end
        end
    end
    return table.concat(parts, ", ")
end

local function require_zero(label)
    assert(counters.bg.total == 0 and counters.fill.total == 0,
        label .. ": identical source must issue zero setters (" .. detail() .. ")")
end

local function repeat_stable(label)
    reset()
    for i = 1, 10 do
        assert(G:apply_info_meter(SRC) == true,
            label .. " repeat " .. i .. " must succeed")
    end
    require_zero(label)
end

reset()
wrap(bg, "bg", "info bg")
wrap(fill, "fill", "info fill")

assert(G:apply_info_meter(SRC) == true,
    "the settled positive source must apply")
assert(P:verify_perk("maniac") == true,
    "the settled positive Maniac render must verify")

reset()
for i = 1, 10 do
    assert(G:apply_info_meter(SRC) == true,
        "identical source apply " .. i .. " must succeed")
end
require_zero("identical repeats")

local sx, sy, sw, sh = bg:x(), bg:y(), bg:w(), bg:h()
bg:set_shape(sx + 3, sy, sw, sh)
assert(P:verify_perk("maniac") == false and G:verify_perk("maniac") == false,
    "actual verifier must reject the corrupted info bg shape")
reset()
assert(G:apply_info_meter(SRC) == true,
    "the same source must repair the corrupted info bg shape")
assert(P:verify_perk("maniac") == true and G:verify_perk("maniac") == true,
    "the repaired info bg shape must recertify")
repeat_stable("shape repair")

local a = fill:alpha()
fill:set_alpha(a > .5 and a - .2 or a + .2)
assert(P:verify_perk("maniac") == false and G:verify_perk("maniac") == false,
    "actual verifier must reject the corrupted info fill alpha")
reset()
assert(G:apply_info_meter(SRC) == true,
    "the same source must repair the corrupted info fill alpha")
assert(P:verify_perk("maniac") == true and G:verify_perk("maniac") == true,
    "the repaired info fill alpha must recertify")
repeat_stable("alpha repair")

local owned_parent = fill:parent()
fill._parent = _G.panel_double
assert(P:verify_perk("maniac") == false and G:verify_perk("maniac") == false,
    "actual verifier must reject a reparented info fill")
fill._parent = owned_parent
assert(P:verify_perk("maniac") == true and G:verify_perk("maniac") == true,
    "restoring the owned parent must recertify")
repeat_stable("ownership restore")
'''


class PerkAreaFillContractTests(unittest.TestCase):
    def test_maniac_and_dodge_full_area_lifecycle(self):
        lua = fixture()
        lua.execute(AREA_SCRIPT)

    def test_full_area_follows_hud_scale(self):
        for scale in ("0.95", "1", "1.05"):
            with self.subTest(scale=scale):
                lua = fixture(
                    before="kyohud.settings.hud_scale = " + scale)
                lua.execute(SCALE_SCRIPT)

    def test_identical_info_source_is_setter_free_and_repairable(self):
        lua = fixture()
        lua.execute(INFO_METER_PERF_SCRIPT)


if __name__ == "__main__":
    unittest.main()
