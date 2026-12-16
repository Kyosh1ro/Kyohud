import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_crew_online_ammo import _fresh_lua, SOURCE_SETUP


class TestCrewAmmoPublicationCost(unittest.TestCase):
    def test_thirty_publications_cost_zero_projections_and_zero_copies(self):
        lua, loaded = _fresh_lua(setup=SOURCE_SETUP)
        self.assertTrue(loaded)
        result = lua.execute(r'''
            local act, pm, hud = kyohud.hud.actors, managers.player, managers.hud
            act:refresh_crew(hud, 0)
            pm:set_synced_ammo_info(2, 1, 30, 7, 67, 120)
            local entry = assert(act._crew_entries[act._crew_by_peer_id[2]])
            local previous = assert(entry.ammo_slots[1])
            local tracker = assert(act._pm_published.ammo[2001])
            local previous_copy = tracker.data
            local previous_native = assert(pm._global.synced_ammo_info[2][1])
            local reads, relays = 0, 0
            local get = pm.get_synced_ammo_info
            pm.get_synced_ammo_info = function(self, ...)
                reads = reads + 1
                return get(self, ...)
            end
            local relay = hud.set_teammate_ammo_amount
            hud.set_teammate_ammo_amount = function(self, ...)
                relays = relays + 1
                return relay(self, ...)
            end
            local projections, tracker_copies, native_records = 0, 0, 0
            for i = 1, 30 do
                pm:set_synced_ammo_info(2, 1, 30, 7, 67, 120)
                local actual = assert(entry.ammo_slots[1])
                local native = assert(pm._global.synced_ammo_info[2][1])
                assert(tracker.record == native and actual.current_clip == 7 and actual.reserve == 60)
                if actual ~= previous then projections = projections + 1 end
                if tracker.data ~= nil and tracker.data ~= previous_copy then tracker_copies = tracker_copies + 1 end
                if native ~= previous_native then native_records = native_records + 1 end
                previous, previous_copy, previous_native = actual, tracker.data, native
            end
            return projections, tracker_copies, reads, native_records, relays
        ''')
        projections, tracker_copies, registry_reads, native_records, hud_relays = result
        self.assertEqual(projections, 0, "baseline without optimization is 30; expected 0 new KyoHUD ammo projections")
        self.assertEqual(tracker_copies, 0, "baseline without optimization is 30; expected 0 tracker shallow copies")
        self.assertEqual(registry_reads, 30)
        self.assertEqual(hud_relays, 30)
        self.assertEqual(native_records, 30)


if __name__ == "__main__":
    unittest.main()
