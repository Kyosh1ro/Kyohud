"""T4/F1: actual perk decisions, their separate clocks and the visible buff row."""
import os
import unittest
from itertools import product

from test_hud_r12_health import health
from test_hud_r12_routes import SETUP
from test_hud_r12_side_effects import methods


def load(vm, cls, path, names):
    vm.execute(methods(path, *(cls + ':' + name for name in names.split())), name='@lib/' + path)


def perks(server=True, reverse=False):
    vm = health(server, reverse)
    vm.execute(SETUP + 'TemporaryPropertyManager={}')
    load(vm, 'TemporaryPropertyManager', 'utils/temporarypropertymanager.lua',
         'init activate_property get_property add_to_property mul_to_property set_time has_active_property remove_property')
    load(vm, 'PlayerManager', 'managers/playermanager.lua',
         'activate_temporary_property get_temporary_property')
    vm.execute('''
        install('lib/utils/temporarypropertymanager')
        function properties()
            local t=setmetatable({},{__index=TemporaryPropertyManager});t:init();return t
        end
        pm._temporary_properties=properties()
        function timers(atlas,crop,active,cooldown)
            cards((active and 1 or 0)+(cooldown and 1 or 0))
            local seen={}
            for _,p in ipairs(leaves('bitmap')) do
                assert(p.texture=='guis/dlcs/'..atlas..'/textures/pd2/specialization/icons_atlas')
                assert(table.concat(p.rect,',')==crop)
                local color=p.color.r;assert(not seen[color],'repeated '..tostring(color));seen[color]=true
                assert(color==1 or color=='FF5F78')
                local wanted=active;if color=='FF5F78' then wanted=cooldown end
                assert(wanted,'unexpected card')
                local num=0
                for _,t in ipairs(leaves('text')) do
                    if t.layer==102 and math.abs(t.x+t.width/2-p.x-p.width/2)<.01 then
                        visible(t);local _,_,w,h=t:text_rect()
                        assert(t.label==wanted and w>0 and w<=t.width and h>0 and h<=t.height,t.label)
                        num=num+1
                    end
                end
                assert(num==(wanted==true and 0 or 1),'bad timer count')
            end
        end
    ''')
    return vm


COPYCAT = '''
key='mrwi_health_invulnerable'
tweak_data.upgrades.values.temporary[key]={{.5,2,15}};temporary[key]=1
dm._has_mrwi_health_invulnerable=true;dm._mrwi_health_invulnerable_cooldown=15
dm._mrwi_health_invulnerable_threshold=.5
function copycat(active,cooldown) timers('mrwi','192,0,64,64',active,cooldown) end
'''


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativePerks(unittest.TestCase):
    def test_copycat_rejected_headshot_does_not_restart_the_visible_lockout(self):
        vm = perks()
        vm.execute('''
            local mt=getmetatable(native)
            function mt:set_points(points) self.points={unpack(points)} end
            function mt:set_gradient_points(points) self.gradient_points=points end
            tweak_data.upgrades.on_headshot_dealt_cooldown=2
            skills.headshot_regen_health_bonus=1;values.headshot_regen_health_bonus={1}
            local messages,starts=0,0
            function pm._message_system:notify() messages=messages+1 end
            provider:register_listener('observed','buff','activate',function(_,id)
                if id=='copycat_health_shot_debuff' then starts=starts+1 end
            end)
            local function shot(now,hp,until_t,count)
                app=now;pm:on_headshot_dealt();step(.06)
                assert(last.current==hp and pm._on_headshot_dealt_t==until_t)
                timers('mrwi','64,0,64,64',nil,string.format('%.1f',until_t-now))
                local line=assert(leaves('polyline')[2]);visible(line)
                local points=line.points
                assert(#points==(now==201 and 4 or 6),'wrong perimeter')
                assert(math.abs(points[1][1]-points[#points][1])<.001)
                assert((points[#points][2]>points[1][2])==(now==201))
                local b=assert(provider:get_buff('copycat_health_shot_debuff'))
                assert(b.duration==2 and b.expire_t==until_t and starts==count,'replayed blocked headshot')
            end
            cards(0);shot(200,26,202,1);shot(201,26,202,1);shot(202,27,204,2)
            assert(messages==3);app=204;step(.06);cards(0)
            skills.headshot_regen_health_bonus=nil;pm:on_headshot_dealt();step(.06);cards(0)
            assert(messages==4 and starts==2 and last.current==27)
        ''')

    def test_copycat_threshold_is_one_protection_and_one_real_lockout(self):
        for server, reverse in product((False, True), repeat=2):
            with self.subTest(server=server, reverse=reverse):
                vm = perks(server, reverse)
                vm.execute(COPYCAT + '''
                    dm:set_health(55);hit(4);step(.06);cards(0)
                    hit(1);assert(last.current==50 and pm:has_activate_temporary_upgrade('temporary',key))
                    assert(pm:get_temporary_property(key) and pm:get_activate_temporary_expire_time('temporary',key)==202)
                    assert(dm:_calc_health_damage({damage=5,variant='bullet'})==0)
                    step(.01);cards(0);step(.05);copycat('2.0','15.0')
                    kh:SyncGameInfoBuffs();step(.06);copycat('2.0','15.0')
                    app=202;hit(5);step(.06);copycat(nil,'13.0');assert(last.current==45)
                    app=215.01;step(.06);cards(0);assert(not pm:get_temporary_property(key))
                    dm:set_health(55);hit(5);step(.06);copycat('2.0','15.0')
                    pm:deactivate_temporary_upgrade('temporary',key);step(.06);copycat(nil,'15.0')
                    pm._temporary_properties:remove_property(key);step(.06);cards(0)
                ''')

    def test_copycat_property_first_retime_and_remove_do_not_leave_a_predicted_timer(self):
        vm = perks()
        vm.execute(COPYCAT + '''
            pm:activate_temporary_property(key,8,true);step(.06);copycat(nil,'8.0')
            pm:activate_temporary_upgrade('temporary',key);step(.06);copycat('2.0','8.0')
            local foreign=properties();foreign:activate_property(key,40,true);step(.06);copycat('2.0','8.0')
            foreign:remove_property(key);step(.06);copycat('2.0','8.0')
            pm._temporary_properties:set_time(key,5);step(.06);copycat('2.0','5.0')
            pm._temporary_properties:remove_property(key);step(.06);copycat('2.0')
            app=202;step(.06);cards(0)
            pm:activate_temporary_upgrade('temporary',key);step(.06);copycat('2.0')
            pm:activate_temporary_property(key,4,true);pm._temporary_properties:remove_property(key)
            step(.06);copycat('2.0');app=204;step(.06);cards(0)
        ''')
