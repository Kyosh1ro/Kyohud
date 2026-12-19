"""Per-pass crew reads and bounded TAB reward work."""
import unittest

from test_hud_crew_deck_collection import _runtime, SETUP
from test_hud_local_h5_lifecycle import _local_runtime


class CrewWork(unittest.TestCase):
    def test_remote_leaf_reads_share_a_guard_not_a_result(self):
        vm = _runtime()
        vm.execute(SETUP + """
            local leaf=ability_meter
            local raw,guard,first,split=pcall,0,nil,false
            local reads=0
            pcall=function(f,...) guard=guard+1;return raw(f,...) end
            for _,key in ipairs({'visible','alpha'}) do
                local fn=leaf[key]
                leaf[key]=function(self)
                    reads=reads+1;first=first or guard
                    if guard~=first then split=true end
                    return fn(self)
                end
            end
            update(1.408);pcall=raw
            assert(reads==2 and not split,'meter guards: '..reads..'/'..tostring(split))
            local get=leaf.alpha
            leaf.alpha=function() error('detached') end
            update(1.416);assert(leaf:parent():alpha()==1)
            leaf.alpha=get;update(1.424);assert(leaf:parent():alpha()==0 and card:verify_deck())
        """)

    def test_name_only_coverage_does_not_read_player_subtree(self):
        _local_runtime().execute("""
            local collect
            for i=1,100 do
                local name,fn=debug.getupvalue(R._coordinate_h5_native_duplicates_unprofiled,i)
                if name=='h5_collect_crew_targets' then collect=fn;break end
            end
            assert(collect)
            local panel=panel_double:panel({name='crew_test'})
            local player=panel:panel({name='player'})
            local radial=player:panel({name='radial_health_panel'})
            local hp=radial:bitmap({name='radial_health'})
            local raw,calls=panel.child,0
            panel.child=function(self,key)
                if key=='player' then calls=calls+1 end
                return raw(self,key)
            end
            local current={name=true,health=true,ammo1=true}
            local shown={name=true}
            local empty=collect(panel,current,shown)
            assert(calls==0,'uncovered player reads: '..calls)
            shown.health=true
            local live=collect(panel,current,shown)
            assert(live~=empty and live[1]==hp and calls==1)
            shown.health=false;assert(#collect(panel,current,shown)==0)
        """)

    def test_card_color_values_shared_only_inside_one_paint(self):
        _local_runtime().execute("""
            local h=kyohud.hud
            local card=h.crew._cards[1]
            local actor=h.actors:get_crew_snapshot()[1]
            assert(card:update(actor,3) and card:verify())
            local a=card._exp
            assert(a.peer_dot_color==a.health_fill_color and a.health_text_color==a.health_fill_color,
                'duplicate health palette')
            assert(a.armor_fill_color==a.armor_text_color)
            assert(card:update(actor,3.1) and card:verify())
            assert(a.health_fill_color~=card._exp.health_fill_color)
            card._health_text:set_color(Color(1,.123,.456,.789))
            assert(not card:verify())
            assert(card:update(actor,3.2) and card:verify())
        """)


class RewardWork(unittest.TestCase):
    def setUp(self):
        from test_hud_team_tab_armor import TeamTabArmorTests
        from test_hud_team_tab import SIZES, edge
        fixture = TeamTabArmorTests()
        fixture.setUp()
        self.vm = fixture.scene(SIZES[0])
        self.edge = lambda key: edge(self.vm, key)
        self.vm.execute("""
            pay, projections, reward = 0,0,7500
            local m,x=managers.money,managers.experience
            local calc=x.get_xp_dissected
            function m:get_potential_payout_from_current_stage() pay=pay+1;return reward end
            function x:get_xp_dissected(...) projections=projections+1;return calc(self,...) end
        """)
        self.edge('press')
        self.vm.execute('pay=0;tab.frame(.016);tab.frame(.016);assert(observe().visible and pay==1 and projections==1)')

    def reopen(self, delay=.1):
        self.edge('release')
        self.vm.globals().tab.frame(delay)
        self.edge('press')
        self.vm.execute('tab.frame(.016);tab.frame(.016);assert(observe().visible)')

    def test_payout_reopen_expiry_and_notifications(self):
        from test_hud_team_tab import text
        vm = self.vm
        self.reopen()
        self.assertEqual(vm.eval('pay'), 1)
        self.assertIn('Payout $7,500', text(vm))
        vm.execute('reward=0;hud:on_ext_inventory_changed();assert(pay==2)')
        self.assertIn('Payout $0', text(vm))
        self.reopen()
        self.assertEqual(vm.eval('pay'), 2)
        self.assertIn('Payout $0', text(vm))
        self.reopen(1.1)
        self.assertEqual(vm.eval('pay'), 3)
        self.edge('release')
        vm.execute('reward=7500;hud:loot_value_updated();pay=0')
        self.edge('press')
        vm.execute('tab.frame(.016);assert(pay==1 and observe().visible)')
        self.assertIn('Payout $7,500', text(vm))

    def test_estimate_reuses_stable_projection_but_not_changed_inputs(self):
        vm = self.vm
        vm.execute("""
            for i=1,4 do tab.frame(1.02) end
            assert(projections==1,'stable projections: '..projections)
            tab.frame(1.02);assert(projections==2,'expired')
            managers.experience:mission_xp_award(1800);tab.frame(1.02)
            assert(projections==3,'mission')
            local state=managers.groupai:state()
            function state:whisper_mode() return false end
            tab.frame(1.02);assert(projections==4,'alarm')
            hud:loot_value_updated();tab.frame(1.02);assert(projections==5,'event')
            local original=managers.experience.get_xp_dissected
            managers.experience.get_xp_dissected=function() return nil end
            tab.frame(1.02);assert(not kyohud.team_tab_data.estimate)
            managers.experience.get_xp_dissected=original
            tab.frame(1.02);assert(projections==6 and observe().visible)
        """)

    def test_reopen_rechecks_once_when_held_and_rejects_replaced_getter(self):
        vm = self.vm
        self.reopen()
        vm.execute('reward=0;tab.frame(1.02);assert(pay==2);tab.frame(.016);tab.frame(1.02);assert(pay==2)')
        self.reopen()
        vm.execute('function managers.money:get_potential_payout_from_current_stage() return 900 end')
        self.reopen()
        from test_hud_team_tab import text
        self.assertIn('Payout $900', text(vm))

    def test_same_level_different_job_and_probe_counts(self):
        vm = self.vm
        self.edge('release')
        vm.execute("""
            local rt, original = kyohud.hud.runtime, io.open
            function io.open(path)
                if path == ModPath..'KYO_RESIDUAL_PERF' then return {close=function() end} end
            end
            rt:_residual_load();io.open=original;tab.frame(.1);tab.frame(6)
            assert(rt._residual_probe.active)
        """)
        self.edge('press')
        vm.execute('tab.frame(.016);tab.frame(.016)')
        self.reopen()
        vm.execute('function managers.job:current_job_id() return "another_job" end;pay=0;projections=0')
        self.reopen()
        vm.execute("""
            assert(pay==1 and projections==1,'stale job')
            local phases=kyohud.hud.runtime._residual_probe.phases
            assert(phases.team_tab_estimate_hit.count==1 and phases.team_tab_payout_hit.count==1)
            assert(phases.team_tab_payout.count==2 and phases.team_tab_estimate.count==2)
        """)
