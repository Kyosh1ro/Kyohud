"""Perk recipients: test actual contribution ownership rather than a slot number."""
import os
import unittest

from test_hud_r12_effects import player, rails
from test_hud_r12_health import health
from test_hud_r12_reload import armed
from test_hud_r12_shared import shared
from test_hud_r12_side_effects import methods


class Contributions(unittest.TestCase):
    def test_isolated_personal_ranks_survive_a_weaker_or_stronger_donor(self):
        for server in (True, False):
            with self.subTest(server=server):
                shared(server).execute(r'''
                    local t=tweak_data.upgrades.values.team
                    t.armor={multiplier={1.05}};t.health={hostage_multiplier={1.06}}
                    local function rank(category,key,n)
                        model.team_upgrades={[category]={[key]=1}}
                        init();tick(clock+.06,.06)
                        assert(provider:get_team_source_count('crew_chief')==1)
                        local name=assert(label('Lv'..n),'missing Lv'..n)
                        local _,_,width=name:text_rect();assert(width>0 and width<=name.width and name.height>0)
                        while name~=native do assert(alive(name) and name.alpha>0);name=name.parent end
                        assert(#leaves('bitmap')==1)
                        pm:add_synced_team_upgrade(2,'armor','multiplier',1);tick(clock+.06,.06)
                        assert(label('Lv'..math.max(7,n)) and #leaves('bitmap')==1)
                        leave(2);tick(clock+.06,.06);assert(label('Lv'..n));join(2)
                    end
                    rank('damage_dampener','team_damage_reduction',1)
                    rank('armor','multiplier',7);rank('health','hostage_multiplier',9)
                    rank('damage_dampener','team_damage_reduction',1)
                    model.team_upgrades={};init();tick(clock+.06,.06);assert(#leaves()==0)
                ''')

    def test_local_stack_against_remote_tie_departures_identity_and_session_loss(self):
        for server in (False, True):
            with self.subTest(server=server):
                shared(server).execute(r'''
                    local function mine(v) pm:set_synced_cocaine_stacks(1,v,true,1,1) end
                    pm._damage_dealt_to_cops_decay_t=108
                    mine(300);publish(2,120);expect(1,1)
                    mine(120);publish(2,300);expect(1,2)
                    mine(300);local _,winner=pm:get_best_cocaine_damage_absorption(1);expect(1,winner)
                    local stale=peers[2];publish(3,120);leave(2);leave(3);expect(1,1)
                    join(2);UnitNetworkHandler:sync_cocaine_stacks(600,true,1,1,stale)
                    assert(not stacks[2]);expect(1,1)
                    publish(2,600);expect(2,2);online=nil;leave(2);expect(nil)
                    online=session;tick(clock+.6,.6);expect(1,1)
                    mine(0);expect(nil)
                ''')


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class ReceivedBenefits(unittest.TestCase):
    def test_death_on_both_roles_uses_the_beneficiary_not_the_shooter(self):
        for host in (True, False):
            with self.subTest(host=host):
                vm = player()
                check = rails(vm)
                vm.globals().host = host
                vm.execute('CopDamage={};HuskCopDamage=setmetatable({},{__index=CopDamage})')
                vm.execute(methods('units/enemies/cop/copdamage.lua','CopDamage:_on_death','CopDamage:die'))
                vm.execute(methods('units/enemies/cop/huskcopdamage.lua','HuskCopDamage:die'))
                vm.execute(r'''
                    local no=function() end
                    managers.modifiers={run_func=no};managers.mutators={notify=no};Message=Message or {}
                    tweak_data.upgrades.wild_max_triggers_per_time=2;tweak_data.upgrades.wild_trigger_time=4
                    skills.wild_health_amount=1;skills.wild_armor_amount=1
                    values.wild_health_amount={.5};values.wild_armor_amount={.5}
                    CopDamage.is_civilian=function(t) return t=='civilian' end
                    CopDamage.MAD_3_ACHIEVEMENT=no;pm.chk_store_armor_health_kill_counter=no
                    local function death(shooter,kind)
                        local base={_tweak_table=kind or 'cop',char_tweak=function()return {}end,
                            set_slot=function(_,unit,slot)assert(slot==17)end}
                        local unit={base=function()return base end,inventory=function()return {drop_shield=no}end,
                            unit_data=function()return {}end,movement=no,interaction=no}
                        local victim=setmetatable({_unit=unit,_check_friend_4=no,_check_ranc_9=no,
                            _remove_debug_gui=no,drop_pickup=no,_chk_unique_death_requirements=no,
                            set_mover_collision_state=no},{__index=host and CopDamage or HuskCopDamage})
                        victim:die({attacker_unit=shooter,variant='bullet'});assert(victim._dead)
                    end
                    local other={};assert(pm:player_unit()==player and other~=player)
                    death(other,'civilian');step(.06);cards(0)
                    death(other);step(.06);timers('wild','0,0,64,64','4.0');visible(assert(label('x1')))
                    assert(dm:get_real_health()==25.5 and dm:get_real_armor()==10.5)
                    -- Reset before the second kill: 7 health and 5 armor steps shorten this deadline.
                    dm:set_health(25);dm:set_armor(10);app=200.25
                    for _,k in ipairs({'less_armor_wild_health','less_health_wild_armor',
                                       'less_armor_wild_cooldown','less_health_wild_cooldown'}) do
                        skills[k]=1;values[k]={{.1,.1}}
                    end
                    death(other);step(.06);visible(assert(label('x2')))
                    local hp,ar=dm:get_real_health(),dm:get_real_armor()
                    assert(hp==26 and math.abs(ar-11.2)<.00001)
                    death(other);death(player);step(.06)
                    assert(dm:get_real_health()==hp and dm:get_real_armor()==ar and #pm._wild_kill_triggers==2)
                    assert(math.abs(pm._wild_kill_triggers[1]-203.05)<.001 and pm._wild_kill_triggers[2]==204)
                    app=203.2;step(.06);timers('wild','0,0,64,64','0.8');visible(assert(label('x1')))
                    app=204;step(.06);cards(0)
                ''')
                check('26%', '56%')

    def test_ally_kit_is_consumed_once_and_its_cooldown_belongs_to_the_rescued_unit(self):
        for server in (True, False):
            with self.subTest(server=server):
                vm = health(server, False)
                vm.execute(methods('units/equipment/first_aid_kit/firstaidkitbase.lua',
                    'FirstAidKitBase.Add','FirstAidKitBase.GetFirstAidKit','FirstAidKitBase.Remove',
                    'FirstAidKitBase:set_server_information','FirstAidKitBase:server_information',
                    'FirstAidKitBase:take','FirstAidKitBase:_set_empty'))
                vm.execute(r'''
                    FirstAidKitBase.List={};mvector3={distance=function(a,b) return math.abs(a-b) end}
                    local unit={id=function() return 7 end,interaction=ignore,
                        set_slot=function(_,v) slot=v end,set_visible=function(_,v) shown=v end,
                        set_enabled=function(_,v) enabled=v end}
                    local donor={used=0};function donor:set_used_deployable(v)assert(v);self.used=self.used+1 end
                    function managers.network:get_peer_safe(id)assert(id==3);return donor end
                    local kit=setmetatable({_unit=unit},{__index=FirstAidKitBase})
                    kit:set_server_information(3);assert(kit:server_information().owner_peer_id==3 and donor.used==1)
                    FirstAidKitBase.Add(kit,10,2)
                    assert(not FirstAidKitBase.GetFirstAidKit(7.99) and FirstAidKitBase.GetFirstAidKit(8)==kit)
                    math.rand=function()return .5 end;managers.platform={presence=function()return 'Playing' end}
                    local sends=0
                    function managers.network:send_to_peers_synched(name,u,base,n)
                        assert(name=='sync_unit_event_id_16' and u==unit and base=='base' and n==2);sends=sends+1
                    end
                    start();local at=Application:time();hit(25)
                    assert(kit._empty and last.current==100 and not dm:need_revive() and downs==0)
                    kit:take(player);assert(sends==1 and sounds.pickup_fak_skill==1)
                    assert(server and slot==0 or not server and shown==false and enabled==false)
                    FirstAidKitBase.Remove(kit);frame(.01);frame(.06)
                    assert(dm._uppers_elapsed==at and provider:get_buff('uppers_debuff').expire_t==at+20)
                    visible(leaves('bitmap')[1]);assert(#leaves('bitmap')==1)
                    replace_player(25);frame(.06);bonuses(25)
                    assert(not provider:get_buff('uppers_debuff') and donor.used==1 and sends==1)
                ''')

    def test_ammo_share_updates_both_reserves_without_refilling_the_clips(self):
        vm = armed()
        vm.execute('AmmoClip={EVENT_IDS={bonnie_share_ammo=1,register_grenade=16}}')
        vm.execute(methods('units/pickups/ammoclip.lua', 'AmmoClip:sync_net_event'))
        vm.execute(r'''
            managers.hud=mgr
            function pm:local_player() return player_unit end
            tweak_data.upgrades.loose_ammo_give_team_ratio=.5
            local down,played,queries=false,0,0
            function player_unit:character_damage() return {
                is_downed=function()return down end,dead=function()return false end} end
            function player_unit:sound()return {play=function(_,s)assert(s=='pickup_ammo');played=played+1 end} end
            for _,b in ipairs({base1,base2}) do
                function b:add_ammo(ratio)
                    assert(ratio==.5);queries=queries+1
                    local cap,n,t,max=self:ammo_info()
                    if t>=max then return false end
                    self:_native_set_ammo(cap,n,math.min(max,t+4),max);return true
                end
            end
            local clip=setmetatable({},{__index=AmmoClip})
            publish(1,8,6,32,40);publish(2,30,25,120,150)
            local p=W._cards[1]._reserve_text;local q=W._cards[2]._reserve_text
            down=true;clip:sync_net_event(1,{});assert(queries==0 and played==0)
            one(1,'006','032','026');one(2,'025','120','095')
            down=false;clip:sync_net_event(1,{});assert(queries==2 and played==1)
            one(1,'006','036','030');one(2,'025','124','099')
            assert(W._cards[1]._reserve_text==p and W._cards[2]._reserve_text==q)
            R:update(mgr,1.01,.01);one(1,'006','036','030');one(2,'025','124','099')
            publish(1,8,6,40,40);publish(2,30,25,150,150)
            local paints=native_inks;clip:sync_net_event(1,{})
            assert(played==1 and queries==4 and native_inks==paints)
            disable();restored(1,'006','040');restored(2,'025','150')
        ''')
