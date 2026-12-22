"""Mission refusal behavior without the retired sentinel recorder.

The real Mission chunk is loaded under every production context with an
io.open forwarding meter installed before the first load. The meter counts,
outside any pcall and without ever blocking a legitimate read, every attempt
to open a ModPath "KYO_" marker file, and the module load must observe zero
of them. A healthy Mission is mounted and certified through the real
dispatch fixture. The retained root is then corrupted through its original
set_shape before the setter is replaced by a no-op, so ordinary feed cannot
repair it: verification must fail, hide the owned root, restore the native
timer alpha exactly and retain the root and timer identity across twenty
refused feeds. Restoring the setter and feeding twice must recover the same
root and timer primitive with native alpha reacquired. A real throwing
native parent getter and a missing one must each refuse once and then
recover the same way, and a known-dead retained root must be rejected
without a single getter read.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_hud_mission as mission_fixture
from test_hud_mission_fixed_anchor import INSTALL_PARENT_LINKS
from test_hud_mission_phase_probe import INSTALL_DISPATCH, MOUNT_CERTIFY

MARKER_METER = r'''
_kyo_opens = 0
_kyo_paths = {}
local real_open = io.open
io.open = function(path, mode)
    if type(path) == "string" and type(ModPath) == "string"
        and path:sub(1, #ModPath) == ModPath
        and path:sub(#ModPath + 1, #ModPath + 4) == "KYO_" then
        _kyo_opens = _kyo_opens + 1
        _kyo_paths[#_kyo_paths + 1] = path
    end
    return real_open(path, mode)
end
'''

CORRUPT_ROOT = r'''
local M = kyohud.hud.mission
local mgr = _G._phase_mgr
_G._shape_root = M._root_panel
_G._shape_timer = M._timer_prim
_G._shape_original_set_shape = M._root_panel.set_shape
local x, y, w, h = M._root_panel:x(), M._root_panel:y(),
    M._root_panel:w(), M._root_panel:h()
_G._shape_original_set_shape(M._root_panel, x + 25, y, w, h)
M._root_panel.set_shape = function() end

_G._dispatch_feed(125)

_G._shape_failure_verified = M._render_verified == true
_G._shape_failure_visible = M._root_panel:visible()
_G._shape_failure_alpha = mgr._hud_heist_timer._timer_text:alpha()
_G._shape_failure_same = rawequal(M._root_panel, _G._shape_root)
_G._shape_failure_timer_same = rawequal(M._timer_prim, _G._shape_timer)
'''

REPEAT_FEED = r'''
local M = kyohud.hud.mission
local mgr = _G._phase_mgr
for i = 1, 20 do
    _G._dispatch_feed(125)
end
_G._shape_repeat_verified = M._render_verified == true
_G._shape_repeat_visible = M._root_panel:visible()
_G._shape_repeat_alpha = mgr._hud_heist_timer._timer_text:alpha()
_G._shape_repeat_same = rawequal(M._root_panel, _G._shape_root)
_G._shape_repeat_timer_same = rawequal(M._timer_prim, _G._shape_timer)
'''

RESTORE_AND_RECOVER = r'''
local M = kyohud.hud.mission
local mgr = _G._phase_mgr
M._root_panel.set_shape = _G._shape_original_set_shape
_G._dispatch_feed(125)
_G._dispatch_feed(125)
_G._shape_recovered_verified = M._render_verified == true
_G._shape_recovered_visible = M._root_panel:visible()
_G._shape_recovered_alpha = mgr._hud_heist_timer._timer_text:alpha()
_G._shape_recovered_same = rawequal(M._root_panel, _G._shape_root)
_G._shape_recovered_timer_same = rawequal(M._timer_prim, _G._shape_timer)
'''


NATIVE_PARENT_FAILURE = r'''
local M = kyohud.hud.mission
local common = _G._phase_parent
local parent = common:panel({ name = "native_objectives_hud_panel" })
parent:set_shape(0, 0, 1920, 1080)
parent:set_visible(true)
parent:set_alpha(1)
local panel = parent:panel({ name = "objectives_panel", w = 500, h = 100 })
panel:set_shape(0, 0, 500, 100)
panel:set_visible(false)
_G._phase_mgr._hud_objectives = { _hud_panel = parent }
_G._native_root = M._root_panel
_G._native_timer = M._timer_prim
_G._native_parent_original = parent.parent
_G._native_parent_attempts = 0

_G._dispatch_feed(125)
_G._native_baseline_verified = M._render_verified == true

parent.parent = function(self)
    _G._native_parent_attempts = _G._native_parent_attempts + 1
    error("synthetic parent read failure")
end
_G._dispatch_feed(125)
_G._native_failure_verified = M._render_verified == true
_G._native_failure_visible = M._root_panel:visible()
_G._native_failure_alpha = _G._phase_mgr._hud_heist_timer._timer_text:alpha()
_G._native_failure_same = rawequal(M._root_panel, _G._native_root)
_G._native_failure_timer_same = rawequal(M._timer_prim, _G._native_timer)

parent.parent = _G._native_parent_original
_G._dispatch_feed(125)
_G._dispatch_feed(125)
_G._native_recovery_verified = M._render_verified == true
_G._native_recovery_visible = M._root_panel:visible()
_G._native_recovery_alpha = _G._phase_mgr._hud_heist_timer._timer_text:alpha()
_G._native_recovery_same = rawequal(M._root_panel, _G._native_root)
_G._native_recovery_timer_same = rawequal(M._timer_prim, _G._native_timer)
'''

NATIVE_PARENT_MISSING_GETTER = r'''
local M = kyohud.hud.mission
local common = _G._phase_parent
local parent = common:panel({ name = "native_objectives_hud_panel" })
parent:set_shape(0, 0, 1920, 1080)
parent:set_visible(true)
parent:set_alpha(1)
local panel = parent:panel({ name = "objectives_panel", w = 500, h = 100 })
panel:set_shape(0, 0, 500, 100)
panel:set_visible(false)
_G._phase_mgr._hud_objectives = { _hud_panel = parent }
_G._missing_root = M._root_panel
_G._missing_timer = M._timer_prim
_G._missing_parent_original = parent.parent

_G._dispatch_feed(125)
_G._missing_baseline_verified = M._render_verified == true

parent.parent = nil
_G._dispatch_feed(125)
_G._missing_failure_verified = M._render_verified == true
_G._missing_failure_visible = M._root_panel:visible()
_G._missing_failure_alpha = _G._phase_mgr._hud_heist_timer._timer_text:alpha()
_G._missing_failure_same = rawequal(M._root_panel, _G._missing_root)
_G._missing_failure_timer_same = rawequal(M._timer_prim, _G._missing_timer)

parent.parent = _G._missing_parent_original
_G._dispatch_feed(125)
_G._dispatch_feed(125)
_G._missing_recovery_verified = M._render_verified == true
_G._missing_recovery_visible = M._root_panel:visible()
_G._missing_recovery_alpha = _G._phase_mgr._hud_heist_timer._timer_text:alpha()
_G._missing_recovery_same = rawequal(M._root_panel, _G._missing_root)
_G._missing_recovery_timer_same = rawequal(M._timer_prim, _G._missing_timer)
'''

DEAD_ROOT = r'''
local M = kyohud.hud.mission
local root = M._root_panel
_G._dead_root_original_alive = alive
alive = function(x)
    if x == root then return false end
    return _G._dead_root_original_alive(x)
end
_G._dead_root_attempts = 0
_G._dead_root_originals = {}
for _, name in ipairs({"visible", "x", "y", "w", "h"}) do
    local original = root[name]
    _G._dead_root_originals[name] = original
    root[name] = function(self, ...)
        _G._dead_root_attempts = _G._dead_root_attempts + 1
        return original(self, ...)
    end
end
_G._dead_root_verified = M:_verify_render()
alive = _G._dead_root_original_alive
'''


def _lua_with_preamble(preamble):
    original_read = mission_fixture._read
    mission_source = original_read(mission_fixture.MISSION_PATH)

    def traced_read(path):
        source = original_read(path)
        if source is not None and path == mission_fixture.MISSION_PATH:
            return preamble + "\n" + source
        return source

    mission_fixture._read = traced_read
    try:
        lua, ok = mission_fixture._lua()
    finally:
        mission_fixture._read = original_read
    return lua, ok, mission_source


def _load_existing_contexts(lua, mission_source):
    for context in ("lib/managers/lootmanager",
                    "lib/managers/gameplaycentralmanager"):
        lua.execute(f'RequiredScript = "{context}"')
        lua.execute(mission_source)
    lua.execute('RequiredScript = "lib/managers/hudmanagerpd2"')


class MissionRefusalBehaviorTests(unittest.TestCase):
    def _assert_certified(self, g, label="positive baseline"):
        self.assertIs(g._cert_mounted, True, f"{label}: mission must be mounted")
        self.assertIs(g._cert_root, True, f"{label}: mission must own a root")
        self.assertIs(g._cert_verified, True, f"{label}: render must verify")
        self.assertEqual(g._cert_timer_text, "02:05",
                         f"{label}: real feed hook must capture 02:05")
        self.assertIs(g._cert_native_acquired, True,
                      f"{label}: native timer must be acquired")
        self.assertEqual(g._cert_native_alpha, 0,
                         f"{label}: acquired native timer alpha must be 0")

    def test_module_load_opens_no_kyo_marker_file(self):
        lua, ok, mission_source = _lua_with_preamble(MARKER_METER)
        self.assertTrue(ok, "lua/hud/mission.lua must exist")
        if not ok:
            return
        self.assertIsNotNone(mission_source,
                             "lua/hud/mission.lua must be readable")
        if mission_source is None:
            return

        _load_existing_contexts(lua, mission_source)
        lua.execute(INSTALL_PARENT_LINKS)
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)

        g = lua.globals()
        self._assert_certified(g)
        self.assertEqual(int(g._feed_hook_count), 1,
                         "the real dispatch must be backed by exactly one feed hook")

        lua.execute(r'''
            local handle = io.open(ModPath .. "lua/hud/mission.lua", "r")
            _kyo_forward_ok = handle ~= nil
            _kyo_forward_read = false
            if handle then
                local body = handle:read("*a")
                _kyo_forward_read = body ~= nil and #body > 0
                handle:close()
            end
        ''')
        self.assertIsNotNone(g._kyo_opens,
                             "the forwarding meter must be installed before the first load")
        self.assertIs(g._kyo_forward_ok, True,
                      "the meter must forward legitimate file reads unblocked")
        self.assertIs(g._kyo_forward_read, True,
                      "a legitimate read through the meter must return content")
        self.assertEqual(int(g._kyo_opens), 0,
                         "RED: the Mission chunk must attempt zero ModPath KYO_ marker "
                         "file opens across every production context load")

    def test_root_shape_corruption_refuses_repeats_then_recovers_same_identity(self):
        mission_source = mission_fixture._read(mission_fixture.MISSION_PATH)
        lua, ok = mission_fixture._lua()
        self.assertTrue(ok, "lua/hud/mission.lua must exist")
        if not ok:
            return
        self.assertIsNotNone(mission_source,
                             "lua/hud/mission.lua must be readable")
        if mission_source is None:
            return

        _load_existing_contexts(lua, mission_source)
        lua.execute(INSTALL_PARENT_LINKS)
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)

        g = lua.globals()
        self._assert_certified(g)
        self.assertEqual(int(g._feed_hook_count), 1,
                         "the real dispatch must be backed by exactly one feed hook")

        lua.execute(CORRUPT_ROOT)
        self.assertIs(g._shape_failure_verified, False,
                      "a shifted retained root must fail Mission render verification")
        self.assertIs(g._shape_failure_visible, False,
                      "a shifted retained root must hide the owned Mission root")
        self.assertEqual(g._shape_failure_alpha, 1,
                         "a refused root must restore the native timer alpha exactly to 1")
        self.assertIs(g._shape_failure_same, True,
                      "a refused root must retain the original root identity")
        self.assertIs(g._shape_failure_timer_same, True,
                      "a refused root must retain the original timer primitive identity")

        lua.execute(REPEAT_FEED)
        self.assertIs(g._shape_repeat_verified, False,
                      "ordinary feeds must not repair the retained root shape")
        self.assertIs(g._shape_repeat_visible, False,
                      "ordinary feeds must keep the refused root hidden")
        self.assertEqual(g._shape_repeat_alpha, 1,
                         "twenty refused feeds must keep native timer alpha at 1")
        self.assertIs(g._shape_repeat_same, True,
                      "twenty refused feeds must retain the original root identity")
        self.assertIs(g._shape_repeat_timer_same, True,
                      "twenty refused feeds must retain the original timer primitive identity")

        lua.execute(RESTORE_AND_RECOVER)
        self.assertIs(g._shape_recovered_verified, True,
                      "restoring the original setter must certify the same root")
        self.assertIs(g._shape_recovered_visible, True,
                      "restoring the original setter must show the same root")
        self.assertEqual(g._shape_recovered_alpha, 0,
                         "recovery must reacquire native timer alpha 0")
        self.assertIs(g._shape_recovered_same, True,
                      "recovery must retain the original root identity")
        self.assertIs(g._shape_recovered_timer_same, True,
                      "recovery must retain the original timer primitive identity")

    def test_native_parent_throwing_getter_refuses_then_recovers(self):
        lua, ok = mission_fixture._lua()
        self.assertTrue(ok, "lua/hud/mission.lua must exist")
        if not ok:
            return

        lua.execute(INSTALL_PARENT_LINKS)
        lua.execute("kyohud.settings.enable_objectives = true")
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)

        g = lua.globals()
        self._assert_certified(g)
        self.assertEqual(int(g._feed_hook_count), 1,
                         "the real dispatch must be backed by exactly one feed hook")

        lua.execute(NATIVE_PARENT_FAILURE)
        self.assertIs(g._native_baseline_verified, True,
                      "a hidden objective source must certify the baseline")
        self.assertIs(g._native_failure_verified, False,
                      "a throwing native parent getter must refuse Mission render")
        self.assertIs(g._native_failure_visible, False,
                      "the refusal must hide the owned Mission root")
        self.assertEqual(g._native_failure_alpha, 1,
                         "the refusal must restore the native timer alpha exactly to 1")
        self.assertIs(g._native_failure_same, True,
                      "the refusal must retain the original root identity")
        self.assertIs(g._native_failure_timer_same, True,
                      "the refusal must retain the original timer primitive identity")
        self.assertEqual(g._native_parent_attempts, 1,
                         "the injected getter must be attempted exactly once")
        self.assertIs(g._native_recovery_verified, True,
                      "restoring the parent getter must certify the same root")
        self.assertIs(g._native_recovery_visible, True,
                      "restoring the parent getter must show the same root")
        self.assertEqual(g._native_recovery_alpha, 0,
                         "recovery must reacquire native timer alpha 0")
        self.assertIs(g._native_recovery_same, True,
                      "recovery must retain the original root identity")
        self.assertIs(g._native_recovery_timer_same, True,
                      "recovery must retain the original timer primitive identity")

    def test_native_parent_missing_getter_fails_closed_then_recovers(self):
        lua, ok = mission_fixture._lua()
        self.assertTrue(ok, "lua/hud/mission.lua must exist")
        if not ok:
            return

        lua.execute(INSTALL_PARENT_LINKS)
        lua.execute("kyohud.settings.enable_objectives = true")
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)

        g = lua.globals()
        self._assert_certified(g)

        lua.execute(NATIVE_PARENT_MISSING_GETTER)
        self.assertIs(g._missing_baseline_verified, True,
                      "a hidden objective source must certify the baseline")
        self.assertIs(g._missing_failure_verified, False,
                      "a missing native parent getter must fail Mission render closed")
        self.assertIs(g._missing_failure_visible, False,
                      "the refusal must hide the owned Mission root")
        self.assertEqual(g._missing_failure_alpha, 1,
                         "the refusal must restore the native timer alpha exactly to 1")
        self.assertIs(g._missing_failure_same, True,
                      "the refusal must retain the original root identity")
        self.assertIs(g._missing_failure_timer_same, True,
                      "the refusal must retain the original timer primitive identity")
        self.assertIs(g._missing_recovery_verified, True,
                      "restoring the parent getter must certify the same root")
        self.assertIs(g._missing_recovery_visible, True,
                      "restoring the parent getter must show the same root")
        self.assertEqual(g._missing_recovery_alpha, 0,
                         "recovery must reacquire native timer alpha 0")
        self.assertIs(g._missing_recovery_same, True,
                      "recovery must retain the original root identity")
        self.assertIs(g._missing_recovery_timer_same, True,
                      "recovery must retain the original timer primitive identity")

    def test_dead_root_verification_rejects_without_getter_reads(self):
        lua, ok = mission_fixture._lua()
        self.assertTrue(ok, "lua/hud/mission.lua must exist")
        if not ok:
            return

        lua.execute(INSTALL_PARENT_LINKS)
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)

        g = lua.globals()
        self._assert_certified(g)

        lua.execute(DEAD_ROOT)
        self.assertIs(g._dead_root_verified, False,
                      "a known-dead retained root must fail verification")
        self.assertEqual(
            g._dead_root_attempts, 0,
            "a known-dead retained root must be rejected without reading any getter",
        )


if __name__ == "__main__":
    unittest.main()
