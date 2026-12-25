"""F1/F4: verify per-tick units, timing and legibility on the actual buff row."""
import json
import os
import unittest
from itertools import product

from test_classic_render import ROOT
from test_hud_r12_ratios import ratios
from test_hud_r12_health import health


def language(vm, choice, available=True):
    """Use the declared localization callback, without reading any saved settings."""
    manifest = json.loads((ROOT / 'mod.txt').read_bytes())['hooks']
    context = 'lib/managers/localizationmanager'
    scripts = [item['script_path'] for item in manifest if item['hook_id'] == context]
    assert scripts == ['lua/ky_localization.lua']
    g = vm.globals()
    g.requested, g.available = choice, available
    g.translations = vm.table_from({(ROOT / 'loc' / (lang + '.json')).as_posix():
                                    vm.table_from(json.loads((ROOT / 'loc' / (lang + '.json')).read_bytes()))
                                    for lang in ('english', 'french')})
    g.localization_script = scripts[0]
    vm.execute('''
        local callbacks, old = {}, Hooks
        Hooks={Add=function(_,event,id,fn) assert(id=='KH_Localization');callbacks[event]=fn end}
        local before=RequiredScript;RequiredScript='lib/managers/localizationmanager'
        dofile(ModPath..localization_script);Hooks,RequiredScript=old,before
        local loc={strings={},loaded=0}
        function loc:add_localized_strings(t) for k,v in pairs(t) do self.strings[k]=v end end
        function loc:load_localization_file(p)
            self.loaded=self.loaded+1;self:add_localized_strings(assert(translations[p],p))
        end
        function loc:text(k) return self.strings[k] or 'ERROR: '..k end
        local open,readable,save,decoder=io.open,io.file_is_readable,SavePath,json
        SavePath='fixture/'
        io.open=function(p)
            assert(p=='fixture/kyohud_settings.json')
            return {read=function() return 'settings' end,close=function() end}
        end
        json={decode=function(s) assert(s=='settings');return {language=requested} end}
        io.file_is_readable=function(p) return available and translations[p]~=nil end
        callbacks.LocalizationManagerPostInit(loc)
        io.open,io.file_is_readable,SavePath,json=open,readable,save,decoder
        assert(loc.loaded==(available and (requested==3 and 2 or 1) or 0))
        managers.localization=loc
    ''')


class RegenReadout(unittest.TestCase):
    def test_adjacent_values_fit_without_resizing_icons_or_remeasuring_stable_ink(self):
        for choice, unit in ((2, 'HP'), (3, 'PV')):
            for style in (1, 2):
                with self.subTest(choice=choice, style=style):
                    vm = ratios()
                    language(vm, choice)
                    vm.globals().unit, vm.globals().style = unit, style
                    vm.execute('''
                        for k in pairs(skills) do skills[k]=nil end
                        skills.passive_health_regen=1;skills.hostage_health_regen_addend=1
                        local a=tweak_data.upgrades.values.player
                        a.passive_health_regen={.03};a.hostage_health_regen_addend={.045}
                        function pm:get_hostage_bonus_addend() return .045 end
                        function pm:fixed_health_regen() return .5 end
                        dm._health_regen_update_timer=4;tweak_data.gui={stats_present_multiplier=10}
                        local mt=getmetatable(native);local probes=0
                        function mt:text_rect()
                            probes=probes+1
                            assert(self.kind=='text' and alive(self))
                            return 0,0,#self.label*self.font_size*.61+.37,15.75
                        end
                        kh.settings.combat_style=style
                        local function check(size,anchor)
                            kh.settings.icon_size=size;kh.settings.buff_position_x=anchor
                            tick(clock+.06,.06)
                            local boxes={};local icon=leaves('bitmap')
                            assert(#icon==3 and label('[AI]') and violations==0)
                            for _,s in ipairs({'3% / 5s','4.5% / 5s','5 '..unit..' / 5s'}) do
                                local p=assert(label(s),s);local _,_,w,h=p:text_rect()
                                assert(p.layer==102 and p.width>=w and p.height>=h,'ink exceeds '..s)
                                assert(p.x>=4-.001 and p.x+p.width<=p.parent.width-4+.001)
                                local matches=0
                                for _,b in ipairs(icon) do
                                    assert(b.width==size)
                                    if math.abs(p.x+p.width/2-b.x-b.width/2)<.01 then matches=matches+1 end
                                end
                                assert(matches==1);local n=p
                                while n~=native do assert(alive(n) and n.alpha>0);n=n.parent end
                                for _,q in ipairs(boxes) do
                                    assert(p.x+p.width<=q.x+.001 or q.x+q.width<=p.x+.001,'adjacent overlap')
                                end
                                boxes[#boxes+1]=p
                            end
                            local before=probes;reset_counts();tick(clock+.01,.01);assert(draws==0)
                            tick(clock+.05,.05);assert(draws==1 and probes==before and layouts==0)
                            assert(label('3% / 5s')==boxes[1] and alive(boxes[1]))
                            return boxes[1].x
                        end
                        dm:set_health(25)
                        local left=check(32,0);check(40,100);check(36,50)
                        assert(check(32,0)==left)
                        dm:set_health(100);tick(clock+.06,.06)
                        assert(not label('3% / 5s') and not label('4.5% / 5s') and not label('[AI]'))
                        dm:set_health(25);assert(check(32,0)==left)
                    ''')

    def test_fixed_crew_amount_uses_display_units_not_internal_health_or_percent(self):
        vm = ratios()
        for choice, available, unit, rank in ((2, True, 'HP', 'Lv'), (3, True, 'PV', 'Niv'),
                                               (3, False, 'HP', 'Lv'), (3, True, 'PV', 'Niv')):
            with self.subTest(choice=choice, available=available):
                language(vm, choice, available)
                vm.globals().unit, vm.globals().rank = unit, rank
                vm.execute('''
                    for k in pairs(skills) do skills[k]=nil end
                    function pm:fixed_health_regen() return .5 end
                    tweak_data.gui={stats_present_multiplier=10}
                    dm._health_regen_update_timer=4;dm:set_health(25)
                    init();tick(clock+.06,.06)
                    assert(managers.localization:text('ky_hud_buff_team_level')==rank)
                    assert(provider:get_buff('crew_health_regen').value==.5)
                    local face=assert(label('5 '..unit..' / 5s'),kh._buffs.crew_health_regen.value_text)
                    assert(face.layer==102 and face.color.g==1 and label('[AI]'))
                    assert(not label('0.5 HP / 5s') and #leaves('bitmap')==1)
                    dm:set_health(100);expect('',0)
                ''')

    def test_multiplier_must_be_positive_finite_and_never_guessed(self):
        vm = ratios()
        vm.execute('''
            for k in pairs(skills) do skills[k]=nil end
            function pm:fixed_health_regen() return .5 end
            managers.localization={text=function(_,k) return 'LOC:'..k end}
            tweak_data.gui={};dm._health_regen_update_timer=4
            for _,m in ipairs({10,false,0,-1,0/0,math.huge,'10',20,10}) do
                tweak_data.gui.stats_present_multiplier=m or nil
                dm:set_health(25);init();tick(clock+.06,.06)
                local value=m==10 and '5' or m==20 and '10' or '--'
                assert(label(value..' HP / 5s'),kh._buffs.crew_health_regen.value_text)
                assert(provider:get_buff('crew_health_regen').value==.5)
            end
        ''')

    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
    def test_native_fixed_heal_is_suppressed_only_while_ratio_bonus_is_active(self):
        for server, reverse in product((False, True), repeat=2):
            with self.subTest(server=server, reverse=reverse):
                vm = health(server, reverse)
                vm.execute('''
                    for k in pairs(skills) do skills[k]=nil end
                    tweak_data.gui={stats_present_multiplier=10}
                    pm._global.upgrades.team={crew_health_regen=1}
                    tweak_data.upgrades.values.team={crew_health_regen={.5}}
                    assert(pm.fixed_health_regen==PlayerManager.fixed_health_regen)
                    dm._health_regen_update_timer=4;dm:set_health(25);frame(.06)
                    local due=clock+3.94;local first=assert(label('5 HP / 5s'),'wrong displayed heal')
                    visible(first);visible(assert(label('3.9')))
                    assert(provider:get_buff('crew_health_regen').value==.5)
                    local count=pubs;frame(3.95)
                    assert(pubs==count+1 and dm:get_real_health()==25.5 and last.current==25.5)
                    visible(assert(label('0.5%')));visible(assert(label('5 HP / 5s')))
                    local next_tick=clock+5;skills.melee_damage_health_ratio_multiplier=1
                    dm:set_health(25);frame(.01);visible(assert(label('5 HP / 5s')))
                    frame(.05);visible(assert(label('+125%')))
                    assert(not label('5 HP / 5s') and not provider:get_buff('crew_health_regen'))
                    dm:set_health(50);frame(.06);visible(assert(label('5 HP / 5s')))
                    assert(math.abs(provider:get_buff('crew_health_regen').expire_t-next_tick)<.001)
                    assert(clock>due and not label('+125%'))
                    pm:player_destroyed(1);tick(clock+.06,.06);assert(not label('5 HP / 5s'))
                ''')
