"""Mission fixture helpers for consumers that mount and certify the real mission.

The real mission.lua chunk, the real runtime.lua chunk and the HUDManager timer
fixture are reused through test_hud_mission._lua. INSTALL_DISPATCH installs the
single registered HUDManager:feed_heist_time dispatch shim and MOUNT_CERTIFY
mounts and certifies mission against a native-shaped heist timer. These helpers
are consumed by the mission, coordination and recovery suites.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_mission import _lua

INSTALL_DISPATCH = r'''
_G._feed_hook_count = 0
for _, entry in ipairs(Hooks._all) do
    if entry.method == "feed_heist_time" and entry.class == HUDManager then
        _G._feed_hook_count = _G._feed_hook_count + 1
    end
end

_G._dispatch_feed = function(time)
    local mgr = managers.hud
    mgr:feed_heist_time(time)
    for _, entry in ipairs(Hooks._all) do
        if entry.method == "feed_heist_time" and entry.class == HUDManager then
            entry.fn(mgr, time)
        end
    end
end
'''

MOUNT_CERTIFY = r'''
kyohud.settings.enable_hud_foundation = true
kyohud.settings.enable_mission = true

_G._phase_parent = _make_parent()
_make_mgr(_G._phase_parent)
_G._phase_mgr = managers.hud
_G._phase_mgr:_create_heist_timer({})

-- The embedded HUDHeistTimer fixture only exposes text/set_text. A native
-- timer text primitive also exposes alpha/set_alpha, which mission acquisition
-- and native-alpha retention are defined against.
local native_timer = _G._phase_mgr._hud_heist_timer._timer_text
native_timer._alpha = 1
native_timer.alpha = function(self) return self._alpha end
native_timer.set_alpha = function(self, value) self._alpha = value end

kyohud.hud.runtime:mount(_G._phase_mgr)
kyohud.hud.mission:mount(_G._phase_mgr)
_G._dispatch_feed(125)

local M = kyohud.hud.mission
local mgr = _G._phase_mgr
_G._cert_mounted = M._mounted == true
_G._cert_root = M._root_panel ~= nil
_G._cert_verified = M._render_verified == true
_G._cert_timer_prim = M._timer_prim ~= nil
_G._cert_timer_text = M._timer_text
_G._cert_native_acquired = M._native_acquired == true
_G._cert_native_alpha = mgr._hud_heist_timer._timer_text:alpha()
'''
