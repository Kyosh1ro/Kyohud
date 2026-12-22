"""A clean steady Kingpin radial event must use the incremental fast present
path, while a dirty retained surface must fall back to the full present.

The reusable Kingpin fixture acquires the lease and the present cache on the
first positive publication. A clean continuation of the same activation then
renders through ``_present_kingpin_activity_event`` (the fast incremental path)
without running the full ``_present``. A dirty retained surface forces that fast
path to be rejected and the full ``_present`` fallback to run instead. Both cases
must stay certified and keep the two native ability leaves leased.

The two real methods are observed through forwarding wrappers; no profiler or
counter is installed.
"""
import unittest

from test_hud_kingpin_active import kingpin_lua


class KingpinFastPathProbeTests(unittest.TestCase):
    def test_fast_path_and_fallback_work_directly(self):
        lua = kingpin_lua()
        lua.execute(r'''
            local RT, E, mgr = _R, _E, _m

            warm_ok, warm_err = pcall(function()
                RT:update(mgr, 10, .05)
                RT:update(mgr, 15, .05) end)
            seed_ok, seed_err = pcall(function()
                mgr:set_player_ability_radial({current = 6, total = 6}) end)
            local first = RT._hacker_active_binding
            seed_leased = type(first) == "table"
                and first.leased == true
                and first.release_pending ~= true

            fast_path_calls = 0
            fallback_calls = 0
            local original_fast = E._present_kingpin_activity_event
            local original_present = E._present
            wrapped_ok = type(original_fast) == "function"
                and type(original_present) == "function"
            if wrapped_ok then
                E._present_kingpin_activity_event = function(self, source)
                    fast_path_calls = fast_path_calls + 1
                    return original_fast(self, source)
                end
                E._present = function(self, ...)
                    fallback_calls = fallback_calls + 1
                    return original_present(self, ...)
                end
            end

            fast_path_calls = 0
            fallback_calls = 0
            clean_ok, clean_err = pcall(function()
                mgr:set_player_ability_radial({current = 5.5, total = 6}) end)
            clean_verify = (E:verify() == true)
            clean_meter_hidden = (_ability_meter:visible() == false)
            clean_icon_hidden = (_ability_icon:visible() == false)
            clean_fast_calls = fast_path_calls
            clean_fallback_calls = fallback_calls

            fast_path_calls = 0
            fallback_calls = 0
            E._dirty = true
            dirty_ok, dirty_err = pcall(function()
                mgr:set_player_ability_radial({current = 5, total = 6}) end)
            dirty_verify = (E:verify() == true)
            dirty_meter_hidden = (_ability_meter:visible() == false)
            dirty_icon_hidden = (_ability_icon:visible() == false)
            dirty_fast_calls = fast_path_calls
            dirty_fallback_calls = fallback_calls
        ''')
        g = lua.globals()

        self.assertIs(g.warm_ok, True, g.warm_err)
        self.assertIs(g.seed_ok, True, g.seed_err)
        self.assertIs(g.seed_leased, True,
                      "the seed publication must acquire the Kingpin lease")
        self.assertIs(g.wrapped_ok, True,
                      "the fixture must expose the fast and full present methods")

        self.assertIs(g.clean_ok, True, g.clean_err)
        self.assertIs(g.clean_verify, True, "clean event must stay certified")
        self.assertIs(g.clean_meter_hidden, True,
                      "clean event must keep the meter hidden")
        self.assertIs(g.clean_icon_hidden, True,
                      "clean event must keep the icon hidden")
        self.assertGreater(int(g.clean_fast_calls), 0,
                           "clean steady event must use the fast present path")
        self.assertEqual(int(g.clean_fallback_calls), 0,
                         "clean steady event must not run the full present")

        self.assertIs(g.dirty_ok, True, g.dirty_err)
        self.assertIs(g.dirty_verify, True, "dirty event must stay certified")
        self.assertIs(g.dirty_meter_hidden, True,
                      "dirty event must keep the meter hidden")
        self.assertIs(g.dirty_icon_hidden, True,
                      "dirty event must keep the icon hidden")
        self.assertGreater(int(g.dirty_fast_calls), 0,
                           "the fast path must be attempted on a dirty surface")
        self.assertGreater(int(g.dirty_fallback_calls), 0,
                           "a dirty surface must force the full present fallback")


if __name__ == "__main__":
    unittest.main()
