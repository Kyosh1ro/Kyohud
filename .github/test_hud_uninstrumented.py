"""The shipped HUD has no capture mode; the H5 fast path still needs proof."""
from pathlib import Path
import unittest

from test_hud_native_damage_feedback import _SETUP, _local_runtime


class UninstrumentedHUD(unittest.TestCase):
    def test_reload_and_updates_do_not_look_for_capture_files(self):
        vm = _local_runtime()
        vm.execute('''
            opens, clocks, heaps = 0, 0, 0
            io.open = function() opens = opens + 1 end
            os.clock = function() clocks = clocks + 1; return 0 end
            collectgarbage = function() heaps = heaps + 1; return 0 end
            RequiredScript = 'lib/managers/hudmanagerpd2'
        ''')
        runtime = Path(__file__).resolve().parents[1] / 'lua/hud/runtime.lua'
        vm.execute(runtime.read_text(encoding='utf-8-sig'))
        vm.execute('''
            assert(R == kyohud.hud.runtime)
            for _,t in ipairs({2, 2.001, 8, 29}) do R:update(mgr, t, .01) end
            assert(P._root:visible() and P:verify())
        ''')
        self.assertEqual((vm.globals().opens, vm.globals().clocks, vm.globals().heaps), (0, 0, 0))

    def test_player_loss_and_time_discontinuities_keep_the_owned_roots(self):
        from test_hud_local_h5_lifecycle import _local_runtime as mounted
        mounted().execute('''
            local p, w, c = assert(P._root), assert(W._root), assert(C._root)
            local pm, player = managers.player, managers.player.player_unit
            local attempts = 0
            local function unexpected() attempts = attempts + 1; error('unexpected diagnostic') end
            os.clock, collectgarbage, log = unexpected, unexpected, unexpected
            local function check()
                assert(P._root == p and W._root == w and C._root == c)
                assert(P:verify() and W:verify() and C:_verify_render())
                assert(p:visible() and w:visible() and c:visible() and attempts == 0)
            end
            check()
            pm.player_unit = function() return nil end
            for i = 2, 5 do R:update(mgr, i, .05) end
            assert(not w:visible() and not W:verify() and C:_verify_render())
            pm.player_unit = player
            R:update(mgr, 10, .05); R:update(mgr, 15.1, .05)
            check()
            R:update(mgr, 0/0, .05); R:update(mgr, 8, .05)
            check()
            for _, t in ipairs({31, 36.1, 56.2}) do R:update(mgr, t, .05); check() end
        ''')

    def test_damage_renewal_shares_descriptors_only_with_builtin_acquisition(self):
        _local_runtime().execute(_SETUP + '''
            local held = assert(R._h5_groups.local_p_damage)
            local acquire = R._h5_acquire_group
            local list, source
            -- Replacing acquire would itself switch off reuse. Observe its arguments
            -- at entry instead, without changing the verifier or the lease.
            local enabled = jit.status()
            jit.off(); jit.flush()
            debug.sethook(function()
                if debug.getinfo(2, 'f').func ~= acquire then return end
                local _, key = debug.getlocal(2, 2)
                if key == 'local_p_damage' then
                    _, list = debug.getlocal(2, 3)
                    _, source = debug.getlocal(2, 4)
                end
            end, 'c')
            R:update(mgr, 1.21, .01)
            debug.sethook()
            if enabled then jit.on() end
            assert(list == held.targets and source == held and list[1] == _DMG)
            local captured, descriptor
            R._h5_acquire_group = function(self, key, targets, src, ...)
                if key == 'local_p_damage' then captured, descriptor = targets, src end
                return acquire(self, key, targets, src, ...)
            end
            R:update(mgr, 1.22, .01)
            R._h5_acquire_group = acquire
            R:update(mgr, 1.23, .01)
            assert(captured ~= list and captured[1] == _DMG and #captured == 1)
            assert(descriptor ~= held and descriptor.entry_panel == held.entry_panel)
            assert(R._h5_groups.local_p_damage == held and not _DMG:visible())
        ''')
