"""Grenade flash event: a real local ``animate_grenade_flash`` capture through
the single registered POSTHOOK starts the certified owned cyan pulse while both
native ghosts stay leased hidden.
"""
import unittest

from test_hud_grenade_flash_event import _event_lua


class GrenadeFlashEventProbeTests(unittest.TestCase):
    def test_real_event_capture_starts_a_certified_pulse(self):
        lua = _event_lua()
        lua.execute(r'''
            capture_method = type(_E._capture_grenade_flash_event) == "function"
            event_absent_before = _E._grenade_flash_event == nil

            _game_clock:set_time(1000)
            emit_ok, emit_err = pcall(function()
                _emit_flash(HUDManager.PLAYER_PANEL)
            end)
            emit_err = tostring(emit_err or "")
            event_captured = type(_E._grenade_flash_event) == "table"
            event_start = event_captured
                and _E._grenade_flash_event.start or nil

            _R:update(_m, 1.20, .08)
            local row = _E._rows[4]
            local flash = row and row._grenade_flash
            pulse_visible = flash ~= nil and flash:visible() == true
            pulse_certified = flash ~= nil and _E._grenade_flash_ok == true
                and row:_verify_grenade_flash() == true
            ghosts_leased = _G._flash_event_radial_ghost:visible() == false
                and _G._flash_event_icon_ghost:visible() == false
        ''')
        g = lua.globals()
        self.assertIs(bool(g.capture_method), True,
            "the event capture method must exist")
        self.assertIs(bool(g.event_absent_before), True,
            "no event is captured before the native event")
        self.assertIs(bool(g.emit_ok), True, g.emit_err)
        self.assertIs(bool(g.event_captured), True,
            "the real local native event must capture a retained event")
        self.assertEqual(int(g.event_start or 0), 1000,
            "the captured event must retain its game-clock start")
        self.assertIs(bool(g.pulse_visible), True,
            "the captured event must reveal the owned pulse")
        self.assertIs(bool(g.pulse_certified), True,
            "the captured event must certify the owned pulse")
        self.assertIs(bool(g.ghosts_leased), True,
            "the captured event must lease both native ghosts")


if __name__ == "__main__":
    unittest.main()
