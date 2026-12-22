"""R11.6: live reads and allocation regressions."""
import unittest
import test_hud_crew_tab_cost as tab_cost
import test_hud_damage_query_cost as damage
from test_hud_local_stoic import combat
from test_hud_r115_crew import _runtime, NATIVE


class PacingTests(unittest.TestCase):
    def test_armor_forwarding_reuses_function_not_native_value(self):
        combat(armored=True).execute(r'''
        local check,checks=RT._local_vitals_for_write,0
        RT._local_vitals_for_write=function(...)
            checks=checks+1
            return check(...)
        end
        armor(12)
        local proxy=assert(RT._h5_groups.local_p_p.shield_proxy)
        local leaf=proxy:child('radial_shield')
        assert(proxy.child==proxy.child and leaf.set_color==leaf.set_color)
        local raw=RT._h5_groups.local_p_p.entry_panel:child('player'):child('radial_health_panel'):child('radial_shield')
        local original,old,calls=raw.set_color,leaf.set_color,0
        raw.set_color=function(...) calls=calls+1;return original(...) end
        assert(leaf.set_color~=old)
        armor(13); health(94)
        assert(calls>0)
        raw.set_color=original
        assert(checks==6 and P._gauge._health.current==94 and P._gauge._armor.current==13)
        ''')

    def test_deferred_tab_does_not_read_unused_projection(self):
        t=tab_cost.RewardWork();t.setUp();t.edge('release')
        t.vm.execute('''local x=managers.experience; local old=x.mission_xp
            mission_reads=0;function x:mission_xp(...) mission_reads=mission_reads+1;return old(self,...) end''')
        t.edge('press')
        t.vm.execute('''assert(mission_reads==0);tab.frame(.016);tab.frame(.016)
            assert(mission_reads==1 and observe().visible and pay==1 and projections==1)''')

    @unittest.skipUnless(damage.SOURCE, 'requires PD2 Lua checkout')
    def test_constraints_without_ammo_and_live_mutation(self):
        damage.scene().execute('''parts.a.forbids={'b'};sample('+20%');assert(assembly==0)
            parts.b.type='ammo';parts.b.custom_stats.ignore_damage_upgrades=true
            sample('+20%');assert(assembly>0)
            parts.a.forbids=nil;sample('-')
            parts.b.type='barrel';parts.a.adds={'b'};assembly=0;sample('+20%');assert(assembly>0)''')

    def test_tail_release_preserves_storage_and_invalidates_receipt(self):
        from test_hud_native_visibility import _lua_with
        vm, ok = _lua_with(None)
        self.assertTrue(ok)
        vm.execute(r"""
        local a,b,c=_make_obj('a'),_make_obj('b'),_make_obj('c')
        local nv=kyohud.hud.native_visibility:new({[a]={alpha=true},[b]={alpha=true},[c]={alpha=true}})
        local function lease(id,obj) assert(nv:acquire(id,1,{{id=obj,property='alpha',value=0}})) end
        lease('a',a);lease('b',b);lease('c',c)
        local storage,index,epoch=nv._entries,nv:_get_entry_index(),nv._trim_epoch
        nv:release('c',1)
        assert(nv._entries==storage and #storage==2 and nv:_get_entry_index()==index)
        assert(c:alpha()==1 and not index.alpha[c] and nv._trim_epoch~=epoch)
        lease('c',c);assert(#storage==3 and c:alpha()==0)
        nv:release('b',1)
        assert(b:alpha()==1 and a:alpha()==0 and c:alpha()==0 and #nv._entries==2)
        nv:release_all();assert(a:alpha()==1 and c:alpha()==1)
        """)

    def test_payout_storage_is_not_a_cache_hit_after_loot_event(self):
        t=tab_cost.RewardWork();t.setUp()
        t.vm.execute(r"""
        local record=assert(kyohud.team_tab_data.payout)
        reward=871; hud:loot_value_updated()
        assert(pay==2 and kyohud.team_tab_data.payout==record and record.value==871)
        reward=432; hud:on_ext_inventory_changed()
        assert(pay==3 and record.value==432)
        """)

    def test_active_and_idle_crew_leases(self):
        from test_hud_crew_deck_collection import SETUP
        for setup, active in [(SETUP, True), (NATIVE, False)]:
            with self.subTest(active=active):
                vm=_runtime()
                vm.execute(setup + r'''
                R:_sync_crew_perkdeck(managers.hud,nil)
                local binding=R._crew_perkdeck and R._crew_perkdeck[2]
                if ... then
                    assert(binding and binding.leased and #binding.leaves>0)
                    for _,leaf in ipairs(binding.leaves) do assert(leaf:alpha()==0) end
                else
                    assert(not binding and not next(R._crew_deck_scratch.empty_leaves))
                end
                ''', active)
