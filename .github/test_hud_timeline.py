"""Live coverage across native priority, throttled updates and TAB release."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_team_tab import SIZES, edge
import test_hud_team_tab_armor as armor


def warm(vm):
    vm.execute('''
        rt=kyohud.hud.runtime
        function step(t) rt:update(managers.hud,t,.008) end
        step(10);step(15)
    ''')


class RuntimeTransitions(unittest.TestCase):
    def test_player_lease_loss_and_recovery(self):
        vm = _local_runtime()
        warm(vm)
        vm.execute('''
            local root=assert(P._root)
            assert(root:visible() and rt._h5_groups.local_p_p and _LOCAL_NAME:alpha()==0)
            _DELAYED_ARMOR:set_visible(true);_DELAYED_ARMOR:set_alpha(.7)
            _DELAYED_HEALTH:set_visible(true);_DELAYED_HEALTH:set_alpha(.7)
            step(15.1);step(15.2)
            assert(not root:visible() and _LOCAL_NAME:alpha()==.7)
            _DELAYED_ARMOR:set_visible(false);_DELAYED_ARMOR:set_alpha(0)
            _DELAYED_HEALTH:set_visible(false);_DELAYED_HEALTH:set_alpha(0)
            for i=1,7 do step(15.2+i*.1) end
            assert(P._root==root and root:visible() and P:verify())
            assert(rt._h5_groups.local_p_p and _LOCAL_NAME:alpha()==0)
        ''')

    def test_tab_payout_and_xp_run_on_separate_updates_and_stop_on_release(self):
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        warm(vm)
        vm.execute('''
            local m,x=managers.money,managers.experience
            local payout,estimate=m.get_potential_payout_from_current_stage,x.get_xp_dissected
            payments,estimates=0,0
            function m:get_potential_payout_from_current_stage(...)
                payments=payments+1
                return payout(self,...)
            end
            function x:get_xp_dissected(...)
                estimates=estimates+1
                return estimate(self,...)
            end
        ''')
        edge(vm, 'press')
        vm.execute('''
            assert(payments==1 and estimates==0 and observe().visible)
            step(15.008);hud._hud_statsscreen:update(15.008,.008)
            assert(payments==2 and estimates==0)
            step(15.016);hud._hud_statsscreen:update(15.016,.008)
            assert(payments==2 and estimates==1 and observe().visible)
        ''')
        edge(vm, 'release')
        vm.execute('step(15.024);assert(not observe().visible and payments==2 and estimates==1)')
        edge(vm, 'press')
        vm.execute('''
            hud._hud_statsscreen:update(15.032,.016)
            assert(payments==2 and estimates==1 and observe().visible)
            hud:loot_value_updated();assert(payments==3 and observe().visible)
        ''')
        edge(vm, 'release')
        vm.execute('step(195);assert(not observe().visible and payments==3 and estimates==1)')

    def test_player_keeps_working_after_backward_time(self):
        vm = _local_runtime()
        warm(vm)
        vm.execute('''
            local root=assert(P._root)
            step(14);step(16)
            assert(P._root==root and root:visible() and P:verify())
        ''')
