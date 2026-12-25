"""T4: gameplay producers, their real BLT listeners and the resulting visible HUD.

No game code is shipped. Reuse the two independent view harnesses from
r12_effects; pass observations (not expectations) across their VM boundary.
"""
import os
import unittest
from itertools import product
from pathlib import Path

from test_hud_local_stoic import combat
from test_hud_player_reserve_replacement import RESERVE_PRELIM, SETUP, _lua
from test_hud_r12_effects import ARMOR, DAMAGE, KILL, MANAGER, PASSIVES, load, perks, player, rails


INVENTORY = 'units/beings/player/playerinventory.lua'
SMOKE = 'managers/player/smokescreeneffect.lua'


def stock(path):
    return (Path(os.environ['KYOHUD_PD2_LUA']) / 'lib' / path).read_text('utf-8-sig')


def nested(path, start, stop):
    # Some listeners are local functions in init/check_skills, not class methods.
    text = stock(path)
    at = text.index(start)
    return text[at:text.index(stop, at)]


def ability(host=True, reverse=False):
    vm = perks(host, reverse)
    load(vm, 'PlayerDamage', DAMAGE, 'get_real_armor armor_ratio set_armor change_armor _calc_armor_damage '
         '_start_regen_on_the_side _update_can_take_dmg_timer '
         'restore_armor _regenerate_armor is_berserker _check_chico_heal')
    load(vm, 'PlayerManager', MANAGER, 'start_timer get_timer has_active_timer get_timer_remaining '
         'get_synced_grenades get_grenade_amount _update_timers upgrade_value_by_level')
    vm.execute(ARMOR + EVENTS)
    return vm


EVENTS = '''
    function callback(_,o,k) return function(...) return o[k](o,...) end end
    function table.map_copy(m) local copy={};for k,v in pairs(m) do copy[k]=v end;return copy end
    managers.game_play_central={get_heist_timer=function() return clock+400 end}
    local send=session.send_to_peers
    function session:send_to_peers(k,t,s,...)
        if k=="sync_swansong_timer" then return send(self,k,t,s,...) end
        assert(k=='sync_ability_hud');net_t=t;net_span=s end
    function hud:set_player_grenade_cooldown(data) cd_end=data.end_time;cd_span=data.duration end
    function hud:set_player_ability_radial(data) radial=data.current;total=data.total end
    Message.OnEnemyKilled='kills';listeners={}
    function pm:register_message(k,id,f) listeners[k]=listeners[k] or {};listeners[k][id]=f end
    function pm:unregister_message(k,id) if listeners[k] then listeners[k][id]=nil end end
    function fire(k,...) for _,f in pairs(listeners[k]) do f(...) end end
    function pm:add_grenade_amount(n) charges=charges+n end
    function charge(id,period)
        charges=0;pm._timers={};pm._global.synced_grenades={[peer_id]={grenade=id}}
        function managers.blackmarket:equipped_grenade() return id end
        tweak_data.blackmarket.projectiles[id]={ability=true,base_cooldown=period}
        pm:replenish_grenades(period);assert(cd_span==period);deadline=cd_end
    end
    dm._can_take_dmg_timer=0;
    function ink(n,...)
        cards(n)
        local count=0
        for _,p in ipairs(leaves('text')) do
            if p.layer==102 then count=count+1 end
        end
        assert(count==select('#',...),'unexpected captions: '..count)
        for _,s in ipairs({...}) do
            local p=assert(label(s),'missing '..s);visible(p)
            local _,_,w,h=p:text_rect()
            assert(p.layer==102 and w>0 and w<=p.width and h>0 and h<=p.height)
        end
    end
    function finish_charge()
        local timer=assert(pm._timers.replenish_grenades)
        local elapsed=timer.t-clock+.01
        clock=clock+elapsed;pm:_update_timers(clock);tick(clock,elapsed);step(.06)
        assert(charges==1 and not pm._timers.replenish_grenades)
    end
'''


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativeAbilities(unittest.TestCase):
    def test_ex_president_cap_stock_break_then_first_armor_point(self):
        vm = player()
        load(vm, 'PlayerDamage', DAMAGE, 'update_armor_stored_health max_armor_stored_health '
             'can_store_armor_health armor_stored_health add_armor_stored_health '
             'clear_armor_stored_health consume_armor_stored_health')
        load(vm, 'PlayerManager', MANAGER, 'chk_store_armor_health_kill_counter')
        vm.execute('''
            dm.consume_armor_stored_health=nil;dm._armor_stored_health=0
            skills.armor_health_store_amount=3;values.armor_health_store_amount={.4,.8,1.2}
            values.armor_max_health_store_multiplier={1.5};skills.armor_max_health_store_multiplier=1
            tweak_data.upgrades.armor_health_store_kill_amount=1
            function pm:body_armor_value(k) assert(k=='skill_max_health_store');return 4 end
            function hud:set_stored_health_max(x) cap=x end
            function hud:set_stored_health(x) stock=x end
            function enemy(t) return {base=function() return {_tweak_table=t} end} end
            CopDamage={is_civilian=function(t) return t=='civilian' end}
            function add(n) for _=1,n do pm:chk_store_armor_health_kill_counter(enemy('cop'),'bullet') end end
            dm:update_armor_stored_health()
            function actual()
                return dm:get_real_health(),dm:get_real_armor(),dm:armor_stored_health(),
                       dm:max_armor_stored_health(),stock,cap
            end
        ''')
        hud, ok = _lua(setup=SETUP)
        self.assertTrue(ok)
        hud.execute(RESERVE_PRELIM + '''
            local chain,_,rip,rip_bg=mount_reserve()
            local t=1
            function show(h,a,z,max,expect,want)
                cd._health,cd._armor,cd._armor_max=h,a,20
                cd._stored_health_amount,cd._max_stored_health_amount=z,max
                sync_native(chain)
                for _,dt in ipairs({.01,.05}) do
                    t=t+dt;RT:update(mgr,t,dt)
                    local bg,fill=P._gauge._stored_health_bg,P._gauge._stored_health_fill
                    assert(P:verify() and P._root:visible() and P._gauge.health_text:text()==expect)
                    assert(bg:visible() and reserve_is_exact(rip,rip_bg) and rip:alpha()==0 and rip_bg:alpha()==0)
                    -- The gauge retains a zero-width fill at known empty stock.
                    assert(bg:w()>0 and fill:visible() and math.abs(fill:w()/bg:w()-want)<1e-6)
                end
            end
        ''')

        def check(action, health, amount, capacity):
            vm.execute(action)
            h, a, stored, limit, stock_ratio, cap_ratio = vm.eval('actual()')
            self.assertAlmostEqual(stored, amount)
            self.assertEqual(limit, capacity)
            self.assertAlmostEqual(stock_ratio, amount / 100)
            self.assertAlmostEqual(cap_ratio, capacity / 100)
            hud.eval('show')(h, a, stored, limit, health, amount / capacity)

        check("pm:chk_store_armor_health_kill_counter(enemy('civilian'),'bullet')", '25%', 0, 6)
        check('add(4)', '25%', 4.8, 6)
        check('add(2)', '25%', 6, 6)
        check('skills.armor_max_health_store_multiplier=nil;dm:update_armor_stored_health()', '25%', 4, 4)
        check('dm:set_armor(0);add(1)', '25%', 4, 4)
        check('dm:set_armor(2)', '29%', 0, 4)
        check('skills.armor_max_health_store_multiplier=1;dm:update_armor_stored_health();add(1)', '29%', 1.2, 6)

    def test_anarchist_matching_damage_owner_and_strict_timer(self):
        vm = player()
        check = rails(vm)
        vm.execute('''
            values.damage_to_armor={{{3,1.5}}};skills.damage_to_armor=1
            function managers.blackmarket:equipped_armor() return 'level_1' end
            tweak_data.blackmarket.armors={level_1={upgrade_level=1}}
            function player:base() return self end
            CopDamage={register_listener=function(k,list,f) assert(k=='on_damage' and list[1]==k);on_damage=f end}
            local self,player_manager=dm,pm
        ''' + '\n' + nested(DAMAGE, 'if player_manager:has_category_upgrade("player", "damage_to_armor")',
                          'self._listener_holder:add("on_use_armor_bag"'))
        vm.execute('on_damage({attacker_unit=player})')
        check('25%', '65%')
        vm.execute('app=app+1.5;on_damage({attacker_unit=player});app=app+.01;on_damage({attacker_unit={base=ignore}})')
        check('25%', '65%')
        vm.execute('''
            local grenade={base=function() return {thrower_unit=function()return player end} end}
            on_damage({attacker_unit=grenade});step(.06);cards(0)
        ''')
        check('25%', '80%')

    def test_injector_heal_before_armor_overflow_and_independent_expiry(self):
        for advanced in (False, True):
            vm = ability()
            check = rails(vm)
            load(vm, 'PlayerManager', MANAGER, '_attempt_chico_injector')
            vm.globals().advanced = advanced
            vm.execute('''
                temporary.chico_injector=1;tweak_data.upgrades.values.temporary.chico_injector={{.75,6}}
                values.chico_injector_low_health_multiplier={{.5,.25}}
                values.chico_injector_health_to_speed={{5,1}}
                if advanced then skills.chico_injector_low_health_multiplier=1;skills.chico_injector_health_to_speed=1 end
                app=clock;local at=clock
                assert(pm:_attempt_chico_injector() and not pm:_attempt_chico_injector())
                assert(net_t==at+406 and net_span==6)
                charge('chico_injector',30);app=app+.01;frame(.01)
                assert(math.abs(radial-5.99)<1e-6 and total==6)
                app=app+.05;frame(.05);timers('chico','0,0,64,64','5.9','29.9')
                local a={damage=8,variant='bullet'}
                dm:_check_chico_heal(a);assert(dm:_calc_armor_damage(a)==8)
                fire('kills');step(.06);assert(cd_end==deadline-1)
            ''')
            check('33%' if advanced else '31%', '10%')
            vm.execute('''
                dm:set_health(99);dm:_check_chico_heal({damage=16});step(.06)
                assert(cd_end==deadline-(advanced and 3 or 1))
                timers('chico','0,0,64,64','5.9',advanced and '26.8' or '28.8')
                app=app+6;frame(.06);assert(radial==0 and total==1)
                dm:set_health(25);dm:_check_chico_heal({damage=12})
                timers('chico','0,0,64,64',nil,advanced and '26.8' or '28.8')
                finish_charge();cards(0)
            ''')
            check('25%', '10%')

    def test_sicario_event_listener_zone_entry_exit_and_armor(self):
        vm = ability()
        check = rails(vm)
        load(vm, 'PlayerManager', MANAGER, 'update_smoke_screens smoke_screens skill_dodge_chance '
             '_dodge_replenish_armor')
        vm.execute(PASSIVES + '''
            Message.OnPlayerDamage='hit';Message.OnPlayerDodge='dodge'
            function callback(_,o,k,pre)
                if pre~=nil then return function() return o[k](o,pre) end end
                return function(...) return o[k](o,...) end
            end
            function table.reverse_ipairs(t) local i=#t+1;return function()i=i-1;if i>0 then return i,t[i] end end end
            values.dodge_shot_gain={{.2,4}};skills.dodge_shot_gain=1;skills.dodge_replenish_armor=1
            values.sicario_multiplier={2};skills.sicario_multiplier=1;values.dodge_replenish_armor={true}
            values.smoke_screen_ally_dodge_bonus={.1}
            function move:m_pos() return pos end;pos=0
            pm.smoke_screens=nil;pm._smoke_screen_effects={}
            mvector3={distance_sq=function(a,b) return (a-b)^2 end};function Vector3()return {} end
            function class() return {} end
            tweak_data.projectiles={smoke_screen_grenade={duration=10,dodge_chance=.5}}
        ''')
        vm.execute(stock(SMOKE), name='@lib/' + SMOKE)
        vm.execute('''
            SmokeScreenEffect.SOUND_EVENT_NAME=nil;SmokeScreenEffect.EFFECT_IDS=nil
            function add_smoke(p,mine)
                local unit={base=function() return {_projectile_entry='smoke_screen_grenade',thrower_unit=function() if mine then return player end end} end,set_slot=ignore}
                local sm=setmetatable({},{__index=SmokeScreenEffect});sm:init(p,0,nil,true,unit)
                table.insert(pm._smoke_screen_effects,sm)
            end
            local self=pm
        ''' + nested(MANAGER, 'if self:has_category_upgrade("player", "dodge_shot_gain")',
                     'if managers.blackmarket:equipped_grenade() == "smoke_screen_grenade"') + '''
            pm._message_system.update=ignore;pm._update_damage_dealt=ignore;pm._global.synced_cocaine_stacks={}
            pm._timers={};pm._coroutine_mgr.update=ignore;pm._action_mgr={update=ignore};pm.update_poison_gas=ignore
            function draw(dt) clock=clock+dt;pm:update(clock,dt);tick(clock,dt) end
            fire('hit',{variant='melee'});assert(pm:_dodge_shot_gain()==0)
            fire('hit',{variant='bullet'});draw(.06);ink(3,'20%','Dodge','0.2','3.9')
            add_smoke(400,true);draw(.3);ink(4,'70%','Dodge','0.4','9.7','3.6')
            add_smoke(400,false);draw(.3);ink(4,'75%','Dodge','0.4','9.7','3.3')
            pos=-1;draw(.3);ink(3,'20%','Dodge','0.2','3.0')
        ''')
        check('25%', '50%')
        vm.execute('''
            pos=0;draw(.3);fire('dodge');draw(.06);ink(3,'55%','Dodge','9.0','2.7')
            assert(pm:_dodge_shot_gain()==0);draw(12);ink(0);assert(#pm:smoke_screens()==0)
        ''')
        check('25%', '100%')

    def test_stoic_damage_control_real_debt_tick_purge_shrug_and_drain(self):
        vm = ability()
        load(vm, 'PlayerDamage', DAMAGE, 'delay_damage _update_delayed_damage clear_delayed_damage '
             'remaining_delayed_damage')
        vm.execute(stock('player_actions/skills/playeractiondamagecontrol.lua'))
        vm.execute('''
            dm._delayed_damage={chunks={},epsilon=.001}
            function hud:set_teammate_delayed_damage(i,q) assert(i==4);debt=q end
            function dm:damage_simple(data) assert(data.variant=='delayed_tick');dtick=data.damage;self:change_health(-data.damage) end
            values.damage_control_passive={{75,9}};values.damage_control_cooldown_drain={{0,1},{35,2}}
            values.damage_control_healing={50};values.damage_control_auto_shrug={4}
            skills.damage_control_passive=1;skills.damage_control_cooldown_drain=2
            skills.damage_control_healing=1;skills.damage_control_auto_shrug=1
            function pm:add_modifier(k,f) assert(k=='damage_taken');mod=f;return f end
            function pm:remove_modifier(k,f) assert(k=='damage_taken' and f==mod);mod=nil end
            game_state_machine.verify_game_state=function() return down end;GameStateFilters={}
            charge('damage_control',10)
            co=coroutine.create(PlayerAction.DamageControl.Function)
            function pulse()
                local ok,err=coroutine.resume(co);assert(ok,err);assert(coroutine.status(co)=='suspended')
            end
            pulse();assert(mod(20,{variant='bullet'})==-15 and not mod(20,{variant='delayed_tick'}))
            assert(debt==15);fire('kills');step(.06);assert(cd_end==deadline-2)
        ''')
        views = [combat(armored) for armored in (False, True)]
        for view in views:
            view.execute('''
                local t=1
                function show(h,d,expect)
                    health(h);debt(d);t=t+.06;RT:update(mgr,t,.06)
                    if d>0 then check_debt(d)
                    else assert(not da:visible() and not dh:visible() and not G._delayed_armor:visible()) end
                    check_block(expect);assert(not shown(da) and not shown(dh))
                end
            ''')

        def show(expect):
            # Overlay the same observed amounts on both armor layouts. The
            # damage_simple sink above isolates the tick, not full hit routing.
            hp, debt = vm.execute('assert(debt==dm:remaining_delayed_damage());return dm:get_real_health(),debt')
            for view in views:
                view.eval('show')(hp, debt, expect)

        show('25%')
        vm.execute('''
            step(1);dm:_update_delayed_damage(clock,1);pulse();assert(math.abs(dtick-1.35)<1e-6)
            fire('ability_activated','pocket_ecm_jammer');assert(math.abs(debt-13.65)<1e-6)
        ''')
        show('24%')
        vm.execute("fire('ability_activated','damage_control');assert(debt==0 and math.abs(last.current-30.475)<1e-6)")
        show('30%')
        vm.execute("assert(mod(8,{variant='bullet'})==-6);step(3.99);pulse();assert(debt==6)")
        show('30%')
        vm.execute('step(.02);pulse();assert(debt==0 and math.abs(last.current-33.475)<1e-6)')
        show('33%')
        vm.execute('''
            dm:set_health(36);fire('kills');assert(cd_end==deadline-3)
            down=true;assert(not mod(8,{variant='bullet'}));fire('check_skills')
            assert(not mod and not next(listeners.kills));finish_charge();cards(0)
        ''')

    def hacker(self, host, reverse):
        vm = ability(host, reverse)
        vm.execute('PlayerInventory={}')
        load(vm, 'PlayerManager', MANAGER, '_attempt_pocket_ecm_jammer')
        load(vm, 'PlayerInventory', INVENTORY, (
            'get_jammer_time get_jammer_affect get_feedback_values _send_net_event '
            'is_jammer_active start_jammer_effect _start_jammer_effect stop_jammer_effect '
            '_clbk_stop_jammer_effect _stop_jammer_effect start_feedback_effect '
            '_start_feedback_effect stop_feedback_effect _clbk_stop_feedback_effect '
            '_stop_feedback_effect _feedback_heal_on_kill _jamming_kill_dodge '
            '_chk_queue_jammer_effect _chk_start_queued_jammer_effect sync_net_event '
            '_chk_remove_queued_jammer_effects'))
        vm.execute('''
            install('lib/units/beings/player/playerinventory')
            PlayerInventory._NET_EVENTS={jammer_start=1,jammer_stop=2,feedback_start=3,feedback_stop=4}
            function inv(o) return setmetatable({_unit=o},{__index=PlayerInventory}) end
            function player:key() return peer_id end;function player:base() return pm end
            bag=inv(player);function player:inventory() return bag end
            function player:sound_source() return {post_event=ignore} end
            peers={};function session:send_to_peers_synched(k,u,c,e)
                assert(k=='sync_unit_event_id_16' and u==player and c=='inventory');peers[#peers+1]=e
            end
            mgr={register_ecm_jammer=function(_,u,d) jammer=d end,whisper_mode=function() return stealth end}
            managers.groupai={state=function() return mgr end};pending={}
            managers.enemy={add_delayed_clbk=function(_,id,f,t) pending[id]={f,t} end,remove_delayed_clbk=function(_,id) pending[id]=nil end}
            function hud:activate_teammate_ability_radial(i,n) assert(i==4);duration=n end
            values.pocket_ecm_jammer_base={{affects_cameras=true,affects_pagers=true,cooldown_drain=6,duration=6,feedback_interval=1,feedback_range=2500}}
            skills.pocket_ecm_jammer_base=1;values.pocket_ecm_heal_on_kill={2};skills.pocket_ecm_heal_on_kill=1
            temporary.pocket_ecm_kill_dodge=1;tweak_data.upgrades.values.temporary.pocket_ecm_kill_dodge={{.2,30,1}}
        ''')
        return vm

    def test_hacker_first_kill_dodge_both_modes_but_only_feedback_heals(self):
        for host, stealth in product((False, True), repeat=2):
            with self.subTest(host=host, stealth=stealth):
                vm = self.hacker(host, not host)
                check = rails(vm)
                vm.globals().stealth = stealth
                vm.execute('''
                    assert(pm:_attempt_pocket_ecm_jammer() and not pm:_attempt_pocket_ecm_jammer())
                    assert(duration==6 and #peers==1 and peers[1]==(stealth and 1 or 3))
                    if stealth then assert(jammer.pager and jammer.camera and jammer.call) end
                    charge('pocket_ecm_jammer',100);pm._global.synced_grenades[peer_id].amount=1
                    step(.01);step(.05);timers('joy','0,0,64,64','5.9','99.9')
                    fire('kills');step(.06);assert(cd_end==deadline-6)
                    ink(3,'5.9','93.9','30.0');card('192,0,64,64','30.0')
                ''')
                check('25%' if stealth else '27%', '50%')
                vm.execute('''
                    if stealth then bag:stop_jammer_effect();assert(jammer==false) else bag:stop_feedback_effect() end
                    assert(#peers==2 and peers[2]==peers[1]+1 and not next(pending))
                    step(.06);ink(2,'93.8','30.0');app=app+30.05;step(.06);ink(1,'93.8')
                    finish_charge();cards(0)
                ''')

    def test_received_hacker_feedback_queue_and_natural_end_without_local_deck(self):
        for host in (False, True):
            vm = self.hacker(host, host)
            check = rails(vm)
            vm.execute('''
                skills.pocket_ecm_heal_on_kill=nil;skills.pocket_ecm_jammer_base=nil;temporary.pocket_ecm_kill_dodge=nil
                local base={is_husk_player=true}
                function base:upgrade_value(c,k)
                    if k=='pocket_ecm_jammer_base' then return values.pocket_ecm_jammer_base[1] end
                    if c=='team' and k=='pocket_ecm_heal_on_kill' then return 1 end
                end
                local remote={key=function() return 7 end,base=function() return base end,sound_source=player.sound_source}
                other=inv(remote);other:sync_net_event(3,{});step(.06);ink(1,'5.9')
                local j=assert(other._jammer_data);assert(j.heal==1 and not j.dodge_listener_key)
                other:sync_net_event(3,{});assert(#j.queued_effects==1)
                other:sync_net_event(4,{});assert(not j.queued_effects and j==other._jammer_data)
                fire('kills');step(.06);ink(1,'5.9');assert(not duration and #peers==0)
            ''')
            check('26%', '50%')
            vm.execute('''
                dm._bleed_out=true;fire('kills');dm._bleed_out=nil;assert(dm:get_real_health()==26)
                step(5.88);other:_clbk_stop_feedback_effect();step(.06);ink(0)
                assert(not other._jammer_data and not next(listeners.kills) and #peers==0)
            ''')

    def test_leech_two_kills_restore_one_segment_and_downed_activation_costs_extra(self):
        for fallen in (False, True):
            vm = ability()
            check = rails(vm)
            load(vm, 'PlayerManager', MANAGER, 'on_killshot add_copr_risen_cooldown attempt_ability')
            load(vm, 'PlayerDamage', DAMAGE, 'on_copr_killshot')
            vm.globals().fallen = fallen
            vm.execute(KILL + '''
                temporary.copr_ability=2;tweak_data.upgrades.values.temporary.copr_ability={{true,6},{true,10}}
                values.copr_static_damage_ratio={.2,.1};skills.copr_static_damage_ratio=2
                values.copr_activate_bonus_health_ratio={.4};skills.copr_activate_bonus_health_ratio=1
                values.copr_kill_life_leech={2,2};skills.copr_kill_life_leech=2
                values.copr_speed_up_on_kill={1};skills.copr_speed_up_on_kill=1
                tweak_data.upgrades.copr_risen_cooldown_add=30
                game_state_machine.verify_game_state=function() return fallen end;GameStateFilters={}
                managers.enemy={add_delayed_clbk=function(_,id,f,t) finish=f;stop=t end,remove_delayed_clbk=ignore}
                function hud:activate_teammate_ability_radial(i,n) assert(i==4);duration=n end
                function hud:set_copr_indicator(on,r) indicator=on;threshold=r end
                dm.send_set_status=ignore;dm.set_regenerate_timer_to_max=ignore
                function pm:player_timer() return TimerManager:game() end
                if fallen then dm._bleed_out=true;dm:set_health(0) end
                local id='copr_ability';pm._global.synced_grenades={[peer_id]={grenade=id,amount=1}}
                tweak_data.blackmarket.projectiles[id]={ability=true,base_cooldown=40}
                pm._message_system.notify=function(_,k,_,ability)
                    if k=='kills' then fire(k);return end
                    assert(k=='ability_activated' and id==ability);notified=true
                end
                if fallen then assert(not pm:attempt_ability(id) and not notified and not indicator) end
                skills.activate_ability_downed=1;values.activate_ability_downed={true}
                charges=1;assert(pm:attempt_ability(id) and notified and charges==0)
                charge(id,40);if fallen then fire('ability_activated',id) end;step(.06)
                assert(indicator and threshold==.1 and duration==10 and not dm:need_revive())
                assert(cd_end==deadline+(fallen and 30 or 0))
                timers('copr','0,0,64,64','10.0',fallen and '69.9' or '39.9')
                pm:on_killshot(cop,'bullet');step(.06);assert(pm._copr_kill_life_leech_num==1)
            ''')
            check('65%', '0%')
            vm.execute('''
                local at=clock;pm:on_killshot(cop,'bullet');step(.06)
                assert(dm._next_allowed_dmg_t==at+1 and pm._copr_kill_life_leech_num==0)
                timers('copr','0,0,64,64','10.0',fallen and '67.8' or '37.8')
            ''')
            check('70%', '0%')
            vm.execute('''
                app=stop+.01;finish();step(.06)
                assert(not indicator and (not not dm:need_revive())==fallen and downs==(fallen and 1 or 0))
                timers('copr','0,0,64,64',nil,fallen and '67.8' or '37.8')
                finish_charge();cards(0)
            ''')
            check('0%' if fallen else '70%', '0%')

    def test_received_leech_healing_counts_active_decks_not_copied_grenades(self):
        vm = ability()
        check = rails(vm)
        load(vm, 'PlayerManager', MANAGER, 'count_copr_ability_players')
        load(vm, 'PlayerDamage', DAMAGE, 'on_copr_heal_received')
        vm.execute('''
            values.copr_teammate_heal={.05,.1};tweak_data.upgrades.copr_specialization_tree_id=22
            tweak_data.upgrades.copr_teammate_heal_count_multipliers={1,.75,.5,.25}
            function spec(deck,tier) return {unpacked_skills=function() return {specializations={deck,tier}} end} end
            members={spec(23,9),spec(22,0)};function session:all_peers() return members end
            function heal(n) dm:on_copr_heal_received(player,n);step(.06);cards(0) end
            heal(2)
        ''')
        check('25%', '50%')
        vm.execute('members[3]=spec(22,1);heal(1)')
        check('30%', '50%')
        vm.execute('members[4]=spec(22,9);heal(2);assert(dm:get_real_health()==37.5)')
        check('38%', '50%')
        vm.execute('members[3]=nil;members[4]=nil;heal(2);assert(dm:get_real_health()==37.5)')
        check('38%', '50%')
