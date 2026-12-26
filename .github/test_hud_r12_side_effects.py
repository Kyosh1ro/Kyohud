"""Observe the stock side effects at the boundary, not just HUD snapshots.

Supplementary checks with caller-provided Lua sources. No game files are
copied into the fixture; the ordinary HUD doubles supply only its UI surface.
"""
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from test_classic_render import runtime
from test_hud_assault_r28 import scene, stock_dispatch, STOCK_SURFACE
import test_hud_objectives as objectives
from test_hud_objectives_visibility import _lua_native_ready


def methods(path, *names):
    text = (Path(os.environ['KYOHUD_PD2_LUA']) / 'lib' / path).read_text('utf-8-sig')
    return '\n'.join(re.search(r'^function ' + re.escape(name) + r'\(.*?^end\b', text, re.M | re.S)[0]
                     for name in names)


def dispatcher():
    return '\nHooks={}\n' + Path(os.environ['BLT28']).read_text('utf-8-sig') + '\n'


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativeBoundaries(unittest.TestCase):
    def test_overlay_dispatch_preserves_existing_observers_and_single_handoffs(self):
        from test_hud_r12_detection import scene as meter
        from test_hud_r12_subtitles import scene as subtitles

        # Replace the collecting double, not the native game methods. Unrelated
        # classes in these partial hosts are intentionally not implemented.
        setup = dispatcher() + """
            s.bind_hooks=function() end
            LogLevel={ERROR=1}; BLT={Log=function(_,level,msg)
                if msg:find('uspicion') or msg:find('Subtitle') or msg:find('FadeWorkspace')
                    or msg:find('show_text') then error(msg) end
            end}
            count=0
        """
        meter(before=setup+"""
            Hooks:PostHook(HUDManager,'set_suspicion','observer',function() count=count+1 end)
        """).execute("""
            hud:set_suspicion(.8);k.ticks(1);check('80%',.8,'orange')
            hud:set_suspicion(true);k.ticks(1);check('!',1,'red')
            settings.enable_suspicion=false;r:refresh_settings(hud);k.ticks(2)
            assert(count==2 and k.panel:visible() and not shown())
            assert(events()=='hud_suspicion_start,hud_suspicion_discovered')
        """)
        subtitles(before=setup+"""
            Hooks:PostHook(CoreSubtitlePresenter.OverlayPresenter,'show_text','observer',
                function() count=count+1 end)
        """).execute("""
            local prior=count
            u.mission();u.frame(.1);check(short);assert(kyohud._subtitle_bounds)
            u.marker('next');u.frame(.016);check(second);assert(count==prior+2)
            kyohud.settings.enable_subtitles=false;r:refresh_settings(hud)
            assert(count==prior+2 and native_text()==second and shown()=='')
        """)

    def test_bullet_storm_follows_final_property_not_each_nested_argument(self):
        vm = runtime()
        vm.execute(dispatcher() + 'TemporaryPropertyManager={}\nPlayerManager={}\n')
        vm.execute((Path(os.environ['KYOHUD_PD2_LUA']) / 'lib/utils/temporarypropertymanager.lua')
                   .read_text('utf-8-sig'))
        vm.execute(methods('managers/playermanager.lua', 'PlayerManager:add_to_temporary_property',
                           'PlayerManager:remove_temporary_property', 'PlayerManager:has_active_temporary_property'))
        vm.execute(r'''
            local tp=setmetatable({},{__index=TemporaryPropertyManager});tp:init()
            local pm=setmetatable({_temporary_properties=tp},{__index=PlayerManager})
            local now=1000
            function Application:time() return now end
            RequiredScript='lib/utils/temporarypropertymanager'
            dofile(ModPath..'lua/hudlist.lua');dofile(ModPath..'lua/hudlist.lua')
            init()
            local activations=0
            local id='bullet_storm'
            kh.hudlist:register_listener('native_count','buff','activate',function(_,key)
                if key==id then activations=activations+1 end
            end)
            local function readout(want,value,expiry,events)
                assert(pm:has_active_temporary_property(id))
                assert(tp._properties[id][1]==value and tp._properties[id][2]==expiry)
                tick(clock+.06,.06)
                assert(activations==events,'nested activation replayed')
                local entry=assert(kh.hudlist:get_buff(id))
                assert(entry.value==value and entry.expire_t==expiry and entry.clock=='application')
                local p=assert(label(want),'missing timer '..want)
                assert(p.width>0 and p.height>0)
                while p and p~=native do assert(alive(p) and p.alpha>0);p=p.parent end
                assert(p==native)
            end
            -- The ammo bag adds duration. The next two mutations exercise
            -- generic TemporaryPropertyManager APIs, not additional pickups.
            pm:add_to_temporary_property(id,5,1);readout('5.0',1,1005,1)
            now=1001;pm:add_to_temporary_property(id,3,1);readout('7.0',2,1008,2)
            now=1002;tp:mul_to_property(id,40,3);readout('6.0',6,1008,2)
            now=1003;tp:set_time(id,2);readout('2.0',6,1005,3)
            pm:remove_temporary_property(id);tick(clock+.06,.06)
            assert(not label('2.0') and not kh.hudlist:get_buff(id) and not tp._properties[id])
            pm:add_to_temporary_property(id,5,1);readout('5.0',1,1008,4)
            now=1008.01;tick(clock+.06,.06)
            assert(not label('5.0') and not kh.hudlist:get_buff(id))
            assert(tp._properties[id] and not pm:has_active_temporary_property(id))
        ''')

    def test_result_dialogue_runs_once_before_corner_even_when_corner_yields(self):
        stock = stock_dispatch(Path(os.environ['BLT28']), Path(os.environ['KYOHUD_PD2_LUA']))
        for host in (False, True):
            for blocked in (False, True):
                for result, line in ((None, ''), (0, 'b12'), (1, 'b11'), (2, 'b10')):
                    with self.subTest(host=host, blocked=blocked, result=result):
                        vm = scene('safehouse', host, 3, before_load=stock)
                        vm.globals().blocked, vm.globals().result, vm.globals().expected = blocked, result, line
                        vm.execute(STOCK_SURFACE + r'''
                            RT:mount(H); start(2); tick(); covered(2)
                            G._task_data.assault.active=false; G._assault_mode=false
                            if host then H:sync_assault_number(2) end
                            C._point_of_no_return=blocked
                            local events=''
                            function managers.music:post_event(key) events=events..key end
                            function managers.dialog:queue_narrator_dialog(key,params)
                                assert(type(params)=='table' and not next(params))
                                events=events..key
                            end
                            local finish=C.sync_end_assault
                            function C:sync_end_assault(value)
                                assert(value==result);events=events..'relay';return finish(self,value)
                            end
                            local stop=C._end_assault
                            function C:_end_assault() events=events..'stop';return stop(self) end
                            H:sync_end_assault(result)
                            local want='control'..expected..'relay'..(blocked and '' or 'stop')
                            assert(events==want,events);tick(.005);tick(.51);assert(events==want)
                            if blocked then assert(not visible())
                            else covered(2);assert(A._title_run_base=='SURVÉCU') end
                        ''')

    def test_subobjectives_keep_stock_noop_and_only_finish_the_parent_once(self):
        # The fixture already forwards the main HUD relays into HUDObjectives.
        # Install the stock nested callers before the mod registers its hooks.
        extra = dispatcher() + methods('managers/objectivesmanager.lua',
                                      'ObjectivesManager:complete_sub_objective',
                                      'ObjectivesManager:complete_objective',
                                      'ObjectivesManager:_remind_objetive') + '\n' + methods(
                                          'managers/hudmanagerpd2.lua', 'HUDManager:complete_sub_objective')
        with patch.object(objectives, 'STUBS', objectives.STUBS + extra):
            vm, ok = _lua_native_ready()
        self.assertTrue(ok)
        vm.execute(r'''
            local om,hud,O=managers.objectives,managers.hud,_test_refs.O
            local item=om._active_objectives.collect
            local row=O._slot_prims[1]
            local subs,updates,reminders,notices,finishes,metrics,stats=0,0,0,0,0,0,0
            om._completed_objectives={};om._completed_objectives_ordered={}
            om._remind_objectives.collect={};Application._time=11
            item.sub_objectives={one={id='one',text='First'},two={id='two',text='Second'}}
            Telemetry={on_end_objective=function(_,id) assert(id=='collect');metrics=metrics+1 end}
            managers.statistics={objective_completed=function() stats=stats+1 end}
            local sub,update,finish=hud.complete_sub_objective,hud.update_amount_objective,hud.complete_objective
            function hud:complete_sub_objective(data)
                subs=subs+1;assert(data.text==item.text and item.sub_objectives[data.sub_id].completed)
                assert(not sub(self,data))
            end
            function hud:update_amount_objective(data)
                updates=updates+1;assert(data.current_amount==updates);return update(self,data)
            end
            function hud:complete_objective(data) finishes=finishes+1;return finish(self,data) end
            function hud:remind_objective(id) assert(id=='collect');reminders=reminders+1 end
            function hud:present_mid_text(data)
                assert(data.text==item.text and data.time==4);notices=notices+1
            end
            local function readout(value)
                local want=value..'/3'
                assert(O._native_acquired and O:_verify_render() and O._root_panel:visible())
                assert(row.text:visible() and row.text:text()==item.text)
                assert(row.amount:visible() and row.amount:alpha()>0 and row.amount:text()==want,want)
                assert(_test_refs.amount_text:text()==want and not _test_refs.amount_text:visible())
                assert(updates==value and reminders==value and notices==value)
                assert(finishes==0 and metrics==0 and stats==0 and #O._completion_history==0)
            end
            readout(0)
            om:complete_sub_objective('collect','one');readout(0)
            assert(subs==1 and O._active[1].sub_objectives.one.completed)
            om:complete_sub_objective('collect','two');readout(1)
            assert(subs==2 and om._remind_objectives.collect.next_t==11+om.REMINDER_INTERVAL)
            om:complete_objective('collect');readout(2)
            om:complete_objective('collect')
            assert(not om._active_objectives.collect and not om._remind_objectives.collect)
            assert(om._completed_objectives.collect==item and item.current_amount==0)
            assert(updates==3 and finishes==1 and metrics==1 and stats==1 and #O._completion_history==1)
            assert(O:_verify_render() and row.amount:text()=='3/3' and row.amount:visible())
            assert(not _test_refs.amount_text:visible() and _test_refs.amount_text:text()=='3/3')
        ''')

    def test_tag_owner_and_partner_have_distinct_clocks_and_effects(self):
        from test_hud_perk_transitions import LocalActivities

        lib = Path(os.environ['KYOHUD_PD2_LUA']) / 'lib'
        actions = (lib / 'player_actions/skills/playeractiontagteam.lua').read_text('utf-8-sig')
        scheduler = (lib / 'utils/coroutinemanager.lua').read_text('utf-8-sig')
        for owner in (True, False):
            with self.subTest(owner=owner):
                vm = LocalActivities.runtime('tag_team')
                vm.globals().mine = owner
                vm.execute('registered=Hooks._all; CoroutineManager={}; PlayerManager=pm; UnitNetworkHandler={}')
                vm.execute(scheduler + '\n' + actions)
                vm.execute(methods('managers/playermanager.lua', 'PlayerManager:add_coroutine',
                                   'PlayerManager:sync_tag_team', 'PlayerManager:end_tag_team'))
                vm.execute(methods('network/handlers/unitnetworkhandler.lua', 'UnitNetworkHandler:sync_tag_team',
                                   'UnitNetworkHandler:end_tag_team'))
                vm.execute(methods('managers/hudmanagerpd2.lua', 'HUDManager:activate_teammate_ability_radial'))
                vm.execute(methods('managers/hud/hudteammate.lua', 'HUDTeammate:activate_ability_radial',
                                   'HUDTeammate.activate_ability_radial_anim'))
                vm.execute(dispatcher())
                vm.execute(r'''
                    local slot=HUDManager.PLAYER_PANEL
                    local entry=_m._teammate_panels[slot]
                    entry.activate_ability_radial=HUDTeammate.activate_ability_radial
                    entry._main_player=true
                    local n=0
                    for _,h in ipairs(registered) do
                        if h.class==HUDManager and h.method=='activate_teammate_ability_radial' then
                            assert(h.kind=='post');n=n+1;Hooks:PostHook(h.class,h.method,h.id,h.fn)
                        end
                    end
                    assert(n>0)
                    local scheduler=setmetatable({},{__index=CoroutineManager});scheduler:init()
                    pm._coroutine_mgr=scheduler
                    local values={tag_team_base={duration=12,kill_extension=1.3,kill_health_gain=1.5,
                        tagged_health_gain_ratio=.5},tag_team_cooldown_drain={owner=2,tagged=2},
                        tag_team_damage_absorption={kill_gain=.2,max=2}}
                    function pm:upgrade_value(_,key) return values[key] end
                    function pm:has_category_upgrade(_,key) return values[key]~=nil end
                    function pm:local_player() return player_unit end
                    function Application:error(s) error(s) end
                    local remote={base=function() return pm end}
                    local owner, tagged=mine and player_unit or remote,mine and remote or player_unit
                    local events,damages,ends={},{},{}
                    local healed,drain,absorb,full=0,0,nil,false
                    function player_unit:character_damage() return self end
                    function player_unit:restore_health(q,direct) assert(direct);healed=healed+q end
                    function pm:set_damage_absorption(_,v) absorb=v end
                    function pm:speed_up_grenade_cooldown(t) drain=drain+t end
                    function pm:got_max_grenades() return full end
                    function pm:add_listener(k,_,fn) ends[k]=fn end
                    function pm:remove_listener(k) ends[k]=nil end
                    pm._listener_holder={call=function(_,name,...)
                        assert(name=='tag_team_end');for _,fn in pairs(ends) do fn(...) end
                    end}
                    CopDamage={register_listener=function(k,_,fn) damages[k]=fn end,
                        unregister_listener=function(k) damages[k]=nil end}
                    local function hit(u,kind)
                        for _,fn in pairs(damages) do fn({attacker_unit=u,result={type=kind or 'death'}}) end
                    end
                    local session=managers.network:session()
                    function session:send_to_peers(...) events[#events+1]={...} end
                    function session:peer_by_unit(u) return {id=function() return u==player_unit and 2 or 3 end} end
                    function managers.game_play_central:get_heist_timer() return _game_clock:time()-800 end
                    local rpc=UnitNetworkHandler
                    rpc._gamestate_filter={any_ingame='ok'}
                    rpc._verify_gamestate=function() return true end
                    rpc._verify_sender=function(s) return s==remote end
                    local live=alive
                    local gone=false
                    alive=function(o) if gone and o==remote then return false end;return live(o) end
                    local function step(t)
                        _game_clock:set_time(t);scheduler:update(t,.01);_R:update(_m,t-998,.01)
                    end
                    if mine then
                        pm:add_coroutine('tag_team',PlayerAction.TagTeam,tagged,owner)
                        assert(not _E:get_local_ability_activity_source() and #events==0)
                        step(1000);covered('tag_team',12,12)
                        assert(events[1][1]=='sync_tag_team' and events[2][1]=='sync_ability_hud')
                        assert(events[2][2]==212 and events[2][3]==12)
                        app_now=9000;step(1004);covered('tag_team',8,12)
                        hit({},'death');hit(tagged,'hurt');assert(#events==2 and healed==0)
                        hit(tagged);assert(healed==1.5 and drain==2 and absorb==.2 and #events==3)
                        assert(math.abs(events[3][2]-213.3)<.00001)
                        local a=_E:get_local_ability_activity_source()
                        assert(a and math.abs(a.remaining-9.3)<.00001 and _E._rows[6]._value:text()=='10s')
                        gone=true;step(1006);hit(owner)
                        assert(healed==3 and drain==4 and absorb==.4 and #events==4)
                        step(1014);assert(_E:get_local_ability_activity_source())
                        step(1015);fallback()
                        assert(#events==5 and events[5][1]=='end_tag_team' and scheduler:is_running('tag_team'))
                        assert(absorb==.4);full=true;step(1016);fallback()
                        assert(not scheduler:is_running('tag_team') and not absorb and #events==5)
                    else
                        rpc:sync_tag_team(tagged,owner,{});step(1000);assert(not next(damages))
                        rpc:sync_tag_team(tagged,owner,remote);step(1001)
                        assert(scheduler:is_running('tag_team_23') and next(ends))
                        hit(owner);assert(healed==.75 and not absorb and drain==0)
                        rpc:end_tag_team(tagged,{},remote);step(1002);hit(tagged);assert(healed==1.5)
                        rpc:end_tag_team(tagged,owner,remote);step(1003);hit(owner);assert(healed==1.5)
                        assert(not next(ends) and not scheduler:is_running('tag_team_23') and #events==0)
                        assert(not _E:get_local_ability_activity_source() and not _E._rows[6]._root:visible())
                    end
                    assert(not next(damages) and _ability_sentinel:visible())
                ''')

    def test_team_replay_and_departure_change_actual_gauge_denominators_once(self):
        from test_hud_r12_player import boot

        vm = boot()
        vm.execute('PlayerManager=p; PlayerDamage=damage; UnitNetworkHandler={}')
        vm.execute(methods('managers/playermanager.lua', 'PlayerManager:team_upgrade_value',
                           'PlayerManager:aquire_team_upgrade', 'PlayerManager:unaquire_team_upgrade',
                           'PlayerManager:add_synced_team_upgrade', 'PlayerManager:peer_dropped_out',
                           'PlayerManager:health_skill_multiplier', 'PlayerManager:body_armor_skill_multiplier',
                           'PlayerManager:stamina_multiplier', 'PlayerManager:get_hostage_bonus_multiplier'))
        vm.execute(methods('network/handlers/unitnetworkhandler.lua', 'UnitNetworkHandler:add_synced_team_upgrade'))
        vm.execute(methods('units/beings/player/playerdamage.lua', 'PlayerDamage:_raw_max_health',
                           'PlayerDamage:_max_health', 'PlayerDamage:_raw_max_armor', 'PlayerDamage:_max_armor'))
        vm.execute(r'''
            local state=p._global
            for _,key in ipairs({'synced_team_upgrades','synced_equipment_possession',
                'synced_equipment_possession_waiting','synced_deployables','synced_cable_ties',
                'synced_grenades','synced_ammo_info','synced_carry','synced_bipod','synced_cocaine_stacks',
                'team_upgrades'}) do state[key]=state[key] or {} end
            Network={is_server=function() return false end}
            managers.vehicle={remove_player_from_all_vehicles=function() end}
            function p:remove_from_player_list() end
            function p:update_cocaine_hud() end
            local captives=0
            managers.groupai={state=function() return {hostage_count=function() return captives end} end}
            function p:num_local_minions() return 0 end
            function p:local_player() return unit end
            function p:upgrade_value(_,_,default) return default or 0 end
            function p:has_category_upgrade() return false end
            function p:body_armor_value() return 0 end
            function p:body_armor_skill_addend() return 0 end
            function p:health_skill_addend() return 0 end
            damage._HEALTH_INIT,damage._ARMOR_INIT=100,50
            managers.modifiers={modify_value=function(_,_,v) return v end}
            managers.blackmarket=managers.blackmarket or {}
            function managers.blackmarket:equipped_armor() return 'level_1' end
            tweak_data.upgrades={values={team={health={passive_multiplier={1.1},hostage_multiplier={1.06}},
                armor={multiplier={1.05}},stamina={passive_multiplier={1.5,1.3},hostage_multiplier={1.12}}}}}
            function tweak_data:get_raw_value(_,_,category) if category~='armor' then return 4 end end
            local peer={id=function() return 3 end,unit=function() end}
            local net=UnitNetworkHandler
            net._gamestate_filter={any_ingame=true};net._verify_gamestate=function() return true end
            net._verify_sender=function(s) if s==peer then return peer end end
            local hp,ar=P._gauge.health_text,P._gauge.armor_text
            local function shown(h,a,s)
                tick();ink(hp);ink(ar)
                assert(hp:text()==h and ar:text()==a,hp:text()..' / '..ar:text())
                assert(math.abs(p:stamina_multiplier()-s)<.00001)
                assert(damage:get_real_health()==75 and damage:get_real_armor()==20)
                assert(hp==P._gauge.health_text and ar==P._gauge.armor_text)
            end
            shown('75%','40%',1)
            local local_hp={category='health',upgrade='passive_multiplier',value=1}
            p:aquire_team_upgrade(local_hp);shown('68%','40%',1)
            for round=1,2 do
                for _,item in ipairs({{'health','passive_multiplier'}, {'armor','multiplier'},
                    {'health','hostage_multiplier'}, {'stamina','hostage_multiplier'},
                    {'stamina','passive_multiplier',2}}) do
                    net:add_synced_team_upgrade(item[1],item[2],item[3] or 1,peer)
                end
                shown('68%','38%',1.3)
            end
            captives=1;shown('65%','38%',1.42);captives=5;shown('56%','38%',1.78)
            p:peer_dropped_out(peer);local old=peer;peer={}
            net:add_synced_team_upgrade('armor','multiplier',1,old);shown('68%','40%',1)
            p:unaquire_team_upgrade(local_hp);shown('75%','40%',1)
        ''')
