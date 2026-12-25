"""T4/F1 — a resolved producer ID must actually reach the visible, configured card."""
import os
import unittest
from itertools import product

from test_classic_render import runtime
from test_hud_r12_health import health
from test_hud_r12_side_effects import methods


SETUP = '''
for k in pairs(skills) do skills[k]=nil end
app=200;function Application:time() return app end
tweak_data.skilltree={skills={perseverance={icon_xy={5,12}},fast_learner={icon_xy={0,10}},
    running_from_death={icon_xy={11,3}}}}
local t=tweak_data.upgrades.values.temporary
t.dmg_dampener_close_contact={{.92,7},{.84,7},{.76,7}}
t.dmg_dampener_outnumbered_strong={{.88,7}}
t.passive_revive_damage_reduction={{.7,5},{.2,5}}
t.swap_weapon_faster={{2,10}};t.reload_weapon_faster={{2,10}};t.increased_movement_speed={{1.3,10}}
kh._BUFF_TOGGLE_SET.painkiller=true;kh._BUFF_TOGGLE_SET.running_from_death=true
dm:set_health(25);tick(clock+.06,.06)
function step(dt) tick(clock+dt,dt) end
function cards(n)
    local icons=leaves('bitmap')
    assert(#icons==n,'expected '..n..' icons, got '..#icons)
    for _,p in ipairs(icons) do visible(p);assert(p.layer==101) end
    assert(violations==0)
end
function card(crop,text)
    local found
    for _,p in ipairs(leaves('bitmap')) do
        if p.rect and table.concat(p.rect,',')==crop then
            assert(not found,'duplicate '..crop);found=p
        end
    end
    assert(found,'missing visible icon '..crop);visible(found)
    local n=0
    for _,p in ipairs(leaves('text')) do
        if p.layer==102 and p.label==text and math.abs(p.x+p.width/2-found.x-found.width/2)<.01 then
            local _,_,w,h=p:text_rect()
            assert(w>0 and w<=p.width and h>0 and h<=p.height);visible(p);n=n+1
        end
    end
    assert(n==1,'missing or repeated '..text..' over '..crop)
end
'''


class Routes(unittest.TestCase):
    def test_non_team_mappings_reach_a_unique_public_definition(self):
        runtime().execute('''
            init();local c=kh.hudlist_catalog
            local missing={};local count=0
            local function visit(id)
                if type(id)=='table' then for _,v in pairs(id) do visit(v) end;return end
                if id==false then return end
                assert(type(id)=='string');count=count+1
                local targets=kh:GetVanillaHUDBuffTargets(id)
                if #targets~=1 or not c.definitions[targets[1]] then missing[#missing+1]=id end
                if c.aliases[id] and #targets==1 then assert(targets[1]==c.aliases[id]) end
            end
            for key,group in pairs(c.mappings) do if key~='team' then visit(group) end end
            assert(count>30 and #missing==0,'unrouted: '..table.concat(missing,','))
            assert(#kh:GetVanillaHUDBuffTargets('absent_upgrade')==0)
            assert(kh:GetVanillaHUDBuffTargets('underdog_aced')[1]=='underdog')
        ''')

    def test_raw_sources_merge_for_render_but_not_for_removal(self):
        runtime().execute('''
            init();kh._BUFF_TOGGLE_SET={running_from_death=true};kh.settings.running_from_death=true
            local function give(id,dt)
                kh.hudlist:event('buff','activate',id,{t=clock,duration=dt,clock='game'})
            end
            give('running_from_death_basic',10);give('running_from_death_aced',7)
            tick(100.06,.06);assert(#leaves('bitmap')==1 and label('9.9'),'missing merged timer')
            kh.hudlist:event('buff','deactivate','running_from_death_basic')
            tick(100.12,.06);assert(#leaves('bitmap')==1 and label('6.9'))
            kh.hudlist:event('buff','deactivate','running_from_death_aced')
            tick(100.18,.06);assert(#leaves('bitmap')==0 and not label('6.9'))
            give('running_from_death_basic',10);kh.hudlist:event('buff','deactivate','running_from_death_basic')
            tick(100.24,.06);assert(#leaves('bitmap')==0)
        ''')


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativeRoutes(unittest.TestCase):
    def test_close_contact_ranks_and_overdog_follow_actual_attackers(self):
        movement = methods('units/beings/player/playermovement.lua', 'PlayerMovement:_upd_underdog_skill')
        for host, reverse, rank in product((True, False), (False, True), (1, 2, 3)):
            with self.subTest(host=host, reverse=reverse, rank=rank):
                vm = health(host, reverse)
                vm.globals().rank = rank
                vm.execute(SETUP + 'PlayerMovement=move\n' + movement)
                vm.execute('''
                    temporary.dmg_dampener_close_contact=rank;temporary.dmg_dampener_outnumbered_strong=1
                    move._underdog_skill_data={chk_t=6,nr_enemies=3,chk_interval_active=6,chk_interval_inactive=1,
                        has_dmg_dampener_close=true,has_dmg_dampener=true,max_dis_sq=3240000,max_vert_dis=1000}
                    move._m_pos={z=0};move._attackers={}
                    function mvec3_dist_sq(a,b) return a.dist end
                    local function attacker(d)
                        return {movement=function() return {m_pos=function() return {dist=d,z=0} end} end}
                    end
                    local a=move._attackers
                    a[1]=attacker(3240000);move:_upd_underdog_skill(6);step(.06);cards(0)
                    a[1]=attacker(100);move:_upd_underdog_skill(7)
                    local id='close_contact_'..rank;local amount=({.92,.84,.76})[rank]
                    local face=({'-8%','-16%','-24%'})[rank]
                    assert(pm:temporary_upgrade_value('temporary','dmg_dampener_close_contact')==amount)
                    local b=assert(provider:get_buff(id));assert(b.clock=='application' and b.expire_t==207)
                    step(.01);cards(0);step(.05);card('320,256,64,64',face);cards(1);assert(label('7.0'))
                    a[2]=attacker(101);a[3]=attacker(102);app=201;move:_upd_underdog_skill(8)
                    assert(provider:get_buff(id).expire_t==208 and provider:get_buff('overdog').value==.88)
                    step(.06);cards(2);card('320,256,64,64',face);card('384,256,64,64','-12%')
                    a[3]=nil;app=207;move:_upd_underdog_skill(14);step(.06);cards(2);assert(label('1.0'))
                    app=208;step(.06);cards(1);card('320,256,64,64',face);assert(label('6.0'))
                    app=214;step(.06);cards(0);assert(not label(face) and not label('-12%'))
                ''')

    def test_revive_and_swan_song_variants_obey_one_saved_toggle(self):
        for target, key, level, duration, crop in (
                ('swan_song', 'berserker_damage_multiplier', 1, 3, '400,960,80,80'),
                ('swan_song', 'berserker_damage_multiplier', 2, 6, '400,960,80,80'),
                ('running_from_death', 'swap_weapon_faster', 1, 10, '880,240,80,80'),
                ('running_from_death', 'reload_weapon_faster', 1, 10, '880,240,80,80'),
                ('running_from_death', 'increased_movement_speed', 1, 10, '880,240,80,80'),
                ('painkiller', 'passive_revive_damage_reduction', 1, 5, '0,800,80,80'),
                ('painkiller', 'passive_revive_damage_reduction', 2, 5, '0,800,80,80')):
            with self.subTest(key=key, level=level):
                vm = health()
                g = vm.globals()
                g.id, g.key, g.level, g.duration, g.crop = target, key, level, duration, crop
                vm.execute(SETUP + '''
                    temporary[key]=level;kh.settings[id]=false
                    pm:activate_temporary_upgrade('temporary',key)
                    assert(pm:get_activate_temporary_expire_time('temporary',key)==app+duration)
                    step(.06);cards(0)
                    kh.settings[id]=true;kh:SyncGameInfoBuffs();step(.06);cards(1)
                    card(crop,tostring(duration)..'.0')
                    pm:deactivate_temporary_upgrade('temporary',key);step(.06);cards(0)
                    pm:activate_temporary_upgrade('temporary',key);step(.06);cards(1)
                    app=app+duration;step(.06);cards(0)
                ''')
