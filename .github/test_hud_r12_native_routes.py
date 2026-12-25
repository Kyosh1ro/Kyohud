"""Independent stock destinations: replay their writers, not KyoHUD snapshots.

The local player scene stays mounted for in-heist checks. Phase and VR tests
stop at the original destination; they are not a simulation of a headset or
an end-screen layout. No game code is included in this repository.
"""
import os
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime

import test_hud_world_markers_native as world
from test_hud_r12_player import boot
from test_hud_r12_side_effects import methods


def original(vm, path, cls, names):
    vm.execute(f'{cls}={cls} or {{}}')
    vm.execute(methods(path + '.lua', *(cls + ':' + name for name in names.split())))


def scene(names, *, playing=True):
    vm = boot() if playing else LuaRuntime(unpack_returned_tuples=True)
    original(vm, 'managers/hudmanagerpd2', 'HUDManager', names)
    vm.execute('''
        function instance(class, fields) return setmetatable(fields or {},{__index=class}) end
        function callback(owner,receiver,key) return function(...) return receiver[key](receiver,...) end end
        function math.clamp(v,l,h) return math.max(l,math.min(h,v)) end
        utf8={to_upper=string.upper}
        local base={}
        function base:child(k) return assert(self[k],k) end
        function base:h() return self.height or 100 end
        function base:w() return self.width or 200 end
        function base:set_h(v) self.height=v end
        function base:set_w(v) self.width=v end
        function base:set_width(v) self.width=v end
        function base:set_bottom(v) self.bottom=v end
        function base:set_center_x(v) self.cx=v end
        function base:set_center_y(v) self.cy=v end
        function base:set_center(x,y) self.cx,self.cy=x,y end
        function base:center() return self.cx or 0,self.cy or 0 end
        function base:set_size(w,h) self.width,self.height=w,h end
        function base:set_text(v) self.label=v end
        function base:set_image(v) self.image=v end
        function base:set_alpha(v) self.opacity=v end
        function base:set_color(v) self.tint=v end
        function base:set_visible(v) self.shown=v end
        function base:texture_width() return 16 end
        function base:texture_height() return 12 end
        function base:animate(fn,...) self.anim=coroutine.wrap(fn);self.anim(self,...) end
        function base:stop() self.anim=nil end
        function base:bitmap(d) self.last=instance(base,d);self[d.name or 'last']=self.last;return self.last end
        function base:remove(o) assert(o==self.last);self.last=nil end
        function group(names)
            local p=instance(base)
            for k in names:gmatch('%S+') do p[k]=instance(base) end
            return p
        end
        h=instance(HUDManager)
    ''')
    if playing:
        vm.execute('''
            local color=Color
            Color=setmetatable({white=color(1,1,1,1)}, {__call=function(_,...)return color(...)end})
            h=m;local gauge=P._gauge.health_text
            function stable()
                tick();assert(gauge==P._gauge.health_text and gauge:text()=='75%')
                assert(P:verify());ink(gauge)
            end
            stable()
        ''')
    return vm


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA'), 'PAYDAY 2 sources')
class NativeRoutes(unittest.TestCase):
    def test_waiting_slot_and_join_progress_are_not_a_spawned_players_vitals(self):
        vm = scene('get_waiting_index add_waiting remove_waiting set_dropin_progress')
        original(vm, 'managers/hud/hudwaitinglegend', 'HUDWaitingLegend', 'is_set show_on peer turn_off on_input')
        original(vm, 'managers/hud/hudmissionbriefing', 'HUDMissionBriefing', 'set_dropin_progress')
        original(vm, 'managers/menu/menulobbyrenderer', 'MenuLobbyRenderer', 'set_dropin_progress')
        text = (Path(os.environ['KYOHUD_PD2_LUA']) / 'lib/managers/hud/hudteammate.lua').read_text('utf-8-sig')
        icon = re.search(r'^local function set_icon_data\(.*?^end\b', text, re.M | re.S)[0]
        vm.execute('HUDTeammate=HUDTeammate or {}\n' + icon + '\n' + methods('managers/hud/hudteammate.lua',
                                                                       'HUDTeammate:set_waiting', 'HUDTeammate:is_waiting'))
        vm.execute(r'''
            local waiting=group('name name_bg detection_value');waiting.detection=group('detection_left detection_right')
            for _,k in ipairs({'deploy','throw','perk'}) do waiting[k]=group('amount icon') end
            function waiting:set_lefttop(x,y) self.x,self.y=x,y end
            function waiting:visible() return self.shown end
            function waiting.deploy.icon:set_position(x,y) self.x=x end
            local body=group('');function body:lefttop() return 13,42 end
            function body:world_left() return 13 end;function body:world_top() return 42 end
            local tm=instance(HUDTeammate,{_panel=body,_wait_panel=waiting,_ai=true})
            local peer={};function peer:character() return 'russian' end
            function peer:name() return 'New' end;function peer:level() return 87 end
            function peer:rank() return 0 end;function peer:id() return 3 end
            function peer:profile()
                return {outfit={deployable='bag',deployable_amount=2,grenade='frag',skills={specializations={8,7}}}}
            end
            function peer:grenade_id() return 'frag' end
            local leg=group('');local hits=0;local at=40
            function leg:set_world_leftbottom(x,y) self.x,self.y=x,y end
            local legend=instance(HUDWaitingLegend,{_panel=leg,_all_buttons={{binding='go',callback=function() hits=hits+1 end}}})
            function legend:update_buttons() self._panel:set_visible(true) end
            h._waiting_index={};h._waiting_legend=legend;h._teammate_panels[2]=tm
            h._hud=h._hud or {};h._hud.teammate_panels_data={{taken=true},{taken=false}}
            function h:make_fine_text(p) p:set_w(#p.label*8);p:set_h(16) end
            local waitnet={peer=function(_,id) if id==3 then return peer end end}
            managers.network={session=function() return waitnet end}
            managers.criminals={character_data_by_name=function()return nil end}
            managers.blackmarket={get_suspicion_offset_of_peer=function(_,owner) assert(owner==peer);return .37,false end}
            managers.experience={gui_string=function(_,level,rank,offset) assert(offset==6);return tostring(level),{} end}
            function managers.player:get_max_grenades(k) assert(k=='frag');return 3 end
            tweak_data.screen_colors={text=11};tweak_data.player={};tweak_data.menu={pd2_small_font_size=15}
            tweak_data.equipments={bag={icon='deploy'}};tweak_data.blackmarket={projectiles={frag={icon='throw'}}}
            tweak_data.skilltree={get_specialization_icon_data=function(_,k) assert(k==8);return 'spec',{0,0,16,16} end}
            tweak_data.hud_icons={get_icon_data=function(_,k)return k,{0,0,16,16} end}
            function utf8.len(s) return #s end;function math.round(n) return math.floor(.5+n) end
            function table.contains(t,v) for _,x in pairs(t) do if x==v then return true end end return false end
            local is_server=false;Network={is_server=function()return is_server end}
            Application={time=function() return at end};h:add_waiting(3);assert(not next(h._waiting_index))
            is_server=true;h:add_waiting(3);assert(h._waiting_index[3]==2 and legend:peer()==peer)
            assert(tm:is_waiting() and not body.shown and waiting.x==13 and waiting.y==42 and leg.y==62)
            assert(waiting.name.label==' New (87)' and waiting.name_bg.width==76)
            assert(waiting.detection_value.label==37 and waiting.detection_value.tint==11)
            assert(waiting.deploy.amount.label==2 and waiting.throw.amount.label==3 and waiting.perk.amount.label==7)
            assert(waiting.deploy.icon.image=='deploy' and waiting.throw.icon.image=='throw' and waiting.perk.icon.image=='spec')
            legend:on_input('go');assert(hits==0);at=40.5;legend:on_input('go');assert(hits==1)
            local status=group('');function status:set_font_size(v) self.size=v end
            local r=group('');r.slot_3=group('');r.slot_3.status=status
            h._hud_mission_briefing=instance(HUDMissionBriefing,{_ready_slot_panel=r})
            local saved=alive;function alive(o) return o==r.slot_3 or saved(o) end
            local lobby=instance(MenuLobbyRenderer);lobby:set_dropin_progress(3,19,'join')
            assert(status.shown and status.opacity==1 and status.label=='MENU_WAITING_IS_JOINING 19%')
            lobby:set_dropin_progress(3,82,'load');assert(status.size==15 and status.label=='DEBUG_LOADING_LEVEL 82%')
            h:remove_waiting(3);assert(not tm:is_waiting() and body.shown and not leg.shown)
            assert(not next(h._waiting_index) and not legend:peer());legend:on_input('go');assert(hits==1)
        ''')

    def test_world_bag_signal_and_vehicle_follow_their_own_ids_with_and_without_mod(self):
        for client in (False, True):
            frames = []
            for mod in (False, True):
                vm = world.boot(mod, world.game_chunks(), client, (1920, 1080), 1)
                original(vm, 'managers/hudmanagerpd2', 'HUDManager',
                         'mark_cheater set_ai_stopped set_name_label_carry_info remove_name_label_carry_info '
                         'set_vehicle_label_carry_info set_teammate_carry_info remove_teammate_carry_info')
                original(vm, 'managers/playermanager', 'PlayerManager', 'set_synced_carry remove_synced_carry')
                original(vm, 'managers/hud/hudteammate', 'HUDTeammate', 'peer_id set_cheater')
                vm.globals().active = mod
                frames.append(vm.execute(r'''
                    local remote=s.helper;local other=s.session:local_peer();local motion=remote:unit():movement()
                    function motion:set_visual_carry(k) self.bag=k end
                    local pm=setmetatable({_global={synced_carry={}}},{__index=PlayerManager})
                    local slot=w.mate;function slot:set_carry_info(k,v) self.bag=k;self.value=v end
                    function slot:remove_carry_info() self.bag=nil end
                    managers.loot={get_real_value=function(_,k,n) return n*100 end}
                    for i=1,2 do local t=hud._teammate_panels[i];t.peer_id=HUDTeammate.peer_id end
                    slot.set_cheater=HUDTeammate.set_cheater
                    local name=slot._panel:text({name='name',text='Host',w=96,h=24})
                    hud._hud.teammate_panels_data={{},{}};w.add_label();w.create_vehicle();w.step(.1)
                    local p=w.label.panel;local mark=p:child('cheater');local bag=p:child('bag')
                    local v=w.vehicle_label;local num=v.panel:child('bag_number')
                    local trace={};local function check(wantbag,wantmark)
                        assert(w.label.peer_id==remote:id() and hud:_name_label_by_peer_id(other:id())==nil)
                        assert(p:visible() and p:alpha()>0 and bag:visible()==wantbag and mark:visible()==wantmark)
                        assert(p:child('bag')==bag and p:child('cheater')==mark)
                        if wantmark then assert(mark:text()=='MENU_HUD_CHEATER' and mark:alpha()>0) end
                        if active then assert(s.card_health()=='75%') end
                        trace[#trace+1]=tostring(bag:visible())..':'..tostring(mark:visible())..':'..mark:text()..':'..p:x()
                    end
                    check(false,false);hud:mark_cheater(other:id());check(false,false)
                    hud:mark_cheater(remote:id());check(false,true)
                    pm:set_synced_carry(remote,'gold',3);check(true,true)
                    assert(motion.bag=='gold' and slot.bag=='gold' and slot.value==300)
                    w.step(.01);check(true,true);pm:set_synced_carry(other,'cash',1)
                    pm:remove_synced_carry(other);w.step(.06);check(true,true)
                    hud:set_vehicle_label_carry_info(v.id,true,3);assert(num:visible() and num:text()=='X3')
                    hud:set_vehicle_label_carry_info(v.id,true,2);w.step(.06);assert(num:visible() and num:text()=='X2')
                    hud:set_vehicle_label_carry_info(v.id,false,0);assert(not num:visible() and not v.panel:child('bag'):visible())
                    hud:set_ai_stopped(2,true);check(true,true)
                    pm:remove_synced_carry(remote);check(false,true);assert(not motion.bag and not slot.bag)
                    w.step(.06);check(false,true);hud:_remove_name_label(w.id);assert(not hud:_get_name_label(w.id))
                    w.add_label();w.step(.06);assert(not w.label.bag:visible() and not w.label.panel:child('cheater'):visible())
                    return table.concat(trace,';')
                '''))
            self.assertTrue(frames[0])
            self.assertEqual(*frames)

    def test_stamina_threshold_is_strict_and_recovery_stops_only_its_flash(self):
        vm = scene('set_stamina_value set_max_stamina')
        original(vm, 'managers/hud/hudtemp', 'HUDTemp', 'set_stamina_value set_max_stamina _animate_low_stamina')
        original(vm, 'units/beings/player/playermovement', 'PlayerMovement',
                 '_max_stamina _change_stamina is_above_stamina_threshold')
        vm.execute('''
            local s=group('stamina_bar low_stamina_bar stamina_threshold')
            h._hud_temp=instance(HUDTemp,{_stamina_panel=s})
            local pm=managers.player
            function pm:stamina_addend() return 10 end
            function pm:body_armor_value(k) assert(k=='stamina');return .5 end
            function pm:stamina_multiplier() return 2 end
            local sounds={};local sound={play=function(_,k) sounds[#sounds+1]=k end}
            local u=instance(PlayerMovement,{_STAMINA_INIT=90,_stamina=100,_unit={sound=function()return sound end}})
            tweak_data.player={movement_state={stamina={MIN_STAMINA_THRESHOLD=20}}}
            SoundDevice={set_rtpc=function(_,k,v) assert(k=='stamina');breath=v end}
            Application={time=function() return 0 end}
            u:_change_stamina(-80);stable()
            assert(s.stamina_threshold.cy==80 and s.stamina_bar.height==20 and s.stamina_bar.bottom==100)
            assert(not u:is_above_stamina_threshold() and not s.anim and breath==0)
            u:_change_stamina(-1);assert(s.anim and s.low_stamina_bar.opacity==.5);s.anim();stable()
            u:_change_stamina(2);stable();assert(not s.anim and s.low_stamina_bar.opacity==0)
            assert(u:is_above_stamina_threshold() and s.stamina_bar.height==21)
            u:_change_stamina(200);assert(breath==100 and s.stamina_bar.height==100)
            assert(table.concat(sounds,',')=='fatigue_breath,fatigue_breath_stop')
        ''')

    def test_hit_crit_direction_and_accessibility_dot_have_distinct_owners(self):
        vm = scene('on_hit_confirmed on_headshot_confirmed on_crit_confirmed on_hit_direction '
                   '_create_accessibility get_dot_color set_accessibility_dot_visible '
                   'accessibility_dot_changed accessibility_dot_size_changed')
        original(vm, 'managers/hud/hudhitconfirm', 'HUDHitConfirm',
                 'on_hit_confirmed on_headshot_confirmed on_crit_confirmed _animate_show show_done')
        original(vm, 'managers/hud/hudhitdirection', 'HUDHitDirection',
                 'on_hit_direction _add_hit_indicator _get_indicator_texture _get_indicator_color _animate _remove')
        vm.execute('''
            local enabled,settings={}, {accessibility_dot='red',accessibility_dot_size=6}
            managers.user={get_setting=function(_,k)return settings[k] end,
                add_setting_changed_callback=function(_,k,fn) enabled[k]=fn end}
            local plain,crit=group(''),group('')
            h._hud_hit_confirm=instance(HUDHitConfirm,{_hit_confirm=plain,_crit_confirm=crit})
            h:on_hit_confirmed(2);assert(not plain.anim);settings.hit_indicator=true
            h:on_hit_confirmed(2);h:on_crit_confirmed(.5);stable()
            assert(plain.shown and crit.shown and plain.width==32 and crit.width==8)
            plain.anim(.125);crit.anim(.25);assert(plain.opacity==.5 and not crit.shown)
            h:on_headshot_confirmed(1);assert(plain.width==16);plain.anim(.25);assert(not plain.shown)
            local panel=group('');local d=HUDHitDirection
            d.DAMAGE_TYPES={HEALTH=1,ARMOUR=2,VEHICLE=3};d.DAMAGE_TYPE_NAMES={'health','armor','vehicle'}
            d.PANEL_SIZE=300
            settings.color_blind_hit_direction=true;tweak_data.hud_color_blind_assist={health='distinguishable'}
            h._hud_hit_direction=instance(d,{_hit_direction_panel=panel})
            function unit:camera() return nil end
            h:on_hit_direction({},1,15);local hit=assert(panel.last);hit.anim(.4);stable()
            assert(hit.texture:match('hitdirection_bold$') and hit.opacity==.5 and hit.tint=='distinguishable')
            hit.anim(.41);assert(panel.last==nil)
            local dotroot=group('');tweak_data.accessibility_colors={dot={red='red',white='white'}}
            local script=h.script;function h:script() return {panel=dotroot} end
            h:_create_accessibility({panel=dotroot});local dot=dotroot:child('accessibility_dot')
            assert(dot.shown and dot.width==6 and dot.cx==100 and dot.cy==50 and dot.tint=='red')
            enabled.accessibility_dot_size('size',6,10);enabled.accessibility_dot('key','red','off')
            assert(dot.width==10 and not dot.shown);enabled.accessibility_dot('key','off','red')
            h:set_accessibility_dot_visible(true,'missing');h.script=script;stable()
            assert(dot.shown and dot.tint=='white' and dot.cx==100 and dot.cy==50)
        ''')

    def test_camera_marker_theme_no_feed_chat_and_driving_instruments(self):
        vm = scene('set_access_camera_name set_access_camera_theme set_access_camera_destroyed '
                   'start_access_camera stop_access_camera access_camera_track access_camera_track_max_amount '
                   'start_driving stop_driving set_driving_vehicle_state')
        original(vm, 'managers/hud/hudaccesscamera', 'HUDAccessCamera',
                 'start stop set_camera_name set_camera_theme set_destroyed draw_marker max_markers')
        original(vm, 'managers/hud/huddriving', 'HUDDriving', 'start stop set_vehicle_state')
        vm.execute('''
            local f=group('destroyed_rect tint noise noise2')
            local g=group('camera_name destroyed_rect_bg destroyed_text legend_prev legend_next legend_exit')
            local stock=h._workspace
            local chat={clear=function(self) self.times=(self.times or 0)+1 end};local aux={clear=chat.clear}
            h._hud_chat,h._hud_chat_access,h._hud_chat_ingame=chat,aux,chat
            local c=instance(HUDAccessCamera,{_full_hud_panel=f,_hud_panel=g})
            function c:_animate_date() self.scheduled=true end
            h._hud_access_camera=c;function managers.localization:btn_macro(k) return k end
            h:start_access_camera();assert(c._active and c.scheduled and h._hud_chat==aux and chat.times==1)
            h:set_access_camera_name('north');h:set_access_camera_destroyed(true,true)
            assert(g.camera_name.label=='NORTH' and f.destroyed_rect.shown and not f.tint.shown)
            assert(g.destroyed_text.shown and g.destroyed_text.label=='hud_access_camera_no_feed')
            h:set_access_camera_destroyed(true,false);assert(g.destroyed_text.label=='hud_access_camera_feed_lost')
            h:set_access_camera_destroyed(false,false);assert(not g.destroyed_text.shown and f.tint.shown)
            tweak_data.camera_themes={default={noise_texture='grain',noise2_texture='dust',tint_color=42}}
            h:set_access_camera_theme('missing');assert(f.noise.image=='grain' and f.noise2.image=='dust' and f.tint.tint==42)
            h._workspace={world_to_screen=function(_,cam,pos)assert(cam==c);return {x=pos.x+4,y=pos.y-1}end}
            h:access_camera_track(1,c,{x=10,y=27});local marker=assert(f.last)
            assert(marker.cx==14 and marker.cy==26);h:access_camera_track(1,c,{x=0,y=0})
            assert(marker==f.last and marker.cx==4 and marker.cy==-1);h:access_camera_track_max_amount(0)
            assert(not f.last);h._workspace=stock;stable();h:stop_access_camera()
            assert(h._hud_chat==chat and aux.times==1 and not c._active)
            local p=group('value_speed value_RPM value_gear');h._hud_driving=instance(HUDDriving,{_hud_panel=p})
            h:start_driving();h:set_driving_vehicle_state(65,2500,'3');stable()
            assert(h._hud_driving._active and p.value_speed.label=='65 km/h' and p.value_RPM.label=='2500 rpm')
            assert(p.value_gear.label=='3');h:stop_driving();assert(not h._hud_driving._active)
        ''')

    def test_mutator_refresh_removal_and_stage_transition_are_not_vip(self):
        vm = scene('add_buff remove_buff show_stage_transition update_mutator_hud')
        original(vm, 'managers/hud/hudmutator', 'HUDMutator',
                 'add_buff remove_buff show_stage_transition update')
        original(vm, 'managers/hud/hudmutator', 'MutatorBuffElement', 'set_time_left get_time_left remove')
        vm.execute('''
            local p=group('');local x=instance(HUDMutator,{_buff_list={},_mutator_panel=p,
                _piggy_transition_panel=group('bg_rect'),_transition_text=group(''),_hud_panel=group('')})
            h._hud_mutator=x
            function MutatorBuffElement:new(parent,d)
                parent.last=group('');return instance(self,{_parent_panel=parent,_buff_panel=parent.last,
                    buff_id=d.buff_id,time_left=d.time_left})
            end
            h:add_buff({buff_id='bad',negative=true,time_left=4});local b=assert(x._buff_list[-1])
            h:add_buff({buff_id='bad',negative=true,time_left=9});stable()
            assert(b==x._buff_list[-1] and b:get_time_left()==9 and b.start_time==2)
            h:remove_buff('other');assert(p.last);h:remove_buff('bad');assert(not p.last and not next(x._buff_list))
            h:add_buff({buff_id='good',time_left=0});assert(x._buff_list[0]);h:update_mutator_hud(0,.1)
            assert(not p.last and not next(x._buff_list))
            ExtendedPanel={make_fine_text=function() end,center_panel=function() end}
            local text=managers.localization.text
            function managers.localization:text(k,d) return d.PIGGY_LEVEL..':'..d.PIGGY_PROGRESS end
            h:show_stage_transition(3,40);managers.localization.text=text
            assert(x._transition_text.label=='3:40' and x._piggy_transition_panel.shown)
            h:update_mutator_hud(1,.1);assert(x._piggy_transition_panel.opacity==.5)
            h:update_mutator_hud(2,.11);stable();h:update_mutator_hud(8,6)
            assert(x._piggy_transition_panel.opacity==0)
        ''')

    def test_phase_routes_use_their_own_workspace_and_consume_the_right_saved_choices(self):
        vm = scene('setup_blackscreen_hud set_blackscreen_skip_circle setup_mission_briefing_hud '
                   'set_blackscreen_mid_text blackscreen_fade_in_mid_text blackscreen_fade_out_mid_text '
                   'hide_mission_briefing_hud setup_endscreen_hud show_endscreen_hud hide_endscreen_hud '
                   'setup_lootscreen_hud show_lootscreen_hud hide_lootscreen_hud setup_lootscreen_skirmish_hud '
                   'show_lootscreen_skirmish_hud hide_lootscreen_skirmish_hud', playing=False)
        vm.execute('''
            managers={hud=h};function h:script(k) return k end
            function h:workspace(a,b) assert(a=='fullscreen_workspace' and b=='menu');return 'ws' end
            IngameWaitingForPlayersState={LEVEL_INTRO_GUI='intro',GUI_FULLSCREEN='brief'}
            MissionEndState={GUI_ENDSCREEN='end'};IngameLobbyMenuState={GUI_LOOTSCREEN='loot'}
            GamemodeCrimeSpree={id=2};local mode=1;game_state_machine={gamemode=function()return {id=mode} end}
            local function dest(expected)
                return {new=function(self,gui,...)
                    assert(gui==expected);return {owner=self,args={...},show=function(o)o.on=true end,
                        hide=function(o)o.on=false end,set_skip_circle=function(o,c,t)o.ratio=c/t end}
                end}
            end
            HUDBlackScreen=dest('intro');HUDMissionBriefing=dest('brief')
            HUDStageEndScreen=dest('end');HUDStageEndCrimeSpreeScreen=dest('end')
            HUDLootScreen=dest('loot');HUDLootScreenSkirmish=dest('loot')
            h:setup_blackscreen_hud();h:set_blackscreen_skip_circle(1,4);assert(h._hud_blackscreen.ratio==.25)
            local intro=h._hud_blackscreen
            function intro:set_mid_text(title,body) self.mid=title..':'..body end
            function intro:fade_in_mid_text() self.on=true end
            function intro:fade_out_mid_text() self.on=false end
            h:set_blackscreen_mid_text('day','two');h:blackscreen_fade_in_mid_text()
            assert(intro.mid=='day:two' and intro.on);h:blackscreen_fade_out_mid_text();assert(not intro.on)
            h:setup_mission_briefing_hud();h:hide_mission_briefing_hud()
            assert(h._hud_mission_briefing.on==false and h._hud_mission_briefing.args[1]=='ws')
            for i,owner in ipairs({HUDStageEndScreen,HUDStageEndCrimeSpreeScreen}) do
                mode=i;h:setup_endscreen_hud();h:show_endscreen_hud();local e=h._hud_stage_endscreen
                assert(e.owner==owner and e.on and e.args[1]=='ws');h:hide_endscreen_hud();assert(not e.on)
            end
            h._saved_lootdrop,h._saved_selected,h._saved_card_chosen,h._saved_setup=3,4,5,6
            h:setup_lootscreen_hud();h:show_lootscreen_hud();local a=h._hud_lootscreen
            assert(a.owner==HUDLootScreen and a.on and table.concat(a.args,':')=='ws:3:4:5:6')
            assert(not h._saved_lootdrop and not h._saved_selected and not h._saved_card_chosen)
            h:hide_lootscreen_hud();assert(not a.on);h._saved_lootdrop=9
            h:setup_lootscreen_skirmish_hud();h:show_lootscreen_skirmish_hud();local b=h._hud_lootscreen
            assert(b.owner==HUDLootScreenSkirmish and b.on and table.concat(b.args,':')=='ws:9:6')
            h:hide_lootscreen_skirmish_hud();assert(not b.on and not h._saved_lootdrop)
        ''')

    def test_vr_hand_coordinates_and_editor_reset_are_native_not_empty_relays(self):
        vm = scene('set_ai_stopped', playing=False)
        original(vm, 'managers/hudmanager', 'HUDManager', 'on_simulation_ended update_vehicle_label_by_id')
        original(vm, 'managers/hudmanagervr', 'HUDManagerVR', 'link_ammo_hud bind_watch_to_hand')
        original(vm, 'managers/hud/vr/hudteammatevr', 'HUDTeammateVR', 'set_hand')
        vm.execute('''
            local t=group('');local writes={};HUDManager.PLAYER_PANEL=4
            function t:set_x(x) self.left=x end
            function t:shape() return self.left,0,9,10 end
            local slot=instance(HUDTeammateVR,{_ammo_panel=t,_ammo_flash={set_shape=function(_,x)writes.x=x end},
                _radial_health_panel={set_x=t.set_x},_stamina_panel={set_x=t.set_x}})
            local v=instance(HUDManagerVR,{_teammate_panels={[4]=slot},_controller_assist_panel={set_x=t.set_x},
                _ammo_ws={set_linked=function(_,w,h,obj)assert(w==300 and h==200 and obj.glove) end},_holo_ws={}})
            Idstring=function(s)return s end;PlayerHand={RIGHT=1,hand_id=function(k)return k end}
            local glove={glove=true,position=function()return 1 end};local hand={rotation=function() return 1 end,
                get_object=function(_,k) return k=='g_glove' and glove or k end}
            Vector3=function(x) return {rotate_with=function() return x end} end
            v._watch_ws={set_object=function(_,w,d,obj) assert(obj=='player_hud_watch') end,show=function(o)o.on=true end}
            v:bind_watch_to_hand(hand);assert(v._watch_ws.on)
            for _,side in ipairs({1,2,1}) do
                v:link_ammo_hud(hand,side);assert(writes.x==(side==1 and 100 or 0))
                assert(slot._stamina_panel.left==(side==1 and 15 or 215) and t.left==v._controller_assist_panel.left)
            end
            h._teammate_panels={[4]=slot,[2]={_ai=false,_panel=group('')}}
            h:set_ai_stopped(2,true);h:set_ai_stopped(4,true);assert(not h._teammate_panels[2]._panel.last)
            local label={id=17,text=group(''),character_name='van'};h._hud={name_labels={label}}
            function h:align_teammate_name_label() end
            h:update_vehicle_label_by_id(17,2);assert(label.text.label=='(2) VAN')
            h:update_vehicle_label_by_id(18,3);assert(label.text.label=='(2) VAN')
            h:update_vehicle_label_by_id(17,0);assert(label.text.label=='VAN')
            local events={};function h:remove_updator(k) events[#events+1]=k end
            function h:end_assault() events[#events+1]='end' end
            function slot:remove_panel() events[#events+1]='remove' end
            function slot:add_panel() events[#events+1]='add' end
            h._hud_heist_timer={reset=function() events[#events+1]='reset' end}
            h:on_simulation_ended();assert(table.concat(events,':')=='point_of_no_return:end:remove:add:reset')
        ''')
