"""R12: calculated cards read the live movement and the game's own melee deadline."""
import os
import unittest

from test_hud_r12_abilities import MANAGER, PASSIVES, ability, load, nested
from test_hud_r12_side_effects import methods


UPGRADES = 'tweak_data/upgradestweakdata.lua'


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class CalculatedCards(unittest.TestCase):
    def test_enter_exit_and_lost_zipline_keep_armor_separate(self):
        vm = ability()
        vm.execute(PASSIVES + 'PlayerMovement=move')
        load(vm, 'PlayerManager', MANAGER, 'skill_dodge_chance')
        load(vm, 'PlayerMovement', 'units/beings/player/playermovement.lua',
             'on_enter_zipline on_exit_zipline zipline_unit')
        vm.execute('local self=tweak_data.upgrades\n' + nested(UPGRADES,
                   'self.values.player.on_zipline_dodge_chance =', 'self.values.player.movement_speed_multiplier ='))
        vm.execute(r'''
            local exits=0;local line={}
            function line:zipline()return self end
            function line:set_user(value)assert(value==nil);exits=exits+1 end
            vest='level_2';skills.level_2_dodge_addend=1;dodge('5%')
            move:on_enter_zipline(line);assert(move:zipline_unit()==line);dodge('5%')
            skills.on_zipline_dodge_chance=1;dodge('20%')
            move:on_exit_zipline();assert(exits==1 and not move:zipline_unit());dodge('5%')
            vest='level_1';dodge();move:on_enter_zipline(line);dodge('15%')
            line.dead=true;move:on_exit_zipline();assert(exits==1 and not move:zipline_unit());dodge()
        ''')

    def test_melee_hit_refreshes_the_deadline_and_expires_at_equality(self):
        vm = ability()
        load(vm, 'PlayerManager', MANAGER, 'get_current_state get_melee_dmg_multiplier')
        vm.execute(r'''
            kh._BUFF_TOGGLE_SET.melee_damage_increase=true;kh.settings.melee_damage_increase=true
            pm._melee_dmg_mul=1;move._state_data={};move._current_state={_state_data=move._state_data}
            function managers.blackmarket:equipped_melee_weapon()return 'test' end
            tweak_data.blackmarket.melee_weapons={test={stats={weapon_type='sharp'}}}
            pm._global.upgrades.melee={stacking_hit_damage_multiplier=1,stacking_hit_expire_t=1}
            tweak_data.upgrades.values.melee={}
            tweak_data.hud_icons={get_icon_data=function(_,k)
                if k=='throwing_axe' then return 'guis/textures/pd2/equipment_02',{0,0,32,32} end end}
            function view(value)
                if not value then ink(0);return end
                ink(1,'M.Dmg+',value);card('0,0,32,32',value)
                local icon=leaves('bitmap')[1]
                assert(icon.texture=='guis/textures/pd2/equipment_02' and icon.color.r=='D66BFF')
            end
        ''')
        vm.execute('local self=tweak_data.upgrades\n' + nested(UPGRADES,'self.max_melee_weapon_dmg_mul_stacks =',
                   'self.hostage_near_player_radius =') + nested(UPGRADES,
                   'self.values.melee.stacking_hit_damage_multiplier =', 'self.values.player.melee_kill_life_leech ='))
        # Exercise the three unmodified stack branches, not the preceding raycast or impact effects.
        src = methods('units/beings/player/states/playerstandard.lua','PlayerStandard:_do_melee_damage')
        branch = 'if managers.player:has_category_upgrade("melee", "stacking_hit_damage_multiplier")'
        self.assertEqual(src.count(branch), 3)
        first = src.index(branch)
        second = src.index(branch, first+1)
        third = src.index(branch, second+1)
        vm.execute('function miss(self)\n' + src[third:src.index('return col_ray',third)] + '\nend')
        vm.execute('function strike(self,t,character_unit) local dmg_multiplier=1\n' +
                   src[first:src.index('local health_ratio =',first)] + '\n' +
                   src[second:src.index('local defense_data =',second)] + '\nreturn dmg_multiplier end')
        vm.execute(r'''
            local target={character_damage=function(s)return s end,dead=function()return false end}
            local function hit() return strike(pm:get_current_state(),clock,target) end
            step(.5);view();assert(hit()==1)
            local stack=move._state_data.stacking_dmg_mul.melee
            local old=stack[1];assert(old==clock+7 and stack[2]==1)
            step(.5);view('x11');assert(hit()==11 and stack[2]==1)
            local stop=stack[1];assert(stop==old+.5)
            app=app+300;tick(old,old-clock);view('x11')
            step(.4375);view('x11');assert(clock<stop)
            step(.0625);assert(clock==stop and stack[2]==1);view()
            assert(hit()==1);step(.5);view('x11')
            values.melee_sharp_damage_multiplier={1.5};skills.melee_sharp_damage_multiplier=1
            step(.5);view('x16.5');tick(stack[1],stack[1]-clock);view('x1.5')
            skills.melee_sharp_damage_multiplier=nil;step(.5);view()
            assert(hit()==1);step(.5);view('x11')
            miss(pm:get_current_state());assert(stack[1]==nil and stack[2]==0)
            step(.5);view()
        ''')
