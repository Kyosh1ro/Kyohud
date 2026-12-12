"""H5 must observe the invalid prompt even without a primary prompt name."""
import unittest

from test_hud_crew_acceptance import mounted


class CrewInteractionInvalidPriorityTests(unittest.TestCase):
    def test_visible_interact_invalid_text_hides_and_recovers_crew(self):
        lua = mounted()
        lua.execute('''
            local r=C._root
            local mgr=managers.hud
            local nat=panel_double:panel({name="native_interaction_invalid"})
            nat:set_shape(17,13,200,80)
            nat:set_visible(true)
            local invalid=nat:text({name="interact_invalid_text",text="X",font="f"})
            local rx,ry=r:x(),r:y()
            invalid:set_shape(rx-17,ry-13,120,60)
            invalid:set_visible(false)
            mgr._hud_interaction={
                _hud_panel=nat,
                _child_ivalid_name_text="interact_invalid_text",
            }
            RT:update(mgr,1.6,.05)
            _base_vis=r:visible()
            _presented=C._update_ran_now
            invalid:set_visible(true)
            RT:update(mgr,1.61,.01)
            _throttled=not C._update_ran_now
            _invalid_yields=not r:visible()
            _leaf_same_after_show=nat:child("interact_invalid_text")==invalid and invalid:visible()
            invalid:set_visible(false)
            RT:update(mgr,2.2,.05)
            _recovered=r:visible()
            _same_root=r==C._root
            _leaf_same_after_hide=nat:child("interact_invalid_text")==invalid
            _leaf_hidden_after_hide=not invalid:visible()
        ''')
        g = lua.globals()
        self.assertIs(g._base_vis, True)
        self.assertIs(g._presented, True)
        self.assertIs(g._throttled, True)
        self.assertIs(g._invalid_yields, True, "crew must yield even without a primary prompt name")
        self.assertIs(g._leaf_same_after_show, True)
        self.assertIs(g._recovered, True)
        self.assertIs(g._same_root, True)
        self.assertIs(g._leaf_same_after_hide, True)
        self.assertIs(g._leaf_hidden_after_hide, True)


if __name__ == '__main__':
    unittest.main()
