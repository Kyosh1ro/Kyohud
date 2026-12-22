"""A real invalid nonzero Kingpin radial publication must be rejected, and the
subsequent native zero publication must publish the real terminal: the owned
player panel becomes visible and certified again reusing the same root, the
native radial parent is hidden and both native ability leaves are restored.
"""
import unittest

from test_hud_kingpin_active import KINGPIN_ACTIVATE, kingpin_lua
from test_hud_kingpin_terminal_player import SETUP


class KingpinTransitionTests(unittest.TestCase):
    def test_invalid_nonzero_then_zero_publishes_real_publication(self):
        lua = kingpin_lua()
        g = lua.globals()

        lua.execute(SETUP)
        self.assertTrue(bool(g._pre_p_visible),
                        "precondition: owned player panel must start visible")
        self.assertTrue(bool(g._pre_p_verify),
                        "precondition: owned player panel must start certified")

        lua.execute(KINGPIN_ACTIVATE)
        lua.execute(r'''
            _app_now = 1005.99
            _m:set_player_ability_radial({current = 0.01, total = 6})
            _G._pub_p_root = _P._root
        ''')
        lua.execute(r'''
            _m:set_player_ability_radial({current = -0.01, total = 6})
            _G._pub_reject_ok = (_E:verify() == true)
        ''')
        lua.execute(r'''
            _m:set_player_ability_radial({current = 0, total = 6})
            _G._pub_final_p_visible = (_P._root:visible() == true)
            _G._pub_final_p_verify = (_P:verify() == true)
            _G._pub_final_parent_hidden = (_ability_parent:visible() == false)
            _G._pub_final_leaves_visible = (_ability_meter:visible() == true)
                and (_ability_icon:visible() == true)
            _G._pub_final_same_root = (_P._root == _G._pub_p_root)
        ''')

        self.assertTrue(bool(g._pub_reject_ok),
                        "an invalid nonzero publication must be rejected without "
                        "corrupting the owned equipment render")
        self.assertTrue(bool(g._pub_final_same_root),
                        "the same owned P root must survive the transition")
        self.assertTrue(bool(g._pub_final_p_visible),
                        "the final P panel must be visible after native zero")
        self.assertTrue(bool(g._pub_final_p_verify),
                        "the final P panel must be certified after native zero")
        self.assertTrue(bool(g._pub_final_parent_hidden),
                        "the native parent must be hidden at native zero")
        self.assertTrue(bool(g._pub_final_leaves_visible),
                        "the native ability leaves must be restored at native zero")


if __name__ == "__main__":
    unittest.main()
