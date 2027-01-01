"""R12: death routing via real game methods and SuperBLT, through the combat draw."""
import json
import os
import unittest

from test_classic_render import ROOT
from test_hud_r12_abilities import MANAGER, ability, load, nested
from test_hud_r12_effects import KILL


COP = 'units/enemies/cop/copdamage.lua'


def bind_deaths(vm):
    """Install the same damage sources and recipients with or without the HUD."""
    vm.execute(KILL + r'''
        UnitNetworkHandler={_gamestate_filter={any_ingame='ok'},_verify_gamestate=function(k)return k=='ok' end,
            _verify_character_and_sender=function(u,p)return alive(u) and p==session end}
        local base={get_name_id=function()return 'held' end,selection_index=function()return 2 end,
            weapon_tweak_data=function()return {categories={'shotgun'}}end}
        gun={base=function()return base end}
        function player:inventory()return {equipped_unit=function()return gun end} end
        function player:key()return 4 end
        HuskCopDamage=setmetatable({},{__index=CopDamage});CivilianDamage={}
        Network.is_client=function()return not server end
        Global=Global or {};Global.game_settings={difficulty='normal'}
        CopDamage._variant_to_idx={};CopDamage._result_type_to_idx={}
        CopDamage.MAD_3_ACHIEVEMENT=ignore;managers.mutators={notify=ignore}
        pm.chk_store_armor_health_kill_counter=ignore;pm.chk_wild_kill_counter=ignore
        managers.statistics={killed_by_anyone=function(_,data)stats=data end}
        local deaths=0
        function managers.modifiers:run_func(k,unit,info)
            if k=='OnEnemyDied' then deaths=deaths+1 end
        end
        function originals()return deaths end
        function player:base()return {} end
        function move:remove_giveaway()end
        function victim(kind)
            local base={_tweak_table=kind,char_tweak=function()return {}end,
                        set_slot=function(_,unit,slot)assert(slot==17)end}
            local unit={base=function()return base end,inventory=function()return {drop_shield=ignore}end,
                unit_data=function()return {}end,movement=function()return move end,interaction=ignore,
                brain=function()return {}end}
            local cls=kind=='civilian' and CivilianDamage or (server and CopDamage or HuskCopDamage)
            local d=setmetatable({_unit=unit,_check_friend_4=ignore,_check_ranc_9=ignore,
                _remove_debug_gui=ignore,drop_pickup=ignore,_chk_unique_death_requirements=ignore,
                set_mover_collision_state=ignore,_HEALTH_INIT_PRECENT=1},{__index=cls})
            function unit:character_damage()return d end
            return d
        end
    ''')
    vm.execute(nested(COP,'CopDamage._variant_to_idx.dot = {','function CopDamage:sync_damage_dot('))
    vm.execute(nested('../core/lib/utils/coretable.lua','function table.get_key(', 'function table.has('))
    load(vm,'PlayerManager',MANAGER,'on_killshot')
    load(vm,'CopDamage',COP,'die _on_death sync_damage_dot chk_killshot _send_dot_attack_result')
    load(vm,'UnitNetworkHandler','network/handlers/unitnetworkhandler.lua','damage_dot')
    load(vm,'HuskCopDamage','units/enemies/cop/huskcopdamage.lua','die')
    load(vm,'CivilianDamage','units/civilians/civiliandamage.lua','_on_damage_received')


def fight(host):
    vm = ability(host)
    bind_deaths(vm)
    vm.execute(r'''
        kh.settings.enable_killfeed=true;kh.settings.killfeed_size=5
        tweak_data.hud_icons={get_icon_data=function(_,k)return 'test/'..k,{0,0,32,32} end}
        local show=kh._show_medal_card;events={}
        function kh:_show_medal_card(t,card,...)
            if card and card.event then events[card.event]=(events[card.event] or 0)+1 end
            return show(self,t,card,...)
        end
        function check_feed(name,score,sentry)
            local names,icons=0,0
            for _,p in ipairs(leaves('text')) do
                if p.label==name then visible(p);names=names+1 end
            end
            for _,p in ipairs(leaves('bitmap')) do
                if p.texture=='test/equipment_sentry' then visible(p);icons=icons+1 end
            end
            assert(names==1 and icons==(sentry and 1 or 0),name..':'..names..'/'..icons)
            assert(#kh._kills==1 and kh._kills[1].sentry==sentry and not kh._kills[1].headshot)
            assert(kh._kills[1].score==score and kh._heist_score_total==score)
            visible(assert(label(score>0 and '+'..score or tostring(score))));assert(violations==0)
        end
        function expired(name,score)
            local stop=kh._kills[1].t_end
            tick(stop+.06,stop+.06-clock)
            assert(not label(name) and not next(kh._kills) and kh._heist_score_total==score)
            for _,p in ipairs(leaves('bitmap'))do assert(p.texture~='test/equipment_sentry') end
            init();step(.06);assert(kh._heist_score_total==0 and not next(kh._recorded_kill_units))
        end
    ''')
    # Keep manifest order and the matching class for the four scoring contexts only.
    installed = []
    for hook in json.loads((ROOT / 'mod.txt').read_bytes())['hooks']:
        if hook['script_path'] in ('lua/ky_killfeed.lua', 'lua/ky_civilian_killfeed.lua'):
            vm.globals().RequiredScript = hook['hook_id']
            vm.eval('dofile')((ROOT / hook['script_path']).as_posix())
            installed.append(hook['hook_id'])
    assert len(installed) == len(set(installed)) == 4
    return vm


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class Attribution(unittest.TestCase):
    def test_client_dot_uses_sender_and_variant_never_a_throw_or_held_weapon(self):
        for variant, code, family in [('fire', 2, 'incendiary'), ('poison', 1, 'poison'), ('dot', 0, None)]:
            with self.subTest(variant=variant):
                vm = fight(False)
                g = vm.globals()
                g.variant, g.code, g.family = variant, code, family
                vm.execute(r'''
                    local function apply(who)
                        local target=victim('cop');local delivered=0;stats=nil
                        function target:_on_damage_received(info)
                            assert(info.is_synced and info.result.type=='death' and info.variant==variant)
                            delivered=delivered+1
                        end
                        function target._unit:key()return 42 end
                        -- Serialize the death separately from the receiver; replay the same payload twice.
                        local packet
                        local net={send=function(_,k,...)assert(k=='damage_dot');packet={...} end}
                        local source={_dead=true,_unit={network=function()return net end}}
                        CopDamage._send_dot_attack_result(source,{weapon_id='wpn_prj_target'},who,100,code,0)
                        assert(#packet==6 and packet[1]==who and packet[3])
                        packet[7]={};UnitNetworkHandler:damage_dot(target._unit,unpack(packet))
                        assert(delivered==0 and not target._dead)
                        packet[7]=session
                        for i=1,2 do UnitNetworkHandler:damage_dot(target._unit,unpack(packet)) end
                        assert(delivered==1 and target._dead and stats.name_id=='wpn_prj_target')
                        assert(stats.variant==variant and (kh._recorded_kill_units[target._unit]==true)==(who==player))
                    end
                    assert(kh:GetKillWeaponFamily({weapon_unit=gun})=='shotgun')
                    assert(kh:IsThrowingKill({variant='bullet',weapon_id='wpn_prj_target'}))
                    apply({key=function()return 6 end});step(.06);assert(originals()==1 and pm._num_kills==0 and not next(kh._kills))
                    apply(player);step(.06);check_feed('Cop',1,false)
                    assert(pm._num_kills==1 and originals()==2 and kh._kill_combo.count==1)
                    assert(kh._heist_kill_count==1 and kh._sentry_kill_count==0 and events.first_blood==1)
                    assert(not events.deadly_throw and not kh._kills[1].throw_icon)
                    if family then assert(kh._weapon_streaks[family].count==1) end
                    for k in pairs(kh._weapon_streaks)do assert(k==family,k) end
                    step(.01);check_feed('Cop',1,false);step(.06);check_feed('Cop',1,false)
                    expired('Cop',1)
                ''')

    def test_same_sentry_death_twice_calls_stock_twice_but_scores_once(self):
        for host in (True, False):
            with self.subTest(host=host):
                fight(host).execute(r'''
                    local owner={};local turret={sentry_gun=true,get_owner=function()return owner end}
                    local attack={attacker_unit={base=function()return turret end},variant='bullet',headshot=true}
                    victim('cop'):die(attack);step(.06)
                    assert(not next(kh._kills) and originals()==1 and kh._heist_score_total==0)
                    owner=player;local d=victim('cop');d:die(attack);step(.06);check_feed('Cop',1,true)
                    local card=kh._kills[1];local stop=card.t_end
                    d:die(attack);step(.01);check_feed('Cop',1,true)
                    step(.06);check_feed('Cop',1,true)
                    assert(originals()==3 and card==kh._kills[1] and stop==card.t_end)
                    assert(kh._sentry_kill_count==1 and kh._heist_kill_count==1 and pm._num_kills==0)
                    assert(kh._kill_combo.count==0 and not next(kh._weapon_streaks) and not next(events))
                    expired('Cop',1)
                ''')

    def test_nonlethal_civilian_callback_preserves_damage_then_charges_the_same_unit_once(self):
        for host in (True, False):
            with self.subTest(host=host):
                fight(host).execute(r'''
                    local d=victim('civilian');local calls,hits,died,disabled=0,0,0,0
                    function d:_call_listeners(info)calls=calls+1 end
                    function d:_unregister_from_enemy_manager(info)died=died+1 end
                    function d._unit:interaction()return {set_active=function(_,a,b)
                        assert(a==false and b==false);disabled=disabled+1 end} end
                    function pm:on_damage_dealt(u,info)assert(u==d._unit);hits=hits+1 end
                    local function relay(what)
                        d:_on_damage_received({result={type=what},attacker_unit=player,variant='bullet'})
                    end
                    relay('hurt');step(.06);relay('dmg_rcv');step(.01);step(.06)
                    assert(calls==2 and hits==2 and died==0 and disabled==0)
                    assert(not kh._recorded_kill_units[d._unit] and not next(kh._kills) and not label('Civilian'))
                    assert(kh._heist_score_total==0 and kh._heist_kill_count==0 and not next(events))
                    relay('death');step(.06);check_feed('Civilian',-25,false)
                    relay('death');step(.06);check_feed('Civilian',-25,false)
                    assert(calls==4 and hits==4 and died==2 and disabled==(server and 0 or 2))
                    assert(kh._kill_combo.count==0 and kh._heist_kill_count==0 and not next(events))
                    expired('Civilian',-25)
                ''')
