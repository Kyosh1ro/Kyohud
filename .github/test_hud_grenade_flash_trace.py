"""Grenade flash source guard: a missing native ghost breaks the source chain
and a deviated radial ghost restores the native leaves while hiding the owned
row4 pulse until an ordinary update repairs the same primitives.
"""
import unittest

from test_hud_grenade_flash_replacement import _flash_lua


class GrenadeFlashSourceTests(unittest.TestCase):
    def test_missing_icon_ghost_fails_the_source_read(self):
        lua = _flash_lua()
        lua.execute(r'''
            read_before = _E:_read_grenade_flash_source() ~= nil
            _gren:remove('grenades_icon_ghost')
            local ret = _E:_read_grenade_flash_source()
            missing_nil = ret == nil
        ''')
        g = lua.globals()
        self.assertIs(bool(g.read_before), True,
            "the intact chain must yield a source")
        self.assertIs(bool(g.missing_nil), True,
            "a missing icon ghost must fail the source read")

    def test_deviated_radial_ghost_restores_ghosts_and_hides_pulse(self):
        lua = _flash_lua()
        lua.execute(r'''
            local row = _E._rows[4]
            local flash = row and row._grenade_flash
            ready = flash ~= nil and flash:visible() == true

            local ghost = _gren:child('grenades_radial_ghost')
            local x, y, w, h = ghost:x(), ghost:y(), ghost:w(), ghost:h()
            ghost:set_shape(x + 3, y, w, h)
            _R:update(_m, 1.14, .001)

            ghosts_restored = _gren:child('grenades_radial_ghost'):visible() == true
                and _gren:child('grenades_icon_ghost'):visible() == true
            pulse_hidden = flash ~= nil and flash:visible() == false
        ''')
        g = lua.globals()
        self.assertIs(bool(g.ready), True,
            "the fixture must expose a visible owned pulse")
        self.assertIs(bool(g.ghosts_restored), True,
            "a deviated radial ghost must restore both native ghosts")
        self.assertIs(bool(g.pulse_hidden), True,
            "a deviated radial ghost must hide the owned row4 pulse")


if __name__ == "__main__":
    unittest.main()
