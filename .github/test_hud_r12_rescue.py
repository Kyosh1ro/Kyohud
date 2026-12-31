"""Received assistance: use the actual HUD routes, never complete the rescue locally."""
import json
import os
import unittest
from pathlib import Path

import test_hud_exclusive_interaction_bar as holds


# Separate downed and gameplay HUD scripts, just like HUDManager:script.
BEFORE = r'''
function manager:update(t,dt) end
PlayerBase.PLAYER_DOWNED_HUD='downed'
manager._pd2_hud_interaction=nil
local old=manager.script
function manager:script(id)
    if id==PlayerBase.PLAYER_DOWNED_HUD then return down_gui end
    return old(self,id)
end
assert(loadstring([[
function HUDManager:pd_start_progress(current,total,msg,icon)
    if not self:script(PlayerBase.PLAYER_DOWNED_HUD) then return end
    assert(not showing(),'duplicate rescue')
    circles=circles+1; self._pd2_hud_interaction={duration=total,msg=msg}
    self._hud_player_downed:hide_timer()
end
function HUDManager:pd_stop_progress()
    if not self:script(PlayerBase.PLAYER_DOWNED_HUD) then return end
    self._pd2_hud_interaction=nil; self._hud_player_downed:show_timer()
end
]],'@lib/managers/hudmanager.lua'))()
'''
READY = r'''
manager:remove_interact()
state._interact_expire_t=nil; state._interact_params=nil
circles,pauses,unpauses,hides,shows,sent,now=0,0,0,0,0,0,0
local panel=panel_double:panel({name='downed',w=1280,h=720})
down_gui={panel=panel}
local down={_hud=down_gui,_hud_panel=panel}
manager._hud_player_downed=down
function down:hide_timer() hides=hides+1 end
function down:show_timer() shows=shows+1 end
function manager:pd_pause_timer() pauses=pauses+1 end
function manager:pd_unpause_timer() unpauses=unpauses+1 end
function tick(dt) now=now+dt; manager:update(now,dt) end
function caption() return foundation:child('kyohud_rescuer') end
function utf8.len(s) return (select(2,s:gsub('[^\128-\191]',''))) end
function utf8.sub(s,a,b)
    local n,r=0,''
    for c in s:gmatch('[^\128-\191][\128-\191]*') do n=n+1; if n>=a and n<=b then r=r..c end end
    return r
end
function managers.localization:text(k) return words[k] or k end
Network={is_server=function() return server end}
peers={}
function add_peer(i,name) peers[i]={id=function() return i end,name=function() return name end} end
add_peer(2,'Zoé%'); add_peer(3,'Wolf')
session={peer=function(_,id) return peers[id] end,send_to_peers=function() sent=sent+1 end}
managers.network={session=function() return session end}
tweak_data.chat_colors={Color(.4,.8,.2),Color(.3,.8,1),Color(.66,.34,.1),Color(.4,.3,.2),Color(.6,.7,.8)}
tweak_data.interaction={revive={timer=6}}
PlayerDamage={_unit=player,_downed_paused_counter=0}
d=PlayerDamage
function player:character_damage() return d end
function d:need_revive() return true end
function d:on_downed() end
function d:on_incapacitated() end
function d:on_arrested() end
function d:get_paused_counter_name_by_peer(i) return self.map and self.map[i] end
function d:set_peer_paused_counter(i,name) if i then self.map=self.map or {}; self.map[i]=name end end
function d:pause_downed_timer(t,id)
    self._downed_paused_counter=self._downed_paused_counter+1
    self:set_peer_paused_counter(id,'downed')
    if self._downed_paused_counter==1 then
        manager:pd_pause_timer(); manager:pd_start_progress(0,t or 6,'debug_interact_being_revived','interaction_help')
    end
    if server then sent=sent+1 end
end
function d:unpause_downed_timer(id)
    self._downed_paused_counter=self._downed_paused_counter-1
    self:set_peer_paused_counter(id,nil)
    if self._downed_paused_counter==0 then manager:pd_unpause_timer(); manager:pd_stop_progress() end
    if server then sent=sent+1 end
end
'''


def rescue(lang='french', native=False, before=''):
    vm=holds.boot(lang,1280,720,BEFORE+before)
    vm.globals().words=vm.table_from(json.loads(holds.contents(f'loc/{lang}.json')))
    vm.execute(READY)
    if native:
        lib=Path(os.environ['KYOHUD_PD2_LUA'])/'lib'
        source=(lib/'units/beings/player/playerdamage.lua').read_text(encoding='utf-8-sig')
        for name in ('pause_downed_timer','unpause_downed_timer','get_paused_counter_name_by_peer','set_peer_paused_counter'):
            vm.execute(holds.GameRelayTests.method(source,'PlayerDamage',name))
    context='lib/units/beings/player/playerdamage'
    vm.globals().RequiredScript=context
    hook,=[h for h in json.loads(holds.contents('mod.txt'))['hooks']
           if h['hook_id']==context and h['script_path']=='lua/ky_playerdamage.lua']
    vm.execute(holds.contents(hook['script_path']),name='@'+hook['script_path'])
    return vm


class Rescue(unittest.TestCase):
    def test_remote_peer_interrupt_and_wait_for_confirmation(self):
        for server in (False,True):
            with self.subTest(server=server):
                vm=rescue()
                vm.globals().server=server
                vm.execute('''
                    d:pause_downed_timer(6,2)
                    assert(d._downed_paused_counter==1 and pauses==1 and hides==1)
                    assert(circles==0 and showing(),'stock revive circle still built')
                    local b,c=bar(),caption()
                    assert(c:visible() and c:text()=='Zoé% vous réanime' and c:y()+c:h()<=b:y())
                    assert(c._ranges[1]==tweak_data.chat_colors[2] and c._ranges[4]==c._ranges[1] and c._ranges[5]~=c._ranges[1])
                    local f,t=b:child('fill'),b:child('track')
                    assert(b:child('bg'):h()==28 and t:x()==32 and not b:child('tile'))
                    assert(b:child('seconds'):x()-t:x()-t:w()==8)
                    assert(f:color().r==1 and f:color().g==.6 and f:color().b==.1 and f:alpha()==1)
                    local count=_alloc_count()
                    tick(.001);tick(2.999)
                    assert(f:w()==t:w()/2 and b:child('seconds'):text()=='3,0 s' and _alloc_count()==count)
                    d:unpause_downed_timer(2)
                    assert(not showing() and not caption() and unpauses==1 and shows==1 and circles==0)
                    d:pause_downed_timer(4,3); tick(4);tick(.125)
                    assert(showing() and caption():text()=='Wolf vous réanime' and caption()._ranges[1]==tweak_data.chat_colors[3])
                    assert(bar():child('fill'):w()==bar():child('track'):w() and bar():child('seconds'):text()=='0,0 s')
                    assert(d._downed_paused_counter==1 and sent==(server and 3 or 0))
                    manager:pd_stop_progress()
                    assert(not caption() and not showing() and shows==2 and hides==2 and unpauses==1 and flashes==0)
                    state._interact_params=params; state._interact_expire_t=9
                    manager:show_interact({text='Repair'}); manager:show_interaction_bar(0,8)
                    assert(showing() and bar():child('fill'):color().b==.95 and not caption())
                ''')

    @unittest.skipUnless(os.environ.get('KYOHUD_PD2_LUA'), 'optional game source')
    def test_native_counter_events_multiple_helpers_and_ai(self):
        vm=rescue(native=True)
        vm.execute('''
            server=true; d:pause_downed_timer(5,2);tick(1);d:pause_downed_timer(6,3)
            assert(showing() and pauses==1 and hides==1 and circles==0)
            assert(caption():text()=='Réanimation en cours' and bar():child('seconds'):text()=='4,0 s')
            d:unpause_downed_timer(2); assert(caption():text()=='Wolf vous réanime')
            d:unpause_downed_timer(3);assert(not showing() and sent==4)
            local ai={}; state._revive_SO_data={unit=player,rescuer=ai}
            managers.criminals={character_data_by_unit=function(_,u) assert(u==ai);return {ai=true} end,
                character_name_by_unit=function() return 'dallas' end,character_color_id_by_unit=function() return 5 end}
            words.menu_dallas='Dallas'; d:set_peer_paused_counter(2,'downed') -- stale map from a previous revive
            d:pause_downed_timer();assert(caption():text()=='Dallas vous réanime' and caption()._ranges[6]==tweak_data.chat_colors[5])
            d:unpause_downed_timer();state._revive_SO_data.sympathy_civ={}
            d:pause_downed_timer();assert(caption():text()=='Réanimation en cours')
            d:unpause_downed_timer();assert(not showing() and not caption())
        ''')

    def test_loss_or_disable_returns_only_the_remaining_time_to_stock(self):
        for fault in ("caption():set_text('stale');tick(.01)","bar():child('track'):set_alpha(0);tick(.01)",
                      "kyohud.settings.enable_interaction_bar=false;rt:refresh_settings(manager)"):
            with self.subTest(fault=fault):
                vm=rescue('english')
                vm.execute("d:pause_downed_timer(5,2);tick(2);assert(showing() and caption():text()=='Zoé% is reviving you')")
                vm.execute(fault)
                vm.execute('''
                    assert(not showing() and not caption() and circles==1 and pauses==1 and unpauses==0)
                    local ring=manager._pd2_hud_interaction
                    assert(ring.duration<=3 and ring.duration>=2.98 and ring.msg=='debug_interact_being_revived')
                    kyohud.settings.enable_interaction_bar=true;tick(.1);assert(circles==1 and not showing())
                    d:unpause_downed_timer(2);assert(not manager._pd2_hud_interaction and shows==1)
                ''')

    def test_no_zero_length_restart_or_late_replacement_of_the_stop_route(self):
        vm=rescue()
        vm.execute('''
            d:pause_downed_timer(1,2);tick(1.05);assert(showing())
            kyohud.settings.enable_interaction_bar=false;rt:refresh_settings(manager)
            assert(not showing() and not caption() and circles==0 and shows==0)
            d:unpause_downed_timer(2);assert(shows==1)
            local stop=manager.pd_stop_progress
            function manager:pd_stop_progress() return stop(self) end
            kyohud.settings.enable_interaction_bar=true
            d:pause_downed_timer(4,2);assert(circles==1 and not showing() and not caption())
            d:unpause_downed_timer(2);assert(shows==2)
        ''')

    def test_names_in_noninitial_position_and_unknown_source(self):
        vm=rescue()
        vm.execute('''
            words.ky_hud_rescuer='救助中：%s';d:pause_downed_timer(5,2)
            local label=caption()
            assert(label:text()=='救助中：Zoé%' and label._ranges[5]==tweak_data.chat_colors[2])
            assert(not label._ranges[4] and label._ranges[8] and not label._ranges[9])
            d:unpause_downed_timer(2);peers[2]=nil; d:pause_downed_timer(3,2)
            assert(caption():text()=='Réanimation en cours' and not caption()._ranges and circles==0)
        ''')

    def test_foreign_surface_freeing_and_disabled_stay_native(self):
        vm=rescue()
        vm.execute('''
            manager:pd_start_progress(0,5,'debug_interact_being_freed','interaction_free')
            assert(circles==1 and not showing()); manager:pd_stop_progress()
            local foreign=foundation:text({name='kyohud_rescuer',text='Other'})
            d:pause_downed_timer(5,2);assert(circles==2 and not showing());d:unpause_downed_timer(2)
            assert(foreign==caption() and foreign:text()=='Other' and foreign:visible())
            foundation:remove(foreign);kyohud.settings.enable_interaction_bar=false
            d:pause_downed_timer(5,2);assert(circles==3 and not showing());d:unpause_downed_timer(2)
        ''')


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativeRescue(unittest.TestCase):
    def test_registered_dispatch_real_game_and_bounded_probe(self):
        import test_hud_local_downed_native as host
        from test_hud_r12_detection import interaction_sources
        from test_hud_r12_side_effects import dispatcher
        from test_kyodebug_focus import load, perf
        from lupa.luajit21 import LuaRuntime

        observed=[]
        for capture in (False,True):
            vm=LuaRuntime(unpack_returned_tuples=True)
            vm.globals().ModPath=host.ROOT.as_posix()+'/'
            vm.execute(host.STUBS+host.ROSTER_SETUP)
            vm.execute(host.read(host.FIXTURE/'host.lua'))
            for name,src in host.original_chunks(os.environ['KYOHUD_PD2_LUA']):
                path='managers/hudmanager' if name.startswith('HUDManager:pd_') else name
                vm.execute(src,name='@lib/'+path+'.lua')
            vm.execute(interaction_sources()+dispatcher()+r"""
                s=scene; hud=s.hud; d=s.damage; rpc=s.rpc
                LogLevel={ERROR=1}; BLT={Log=function(_,level,msg)
                    if msg:find('pd_start_progress') or msg:find('pd_stop_progress') then error(msg) end
                end}
                local P=getmetatable(panel_double).__index
                local text=P.text
                function P:text(cfg)
                    local t=text(self,cfg)
                    if type(cfg)=='table' then t._vertical=cfg.vertical end
                    return t
                end
                function P:vertical() return self._vertical end
                utf8.len=string.len
                function s.helper:name() return 'Helper' end
                tweak_data.chat_colors={[2]=Color(.1,.7,.5)}
                local loc=managers.localization.text
                function managers.localization:text(k,...)
                    if k=='ky_hud_being_revived' then return 'Being revived' end
                    if k=='ky_hud_rescuer' then return '%s is reviving you' end
                    return loc(self,k,...)
                end
            """)
            for module in (*host.CLASSES,*host.METHODS):
                context='lib/'+module
                vm.globals().RequiredScript=context
                for hook in json.loads(holds.contents('mod.txt'))['hooks']:
                    if hook['hook_id']==context:
                        path=hook['script_path']
                        vm.execute(holds.contents(path),name='@mods/kyodev/'+path)
            vm.execute("""
                kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true
                kyohud.settings.enable_interaction_bar=true
                lines={};function log(s) lines[#lines+1]=s end
                clocks=0;os.clock=function() clocks=clocks+1;return clocks*.001 end
                hud:_create_downed_hud();hud:init_finalize()
            """)
            if capture:
                load(vm,'interaction')
            vm.execute('s.frame(.1);s.frame(25);assert(clocks==0); d._uppers_elapsed=s.time')
            points=[]
            for phase,action in host.STEPS:
                vm.execute(action,name='@scenario/'+phase)
                active=phase in ('started','half_before_hud','half_after_hud','restarted','full','awaiting_confirmation')
                state=vm.execute("""
                    local root=assert(kyohud.hud.runtime._root_panel)
                    local b,c=root:child('kyohud_interaction_bar'),root:child('kyohud_rescuer')
                    local visible=b and b:visible() and root:visible()
                    assert(s.rings_built==0 and not hud._pd2_hud_interaction,'unexpected native circle')
                    if visible then assert(c and c:visible() and c:text()=='Helper is reviving you') else assert(not c) end
                    return not not visible,visible and b:child('fill'):w()/b:child('track'):w(),s.gui_hud.timer:alpha(),
                        d._downed_timer,d._downed_paused_counter,table.concat(s.gui,','),table.concat(s.broadcasts,',')
                """)
                self.assertEqual(active,state[0],phase)
                if active:
                    self.assertAlmostEqual(.65,state[2])
                if phase=='half_after_hud':
                    self.assertAlmostEqual(.5,state[1]); self.assertEqual(26,state[3])
                if phase in ('full','awaiting_confirmation'):
                    self.assertEqual((1,.65,25,1),state[1:5]); self.assertNotIn('revived',state[-1])
                points.append(state)
            observed.append(points)
            vm.execute('s.frame(21);local stop=clocks;s.frame(.1);assert(clocks==stop)')
        self.assertEqual(observed[0],observed[1])
        report=perf(vm)
        self.assertEqual(report.count('PERF SUMMARY'),1)
        for key in ('rescue_open','rescue_step','rescue_helper'):
            self.assertRegex(report,'phase='+key+r' n=[1-9]')
        self.assertNotIn('Helper',report)
