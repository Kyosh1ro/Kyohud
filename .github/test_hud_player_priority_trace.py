"""Direct observation of native-priority overlap provenance behavior.

The opt-in Stoic priority trace was stripped from production; GEOMETRY remains
here only because test_hud_crew_conflict_recovery imports it. The runtime
priority pass still attributes the first native blocker: a visible native
radial_absorb_shield_active leaf overlapping the owned player union hides the
owned block and restores the exact .65/.85 delayed leaves; stable frames keep
the fallback; recovery reacquires the same primitives; unknown
visibility/alpha/geometry/player-union keep the native fallback.
"""
import unittest

from test_hud_player import _lua
from test_hud_player_delayed_replacement import PRELIM, SETUP

GEOMETRY = r'''
local function bounds_in_common(panel)
    local COMMON = RT._parent_panel
    if not panel or not alive(panel) or not COMMON or not alive(COMMON) then
        return nil
    end
    if panel == COMMON then
        return {x = 0, y = 0, w = panel:w(), h = panel:h()}
    end
    local ox, oy = 0, 0
    local current = panel
    for _ = 1, 6 do
        ox = ox + current:x()
        oy = oy + current:y()
        local parent = current:parent()
        if not parent then return nil end
        if parent == COMMON then
            return {x = ox, y = oy, w = panel:w(), h = panel:h()}
        end
        current = parent
    end
    return nil
end

local function chain_visible(panel)
    if not panel or not alive(panel) then return false end
    local current = panel
    for _ = 1, 6 do
        if current:visible() ~= true then return false end
        local parent = current:parent()
        if not parent then return true end
        current = parent
    end
    return true
end

local function chain_alpha(panel)
    if not panel or not alive(panel) then return 0 end
    local cumulative = 1
    local current = panel
    for _ = 1, 6 do
        local alpha = current:alpha()
        if type(alpha) ~= "number" or alpha ~= alpha then return nil end
        if alpha <= 0 then return 0 end
        cumulative = cumulative * alpha
        local parent = current:parent()
        if not parent then break end
        current = parent
    end
    return cumulative
end

local function union_bounds(P)
    local union
    local function add(prim, text_only)
        if not prim or not alive(prim) then return end
        if chain_visible(prim) ~= true then return end
        local alpha = chain_alpha(prim)
        if alpha == nil or alpha <= 0 then return end
        if text_only then
            local ok, text = pcall(function() return prim:text() end)
            if not ok or type(text) ~= "string" or text == "" then return end
        end
        local bounds = bounds_in_common(prim)
        if not bounds then return end
        if not union then
            union = {x = bounds.x, y = bounds.y, w = bounds.w, h = bounds.h}
        else
            local x1 = math.min(union.x, bounds.x)
            local y1 = math.min(union.y, bounds.y)
            local x2 = math.max(union.x + union.w, bounds.x + bounds.w)
            local y2 = math.max(union.y + union.h, bounds.y + bounds.h)
            union = {x = x1, y = y1, w = x2 - x1, h = y2 - y1}
        end
    end
    add(P._gauge and P._gauge.root)
    for _, fname in ipairs({"_downs_bg", "_downs_text", "_downs_icon",
        "_condition_text"}) do
        add(P[fname], fname == "_condition_text")
    end
    return union
end

local function export_bounds(prefix, bounds)
    if not bounds then
        _G[prefix .. "_MISSING"] = true
        return
    end
    _G[prefix .. "_X"] = bounds.x
    _G[prefix .. "_Y"] = bounds.y
    _G[prefix .. "_W"] = bounds.w
    _G[prefix .. "_H"] = bounds.h
end

local function make_absorb_shield(chain)
    local timer = chain.radial:bitmap({name = "radial_absorb_shield_active"})
    timer:set_shape(0, 0, chain.pw, chain.ph)
    timer:set_visible(true)
    timer:set_alpha(1)
    return timer
end

local function slot_for_entry(entry)
    for slot, state in pairs(mgr._teammate_panels) do
        if type(state) == "table" and state._panel == entry then
            return tostring(slot)
        end
    end
    return "?"
end
'''

PRIMARY = r'''
local chain, sent = mount_positive()
KYO_ROOT_BEFORE = P._root
KYO_ARMOR_BEFORE = chain.armor
KYO_HEALTH_BEFORE = chain.health
RT:update(mgr, 1.0, 0.1)
KYO_WARM_VISIBLE = P._root:visible()
KYO_WARM_ARMOR = chain.armor:alpha()
KYO_WARM_HEALTH = chain.health:alpha()

local timer = make_absorb_shield(chain)
RT:update(mgr, 1.1, 0.1)
KYO_FIRST_VISIBLE = P._root:visible()
KYO_FIRST_ARMOR = chain.armor:alpha()
KYO_FIRST_HEALTH = chain.health:alpha()
KYO_FIRST_SAME_ROOT = rawequal(P._root, KYO_ROOT_BEFORE)
KYO_FIRST_SAME_ARMOR = rawequal(chain.armor, KYO_ARMOR_BEFORE)
KYO_FIRST_SAME_HEALTH = rawequal(chain.health, KYO_HEALTH_BEFORE)

for i = 1, 8 do RT:update(mgr, 1.1 + 0.1 * i, 0.1) end
KYO_STABLE_VISIBLE = P._root:visible()

chain.radial:remove(timer)
RT:update(mgr, 3.0, 0.1)
KYO_RECOVERY_VISIBLE = P._root:visible()
KYO_RECOVERY_ARMOR = chain.armor:alpha()
KYO_RECOVERY_HEALTH = chain.health:alpha()
KYO_RECOVERY_SAME_ROOT = rawequal(P._root, KYO_ROOT_BEFORE)
KYO_RECOVERY_SAME_ARMOR = rawequal(chain.armor, KYO_ARMOR_BEFORE)
KYO_RECOVERY_SAME_HEALTH = rawequal(chain.health, KYO_HEALTH_BEFORE)

local second_timer = make_absorb_shield(chain)
RT:update(mgr, 3.1, 0.1)
KYO_SECOND_VISIBLE = P._root:visible()
KYO_SECOND_ARMOR = chain.armor:alpha()
KYO_SECOND_HEALTH = chain.health:alpha()
'''

UNKNOWN = r'''
local chain, sent = mount_positive()
KYO_ROOT_BEFORE = P._root
KYO_ARMOR_BEFORE = chain.armor
KYO_HEALTH_BEFORE = chain.health
RT:update(mgr, 1.0, 0.1)
KYO_WARM_ARMOR = chain.armor:alpha()
KYO_WARM_HEALTH = chain.health:alpha()

local timer = make_absorb_shield(chain)
local mode = KYO_UNKNOWN_MODE
if mode == "unknown_visibility" then
    timer.visible = function() error("unknown visibility") end
elseif mode == "unknown_alpha" then
    timer.alpha = function() error("unknown alpha") end
elseif mode == "unknown_geometry" then
    timer.x = function() error("unknown geometry") end
elseif mode == "unknown_player_union" then
    P._gauge.root.alpha = function() error("unknown player union") end
end

RT:update(mgr, 1.1, 0.1)
KYO_UNKNOWN_VISIBLE = P._root:visible()
KYO_UNKNOWN_ARMOR = chain.armor:alpha()
KYO_UNKNOWN_HEALTH = chain.health:alpha()
KYO_UNKNOWN_SAME_ROOT = rawequal(P._root, KYO_ROOT_BEFORE)
KYO_UNKNOWN_SAME_ARMOR = rawequal(chain.armor, KYO_ARMOR_BEFORE)
KYO_UNKNOWN_SAME_HEALTH = rawequal(chain.health, KYO_HEALTH_BEFORE)

if mode == "unknown_visibility" then
    timer.visible = nil
elseif mode == "unknown_alpha" then
    timer.alpha = nil
elseif mode == "unknown_geometry" then
    timer.x = nil
elseif mode == "unknown_player_union" then
    P._gauge.root.alpha = nil
end
timer:set_visible(false)

RT:update(mgr, 1.2, 0.1)
KYO_RECOVER_VISIBLE = P._root:visible()
KYO_RECOVER_ARMOR = chain.armor:alpha()
KYO_RECOVER_HEALTH = chain.health:alpha()
KYO_RECOVER_SAME_ROOT = rawequal(P._root, KYO_ROOT_BEFORE)
KYO_RECOVER_SAME_ARMOR = rawequal(chain.armor, KYO_ARMOR_BEFORE)
KYO_RECOVER_SAME_HEALTH = rawequal(chain.health, KYO_HEALTH_BEFORE)
'''


class PriorityOverlapBehaviorTests(unittest.TestCase):
    def test_positive_overlap_hides_player_and_restores_exact_alphas_then_recovers(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(PRELIM + GEOMETRY + PRIMARY)
        g = lua.globals()

        self.assertTrue(bool(g.KYO_WARM_VISIBLE),
                        "precondition: certified positive debt keeps the player")
        self.assertAlmostEqual(float(g.KYO_WARM_ARMOR), 0.0, places=5)
        self.assertAlmostEqual(float(g.KYO_WARM_HEALTH), 0.0, places=5)

        self.assertFalse(bool(g.KYO_FIRST_VISIBLE),
                         "the overlapping native leaf must hide the local player")
        self.assertAlmostEqual(float(g.KYO_FIRST_ARMOR), 0.65, places=5,
                               msg="the native fallback must restore the exact armor alpha")
        self.assertAlmostEqual(float(g.KYO_FIRST_HEALTH), 0.85, places=5,
                               msg="the native fallback must restore the exact health alpha")
        self.assertTrue(bool(g.KYO_FIRST_SAME_ROOT),
                        "the fallback must not replace the owned root")
        self.assertTrue(bool(g.KYO_FIRST_SAME_ARMOR),
                        "the fallback must not replace the armor leaf")
        self.assertTrue(bool(g.KYO_FIRST_SAME_HEALTH),
                        "the fallback must not replace the health leaf")

        self.assertFalse(bool(g.KYO_STABLE_VISIBLE),
                         "stable frames must keep the native fallback")

        self.assertTrue(bool(g.KYO_RECOVERY_VISIBLE),
                        "removing the blocker must recover the local player")
        self.assertAlmostEqual(float(g.KYO_RECOVERY_ARMOR), 0.0, places=5,
                               msg="recovery must reacquire the armor leaf")
        self.assertAlmostEqual(float(g.KYO_RECOVERY_HEALTH), 0.0, places=5,
                               msg="recovery must reacquire the health leaf")
        self.assertTrue(bool(g.KYO_RECOVERY_SAME_ROOT),
                        "recovery must reuse the owned root")
        self.assertTrue(bool(g.KYO_RECOVERY_SAME_ARMOR),
                        "recovery must reuse the armor leaf")
        self.assertTrue(bool(g.KYO_RECOVERY_SAME_HEALTH),
                        "recovery must reuse the health leaf")

        self.assertFalse(bool(g.KYO_SECOND_VISIBLE),
                         "the second overlap must hide the local player again")
        self.assertAlmostEqual(float(g.KYO_SECOND_ARMOR), 0.65, places=5)
        self.assertAlmostEqual(float(g.KYO_SECOND_HEALTH), 0.85, places=5)

    def test_unknown_inputs_keep_fallback_and_restore_the_same_roots(self):
        modes = ("unknown_visibility", "unknown_alpha",
                 "unknown_geometry", "unknown_player_union")
        for mode in modes:
            with self.subTest(mode=mode):
                lua, ok = _lua(setup=SETUP)
                self.assertTrue(ok, "lua/hud/player.lua must exist")
                if not ok:
                    continue

                lua.globals().KYO_UNKNOWN_MODE = mode
                lua.execute(PRELIM + GEOMETRY + UNKNOWN)
                g = lua.globals()

                self.assertAlmostEqual(float(g.KYO_WARM_ARMOR), 0.0, places=5)
                self.assertAlmostEqual(float(g.KYO_WARM_HEALTH), 0.0, places=5)
                self.assertFalse(bool(g.KYO_UNKNOWN_VISIBLE),
                                 f"{mode} must keep the native fallback")
                self.assertAlmostEqual(
                    float(g.KYO_UNKNOWN_ARMOR), 0.65, places=5,
                    msg=f"{mode} must restore the exact armor alpha")
                self.assertAlmostEqual(
                    float(g.KYO_UNKNOWN_HEALTH), 0.85, places=5,
                    msg=f"{mode} must restore the exact health alpha")
                self.assertTrue(bool(g.KYO_UNKNOWN_SAME_ROOT),
                                f"{mode} must not replace the owned root")
                self.assertTrue(bool(g.KYO_UNKNOWN_SAME_ARMOR),
                                f"{mode} must not replace the armor leaf")
                self.assertTrue(bool(g.KYO_UNKNOWN_SAME_HEALTH),
                                f"{mode} must not replace the health leaf")

                self.assertTrue(bool(g.KYO_RECOVER_VISIBLE),
                                f"{mode} recovery must show the local player")
                self.assertAlmostEqual(float(g.KYO_RECOVER_ARMOR), 0.0, places=5)
                self.assertAlmostEqual(float(g.KYO_RECOVER_HEALTH), 0.0, places=5)
                self.assertTrue(bool(g.KYO_RECOVER_SAME_ROOT),
                                f"{mode} recovery must reuse the owned root")
                self.assertTrue(bool(g.KYO_RECOVER_SAME_ARMOR),
                                f"{mode} recovery must reuse the armor leaf")
                self.assertTrue(bool(g.KYO_RECOVER_SAME_HEALTH),
                                f"{mode} recovery must reuse the health leaf")


if __name__ == "__main__":
    unittest.main()
