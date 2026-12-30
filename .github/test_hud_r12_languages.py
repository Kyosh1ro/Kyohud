"""Exercise the language setting both before menu creation and on the next load."""
import json
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime

from test_hud_r12_overlay_options import populated_menu

ROOT = Path(__file__).resolve().parents[1]
# Save positions, not alphabetical order: 1=auto, 2=English, 3=French.
LANGUAGES = ('english', 'french', 'german', 'italian', 'spanish', 'dutch', 'russian',
             'japanese', 'schinese', 'latam', 'korean', 'polish', 'portuguese')
BLT = ('en', 'fr', 'de', 'it', 'es', 'nl', 'ru', 'ja', 'chs', 'es-419', 'ko', 'pl', 'pt-br')


def unique(pairs):
    result = dict(pairs)
    assert len(result) == len(pairs), 'duplicate localization id'
    return result


def catalog(name):
    return json.loads((ROOT / 'loc' / (name + '.json')).read_bytes(), object_pairs_hook=unique)


def localized(game='english', blt='en', choice=None, *, source='kyohud_settings.json', missing=()):
    vm = LuaRuntime(unpack_returned_tuples=True)
    g = vm.globals()
    context = 'lib/managers/localizationmanager'
    hooks = json.loads((ROOT / 'mod.txt').read_bytes())['hooks']
    paths = [h['script_path'] for h in hooks if h['hook_id'] == context]
    assert paths == ['lua/ky_localization.lua']
    g.RequiredScript, g.ModPath, g.SavePath = context, 'mods/KyoHUD/', 'fixture/'
    g.game, g.blt = game, blt
    g.source = 'fixture/' + source
    g.save = json.dumps({'language': choice}) if choice is not None else None
    g.decode = lambda raw: vm.table_from(json.loads(raw))
    g.available = vm.table_from({'mods/KyoHUD/loc/' + f + '.json': vm.table_from(catalog(f))
                                 for f in LANGUAGES if f not in missing and (ROOT / 'loc' / (f + '.json')).exists()})
    vm.execute('''
        Hooks={}; BLT={Localization={_current=blt}}; json={decode=decode}
        function Hooks:Add(event,id,fn)
            assert(event=='LocalizationManagerPostInit' and id=='KH_Localization'); self.callback=fn
        end
        Idstring=setmetatable({}, {__call=function(_,name) return {key=function() return 'key:'..name end} end})
        if game then SystemInfo={language=function() return Idstring(game) end} end
        io.open=function(p)
            if p==source and save then return {read=function() return save end,close=function() end} end
        end
        io.file_is_readable=function(p) return available[p]~=nil end
        function log() end
        loc={loaded={},words={}}
        function loc:add_localized_strings(t) for k,v in pairs(t) do self.words[k]=v end end
        function loc:load_localization_file(p)
            table.insert(self.loaded,p:match('/([^/]+).json$')); self:add_localized_strings(assert(available[p]))
        end
    ''')
    vm.execute((ROOT / paths[0]).read_text('utf-8-sig'))
    vm.execute("ModPath='mods/other/'; Hooks.callback(loc)")
    return list(g.loc.loaded.values()), dict(g.loc.words.items())


class Languages(unittest.TestCase):
    def test_known_enemy_civilian_and_unknown_unit_names_on_the_killfeed(self):
        from test_killfeed_motion import play
        vm = play()
        vm.globals().words = vm.table_from(catalog('french'))
        vm.globals().RequiredScript = 'lib/units/civilians/civiliandamage'
        vm.execute((ROOT/'lua/ky_killfeed.lua').read_text('utf-8-sig'))
        vm.execute("""
            managers.localization={text=function(_,id) return words[id] or id end}
            assert(kh:GetKillDisplayName('security',false)=='Garde')
            assert(kh:GetKillDisplayName('civilian_female',true)=='Civil')
            assert(kh:GetKillDisplayName(nil,false)=='Ennemi')
            assert(kh:GetKillDisplayName('modded_unit',false)=='Modded unit')
            kh:add_kill(kh:GetKillDisplayName('security',false),25,true,nil,nil,nil,{stealth=true},'player')
            step(.05);assert(find_label('FURTIF Garde'))
            managers.localization={text=function(_,id) return id end}
            assert(kh:GetKillDisplayName('security',false)=='Guard')
            managers.localization=nil
            assert(kh:GetKillDisplayName('swat_heavy',false)=='Heavy SWAT')
        """)

    def test_colored_rescuer_and_timer_reach_the_owned_bar_in_each_language(self):
        from test_hud_r12_rescue import rescue
        for name in LANGUAGES:
            with self.subTest(name=name):
                words = catalog(name)
                vm = rescue(name)
                vm.globals().expected = words['ky_hud_rescuer'] % 'Zoé%'
                vm.globals().start = words['ky_hud_rescuer'].index('%s') + 1
                vm.execute("""
                    d:pause_downed_timer(6,2);tick(.5)
                    local c=assert(caption())
                    assert(showing() and c:visible() and c:text()==expected and circles==0)
                    assert(c._ranges[start]==tweak_data.chat_colors[2] and c._ranges[start+3]==c._ranges[start])
                    assert(c._ranges[start-1]~=c._ranges[start] and c._ranges[start+4]~=c._ranges[start])
                    assert(bar():child('seconds'):text()=='5'..words.ky_interaction_decimal..'5 s')
                    d:unpause_downed_timer(2);assert(not showing() and not caption())
                """)

    def test_existing_indices_and_new_choices_survive_the_real_menu_and_save(self):
        vm = populated_menu()
        for number in range(1, len(LANGUAGES) + 2):
            with self.subTest(number=number):
                vm.globals().choose('ky_language', str(number))
                vm.execute('kyohud.settings.language=0;kyohud.Load();populate()')
                self.assertEqual(vm.eval('controls.ky_language:value()'), number)
        for value in (0, 15, 2.5, 'bad', False):
            vm.globals().invalid = json.dumps({'language': value, 'enable_buffs': False})
            vm.execute('_ky_mem_files[kyohud._settings_path]=invalid;kyohud.Load()')
            self.assertEqual(vm.eval('kyohud.settings.language'), 1)
            self.assertFalse(vm.eval('kyohud.settings.enable_buffs'))
            self.assertEqual(localized('french', choice=value)[0], ['english', 'french'])

    def test_selector_catalogs_formats_and_fallbacks(self):
        menu = json.loads((ROOT / 'menu/menu.json').read_bytes())
        item, = (i for i in menu['items'] if i.get('id') == 'ky_language')
        self.assertEqual(item['default_value'], 1)
        self.assertEqual(item['items'], ['ky_opt_language_' + f for f in ('auto',) + LANGUAGES])
        self.assertEqual(item['item_values'], list(range(1, len(LANGUAGES) + 2)))
        english = catalog('english')
        self.assertEqual(localized(missing=LANGUAGES), ([], english))
        for name in LANGUAGES:
            with self.subTest(name=name):
                entries = catalog(name)
                self.assertEqual(english.keys(), entries.keys())
                for key, text in entries.items():
                    self.assertTrue(isinstance(text, str) and text.strip() and '\ufffd' not in text, key)
                    self.assertEqual(re.findall(r'%[a-zA-Z%]', text), re.findall(r'%[a-zA-Z%]', english[key]), key)
                for key in item['items'][1:]:
                    self.assertEqual(entries[key], english[key])
                self.assertIn(entries['ky_interaction_decimal'], ('.', ','))
                for group in ('ky_hud_pager_banner_', 'ky_hud_throw_kill_', 'ky_hud_stealth_throw_'):
                    self.assertEqual(len({entries[group+str(i)] for i in range(1, 4)}), 3)
                if name != 'english':
                    for key in ('ky_menu_desc', 'ky_opt_language', 'ky_hud_rescuer', 'ky_hud_assault_active_title',
                                'ky_hud_pager_banner_3', 'ky_opt_buff_sixth_sense_desc'):
                        self.assertNotEqual(entries[key], english[key], key)

    def test_automatic_game_and_blt_codes_explicit_overrides_and_fallback(self):
        for number, (name, code) in enumerate(zip(LANGUAGES, BLT), 2):
            with self.subTest(name=name):
                paths = ['english'] if name == 'english' else ['english', name]
                self.assertEqual(localized(name)[0], paths)
                self.assertEqual(localized(None, code)[0], paths)
                self.assertEqual(localized('english', code)[0], paths)
                self.assertEqual(localized('dutch', 'ja', number), (paths, catalog(name)))
        for alias, name in (('latem', 'latam'), ('brazilian', 'portuguese')):
            self.assertEqual(localized(alias)[0], ['english', name])
        for source in ('kyosh1ro_hud_settings.json', 'kyohud_settings.json.bak'):
            self.assertEqual(localized('english', 'en', 4, source=source)[0], ['english', 'german'])
        self.assertEqual(localized('german', 'de', 3, missing=('french',)), (['english'], catalog('english')))
        self.assertEqual(localized('unknown', '../german')[0], ['english'])
        self.assertEqual(localized('french', 'de')[0], ['english', 'french'])
