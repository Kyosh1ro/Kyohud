"""Exercise live bot and human cards, not cached presentation receipts."""
import unittest

from test_hud_crew_perkdeck_cost import _active


class CrewPaintCost(unittest.TestCase):
    def test_paint_runs_only_on_present_frames(self):
        vm = _active()
        vm.execute('''
            local paints = 0
            local paint = C._present_cards
            C._present_cards = function(...)
                paints = paints + 1
                return paint(...)
            end
            R:update(managers.hud, 1.408, .008)
            assert(not C._update_ran_now and paints == 0, 'throttled frame must not paint')
            R:update(managers.hud, 1.5, .1)
            assert(C._update_ran_now and paints == 1, 'present frame must paint exactly once')
            assert(card:verify_deck() and C:_verify_render())
        ''')
