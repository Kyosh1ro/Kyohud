"""Real objective completions, late repeats and callback-time eligibility changes."""
import unittest

from test_hud_objectives_visibility import _lua_native_ready


SETUP = '''
    local O, R, mgr, OM = kyohud.hud.objectives, kyohud.hud.runtime, managers.hud, managers.objectives
    kyohud.settings.enable_hud_foundation = true
    kyohud.settings.enable_objectives = true
    managers.player = managers.player or {}
    local unit = {_alive = true}
    managers.player.player_unit = function() return unit end
    assert(O._mounted and O:_verify_render())
    local root, slot = assert(O._root_panel), assert(O._slot_prims[1])
    local title, amount = assert(slot.text), assert(slot.amount)
    local reads, logs = 0, 0
    os.clock = function() reads = reads + 1; return 0 end
    log = function() logs = logs + 1 end
    local function retained()
        assert(O._root_panel == root and O._slot_prims[1] == slot)
        assert(slot.text == title and slot.amount == amount and O:_verify_render())
        assert(reads == 0 and logs == 0)
    end
    local function complete()
        assert(#O._active == 1 and not O._slot_completion[1])
        for i = 1, 3 do OM:complete_objective('collect') end
        local c = assert(O._slot_completion[1])
        assert(c.active and c.entry_id == 'collect' and #O._active == 0)
        assert(c.amount_text == '3/3' and amount:text() == '3/3')
        retained()
        return c
    end
'''


class ObjectiveDispatchTests(unittest.TestCase):
    def test_repeat_completion_after_settling_uses_same_owned_slot(self):
        vm, ok = _lua_native_ready()
        self.assertTrue(ok)
        vm.execute(SETUP + '''
            for t = 2, 10 do R:update(mgr, t, .05) end
            retained()
            local first = complete()
            for tick = 1, 30 do
                R:update(mgr, 10 + tick * .05, .05)
                if tick == 9 then
                    assert(O._slot_completion[1] == first and first.active)
                    assert(math.abs(first.elapsed - .45) < 1e-6)
                end
                retained()
            end
            assert(not O._slot_completion[1])
            R:update(mgr, 30.1, .05)
            OM:activate_objective('collect', nil, {amount=3})
            local second = complete()
            R:update(mgr, 31.1, .05)
            assert(O._slot_completion[1] == second and second.active and second.elapsed > 0)
            retained()
        ''')

    def test_completion_dispatch_does_not_depend_on_time_or_player(self):
        # A settings mutation is not a refresh. Complete on the still-mounted
        # slot before any subsequent runtime reconciliation.
        cases = {
            'before_update': '',
            'foundation_off': 'kyohud.settings.enable_hud_foundation = false',
            'objectives_off': 'kyohud.settings.enable_objectives = false',
            'player_lost': 'unit = nil',
        }
        for case, change in cases.items():
            with self.subTest(case=case):
                vm, ok = _lua_native_ready()
                self.assertTrue(ok)
                tick = 'R:update(mgr, 10, .05)' if change else ''
                vm.execute(SETUP + tick + '\n' + change + '\ncomplete()')
