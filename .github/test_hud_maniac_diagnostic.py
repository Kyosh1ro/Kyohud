"""Real-chunk fixture plus the restored verifier contracts of the retired
Maniac diagnostic.

The opt-in Maniac diagnostic recorder was stripped from production: its
sentinel arming, reserved budgets, phase labels, dedup and record parsing are
gone and must not be re-armed here. This module keeps the real-chunk fixture
used by test_hud_perk_workspace_root (test_hud_workspace_parent_terminal
imports it through that module) and restores the recorder-free verifier
behaviors the original diagnostic file pinned:

- targeted armor-geometry x drift, a throwing gauge getter that fails
  closed without propagating, same-object recovery and the targeted/full
  quality split on the invalidated downs measure;
- a hidden runtime-root ancestor releasing the real Maniac lease before the
  native priority pass, with the recovered lease binding the same leaf
  identities;
- full root-geometry and text-height refusals with exact recovery, and a full
  refusal on the post-priority coordination path;
- the >32-hop ancestry depth cap, recovery, and native parent-getter attempt
  counts that stay stable across consecutive refusals.

Workspace-root acceptance, cycles, foreign roots, freshness and throwing
ws:panel getters stay covered by the workspace files.
"""

import unittest

from test_hud_player import _lua
from test_hud_perk_native_writes import ACTORS, SEAM, ZERO_INFO_BOOT
from test_hud_local_maniac_dodge import NATIVE_CLASS_FIXTURE
from test_hud_player_delayed_replacement import SETUP

COMMON = r'''
function _KY_maniac_positive(t)
    _KY_INFO_CURRENT = 0.6
    _KY_INFO_TOTAL = 0.8
    _mgr:set_info_meter(_PP, {current = 0.6, total = 0.8, max = 1})
    _KY_step_animations(0.1)
    _KY_step_animations(0.1)
    _RT:update(_mgr, t, 0.1)
    assert(_P._root:visible(), 'owned player must stay visible')
    assert(_P:verify(), 'owned player must certify')
    assert(_P:verify_perk('maniac') == true,
        'targeted maniac verifier must certify the positive state')
    assert(_RT._maniac_binding ~= nil and _RT._maniac_binding.leased == true
        and _RT._maniac_binding.certified == true,
        'the maniac lease must be held')
end
'''


def _fixture():
    lua, ok = _lua(setup=SETUP)
    assert ok, "the real hud chunks must load"
    lua.execute(NATIVE_CLASS_FIXTURE)
    lua.execute('RequiredScript = "lib/managers/hudmanagerpd2"')
    lua.execute(ACTORS)
    lua.execute(SEAM)
    lua.execute(ZERO_INFO_BOOT)
    lua.execute(COMMON)
    return lua


TARGETED_FULL_SCRIPT = r'''
_KY_maniac_positive(1.1)
local armor = _P._gauge._armor_bg
assert(armor ~= nil and _P:verify_perk('maniac') == true,
    'the targeted verifier must certify before the geometry fault')
local bx, by, bw, bh = armor:x(), armor:y(), armor:w(), armor:h()
armor:set_shape(-1, by, bw, bh)
KYO_BAD = _P:verify_perk('maniac')
KYO_SAME_ARMOR = rawequal(_P._gauge._armor_bg, armor)
armor:set_shape(bx, by, bw, bh)
KYO_RESTORED = _P:verify_perk('maniac')
KYO_RESTORED_FULL = _P:verify()
assert(KYO_RESTORED == true and KYO_RESTORED_FULL == true,
    'the exact restoration must certify the targeted and full verifiers')

local info_bg = _P._gauge._info_meter_bg
assert(info_bg ~= nil and _P:verify_perk('maniac') == true,
    'the targeted verifier must certify before the throwing getter')
local original_parent = info_bg.parent
info_bg.parent = function() error("injected maniac getter failure") end
local throw_ok, throw_value = pcall(_P.verify_perk, _P, 'maniac')
KYO_THROW_UNRAISED = throw_ok
KYO_THROW_BAD = throw_ok == true and throw_value == false
info_bg.parent = original_parent
KYO_THROW_RESTORED = _P:verify_perk('maniac')
assert(KYO_THROW_RESTORED == true, 'restoring the real getter must certify again')

assert(_P:verify_perk('maniac') == true,
    'the targeted verifier must certify before the downs fault')
KYO_TARGETED_BEFORE = _P:verify_perk('maniac')
local downs_saved = _P._downs_measure_valid
assert(downs_saved == true, 'the downs measure must be valid in the positive state')
_P._downs_measure_valid = false
KYO_FULL = _P:verify()
KYO_TARGETED_AFTER = _P:verify_perk('maniac')
_P._downs_measure_valid = downs_saved
KYO_FULL_RESTORED = _P:verify()
assert(KYO_FULL_RESTORED == true, 'restoring the downs flag must certify the full verifier')
'''

PRIORITY_SCRIPT = r'''
_KY_maniac_positive(1.1)
assert(_RT._apply_native_priority ~= nil,
    'the runtime must expose _apply_native_priority')
assert(_RT._maniac_binding ~= nil and _RT._maniac_binding.leased == true,
    'the maniac lease must be held before the hidden ancestor')
local player_root = _P._root
local radial, rim, rimbg = _chain.radial, _chain.rim, _chain.rimbg
assert(rawequal(rim, radial:child("radial_info_meter"))
    and rawequal(rimbg, radial:child("radial_info_meter_bg")),
    'the leased leaves must be the real local radial info-meter leaves')
local real_priority = _RT._apply_native_priority
local priority_calls = 0
local pre_released, pre_root_visible = nil, nil
_RT._apply_native_priority = function(self, ...)
    priority_calls = priority_calls + 1
    if pre_released == nil then
        local binding = self._maniac_binding
        pre_released = binding == nil or binding.leased ~= true
        pre_root_visible = player_root:visible()
    end
    return real_priority(self, ...)
end
local runtime_root = _RT._root_panel
assert(runtime_root ~= nil and runtime_root:visible(),
    'the runtime root ancestor must be visible before the fault')
runtime_root:set_visible(false)
_RT:update(_mgr, 1.2, 0.1)
KYO_PRIORITY_CROSSED = priority_calls >= 1
KYO_PRE_RELEASED = pre_released
KYO_PRE_ROOT_VISIBLE = pre_root_visible
local held = _RT._maniac_binding
KYO_HID_LEASE_GONE = held == nil or held.leased ~= true
runtime_root:set_visible(true)
_RT:update(_mgr, 1.3, 0.1)
local recovered = _RT._maniac_binding
KYO_SAME_OBJECTS = rawequal(_P._root, player_root)
    and rawequal(_RT._root_panel, runtime_root)
KYO_RECOVERED = recovered ~= nil and recovered.leased == true
    and recovered.certified == true
KYO_RECOVERED_LEAVES = recovered ~= nil and type(recovered.leaves) == "table"
    and rawequal(recovered.leaves[1], rim)
    and rawequal(recovered.leaves[2], rimbg)
KYO_RECOVERED_RADIAL = recovered ~= nil and rawequal(recovered.radial, radial)
KYO_RECOVERED_RIM_LEASED = math.abs(rim:alpha()) < 0.001
KYO_RECOVERED_FULL = _P:verify()
'''

ROOT_TEXT_SCRIPT = r'''
_KY_maniac_positive(1.1)
local root = _P._root
assert(root ~= nil and _P:verify() == true,
    'the full verifier must certify before the root fault')
local x, y, w, h = root:x(), root:y(), root:w(), root:h()
root:set_shape(-90, -91, w, h)
KYO_ROOT_BAD = _P:verify()
KYO_SAME_ROOT = rawequal(_P._root, root)
root:set_shape(x, y, w, h)
KYO_ROOT_RESTORED = _P:verify()
assert(KYO_ROOT_RESTORED == true,
    'restoring the exact root shape must certify the full verifier')

local text, descriptor
for _, d in ipairs(_P._gauge._expected) do
    if d.text then text, descriptor = d.p, d; break end
end
assert(text and descriptor, 'the gauge must expose a text primitive to corrupt')
assert(_P:verify() == true and _P:verify_perk('maniac') == true,
    'full and targeted verifiers must certify before the text-height fault')
local original_rect = text.text_rect
text.text_rect = function() return 0, 0, 0, descriptor.h + 20 end
KYO_BAD_HEIGHT = _P:verify()
KYO_HEIGHT_TARGETED = _P:verify_perk('maniac')
text.text_rect = original_rect
KYO_HEIGHT_RESTORED = _P:verify()
assert(KYO_HEIGHT_RESTORED == true, 'restoring the real text_rect must certify again')
'''

POST_PRIORITY_SCRIPT = r'''
_KY_maniac_positive(1.1)
assert(_P:verify() == true,
    'the full verifier must certify before the post-priority fault')
assert(_RT._coordinate_h5_native_duplicates ~= nil,
    'the runtime must expose _coordinate_h5_native_duplicates')
local raw = _RT._coordinate_h5_native_duplicates
_RT._coordinate_h5_native_duplicates = function(self, ...)
    local result = raw(self, ...)
    local saved = _P._downs_measure_valid
    KYO_POST_BASE = _P:verify()
    _P._downs_measure_valid = false
    KYO_POST_RESULT = _P:verify()
    _P._downs_measure_valid = saved
    KYO_POST_RECOVERED = _P:verify()
    return result
end
_RT:update(_mgr, 1.2, 0.1)
KYO_POST_RAN = KYO_POST_BASE ~= nil and KYO_POST_RESULT ~= nil
    and KYO_POST_RECOVERED ~= nil
'''

DEPTH_SCRIPT = r'''
_KY_maniac_positive(1.1)
assert(_P:verify_perk('maniac') == true,
    'the targeted verifier must certify before the deep chain')
local top = panel_double
local old_parent = top.parent
local calls = 0
local nodes = {}
for i = 1, 35 do
    nodes[i] = top:panel({name = "kyo_depth_ancestor_" .. i})
end
for i = 1, #nodes do
    local next_node = nodes[i + 1]
    nodes[i].parent = function() calls = calls + 1; return next_node end
end
top.parent = function() calls = calls + 1; return nodes[1] end
local start = calls
KYO_DEPTH_REJECTED = _P:verify_perk('maniac') == false
KYO_BASE_READS = calls - start
start = calls
assert(_P:verify_perk('maniac') == false, 'the deep chain must stay refused')
KYO_SECOND_READS = calls - start
top.parent = old_parent
for i = 1, #nodes do
    nodes[i].parent = nil
end
KYO_DEPTH_RECOVERED = _P:verify_perk('maniac')
assert(KYO_DEPTH_RECOVERED == true,
    'restoring the original ancestry must certify again')
'''


class ManiacVerifierFaultTests(unittest.TestCase):
    def test_targeted_geometry_throwing_getter_and_full_flag_refuse_and_recover(
            self):
        lua = _fixture()
        lua.execute(TARGETED_FULL_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KYO_BAD), False,
                      "the drifted armor x must refuse the targeted verifier")
        self.assertIs(bool(g.KYO_SAME_ARMOR), True,
                      "the drifted geometry must stay on the same owned armor "
                      "object")
        self.assertIs(bool(g.KYO_RESTORED), True,
                      "restoring the same armor object's shape must certify "
                      "the targeted verifier again")
        self.assertIs(bool(g.KYO_RESTORED_FULL), True,
                      "the restored state must certify the full verifier")

        self.assertIs(bool(g.KYO_THROW_UNRAISED), True,
                      "a throwing gauge getter must not propagate out of the "
                      "real verifier")
        self.assertIs(bool(g.KYO_THROW_BAD), True,
                      "the throwing getter must fail closed to a false "
                      "verifier result")
        self.assertIs(bool(g.KYO_THROW_RESTORED), True,
                      "restoring the real getter must certify again")

        self.assertIs(bool(g.KYO_TARGETED_BEFORE), True,
                      "precondition: the targeted verifier certifies before "
                      "the downs fault")
        self.assertIs(bool(g.KYO_FULL), False,
                      "the invalidated downs measure must fail the full "
                      "verifier")
        self.assertIs(bool(g.KYO_TARGETED_AFTER), True,
                      "the targeted maniac pass must still certify while the "
                      "full verifier refuses")
        self.assertIs(bool(g.KYO_FULL_RESTORED), True,
                      "restoring the flag must certify the full verifier")


class ManiacHiddenAncestorLeaseTests(unittest.TestCase):
    def test_hidden_ancestor_releases_lease_before_priority_and_recovers(self):
        lua = _fixture()
        lua.execute(PRIORITY_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KYO_PRIORITY_CROSSED), True,
                      "the update must cross the native priority boundary "
                      "through the real _apply_native_priority")
        self.assertIs(bool(g.KYO_PRE_RELEASED), True,
                      "the maniac lease must already be released when the "
                      "first native priority call runs")
        self.assertIs(bool(g.KYO_PRE_ROOT_VISIBLE), True,
                      "the owned player root must still be visible at the "
                      "priority boundary: the hidden runtime-root ancestor "
                      "alone refuses the ancestry")
        self.assertIs(bool(g.KYO_HID_LEASE_GONE), True,
                      "the refused maniac lease must stay released after the "
                      "update")

        self.assertIs(bool(g.KYO_SAME_OBJECTS), True,
                      "the recovery must reuse the same player and runtime "
                      "root objects")
        self.assertIs(bool(g.KYO_RECOVERED), True,
                      "restoring the ancestor must re-lease and certify the "
                      "maniac binding")
        self.assertIs(bool(g.KYO_RECOVERED_LEAVES), True,
                      "the recovered lease must bind the same native "
                      "info-meter leaf objects")
        self.assertIs(bool(g.KYO_RECOVERED_RADIAL), True,
                      "the recovered lease must bind the same radial panel")
        self.assertTrue(bool(g.KYO_RECOVERED_RIM_LEASED),
                        "the recovered lease must hold the info-meter leaf at "
                        "alpha 0 again")
        self.assertIs(bool(g.KYO_RECOVERED_FULL), True,
                      "the full verifier must certify after the recovery")


class ManiacFullVerifierCorruptionTests(unittest.TestCase):
    def test_root_geometry_and_text_height_refuse_and_recover(self):
        lua = _fixture()
        lua.execute(ROOT_TEXT_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KYO_ROOT_BAD), False,
                      "a corrupted root shape must refuse the full verifier")
        self.assertIs(bool(g.KYO_SAME_ROOT), True,
                      "the corrupted shape must stay on the same owned root "
                      "object")
        self.assertIs(bool(g.KYO_ROOT_RESTORED), True,
                      "restoring the exact root shape must certify again")

        self.assertIs(bool(g.KYO_BAD_HEIGHT), False,
                      "an inflated text_rect height must refuse the full "
                      "verifier through the gauge certification")
        self.assertIs(bool(g.KYO_HEIGHT_TARGETED), True,
                      "the targeted maniac verifier must still certify while "
                      "the text height refuses the full verifier")
        self.assertIs(bool(g.KYO_HEIGHT_RESTORED), True,
                      "restoring the real text_rect must certify the full "
                      "verifier again")

    def test_post_priority_path_still_refuses_invalidated_downs_measure(self):
        lua = _fixture()
        lua.execute(POST_PRIORITY_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KYO_POST_RAN), True,
                      "the update must run the post-priority coordination "
                      "path")
        self.assertIs(bool(g.KYO_POST_BASE), True,
                      "precondition: the full verifier certifies inside the "
                      "post-priority pass before the fault")
        self.assertIs(bool(g.KYO_POST_RESULT), False,
                      "the full verifier must refuse the invalidated downs "
                      "measure on the post-priority path too")
        self.assertIs(bool(g.KYO_POST_RECOVERED), True,
                      "restoring the flag must certify again inside the same "
                      "post-priority pass")


class ManiacAncestryDepthTests(unittest.TestCase):
    def test_depth_cap_refusal_recovers_with_stable_getter_attempts(self):
        lua = _fixture()
        lua.execute(DEPTH_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KYO_DEPTH_REJECTED), True,
                      "an ancestry deeper than the 32-hop cap must refuse the "
                      "targeted verifier")
        self.assertGreater(int(g.KYO_BASE_READS), 0,
                           "the first refusal must actually walk the ancestry "
                           "through the native parent getters")
        self.assertEqual(int(g.KYO_SECOND_READS), int(g.KYO_BASE_READS),
                         "a consecutive refusal must make no extra native "
                         "parent-getter attempts")
        self.assertIs(bool(g.KYO_DEPTH_RECOVERED), True,
                      "restoring the original ancestry must certify again")


if __name__ == "__main__":
    unittest.main()
