"""Standalone SuperBLT mod: load through its manifest, including the actual keybind."""
import json
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime

from kyodebug.report import log_report
from test_kyodebug import TOOL, START
import tempfile


class KyoDebugTests(unittest.TestCase):
    def setUp(self):
        manifest = TOOL / "mod.txt"
        self.assertTrue(manifest.is_file(), "missing KyoDebug mod.txt")
        mod = json.loads(manifest.read_text(encoding="utf-8-sig"))
        self.assertEqual(mod["name"], "KyoDebug")
        self.assertEqual(mod["blt_version"], 2)
        self.assertEqual([h["hook_id"] for h in mod["hooks"]], [
            "lib/managers/menumanager", "lib/managers/hudmanagerpd2"])
        self.event = mod["hooks"][0]
        self.key, = mod["keybinds"]
        self.assertTrue(self.key["run_in_game"] and self.key["run_in_menu"] and self.key["show_in_menu"])
        self.vm = LuaRuntime(unpack_returned_tuples=True)
        self.g = self.vm.globals()
        self.vm.execute('''
            lines = {}
            function log(s) lines[#lines+1] = s end
            saved_log, saved_pcall, saved_xpcall = log, pcall, xpcall
            game_state_machine = {current_state_name = function() return 'menu_main' end}
            managers = {network = {session = function() return nil end}}
        ''')
        self.g.RequiredScript = "unrelated"
        self.load(self.event)
        self.assertIsNone(self.g.KyoDebug)
        self.g.RequiredScript = self.event["hook_id"]
        self.load(self.event)
        self.assertIsNotNone(self.g.KyoDebug)

    def load(self, entry):
        script = TOOL / entry["script_path"]
        self.assertTrue(script.is_file(), str(script))
        self.vm.execute(script.read_text(encoding="utf-8-sig"), name="@mods/KyoDebug/" + entry["script_path"])

    def test_idle_reload_unknown_context_and_markers(self):
        self.vm.execute("first = KyoDebug")
        self.load(self.event)
        self.assertTrue(self.vm.eval("KyoDebug == first and log == saved_log and pcall == saved_pcall and xpcall == saved_xpcall"))
        self.assertEqual(len(self.g.lines), 1)
        self.assertIn("[KyoDebug] READY", self.g.lines[1])
        self.g.RequiredScript = False  # BLTKeybind:Execute sets mod globals, not RequiredScript.
        self.load(self.key)
        self.assertIn("state=menu_main role=none", self.g.lines[2])
        self.vm.execute('''
            function game_state_machine:current_state_name() return 'ingame_standard' end
            function managers.network:session() return {} end
            Network = {is_server = function() return false end}
        ''')
        self.load(self.key)
        self.assertIn("state=ingame_standard role=client", self.g.lines[3])
        self.vm.execute("function Network:is_server() return true end")
        self.load(self.key)
        self.assertIn("role=host", self.g.lines[4])
        self.vm.execute("game_state_machine=nil; function Network:is_server() error('offline') end")
        self.load(self.key)
        self.assertIn("state=? role=?", self.g.lines[5])
        self.assertIn("collect_ms=", self.g.lines[5])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026_12_14_log.txt"
            path.write_text(f"11:04:00 {START}\n" + "".join(
                f"11:04:01 Lua: {line}\n" for line in self.g.lines.values()), encoding="utf-8")
            text = "\n".join(log_report(path, False)[0])
        self.assertIn("[KyoDebug] MARK", text)
        self.assertIn("role=client", text)
        self.assertIn("Aucun signal reconnu", text)

    def test_monitored_call_keeps_nil_holes_and_reports_once_before_unwind(self):
        result = self.vm.execute('''
            return KyoDebug:call('test', function(...) return ... end, nil, false, 4, nil)
        ''')
        self.assertEqual(result, (True, None, False, 4, None))
        self.assertEqual(len(self.g.lines), 1)
        self.vm.execute('''
            function broken() error('test failure') end
            for i = 1, 200 do
                local ok, err = KyoDebug:call('ui.open', broken)
                assert(not ok and err:find('test failure'))
            end
        ''', name="@mods/sample/broken.lua")
        self.assertEqual(len(self.g.lines), 2)
        self.assertIn("[ERROR] [KyoDebug]", self.g.lines[2])
        self.assertIn("ui.open", self.g.lines[2])
        self.assertIn("stack traceback", self.g.lines[2])
        self.assertIn("mods/sample/broken.lua:", self.g.lines[2].split("stack traceback")[1])
        self.load(self.key)
        self.assertIn("errors=200 distinct=1", self.g.lines[3])
        self.vm.execute('''
            local sentinel = {}
            function log() error('logger unavailable') end
            local ok, error_object = KyoDebug:call('object', function() error(sentinel) end)
            assert(ok == false and error_object == sentinel)
        ''')
        self.load(self.key)

    def test_distinct_failure_and_output_caps_even_without_traceback(self):
        self.vm.execute('''
            debug = nil
            for i = 1, 500 do
                local ok = KyoDebug:call('case' .. i, function() error(string.rep('x', 5000)) end)
                assert(not ok)
            end
        ''')
        self.assertEqual(len(self.g.lines), 25)  # Ready and 24 first occurrences.
        self.assertLess(max(map(len, self.g.lines.values())), 4096)
        self.load(self.key)
        self.assertIn("errors=500 distinct=24 dropped=476", self.g.lines[26])
        for _ in range(100):
            self.load(self.key)
        self.assertEqual(len(self.g.lines), 25 + 64)
