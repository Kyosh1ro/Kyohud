"""T4/F1: drive health decisions before inspecting individual, visible perks.

The local replay supplies PAYDAY 2 methods and SuperBLT through environment
variables, not copies of the game. The classic fixture runs the HUD manifest;
only the provider's PlayerDamage/PlayerManager contexts are added here.
"""
import os
import re
import unittest
from itertools import product

from test_classic_render import ROOT, runtime
from test_hud_r12_ratios import SETUP, OBSERVE
from test_hud_r12_side_effects import dispatcher, methods


DAMAGE = '''_calc_health_damage change_health get_real_health set_health health_ratio
    _check_bleed_out check_ignore_reduce_revive _chk_cheat_death need_revive
    incapacitated arrested update force_into_bleedout on_downed on_incapacitated
    disable_berserker down_time revive is_downed restore_health _upd_health_regen
    band_aid_health dead got_max_doh_stacks add_damage_to_hot copr_update_attack_data on_copr_ability_activated on_copr_ability_deactivated'''
MANAGER = '''player_unit upgrade_value upgrade_level has_category_upgrade
    get_damage_health_ratio _get_damage_health_ratio_threshold is_upgrade_synced
    activate_temporary_upgrade deactivate_temporary_upgrade temporary_upgrade_value
    has_activate_temporary_upgrade has_inactivate_temporary_upgrade
    get_activate_temporary_expire_time force_end_copr_ability health_regen
    fixed_health_regen is_damage_health_ratio_active local_player _attempt_copr_ability
    player_destroyed clear_timers spawned_player _check_damage_to_hot
    clbk_copr_ability_ended get_property upgrade_level_nil upgrade_value_nil'''

SURFACE = r'''
    function ignore() end
    function table.contains(t,v) for _,x in ipairs(t) do if x==v then return true end end end
    pm._global.synced_upgrades={};pm._temporary_upgrades={}
    temporary={};pm._global.upgrades.temporary=temporary
    tweak_data.upgrades.values.temporary={berserker_damage_multiplier={{1,3},{1,6}}}
    values=tweak_data.upgrades.values.player
    values.melee_damage_health_ratio_multiplier={2.5}
    skills.melee_damage_health_ratio_multiplier=1;skills.damage_health_ratio_multiplier=1
    tweak_data.player={damage={HEALTH_REGEN=0,BLEED_OUT_HEALTH_INIT=10,REVIVE_HEALTH_STEPS={.25}}}
    dm._down_time=30;dm._damage_to_hot_stack={};dm._armor_stored_health_max_set=true
    dm._revive_health_i=1;dm._healing_reduction=1;dm._uppers_elapsed=0;dm._UPPERS_COOLDOWN=20
    dm._interaction={active_unit=ignore}
    events={};sounds={};downs=0;spent=0;condition='mugshot_normal'
    dm._listener_holder={call=function(_,name) events[name]=(events[name] or 0)+1 end}
    function dm:_send_set_revives() spent=spent+1 end
    function dm:_max_armor() return 20 end
    for k in ([[_damage_screen _drop_blood_sample _stop_tinnitus clear_armor_stored_health
        clear_delayed_damage remove_listener set_armor _regenerate_armor _check_update_max_armor
        _update_can_take_dmg_timer _update_regen_on_the_side _update_slowdowns _update_armor_hud
        _upd_suppression _update_delayed_damage]]):gmatch('%S+') do dm[k]=ignore end
    pm.remove_copr_risen_cooldown=ignore
    function pm:set_player_state(name) state=name end
    move={zipline_unit=function() return zipline end, tased=function() return tased end,
        current_state=function() return {bleed_out_blocked=function() return blocked end} end}
    function player:movement() return move end
    function player:position() return 8 end
    function player:sound() return {play=function(_,key) sounds[key]=(sounds[key] or 0)+1 end} end
    FirstAidKitBase={GetFirstAidKit=function(pos) assert(pos==8);return kit end}
    PlayerStandard={say_line=ignore};SoundDevice={set_rtpc=ignore}
    managers.statistics={health_subtracted=function(_,n) subtracted=n end}
    managers.mutators={is_mutator_active=function() return false end}
    managers.environment_controller={set_downed_value=ignore,set_last_life=ignore}
    managers.localization={text=function(_,s) return s end}
    HUDManager.PLAYER_PANEL=4
    function hud:set_teammate_condition(i,key) assert(i==4);condition=key end
    function hud:set_player_custom_radial(data) radial=data.current;assert(data.total==100) end
    function hud:on_downed() downs=downs+1 end
    hud.pd_start_timer=ignore;hud.pd_stop_progress=ignore
    Network={is_server=function() return server end}
    peer_id=server and 1 or 3
    session={local_peer=function() return {id=function() return peer_id end} end}
    function session:send_to_peers(key,u,n,total,lives,id)
        assert(key=='sync_swansong_timer' and u:character_damage()._unit==u and total==100 and id==peer_id)
        wire=n;wire_lives=lives
    end
    managers.network={session=function() return session end}
    MenuCallbackHandler={_update_outfit_information=ignore}
    managers.blackmarket={equipped_grenade=function() return 'frag' end}
    tweak_data.blackmarket={projectiles={frag={}}}
    pm.setup_viewports=ignore;pm._internal_load=ignore;pm._change_player_state=ignore
    hud.set_teammate_weapon_firemode=ignore
    local gun={fire_mode=function() return 'auto' end,alt_fire_active=function() return false end}
    local inventory={unit_by_selection=function() return {base=function() return gun end} end}
    function player:inventory() return inventory end
    function replace_player(hp)
        pm:player_destroyed(1)
        local replacement=setmetatable({},{__index=player})
        local next_damage=setmetatable({_health=hp,_unit=replacement,_damage_to_hot_stack={},
            _doh_data=dm._doh_data},{__index=PlayerDamage})
        function replacement:character_damage() return next_damage end
        player,dm=replacement,next_damage
        pm:spawned_player(1,player)
    end
    kh._BUFF_TOGGLE_SET={swan_song=true,berserker=true}
    kh.settings.swan_song=false;kh.settings.berserker=true
'''

CHECK = r'''
    function frame(dt) clock=clock+dt;dm:update(player,clock,dt);tick(clock,dt) end
    function hit(amount)
        local taken=dm:_calc_health_damage({damage=amount,variant='bullet'})
        assert(taken==amount and taken==subtracted and last.current==dm:get_real_health())
    end
    function visible(p,measure)
        local shown=p.width>0 and p.height>0 and p.x>=0 and p.x+p.width<=p.parent.width
        while shown and p~=native do
            shown=alive(p) and p.alpha>0 and p.visible~=false
            p=p.parent
        end
        if measure==true then return shown and violations==0 end
        assert(shown and violations==0)
    end
    local function perk(text,atlas,crop)
        local t=assert(label(text),'missing ink '..text)
        local _,_,w,h=t:text_rect()
        assert(t.layer==102 and w<=t.width and h<=t.height);visible(t)
        assert(t.color.r==1 and t.color.g==1 and t.color.b==1)
        local hits=0
        for _,p in ipairs(leaves('bitmap')) do
            if math.abs(p.x+p.width/2-t.x-t.width/2)<.01 and p.texture==atlas then
                assert(table.concat(p.rect,',')==crop and p.layer==101)
                visible(p);hits=hits+1
            end
        end
        assert(hits==1,'wrong icon '..text)
    end
    local tree='guis/textures/pd2/skilltree_2/icons_atlas_2'
    local deck='guis/textures/pd2/specialization/icons_atlas'
    function bonuses(hp,only_skills)
        if hp then
            assert(hp==0 or hp==25)
            perk(hp==0 and '+250%' or '+125%',tree,'160,160,80,80')
            perk(hp==0 and '+100%' or '+50%',tree,'160,160,80,80')
            if not only_skills then
                perk(hp==0 and '+20%' or '+15%',deck,'128,448,64,64')
                perk(hp==0 and '-60%' or '-45%',deck,'128,448,64,64')
            end
        end
        local n=0
        for _,p in ipairs(leaves('text')) do
            if p.layer==102 and p.label:match('^[+-]%d+%%$') then n=n+1 end
        end
        assert(n==(hp and (only_skills and 2 or 4) or 0),'stale bonuses '..n)
    end
    function start()
        assert(dm:set_health(25));tick(clock+.06,.06);bonuses(25)
        assert(not dm:need_revive() and downs==0)
    end
    function recovered()
        assert(dm:need_revive() and downs==1 and events.on_enter_bleedout==1)
        bonuses(nil);assert(#leaves('bitmap')==0)
        dm:revive(true);assert(not dm:need_revive() and events.on_revive==1)
        assert(state=='standard' and last.current==25)
        frame(.01);bonuses(nil);frame(.05);bonuses(25)
    end
'''


GRINDER = r'''
    values.damage_to_hot={.1,.2,.3,.4};skills.damage_to_hot=1
    dm._doh_data={tick_time=.3,total_ticks=10,max_stacks=false,stacking_cooldown=1.5,
        add_stack_sources={bullet=true},armors_allowed={'level_1','level_2'},works_with_armor_kit=true}
    tweak_data.upgrades.damage_to_hot_data=dm._doh_data
    CopDamage={is_civilian=function() return false end}
    function managers.blackmarket:equipped_armor() return 'level_1' end
    local enemy={base=function() return {} end,brain=function() return {is_hostile=function() return true end} end}
    function unchanged(stack)
        local current=provider:get_buff('grinder')
        return current and current.stack_count==1 and current.stacks[1].stack_id==stack.stacks[1].stack_id
            and current.stacks[1].expire_t==stack.stacks[1].expire_t
    end
    function apply() pm:_check_damage_to_hot(Application:time(),enemy,{variant='bullet'}) end
'''


MUSCLE = r'''
    for key in pairs(skills) do skills[key]=nil end
    values.passive_health_regen={.03};skills.passive_health_regen=1
    dm._health_regen_update_timer=4;dm:set_health(25)
    local real=player.character_damage
    broken_reads=0;good_reads=0
    function player:character_damage()
        if failure then
            broken_reads=broken_reads+1
            if failure=='error' then error('damage unavailable') end
            return nil
        end
        good_reads=good_reads+1;return real(self)
    end
    function muscle(timer,deadline)
        local face=assert(label('3% / 5s'),'missing individual Muscle readout')
        visible(face);assert(face.layer==102 and face.color.g==1)
        local n=0
        for _,p in ipairs(leaves('bitmap')) do
            if p.texture=='guis/textures/pd2/specialization/icons_atlas' then
                assert(table.concat(p.rect,',')=='256,64,64,64');visible(p);n=n+1
                assert(math.abs(p.x+p.width/2-face.x-face.width/2)<.01)
                local counter=assert(label(timer),'missing timer '..timer);visible(counter)
                assert(counter.x==p.x and counter.y>p.y)
            end
        end
        local b=assert(provider:get_buff('muscle_regen'))
        assert(n==1 and b.value==.03 and math.abs(b.expire_t-deadline)<.001)
    end
    function outage(kind,reset)
        tick(clock,.06);muscle('4.0',clock+4)
        failure=kind;broken_reads=0
        if reset then init() else pm:check_skills();assert(pm._messiah_charges==0) end
        if kind then
            assert(broken_reads>0 and not provider:get_buff('muscle_regen'))
        end
    end
'''


def health(server=True, reverse=False):
    vm = runtime()
    vm.globals().server, vm.globals().reverse = server, reverse
    vm.execute(SETUP + SURFACE)
    vm.execute(dispatcher())
    vm.execute('PropertyManager={}')
    vm.execute(methods('utils/propertymanager.lua', 'PropertyManager:init',
                       'PropertyManager:set_property', 'PropertyManager:get_property'))
    vm.execute('''
        pm._properties=PropertyManager;PropertyManager:init()
        Message={};PlayerAction={};pm.send_message_now=ignore;pm._coroutine_mgr={clear=ignore}
        pm._message_system={unregister=ignore};pm.add_coroutine=ignore;pm.unregister_message=ignore
    ''')
    provider = (ROOT / 'lua/hudlist.lua').read_text('utf-8-sig')
    for cls, path, names in [('PlayerDamage', 'units/beings/player/playerdamage.lua', DAMAGE),
                             ('PlayerManager', 'managers/playermanager.lua', MANAGER)]:
        # SuperBLT requires callable originals, even for callbacks not exercised here.
        targets = set(re.findall(r'Hooks:(?:Pre|Post)Hook\(' + cls + r',\s*"(\w+)"', provider))
        vm.execute(methods(path, *(cls + ':' + n for n in sorted(targets | set(names.split())))),
                   name='@lib/' + path)
    vm.execute('''
        dm=setmetatable({},{__index=PlayerDamage})
        local first=dm
        function player:character_damage() return first end
        pm=setmetatable({},{__index=PlayerManager});managers.player=pm
        original=PlayerDamage._check_bleed_out
    ''')
    vm.execute(OBSERVE + CHECK)
    vm.execute('''
        local call=Hooks._function_hooks[PlayerDamage]._check_bleed_out
        assert(call.original==original and #call.overrides.pre==1 and #call.overrides.post==1)
        assert(dm._check_bleed_out~=original and dm._check_bleed_out==PlayerDamage._check_bleed_out)
        assert(dm.set_health==PlayerDamage.set_health and pm.activate_temporary_upgrade==PlayerManager.activate_temporary_upgrade)
    ''')
    return vm


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativeHealth(unittest.TestCase):
    def test_swan_song_until_real_bleedout(self):
        for host, reverse, rank in product((True, False), (False, True), (1, 2)):
            with self.subTest(host=host, reverse=reverse, rank=rank):
                vm = health(host, reverse)
                vm.globals().rank = rank
                vm.execute('''
                    temporary.berserker_damage_multiplier=rank;start()
                    local t=Application:time();local duration=rank==1 and 3 or 6
                    hit(25)
                    assert(dm._check_berserker_done and not dm:need_revive() and spent==0)
                    assert(condition=='mugshot_swansong' and events.on_enter_swansong==1)
                    assert(pm:get_activate_temporary_expire_time('temporary','berserker_damage_multiplier')==t+duration)
                    frame(.01);bonuses(25);assert(wire==radial and radial>99)
                    frame(.05);bonuses(0)
                    frame(duration/2-.06);bonuses(0);assert(math.abs(radial-50)<.001 and wire==radial)
                    frame(duration/2-.1);bonuses(0);assert(not dm:need_revive())
                    frame(.101);assert(radial==0 and wire==0 and wire_lives==2)
                    assert(condition=='mugshot_normal' and state=='bleed_out' and spent==1)
                    recovered()
                ''')

    def test_blocked_bleedout_waits_for_the_actual_fall(self):
        for host, reverse, block in product((True, False), (False, True), ('zipline', 'blocked')):
            with self.subTest(host=host, reverse=reverse, block=block):
                vm = health(host, reverse)
                vm.globals()[block] = True
                vm.execute('''
                    start();hit(25)
                    assert(not dm:need_revive() and downs==0 and not dm._check_berserker_done)
                    assert(zipline and dm._bleed_out_blocked_by_zipline or
                           blocked and dm._bleed_out_blocked_by_movement_state)
                    frame(.01);bonuses(25);frame(.05);bonuses(0);frame(.25);bonuses(0)
                    zipline=nil;blocked=false;frame(.01);bonuses(0)
                    assert(state=='bleed_out' and spent==1 and not events.on_enter_swansong)
                    frame(.05);recovered()
                ''')

    def test_taser_fatal_transition_at_positive_health(self):
        for host, reverse in product((True, False), repeat=2):
            with self.subTest(host=host, reverse=reverse):
                vm = health(host, reverse)
                vm.execute('''
                    PlayerTased={_fatal_delayed_clbk='fatal'}
                    PlayerIncapacitated={super={enter=ignore},_unit=player,
                        _interupt_action_steelsight=ignore,_interupt_action_melee=ignore,
                        _interupt_action_ladder=ignore,_interupt_action_throw_grenade=ignore,
                        _interupt_action_charging_weapon=ignore,_start_action_incapacitated=ignore}
                    managers.blackmarket={equipped_projectile=function() return 'frag' end}
                    tweak_data.blackmarket={projectiles={frag={is_a_grenade=true}}}
                    function pm:player_timer() return TimerManager:game() end
                    function player:base() return {set_slot=ignore,set_target_tilt=ignore} end
                    function player:camera() return {camera_unit=function() return player end} end
                    function dm:_call_listeners(data) result=data.result.type end
                    managers.groupai={state=function() return {on_criminal_neutralized=ignore,
                        report_criminal_downed=function(_,unit) reported=unit end} end}
                    PlayerBleedOut={_register_revive_SO=function(data,kind)
                        assert(data.unit==player and kind=='revive');registered=true end}
                    ContourExt={indexed_types={'teammate_downed'}}
                    function table.index_of(t,v) assert(t[1]==v);return 1 end
                    function session:send_to_peers_synched(name,u,id,index,n)
                        assert(name=='sync_contour_add' and u==player and index==1 and n==1);sent=true
                    end
                ''')
                for path, name in [('states/playertased', 'PlayerTased:clbk_exit_to_fatal'),
                                   ('states/playerincapacitated', 'PlayerIncapacitated:enter'),
                                   ('playerdamage', 'PlayerDamage:on_incapacitated_state_enter')]:
                    vm.execute(methods('units/beings/player/' + path + '.lua', name))
                vm.execute('''
                    start();local before=pubs;PlayerTased:clbk_exit_to_fatal()
                    assert(state=='incapacitated' and not PlayerTased._fatal_delayed_clbk)
                    assert(not dm:need_revive());PlayerIncapacitated:enter({},{})
                    assert(dm:need_revive() and result=='death' and reported==player and sent)
                    assert((registered==true)==server and dm:get_real_health()==25 and pubs==before)
                    frame(.01);bonuses(25);frame(.05);bonuses(nil);frame(.25);recovered()
                ''')

    def test_leech_rank_one_falls_rank_three_stays_until_expiration(self):
        for host, reverse, rank in product((True, False), (False, True), (1, 3)):
            with self.subTest(host=host, reverse=reverse, rank=rank):
                vm = health(host, reverse)
                vm.globals().rank = rank
                vm.execute('''
                    for k in pairs(skills) do if k:match('^movement_') or k:match('^armor_') then skills[k]=nil end end
                    temporary.copr_ability=1;tweak_data.upgrades.values.temporary.copr_ability={{true,6},{true,10}}
                    tweak_data.upgrades.copr_high_damage_multiplier={20,2}
                    values.copr_static_damage_ratio={.2,.1};skills.copr_static_damage_ratio=1
                    values.copr_activate_bonus_health_ratio={.4};skills.copr_activate_bonus_health_ratio=1
                    values.copr_teammate_heal={.05,.1};skills.copr_teammate_heal=1
                    values.copr_out_of_health_move_slow={.2}
                    if rank==3 then skills.copr_out_of_health_move_slow=1 end
                    game_state_machine.verify_game_state=function() return false end;GameStateFilters={}
                    managers.game_play_central={get_heist_timer=function() return 500 end}
                    function callback(obj,_,k) return function() obj[k](obj) end end
                    managers.enemy={add_delayed_clbk=function(_,id,cb,deadline)
                        assert(id=='copr_ability_active');finish=cb;stop=deadline end,
                        remove_delayed_clbk=function(_,id) assert(id=='copr_ability_active');finish=nil end}
                    local sync=session.send_to_peers
                    function session:send_to_peers(key,t,span,...)
                        if key=='sync_swansong_timer' then return sync(self,key,t,span,...) end
                        assert(key=='sync_ability_hud' and t==506 and span==6)
                    end
                    function hud:activate_teammate_ability_radial(i,n) assert(i==4);duration=n end
                    function hud:set_copr_indicator(on,r) indicator=on;threshold=r end
                    dm.send_set_status=ignore;dm.set_regenerate_timer_to_max=ignore
                    pulses=0
                    function player:network() return {send=function(_,k,n)
                        assert(k=='copr_teammate_heal' and n==1);pulses=pulses+1 end} end
                    function shot(raw,expected)
                        local a={damage=raw,variant='bullet'};dm:copr_update_attack_data(a)
                        assert(a.damage==expected and dm:_calc_health_damage(a)==expected)
                    end
                    dm:set_health(60);local now=Application:time()
                    assert(pm:_attempt_copr_ability() and not pm:_attempt_copr_ability())
                    assert(last.current==100 and indicator and threshold==.2 and duration==6 and stop==now+6)
                    shot(1,20);shot(20,40);assert(pulses==2 and last.current==40)
                    frame(.06);assert(label('+50%') and label('+20%') and #leaves('bitmap')==3)
                    shot(20,40);assert(last.current==0 and pulses==2)
                    assert((not dm:need_revive())==(rank==3))
                    frame(.01);assert(label('+50%'));frame(.05)
                    if rank==3 then
                        assert(indicator and finish and dm._armor_change_blocked and spent==0)
                        bonuses(0,true);assert(#leaves('bitmap')==3 and label('5.9'))
                        frame(5.75);bonuses(0,true);assert(Application:time()<stop)
                        clock=stop-900;finish();tick(clock,.13)
                    else
                        assert(not finish and duration==0)
                    end
                    assert(not indicator and not dm._armor_change_blocked and dm:need_revive())
                    assert(spent==1 and downs==1 and pulses==2 and #leaves('bitmap')==0)
                    assert(not provider:get_buff('copr_ability'));bonuses(nil)
                    dm:revive(true);frame(.06);bonuses(25,true);assert(#leaves('bitmap')==2)
                ''')

    def test_uppers_nested_heal_and_cooldown_are_distinct_from_a_down(self):
        for host, reverse in product((True, False), repeat=2):
            with self.subTest(host=host, reverse=reverse):
                vm = health(host, reverse)
                vm.execute(methods('units/equipment/first_aid_kit/firstaidkitbase.lua',
                                   'FirstAidKitBase:take', 'FirstAidKitBase:_set_empty'))
                vm.execute('''
                    local unit={id=function() return 7 end,interaction=ignore,
                        set_slot=function(_,v) slot=v end,set_visible=function(_,v) shown=v end,
                        set_enabled=function(_,v) enabled=v end}
                    kit=setmetatable({_unit=unit},{__index=FirstAidKitBase})
                    math.rand=function() return .5 end;managers.platform={presence=function() return 'Playing' end}
                    local sends=0
                    function managers.network:send_to_peers_synched(name,u,base,n)
                        assert(name=='sync_unit_event_id_16' and u==unit and base=='base' and n==2)
                        sends=sends+1
                    end
                    start();local at=Application:time();hit(25)
                    assert(kit._empty and sends==1 and sounds.pickup_fak_skill==1)
                    assert(server and slot==0 or not server and shown==false and enabled==false)
                    assert(last.current==100 and not dm:need_revive() and downs==0 and spent==0)
                    assert(dm._uppers_elapsed==at and provider:get_buff('uppers_debuff').expire_t==at+20)
                    kit=nil;frame(.01);bonuses(25);frame(.05);bonuses(nil)
                    assert(#leaves('bitmap')==1);visible(leaves('bitmap')[1])
                    dm:_check_bleed_out();assert(provider:get_buff('uppers_debuff').expire_t==at+20)
                    frame(19.8);visible(assert(label('0.1')));frame(.15);assert(#leaves()==0)
                    assert(not provider:get_buff('uppers_debuff') and sends==1)
                ''')

    def test_grinder_game_ticks_and_manager_cooldown_survive_only_their_owners(self):
        for host, reverse in product((True, False), repeat=2):
            with self.subTest(host=host, reverse=reverse):
                vm = health(host, reverse)
                vm.execute(GRINDER + '''
                    start();local t=clock;apply();apply();frame(.06)
                    local stack=assert(provider:get_buff('grinder'))
                    assert(stack.stack_count==1 and math.abs(stack.stacks[1].expire_t-t-3)<.001)
                    local stop=pm._next_allowed_doh_t
                    assert(provider:get_buff('grinder_debuff').expire_t==stop)
                    visible(assert(label('2.9')));visible(assert(label('1.4')))
                    frame(.26);assert(dm:get_real_health()==25.1)
                    dm:_check_bleed_out();assert(unchanged(stack))
                    dm:on_incapacitated();frame(.06)
                    assert(#dm._damage_to_hot_stack==0 and not provider:get_buff('grinder'))
                    assert(provider:get_buff('grinder_debuff').expire_t==stop and #leaves('bitmap')==1)
                    frame(1.2);assert(not provider:get_buff('grinder_debuff') and #leaves('bitmap')==0)
                    dm:revive(true);apply();frame(.06);assert(provider:get_buff('grinder'))
                    pm:player_destroyed(1);tick(clock+.06,.06)
                    assert(pm._next_allowed_doh_t and provider:get_buff('grinder_debuff'))
                    assert(not provider:get_buff('grinder'),'departed unit still heals')
                    assert(not label('2.9'));bonuses(nil)
                ''')

    def test_late_old_damage_cannot_replace_the_new_units_stacks(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                vm = health(reverse=reverse)
                vm.execute(GRINDER + '''
                    start();local old=dm;replace_player(25);apply();frame(.06)
                    local stack=assert(provider:get_buff('grinder'));bonuses(25)
                    local stop=provider:get_buff('grinder_debuff').expire_t
                    old:add_damage_to_hot();assert(#old._damage_to_hot_stack==1)
                    assert(unchanged(stack),'old stack replaced current one')
                    assert(provider:get_buff('grinder_debuff').expire_t==stop)
                    old:set_health(0);old:_check_bleed_out();frame(.06);bonuses(25)
                    assert(unchanged(stack) and label('2.9'))
                ''')

    def test_uppers_cooldown_does_not_follow_the_slot(self):
        for host, reverse, late in product((True, False), repeat=3):
            with self.subTest(host=host, reverse=reverse, late=late):
                vm = health(host, reverse)
                vm.globals().late = late
                vm.execute("""
                    start();local old=dm
                    kit={take=function(_,u) u:character_damage():set_health(100) end}
                    if late then replace_player(25) end
                    old:set_health(0);old:_check_bleed_out()
                    assert(old._uppers_elapsed==Application:time() and old:get_real_health()==100)
                    if not late then
                        frame(.06);assert(provider:get_buff('uppers_debuff'));visible(leaves('bitmap')[1])
                        replace_player(25)
                    end
                    kit=nil;frame(.06);bonuses(25)
                    assert(not provider:get_buff('uppers_debuff') and #leaves('bitmap')==4,'old kit on new unit')
                """)

    def test_muscle_recovers_first_draw_without_restarting_the_native_timer(self):
        for host, reverse, reset, failure in product((True, False), (True, False), (True, False),
                                                     (None, 'nil', 'error')):
            with self.subTest(host=host, reverse=reverse, reset=reset, failure=failure):
                vm = health(host, reverse)
                vm.globals().fault, vm.globals().reset = failure, reset
                vm.execute(MUSCLE + '''
                    local deadline=clock+4;local before=pubs
                    outage(fault,reset);failure=nil
                    local count=draws;frame(.01);assert(draws==count)
                    frame(.05);muscle('3.9',deadline)
                    frame(.95);muscle('3.0',deadline);visible(assert(label('3.0%')))
                    frame(2.89);muscle('0.1',deadline);assert(pubs==before and dm:get_real_health()==25)
                    frame(.11);muscle('5.0',clock+5)
                    assert(dm:get_real_health()==28 and pubs==before+1 and last.current==28)
                    dm:set_health(100);frame(.06);assert(not label('3% / 5s'))
                ''')

    def test_muscle_retry_is_bounded_and_cancelled_on_departure_or_reset(self):
        for action in ('destroy', 'replace', 'reset', 'offline', 'manager'):
            with self.subTest(action=action):
                vm = health()
                vm.globals().action = action
                vm.execute(MUSCLE + '''
                    outage('error',true);broken_reads=0
                    if action=='destroy' then pm:player_destroyed(1)
                    elseif action=='reset' then provider:reset()
                    elseif action=='manager' then managers.player=setmetatable({},{__index=pm})
                    elseif action=='replace' then
                        skills.passive_health_regen=nil;failure=nil;replace_player(25)
                        dm._health_regen_update_timer=2
                    end
                    -- Isolate provider probes from independent aggregate HUD queries.
                    for i=1,240 do clock=clock+.01;provider:update() end
                    if action=='offline' then assert(broken_reads>0 and broken_reads<=3,'unbounded or absent retry')
                    else assert(broken_reads==0,'stale read') end
                    local prev=broken_reads;failure=nil;good_reads=0
                    for i=1,120 do clock=clock+.1;provider:update() end
                    assert(good_reads==0 and broken_reads==prev)
                    tick(clock,.06);assert(not provider:get_buff('muscle_regen') and not label('3% / 5s'))
                ''')
