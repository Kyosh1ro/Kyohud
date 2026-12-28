"""HUD Foundation: old saves, explicit false, EN/FR menu and live callbacks."""
import json
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime

from test_hud_alerts_integration import _lua_with_options
from test_hud_mission_acceptance import _KY_OPTS_STUBS

ROOT = Path(__file__).resolve().parents[1]
OPTIONS = {
    'enable_subtitles': True, 'subtitle_size': 20, 'subtitle_offset': 0,
    'subtitle_opacity': 80, 'subtitle_shadow': True,
    'enable_suspicion': True, 'suspicion_percent': True,
}


def data(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8-sig'))


def populated_menu():
    """Populate the real JSON once; selecting an option must not rebuild the menu."""
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.execute(_KY_OPTS_STUBS + """
        ModPath='mods/kyodev/'; managers={}; Hooks={callbacks={}}
        function Hooks:Add(_,id,cb) self.callbacks[id]=cb end
        function log(message) error(message) end
        local function add(_,spec)
            local item={active=not spec.disabled, callback=spec.callback, changes=0}
            function item:enabled() return self.active end
            function item:set_enabled(on) self.active=on; self.changes=self.changes+1 end
            function item:set_value(v) self.v=v end
            function item:value() return self.v end
            if spec.value~=nil then
                local v=spec.value
                if type(v)=='boolean' then v=v and 'on' or 'off' end
                item:set_value(v)
            end
            controls[spec.id]=item
            return item
        end
        MenuHelper.AddToggle,MenuHelper.AddSlider=add,add
        MenuHelper.AddMultipleChoice,MenuHelper.AddButton=add,add
        function populate()
            controls={};Hooks.callbacks.KY_PopulateMenu()
            assert(controls.ky_enable_hud_foundation and controls.ky_enable_subtitles
                and controls.ky_enable_suspicion and controls.ky_enable_team_tab)
        end
        function choose(id,value)
            local item=assert(controls[id],id)
            assert(item:enabled(),'disabled: '..id)
            if value~=nil then item:set_value(value) end
            MenuCallbackHandler[item.callback](nil,item)
        end
    """)
    g = vm.globals()
    g.json.decode = lambda raw: vm.table_from(json.loads(raw), recursive=True)
    for path in (ROOT / 'menu').glob('*.json'):
        g._ky_mem_files[g.ModPath + 'menu/' + path.name] = path.read_text('utf-8-sig')
    vm.execute((ROOT / 'lua/ky_options.lua').read_text('utf-8-sig'))
    g.populate()
    return vm


class OverlayOptions(unittest.TestCase):
    def test_foundation_toggle_refreshes_existing_items_and_nested_settings(self):
        vm = populated_menu()
        vm.execute("""
            local sub,detect=controls.ky_enable_subtitles,controls.ky_enable_suspicion
            assert(not sub:enabled() and not detect:enabled() and controls.ky_enable_team_tab:enabled())
            choose('ky_enable_hud_foundation','on')
            assert(sub:enabled() and detect:enabled(),'overlay switches stayed disabled')
            assert(controls.ky_enable_player:enabled() and controls.ky_enable_crew:enabled())
            choose('ky_subtitle_opacity',0);choose('ky_suspicion_percent','off')
            choose('ky_enable_subtitles','off')
            for _,key in ipairs({'size','offset','opacity','shadow'}) do
                assert(not controls['ky_subtitle_'..key]:enabled(),key)
            end
            assert(controls.ky_suspicion_percent:enabled())
            choose('ky_enable_suspicion','off');assert(not controls.ky_suspicion_percent:enabled())
            choose('ky_enable_hud_foundation','off');choose('ky_enable_hud_foundation','on')
            assert(not controls.ky_subtitle_shadow:enabled() and not controls.ky_suspicion_percent:enabled())
            choose('ky_enable_suspicion','on');choose('ky_enable_subtitles','on')
            assert(controls.ky_subtitle_opacity:enabled() and controls.ky_subtitle_opacity:value()==0)
            assert(controls.ky_suspicion_percent:enabled() and controls.ky_suspicion_percent:value()=='off')
            assert(sub==controls.ky_enable_subtitles and detect==controls.ky_enable_suspicion)
            kyohud.Load();assert(kyohud.settings.subtitle_opacity==0 and kyohud.settings.suspicion_percent==false)
        """)

    def test_repopulation_and_reset_leave_no_stale_controls_or_values(self):
        populated_menu().execute("""
            assert(not controls.ky_subtitle_size:enabled() and not controls.ky_suspicion_percent:enabled(),
                'child active despite disabled foundation')
            local old=controls.ky_enable_subtitles;local before=old.changes
            kyohud.settings.enable_hud_foundation=true;populate()
            assert(controls.ky_enable_subtitles:enabled() and not controls.ky_objectives_visible_limit:enabled())
            choose('ky_enable_objectives','on');assert(controls.ky_objectives_visible_limit:enabled())
            choose('ky_subtitle_size',30);choose('ky_enable_subtitles','off')
            choose('ky_enable_buffs','off');assert(not controls.ky_buff_position_x:enabled())
            choose('ky_show_total_score','off');assert(not controls.ky_show_best_streak:enabled())
            choose('ky_reset_defaults')
            assert(controls.ky_enable_hud_foundation:value()=='off' and not controls.ky_enable_subtitles:enabled())
            assert(controls.ky_enable_subtitles:value()=='on' and controls.ky_subtitle_size:value()==20)
            assert(not controls.ky_subtitle_size:enabled() and not controls.ky_objectives_visible_limit:enabled())
            assert(controls.ky_enable_team_tab:enabled() and controls.ky_show_best_streak:enabled())
            assert(controls.ky_buff_position_x:enabled() and controls.ky_opacity:value()==90)
            assert(old.changes==before and not old:enabled())
            choose('ky_enable_hud_foundation','on');assert(controls.ky_subtitle_size:enabled())
        """)

    def test_load_migrate_and_save_false_and_zero(self):
        vm, ok = _lua_with_options()
        self.assertTrue(ok)
        vm.execute("""
            local f=io.open(kyohud._settings_path,'w'); f:write('{"enable_player":true}');f:close()
            kyohud.Load()
        """)
        kh = vm.globals().kyohud
        for key, default in OPTIONS.items():
            self.assertEqual(kh._defaults[key], default, key)
            self.assertEqual(kh.settings[key], default, key)
            kh.settings[key] = False if default is True else 0
        kh.settings.subtitle_size = 27
        kh.Save()
        for key, default in OPTIONS.items():
            kh.settings[key] = default
        kh.Load()
        for key, default in OPTIONS.items():
            if default is True:
                self.assertIs(kh.settings[key], False)
        self.assertEqual(kh.settings.subtitle_opacity, 0)
        self.assertEqual(kh.settings.subtitle_size, 27)
        vm.execute("""
            local f=io.open(kyohud._settings_path,'w')
            f:write('{"subtitle_size":360,"subtitle_offset":-198,"subtitle_opacity":"bad","enable_suspicion":"false"}')
            f:close();kyohud.Load()
        """)
        self.assertEqual(kh.settings.subtitle_size, 30)
        self.assertEqual(kh.settings.subtitle_offset, -40)
        self.assertEqual(kh.settings.subtitle_opacity, 80)
        self.assertIs(kh.settings.enable_suspicion, True)

    def test_menu_callbacks_match_defaults_save_and_refresh(self):
        vm, ok = _lua_with_options()
        self.assertTrue(ok)
        vm.execute("""
            saves,refreshes=0,0;managers.hud={}
            local save=kyohud.Save;function kyohud.Save() saves=saves+1;save() end
            kyohud.hud.runtime={refresh_settings=function(_,h) assert(h==managers.hud);refreshes=refreshes+1 end}
            function choose(name,v) MenuCallbackHandler[name](nil,{value=function() return v end}) end
        """)
        labels = [data('loc/'+lang+'.json') for lang in ('english','french')]
        fallback = (ROOT / 'lua/ky_localization.lua').read_text(encoding='utf-8-sig')
        menu = data('menu/menu.json')['items']
        for key, default in OPTIONS.items():
            with self.subTest(key=key):
                entries = [item for item in menu if item.get('value') == key]
                self.assertEqual(len(entries), 1)
                item = entries[0]
                self.assertEqual(item['default_value'], default)
                self.assertEqual(item['id'], 'ky_'+key)
                self.assertEqual(item['type'], 'toggle' if default is True else 'slider')
                for field in ('title','description'):
                    name = item[field]
                    self.assertTrue(all(loc[name].strip() for loc in labels))
                    self.assertIn(name+' = '+json.dumps(labels[0][name],ensure_ascii=False), fallback)
                for val in (('off','on') if default is True else (item['min']-1,item['max']+1)):
                    g = vm.globals(); n = g.saves
                    g.choose(item['callback'],val)
                    self.assertEqual((g.saves,g.refreshes), (n+1,n+1))
                    expected = val == 'on' if default is True else min(item['max'],max(item['min'],val))
                    self.assertEqual(g.kyohud.settings[key], expected)
                    g.kyohud.settings[key] = None
                    g.kyohud.Load()
                    self.assertEqual(g.kyohud.settings[key], expected)
