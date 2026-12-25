"""Re-executing the HUD script is not a new heist."""
import os
import unittest

from lupa.luajit21 import LuaRuntime

from test_buff_order_aggregates import LUA_STUBS
from test_classic_render import ROOT, runtime
from test_hud_r12_side_effects import dispatcher


class CombatContextTests(unittest.TestCase):
    def test_unrelated_context_cannot_claim_the_hud_installation(self):
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.globals().ModPath = ROOT.as_posix() + '/'
        vm.execute(LUA_STUBS + r'''
            local state=kyohud
            RequiredScript='unrelated'
            dofile(ModPath..'lua/core.lua')
            assert(next(Hooks.callbacks)==nil and not state.draw, 'foreign context installed combat')
            RequiredScript='lib/managers/hudmanagerpd2'
            dofile(ModPath..'lua/core.lua')
            assert(state==kyohud and Kyosh1roHUD==state and state.draw)
            assert(Hooks.callbacks.KH_InitHUD and Hooks.callbacks.KH_UpdateHUD)
        ''')

    def test_missing_context_or_class_cannot_consume_first_load(self):
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.globals().ModPath = ROOT.as_posix() + '/'
        vm.execute(LUA_STUBS + r"""
            local target = HUDManager
            local function empty()
                dofile(ModPath..'lua/core.lua')
                assert(not kyohud.draw and not kyohud.RENDER_CACHES and next(Hooks.callbacks)==nil)
            end
            RequiredScript=nil;empty()
            RequiredScript=false;empty()
            RequiredScript='lib/managers/hudmanagerpd2'
            HUDManager=nil;empty()
            HUDManager=target
            dofile(ModPath..'lua/core.lua')
            assert(kyohud.draw and Hooks.callbacks.KH_InitHUD and Hooks.callbacks.KH_UpdateHUD)
        """)

    def test_new_class_then_new_dispatcher_rebind_without_a_second_combat_state(self):
        runtime().execute(r"""
            init();kh:add_kill('Guard',5,false);tick(100.2)
            local panel,cache,draw=assert(kh._panel),assert(kh.RENDER_CACHES),kh.draw
            local original=Hooks.PostHook
            local by_class={}
            function Hooks:PostHook(target,method,id,cb)
                local seen=by_class[target] or {};by_class[target]=seen
                assert(not seen[id], 'second registration '..id)
                seen[id]={method,cb}
                original(self,target,method,id,cb)
            end
            local expected={KH_InitHUD='init_finalize', KH_UpdateHUD='update',
                KH_EventAssaultStart='sync_start_assault', KH_EventAssaultEnd='sync_end_assault'}
            local function rebind()
                dofile(ModPath..'lua/core.lua');dofile(ModPath..'lua/core.lua')
                local actual=assert(by_class[HUDManager])
                for id,entry in pairs(actual) do assert(entry[1]==expected[id]) end
                for id,method in pairs(expected) do assert(actual[id][1]==method) end
                assert(kh._panel==panel and kh.RENDER_CACHES==cache and kh.draw==draw)
                assert(kh._heist_score_total==5 and label('Guard'))
                actual.KH_EventAssaultStart[2](hud,9)
                assert(kh._event_assault_active and kh._event_assault_number==9)
                actual.KH_EventAssaultEnd[2](hud,1);assert(not kh._event_assault_active)
                reset_counts();actual.KH_UpdateHUD[2](hud,100.21,.01);assert(draws==0)
                actual.KH_UpdateHUD[2](hud,100.27,.06);assert(draws==1 and label('Guard'))
                return actual
            end
            HUDManager={sync_start_assault=function() end,sync_end_assault=function() end,
                init_finalize=function() end,update=function() end}
            local previous=rebind()
            Hooks={callbacks={},PostHook=Hooks.PostHook};by_class={}
            local current=rebind()
            previous.KH_InitHUD[2](hud);assert(kh._heist_score_total==5,'stale reset')
            current.KH_InitHUD[2](hud);assert(kh._heist_score_total==0 and not next(kh._kills))
        """)

    @unittest.skipUnless(os.getenv('BLT28'), 'SuperBLT sources')
    def test_superblt_replacement_chains_the_original_not_two_combat_updates(self):
        vm = runtime()
        vm.execute(r"""
            init();kh:add_kill('Guard',5,false);tick(100.2)
            originals,resets=0,0
            HUDManager={}
            function HUDManager:update(t,dt) originals=originals+1;return t,dt end
            function HUDManager:init_finalize() return 'heist' end
            local reset=kh.ResetHeistCombatState
            function kh:ResetHeistCombatState(...) resets=resets+1;return reset(self,...) end
        """)
        for _ in range(2):
            vm.execute(dispatcher())
            vm.execute(r"""
                dofile(ModPath..'lua/core.lua');dofile(ModPath..'lua/core.lua')
                local group=assert(Hooks._function_hooks[HUDManager])
                assert(#group.update.overrides.post==1 and #group.init_finalize.overrides.post==1)
                assert(kh._heist_score_total==5 and resets==0)
                local before=originals;reset_counts()
                local t,dt=HUDManager.update(hud,100.3,.06)
                assert(t==100.3 and dt==.06 and originals==before+1)
                assert(draws==1 and label('Guard'),'should draw exactly once')
            """)
        vm.execute("assert(HUDManager.init_finalize(hud)=='heist' and resets==1 and kh._heist_score_total==0)")

    def test_repeated_hud_chunk_keeps_live_ink_until_actual_heist_reset(self):
        runtime().execute(r'''
            init()
            kh:add_buff('a',{texture='a'},nil,nil,true,false,'+10%')
            kh:_record_heist_score(125);kh:add_kill('Guard',5,false);tick(100.2)
            local panel,cache=assert(kh._panel),assert(kh.RENDER_CACHES)
            local kill,buffs,update=assert(kh._kills[1]),assert(kh._buffs),assert(hooks.KH_UpdateHUD)
            local function live()
                assert(kh._heist_score_total==130 and kh._kills[1]==kill, 'combat reset on script load')
                assert(kh._panel==panel and alive(panel) and kh._buffs==buffs and kh.RENDER_CACHES==cache)
                assert(hooks.KH_UpdateHUD==update and kh==kyohud and kh==Kyosh1roHUD)
                local names,scores=0,0
                for _,p in ipairs(leaves('text')) do
                    if p.label=='Guard' then names=names+1 end
                    if p.label=='+130' then scores=scores+1 end
                end
                assert(names==1 and scores==1 and label('+10%'))
            end
            live()
            dofile(ModPath..'lua/core.lua');live()
            tick(100.21,.01);live();tick(100.27,.06);live()
            init();tick(100.4)
            assert(kh._heist_score_total==0 and not next(kh._kills))
            assert(not label('Guard') and not label('+130') and not label('+10%'))
        ''')
