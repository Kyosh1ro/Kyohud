"""Steady gameplay: fresh actor data without per-call protected closures."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_hitch_watch import watching
from test_hud_objectives_visibility import _lua_native_ready


class ClosedTabCost(unittest.TestCase):
    def test_local_damage_reads_use_stable_functions(self):
        _local_runtime().execute("""
            local hud=kyohud.hud
            local raw,seen,again=pcall,{},false
            local cd=managers.player:player_unit():character_damage()
            local health=cd.get_real_health
            local calls=0
            cd.get_real_health=function(...) calls=calls+1;return health(...) end
            pcall=function(f,...)
                local info=debug.getinfo(2,'n')
                if info.name=='safe_get' and type(f)=='function' then
                    if again then assert(seen[f], 'new reader at '..debug.getinfo(f,'S').linedefined) end
                    seen[f]=true
                end
                return raw(f,...)
            end
            for i=1,2 do hud.actors:refresh(managers.hud);again=true end
            pcall=raw
            assert(calls==2 and hud.actors:get_actor(HUDManager.PLAYER_PANEL).health.current==75)
            cd.get_real_health=function() error('missing') end
            hud.actors:refresh(managers.hud)
            local h=hud.actors:get_actor(HUDManager.PLAYER_PANEL).health
            assert(not h or not h.valid)
        """)

    def test_one_protected_lookup_and_call_per_live_effect(self):
        _local_runtime().execute("""
            local a=kyohud.hud.actors
            local raw,calls=pcall,0
            local cd={remaining_delayed_damage=function() return 7 end}
            local effects={}
            pcall=function(f,obj,...)
                if obj==cd then calls=calls+1 end
                return raw(f,obj,...)
            end
            a._seed_health_effects(cd,100,effects);pcall=raw
            assert(effects.delayed_damage.amount==7 and calls==3,'guards: '..calls)
            cd.remaining_delayed_damage=nil
            setmetatable(cd,{__index=function() error('gone') end})
            a._seed_health_effects(cd,100,effects)
            assert(not effects.delayed_damage.known)
        """)

    def test_objectives_keep_order_and_fresh_values_without_idle_sort(self):
        vm, ok = _lua_native_ready()
        self.assertTrue(ok)
        vm.execute("""
            local o,m=kyohud.hud.objectives,managers.objectives
            assert(o:snapshot(m))
            local before=o._active[1];local orig=table.sort
            local sorts=0
            table.sort=function(...) sorts=sorts+1;return orig(...) end
            m:get_active_objectives()[before.id].current_amount=2
            assert(o:snapshot(m));table.sort=orig
            assert(o._active[1]~=before and o._active[1].current_amount==2)
            assert(sorts==0,'sorted unchanged roster')
        """)

    def test_card_readback_reuses_code_not_results(self):
        from test_hud_crew_deck_collection import _runtime, SETUP
        vm = _runtime()
        vm.execute(SETUP)
        vm.execute("""
            update(7.2)
            local raw,seen,again,count=pcall,{},false,0
            pcall=function(f,...)
                if debug.getinfo(2,'f').func==card.verify then
                    count=count+1
                    if again then assert(seen[f], 'new card verifier') end
                    seen[f]=true
                end
                return raw(f,...)
            end
            assert(card:verify());again=true;assert(card:verify())
            card.root:set_alpha(.2);assert(not card:verify())
            card.root:set_alpha(1);assert(card:verify() and count>=4)
            pcall=raw
        """)

    def test_remote_deck_collection_on_throttled_update(self):
        from test_hud_crew_deck_collection import _runtime, SETUP
        from test_hud_residual_probe import _rearm_with_sentinel
        vm = _runtime()
        vm.execute(SETUP)
        _rearm_with_sentinel(vm)
        vm.execute("""
            R:_residual_tick(2);R:_residual_tick(7.1)
            update(7.2);update(7.208)
            local phases=R._residual_probe.phases
            assert(phases.crew_deck_collect_present.count==1)
            assert(phases.crew_deck_collect_throttled.count==1)
            assert(card:verify_deck() and C:_verify_render())
        """)

    def test_watch_attributes_player_work_on_the_same_update(self):
        watching().execute("""
            tick(155);tick(155.008);tick(165)
            for _,key in ipairs({'player_capture','player_render','player_verify','player_actor','crew_deck_collect_throttled'}) do
                if key~='crew_deck_collect_throttled' then assert(p.phases[key].count>0,key) end
                for i=1,2 do assert(log_texts[i]:find('peak_'..key..'=',1,true),key) end
            end
            assert(#log_texts[2]<1600)
        """)
