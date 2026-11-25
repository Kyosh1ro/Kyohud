"""RED -- absorption as a four-sided outline over armor + health prefixes.

Scope: bounded gauge component test only. No production, runtime integration,
native masks or old-test edits in this pass.

Desired contract (intentionally not implemented yet):
  instance._absorb_armor                 -- preserved TOP edge of the armor box
  instance._absorb_armor_outline         -- named edges .top/.bottom/.left/.right
  instance._absorb_health[i]             -- preserved TOP edge of segment i
  instance._absorb_health_outline[i]     -- named edges .top/.bottom/.left/.right

The absorbed-prefix rectangle is drawn from the LEFT inside each relevant bar:
  * armor amount is allocated first, then residual health;
  * armor box is _armor_bg / armor_fill (26*e high), never the health inner box;
  * residual health maps FROM 0 through the real segment ratios/gaps;
  * each outline stroke is min(2*e, prefix width, prefix height), so no edge
    can become a full cyan fill;
  * health outline edges are health_fill children, like the existing strips.

Two compact phases:
  1. armor-only 25% absorption -> armor outline covers [0, .25 * armor_bg.w],
     all health absorption hidden;
  2. HP overflow -> armor fully outlined and health prefix starts at the first
     segment left edge; later uncovered segments stay hidden.

The existing primitive assertions (armor LEFT/TOP/width, health TOP/left and
from-zero visibility) run before the new-outline presence assertion so a RED
failure points first at the intended geometry change, then at missing named
edges. ``verify`` must accept the positive render, reject a corrupted actual
edge, and accept exact restoration after rerender.

Reuses the real path fixture from test_hud_gauge._lua; no shared fixture copy.
"""

import unittest

from test_hud_gauge import _lua

OUTLINE_SCRIPT = r'''
local G = kyohud.hud.gauge
local parent = _G.panel_double
local e = _KY_scale
local RATIOS = {0.3, 0.2, 0.25, 0.25}
local EPS = 1e-9

local inst = G.new(parent, "absorption_outline_" .. tostring(e))
inst:set_geometry(0, 0, 440 * e, 42 * e)

local function geom(p)
    return {x = p:x(), y = p:y(), w = p:w(), h = p:h()}
end

local function close(a, b, delta)
    delta = delta or 0.01
    return math.abs(a - b) <= delta
end

local function same_geom(a, b, delta)
    if not (a and b) then return false end
    return close(a.x, b.x, delta) and close(a.y, b.y, delta)
        and close(a.w, b.w, delta) and close(a.h, b.h, delta)
end

local function stroke_for(box)
    return math.min(2 * e, box.w, box.h)
end

local function expected_edges(box)
    local s = stroke_for(box)
    return {
        stroke = s,
        top = {x = box.x, y = box.y, w = box.w, h = s},
        bottom = {x = box.x, y = box.y + box.h - s, w = box.w, h = s},
        left = {x = box.x, y = box.y, w = s, h = box.h},
        right = {x = box.x + box.w - s, y = box.y, w = s, h = box.h},
    }
end

local function capture_edges(container)
    if type(container) ~= "table" then return nil end
    local top, bottom, left, right =
        container.top, container.bottom, container.left, container.right
    if not (top and bottom and left and right) then return nil end
    if not (alive(top) and alive(bottom) and alive(left) and alive(right)) then
        return nil
    end
    return {
        top = geom(top), bottom = geom(bottom),
        left = geom(left), right = geom(right),
        top_visible = top:visible(), bottom_visible = bottom:visible(),
        left_visible = left:visible(), right_visible = right:visible(),
        top_parent = top:parent(), bottom_parent = bottom:parent(),
        left_parent = left:parent(), right_parent = right:parent(),
        top_layer = top:layer(), bottom_layer = bottom:layer(),
        left_layer = left:layer(), right_layer = right:layer(),
    }
end

local function on_parent(edges, expected_parent)
    return edges ~= nil
        and edges.top_parent == expected_parent
        and edges.bottom_parent == expected_parent
        and edges.left_parent == expected_parent
        and edges.right_parent == expected_parent
end

local function above_layer(edges, fill)
    if edges == nil then return false end
    local fl = fill:layer()
    return edges.top_layer >= fl and edges.bottom_layer >= fl
        and edges.left_layer >= fl and edges.right_layer >= fl
end

local function all_visible(edges)
    return edges ~= nil and edges.top_visible and edges.bottom_visible
        and edges.left_visible and edges.right_visible
end

local function all_hidden(edges)
    return edges ~= nil and not edges.top_visible
        and not edges.bottom_visible and not edges.left_visible
        and not edges.right_visible
end

local function matches_edges(actual, expected)
    if actual == nil or expected == nil then return false end
    return same_geom(actual.top, expected.top)
        and same_geom(actual.bottom, expected.bottom)
        and same_geom(actual.left, expected.left)
        and same_geom(actual.right, expected.right)
end

-- Phase 1: armor receives 25 of 100, residual health is exactly zero.
local HP_A = {current = 100, total = 100, ratio = 1.0, valid = true, provenance = "local"}
local AR_A = {current = 100, total = 100, ratio = 1.0, valid = true, provenance = "local"}
local ABS_A = {absorption = {known = true, amount = 25}}

inst:render(HP_A, AR_A, "percentage", 10, nil, ABS_A)
_A_verify = inst:verify()
_A_armor_bg = geom(inst._armor_bg)
_A_armor_fill = geom(inst.armor_fill)
_A_absorb_armor = geom(inst._absorb_armor)
_A_absorb_armor_visible = inst._absorb_armor:visible()
_A_armor_box = {
    x = _A_armor_bg.x,
    y = _A_armor_bg.y,
    w = _A_armor_bg.w * 0.25,
    h = _A_armor_bg.h,
}
_A_expected = expected_edges(_A_armor_box)
_A_top_left_anchored = close(_A_absorb_armor.x, _A_armor_bg.x)
_A_top_top_anchored = close(_A_absorb_armor.y, _A_armor_bg.y)
_A_top_quarter_width = close(_A_absorb_armor.w, _A_armor_bg.w * 0.25)
_A_top_matches_expected = same_geom(_A_absorb_armor, _A_expected.top)
_A_top_above_fill = inst._absorb_armor:layer() >= inst.armor_fill:layer()
_A_outline = capture_edges(inst._absorb_armor_outline)
_A_outline_present = _A_outline ~= nil
_A_outline_on_root = on_parent(_A_outline, inst.root)
_A_outline_above_fill = above_layer(_A_outline, inst.armor_fill)
_A_outline_visible = all_visible(_A_outline)
_A_outline_matches = matches_edges(_A_outline, _A_expected)
_A_top_matches_outline_top = _A_outline ~= nil
    and same_geom(_A_absorb_armor, _A_outline.top)

_A_health_existing_hidden = true
for i = 1, 4 do
    if inst._absorb_health[i]:visible() then
        _A_health_existing_hidden = false
    end
end
_A_health_outline_hidden = type(inst._absorb_health_outline) == "table"
if _A_health_outline_hidden then
    for i = 1, 4 do
        local oe = capture_edges(inst._absorb_health_outline[i])
        if oe == nil or not all_hidden(oe) then
            _A_health_outline_hidden = false
        end
    end
end

-- Absorption must not borrow from debt, info or dodge channels.
local ABS_A_WITH_OTHERS = {
    absorption = {known = true, amount = 25},
    delayed_damage = {known = true, amount = 50},
    info_meter = {known = true, current = 10, total = 20, max = 40},
    custom_radial = {known = true, current = 10, total = 100, ratio = 0.1},
}
inst:render(HP_A, AR_A, "percentage", 10, nil, ABS_A_WITH_OTHERS)
_OTHERS_verify = inst:verify()
_OTHERS_outline = capture_edges(inst._absorb_armor_outline)
_OTHERS_matches = matches_edges(_OTHERS_outline, _A_expected)
_OTHERS_top_matches = _OTHERS_outline ~= nil
    and same_geom(geom(inst._absorb_armor), _A_expected.top)
_OTHERS_health_existing_hidden = true
for i = 1, 4 do
    if inst._absorb_health[i]:visible() then
        _OTHERS_health_existing_hidden = false
    end
end

-- Phase 2: 100 absorption with 40 armor -> armor full, health prefix 0..0.6.
local HP_B = {current = 100, total = 100, ratio = 1.0, valid = true, provenance = "local"}
local AR_B = {current = 40, total = 40, ratio = 1.0, valid = true, provenance = "local"}
local ABS_B = {absorption = {known = true, amount = 100}}
local HEALTH_FRACTION = 0.6

inst:render(HP_B, AR_B, "percentage", 10, nil, ABS_B)
_B_verify = inst:verify()
_B_armor_bg = geom(inst._armor_bg)
_B_armor_fill = geom(inst.armor_fill)
_B_absorb_armor = geom(inst._absorb_armor)
_B_armor_box = {
    x = _B_armor_bg.x,
    y = _B_armor_bg.y,
    w = _B_armor_bg.w,
    h = _B_armor_bg.h,
}
_B_expected = expected_edges(_B_armor_box)
_B_outline = capture_edges(inst._absorb_armor_outline)
_B_outline_present = _B_outline ~= nil
_B_outline_on_root = on_parent(_B_outline, inst.root)
_B_outline_above_fill = above_layer(_B_outline, inst.armor_fill)
_B_outline_visible = all_visible(_B_outline)
_B_outline_matches = matches_edges(_B_outline, _B_expected)
_B_top_matches_expected = same_geom(_B_absorb_armor, _B_expected.top)
_B_armor_full = close(_B_armor_box.w, _B_armor_bg.w)

_B_health = {}
local cursor = 0
for i = 1, 4 do
    local seg = inst.health_segments[i]
    local bg = geom(seg.background)
    local lo = cursor
    local b = math.max(0, math.min(1, (HEALTH_FRACTION - lo) / RATIOS[i]))
    local visible = b > EPS
    local box = {x = bg.x, y = bg.y, w = bg.w * b, h = bg.h}
    local expected = visible and expected_edges(box) or nil
    local existing = inst._absorb_health[i]
    local oe = capture_edges(inst._absorb_health_outline
        and inst._absorb_health_outline[i])
    _B_health[i] = {
        bg = bg,
        expected_box = box,
        expected = expected,
        expected_visible = visible,
        existing_visible = existing:visible(),
        existing_geom = geom(existing),
        existing_on_fill = existing:parent() == inst.health_fill,
        existing_matches_top = expected ~= nil
            and same_geom(geom(existing), expected.top),
        outline = oe,
        outline_present = oe ~= nil,
        outline_on_fill = on_parent(oe, inst.health_fill),
        outline_above_fill = above_layer(oe, seg.fill),
        outline_visible = all_visible(oe),
        outline_hidden = all_hidden(oe),
        outline_matches = expected ~= nil and matches_edges(oe, expected),
    }
    cursor = lo + RATIOS[i]
end

local health_outlines_present = type(inst._absorb_health_outline) == "table"
if health_outlines_present then
    for i = 1, 4 do
        health_outlines_present = health_outlines_present
            and capture_edges(inst._absorb_health_outline[i]) ~= nil
    end
end

-- Re-render phase 1 after phase 2 so any lazily created health outline edges
-- are observed in their required hidden state before the presence checkpoint.
inst:render(HP_A, AR_A, "percentage", 10, nil, ABS_A)
_A_outline = capture_edges(inst._absorb_armor_outline)
_A_outline_present = _A_outline ~= nil
_A_outline_on_root = on_parent(_A_outline, inst.root)
_A_outline_above_fill = above_layer(_A_outline, inst.armor_fill)
_A_outline_visible = all_visible(_A_outline)
_A_outline_matches = matches_edges(_A_outline, _A_expected)
_A_top_matches_outline_top = _A_outline ~= nil
    and same_geom(geom(inst._absorb_armor), _A_outline.top)
_A_health_outline_hidden = type(inst._absorb_health_outline) == "table"
if _A_health_outline_hidden then
    for i = 1, 4 do
        local oe = capture_edges(inst._absorb_health_outline[i])
        if oe == nil or not all_hidden(oe) then
            _A_health_outline_hidden = false
        end
    end
end

_outline_present = _A_outline_present and _B_outline_present
    and health_outlines_present
if not _outline_present then return end

-- verify must reject a corrupted actual edge and accept exact restoration.
_A_verify_again = inst:verify()
inst._absorb_armor:set_shape(
    inst._absorb_armor:x() + 5 * e,
    inst._absorb_armor:y(),
    inst._absorb_armor:w(),
    inst._absorb_armor:h())
_C_bad_existing_verify = inst:verify()
inst:render(HP_A, AR_A, "percentage", 10, nil, ABS_A)
_C_existing_restored_verify = inst:verify()
_C_existing_restored_geom = same_geom(geom(inst._absorb_armor),
    _A_expected.top)

local bottom = inst._absorb_armor_outline.bottom
bottom:set_shape(bottom:x(), bottom:y() + 5 * e, bottom:w(), bottom:h())
_C_bad_outline_verify = inst:verify()
inst:render(HP_A, AR_A, "percentage", 10, nil, ABS_A)
_C_outline_restored_verify = inst:verify()
_C_outline_restored_geom = same_geom(geom(inst._absorb_armor_outline.bottom),
    _A_expected.bottom)

local function absorption_family_hidden()
    if inst._absorb_armor:visible() then return false end
    local ao = capture_edges(inst._absorb_armor_outline)
    if ao == nil or not all_hidden(ao) then return false end
    for i = 1, 4 do
        if inst._absorb_health[i]:visible() then return false end
        local oe = capture_edges(inst._absorb_health_outline
            and inst._absorb_health_outline[i])
        if oe == nil or not all_hidden(oe) then return false end
    end
    return true
end

inst:render(HP_A, AR_A, "percentage", 10, nil,
    {absorption = {known = true, amount = 0}})
_Z_verify = inst:verify()
_Z_all_hidden = absorption_family_hidden()

inst:render(HP_A, AR_A, "percentage", 10, nil,
    {absorption = {known = false, amount = 100}})
_U_verify = inst:verify()
_U_all_hidden = absorption_family_hidden()
'''


def _f(value):
    return f"{float(value):.3f}"


def _geom_str(value):
    return (f"(x={_f(value.x)}, y={_f(value.y)}, "
            f"w={_f(value.w)}, h={_f(value.h)})")


def _same_geom(a, b, delta=0.01):
    return all(abs(float(getattr(a, key)) - float(getattr(b, key))) <= delta
               for key in ("x", "y", "w", "h"))


class GaugeAbsorptionOutlineTests(unittest.TestCase):
    """LEFT-anchored four-sided cyan outline over armor and HP prefixes."""

    def _assert_edges(self, actual, expected, label, scale):
        for name in ("top", "bottom", "left", "right"):
            self.assertTrue(
                _same_geom(actual[name], expected[name]),
                f"scale {scale}: {label}.{name} expected "
                f"{_geom_str(expected[name])} got {_geom_str(actual[name])}")

    def _assert_outline_not_fill(self, edges, box, stroke, label, scale):
        s = float(stroke)
        bw, bh = float(box.w), float(box.h)
        self.assertGreater(s, 0.0,
            f"scale {scale}: {label} stroke must be positive")
        self.assertLessEqual(s, 2 * scale + 0.01,
            f"scale {scale}: {label} stroke must not exceed 2*e")
        self.assertLess(s, bw,
            f"scale {scale}: {label} stroke must be thinner than the prefix")
        self.assertLess(s, bh,
            f"scale {scale}: {label} stroke must be thinner than the bar")
        self.assertAlmostEqual(float(edges.top.h), s, delta=0.01,
            msg=f"scale {scale}: {label} top edge thickness")
        self.assertAlmostEqual(float(edges.bottom.h), s, delta=0.01,
            msg=f"scale {scale}: {label} bottom edge thickness")
        self.assertAlmostEqual(float(edges.left.w), s, delta=0.01,
            msg=f"scale {scale}: {label} left edge thickness")
        self.assertAlmostEqual(float(edges.right.w), s, delta=0.01,
            msg=f"scale {scale}: {label} right edge thickness")
        area = 2 * s * bw + 2 * s * bh - 4 * s * s
        self.assertLess(area, bw * bh,
            f"scale {scale}: {label} four edges must not fill the prefix box")

    def test_absorption_outline_transition(self):
        for scale in (1.0, 0.672):
            with self.subTest(scale=scale):
                lua, ok = _lua()
                self.assertTrue(ok, "RED: lua/hud/components/gauge.lua must exist")
                if not ok:
                    return

                lua.globals()._KY_scale = scale
                lua.execute(OUTLINE_SCRIPT)
                g = lua.globals()

                # --- existing armor primitive: LEFT/TOP edge of the prefix ---
                self.assertTrue(bool(g._A_verify),
                    f"scale {scale}: positive armor absorption render must verify")
                self.assertTrue(bool(g._A_absorb_armor_visible),
                    f"scale {scale}: armor absorption must be visible")
                self.assertTrue(bool(g._A_top_left_anchored),
                    f"scale {scale}: _absorb_armor must start at _armor_bg left")
                self.assertTrue(bool(g._A_top_top_anchored),
                    f"scale {scale}: _absorb_armor must sit at _armor_bg top")
                self.assertTrue(bool(g._A_top_quarter_width),
                    f"scale {scale}: _absorb_armor must cover 25% of _armor_bg")
                self.assertTrue(bool(g._A_top_matches_expected),
                    f"scale {scale}: _absorb_armor must be the prefix TOP edge")
                self.assertTrue(bool(g._A_top_above_fill),
                    f"scale {scale}: _absorb_armor must layer above armor_fill")
                self.assertAlmostEqual(float(g._A_armor_bg.h), 26 * scale,
                    delta=0.01,
                    msg=f"scale {scale}: armor box must be 26*e high")
                self.assertTrue(bool(g._A_health_existing_hidden),
                    f"scale {scale}: armor-only absorption must hide health strips")

                # --- existing health primitives: TOP edges mapped FROM 0 ---
                self.assertTrue(bool(g._B_verify),
                    f"scale {scale}: positive HP-overflow render must verify")
                self.assertAlmostEqual(float(g._B_armor_bg.h), 26 * scale,
                    delta=0.01,
                    msg=f"scale {scale}: HP-overflow armor box must be 26*e high")
                self.assertTrue(bool(g._B_top_matches_expected),
                    f"scale {scale}: full armor absorption must be its TOP edge")
                self.assertTrue(bool(g._B_armor_full),
                    f"scale {scale}: HP overflow must fully outline armor")
                for i in range(1, 5):
                    seg = g._B_health[i]
                    self.assertEqual(bool(seg.existing_visible),
                        bool(seg.expected_visible),
                        f"scale {scale}: health strip {i} FROM-0 visibility")
                    if seg.expected_visible:
                        self.assertTrue(bool(seg.existing_on_fill),
                            f"scale {scale}: health strip {i} must stay on "
                            f"health_fill")
                        self.assertTrue(bool(seg.existing_matches_top),
                            f"scale {scale}: _absorb_health[{i}] must be the "
                            f"segment TOP edge")
                seg1 = g._B_health[1]
                self.assertAlmostEqual(float(seg1.existing_geom.x),
                    float(seg1.bg.x), delta=0.01,
                    msg=f"scale {scale}: HP prefix must begin at first segment left")
                self.assertAlmostEqual(float(seg1.existing_geom.w),
                    float(seg1.bg.w), delta=0.01,
                    msg=f"scale {scale}: first health segment must be fully covered")
                self.assertFalse(bool(g._B_health[4].expected_visible),
                    f"scale {scale}: later uncovered segment 4 must be hidden")
                self.assertFalse(bool(g._B_health[4].existing_visible),
                    f"scale {scale}: _absorb_health[4] must stay hidden")

                # --- new named edges now become the RED checkpoint ---
                self.assertTrue(bool(g._A_outline_present),
                    "RED: missing _absorb_armor_outline with named "
                    "top/bottom/left/right edges")
                self.assertTrue(bool(g._B_outline_present),
                    "RED: missing _absorb_armor_outline on HP overflow")
                for i in range(1, 5):
                    self.assertTrue(bool(g._B_health[i].outline_present),
                        f"RED: missing _absorb_health_outline[{i}] named edges")

                # --- phase 1: exact four-edge armor prefix ---
                self.assertTrue(bool(g._A_outline_on_root),
                    f"scale {scale}: armor outline must stay on root")
                self.assertTrue(bool(g._A_outline_visible),
                    f"scale {scale}: armor outline edges must be visible")
                self.assertTrue(bool(g._A_outline_above_fill),
                    f"scale {scale}: armor outline must layer above armor_fill")
                self.assertTrue(bool(g._A_top_matches_outline_top),
                    f"scale {scale}: preserved _absorb_armor must equal "
                    f"outline.top")
                self.assertTrue(bool(g._A_outline_matches),
                    f"scale {scale}: armor outline must form the exact prefix box")
                self._assert_edges(g._A_outline, g._A_expected,
                    "armor-outline", scale)
                self._assert_outline_not_fill(g._A_outline, g._A_armor_box,
                    g._A_expected.stroke, "armor-outline", scale)
                self.assertTrue(bool(g._A_health_outline_hidden),
                    f"scale {scale}: armor-only absorption must hide health "
                    f"outline edges")

                # --- phase 2: full armor then health prefix from zero ---
                self.assertTrue(bool(g._B_outline_on_root),
                    f"scale {scale}: overflow armor outline must stay on root")
                self.assertTrue(bool(g._B_outline_visible),
                    f"scale {scale}: overflow armor outline must be visible")
                self.assertTrue(bool(g._B_outline_above_fill),
                    f"scale {scale}: overflow armor outline must layer above fill")
                self.assertTrue(bool(g._B_outline_matches),
                    f"scale {scale}: overflow armor outline must cover the bar")
                self._assert_edges(g._B_outline, g._B_expected,
                    "armor-full-outline", scale)
                self._assert_outline_not_fill(g._B_outline, g._B_armor_box,
                    g._B_expected.stroke, "armor-full-outline", scale)
                for i in range(1, 5):
                    seg = g._B_health[i]
                    if seg.expected_visible:
                        self.assertTrue(bool(seg.outline_visible),
                            f"scale {scale}: health outline {i} must be visible")
                        self.assertTrue(bool(seg.outline_on_fill),
                            f"scale {scale}: health outline {i} must be a "
                            f"health_fill child")
                        self.assertTrue(bool(seg.outline_above_fill),
                            f"scale {scale}: health outline {i} must layer above "
                            f"the segment fill")
                        self.assertTrue(bool(seg.outline_matches),
                            f"scale {scale}: health outline {i} must form the "
                            f"exact prefix box")
                        self._assert_edges(seg.outline, seg.expected,
                            f"health-outline[{i}]", scale)
                        self._assert_outline_not_fill(seg.outline,
                            seg.expected_box, seg.expected.stroke,
                            f"health-outline[{i}]", scale)
                    else:
                        self.assertTrue(bool(seg.outline_hidden),
                            f"scale {scale}: health outline {i} outside the "
                            f"prefix must be hidden")

                # --- absorption is independent from debt/info/dodge ---
                self.assertTrue(bool(g._OTHERS_verify),
                    f"scale {scale}: absorption with other channels must verify")
                self.assertTrue(bool(g._OTHERS_matches),
                    f"scale {scale}: debt/info/dodge must not move the armor "
                    f"outline")
                self.assertTrue(bool(g._OTHERS_top_matches),
                    f"scale {scale}: debt/info/dodge must not move the top edge")
                self.assertTrue(bool(g._OTHERS_health_existing_hidden),
                    f"scale {scale}: other channels must not invent health "
                    f"absorption at zero residual")

                # --- verify rejects corrupt edges and accepts restoration ---
                self.assertTrue(bool(g._A_verify_again),
                    f"scale {scale}: rerendered positive outline must verify")
                self.assertFalse(bool(g._C_bad_existing_verify),
                    f"scale {scale}: verify must reject a corrupted preserved "
                    f"top edge")
                self.assertTrue(bool(g._C_existing_restored_verify),
                    f"scale {scale}: verify must accept the restored top edge")
                self.assertTrue(bool(g._C_existing_restored_geom),
                    f"scale {scale}: restored top edge geometry must be exact")
                self.assertFalse(bool(g._C_bad_outline_verify),
                    f"scale {scale}: verify must reject a corrupted outline "
                    f"bottom edge")
                self.assertTrue(bool(g._C_outline_restored_verify),
                    f"scale {scale}: verify must accept the restored outline")
                self.assertTrue(bool(g._C_outline_restored_geom),
                    f"scale {scale}: restored bottom edge geometry must be exact")

                # --- compact zero/unknown hide transition ---
                self.assertTrue(bool(g._Z_verify),
                    f"scale {scale}: zero absorption render must verify")
                self.assertTrue(bool(g._Z_all_hidden),
                    f"scale {scale}: zero absorption must hide every edge")
                self.assertTrue(bool(g._U_verify),
                    f"scale {scale}: unknown absorption render must verify")
                self.assertTrue(bool(g._U_all_hidden),
                    f"scale {scale}: unknown absorption must hide every edge")


if __name__ == "__main__":
    unittest.main()
