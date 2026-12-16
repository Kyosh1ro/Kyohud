"""The deck proof keeps a minimal read budget on every kind of frame.

``verify_deck`` must prove the owned deck primitives without becoming the new
hot path: an ordinary frame should read the shown indicator at most three
times and a throttled frame at most once. The counting wraps the real
``shown.x`` getter, resets the counter before each ``R:update`` and buckets
the reads by ``C._update_ran_now`` so throttled frames are priced separately.

Fixture: ``test_hud_crew_perkdeck_cost._active`` (real crew stack, remote
human at native slot 2, active remote absorption leaf, setter probes armed).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_crew_perkdeck_cost import _active

COUNT = r'''
    local reads = 0
    local raw_x = shown.x
    shown.x = function(self)
        reads = reads + 1
        return raw_x(self)
    end
    local ordinary_reads, throttled_reads = 0, 0
    local ordinary_frames, throttled_frames = 0, 0
    for frame = 1, 30 do
        reads = 0
        R:update(managers.hud, 1.4 + frame / 60, 1 / 60)
        if C._update_ran_now == true then
            ordinary_reads = ordinary_reads + reads
            ordinary_frames = ordinary_frames + 1
        elseif C._update_ran_now == false then
            throttled_reads = throttled_reads + reads
            throttled_frames = throttled_frames + 1
        end
    end
    shown.x = raw_x
    assert(R._h5_groups.crew_deck_2, "the native leaf stays leased")
    assert(deck_radial:child("radial_absorb_shield_active"):alpha() == 0,
        "the leased native leaf stays silenced")
    assert(shown:visible(), "the owned indicator stays visible")
    assert(C._root:visible(), "the owned root stays visible")
    assert(card:verify_deck() and C:_verify_render(), "render stays proven")
    assert(writes == 0, "the proof must not rewrite owned primitives")
    _ordinary_reads, _throttled_reads = ordinary_reads, throttled_reads
    _ordinary_frames, _throttled_frames = ordinary_frames, throttled_frames
'''

WRAPPER_BOUNDARY = r'''
    local leaf = deck_radial:child("radial_absorb_shield_active")
    local group = R._h5_groups.crew_deck_2
    assert(group and group.targets[1] == leaf, "the fixture holds the native leaf")
    assert(leaf:alpha() == 0, "the leased native leaf starts silenced")
    local raw = card._render_perkdeck
    card._render_perkdeck = function(self, ...)
        local result, proof = raw(self, ...)
        shown:set_shape(shown:x() + 40, shown:y(), shown:w(), shown:h())
        return result, proof
    end
    R:_sync_crew_perkdeck(managers.hud, nil)
    assert(R._h5_groups.crew_deck_2 == nil, "the failed proof releases the native leaf")
    assert(leaf:alpha() == 1, "the released native leaf alpha is restored")
    assert(not card:verify_deck(), "the owned card proof rejects the corruption")
    card._render_perkdeck = nil
    for frame = 1, 30 do
        R:update(managers.hud, 1.4 + frame / 60, 1 / 60)
    end
    local group = R._h5_groups.crew_deck_2
    assert(group and group.targets[1] == leaf, "the same native leaf is reacquired")
    assert(leaf:alpha() == 0, "the reacquired native leaf stays silenced")
    assert(card:verify_deck() and C:_verify_render(), "render stays proven")
'''

FAILED_REPAIR = r'''
    local leaf = deck_radial:child("radial_absorb_shield_active")
    local group = R._h5_groups.crew_deck_2
    assert(group and group.targets[1] == leaf, "the fixture holds the native leaf")
    shown:set_shape(shown:x() + 40, shown:y(), shown:w(), shown:h())
    local raw_set_shape = shown.set_shape
    shown.set_shape = function() end
    R:_sync_crew_perkdeck(managers.hud, nil)
    assert(R._h5_groups.crew_deck_2 == nil, "the failed repair releases the native leaf")
    assert(leaf:alpha() == 1, "the released native leaf alpha is restored")
    assert(not card:verify_deck(), "the owned card proof rejects the failed repair")
    shown.set_shape = raw_set_shape
    for frame = 1, 30 do
        R:update(managers.hud, 1.4 + frame / 60, 1 / 60)
    end
    local group = R._h5_groups.crew_deck_2
    assert(group and group.targets[1] == leaf, "the native leaf is reacquired")
    assert(leaf:alpha() == 0, "the reacquired native leaf stays silenced")
    assert(card:verify_deck() and C:_verify_render(), "render stays proven")
'''


class CrewDeckProofCostTests(unittest.TestCase):
    def test_proof_reads_are_minimal_on_throttled_and_ordinary_frames(self):
        lua = _active()
        lua.execute(COUNT)
        g = lua.globals()
        ordinary_frames = int(g._ordinary_frames)
        throttled_frames = int(g._throttled_frames)
        ordinary_reads = int(g._ordinary_reads)
        throttled_reads = int(g._throttled_reads)
        self.assertGreater(ordinary_frames, 0, "ordinary frames must occur")
        self.assertGreater(throttled_frames, 0, "throttled frames must occur")
        self.assertEqual(ordinary_reads, ordinary_frames * 3,
            "ordinary frames must read shown.x exactly 3 times per frame")
        self.assertEqual(throttled_reads, throttled_frames * 1,
            "throttled frames must read shown.x exactly 1 time per frame")

    def test_wrapper_boundary_releases_leaf_and_repairs_on_next_update(self):
        lua = _active()
        lua.execute(WRAPPER_BOUNDARY)

    def test_failed_repair_releases_leaf_and_recovers_after_setter_restore(self):
        lua = _active()
        lua.execute(FAILED_REPAIR)

    def test_opt_in_probe_reports_present_throttled_and_native_batch_cost(self):
        lua = _active()
        lua.execute(r'''
            assert(R._residual_probe == nil, "the fixture starts without the probe")
            local open = io.open
            io.open = function(path, mode)
                if path == ModPath .. "KYO_RESIDUAL_PERF" then
                    return {close = function() end}
                end
                return open(path, mode)
            end
            R:_residual_load()
            io.open = open
            local p = assert(R._residual_probe)
            p.active, p.last_t, p.capture_start = true, 1.4, 1.4
            ticks = 0
            os.clock = function() ticks = ticks + 1; return ticks / 1000 end
            R:_sync_crew_perkdeck(managers.hud, nil)
            for i = 1, 30 do
                R:update(managers.hud, 1.4 + i / 60, 1 / 60)
            end
            _phases = p.phases
            local reports = 0
            log = function(line)
                if line:find("[KyoHUD][ResidualProbe]", 1, true) then
                    reports = reports + 1
                    _report = line
                end
            end
            R:_residual_finish()
            local before = ticks
            R:_sync_crew_perkdeck(managers.hud, nil)
            R:_residual_finish()
            assert(ticks == before and reports == 1, "no timing or logging after finish")
        ''')
        g = lua.globals()
        for name in ("crew_card_present", "crew_card_verify"):
            with self.subTest(phase=name):
                self.assertIn(f"{name} 9 ", g._report)
                self.assertEqual(g._phases[name].count, 9)
                self.assertGreater(g._phases[name].sum, 0)
        for phase, count in (("present", 9), ("throttled", 21), ("event", 1)):
            for prefix in ("crew_deck", "crew_deck_collect"):
                with self.subTest(phase=phase, prefix=prefix):
                    name = f"{prefix}_{phase}"
                    self.assertIn(f"{name} {count} ", g._report)
                    self.assertEqual(g._phases[name].count, count)
                    self.assertGreater(g._phases[name].sum, 0)


if __name__ == "__main__":
    unittest.main()
