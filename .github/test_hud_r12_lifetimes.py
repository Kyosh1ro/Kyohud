"""State handoffs: observe the beneficial effect and its last visible frame."""
import os
import unittest

import test_hud_local_maniac_dodge as absorb
import test_hud_r12_abilities as abilities
from test_hud_r12_bots import scene
from test_hud_r12_effects import player, rails
from test_hud_r12_perks import load


class NewUnit(unittest.TestCase):
    def test_ai_replacement_drops_previous_condition_and_fraction(self):
        for host in (True, False):
            with self.subTest(host=host):
                vm = scene(before='server=' + ('true' if host else 'false'))
                vm.execute(r'''
                    local fill=card._health_fill
                    local function presented(frac)
                        assert(fill==card._health_fill and not card._health_text:visible())
                        assert(root:visible() and C:_verify_render() and C._root:visible())
                        local expected=server and frac or 0
                        assert(math.abs(fill:w()/card._hp_bg:w()-expected)<.01,fill:w()/card._hp_bg:w())
                        if expected>0 then readable(fill) end
                    end
                    expect('AI');presented(.42)
                    order(true);publish('mugshot_cuffed');expect('CUFFED',288)
                    local old=cd
                    bot,cd,mv,stock=unit_for(3)
                    function cd:health_ratio() return .88 end
                    step(.55);expect('AI');presented(.88)
                    old._fatal=true;step(.01);step(.06);expect('AI');presented(.88)
                    bot,cd,mv,stock=unit_for(3);step(.55);expect('AI');presented(.42)
                ''')


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class LastFrame(unittest.TestCase):
    def test_awake_zero_and_healed_health_are_rendered_not_estimated(self):
        vm = player()
        check = rails(vm)
        vm.execute('dm._can_take_dmg_timer=0;assert(dm:get_real_health()==25);dm:restore_health(10,true)')
        check('35%', '50%')
        vm.execute('''
            assert(dm:set_health(25));temporary.berserker_damage_multiplier=1
            hit(25);assert(dm._check_berserker_done and not dm:need_revive() and last.current==0)
        ''')
        check('0%', '50%')
        vm.execute('frame(.01);frame(.05);assert(dm:get_real_health()==0 and not dm:need_revive())')
        check('0%', '50%')
        vm.execute('''
            app=app+3.1;frame(3.1);assert(dm:need_revive());dm:revive(true)
            assert(last.current==25 and dm:get_real_armor()==dm:_max_armor())
        ''')
        check('25%', '100%')

    def test_jammer_scheduled_end_rejects_a_second_local_effect(self):
        for host in (False, True):
            with self.subTest(host=host):
                vm = abilities.NativeAbilities().hacker(host, not host)
                vm.execute(abilities.nested(abilities.INVENTORY,
                    'PlayerInventory._start_jammer_func_lookup = {}', 'function PlayerInventory:sync_net_event'))
                vm.execute(r'''
                    stealth=true;assert(pm:_attempt_pocket_ecm_jammer());step(.06);ink(1,'5.9')
                    local first=bag._jammer_data;assert(first.effect=='jamming')
                    assert(not pm:_attempt_pocket_ecm_jammer() and not first.queued_effects)
                    assert(not bag:start_jammer_effect() and not first.queued_effects)
                    local function run_end(active)
                        local key=active.stop_jamming_callback_key
                        local task=assert(pending[key]);pending[key]=nil
                        step(task[2]-clock);task[1]();step(.06)
                    end
                    run_end(first)
                    ink(0)
                    assert(not next(pending) and not bag._jammer_data and jammer==false and #peers==1)
                ''')

    def test_network_contribution_changes_local_absorption_not_the_personal_ratio(self):
        vm, ok = absorb._lua(setup=absorb.SETUP)
        self.assertTrue(ok)
        vm.execute(absorb.NATIVE_CLASS_FIXTURE)
        absorb._load_perk_native_writes(vm, self, required=True)
        vm.execute('PlayerManager=managers.player; UnitNetworkHandler={}')
        load(vm, 'PlayerManager', 'managers/playermanager.lua',
             'damage_absorption set_damage_absorption get_best_cocaine_damage_absorption '
             '_get_cocaine_damage_absorption_from_data set_synced_cocaine_stacks '
             'get_synced_cocaine_stacks update_cocaine_hud')
        load(vm, 'UnitNetworkHandler', 'network/handlers/unitnetworkhandler.lua', 'sync_cocaine_stacks')
        vm.execute(absorb.PRELIM + r'''
            local chain=mount_positive()
            local rpc=UnitNetworkHandler
            rpc._gamestate_filter={any_ingame='ok'};rpc._verify_gamestate=function()return true end
            local peer={id=function()return 3 end};rpc._verify_sender=function(s)if s==peer then return s end end
            managers.modifiers={modify_value=function(_,k,v) assert(k=='PlayerManager:GetDamageAbsorption');return v end}
            managers.criminals={character_data_by_peer_id=function()end}
            pm._damage_absorption={};pm._global.synced_cocaine_stacks={}
            function pm:upgrade_value_by_level(_,_,_,default)return default end
            Application=Application or {};function Application:digest_value(n)return n end
            tweak_data=tweak_data or {};tweak_data.upgrades={cocaine_stacks_convert_levels={30},cocaine_stacks_dmg_absorption_value=.1,
                max_cocaine_stacks_per_tick=240}
            RT:update(mgr,1,.1)
            local g=assert(P._gauge);local top=g._absorb_armor
            local t=1
            local function expect(n)
                assert(near(pm:damage_absorption(),n) and near(chain.teammate._absorb_active_amount,n))
                t=t+.06;RT:update(mgr,t,.06)
                assert(P:verify() and P._root:visible() and g==P._gauge and top==g._absorb_armor)
                for _,p in pairs(g._absorb_armor_outline) do
                    assert(p:visible()==(n>0));if n>0 then assert(p:alpha()>0 and p:w()>0 and p:h()>0) end
                end
                if n>0 then
                    assert(near(top:w(),g._armor_bg:w()*n/50,.01),top:w()..' / '..g._armor_bg:w())
                    assert(chain.absorb_shield:alpha()==0 and chain.absorb_health:alpha()==0)
                end
                assert(pm:get_local_cocaine_damage_absorption_ratio()==.6)
            end
            pm:set_damage_absorption('other',5);expect(5)
            rpc:sync_cocaine_stacks(300,true,1,1,{});expect(5)
            rpc:sync_cocaine_stacks(300,true,1,1,peer);expect(6)
            rpc:sync_cocaine_stacks(120,true,1,1,peer);expect(5.4)
            rpc:sync_cocaine_stacks(300,true,1,1,peer);expect(6)
            rpc:sync_cocaine_stacks(300,false,1,1,peer);expect(5)
            pm:set_damage_absorption('other',nil);expect(0)
        ''')

    def test_tag_owner_disappears_before_the_extended_game_deadline(self):
        vm = player()
        check = rails(vm)
        vm.execute('CoroutineManager={};PlayerAction={};UnitNetworkHandler={}')
        vm.execute(abilities.stock('utils/coroutinemanager.lua'))
        vm.execute(abilities.stock('player_actions/skills/playeractiontagteam.lua'))
        load(vm, 'PlayerManager', 'managers/playermanager.lua', 'add_coroutine sync_tag_team')
        load(vm, 'UnitNetworkHandler', 'network/handlers/unitnetworkhandler.lua', 'sync_tag_team')
        vm.execute(r'''
            pm.add_coroutine=nil
            local scheduler=setmetatable({},{__index=CoroutineManager});scheduler:init();pm._coroutine_mgr=scheduler
            function Application:error(s) error(s) end
            local values={duration=12,kill_extension=1.3,kill_health_gain=1.5,tagged_health_gain_ratio=.5}
            local base={upgrade_value=function(_,c,k)assert(k=='tag_team_base');return values end}
            remote={base=function()return base end}
            local live=alive;gone=false
            alive=function(o) if o==remote then return not gone end;return live(o) end
            local damage,ends={},{}
            CopDamage={register_listener=function(k,_,fn) damage[k]=fn end,
                       unregister_listener=function(k) damage[k]=nil end}
            function pm:add_listener(k,_,fn) ends[k]=fn end
            function pm:remove_listener(k) ends[k]=nil end
            local session=managers.network:session()
            function session:peer_by_unit(u) return {id=function()return u==player and 2 or 3 end} end
            local rpc=UnitNetworkHandler
            rpc._gamestate_filter={any_ingame='ok'};rpc._verify_gamestate=function()return true end
            rpc._verify_sender=function(s)return s==remote end
            function elapsed(dt,active)
                clock=clock+dt;scheduler:update(clock,dt)
                assert(not not scheduler:is_running('tag_team_23')==active)
                assert((next(ends)~=nil)==active and (next(damage)~=nil)==active)
            end
            function hit_for_tag()
                for _,fn in pairs(damage) do fn({attacker_unit=player,result={type='death'}}) end
            end
            rpc:sync_tag_team(player,remote,{});elapsed(.01,false)
            rpc:sync_tag_team(player,remote,remote);elapsed(.01,true)
            gone=true;elapsed(2,true);hit_for_tag();assert(dm:get_real_health()==25.75)
            app=app+600;elapsed(10.1,true)
        ''')
        check('26%', '50%')
        vm.execute('elapsed(1.21,false);hit_for_tag();assert(dm:get_real_health()==25.75)')
        check('26%', '50%')
