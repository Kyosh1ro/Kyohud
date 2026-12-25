"""R12: check changing source values on the actual counters and combat row."""
import os
import unittest

from test_hud_assault_render import _lua_with_assault_state
from test_hud_mission_acceptance import _lua_acc
from test_hud_r12_abilities import MANAGER, PASSIVES, ability, load, nested
from test_hud_r12_side_effects import methods


UPGRADES = 'tweak_data/upgradestweakdata.lua'
RPC = 'network/handlers/unitnetworkhandler.lua'
GAME = os.getenv('KYOHUD_PD2_LUA')


def reduction():
    vm = ability()
    load(vm, 'PlayerManager', MANAGER, 'get_current_state damage_reduction_skill_multiplier '
         'get_hostage_bonus_multiplier team_upgrade_value')
    vm.execute(PASSIVES + """
        kh.settings.total_dodge_chance=false
        kh._BUFF_TOGGLE_SET.damage_reduction=true;kh.settings.damage_reduction=true
        move._current_state={_interacting=function() return false end}
        tweak_data.upgrades.values.team.damage_dampener={team_damage_reduction={.9}}
        function reduced(expected,text)
            assert(math.abs(pm:damage_reduction_skill_multiplier('bullet')-expected)<.00001)
            assert(dm:get_real_health()==25)
            step(.55)
            if not text then ink(0);return end
            ink(1,'Dmg-',text);card('800,640,80,80',text)
            assert(leaves('bitmap')[1].color.r=='8AA2FF')
        end
    """)
    return vm


@unittest.skipUnless(GAME and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class VisibleValues(unittest.TestCase):
    def test_bullet_multiplier_updates_with_fixed_health_and_loses_the_donor(self):
        reduction().execute("""
            reduced(1)
            pm._global.synced_team_upgrades[7]={damage_dampener={team_damage_reduction=1}}
            reduced(.9,'-10%')
            values.passive_damage_reduction={.5};skills.passive_damage_reduction=1
            reduced(.8,'-20%')
            skills.passive_damage_reduction=nil;reduced(.9,'-10%')
            pm._global.synced_team_upgrades[7]=nil;reduced(1)
        """)

    def test_melee_changes_on_health_alone_with_same_weapon_and_no_hit(self):
        vm = ability()
        load(vm, 'PlayerManager', MANAGER, 'get_current_state get_melee_dmg_multiplier')
        vm.execute("""
            kh._BUFF_TOGGLE_SET.melee_damage_increase=true;kh.settings.melee_damage_increase=true
            function managers.blackmarket:equipped_melee_weapon() return 'test' end
            tweak_data.blackmarket.melee_weapons={test={stats={weapon_type='sharp'}}}
            tweak_data.hud_icons={get_icon_data=function(_,k)
                if k=='throwing_axe' then return 'guis/textures/pd2/equipment_02',{0,0,32,32} end end}
            pm._melee_dmg_mul=1;move._current_state={};skills.melee_damage_health_ratio_multiplier=1
            local self=move._current_state
        """ + nested('units/beings/player/states/playerstandard.lua',
                     'self._damage_health_ratio_mul_melee =', 'self._single_shot_autofire =') + """
            assert(self._damage_health_ratio_mul_melee==2.5)
            local function view(hp,text,bonus)
                dm:set_health(hp);step(.55)
                if not text then ink(0);return end
                -- The separate Berserker skill cell is not the aggregate multiplier.
                ink(2,'M.Dmg+',text,bonus)
                card('0,0,32,32',text);card('160,160,80,80',bonus)
                for _,icon in ipairs(leaves('bitmap')) do
                    if icon.rect[1]==0 then
                        assert(icon.texture=='guis/textures/pd2/equipment_02' and icon.color.r=='D66BFF')
                    end
                end
            end
            view(50);view(25,'x2.25','+125%');view(40,'x1.5','+50%');view(25,'x2.25','+125%');view(50)
        """)

    def test_revive_rpc_rejection_then_two_ranks_and_early_removal(self):
        for rank, factor, text in [(1, .7, '-30%'), (2, .2, '-80%')]:
            with self.subTest(rank=rank):
                vm = reduction()
                g = vm.globals()
                g.rank, g.factor, g.percent = rank, factor, text
                vm.execute('UnitNetworkHandler={}')
                load(vm, 'UnitNetworkHandler', RPC, 'revive_player')
                vm.execute('local self=tweak_data.upgrades\n' + nested(
                    UPGRADES, 'self.first_aid_kit = {}', 'self.grenade_crate_base ='))
                vm.execute("""
                    local rpc,peer=UnitNetworkHandler,{}
                    rpc._gamestate_filter={need_revive='down'}
                    rpc._verify_sender=function(x) if x==peer then return x end end
                    rpc._verify_gamestate=function(k) return k=='down' and dm:need_revive() end
                    hit(25);step(.06);assert(dm:need_revive());ink(0)
                    rpc:revive_player(0,rank,{});step(.06);assert(dm:need_revive());ink(0)
                    rpc:revive_player(0,rank,peer);step(.06)
                    assert(not dm:need_revive() and events.on_revive==1)
                    assert(pm:get_temporary_property('revived_damage_reduction',1)==factor)
                    ink(1,'5.0');card('0,800,80,80','5.0')
                    app=app+1;step(.55);ink(2,'4.0','Dmg-',percent)
                    card('0,800,80,80','4.0');card('800,640,80,80',percent)
                    if rank==1 then pm._temporary_properties:remove_property('revived_damage_reduction')
                    else app=app+4.1 end
                    reduced(1);assert(events.on_revive==1)
                """)

    def test_inspire_rpc_uses_the_recipient_clock_and_one_delayed_callback(self):
        vm = ability(False)
        vm.execute('UnitNetworkHandler={};PlayerMovement=move;move._unit=player;function player:key()return 87 end')
        load(vm, 'PlayerMovement', 'units/beings/player/playermovement.lua',
             'on_morale_boost morale_boost clbk_morale_boost_expire')
        load(vm, 'UnitNetworkHandler', RPC, 'long_dis_interaction')
        vm.execute('local self=tweak_data.upgrades\n' + nested(
            UPGRADES, 'self.morale_boost_speed_bonus =', 'self.morale_boost_base_cooldown ='))
        vm.execute("""
            install('lib/units/beings/player/playermovement')
            tweak_data.skilltree.skills.inspire={icon_xy={4,9}}
            local rpc=UnitNetworkHandler
            managers.slot={get_mask=function(_,key) return key end}
            function player:in_slot(k) return k=='criminals' end
            function player:brain() end
            local donor={in_slot=player.in_slot}
            rpc._gamestate_filter={any_ingame='ok'};rpc._verify_gamestate=function(k)return k=='ok' end
            rpc._verify_character=function(x)return x==player or x==donor end
            local ticket,finish,expires,renewed
            managers.enemy={add_delayed_clbk=function(_,id,f,t)
                assert(not ticket);ticket,finish,expires=id,f,t end,
                reschedule_delayed_clbk=function(_,id,t) assert(ticket==id);expires=t;renewed=true end}
            local function shout(who,n) rpc:long_dis_interaction(player,n,who,false) end
            local function see(dt,text)
                step(dt);ink(1,'[Ally]',text);card('320,720,80,80',text)
                assert(leaves('bitmap')[1].color.r=='52D6FF')
            end
            shout({},1);shout(donor,0);step(.06);ink(0);assert(not ticket)
            shout(donor,1);local original=expires
            assert(move:morale_boost().expire_clbk_id==ticket and original==clock+10)
            see(.06,'9.9');app=app+400;see(1,'8.9')
            shout(donor,1);assert(renewed and expires==clock+10);see(.06,'9.9')
            see(original-clock,'1.1');step(expires-clock);finish();step(.06)
            assert(not move:morale_boost() and not provider:get_buff('inspire'));ink(0)
        """)

    def test_ally_kit_range_crossings_on_the_beneficiary_update(self):
        vm = ability()
        load(vm, 'PlayerManager', MANAGER, 'update_smoke_screens smoke_screens')
        vm.execute(methods('units/equipment/first_aid_kit/firstaidkitbase.lua',
                           'FirstAidKitBase.Add', 'FirstAidKitBase.GetFirstAidKit', 'FirstAidKitBase.Remove',
                           'FirstAidKitBase:set_server_information', 'FirstAidKitBase:server_information'))
        vm.execute("""
            FirstAidKitBase.List={};mvector3={distance=function(a,b)return math.abs(a-b) end}
            tweak_data.skilltree.skills.tea_cookies={icon_xy={2,1}}
            pm._smoke_screen_effects={};pm._message_system.update=ignore;pm._update_damage_dealt=ignore
            pm._global.synced_cocaine_stacks={};pm._timers={};pm._coroutine_mgr.update=ignore
            pm._action_mgr={update=ignore};pm.update_poison_gas=ignore
            local kit=setmetatable({},{__index=FirstAidKitBase})
            local where,uses=7.99,0
            function managers.network:get_peer_safe(id)
                assert(id==3);return {set_used_deployable=function()uses=uses+1 end}
            end
            kit:set_server_information(3)
            assert(kit:server_information().owner_peer_id==3 and peer_id and peer_id~=3)
            function player:position() return where end
            FirstAidKitBase.Add(kit,10,2)
            local function walk(pos,dt,n)
                where=pos;pm:update(clock+dt,dt);step(dt);ink(n)
                if n==1 then
                    local icon=leaves('bitmap')[1]
                    assert(icon.texture=='guis/textures/pd2/skilltree_2/icons_atlas_2')
                    assert(table.concat(icon.rect,',')=='160,80,80,80' and icon.color.r==1)
                end
                assert(uses==1 and not provider:get_buff('uppers_debuff'))
            end
            walk(7.99,.26,0);walk(8,.01,0);walk(8,.26,1);walk(8.5,.26,1)
            walk(7.99,.26,0);walk(8,.26,1);FirstAidKitBase.Remove(kit);walk(8,.26,0)
        """)

    def test_down_removes_visible_weapon_medal_but_keeps_earned_score(self):
        ability().execute("""
            RequiredScript='lib/units/beings/player/playerdamage';dofile(ModPath..'lua/ky_playerdamage.lua')
            managers.localization=nil
            for i=1,5 do kh:add_kill('Guard',1,true,nil,nil,'shotgun');step(.06) end
            assert(label('First Blood') and kh._weapon_streaks.shotgun.count==5)
            step(1.7);visible(assert(label('SHOTGUN SPREE')))
            hit(25);assert(downs==1 and not next(kh._weapon_streaks))
            step(.01);assert(label('SHOTGUN SPREE')) -- still before the next combat paint
            step(.06);assert(not label('SHOTGUN SPREE') and label('Guard'))
            assert(kh._heist_kill_count==5 and kh._heist_score_total==5)
            visible(assert(label('+5')));init();step(.06)
            assert(not label('+5') and kh._heist_score_total==0 and kh._heist_kill_count==0)
        """)


class Counters(unittest.TestCase):
    def test_converted_registry_entries_to_ink_including_nil_dead_and_unknown(self):
        vm, loaded = _lua_with_assault_state(converted_alive=0)
        self.assertTrue(loaded)
        vm.execute("""
            local h=managers.hud;kyohud.hud.runtime:mount(h)
            local a,g=kyohud.hud.assault,managers.groupai:state()
            local function cop()
                return {_alive=true,character_damage=function(s) return s end,
                    dead=function(s) if s.bad then error('unreadable') end;return s.killed end}
            end
            local p,icon,t=nil,nil,1
            local function view(value,dt)
                t=t+dt;a:update(h,t,dt)
                p=p or assert(a._converted_prim);icon=icon or assert(a._converted_icon)
                assert(a._converted_prim==p and a._converted_icon==icon and p:text()==value,p:text())
                assert(a._native_acquired and a._render_verified and a._hostages_prim:text()=='4')
                local _,_,w,height=p:text_rect();assert(w>0 and w<=p:w() and height>0 and height<=p:h())
                for _,obj in ipairs({p,icon}) do
                    while obj do assert(alive(obj) and obj:visible() and obj:alpha()>0);obj=obj:parent() end
                end
            end
            local first,second=cop(),cop();view('0',.55)
            g._converted={[47]=first};view('0',.01);view('1',.55);view('1',.55)
            first.killed=true;view('0',.55);g._converted[47]=second;view('1',.55)
            second.bad=true;view('--',.55);second.bad=false;view('1',.55)
            g._converted=nil;view('--',.55);g._converted={};view('0',.55)
        """)

    @unittest.skipUnless(GAME, 'PAYDAY 2 sources')
    def test_secured_counter_reads_absolute_bank_after_stock_insert_not_pickup(self):
        vm, loaded = _lua_acc()
        self.assertTrue(loaded)
        vm.execute(methods('managers/lootmanager.lua', 'LootManager:get_secured_bags_amount',
                           'LootManager:sync_secure_loot'))
        vm.execute("""
            tweak_data.carry={small_loot={cash=true},gold={},car={is_vehicle=true}}
            managers.job={current_level_id=function()return 'test' end}
            tweak_data.levels.test.name_id='heist_test'
            managers.localization={text=function(_,s)return s=='heist_test' and 'Test Heist' or 'BAGS' end}
            managers.player={upgrade_value_by_level=function()return 1 end}
            local awards,presentations=0,0
            function LootManager:_check_triggers() end
            function LootManager:check_achievements() awards=awards+1 end
            function LootManager:_present() presentations=presentations+1 end
            local m,l=kyohud.hud.mission,managers.loot
            l._global.secured={{carry_id='gold'}};l._global.mandatory_bags={amount=1}
            kyohud.settings.enable_hud_foundation=true;kyohud.settings.enable_mission=true
            local parent=_make_parent();_make_mgr(parent);local h=managers.hud
            h:_create_heist_timer();kyohud.hud.runtime:mount(h);h:feed_heist_time(12);m:update(h,1,.06)
            local p=assert(m._bags_prim)
            local function view(text)
                assert(p==m._bags_prim and p:text()==text and m._bags_label_prim:text()=='BAGS')
                assert(m._native_acquired and m:_verify_render())
                for _,x in ipairs({p,m._bags_label_prim,m._root_panel,kyohud.hud.runtime._root_panel,parent}) do
                    assert(alive(x) and x:visible() and x:alpha()>0)
                end
                local _,_,w,height=p:text_rect();assert(w>0 and w<=p:w() and height>0 and height<=p:h())
            end
            view('1');h:loot_value_updated();view('1')
            l:sync_secure_loot('gold',1,false,2);view('2')
            l:sync_secure_loot('cash',1,false,2);view('2');l:sync_secure_loot('car',1,true,2);view('2')
            l:sync_secure_loot('gold',1,true,2);view('3');h:loot_value_updated();view('3')
            assert(awards==4 and presentations==1 and #l._global.secured==5)
            l:sync_load({LootManager={secured={}}});view('0')
            local read=l.get_secured_bags_amount
            function l:get_secured_bags_amount() error('unavailable') end
            h:loot_value_updated();view('--');l.get_secured_bags_amount=read;h:loot_value_updated();view('0')
        """)
