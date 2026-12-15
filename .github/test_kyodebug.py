"""KyoDebug: exercise the standalone dev tool, not KyoHUD's runtime."""
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).parent / "kyodebug"
START = "Log: (signatures.cpp:358) Scanning for signatures in PAYDAY2.exe"


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "2026_12_14_log.txt"

    def run_report(self, *args, status=0):
        self.assertTrue((TOOL / "report.py").is_file(), "missing standalone reader")
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(TOOL / "report.py"),
                               "--logs", str(self.root), "--crash-dir", str(self.root), *args],
                              capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, status, proc.stderr)
        return proc.stdout + proc.stderr

    def test_latest_launch_dedup_and_reopen_live_log(self):
        warn = "Lua: [WARN] [BLT] Could not read or find a valid mod definition in mods/kyodev/"
        self.log.write_text(f"01:00:00 {START}\n01:00:01 Lua: [ERROR] mods/kyodev/ old launch\n"
                            f"11:10:47 {START}\n11:10:48 {warn}\n"
                            "11:10:49 Lua: [INFO] [BLT] Setting up mod 'SuperBLT'\n"
                            f"11:10:50 {warn}\n11:10:51 Lua: [KyoHUD][TeamTabTrace] phase=open reason=custom\n"
                            "11:10:52 Lua: [KyoHUD][Loc] Loaded: mods/kyodev/loc/english.json\n"
                            "11:10:52 Lua: [ERROR] [KyoHUD] redraw failed\n"
                            "11:10:52 Lua: [ERROR] [Updates] Missing meta for LVM\n", encoding="utf-8")
        (self.root / "2026_12_13_log.txt").write_text("14:00:00 Lua: [ERROR] mods/kyodev/ older file\n")
        (self.root / "debug_log.txt").write_text("14:00:00 Lua: [ERROR] mods/kyodev/ unrelated\n")
        text = self.run_report()
        self.assertIn(self.log.name, text)
        self.assertIn("11:10:47", text)
        self.assertIn("[WARN] x2", text)
        self.assertIn("L4-6", text)
        self.assertEqual(text.count("[BLT] Could not read"), 1)
        self.assertIn("[ERROR] x1", text)
        self.assertIn("[KyoHUD] redraw failed", text)
        self.assertNotIn("[Updates] Missing meta", text)
        self.assertIn("phase=open reason=custom", text)
        for ignored in ("old launch", "older file", "unrelated", "Setting up mod"):
            self.assertNotIn(ignored, text)
        self.assertIn("old launch", self.run_report("--full-day"))
        with self.log.open("a", encoding="utf-8") as stream:
            stream.write("11:10:53 Lua: [KyoHUD] Team Tab card redraw failed: mods/kyodev/a.lua:8: nil\n")
        self.assertIn("mods/kyodev/a.lua:8", self.run_report())

    def test_crash_is_independent_and_stops_before_native_dump(self):
        self.log.write_text(f"11:10:47 {START}\n11:10:48 Lua: [INFO] OK\n")
        crash = self.root / "crash.txt"
        crash.write_text("Application has crashed: C++ exception\n"
                         "mods/kyodev/view.lua:42: attempt to index a nil value\n\nSCRIPT STACK\n\n"
                         "show() @mods/kyodev/menu.lua:61\n\n-------------------\nCallstack:\nprivate dump\n")
        t = datetime(2026, 12, 11, 11, 37, 19).timestamp()
        os.utime(crash, (t, t))
        text = self.run_report()
        self.assertIn("Aucun signal reconnu", text)
        self.assertIn("crash.txt | 2026-12-11 11:37:19", text)
        self.assertIn("antérieur", text)
        self.assertIn("mods/kyodev/view.lua:42", text)
        self.assertIn("show() @mods/kyodev/menu.lua:61", text)
        self.assertNotIn("private dump", text)
        self.assertNotIn("[ERROR]", text)

    def test_last_crash_fallback_even_without_log(self):
        (self.root / "crashlog.txt").write_text(
            "Application has crashed: old\nvery old message\n-----\n"
            "Application has crashed: access violation\nmods/kyodev/view.lua:42: nil\n\nCallstack:\nprivate dump\n")
        text = self.run_report(status=1)
        self.assertIn("Aucun journal", text)
        self.assertIn("crashlog.txt", text)
        self.assertIn("access violation", text)
        self.assertNotIn("very old", text)
        self.assertNotIn("private dump", text)

    def test_no_marker_traceback_and_private_values(self):
        self.log.write_bytes(b"11:11:10 Lua: [WARN] mods/kyodev/ peer=76561198000000000 at 192.168.10.1\n"
                             b"11:11:11 Lua: [ERROR] mods/kyodev/ token=NotForReport\n"
                             b"11:11:12 Lua: mods/kyodev/test.lua:19: attempt to call nil\n"
                             b"stack traceback:\n\tmods/kyodev/run.lua:88: in function 'run'\n"
                             b"11:11:13 Lua: [INFO] end\nServer: 000000000000000\xff\n")
        text = self.run_report()
        self.assertIn("début de lancement inconnu", text)
        self.assertIn("mods/kyodev/test.lua:19", text)
        self.assertIn("mods/kyodev/run.lua:88", text)
        self.assertIn("[contenu sensible masqué]", text)
        self.assertIn("peer=<masqué>", text)
        for value in ("7656119", "192.168.10.1", "NotForReport", "Server:"):
            self.assertNotIn(value, text)

    def test_exact_folder_only_and_no_unrelated_trace_or_crash(self):
        self.log.write_text(
            f"11:00:00 {START}\n"
            "11:00:01 Lua: [WARN] [BLT] invalid definition in mods/Kyohud/\n"
            "11:00:02 Lua: [ERROR] mods/kyodev-old/view.lua:90: unrelated\n"
            "11:00:03 Lua: [ERROR] mods/kyodev2/view.lua:90: unrelated\n"
            "11:00:04 Lua: [WARN] [NetworkHelper] unrelated\n"
            "11:00:05 Lua: [ERROR] [KyoHUD] unconfirmed\n"
            "11:00:06 Lua: [ERROR] @G:\\game\\MODS\\KyoDev\\lua\\crew.lua:32: nil\n"
            "stack traceback:\n\tmods/elsewhere/view.lua:19: in function 'run'\n"
            "\tmods/kyodev/ui.lua:87: in function 'run'\n"
            "11:00:07 Lua: [KyoHUD] redraw failed: mods/another/view.lua:42: nil\n")
        (self.root / "crash.txt").write_text(
            "Application has crashed: unrelated\nmods/elsewhere/core.lua:6: failed\n"
            "SCRIPT STACK\n@mods/kyodev/observer.lua:33\n")
        for args in ((), ("--full-day",)):
            text = self.run_report(*args)
            self.assertIn("mods/kyodev", text)
            self.assertIn("[ERROR] x1", text)
            self.assertIn("crew.lua:32", text)
            self.assertIn("ui.lua:87", text)
            for other in ("Kyohud/", "[WARN]", "unrelated", "unconfirmed", "elsewhere", "another", "observer.lua", "Crash séparé"):
                self.assertNotIn(other, text)

    def test_tag_origin_is_local_to_lua_state_and_ambiguous_names_are_skipped(self):
        self.log.write_text(
            "11:11:20 Lua: [KyoHUD][TeamTabTrace] phase=load reason=ready\n"
            "11:11:21 Lua: [KyoHUD][Loc] Searching for files in: mods/kyodev/loc/\n"
            "11:11:22 Lua: [KyoHUD] Team Tab card redraw failed: nil\n"
            "11:11:23 Log: (InitiateState.cpp:975) Initiating Hook\n"
            "11:11:24 Lua: [KyoHUD] menu error: unconfirmed\n"
            "11:11:25 Log: (InitiateState.cpp:975) Initiating Hook\n"
            "11:11:26 Lua: [KyoHUD][Loc] Loaded: mods/kyodev/loc/english.json\n"
            "11:11:27 Lua: [KyoHUD][Loc] Loaded: mods/copy/loc/english.json\n"
            "11:11:28 Lua: [KyoHUD] menu error: ambiguous\n"
            "11:11:29 Lua: [KyoHUD] menu error: mods/kyodev/lua/menu.lua:7: nil\n")
        text = self.run_report()
        for message in ("reason=ready", "redraw failed", "menu.lua:7"):
            self.assertIn(message, text)
        for message in ("unconfirmed", "ambiguous", "mods/copy"):
            self.assertNotIn(message, text)

    def test_double_setup_without_capture_is_not_a_clean_baseline(self):
        setup = "20:11:47 Lua: [INFO] [BLT] Setting up mod 'KyoHUD - Killfeed & Combat Score'\n"
        self.log.write_text(
            f"20:10:05 {START}\n" + setup * 2 +
            "20:11:47 Lua: [KyoDebug] READY\n"
            "20:11:47 Lua: [KyoHUD][Loc] Loaded: mods/copy/loc/english.json\n"
            "20:11:48 Lua: [KyoHUD] HUD panel initialized.\n"
            "20:11:48 Lua: [ERROR] [KyoHUD] unrelated copy issue\n"
            "20:17:24 Log: (InitiateState.cpp:975) Initiating Hook\n"
            "20:17:25 Lua: [KyoDebug] READY\n")
        text = self.run_report()
        self.assertIn('2 déclarations KyoHUD', text)
        self.assertIn('localisation de kyodev non confirmée', text)
        self.assertEqual(text.count('aucune capture démarrée'), 1)
        self.assertNotIn('mods/copy', text)
        self.assertNotIn('unrelated copy issue', text)
        with self.log.open('a') as f:
            f.write(f'20:22:05 {START}\n' + setup +
                    '20:22:06 Lua: [KyoHUD][Loc] Loaded: mods/kyodev/loc/french.json\n'
                    '20:22:07 Lua: [KyoDebug] READY\n'
                    '20:22:08 Lua: [KyoHUD] HUD panel initialized.\n'
                    '20:22:09 Lua: [KyoDebug] PERF BEGIN mods/kyodev/ id=1 trigger=start\n')
        latest = self.run_report()
        self.assertIn('sans bilan', latest)
        self.assertNotIn('aucune capture démarrée', latest)
        self.assertNotIn('2 déclarations KyoHUD', latest)
        self.assertIn('2 déclarations KyoHUD', self.run_report('--full-day'))

    def test_check_menu_without_counting_a_mission_or_combining_lua_states(self):
        setup = "20:11:47 Lua: [INFO] [BLT] Setting up mod 'KyoHUD - Killfeed & Combat Score'\n"
        self.log.write_text(setup + '20:11:47 Lua: [KyoDebug] READY\n'
                            '20:11:48 Log: (InitiateState.cpp:975) Initiating Hook\n' + setup +
                            '20:11:49 Lua: [KyoHUD][Loc] Loaded: mods/kyodev/loc/english.json\n')
        text = self.run_report()
        self.assertIn('localisation de kyodev confirmée', text)
        self.assertNotIn('2 déclarations KyoHUD', text)
        self.assertNotIn('aucune capture démarrée', text)
