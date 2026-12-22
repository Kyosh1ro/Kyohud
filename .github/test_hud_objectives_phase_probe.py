"""The native objective callback and the animation keep the same owned slot."""
import unittest

from test_hud_objectives_visibility import _lua_native_ready


class ObjectiveAnimationTests(unittest.TestCase):
    def test_completion_and_settling_keep_primitives_and_certification(self):
        vm, ok = _lua_native_ready()
        self.assertTrue(ok, 'objectives production chunk missing')
        vm.execute('''
            local O, OM = kyohud.hud.objectives, managers.objectives
            local root, slot = assert(O._root_panel), assert(O._slot_prims[1])
            local title, amount = assert(slot.text), assert(slot.amount)
            local function retained()
                assert(O._root_panel == root and O._slot_prims[1] == slot)
                assert(slot.text == title and slot.amount == amount and O:_verify_render())
            end
            O:animate(1.10, .016)
            assert(#O._active == 1 and not O._slot_completion[1] and amount:text() == '0/3')
            retained()
            for i = 1, 3 do OM:complete_objective('collect') end
            local completion = assert(O._slot_completion[1])
            assert(#O._active == 0 and completion.active and completion.entry_id == 'collect')
            assert(completion.amount_text == '3/3' and amount:text() == '3/3')
            retained()
            O:animate(1.55, .45)
            assert(O._slot_completion[1] == completion and completion.active)
            assert(math.abs(completion.elapsed - .45) < 1e-6 and amount:text() == '3/3')
            retained()
            O:animate(2.75, 1.2)
            assert(O._slot_completion[1] == nil and #O._active == 0 and amount:text() == '')
            retained()
            O:animate(2.766, .016)
            assert(O._slot_completion[1] == nil and #O._active == 0)
            retained()
        ''')
