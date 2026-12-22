"""A stable Kingpin publication must not re-run the full generic native priority
arbitration.

The reusable publication fixture acquires the Kingpin lease on the first
positive radial publication. A second publication of the same activation (same
event_id, same lease generation, lease re-verified by the chain phase) is a
stable continuation; production skips the generic per-frame
``_apply_native_priority`` pass for that case.

This module counts the real ``_apply_native_priority`` method through a
forwarding wrapper installed before the first publication. The first publication
must run the generic priority pass (count >= 1); the counter is then reset and
the stable second publication must not run it again (count == 0).
"""
import unittest

from test_hud_kingpin_publication_probe import publication_lua


class KingpinStablePrioritySkipTests(unittest.TestCase):
    def test_stable_publication_skips_native_priority(self):
        lua = publication_lua()
        lua.execute(r'''
            local RT, mgr = _R, _m

            RT:update(mgr, 100, .05)

            priority_calls = 0
            local original_priority = RT._apply_native_priority
            wrapped_ok = type(original_priority) == "function"
            if wrapped_ok then
                RT._apply_native_priority = function(self, t, post_release)
                    priority_calls = priority_calls + 1
                    return original_priority(self, t, post_release)
                end
            end

            mgr:set_player_ability_radial({current = 6, total = 6})

            local first = RT._hacker_active_binding
            first_leased = type(first) == "table"
                and first.leased == true
                and first.release_pending ~= true
            first_event_id = first and first.source_event_id or nil
            first_lease_gen = first and first.lease_gen or nil
            first_kind = first and first.source_kind or nil
            priority_calls_first = priority_calls

            priority_calls = 0

            mgr:set_player_ability_radial({current = 5.9, total = 6})

            local second = RT._hacker_active_binding
            second_leased = type(second) == "table"
                and second.leased == true
                and second.release_pending ~= true
            second_event_id = second and second.source_event_id or nil
            second_lease_gen = second and second.lease_gen or nil
            stable_event = first_event_id ~= nil
                and first_event_id == second_event_id
            stable_generation = first_lease_gen ~= nil
                and first_lease_gen == second_lease_gen
            priority_calls_second = priority_calls
        ''')
        g = lua.globals()

        self.assertIs(g.wrapped_ok, True,
            "the fixture must expose the production priority method")
        self.assertIs(g.first_leased, True,
            "precondition: the first publication must acquire the lease")
        self.assertEqual(g.first_kind, "chico_injector_local",
            "precondition: the lease must be the local Kingpin source")
        self.assertGreaterEqual(int(g.priority_calls_first), 1,
            "the first publication must run the generic native priority pass")
        self.assertIs(g.stable_event, True,
            "precondition: the second publication must keep the activation "
            "event_id")
        self.assertIs(g.stable_generation, True,
            "precondition: the second publication must keep the lease generation")
        self.assertIs(g.second_leased, True,
            "precondition: the stable continuation must still hold the lease")
        self.assertEqual(int(g.priority_calls_second), 0,
            "a stable Kingpin continuation must not re-run "
            "_apply_native_priority")


if __name__ == "__main__":
    unittest.main()
