"""T4: gameplay decisions → actual buff primitives and local numeric rails.

The two fixtures have different Diesel doubles. Transfer only the four observed
health/armor scalars and the native conversion flag between the two fresh VMs.
No weapon name, amount, deck id or other hidden signal drives the second view.
"""
import os
import unittest

from test_hud_local_stoic import combat
from test_hud_r12_perks import load, methods, perks


DAMAGE = 'units/beings/player/playerdamage.lua'
MANAGER = 'managers/playermanager.lua'


def player():
    vm = perks()
    load(vm, 'PlayerDamage', DAMAGE, (
        'get_real_armor armor_ratio set_armor change_armor _calc_armor_damage '
        '_start_regen_on_the_side _update_can_take_dmg_timer restore_armor '
        '_init_armor_grinding_data _update_armor_grinding _update_regen_on_the_side '
        '_regenerate_armor is_berserker'))
    vm.execute(ARMOR)
    return vm


def rails(vm):
    hud = combat(armored=True)
    hud.execute(DISPLAY)
    observed = vm.eval('function() return dm:get_real_health(),dm:_max_health(),'
                       'dm:get_real_armor(),dm:_max_armor(),'
                       'pm:upgrade_value("player","armor_to_health_conversion",0) end')
    draw = hud.eval('display')

    def check(hp, armor):
        draw(*observed(), hp, armor)

    return check


ARMOR = '''
    dm._armor=10;dm._regen_on_the_side_timer=0
    function dm:_send_set_armor() armor=self:get_real_armor() end
    hud.damage_taken=ignore;dm.consume_armor_stored_health=ignore
    function red(crop,time)
        card(crop,time)
        for _,p in ipairs(leaves('bitmap')) do
            if table.concat(p.rect,',')==crop then assert(p.color.r=='FF5F78') end
        end
    end
'''

DISPLAY = '''
    local now=1
    local health,shield=assert(G.health_text),assert(G.armor_text)
    function cd:_max_health() return self.mh end
    function display(h,hm,a,am,conversion,expect_health,expect_armor)
        pm.conversion=conversion==100 and 100 or nil
        cd.hp,cd.mh,cd.ar,cd.cap=h,hm,a,am
        mgr:set_player_health({current=h,total=hm,revives=4})
        mgr:set_player_armor({current=a,total=am})
        RT:update(mgr,now+.01,.01);now=now+.06;RT:update(mgr,now,.05)
        assert(health==P._gauge.health_text and shield==P._gauge.armor_text)
        assert(shown(health) and health:text()==expect_health,health:text()..' vs '..expect_health)
        assert(shown(shield)==(expect_armor~=nil))
        assert(shield:text()==(expect_armor or ''),shield:text()..' vs '..tostring(expect_armor))
        assert(not shown(ar) and not shown(hp) and P:verify())
    end
'''

PASSIVES = '''
    tweak_data.upgrades.hostage_max_num={health=4,damage_dampener=1,stamina=4}
    function tweak_data:get_raw_value(k,id,c) return self[k][id][c] end
    PlayerDamage._HEALTH_INIT=100;dm._ARMOR_INIT=0;hostages=0;minions=0
    pm._global.team_upgrades={};pm._global.synced_team_upgrades={};pm._global.kit={equipment_slots={}}
    function pm:num_local_minions() return minions end
    function pm:body_armor_value(k) return k=='armor' and 20 or 0 end
    function pm:smoke_screens() return {} end
    function pm:get_value_from_risk_upgrade() return 0 end
    function move:running() return run end;function move:crouching() return duck end;function move:m_pos() return 1 end
    function managers.blackmarket:equipped_armor() return vest or 'level_1' end
    managers.modifiers={modify_value=function(_,k,v) return v*(mods or 1) end}
    managers.groupai={state=function() return {hostage_count=function() return hostages end} end}
    tweak_data.upgrades.values.team={health={passive_multiplier={1.1},hostage_multiplier={1.06}},armor={multiplier={1.05}}}
    values.passive_health_multiplier={1.1,1.2,1.4,1.8,2};values.tier_armor_multiplier={1.05,1.1,1.2,1.3,1.15,1.35}
    values.tier_dodge_chance={.2,.25,.3};values.level_2_dodge_addend={.05,.15,.25};values.level_2_armor_multiplier={1.2,1.4,1.65}
    values.passive_dodge_chance={.15,.3,.45};values.crouch_dodge_chance={.05,.15}
    values.mrwi_dodge_chance={.05,.1,.15,.2};values.mrwi_health_multiplier={1.2,1.4,1.6,1.8}
    values.mrwi_armor_multiplier={1.05,1.1,1.15,1.2}
    kh._BUFF_TOGGLE_SET.total_dodge_chance=true;kh.settings.total_dodge_chance=true
    function dodge(expected)
        step(.55)
        if expected then
            cards(1);card('448,192,64,64',expected);visible(assert(label('Dodge')))
            assert(leaves('bitmap')[1].color.r=='2FD3B0')
        else cards(0) end
    end
'''

KILL = '''
    CopDamage={is_civilian=function(t) return t=='civilian' end}
    cop={base=function() return {_tweak_table='cop'} end,brain=function() return {} end,movement=function() return move end}
    move.m_pos=function() return 0 end;distance=10;mvector3={distance_sq=function() return distance*distance end}
    pm._message_system.notify=ignore;pm._num_kills=0;pm._SHOCK_AND_AWE_TARGET_KILLS=5
    managers.modifiers={run_func=ignore,modify_value=function(_,k,v) return v end}
    function pm:get_current_state() return {_equipped_unit=gun} end
    tweak_data.upgrades.close_combat_distance=1800;tweak_data.upgrades.on_killshot_cooldown=1
'''


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class PerkEffects(unittest.TestCase):
    def test_native_maxima_donor_hostage_bounds_partial_ranks_armor_and_conversion(self):
        vm = player()
        load(vm, 'PlayerDamage', DAMAGE, '_max_health _raw_max_health _max_armor _raw_max_armor')
        load(vm, 'PlayerManager', MANAGER, (
            'get_hostage_bonus_multiplier team_upgrade_value body_armor_skill_multiplier '
            'health_skill_addend health_skill_multiplier body_armor_skill_addend skill_dodge_chance'))
        vm.execute(PASSIVES)
        check = rails(vm)
        check('25%', '50%')
        # Crew Chief effects received without the deck; converted cops count toward the same cap.
        vm.execute('''pm._global.synced_team_upgrades[7]={health={hostage_multiplier=1,passive_multiplier=1},
                                                         armor={multiplier=1}}''')
        check('23%', '48%')
        for n, m, expected in ((1, 0, '22%'), (1, 1, '20%'), (8, 1, '19%'), (0, 0, '23%')):
            vm.globals().hostages, vm.globals().minions = n, m
            check(expected, '48%')
        vm.execute('pm._global.synced_team_upgrades[7]=nil')
        check('25%', '50%')
        for flag, rank, hp, armor in (
                ('passive_health_multiplier', 2, '21%', '50%'), ('passive_health_multiplier', 5, '13%', '50%'),
                ('tier_armor_multiplier', 6, '25%', '37%'), ('mrwi_health_multiplier', 4, '14%', '50%'),
                ('mrwi_armor_multiplier', 4, '25%', '42%')):
            with self.subTest(flag=flag, rank=rank):
                vm.globals().skills[flag] = rank
                check(hp, armor)
                vm.globals().skills[flag] = None
                check('25%', '50%')
        vm.execute('''
            dodge();skills.passive_dodge_chance=3;dodge('45%');skills.passive_dodge_chance=nil;dodge()
            skills.passive_dodge_chance=1;skills.level_2_dodge_addend=3;skills.level_2_armor_multiplier=3
            vest='level_2';dodge('40%')
        ''')
        check('25%', '30%')
        vm.execute("vest='level_1';dodge('15%')")
        check('25%', '50%')
        vm.execute("vest='level_2';dodge('40%')")
        check('25%', '30%')
        vm.execute('''
            vest='level_1';skills.passive_dodge_chance=nil;dodge()
            skills.tier_dodge_chance=1;dodge('20%');duck=true;dodge('20%')
            skills.crouch_dodge_chance=1;dodge('25%');duck=false;dodge('20%')
            skills.tier_dodge_chance=nil;skills.mrwi_dodge_chance=4;dodge('20%')
            skills.mrwi_dodge_chance=nil;dodge()
            values.health_decrease={.5};skills.health_decrease=1
            values.armor_increase={1,1.1,1.2};skills.armor_increase=3
        ''')
        check('50%', '13%')
        vm.execute('mods=1.1')
        check('45%', '11%')
        vm.execute('mods=nil;skills.health_decrease=nil;skills.armor_increase=nil')
        check('25%', '50%')
        vm.execute('skills.armor_to_health_conversion=1;values.armor_to_health_conversion={100};dm:set_armor(0)')
        check('21%', None)
        vm.execute('skills.armor_to_health_conversion=nil;dm:set_armor(10)')
        check('25%', '50%')

    def test_armorer_and_copycat_separate_protection_from_both_lockouts(self):
        vm = player()
        check = rails(vm)
        check('25%', '50%')
        vm.execute('''
            tweak_data.upgrades.values.temporary.armor_break_invulnerable={{2,15},{2,45}}
            function protection(active,seconds)
                step(.06);cards(active and 2 or 1)
                local normal,lock=0,0
                for _,p in ipairs(leaves('bitmap')) do
                    assert(table.concat(p.rect,',')=='384,64,64,64')
                    if p.color.r==1 then normal=normal+1
                    else
                        assert(p.color.r=='FF5F78');lock=lock+1
                        local t=assert(label(seconds));visible(t)
                        assert(math.abs(t.x+t.width/2-p.x-p.width/2)<.01)
                    end
                end
                assert(normal==(active and 1 or 0) and lock==1)
            end
        ''')
        for rank, seconds in enumerate((15, 45), 1):
            vm.globals().temporary.armor_break_invulnerable = rank
            vm.execute('''
                cards(0);assert(dm:_calc_armor_damage({damage=11})==10 and armor==0)
                assert(dm._can_take_dmg_timer==2);step(.01);cards(0)
            ''')
            vm.globals().protection(True, f'{seconds}.0')
            check('25%', '0%')
            # dt for the damage timer advances while Application time is held.
            vm.execute('dm:_update_can_take_dmg_timer(2);dm:_regenerate_armor()')
            vm.globals().protection(False, f'{seconds}.0')
            check('25%', '100%')
            vm.globals().app += seconds
            vm.execute('step(.06);cards(0);dm:set_armor(10)')
        vm.execute('assert(sounds.shield_full_indicator==2 and sounds.player_armor_gone_stinger==2)')

    def test_hitman_delayed_regen_and_anarchist_ticks_are_actual_armor_not_a_countdown(self):
        vm = player()
        check = rails(vm)
        vm.execute('''
            skills.passive_always_regen_armor=1;values.passive_always_regen_armor={1.5}
            assert(dm:_calc_armor_damage({damage=10})==10);dm:_update_regen_on_the_side(1.25)
            step(.06);cards(0)
        ''')
        check('25%', '0%')
        vm.execute('dm:_update_regen_on_the_side(.25);step(.06);cards(0);assert(sounds.shield_full_indicator==1)')
        check('25%', '100%')
        vm.execute('''
            skills.passive_always_regen_armor=nil;skills.armor_grinding=1;values.armor_grinding={{{1,2},{1.5,3}}}
            function managers.blackmarket:equipped_armor() return 'level_1' end
            tweak_data.blackmarket.armors={level_1={upgrade_level=1}}
            assert(dm:_init_armor_grinding_data());dm:set_armor(10);dm:_update_armor_grinding(1,1.75)
        ''')
        check('25%', '50%')
        vm.execute('dm:_update_armor_grinding(2,.25);step(.06);cards(0)')
        check('25%', '55%')
        vm.execute('dm:_update_armor_grinding(4,2);step(.06);cards(0)')
        check('25%', '60%')

    def test_sociopath_near_far_and_refused_kill_do_not_double_restore(self):
        vm = player()
        load(vm, 'PlayerManager', MANAGER, 'on_killshot')
        check = rails(vm)
        vm.execute(KILL + '''
            for k,value in pairs({killshot_regen_armor_bonus=3,killshot_close_regen_armor_bonus=3,
                                  melee_kill_life_leech=.1}) do skills[k]=1;values[k]={value} end
            distance=1800;pm:on_killshot(cop,'melee');step(.06);cards(0)
        ''')
        check('35%', '80%')
        vm.execute("pm:on_killshot(cop,'melee');assert(pm._num_kills==2 and pm._on_killshot_t==201)")
        check('35%', '80%')
        vm.execute("app=201;distance=1801;pm:on_killshot(cop,'bullet');step(.06);cards(0)")
        check('35%', '95%')
        vm.execute("app=202;distance=10;pm:on_killshot(cop,'melee');step(.06);cards(0)")
        check('45%', '100%')

    def test_infiltrator_native_hostility_gate_cap_and_actual_timer(self):
        vm = player()
        check = rails(vm)
        # Exact guarded branch of the melee writer without its raycast, sound and impact paths.
        src = methods('units/beings/player/states/playerstandard.lua', 'PlayerStandard:_do_melee_damage')
        start = src.index('if managers.player:has_category_upgrade("temporary", "melee_life_leech")')
        end = src.index('local action_data = {}', start)
        vm.execute('function steal(self,character_unit)\n' + src[start:end] + '\nend')
        vm.execute('''
            managers.enemy={is_enemy=function() return true end}
            target={character_damage=function()return {dead=function() return false end} end,
                base=function()return {char_tweak=function()return {} end} end,
                anim_data=function()return {hands_tied=tied} end}
            temporary.melee_life_leech=1;tweak_data.upgrades.values.temporary.melee_life_leech={{.2,10}}
            dm:set_health(90);tied=true;steal(dm,target);step(.06);cards(0)
        ''')
        check('90%', '50%')
        vm.execute("tied=false;steal(dm,target);step(.06);cards(1);red('448,256,64,64','10.0')")
        check('100%', '50%')
        vm.execute("dm:set_health(30);app=209;steal(dm,target);step(.06);red('448,256,64,64','1.0')")
        check('30%', '50%')
        vm.execute("app=210;step(.06);cards(0);steal(dm,target);step(.06);red('448,256,64,64','10.0')")
        check('50%', '50%')

    def test_biker_counts_only_accepted_stacks_and_keeps_real_distinct_deadlines(self):
        vm = player()
        check = rails(vm)
        vm.execute('''
            tweak_data.upgrades.wild_max_triggers_per_time=4;tweak_data.upgrades.wild_trigger_time=4
            CopDamage={is_civilian=function(t) return t=='civilian' end}
            cop={base=function() return {_tweak_table='cop'} end}
            skills.wild_health_amount=1;skills.wild_armor_amount=1
            values.wild_health_amount={.5};values.wild_armor_amount={.5}
            function stack(n,time)
                step(.06);timers('wild','0,0,64,64',time)
                local count=assert(label('x'..n));assert(count.layer==103);visible(count)
            end
            pm:chk_wild_kill_counter({base=function()return {_tweak_table='civilian'} end},'bullet')
            step(.06);cards(0)
            for i=1,5 do pm:chk_wild_kill_counter(cop,'bullet');stack(math.min(i,4),'4.0') end
            assert(#pm._wild_kill_triggers==4)
        ''')
        check('27%', '60%')
        vm.execute('''
            app=204;step(.06);cards(0);dm:set_health(25);dm:set_armor(10)
            pm:chk_wild_kill_counter(cop,'bullet');stack(1,'4.0');app=204.25
            for _,k in ipairs({'less_armor_wild_health','less_health_wild_armor',
                               'less_armor_wild_cooldown','less_health_wild_cooldown'}) do
                skills[k]=1;values[k]={{.1,.1}}
            end
            pm:chk_wild_kill_counter(cop,'bullet');stack(2,'3.8')
            assert(math.abs(pm._wild_kill_triggers[1]-207.15)<.001 and pm._wild_kill_triggers[2]==208)
            app=207.2;stack(1,'0.8');app=208;step(.06);cards(0)
        ''')
        check('26%', '59%')

    def test_gambler_distinct_healing_sharing_and_ammo_deadlines(self):
        vm = player()
        check = rails(vm)
        vm.execute('AmmoClip={EVENT_IDS={bonnie_share_ammo=1,register_grenade=16}}')
        load(vm, 'AmmoClip', 'units/pickups/ammoclip.lua',
             '_chk_loose_ammo_restore_health _chk_loose_ammo_give_team sync_net_event')
        vm.execute('''
            local t=tweak_data.upgrades
            t.loose_ammo_restore_health_values={base=8,cd=3,multiplier=.2}
            t.loose_ammo_give_team_health_ratio=.5;t.loose_ammo_give_team_ratio=.5
            t.values.temporary.loose_ammo_restore_health={{{8,12},3},{{12,16},3},{{16,20},3}}
            t.values.temporary.loose_ammo_give_team={{true,5}}
            skills.loose_ammo_restore_health_give_team=1;values.loose_ammo_restore_health_give_team={true}
            temporary.loose_ammo_give_team=1;temporary.loose_ammo_restore_health=3
            skills.gain_life_per_players=1;values.gain_life_per_players={.2}
            function pm:num_connected_players() return 1 end
            function pm:num_players_with_more_health() return 1 end
            function math.round(n) return math.floor(n+.5) end
            packets={};function session:send_to_peers_synched(name,unit,kind,id)
                assert(name=='sync_unit_event_id_16' and kind=='pickup');packets[#packets+1]=id
            end
            math.random=function(lo,hi) assert(lo==16 and hi==20);return hi end
            function get_ammo() AmmoClip:_chk_loose_ammo_restore_health(player);AmmoClip:_chk_loose_ammo_give_team() end
            get_ammo();get_ammo();step(.06);cards(2)
            red('320,320,64,64','5.0');red('256,320,64,64','3.0')
            assert(table.concat(packets,',')=='14,1' and sounds.pickup_ammo_health_boost==1)
            assert(math.abs(last.current-29.8)<.001)
        ''')
        check('30%', '50%')
        vm.execute('''
            app=203;step(.06);cards(1);red('320,320,64,64','2.0');app=205;step(.06);cards(0)
            temporary.loose_ammo_give_team=nil;temporary.loose_ammo_restore_health=nil
            AmmoClip:sync_net_event(packets[1]);step(.06);cards(0)
            assert(math.abs(last.current-31.8)<.001 and sounds.pickup_ammo_health_boost==2)
            dm._bleed_out=true;AmmoClip:sync_net_event(packets[1]);assert(sounds.pickup_ammo_health_boost==2)
        ''')
        check('32%', '50%')
