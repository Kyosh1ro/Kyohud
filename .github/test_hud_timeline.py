"""Bounded game-time trace: same-call attribution, no per-frame output."""
import unittest

import test_hud_residual_probe as probe
from test_hud_local_h5_lifecycle import _local_runtime


def arm(vm):
    vm.execute(probe.INSTALL_REPORT_LOG + probe.SENTINEL_INSTALL.replace('local handle = {',
               'local handle = {read=function() return "timeline\\r\\n" end,'))
    vm.execute("rt=kyohud.hud.runtime;rt:_residual_load()")
    vm.execute(probe.SENTINEL_RESTORE + """
        time,reads=1,0
        os.clock=function() reads=reads+1;return time end
        function step(t) rt:update(managers.hud,t,.008) end
        step(10);step(15)
        assert(rt._timeline and not rt._residual_probe,'expected independent timeline')
    """)


class Timeline(unittest.TestCase):
    def test_slow_player_lease_loss_and_recovery(self):
        vm = _local_runtime()
        arm(vm)
        vm.execute("""
            local sync=rt._sync_local_backdrop
            rt._sync_local_backdrop=function(...)
                time=time+.012;return sync(...)
            end
            assert(rt._h5_groups.local_p_p and _LOCAL_NAME:alpha()==0)
            _DELAYED_ARMOR:set_visible(true);_DELAYED_ARMOR:set_alpha(.7)
            _DELAYED_HEALTH:set_visible(true);_DELAYED_HEALTH:set_alpha(.7)
            step(15.1);step(15.2)
            assert(not P._root:visible() and _LOCAL_NAME:alpha()==.7)
            _DELAYED_ARMOR:set_visible(false);_DELAYED_ARMOR:set_alpha(0)
            _DELAYED_HEALTH:set_visible(false);_DELAYED_HEALTH:set_alpha(0)
            for i=1,7 do step(15.2+i*.1) end
            assert(rt._h5_groups.local_p_p and P:verify() and _LOCAL_NAME:alpha()==0)
            step(195)
            assert(log_texts[1]:find('slow_player_loss=1 slow_player_gain=1',1,true),log_texts[1])
        """)

    def test_slow_runtime_keeps_harmony_children_on_their_own_frame(self):
        vm = _local_runtime()
        arm(vm)
        vm.execute("""
            local priority,crew=rt._apply_native_priority,rt._sync_crew_perkdeck
            local first=true
            rt._apply_native_priority=function(...)
                if first then time=time+.012 end
                return priority(...)
            end
            local sync,inside=rt._sync_local_backdrop,false
            rt._sync_local_backdrop=function(...)
                inside=true;sync(...);inside=false
            end
            rt._sync_crew_perkdeck=function(...)
                if inside and not first then time=time+.011 end
                return crew(...)
            end
            step(15.008);assert(not P._update_ran_now)
            first=false;step(15.12);assert(P._update_ran_now)
            step(195)
            local line=log_texts[1]
            assert(line:find('slow10=2 ',1,true) and line:find('slow_limited=1 ',1,true),line)
            assert(line:find('slow_phases=harmony:2',1,true),line)
            assert(line:find('hpeak=priority:12.00',1,true),line)
            assert(line:find('priority:12.00',1,true) and line:find('crew_sync:11.00',1,true),line)
            assert(line:find('h5_proof:0.00',1,true) and line:find('h5_crew:0.00',1,true),line)
            assert(not log_texts[2]:find('priority:12.00',1,true))
        """)

    def test_six_intervals_throttled_frames_and_stop(self):
        vm = _local_runtime()
        arm(vm)
        vm.execute("""
            local sync=rt._sync_local_backdrop
            rt._sync_local_backdrop=function(...)
                time=time+.012;return sync(...)
            end
            step(15.008);assert(not kyohud.hud.player._update_ran_now)
            step(45.008);step(75.008);step(105.008);step(135.008);step(165.008)
            assert(#log_texts==0)
            step(195)
            assert(#log_texts==6 and not rt._timeline)
            for i,line in ipairs(log_texts) do
                assert(#line<1600 and line:find('bucket='..i..' ') and line:find('harmony:12.0'),line)
                assert(line:find('slow10=1 ') and line:find('runtime_ms=12.0'),line)
            end
            assert(log_texts[2]:find('seconds=30 ',1,true),log_texts[2])
            assert(log_texts[1]:find('frames=2 ') and log_texts[1]:find('at=0.008'))
            local before=reads;step(196);assert(reads==before and #log_texts==6)
        """)

    def test_tab_payout_counts_exclude_native_factory_and_split_hits(self):
        import test_hud_team_tab_armor as armor
        from test_hud_team_tab import SIZES, edge
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        arm(vm)
        vm.execute("""
            local m = managers.money
            local payout = m.get_potential_payout_from_current_stage
            payments = 0
            function m:get_potential_payout_from_current_stage(...)
                payments = payments + 1
                time = time + .012
                return payout(self, ...)
            end
        """)
        edge(vm, 'press')
        vm.execute('assert(payments==1);hud._hud_statsscreen:update(15.016,.016);assert(payments==2)')
        edge(vm, 'release')
        edge(vm, 'press')
        vm.execute("""
            hud._hud_statsscreen:update(15.032,.016);assert(payments==2)
            hud:loot_value_updated();assert(payments==3 and observe().visible)
        """)
        edge(vm, 'release')
        vm.execute("""
            step(195)
            assert(log_texts[1]:find('pay_calls=2 pay_hits=1 pay_sum=24.00',1,true),log_texts[1])
            assert(log_texts[2]:find('pay_calls=0 pay_hits=0 pay_sum=0.00',1,true))
        """)

    def test_tab_peaks_keep_their_own_children(self):
        import test_hud_team_tab_armor as armor
        from test_hud_team_tab import SIZES, edge
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        arm(vm)
        vm.execute("""
            local money,xp=managers.money,managers.experience
            local payout,estimate=money.get_potential_payout_from_current_stage,xp.get_xp_dissected
            function money:get_potential_payout_from_current_stage(...)
                time=time+.038;return payout(self,...)
            end
            function xp:get_xp_dissected(...)
                time=time+.021;return estimate(self,...)
            end
        """)
        edge(vm, 'press')
        vm.execute("""
            hud._hud_statsscreen:update(15.008,.008)
            hud._hud_statsscreen:update(15.016,.008)
            assert(observe().visible and #log_texts==0)
        """)
        edge(vm, 'release')
        vm.execute("""
            step(195)
            local line=log_texts[1]
            assert(line:find('tab=team_tab_throttled:38.0',1,true),line)
            assert(line:find('child=team_tab_payout:38.0',1,true),line)
            assert(line:find('at_pay=38.0',1,true) and line:find('at_est=0.0',1,true),line)
            assert(line:find('xp_ms=21.0',1,true) and line:find('slow10=0 ',1,true),line)
        """)

    def test_aborts_without_changing_runtime(self):
        for fault in ('step(14)', 'os.clock=function() error("lost") end;step(15.1);step(15.2)'):
            vm = _local_runtime()
            arm(vm)
            vm.execute(fault)
            vm.execute("""
                assert(not rt._timeline and log_texts[1]:find('stop=clock'))
                step(16);assert(P:verify() and #log_texts==6)
            """)

    def test_tab_context_ends_on_release_and_slow_xp_is_not_a_payout(self):
        import test_hud_team_tab_armor as armor
        from test_hud_team_tab import SIZES, edge
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        arm(vm)
        vm.execute("""
            local xp=managers.experience
            local estimate=xp.get_xp_dissected
            function xp:get_xp_dissected(...)
                time=time+.027;return estimate(self,...)
            end
        """)
        edge(vm, 'press')
        vm.execute("""
            step(15.008);hud._hud_statsscreen:update(15.008,.008)
            step(15.016);hud._hud_statsscreen:update(15.016,.008)
        """)
        edge(vm, 'release')
        vm.execute("""
            step(15.024);step(195)
            local line=log_texts[1]
            assert(line:find('held=2 ',1,true) and line:find('tab_seconds=0 ',1,true),line)
            assert(line:find('at_est=27.0',1,true) and line:find('at_pay=0.0',1,true),line)
        """)

    def test_gap_is_not_attributed_to_runtime_and_frame_budget_stops(self):
        vm = _local_runtime()
        arm(vm)
        vm.execute("""
            step(16.125)
            rt._timeline.count=54000
            step(16.14)
            assert(not rt._timeline and #log_texts==6)
            local line=log_texts[1]
            assert(line:find('stop=limit',1,true) and line:find('slow10=0 ',1,true),line)
            assert(line:find('gap_ms=1125.00',1,true) and line:find('gap_seconds=1 ',1,true),line)
        """)
