"""Direct observation of the native radial-color fallback in the delayed seam.

The delayed-damage replacement reads the native radial_health color. A non-finite native
red channel must release the owned replacement back to native priority
(restoring the exact .65/.85 delayed leaves) and recover the same primitives
once the native color is finite again.
"""
import unittest

from test_hud_player import _lua
from test_hud_player_delayed_replacement import PRELIM, SETUP

NATIVE_COLOR_DRIFT = r'''
local chain, sent = mount_positive()

-- Settle the healthy zero-debt state before the known positive so the first
-- acquisition below starts from the released native leaves.
cd._remaining_delayed = 0
cd._health = 100
cd._armor = 50
sync_native(chain)
chain.armor:set_visible(false)
chain.health:set_visible(false)
for i = 1, 4 do RT:update(mgr, 0.1 * i, 0.1) end

-- Known positive synced debt: the runtime must own the replacement.
cd._remaining_delayed = 60
cd._health = 60
cd._armor = 25
cd._armor_max = 50
sync_native(chain)
chain.armor:set_visible(true)
chain.health:set_visible(true)
RT:update(mgr, 1.0, 0.1)
KYO_POSITIVE_P = P._root:visible()
KYO_POSITIVE_ARMOR = chain.armor:alpha()
KYO_POSITIVE_HEALTH = chain.health:alpha()

local owned_root = P._root
local debt_prim = chain.health
local delayed_prim = chain.delayed

-- The native radial health red channel becomes non-finite (0/0).
chain.radial_health:set_color(Color(1, 0 / 0, 0, 0))
RT:update(mgr, 1.2, 0.1)
KYO_FIRST_P = P._root:visible()
KYO_FIRST_ARMOR = chain.armor:alpha()
KYO_FIRST_HEALTH = chain.health:alpha()
KYO_FIRST_SAME_ROOT = rawequal(P._root, owned_root)
KYO_FIRST_SAME_DEBT = rawequal(chain.health, debt_prim)
KYO_FIRST_SAME_DELAYED = rawequal(chain.delayed, delayed_prim)

-- Ordinary monotonic frames keep the unchanged native fallback.
for i = 1, 8 do RT:update(mgr, 1.2 + 0.1 * i, 0.1) end
KYO_STABLE_P = P._root:visible()
KYO_STABLE_ARMOR = chain.armor:alpha()
KYO_STABLE_HEALTH = chain.health:alpha()

-- Restore the exact native color and observe the covered recovery.
sync_native(chain)
RT:update(mgr, 3.0, 0.1)
KYO_COVERED_P = P._root:visible()
KYO_COVERED_ARMOR = chain.armor:alpha()
KYO_COVERED_HEALTH = chain.health:alpha()
KYO_COVERED_SAME_ROOT = rawequal(P._root, owned_root)
KYO_COVERED_SAME_DEBT = rawequal(chain.health, debt_prim)
KYO_COVERED_SAME_DELAYED = rawequal(chain.delayed, delayed_prim)
'''


class PlayerDelayedNativeColorFallbackTests(unittest.TestCase):
    def test_nonfinite_native_color_falls_back_and_recovers_the_same_primitives(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(PRELIM + NATIVE_COLOR_DRIFT)
        g = lua.globals()

        self.assertTrue(bool(g.KYO_POSITIVE_P),
                        "the known positive debt must keep the owned player")
        self.assertAlmostEqual(float(g.KYO_POSITIVE_ARMOR), 0.0, places=5,
                               msg="the positive debt must own the armor leaf")
        self.assertAlmostEqual(float(g.KYO_POSITIVE_HEALTH), 0.0, places=5,
                               msg="the positive debt must own the health leaf")

        self.assertFalse(bool(g.KYO_FIRST_P),
                         "the non-finite native color must fall back to native priority")
        self.assertAlmostEqual(float(g.KYO_FIRST_ARMOR), 0.65, places=5,
                               msg="the mismatch must restore the native armor alpha")
        self.assertAlmostEqual(float(g.KYO_FIRST_HEALTH), 0.85, places=5,
                               msg="the mismatch must restore the native health alpha")
        self.assertTrue(bool(g.KYO_FIRST_SAME_ROOT),
                        "the fallback must not replace the owned root")
        self.assertTrue(bool(g.KYO_FIRST_SAME_DEBT),
                        "the fallback must not replace the debt primitive")
        self.assertTrue(bool(g.KYO_FIRST_SAME_DELAYED),
                        "the fallback must not replace the delayed container")

        self.assertFalse(bool(g.KYO_STABLE_P),
                         "repeated frames must keep the native fallback")
        self.assertAlmostEqual(float(g.KYO_STABLE_ARMOR), 0.65, places=5,
                               msg="repeated frames must keep the native armor alpha")
        self.assertAlmostEqual(float(g.KYO_STABLE_HEALTH), 0.85, places=5,
                               msg="repeated frames must keep the native health alpha")

        self.assertTrue(bool(g.KYO_COVERED_P),
                        "the recovered replacement must keep the owned player")
        self.assertAlmostEqual(float(g.KYO_COVERED_ARMOR), 0.0, places=5,
                               msg="the recovered replacement must own the armor leaf")
        self.assertAlmostEqual(float(g.KYO_COVERED_HEALTH), 0.0, places=5,
                               msg="the recovered replacement must own the health leaf")
        self.assertTrue(bool(g.KYO_COVERED_SAME_ROOT),
                        "recovery must reuse the owned root")
        self.assertTrue(bool(g.KYO_COVERED_SAME_DEBT),
                        "recovery must reuse the debt primitive")
        self.assertTrue(bool(g.KYO_COVERED_SAME_DELAYED),
                        "recovery must reuse the delayed container")


if __name__ == "__main__":
    unittest.main()
