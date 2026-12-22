"""Assault same-frame title guard refusal contract test.

The real _lua_with_assault_state fixture and mount/warm pattern are reused.
Ordinary A:update must keep render certified and native ownership positive, and
a corrupted same-frame title set_x must fail closed: the verifier flags the
failure, native ownership is released, the native corner is cleared and the
owned root is hidden. Identities are compared in Lua; Python reads only scalar
snapshots.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_assault_render import _lua_with_assault_state

MOUNT_WARM = r'''
local RT = kyohud.hud.runtime
RT:mount(managers.hud)
local A = kyohud.hud.assault
A:mount(managers.hud)

local t = 1.0
for i = 1, 3 do
    A:update(managers.hud, t, 1 / 60)
    t = t + 1 / 60
end
_G._t = t
'''

TITLE_GUARD = r'''
local A = kyohud.hud.assault
_G._title_guard = {
    before_cert = A._render_verified == true,
    before_acquired = A._native_acquired == true,
}

local t = _G._t
for i = 1, 10 do
    A:update(managers.hud, t, 1 / 60)
    t = t + 1 / 60
end
_G._title_guard.after_cert = A._render_verified == true
_G._title_guard.after_acquired = A._native_acquired == true

local title_a = A._title_a
local original_set_x = title_a.set_x
title_a.set_x = function(self, value)
    return original_set_x(self, value + 1000)
end
A:update(managers.hud, t, 1 / 60)
_G._title_guard.corrupt_cert = A._render_verified == true
_G._title_guard.corrupt_render_failed = A._render_failed == true
_G._title_guard.corrupt_acquired = A._native_acquired == true
_G._title_guard.corrupt_corner_nil = A._native_corner == nil
_G._title_guard.corrupt_root_visible = A._root_panel and A._root_panel:visible() == true
local entries = 0
local nv = kyohud.hud.native_visibility
if nv and nv._entries then
    for _, entry in ipairs(nv._entries) do
        if entry.owner == "assault" then entries = entries + 1 end
    end
end
_G._title_guard.assault_entries = entries
title_a.set_x = original_set_x
'''


def to_py(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if hasattr(value, "items"):
        return {str(k): to_py(v) for k, v in value.items()}
    return value


class AssaultTitleGuardTests(unittest.TestCase):
    def test_title_guard_fails_closed_and_releases_native_ownership(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok, "assault fixture must exist")
        lua.execute(MOUNT_WARM)
        lua.execute(TITLE_GUARD)
        guard = to_py(lua.globals()._title_guard)

        self.assertTrue(guard["before_cert"],
                        "render must be positive")
        self.assertTrue(guard["before_acquired"],
                        "native ownership must be positive")
        self.assertTrue(guard["after_cert"],
                        "ordinary updates must keep render certified")
        self.assertTrue(guard["after_acquired"],
                        "ordinary updates must keep native ownership")

        self.assertFalse(guard["corrupt_cert"],
                         "corrupted title x must fail the same-frame verifier")
        self.assertTrue(guard["corrupt_render_failed"],
                        "corrupted title x must flag render failure")
        self.assertFalse(guard["corrupt_acquired"],
                         "corrupted title x must release native ownership")
        self.assertTrue(guard["corrupt_corner_nil"],
                        "corrupted title x must clear the native corner")
        self.assertFalse(guard["corrupt_root_visible"],
                         "corrupted title x must hide the owned root")
        self.assertEqual(guard["assault_entries"], 0,
                         "corrupted title x must release assault native entries")


if __name__ == "__main__":
    unittest.main()
