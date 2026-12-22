"""Grenade flash: the real sync/throttle methods drive a certified owned pulse
on the two held native ghosts, ordinary sub-0.05 s updates actually invoke the
throttled path, and a corrupted owned alpha restores the ghosts until an
ordinary update repairs the same primitive.
"""
import unittest

from test_hud_grenade_flash_replacement import _flash_lua


class GrenadeFlashProbeTests(unittest.TestCase):
    def test_sync_and_throttle_verify_held_targets_and_actually_run(self):
        lua = _flash_lua()
        lua.execute(r'''
            sync_method = type(_E._sync_grenade_flash) == "function"
            throttle_method = type(_E._throttle_grenade_flash) == "function"
            verify_method = type(_E._verify_grenade_flash) == "function"

            sync_ok, sync_err = pcall(_E._sync_grenade_flash, _E)
            sync_err = tostring(sync_err or "")
            sync_verified = _E:_verify_grenade_flash() == true
            sync_ok_flag = _E._grenade_flash_ok == true

            local group = _R._h5_groups and _R._h5_groups.local_p_grenade_flash
            held_targets = group ~= nil and group.targets ~= nil
                and #group.targets == 2
            radial_held = _gren:child('grenades_radial_ghost') ~= nil
                and _gren:child('grenades_radial_ghost'):visible() == false
            icon_held = _gren:child('grenades_icon_ghost') ~= nil
                and _gren:child('grenades_icon_ghost'):visible() == false

            -- Count actual throttled calls through a forwarding double, never a
            -- fake production method.
            local raw_throttle = _E._throttle_grenade_flash
            throttle_calls = 0
            _E._throttle_grenade_flash = function(self, ...)
                throttle_calls = throttle_calls + 1
                return raw_throttle(self, ...)
            end
            throttle_update_ok, throttle_update_err = pcall(function()
                _R:update(_m, 1.131, .001)
                _R:update(_m, 1.132, .001)
            end)
            throttle_update_err = tostring(throttle_update_err or "")
            throttle_calls_after = throttle_calls
            _E._throttle_grenade_flash = raw_throttle
            throttle_verified = _E:_verify_grenade_flash() == true
        ''')
        g = lua.globals()
        self.assertIs(bool(g.sync_method), True, "real _sync_grenade_flash")
        self.assertIs(bool(g.throttle_method), True, "real _throttle_grenade_flash")
        self.assertIs(bool(g.verify_method), True, "real _verify_grenade_flash")
        self.assertIs(bool(g.sync_ok), True, g.sync_err)
        self.assertIs(bool(g.sync_verified), True,
            "E:_verify_grenade_flash must pass after direct sync")
        self.assertIs(bool(g.sync_ok_flag), True,
            "a direct sync must leave the owned pulse certified")
        self.assertIs(bool(g.held_targets), True,
            "the flash H5 group must hold exactly two native ghosts")
        self.assertIs(bool(g.radial_held), True,
            "the radial ghost must be leased hidden")
        self.assertIs(bool(g.icon_held), True,
            "the icon ghost must be leased hidden")
        self.assertIs(bool(g.throttle_update_ok), True, g.throttle_update_err)
        self.assertGreater(int(g.throttle_calls_after), 0,
            "ordinary sub-0.05s updates must actually invoke the throttled path")
        self.assertIs(bool(g.throttle_verified), True,
            "the throttled path must keep the owned pulse certified")

    def test_corruption_restores_ghosts_then_repair_releases_them(self):
        lua = _flash_lua()
        lua.execute(r'''
            local row = _E._rows[4]
            local flash = row and row._grenade_flash
            corruption_ready = flash ~= nil and flash:visible() == true

            flash:set_alpha(.2)
            _R:update(_m, 1.14, .001)
            corrupt_verify_false = _E:_verify_grenade_flash() == false
            corrupt_ghosts_restored = _gren:child('grenades_radial_ghost'):visible() == true
                and _gren:child('grenades_icon_ghost'):visible() == true
            corrupt_flash_hidden = flash:visible() == false

            flash:set_alpha(.75)
            _R:update(_m, 1.19, .06)
            repair_verify = _E:_verify_grenade_flash() == true
            repair_ghosts_leased = _gren:child('grenades_radial_ghost'):visible() == false
                and _gren:child('grenades_icon_ghost'):visible() == false
            repair_flash_visible = flash:visible() == true
        ''')
        g = lua.globals()
        self.assertIs(bool(g.corruption_ready), True,
            "the fixture must expose a visible owned pulse")
        self.assertIs(bool(g.corrupt_verify_false), True,
            "a corrupted owned alpha must fail the production verifier")
        self.assertIs(bool(g.corrupt_ghosts_restored), True,
            "corruption must restore both native ghost leaves")
        self.assertIs(bool(g.corrupt_flash_hidden), True,
            "corruption must hide the owned row4 pulse")
        self.assertIs(bool(g.repair_verify), True,
            "an ordinary update must repair and recertify the owned pulse")
        self.assertIs(bool(g.repair_ghosts_leased), True,
            "repair must lease both native ghost leaves again")
        self.assertIs(bool(g.repair_flash_visible), True,
            "repair must reveal the owned pulse again")


if __name__ == "__main__":
    unittest.main()
