"""R12: equipment and weapon state before association, inside a relay and on rebuild."""
import os
import unittest
from itertools import product

import test_hud_crew_slot_reuse as reuse
import test_hud_pickup_row as pickups
from test_hud_r12_abilities import nested
from test_hud_r12_perks import load, methods
from test_hud_r12_reload import armed
from test_hud_r12_stock import inventory, remote


class RemoteItems(unittest.TestCase):
    def test_middle_and_final_removals_only_redock_the_survivors(self):
        vm = pickups.runtime(before_hooks=pickups.STOCK + pickups.REMOTE)
        vm.execute(r'''
            pm:set_synced_equipment_possession(1,'key',1)
            pm:set_synced_equipment_possession(1,'saw',2)
            pm:set_synced_equipment_possession(1,'card',3);frame(1.06)
            local x=xpos(C._cards[2]._tile);local row=assert(peer_row())
            local first,middle,last=row:child('key'),row:child('saw'),row:child('card')
            local function intact(offset)
                assert(row==peer_row() and last==row:child('card') and xpos(last)==x+offset)
                local icon=assert(last:child('bitmap'))
                assert(icon:w()>0 and icon:h()>0 and last:child('amount'):text()=='3')
                while icon~=panel_double do
                    assert(alive(icon) and icon:visible() and icon:alpha()>0);icon=icon:parent()
                end
                assert(not host_slot._panel:child('card') and #host_slot._special_equipment==0)
            end
            intact(64);assert(xpos(first)==x and xpos(middle)==x+32)
            pm:remove_equipment_possession(1,'saw');frame(1.07);frame(1.12)
            assert(first==row:child('key') and not row:child('saw'));intact(32)
            pm:remove_equipment_possession(1,'key');frame(1.18);intact(0)
            pm:remove_equipment_possession(1,'card');frame(1.19);frame(1.24)
            assert(not peer_row() and #host_slot._special_equipment==0)
            pm:set_synced_equipment_possession(1,'key',2);frame(1.30)
            assert(xpos(peer_row():child('key'))==x and not peer_row():child('card'))
        ''')


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class Relays(unittest.TestCase):
    def test_ties_read_inside_the_early_hud_relay_then_after_inventory_commit(self):
        for coupled in (True, False):
            with self.subTest(coupled=coupled):
                inventory(coupled).execute(r'''
                    local seen=0
                    Hooks:PostHook(HUDManager,'set_cable_ties_amount','snapshot_test',function()
                        seen=seen+1
                        local n=seen==1 and '3' or '1'
                        assert(stocks[2].amount:text()==(seen==1 and '01' or '00'))
                        assert(E._snapshot.cables.raw==tonumber(n));check_stock(2,n,'pending')
                    end)
                    pm:remove_special('cable_tie',2);assert(seen==1);check_stock(2,'1','committed')
                    tick(.005);check_stock(2,'1','short')
                    pm:remove_special('cable_tie');assert(seen==2);check_stock(2,'0','empty')
                    tick(.06);check_stock(2,'0','presented')
                ''')

    def test_refused_ability_neither_spends_nor_changes_visible_stock(self):
        vm = inventory()
        load(vm, 'PlayerManager', 'managers/playermanager.lua', 'attempt_ability')
        vm.execute(r'''
            local down,accepted=true,0
            GameStateFilters={downed={}};game_state_machine={verify_game_state=function(_,k)
                assert(k==GameStateFilters.downed);return down end}
            pm._message_system={notify=function(_,k,_,id)
                assert(k=='ability_activated' and id=='damage_control');accepted=accepted+1 end}
            function pm:has_category_upgrade()return false end
            function pm:has_activate_temporary_upgrade()return false end
            assert(pm:player_unit() and not pm:attempt_ability('damage_control'))
            assert(pm:get_grenade_amount(1)==1 and #sent_stock==0 and accepted==0)
            check_stock(3,'1','refused');tick(.005);check_stock(3,'1','short')
            down=false;assert(pm:attempt_ability('damage_control'))
            assert(pm:get_grenade_amount(1)==0 and #sent_stock==1 and accepted==1)
            check_stock(3,'0','spent');assert(not pm:attempt_ability('damage_control'))
            tick(.06);check_stock(3,'0','empty');assert(accepted==1)
        ''')

    def test_new_unit_and_graphical_generation_keep_only_current_peer_stock(self):
        vm = remote()
        vm.execute(r'''
            local ch=managers.criminals:characters()[2];local session=managers.network:session()
            local first=ch.unit;local previous=_remote_peer
            stocks[3].panel:bitmap({name='grenades_icon_ghost'}):set_visible(false)
            local player=entry._player_panel
            local radial=player:child('radial_health_panel') or player:panel({name='radial_health_panel'})
            entry._radial_health_panel=radial
            local ability=radial:child('radial_ability') or radial:panel({name='radial_ability'})
            if not ability:child('ability_icon') then ability:bitmap({name='ability_icon'}):set_visible(false) end
            local second=getmetatable(previous):new(2,'New owner',11,0,nil)
            local records=pm._global
            for _,key in ipairs({'synced_ammo_info','synced_grenades','synced_deployables','synced_cable_ties'}) do
                if records[key] then records[key][2]=nil end
            end
            ch.unit=nil;session:_register_peer(second);_remote_peer=second
            function second:unit() return ch.unit end
            assert(not second:unit() and second~=previous)
            tick(.6);send(1,3);send(3,0);tick(.66)
            assert(pm:get_synced_deployable_equipment(2).amount==3 and visuals==0)
            local function view(deploy,grenade)
                local c=C._cards[2];assert(C:_verify_render() and exposed(c.root))
                assert(c._name_text:text()=='New owner',c._name_text:text())
                assert(exposed(c._equipment_text) and c._equipment_text:text()==deploy,c._equipment_text:text())
                assert(exposed(c._projectile_text) and c._projectile_text:text()==grenade,c._projectile_text:text())
                assert(not exposed(stocks[1].amount) and not exposed(stocks[3].amount))
            end
            view('3','0')
            ch.unit={movement=function(u)return u end,set_visual_deployable_equipment=function()visuals=visuals+1 end}
            assert(ch.unit~=first);tick(1.25);view('3','0')
            send(1,2);send(3,1);tick(1.31);view('2','1');assert(visuals==1)
            local old=R._root_panel;R:rebuild(mgr);tick(1.37)
            assert(old~=R._root_panel);view('2','1');send(3,0);tick(1.38);view('2','0')
        ''')

    def test_rpc_before_add_panel_is_replayed_without_old_peer_digits(self):
        # Same receiver and same visible assertions as the portable slot-reuse test.
        # Replace its PM double before hook installation. The slot itself stays a double.
        setup = reuse.RENDER_SETUP + reuse.NATIVE_LIFECYCLE + r'''
            UnitNetworkHandler={_gamestate_filter={any_ingame='ok'},_verify_gamestate=function()return true end,
                _verify_sender=function(s)if s==managers.network:session():peer(2) then return s end end}
            function cm:character_by_peer_id(id)assert(id==2);return character.taken and character or nil end
            function PlayerManager:get_player_turret_for_peer() return nil end
        ''' + methods('managers/playermanager.lua', 'PlayerManager:set_synced_ammo_info') + '\n' + methods(
            'network/handlers/unitnetworkhandler.lua', 'UnitNetworkHandler:sync_ammo_amount')
        self.assertEqual(reuse.RUN.count('session:_register_peer(b)'), 1)
        replay = reuse.RUN.replace('session:_register_peer(b)', '''
            session:_register_peer(b)
            function receive(_,id,i,...)
                assert(id==2);local args={i,...};args[#args+1]=b
                UnitNetworkHandler:sync_ammo_amount(unpack(args))
            end
            UnitNetworkHandler:sync_ammo_amount(1,9,9,99,99,a)
            assert(pm:get_synced_ammo_info(2)==nil)
        ''')
        boundary = replay.index('if replay_count >= 1 then')
        self.assertEqual(replay[boundary:].count('pm:set_synced_ammo_info(2,'), 4)
        replay = replay[:boundary] + replay[boundary:].replace('pm:set_synced_ammo_info(2,', 'receive(pm,2,')
        self.assertIn('receive(pm,2, 1, 30, 0, 0, 120)', replay)
        for host, count in product((False, True), range(3)):
            with self.subTest(host=host, count=count):
                vm, ok = reuse._lua(setup=setup)
                self.assertTrue(ok)
                vm.globals().RequiredScript = 'lib/managers/playermanager'
                vm.execute(reuse.ACTORS_PATH.read_text('utf-8-sig'))
                g = vm.globals()
                g.is_host, g.replay_count, g.arrival_t = host, count, 1.18
                vm.execute(replay)

    def test_installed_inactive_then_active_underbarrel_switches_mode_and_reservoir(self):
        vm = armed()
        vm.execute('''
            RaycastWeaponBase=base2;NewRaycastWeaponBase=base2;WeaponUnderbarrel={};WeaponGadgetBase=WeaponUnderbarrel
            function table.get_key(t,v) for k,x in pairs(t) do if x==v then return k end end end
            function Idstring(k) return k end
        ''')
        ray = 'units/weapons/newraycastweaponbase.lua'
        load(vm, 'RaycastWeaponBase', 'units/weapons/raycastweaponbase.lua', 'ammo_base ammo_info')
        load(vm, 'NewRaycastWeaponBase', ray, 'gadget_overrides_weapon_functions gadget_function_override '
             'underbarrel_toggle underbarrel_name_id reset_cached_gadget')
        vm.execute(nested(ray, 'local ids_single =', 'NewRaycastWeaponBase = NewRaycastWeaponBase')
                   + methods(ray, 'NewRaycastWeaponBase:fire_mode'))
        load(vm, 'WeaponGadgetBase', 'units/weapons/weapongadgetbase.lua',
             'is_on toggle _check_state overrides_weapon_firing')
        load(vm, 'WeaponUnderbarrel', 'units/weapons/weaponunderbarrel.lua', 'ammo_base fire_mode is_underbarrel')
        vm.execute(r'''
            local function ammo(b,cap,clip,total,max)
                function b:get_ammo_max_per_clip() return cap end
                function b:get_ammo_remaining_in_clip() return clip end
                function b:get_ammo_total() return total end
                function b:get_ammo_max() return max end
                return b
            end
            local alt=WeaponUnderbarrel
            alt._on=false;alt.name_id='secondary_part';alt._tweak_data={FIRE_MODE='single'}
            alt._ammo=ammo({},1,1,6,8);ammo(base2,30,25,120,150)
            base2._assembly_complete=true;base2._fire_mode='auto';base2._locked_fire_mode=nil
            base2._parts={extra={unit={base=function() return alt end}}}
            managers.weapon_factory={get_parts_from_weapon_by_type_or_perk=function(_,k)
                assert(k=='underbarrel');return {'extra'} end,
                get_part_from_weapon_by_type=function(_,k,parts)assert(k=='underbarrel');return parts.extra end}
            local c=W._cards[2];local label=c._mode_text
            local function relay(active)
                base2:reset_cached_gadget();assert(base2:underbarrel_name_id()=='secondary_part')
                assert(base2:ammo_base()==(active and alt._ammo or base2))
                mgr:set_teammate_ammo_amount(HUDManager.PLAYER_PANEL,2,base2:ammo_info())
                assert(W._cards[2]==c and label==c._mode_text and exposed(label))
                assert(badge()==(active and 'SINGLE' or 'AUTO'),badge())
                if active then one(2,'001','006','005') else one(2,'025','120','095') end
            end
            relay(false);assert(base2:underbarrel_toggle());relay(true)
            R:update(mgr,1.01,.01);assert(badge()=='SINGLE');one(2,'001','006','005')
            assert(base2:underbarrel_toggle()==false);relay(false)
            R:update(mgr,1.07,.06);assert(badge()=='AUTO');one(2,'025','120','095')
            disable();restored(2,'025','120')
        ''')
