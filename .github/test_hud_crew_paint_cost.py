"""Exercise live bot and human cards, not cached presentation receipts."""
import unittest

from test_hud_crew_perkdeck_cost import _active


class CrewPaintCost(unittest.TestCase):
    def test_timeline_counts_paints_not_limited_calls(self):
        from test_hud_timeline import arm
        vm = _active()
        arm(vm)
        vm.execute('''
            local paint = C._present_cards
            C._present_cards = function(...)
                time=time+.006
                return paint(...)
            end
            step(15.008);assert(not C._update_ran_now)
            step(15.1);assert(C._update_ran_now)
            step(195)
            assert(log_texts[1]:find('paint_calls=2 paint_ms=6.00 paint_max=6.00',1,true),log_texts[1])
            assert(log_texts[2]:find('paint_calls=0 ',1,true))
        ''')
