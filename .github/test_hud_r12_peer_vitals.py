"""Remote vitals and timed HUD signals, from a stock relay to visible crew primitives."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import test_hud_crew_dropin_h5 as dropin
import test_hud_crew_remote_deck_writers as writers
import test_hud_r12_arrival as dr
from test_hud_r12_bot_clock import bot_clock
from test_hud_r12_native_routes import original
from test_hud_r12_player import boot
from test_hud_r12_side_effects import methods


class CrewAbsorbExit(unittest.TestCase):
    def test_terminal_zero_only_retires_the_current_peer_on_the_setter_boundary(self):
        vm = writers.remote_deck_runtime()
        vm.execute(r'''
            _start_absorb(1); _scan(1,60)
            local top=C._cards[2]._deck_absorb_top
            assert(top:visible() and _crew_abs_shield:alpha()==0 and _crew_abs_health:alpha()==0)
            local stale=setmetatable({_ai=false,_peer_id=2,_id=2},{__index=HUDTeammate})
            stale:set_absorb_active(0);assert(top:visible() and _crew_entry._absorb_active_amount==1)
            _crew_entry:set_absorb_active(0)
            assert(_crew_entry._absorb_active_amount==0 and _crew_abs_shield:color().r>0)
            assert(not top:visible(),'terminal event left a blue contour')
            local hidden,leaks=_scan(61,155)
            assert(hidden==0 and leaks==0 and not top:visible() and _crew_abs_shield:color().r>0)
            _crew_entry:set_absorb_active(1);_scan(156,215)
            assert(top:visible() and _crew_abs_shield:alpha()==0 and C._cards[2]:verify_deck())
        ''')


def deck():
    # Install the source methods before the actual mediation chunk wraps them.
    source = methods('managers/hud/hudteammate.lua', 'HUDTeammate:_animate_update_absorb',
                     'HUDTeammate:animate_update_absorb_active', 'HUDTeammate:set_absorb_active')
    with patch.object(writers, 'REMOTE_WRITERS', writers.REMOTE_WRITERS + '\n' + source):
        vm = writers.remote_deck_runtime()
    original(vm, 'network/handlers/unitnetworkhandler', 'UnitNetworkHandler',
             'sync_damage_absorption_hud sync_ability_hud sync_swansong_hud sync_swansong_timer')
    original(vm, 'managers/hudmanagerpd2', 'HUDManager', 'get_teammate_panel_by_peer activate_teammate_ability_radial')
    vm.execute(methods('managers/hud/hudteammate.lua', 'HUDTeammate:activate_ability_radial',
                       'HUDTeammate.activate_ability_radial_anim', 'HUDTeammate:peer_id'))
    vm.execute(r'''
        h=managers.hud;peer=managers.network:session():peer(2);c=C._cards[2];u=peer:unit();net=UnitNetworkHandler
        for _,p in ipairs(h._teammate_panels) do p.peer_id=HUDTeammate.peer_id end
        net._gamestate_filter={any_ingame='heist'}
        function net._verify_gamestate(k) return k=='heist' end
        function net._verify_sender(s) if s==peer then return peer end end
        heist=100;managers.game_play_central={get_heist_timer=function() return heist end}
        local t=1.1
        function move(dt)
            _KY_step_animations(dt);assert(not _KY_ANIM_ERROR,tostring(_KY_ANIM_ERROR))
            t=t+dt;R:update(h,t,dt)
        end
        function ink(item)
            assert(c:verify_deck() and C:_verify_render() and C._root:visible() and c.root:visible())
            repeat assert(item:visible() and item:alpha()>0 and item:w()>0 and item:h()>0);item=item:parent()
            until item==panel_double
        end
    ''')
    return vm


def remote_ability():
    vm = deck()
    original(vm, 'managers/hudmanagerpd2', 'HUDManager', 'set_teammate_ability_radial')
    original(vm, 'managers/hud/hudteammate', 'HUDTeammate', 'set_ability_radial')
    vm.globals().RequiredScript = 'lib/managers/hudmanagerpd2'
    script = Path(__file__).resolve().parents[1] / 'lua/hud/equipment.lua'
    vm.execute(script.read_text('utf-8-sig'), name='@mods/kyodev/lua/hud/equipment.lua')
    vm.execute(r'''
        sec=1.1;clock={time=function() return sec end};TimerManager={game=function() return clock end}
        local step=move
        function move(dt) sec=sec+dt;step(dt) end
        panel=_crew_radial:panel({name='radial_ability'})
        panel:set_shape(0,0,60,60);panel:set_visible(false);panel:set_alpha(.7)
        meter=panel:bitmap({name='ability_meter'});meter:set_shape(0,0,60,60)
        meter:set_visible(true);meter:set_alpha(1);meter:set_color(Color(1,0,0,0))
        icon=panel:bitmap({name='ability_icon'});icon:set_visible(true);icon:set_alpha(1)
        local text,fill=c._deck_hacker_text,c._deck_hacker_fill
        function progress(ratio,label)
            assert(C._root:visible() and c.root:visible(),'remote ability hid the crew')
            assert(text:visible() and text:text()==label,'wrong initial progress: '..text:text())
            ink(text);ink(fill);assert(panel:visible() and panel:alpha()==0)
            assert(math.abs(fill:w()/c._hp_bg:w()-ratio)<.0001)
            assert(meter:visible() and icon:visible() and not R._copr_binding and not c._deck_copr_text:visible())
        end
    ''')
    return vm


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA'), 'PAYDAY 2 Lua sources')
class PeerSignals(unittest.TestCase):
    def test_valid_mugshot_and_network_path_are_not_two_measures_of_health(self):
        relay = methods('network/handlers/unitnetworkhandler.lua', 'UnitNetworkHandler:set_health',
                        'UnitNetworkHandler:set_armor', 'UnitNetworkHandler:set_revives')
        for server in (False, True):
            with self.subTest(server=server), patch.object(dropin, 'NATIVE_RPC', relay):
                vm = dr.arrival()
                vm.globals().server = server
                original(vm, 'managers/hudmanager', 'HUDManager', 'set_mugshot_health set_mugshot_armor')
                vm.execute(r'''
                    function Network:is_server() return server end
                    function Network:is_client() return not server end
                    mgr.set_mugshot_health=HUDManager.set_mugshot_health
                    mgr.set_mugshot_armor=HUDManager.set_mugshot_armor
                    mgr._hud.mugshots={{id=91,character_name_id='russian',peer_id=host:id()}}
                    function managers.criminals:character_data_by_name(k) assert(k=='russian');return record.data end
                    function host_unit:unit_data() return {mugshot_id=91} end
                    UnitNetworkHandler:set_revives(host_unit,4,true,host)
                    mgr:set_mugshot_health(91,.65);mgr:set_mugshot_armor(91,.8);frame(1.59)
                    check_vitals(.65,.8,'3');assert(a._health_data.total==1 and damage_events==0)
                    mgr:set_mugshot_health(92,.01);mgr:set_mugshot_armor(nil,0);frame(1.60);check_vitals(.65,.8,'3')
                    UnitNetworkHandler:set_health(host_unit,65,.4,host)
                    UnitNetworkHandler:set_armor(host_unit,80,.3,host);frame(1.66);check_vitals(.65,.8,'3')
                    assert(damage_events==1 and A:get_actor(2).health.total==40 and A:get_actor(2).armor.total==30)
                    mgr:set_mugshot_health(91,0);mgr:set_mugshot_armor(91,0);frame(1.72);check_vitals(0,0,'3')
                    mgr:set_mugshot_health(91,.65);mgr:set_mugshot_armor(91,.8);frame(1.78);check_vitals(.65,.8,'3')
                    frame(2.40);check_vitals(.65,.8,'3');assert(damage_events==1)
                ''')

    def test_husk_fatal_and_recovered_never_display_an_inherited_local_health_ratio(self):
        vm = bot_clock(False, False)
        original(vm, 'units/player_team/huskteamaidamage', 'HuskTeamAIDamage', '_on_fatal sync_unit_recovered')
        original(vm, 'units/player_team/teamaidamage', 'TeamAIDamage', 'health_ratio')
        vm.execute(r'''
            managers.groupai={state=function() return {on_criminal_recovered=function(_,u)
                assert(u==bot);reports=(reports or 0)+1
            end} end}
            local reads=0
            cd._health_ratio=.8
            function cd:health_ratio() reads=reads+1;return TeamAIDamage.health_ratio(self) end
            local function unknown()
                assert(card.root==root and root:visible() and C:_verify_render())
                assert(reads==0 and card._health_fill:w()==0 and not card._health_text:visible())
                assert(not card._presented_actor.health and not card._presented_actor.bleedout)
            end
            step(.6);unknown();expect('AI')
            cd:_on_fatal();step(.06);unknown();expect('DOWN',240)
            running(.1);step(.01);unknown();expect('DOWN',240);assert(timer:text()=='12')
            cd:sync_unit_recovered();step(.06);unknown();expect('AI');assert(not timer:visible() and reports==1)
            cd._health_ratio=.12;step(.6);unknown();expect('AI')
        ''')

    def test_explicit_peer_zero_retires_the_contour_even_when_the_animation_keeps_ink(self):
        vm = deck()
        vm.execute(r'''
            _crew_abs_health:animate(callback(_crew_entry,_crew_entry,'animate_update_absorb_active'))
            local outline={c._deck_absorb_left,c._deck_absorb_top,c._deck_absorb_right,c._deck_absorb_bottom}
            local top=c._deck_absorb_top
            local function signal(v) net:sync_damage_absorption_hud(v,peer) end
            signal(1);for i=1,60 do move(1/60) end
            local function full()
                for i=1,4 do ink(outline[i]) end
                ink(c._deck_absorb_armor);ink(c._deck_absorb_hp)
                assert(math.abs(c._deck_absorb_armor:w()/c._ar_bg:w()-.8)<.001)
                assert(math.abs(c._deck_absorb_hp:w()/c._hp_bg:w()-.2)<.001)
                assert(_crew_abs_shield:alpha()==0 and _crew_abs_health:alpha()==0)
            end
            full();net:sync_damage_absorption_hud(0,{});full()
            assert(_crew_entry._absorb_active_amount==1)
            local function gone()
                assert(_crew_entry._absorb_active_amount==0 and c._deck_absorb_top==top)
                for i=1,4 do assert(not outline[i]:visible(),'stale peer contour on confirmed zero') end
                assert(not c._deck_absorb_armor:visible() and not c._deck_absorb_hp:visible())
                assert(c.root:visible() and c:verify_deck() and C:_verify_render())
                for _,p in ipairs({_crew_abs_shield,_crew_abs_health}) do
                    if p:visible() then assert(p:alpha()==0,'native duplicate') end
                end
            end
            local sync,calls=R._sync_crew_perkdeck,0
            function R:_sync_crew_perkdeck(...) calls=calls+1;return sync(self,...) end
            signal(0);gone();assert(calls==1);signal(0);gone();assert(calls==1)
            move(.01);gone();move(.06);gone()
            for i=1,85 do move(1/60) end
            assert(_crew_abs_shield:visible() and _crew_abs_shield:color().r>0,'native residue not exercised')
            gone();top:set_visible(true);assert(not c:verify_deck());move(.01);gone()
            signal(1);for i=1,60 do move(1/60) end;full()
            h:set_info_meter(2,{current=.4,total=.7,max=1});move(.2);ink(c._deck_maniac)
            local other=setmetatable({_id=2,_ai=false,_peer_id=2},{__index=HUDTeammate})
            local prev=calls;other:set_absorb_active(0);assert(calls==prev);full()
            signal(0);gone();ink(c._deck_maniac);assert(_crew_meter:alpha()==0)
            assert(_crew_abs_shield:alpha()==0);_crew_abs_shield:set_alpha(.37)
            signal(0);assert(_crew_abs_shield:alpha()==.37,'repeated zero stole external alpha')
        ''')

    def test_zero_on_a_throttled_update_preserves_visual_fallback_on_failed_retirement(self):
        deck().execute(r'''
            _start_absorb(1);for i=1,45 do move(1/60) end
            local p=c._deck_absorb_top;ink(p);assert(_crew_abs_shield:alpha()==0)
            local write=p.set_visible
            function p:set_visible(on) if on then return write(self,on) end end
            net:sync_damage_absorption_hud(0,peer);assert(not c:verify_deck(),'stale certificate after retirement refused')
            assert(not _deck_group() and _crew_abs_shield:alpha()>0,'bad certificate retained the lease')
            p.set_visible=write;move(.01);move(.06)
            assert(not p:visible() and c._deck_absorb_top==p and c:verify_deck() and _crew_abs_shield:alpha()==0)
            R:unmount();assert(_crew_abs_shield:alpha()>0 and not _deck_group())
        ''')

    def test_peer_ability_opens_before_the_first_animation_resume(self):
        remote_ability().execute(r'''
            -- Both the local activation and the local HUD writer can publish the timer.
            net:sync_ability_hud(106,6,{});assert(not panel:visible())
            net:sync_ability_hud(106,6,peer);assert(panel:visible() and meter:color().r==0)
            progress(1,'100%');R:_apply_native_priority(nil);progress(1,'100%')
            move(.03);progress(.995,'100%')
            net:sync_ability_hud(106,6,peer);progress(1,'100%')
            move(1.5);progress(.75,'75%');move(4.51)
            assert(not panel:visible() and panel:alpha()==.7 and not c._deck_hacker_text:visible())
        ''')

    def test_peer_ability_covers_clock_skew_until_the_meter_enters_range(self):
        remote_ability().execute(r'''
            -- The sender's heist clock is 50 ms ahead; the stock writer does not clamp.
            net:sync_ability_hud(110.05,10,peer);move(.01)
            assert(math.abs(meter:color().r-1.004)<.00001)
            progress(1,'100%');move(.025);progress(1,'100%')
            move(.075);progress(.994,'99%');move(1);progress(.894,'89%')
            move(9);assert(not panel:visible() and panel:alpha()==.7 and C._root:visible())
        ''')

    def test_repeated_remote_start_during_confirmed_clock_skew(self):
        remote_ability().execute(r'''
            -- over() yields before writing; the preceding, confirmed sample is still on the same meter.
            net:sync_ability_hud(110.05,10,peer);move(.01);progress(1,'100%')
            local before=meter:color().r;assert(before>1)
            heist=100.01;net:sync_ability_hud(110.05,10,peer)
            assert(meter:color().r==before);progress(1,'100%');move(.01);progress(1,'100%')
            heist=100.02;net:sync_ability_hud(106.02,10,peer);progress(.6,'60%')
            move(.01);progress(.599,'60%');move(6);assert(panel:alpha()==.7 and not c._deck_hacker_text:visible())
        ''')

    def test_remote_start_arbitrates_and_tracks_a_new_sample_on_a_frozen_clock(self):
        remote_ability().execute(r'''
            local calls=0;local priority=R._apply_native_priority
            function R:_apply_native_priority(...)
                calls=calls+1;return priority(self,...)
            end
            net:sync_ability_hud(106,10,peer);progress(.6,'60%')
            assert(calls>0,'peer takeover bypassed native arbitration')
            meter:set_color(Color(1,.7,1,1));R:update(h,1.101,.001)
            progress(.7,'70%')
            move(.1);progress(.59,'59%')
        ''')

    def test_remote_start_does_not_authorize_unrelated_previous_overflow(self):
        remote_ability().execute(r'''
            net:sync_ability_hud(110.05,10,peer);move(.01);progress(1,'100%')
            meter:set_color(Color(1,1.04,1,1));heist=100.01;net:sync_ability_hud(106.01,10,peer)
            assert(panel:alpha()==.7 and not c._deck_hacker_text:visible(),'unqualified old sample was masked')
        ''')

    def test_unconfirmed_or_superseded_peer_meter_yields(self):
        remote_ability().execute(r'''
            net:sync_ability_hud(110.05,10,peer);move(.01);progress(1,'100%')
            meter:set_color(Color(1,1.08,1,1));R:update(h,1.111,.001)
            assert(panel:alpha()==.7 and not C._root:visible(),'unrelated overflow was masked')
            move(.6);progress(.944,'94%')
            meter:set_color(Color(1,1.001,1,1));R:update(h,1.711,.001)
            assert(panel:alpha()==.7 and not C._root:visible(),'stale start authorized a later overflow')
            move(.6);progress(.884,'88%')
            net:sync_ability_hud(110.05,10,peer);move(.01);progress(1,'100%')
            h:set_teammate_ability_radial(2,{current=1004,total=1000});R:update(h,2.321,.001)
            assert(panel:alpha()==.7 and not C._root:visible(),'direct write inherited a network start')
        ''')

    def test_remote_percentage_uses_heist_time_and_replaces_the_running_coroutine(self):
        deck().execute(r'''
            local panel=_crew_radial:panel({name='radial_ability'})
            panel:set_shape(0,0,60,60);panel:set_visible(false);panel:set_alpha(.7)
            local meter=panel:bitmap({name='ability_meter'})
            meter:set_visible(true);meter:set_alpha(1);meter:set_color(Color(1,0,1,1))
            local text,fill=c._deck_hacker_text,c._deck_hacker_fill
            local function read(ratio,label)
                ink(text);ink(fill);assert(text:text()==label and panel:visible() and panel:alpha()==0)
                assert(math.abs(fill:w()/c._hp_bg:w()-ratio)<.0001 and math.abs(meter:color().r-ratio)<.0001)
            end
            net:sync_ability_hud(106,10,{});assert(not panel:visible())
            net:sync_ability_hud(106,10,peer);move(.01);read(.599,'60%')
            move(.06);read(.593,'59%');move(1);read(.493,'49%')
            heist=102;net:sync_ability_hud(110,10,peer);move(.06);read(.794,'79%')
            move(4);read(.394,'39%');move(4.01)
            assert(not panel:visible() and panel:alpha()==.7 and not fill:visible() and not text:visible())
            assert(c:verify_deck() and c.root:visible())
        ''')

    def test_swan_progress_disappears_on_drop_and_does_not_name_a_dodge_bonus(self):
        vm = deck()
        original(vm, 'managers/hudmanager', 'HUDManager', '_get_mugshot_data _set_mugshot_state set_mugshot_downed set_mugshot_normal')
        vm.execute(r'''
            local raw=managers.localization.text
            function managers.localization:text(k,...)
                if k=='debug_mugshot_downed' then return 'DOWN' end
                return raw(self,k,...)
            end
            h._hud.mugshots={{id=87,character_name_id='russian'}}
            function managers.criminals:character_data_by_name(k) assert(k=='russian');return {panel_id=2} end
            net:sync_swansong_hud(u,2);net:sync_swansong_timer(u,.7,1,3,2);move(.06)
            ink(c._status_text);ink(c._deck_dodge_text)
            assert(c._status_text:text()=='SWAN' and c._deck_dodge_text:text()=='70%' and _crew_custom:alpha()==0)
            net:sync_swansong_timer(u,.4,1,3,2);move(.01);assert(c._deck_dodge_text:text()=='40%')
            net:sync_swansong_timer(u,0,1,2,2);h:set_mugshot_downed(87);move(.06)
            ink(c._status_text);assert(c._status_text:text()=='DOWN' and not c._deck_dodge_text:visible())
            assert(not c._deck_dodge:visible() and _crew_custom:alpha()==1)
            h:set_mugshot_normal(87);move(.06);assert(not c._status_text:visible() and C:_verify_render())
        ''')

    def test_capacity_only_then_departure_releases_both_meter_leaves(self):
        deck().execute(r'''
            local fg,bg=c._deck_maniac,c._deck_maniac_bg
            local function meter(total)
                h:set_info_meter(2,{current=.4,total=total,max=1});move(.2)
                ink(fg);ink(bg);assert(_crew_meter:alpha()==0 and _crew_meter_bg:alpha()==0)
                assert(math.abs(bg:w()/c._hp_bg:w()-total)<.001 and math.abs(fg:w()/c._hp_bg:w()-.4)<.001)
            end
            meter(.7);meter(.9);meter(.7)
            managers.criminals:characters()[2].taken=false;move(.6)
            assert(not c.root:visible() and not _deck_group() and _crew_meter:alpha()==1 and _crew_meter_bg:alpha()==1)
        ''')

    def test_incapacitation_countdown_and_published_custody_have_distinct_badges(self):
        for lang in ('french','english'):
            with self.subTest(lang=lang):
                boot(lang).execute(r'''
                    local t=P._condition_text
                    damage._downed_timer=6.01;p.state='incapacitated';tick();tile('downed','7s')
                    p.state='fatal';tick();tile('downed','7s')
                    damage._downed_timer=0;tick();tile('downed','0s')
                    for _,invalid in ipairs({-1,0/0,math.huge,false}) do
                        damage._downed_timer=invalid;tick();tile('downed','--')
                    end
                    damage._downed_timer=nil;tick();tile('downed','--')
                    damage._downed_timer=2;tick();tile('downed','2s')
                    p.state='standard';publish('in_custody','Custody');tick();tile('in_custody','--')
                    assert(native:alpha()==0);publish('normal','');tick();tile('normal','3')
                    assert(native:alpha()==.72 and not native:visible() and t==P._condition_text)
                ''')
