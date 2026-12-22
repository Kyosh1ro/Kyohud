"""Hacker activity: the real synchronous activation exposes a valid activity
source, the real verifier accepts it and rejects invalid sources, and ordinary
throttled updates actually invoke the throttled activity path.
"""
import unittest

from test_hud_hacker_active import ACTIVATE_AND_OBSERVE, hacker_lua


class HackerProbeTests(unittest.TestCase):
    def test_activity_source_verifier_and_throttled_path(self):
        lua = hacker_lua()
        lua.execute(ACTIVATE_AND_OBSERVE)
        lua.execute(r'''
            local source = _E:get_hacker_activity_source()
            source_ok = type(source) == "table" and source.active == true
            source_duration_ok = source_ok and type(source.duration) == "number"
                and source.duration > 0
            verify_ok = _E:_verify_hacker_activity(source) == true
            fallback_false = _E:_verify_hacker_activity({active = false}) == false

            -- Count actual throttled calls through a forwarding double, never a
            -- fake production method.
            local raw_throttle = _E._throttle_hacker_activity
            throttle_calls = 0
            _E._throttle_hacker_activity = function(self, ...)
                throttle_calls = throttle_calls + 1
                return raw_throttle(self, ...)
            end
            _game_clock:set_time(1000.01)
            throttle_update_ok, throttle_update_err = pcall(function()
                _R:update(_m, 2.01, .01)
            end)
            throttle_update_err = tostring(throttle_update_err or "")
            throttle_calls_after = throttle_calls
            _E._throttle_hacker_activity = raw_throttle

            local row6 = _E._rows[6]
            throttled_cert = row6 ~= nil and row6:verify() == true
                and _E:_verify_hacker_activity(_E:get_hacker_activity_source()) == true
        ''')
        g = lua.globals()
        self.assertIs(bool(g.source_ok), True,
            "the synchronous activation must expose a valid activity source")
        self.assertIs(bool(g.source_duration_ok), True,
            "the activity source must expose a positive duration")
        self.assertIs(bool(g.verify_ok), True,
            "the real verifier must accept the activity source")
        self.assertIs(bool(g.fallback_false), True,
            "an inactive source must be rejected")
        self.assertIs(bool(g.throttle_update_ok), True, g.throttle_update_err)
        self.assertGreater(int(g.throttle_calls_after), 0,
            "ordinary throttled updates must actually invoke the activity path")
        self.assertIs(bool(g.throttled_cert), True,
            "the throttled activity path must keep the ACTIVE row certified")


if __name__ == "__main__":
    unittest.main()
