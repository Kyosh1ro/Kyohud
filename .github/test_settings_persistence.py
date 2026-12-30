"""Persistence regression tests against the real ky_options.lua chunk.

Run: uv run --with lupa python -B -m unittest discover -s .github -p test_settings_persistence.py -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from lupa.luajit21 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]
OPTIONS_CHUNK = (ROOT / "lua" / "ky_options.lua").read_text(encoding="utf-8-sig")

sys.path.insert(0, str(ROOT / ".github"))
from test_hud_runtime import acceptance_env as runtime_acceptance_env


class SettingsPersistenceTests(unittest.TestCase):
    def load_options(self, save_dir, rename_failures=None, load_rename_failures=None):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.globals().ModPath = ROOT.as_posix() + "/"
        lua.globals().SavePath = Path(save_dir).as_posix() + "/"
        lua.execute(
            r'''
            kyohud = nil
            Kyosh1roHUD = nil
            MenuCallbackHandler = {}
            Hooks = {callbacks = {}}
            function Hooks:Add(event, id, callback) self.callbacks[id] = callback end
            MenuHelper = {}
            BLT = nil
            function log(...) end
            function dofile(...) return true end
            json = {}
            function json.encode(data)
                return "language=" .. tostring(data.language)
            end
            function json.decode(raw)
                local language = tonumber(string.match(raw, "language=(%d+)"))
                if not language then error("invalid settings") end
                return {language = language}
            end
            '''
        )
        if load_rename_failures:
            lua.globals().rename_failures = lua.table_from(load_rename_failures)
            lua.execute(
                r'''
                original_rename = os.rename
                rename_call = 0
                os.rename = function(source, destination)
                    rename_call = rename_call + 1
                    if rename_failures[rename_call] then return nil, "controlled failure" end
                    return original_rename(source, destination)
                end
                '''
            )
        lua.execute(OPTIONS_CHUNK)
        if rename_failures:
            lua.globals().rename_failures = lua.table_from(rename_failures)
            lua.execute(
                r'''
                original_rename = os.rename
                rename_call = 0
                os.rename = function(source, destination)
                    rename_call = rename_call + 1
                    if rename_failures[rename_call] then return nil, "controlled failure" end
                    return original_rename(source, destination)
                end
                '''
            )
        return lua

    def test_combat_style_migration_and_menu_selection(self):
        with tempfile.TemporaryDirectory() as save_dir:
            lua = self.load_options(save_dir)
            self.assertEqual(lua.eval("kyohud.settings.combat_style"), 2)
            path = Path(save_dir) / "kyohud_settings.json"
            path.write_text("language=2", encoding="utf-8")
            lua = self.load_options(save_dir)
            self.assertEqual(lua.eval("kyohud.settings.combat_style"), 1)
            lua.execute(r"""
                function json.encode(data) return tostring(data.combat_style) end
                function json.decode(raw) return {combat_style=tonumber(raw)} end
                function choose(value)
                    MenuCallbackHandler:KY_SetCombatStyle({value=function() return value end})
                end
            """)
            for choice in (2, 1):
                lua.execute(f"choose('{choice}')")
                self.assertEqual(path.read_text(encoding="utf-8"), str(choice))
                lua.execute("kyohud.settings.combat_style=nil; kyohud.Load()")
                self.assertEqual(lua.eval("kyohud.settings.combat_style"), choice)
            path.write_text("99", encoding="utf-8")
            lua.execute("kyohud.Load()")
            self.assertEqual(lua.eval("kyohud.settings.combat_style"), 2)
            lua.execute("choose('1'); kyohud.ResetDefaults()")
            self.assertEqual(lua.eval("kyohud.settings.combat_style"), 2)

    def test_killfeed_mode_migrates_independently_of_style_and_visibility(self):
        from test_hud_r12_overlay_options import populated_menu

        vm = populated_menu()
        self.assertEqual(vm.eval('kyohud.settings.killfeed_mode'), 2)
        vm.execute(r'''
            local kh=kyohud
            local path=kh._settings_path
            local old='{"enable_killfeed":false,"killfeed_size":5,"combat_style":2}'
            for _,source in ipairs({path,path..'.bak',kh._legacy_settings_path}) do
                _ky_mem_files[path]=nil
                _ky_mem_files[source]=old
                kh.Load()
                assert(kh.settings.killfeed_mode==1 and kh.settings.combat_style==2,source)
                assert(kh.settings.enable_killfeed==false and kh.settings.killfeed_size==5)
                if source==kh._legacy_settings_path then
                    assert(json.decode(_ky_mem_files[path]).killfeed_mode==1)
                else
                    assert(_ky_mem_files[path]==old,'rewrote healthy settings')
                end
            end
            for _,bad in ipairs({'0','3','1.5','false','"1"'}) do
                _ky_mem_files[path]='{"killfeed_mode":'..bad..'}'
                kh.Load()
                assert(kh.settings.killfeed_mode==2 and kh.settings.combat_style==1,bad)
            end
        ''')

    def test_killfeed_mode_menu_preserves_card_count_and_refreshes_in_place(self):
        from test_hud_r12_overlay_options import populated_menu

        vm = populated_menu()
        vm.execute(r'''
            local kh=kyohud
            local choice=assert(controls.ky_killfeed_mode,'missing mode selector')
            local size=assert(controls.ky_killfeed_size)
            assert(choice:enabled() and choice:value()==2 and not size:enabled())
            choose('ky_combat_style',1)
            choose('ky_killfeed_mode','1');assert(size:enabled())
            choose('ky_killfeed_size',5)
            choose('ky_enable_killfeed','off')
            assert(not size:enabled() and not choice:enabled())
            kh.Load();assert(kh.settings.killfeed_mode==1 and not kh.settings.enable_killfeed)
            choose('ky_enable_killfeed','on');assert(choice:enabled() and size:enabled())
            choose('ky_killfeed_mode',2);assert(not size:enabled() and size:value()==5)
            kh.settings.killfeed_mode=nil;kh.Load()
            assert(kh.settings.killfeed_mode==2 and kh.settings.combat_style==1)
            choose('ky_killfeed_mode',1);assert(size:enabled() and size:value()==5)
            choose('ky_reset_defaults')
            assert(choice==controls.ky_killfeed_mode and choice:value()==2)
            assert(not size:enabled() and size:value()==3 and kh.settings.killfeed_mode==2)
        ''')
        items = json.loads((ROOT / 'menu/menu.json').read_text('utf-8-sig'))['items']
        mode, = [item for item in items if item.get('value') == 'killfeed_mode']
        self.assertEqual(mode['type'], 'multiple_choice')
        self.assertEqual(mode['item_values'], [1, 2])
        self.assertEqual(mode['items'], ['ky_opt_killfeed_mode_classic', 'ky_opt_killfeed_mode_dynamic'])
        self.assertEqual(mode['default_value'], vm.eval('kyohud._defaults.killfeed_mode'))
        self.assertIs(mode['localized_items'], True)
        for path in (ROOT / 'loc').glob('*.json'):
            entries = json.loads(path.read_text('utf-8-sig'))
            for key in [mode['title'], mode['description'], *mode['items']]:
                self.assertTrue(entries[key].strip(), (path, key))

    def test_global_buff_options_do_not_require_the_local_catalog(self):
        with tempfile.TemporaryDirectory() as save_dir:
            lua = LuaRuntime(unpack_returned_tuples=True)
            lua.globals().ModPath = ROOT.as_posix() + "/"
            lua.globals().SavePath = Path(save_dir).as_posix() + "/"
            lua.execute(
                r'''
                kyohud = nil
                Kyosh1roHUD = nil
                MenuCallbackHandler = {}
                Hooks = {callbacks = {}}
                function Hooks:Add(event, id, callback) self.callbacks[id] = callback end
                MenuHelper = {}
                BLT = nil
                function log(...) end
                function dofile(...) error("local buff catalog must not be loaded") end
                json = {
                    encode = function() return "{}" end,
                    decode = function() return {} end,
                }
                '''
            )

            lua.execute(OPTIONS_CHUNK)

            for key in (
                "enable_buffs",
                "buff_position_x",
                "buff_position_y",
                "opacity",
                "icon_size",
            ):
                self.assertIsNotNone(lua.eval(f"kyohud._defaults.{key}"), key)
            self.assertIsNone(lua.eval("kyohud._default_categories"))
            self.assertIsNone(lua.eval("kyohud.settings.buff_categories"))
            self.assertIsNone(lua.eval("kyohud.settings.buff_toggles"))

            menu = json.loads((ROOT / "menu" / "menu.json").read_text(encoding="utf-8-sig"))
            values = {item.get("value") for item in menu["items"] if item.get("value")}
            self.assertTrue(
                {"enable_buffs", "buff_position_x", "buff_position_y", "opacity", "icon_size"}
                <= values
            )
            # New contract: the main menu must expose a Configure Buffs button
            # that opens the kyohud_buffs_menu submenu.
            self.assertTrue(
                any(
                    item.get("id") == "ky_configure_buffs"
                    and item.get("type") == "button"
                    and item.get("next_menu") == "kyohud_buffs_menu"
                    for item in menu["items"]
                )
            )

    def test_buff_preview_controls_are_not_exposed_in_options(self):
        menu = json.loads((ROOT / "menu" / "menu.json").read_text(encoding="utf-8-sig"))
        menu_ids = {item.get("id") for item in menu["items"]}
        callbacks = {item.get("callback") for item in menu["items"]}

        self.assertNotIn("ky_debug_sim", menu_ids)
        self.assertNotIn("ky_debug_clear", menu_ids)
        self.assertNotIn("KY_DebugSimulate", callbacks)
        self.assertNotIn("KY_DebugClear", callbacks)
        self.assertNotIn("MenuCallbackHandler.KY_DebugSimulate", OPTIONS_CHUNK)
        self.assertNotIn("MenuCallbackHandler.KY_DebugClear", OPTIONS_CHUNK)

        fallback_source = (ROOT / "lua" / "ky_localization.lua").read_text(
            encoding="utf-8-sig"
        )
        for key in (
            "ky_opt_debug_sim",
            "ky_opt_debug_sim_desc",
            "ky_opt_debug_clear",
            "ky_opt_debug_clear_desc",
        ):
            self.assertNotIn(key, fallback_source)
            for locale_name in ("english.json", "french.json"):
                locale = json.loads(
                    (ROOT / "loc" / locale_name).read_text(encoding="utf-8-sig")
                )
                self.assertNotIn(key, locale)

    def test_legacy_buff_filters_are_removed_without_losing_false_settings(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text("legacy", encoding="utf-8")
            lua = LuaRuntime(unpack_returned_tuples=True)
            lua.globals().ModPath = ROOT.as_posix() + "/"
            lua.globals().SavePath = Path(save_dir).as_posix() + "/"
            lua.execute(
                r'''
                kyohud = nil
                Kyosh1roHUD = nil
                MenuCallbackHandler = {}
                Hooks = {callbacks = {}}
                function Hooks:Add(event, id, callback) self.callbacks[id] = callback end
                MenuHelper = {}
                BLT = nil
                function log(...) end
                json = {}
                function json.decode()
                    return {
                        enable_buffs = false,
                        enable_killfeed = false,
                        show_total_score = false,
                        show_best_streak = false,
                        killfeed_size = 5,
                        score_position_x = 42,
                        score_position_y = 73,
                        buff_categories = {mastermind = false},
                        buff_toggles = {inspire = false},
                    }
                end
                function json.encode(data)
                    assert(data.enable_buffs == false)
                    assert(data.enable_killfeed == false)
                    assert(data.show_total_score == false)
                    assert(data.show_best_streak == false)
                    assert(data.killfeed_size == 5)
                    assert(data.score_position_x == 42 and data.score_position_y == 73)
                    assert(data.buff_categories == nil and data.buff_toggles == nil)
                    return "migrated"
                end
                '''
            )

            lua.execute(OPTIONS_CHUNK)

            self.assertFalse(lua.eval("kyohud.settings.enable_buffs"))
            self.assertFalse(lua.eval("kyohud.settings.enable_killfeed"))
            self.assertFalse(lua.eval("kyohud.settings.show_total_score"))
            self.assertFalse(lua.eval("kyohud.settings.show_best_streak"))
            self.assertEqual(5, lua.eval("kyohud.settings.killfeed_size"))
            self.assertEqual(42, lua.eval("kyohud.settings.score_position_x"))
            self.assertEqual(73, lua.eval("kyohud.settings.score_position_y"))
            self.assertEqual("migrated", settings_path.read_text(encoding="utf-8"))

    def test_buff_toggle_is_always_available_and_positions_follow_it(self):
        """Buff toggles and position sliders follow enable_buffs state.

        Note: With the new configure-buffs feature, 7 menus are built (1 main + 1 buffs + 5 categories),
        so populate_json_menu is called 7 times, creating 28 items total (4 items per menu × 7 menus).
        """
        with tempfile.TemporaryDirectory() as save_dir:
            lua = LuaRuntime(unpack_returned_tuples=True)
            lua.globals().ModPath = ROOT.as_posix() + "/"
            lua.globals().SavePath = Path(save_dir).as_posix() + "/"
            lua.execute(
                r'''
                kyohud = nil
                Kyosh1roHUD = nil
                MenuCallbackHandler = {}
                Hooks = {callbacks = {}}
                function Hooks:Add(event, id, callback) self.callbacks[id] = callback end
                captured_items = {}
                created_menu_items = {}
                MenuHelper = {}
                function MenuHelper:AddToggle(params)
                    captured_items[#captured_items + 1] = params
                    local item = {enabled = params.disabled ~= true}
                    function item:set_enabled(enabled) self.enabled = enabled end
                    created_menu_items[#created_menu_items + 1] = item
                    return item
                end
                function MenuHelper:AddSlider(params)
                    captured_items[#captured_items + 1] = params
                    local item = {enabled = params.disabled ~= true}
                    function item:set_enabled(enabled) self.enabled = enabled end
                    created_menu_items[#created_menu_items + 1] = item
                    return item
                end
                BLT = nil
                managers = {}
                HUDList = nil
                HUDListManager = nil
                function log(...) end
                json = {
                    encode = function() return "{}" end,
                    decode = function()
                        return {
                            menu_id = "kyohud_options",
                            items = {
                                {
                                    type = "toggle",
                                    id = "ky_enable_buffs",
                                    description = "ky_opt_enable_buffs_desc",
                                    value = "enable_buffs",
                                    default_value = true,
                                },
                                {
                                    type = "slider", id = "ky_buff_position_x",
                                    description = "x",
                                    enabled_by = "enable_buffs",
                                    value = "buff_position_x", default_value = 50,
                                },
                                {
                                    type = "slider", id = "ky_buff_position_y",
                                    description = "y",
                                    enabled_by = "enable_buffs",
                                    value = "buff_position_y", default_value = 83,
                                },
                                {
                                    type = "slider", id = "ky_opacity",
                                    description = "opacity", value = "opacity",
                                    default_value = 0.9,
                                },
                            },
                        }
                    end,
                }
                '''
            )

            lua.execute(OPTIONS_CHUNK)
            lua.execute("Hooks.callbacks.KY_PopulateMenu()")
            # With 7 menus built, each containing 4 items, we have 28 items total
            self.assertEqual(28, lua.eval("#captured_items"))

            # First menu's items (indices 1-4)
            self.assertEqual(
                "ky_opt_enable_buffs_desc",
                lua.eval("captured_items[1].desc"),
            )
            self.assertFalse(lua.eval("captured_items[1].disabled == true"))
            self.assertFalse(lua.eval("captured_items[2].disabled == true"))
            self.assertFalse(lua.eval("captured_items[3].disabled == true"))
            self.assertFalse(lua.eval("captured_items[4].disabled == true"))

            # Second call with enable_buffs = false
            lua.execute('''
                kyohud.settings.enable_buffs = false
                Hooks.callbacks.KY_PopulateMenu()
            ''')
            # Now 56 items total (28 + 28 new ones)
            self.assertEqual(56, lua.eval("#captured_items"))

            # Check items 29-32 (second batch, first menu)
            self.assertEqual(
                "ky_opt_enable_buffs_desc",
                lua.eval("captured_items[29].desc"),
            )
            # enable_buffs toggle itself should NOT be disabled
            self.assertFalse(lua.eval("captured_items[29].disabled == true"))
            # Items with enabled_by = "enable_buffs" should be disabled
            self.assertTrue(lua.eval("captured_items[30].disabled"))
            self.assertTrue(lua.eval("captured_items[31].disabled"))

            # Test callback to re-enable
            lua.execute('''
                MenuCallbackHandler.KY_ToggleBuffs(nil, {
                    value = function() return "on" end,
                })
            ''')
            # created_menu_items[30] and [31] should now be enabled
            self.assertTrue(lua.eval("created_menu_items[30].enabled"))
            self.assertTrue(lua.eval("created_menu_items[31].enabled"))

            # Disable again
            lua.execute('''
                MenuCallbackHandler.KY_ToggleBuffs(nil, {
                    value = function() return "off" end,
                })
            ''')
            self.assertFalse(lua.eval("created_menu_items[30].enabled"))
            self.assertFalse(lua.eval("created_menu_items[31].enabled"))

    def test_catalog_derived_menus_callbacks_and_localizations_are_removed(self):
        """Verify old catalog-derived elements are removed, but new configure-buffs feature exists."""
        source = OPTIONS_CHUNK
        localization_source = (ROOT / "lua" / "ky_localization.lua").read_text(
            encoding="utf-8-sig"
        )

        # Old catalog-derived elements should NOT exist
        removed_map = "BUFF" + "_MAP"
        self.assertNotIn("KH." + removed_map, source)
        self.assertNotIn("KY_ToggleCat_", source)
        self.assertNotIn("kyohud." + removed_map, localization_source)

        # Old localization keys for categories should NOT exist
        for locale_name in ("english.json", "french.json"):
            locale = json.loads((ROOT / "loc" / locale_name).read_text(encoding="utf-8-sig"))
            self.assertFalse(any(key.startswith("ky_opt_cat_") for key in locale))
            self.assertNotIn("ky_opt_enable_buffs_unavailable_desc", locale)

        # New configure-buffs feature SHOULD exist
        self.assertIn("KY_ToggleBuff_", source)  # New per-buff callbacks
        self.assertTrue((ROOT / "menu" / "buffs.json").exists())  # New buffs submenu

        # New localization keys for individual buff toggles SHOULD exist
        allowed_buff_option_keys = {
            "ky_opt_buff_position_x",
            "ky_opt_buff_position_x_desc",
            "ky_opt_buff_position_y",
            "ky_opt_buff_position_y_desc",
        }
        # Check that individual buff toggle keys exist (not exhaustive, just sample)
        sample_individual_buff_keys = {
            "ky_opt_buff_forced_friendship",
            "ky_opt_buff_forced_friendship_desc",
            "ky_opt_buff_damage_increase",
            "ky_opt_buff_damage_increase_desc",
        }
        for locale_name in ("english.json", "french.json"):
            locale = json.loads((ROOT / "loc" / locale_name).read_text(encoding="utf-8-sig"))
            # Position keys should still exist
            self.assertTrue(
                allowed_buff_option_keys <= set(locale.keys()),
                f"Missing position keys in {locale_name}"
            )
            # Individual buff toggle keys should exist
            self.assertTrue(
                sample_individual_buff_keys <= set(locale.keys()),
                f"Missing individual buff toggle keys in {locale_name}"
            )

    def test_normal_save_replaces_destination_directly(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text("language=2", encoding="utf-8")
            lua = self.load_options(save_dir)

            lua.execute("kyohud.settings.language = 3")

            self.assertTrue(lua.eval("kyohud.Save()"))
            self.assertEqual("language=3", settings_path.read_text(encoding="utf-8"))
            self.assertFalse(Path(str(settings_path) + ".tmp").exists())
            self.assertFalse(Path(str(settings_path) + ".bak").exists())

    def test_encode_failure_preserves_existing_settings(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text("language=2", encoding="utf-8")
            lua = self.load_options(save_dir)
            lua.execute('json.encode = function() error("controlled encode failure") end')

            self.assertFalse(lua.eval("kyohud.Save()"))
            self.assertEqual("language=2", settings_path.read_text(encoding="utf-8"))

    def test_write_failure_preserves_existing_settings(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text("language=2", encoding="utf-8")
            lua = self.load_options(save_dir)
            lua.execute(
                r'''
                original_open = io.open
                io.open = function(path, mode)
                    if path == kyohud._settings_path .. ".tmp" and mode == "w" then
                        return {write = function() return nil end, close = function() return true end}
                    end
                    return original_open(path, mode)
                end
                '''
            )

            self.assertFalse(lua.eval("kyohud.Save()"))
            self.assertEqual("language=2", settings_path.read_text(encoding="utf-8"))

    def test_close_failure_preserves_existing_settings(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text("language=2", encoding="utf-8")
            lua = self.load_options(save_dir)
            lua.execute(
                r'''
                original_open = io.open
                io.open = function(path, mode)
                    if path == kyohud._settings_path .. ".tmp" and mode == "w" then
                        return {write = function() return true end, close = function() return nil end}
                    end
                    return original_open(path, mode)
                end
                '''
            )

            self.assertFalse(lua.eval("kyohud.Save()"))
            self.assertEqual("language=2", settings_path.read_text(encoding="utf-8"))

    def test_windows_backup_replacement_cleans_stale_backup(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            backup_path = Path(str(settings_path) + ".bak")
            settings_path.write_text("language=2", encoding="utf-8")
            backup_path.write_text("language=1", encoding="utf-8")
            lua = self.load_options(save_dir, {1: True})
            lua.execute("kyohud.settings.language = 3")

            self.assertTrue(lua.eval("kyohud.Save()"))
            self.assertEqual("language=3", settings_path.read_text(encoding="utf-8"))
            self.assertFalse(backup_path.exists())

    def test_failed_replacement_restores_backup_immediately(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text("language=2", encoding="utf-8")
            lua = self.load_options(save_dir, {1: True, 3: True})
            lua.execute("kyohud.settings.language = 3")

            self.assertFalse(lua.eval("kyohud.Save()"))
            self.assertEqual("language=2", settings_path.read_text(encoding="utf-8"))
            self.assertFalse(Path(str(settings_path) + ".tmp").exists())
            self.assertFalse(Path(str(settings_path) + ".bak").exists())

    def test_next_load_recovers_backup_after_restore_rename_failure(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            backup_path = Path(str(settings_path) + ".bak")
            settings_path.write_text("language=2", encoding="utf-8")

            lua = self.load_options(save_dir, {1: True, 3: True, 4: True})
            lua.execute("kyohud.settings.language = 3")
            self.assertFalse(lua.eval("kyohud.Save()"))
            self.assertFalse(settings_path.exists())
            self.assertTrue(backup_path.exists())
            self.assertEqual("language=2", backup_path.read_text(encoding="utf-8"))

            reloaded = self.load_options(save_dir)
            self.assertEqual(2, reloaded.eval("kyohud.settings.language"))

    def test_next_load_reads_backup_when_recovery_rename_still_fails(self):
        with tempfile.TemporaryDirectory() as save_dir:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            backup_path = Path(str(settings_path) + ".bak")
            backup_path.write_text("language=2", encoding="utf-8")

            reloaded = self.load_options(save_dir, load_rename_failures={1: True})

            self.assertEqual(2, reloaded.eval("kyohud.settings.language"))
            self.assertFalse(settings_path.exists())
            self.assertTrue(backup_path.exists())


class FoundationSettingsTests(unittest.TestCase):
    def _load_with_decoded(self, decoded_table):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        save_dir = self._tmpdir.name
        settings_path = Path(save_dir) / "kyohud_settings.json"
        settings_path.write_text("dummy", encoding="utf-8")
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.globals().ModPath = ROOT.as_posix() + "/"
        lua.globals().SavePath = Path(save_dir).as_posix() + "/"
        lua.execute(r'''
            kyohud = nil
            Kyosh1roHUD = nil
            MenuCallbackHandler = {}
            Hooks = {callbacks = {}}
            function Hooks:Add(event, id, callback) self.callbacks[id] = callback end
            MenuHelper = {}
            BLT = nil
            function log(...) end
            json = {}
            function json.encode(data) return "{}" end
        ''')
        lua.globals()._decoded = lua.table_from(decoded_table)
        lua.execute(r'''
            function json.decode(raw) return _decoded end
        ''')
        lua.execute(OPTIONS_CHUNK)
        return lua

    def test_old_file_no_foundation_defaults_false(self):
        lua = self._load_with_decoded({"language": 1})
        val = lua.eval("kyohud.settings.enable_hud_foundation")
        self.assertFalse(bool(val),
            "old save file without enable_hud_foundation must default to false")

    def test_old_file_no_hud_scale_defaults_1(self):
        lua = self._load_with_decoded({"language": 1})
        val = lua.eval("kyohud.settings.hud_scale")
        self.assertAlmostEqual(float(val), 1.0, places=2,
            msg="old save file without hud_scale must default to 1")

    def test_malformed_hud_scale_normalized(self):
        lua = self._load_with_decoded({"hud_scale": 5.0})
        val = lua.eval("kyohud.settings.hud_scale")
        self.assertLessEqual(float(val), 1.10,
            "hud_scale > 1.10 must be clamped to 1.10")

    def test_negative_hud_scale_normalized(self):
        lua = self._load_with_decoded({"hud_scale": -1})
        val = lua.eval("kyohud.settings.hud_scale")
        self.assertGreaterEqual(float(val), 0.85,
            "negative hud_scale must be clamped to 0.85")


class FoundationCallbackTests(unittest.TestCase):
    def _load_with_runtime(self, initial_settings=None):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        save_dir = self._tmpdir.name
        lua = runtime_acceptance_env()
        lua.globals().ModPath = ROOT.as_posix() + "/"
        lua.globals().SavePath = Path(save_dir).as_posix() + "/"
        lua.execute(r'''
            MenuCallbackHandler = MenuCallbackHandler or {}
            MenuHelper = MenuHelper or {}
            function MenuHelper:AddToggle(p) end
            function MenuHelper:AddSlider(p) end
            function MenuHelper:AddMultipleChoice(p) end
            function MenuHelper:AddButton(p) end
            function MenuHelper:AddDivider(p) end
            function MenuHelper:NewMenu(id) end
            function MenuHelper:BuildMenu(id, opts) return {} end
            function MenuHelper:AddMenuItem(a,b,c,d) end
            BLT = nil
            function Hooks:Add(event, id, callback) end
            function dofile(...) return true end
        ''')
        import json as py_json
        def py_json_encode(lua_table):
            d = {}
            for k, v in lua_table.items():
                d[str(k)] = v
            return py_json.dumps(d)
        def py_json_decode(raw_str):
            d = py_json.loads(str(raw_str))
            return lua.table_from(d)
        lua.globals()._py_encode = py_json_encode
        lua.globals()._py_decode = py_json_decode
        lua.execute(r'''
            json = {
                encode = function(data) return _py_encode(data) end,
                decode = function(raw) return _py_decode(raw) end,
            }
        ''')
        lua.execute('kyohud.settings = {}')
        if initial_settings:
            settings_path = Path(save_dir) / "kyohud_settings.json"
            settings_path.write_text(py_json.dumps(initial_settings), encoding="utf-8")
        lua.execute(OPTIONS_CHUNK)
        return lua

    def test_foundation_toggle_on_creates_root(self):
        lua = self._load_with_runtime()
        lua.execute('''
            local cb = MenuCallbackHandler.KY_ToggleHudFoundation
            assert(type(cb) == "function", "KY_ToggleHudFoundation must exist")
            kyohud.RefreshHUD = function() error("RefreshHUD must not be called by foundation toggle") end
            cb(nil, {value = function() return "on" end})
            local rt = kyohud.hud.runtime
            _root = rt._root_panel
            _alive = _root ~= nil
            _mounted = rt._mounted
        ''')
        g = lua.globals()
        self.assertTrue(bool(g._alive), "toggle on must create root")
        self.assertTrue(bool(g._mounted), "toggle on must mount runtime")

    def test_hud_scale_propagates_to_runtime_layout(self):
        lua = self._load_with_runtime({"enable_hud_foundation": True, "hud_scale": 1.0})
        lua.execute('''
            local cb_toggle = MenuCallbackHandler.KY_ToggleHudFoundation
            assert(type(cb_toggle) == "function")
            cb_toggle(nil, {value = function() return "on" end})
            local rt = kyohud.hud.runtime
            _root_before = rt._root_panel
            assert(_root_before ~= nil, "toggle on must create root")
            kyohud.RefreshHUD = function() error("RefreshHUD must not be called by scale change") end
            local cb_scale = MenuCallbackHandler.KY_SetHudScale
            assert(type(cb_scale) == "function")
            cb_scale(nil, {value = function() return "1.05" end})
            _scale = rt._layout and rt._layout.scale
            _root_after = rt._root_panel
            _same_root = (_root_before == _root_after)
            local ar = kyohud.hud.layout.anchor_rect(rt._layout, 50, 50, 200, 200)
            _anchor_w = ar.w
        ''')
        g = lua.globals()
        self.assertAlmostEqual(float(g._scale), 1.05, places=2,
            msg="layout scale must be 1.05 after KY_SetHudScale")
        self.assertTrue(bool(g._same_root),
            "root identity must be stable across scale change")
        self.assertAlmostEqual(float(g._anchor_w), 140.0, places=1,
            msg="anchor_rect width must be 140 for ref_w=200 at 1280x720 with scale 1.05")

    def test_foundation_toggle_off_saves_and_reloads_false(self):
        lua = self._load_with_runtime()
        import json as py_json
        save_dir = self._tmpdir.name
        lua.execute('''
            local cb = MenuCallbackHandler.KY_ToggleHudFoundation
            assert(type(cb) == "function")
            cb(nil, {value = function() return "on" end})
        ''')
        self.assertTrue(bool(lua.eval("kyohud.settings.enable_hud_foundation")))
        self.assertTrue(bool(lua.eval("kyohud.Save()")))
        file_on = (Path(save_dir) / "kyohud_settings.json").read_text(encoding="utf-8")
        self.assertTrue(py_json.loads(file_on)["enable_hud_foundation"],
            "file on disk must have enable_hud_foundation=true")
        lua.execute("kyohud.settings.enable_hud_foundation = false")
        lua.execute("kyohud.Load()")
        self.assertTrue(bool(lua.eval("kyohud.settings.enable_hud_foundation")),
            "Load must read true from disk, overriding in-memory false")
        lua.execute('''
            local cb = MenuCallbackHandler.KY_ToggleHudFoundation
            assert(type(cb) == "function")
            cb(nil, {value = function() return "off" end})
        ''')
        self.assertFalse(bool(lua.eval("kyohud.settings.enable_hud_foundation")))
        self.assertTrue(bool(lua.eval("kyohud.Save()")))
        file_off = (Path(save_dir) / "kyohud_settings.json").read_text(encoding="utf-8")
        self.assertFalse(py_json.loads(file_off)["enable_hud_foundation"],
            "file on disk must have enable_hud_foundation=false")
        lua.execute("kyohud.settings.enable_hud_foundation = true")
        lua.execute("kyohud.Load()")
        self.assertFalse(bool(lua.eval("kyohud.settings.enable_hud_foundation")),
            "Load must read false from disk, overriding in-memory true")

    def test_reset_defaults_via_real_callback(self):
        lua = self._load_with_runtime({"enable_hud_foundation": True, "hud_scale": 1.0})
        lua.execute('''
            local cb = MenuCallbackHandler.KY_ToggleHudFoundation
            assert(type(cb) == "function")
            cb(nil, {value = function() return "on" end})
            local rt = kyohud.hud.runtime
            _root_before = rt._root_panel
            assert(alive(_root_before), "root must be alive before reset")
            _parent = rt._parent_panel
            assert(alive(_parent), "parent must be alive before reset")
            local reset_cb = MenuCallbackHandler.KY_ResetDefaults
            assert(type(reset_cb) == "function", "KY_ResetDefaults must exist")
            reset_cb()
            _enable = kyohud.settings.enable_hud_foundation
            _root_after = rt._root_panel
            _old_alive = alive(_root_before)
            _parent_alive = alive(_parent)
        ''')
        g = lua.globals()
        self.assertFalse(bool(g._enable),
            "ResetDefaults must set enable_hud_foundation to false")
        self.assertFalse(bool(g._old_alive),
            "old root must be dead after reset")
        self.assertIsNone(g._root_after,
            "root must be nil after reset")
        self.assertTrue(bool(g._parent_alive),
            "native parent must still be alive after reset")

    def test_reset_defaults_guards_managers(self):
        lua = self._load_with_runtime()
        lua.execute('''
            managers = nil
            _ok = pcall(function() kyohud.ResetDefaults() end)
        ''')
        self.assertTrue(bool(lua.globals()._ok),
            "ResetDefaults must not crash when managers is nil")


if __name__ == "__main__":
    unittest.main()
