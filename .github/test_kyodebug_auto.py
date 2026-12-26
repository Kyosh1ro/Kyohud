"""Exercise the KyoDebug manifest against a live-shaped HUD dispatch, without Diesel."""
import json
from pathlib import Path
import tempfile
import unittest

from lupa.luajit21 import LuaRuntime

from kyodebug.report import log_report
from test_kyodebug import TOOL, START


HUD = 'lib/managers/hudmanagerpd2'
MENU = 'lib/managers/menumanager'
HOST = '''
lines, installed, before = {}, {}, {}
function log(s) lines[#lines+1]=s end
function dispatch(method,...)
    for _,cb in ipairs(before[method] or {}) do assert(select('#',cb(hud,...))==0) end
    return HUDManager[method](hud,...)
end
Hooks = {}
function Hooks:PreHook(class,method,id,cb)
    assert(class==HUDManager and type(class[method])=='function')
    installed[#installed+1]=method..':'..id
    before[method]=before[method] or {}; table.insert(before[method],cb)
end
HUDManager = {}
function HUDManager:update(t,dt)
    ticks=ticks+1
    kyohud.hud.runtime:update(self,t,dt)
    return 'native'
end
function HUDManager:show_stats_screen() return kyohud.team_tab_view.create({},self) end
function HUDManager:destroy() self.dead=true end
hud,player={},{}
managers={hud=hud,player={player_unit=function() return player end}}
function alive(x) return x~=nil and not x.dead end
cpu,heap,clocks,reads,ticks=0,12000,0,0,0
os.clock=function() clocks=clocks+1;return cpu end
collectgarbage=function(key) assert(key=='count');reads=reads+1;return heap end
function frame(t) assert(dispatch('update',t,.01)=='native') end
'''


def boot(root='@mods/kyodev/', order=(HUD, MENU)):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.execute(HOST)
    hooks = json.loads((TOOL / 'mod.txt').read_text('utf-8-sig'))['hooks']
    for context in ('unrelated', *order, *order):
        vm.globals().RequiredScript = context
        for h in hooks:
            if context in ('unrelated', h['hook_id']):
                vm.execute((TOOL / h['script_path']).read_text('utf-8-sig'), name='@mods/KyoDebug/'+h['script_path'])
    # KyoHUD may load after the profiler and has separate source chunks.
    def chunk(file, body):
        vm.execute(body, name=root+'lua/'+file+'.lua')
    chunk('core', '''kyohud={hud={runtime={_manager=hud}},settings={enable_team_tab=true}}
        function kyohud:draw() cpu=cpu+.001 end
        original_draw=kyohud.draw''')
    chunk('hud/runtime', '''function kyohud.hud.runtime:update(manager,t,dt)
        cpu=cpu+.003
        kyohud:draw()
    end
    original_update=kyohud.hud.runtime.update''')
    return vm


def perf(vm):
    return '\n'.join(x for x in vm.globals().lines.values() if '[KyoDebug] PERF ' in x)


class AutoTests(unittest.TestCase):
    def test_automatic_live_capture_bounded_and_restored(self):
        vm = boot()
        vm.execute('player.dead=true;frame(0);frame(10);player.dead=false;frame(11);frame(13.99)')
        self.assertEqual(vm.globals().ticks, 4)
        self.assertEqual((vm.globals().clocks, vm.globals().reads, perf(vm)), (0, 0, ''))
        vm.execute('frame(14);frame(14.01);heap=13000;frame(14.07);frame(34)')
        text = perf(vm)
        self.assertIn('BEGIN mods/kyodev/ id=1 trigger=start', text)
        self.assertIn('phase=runtime n=3 valid=3 avg_ms=4.000 max_ms=4.000 slow2=3', text)
        self.assertIn('phase=draw n=3 valid=3 avg_ms=1.000 max_ms=1.000 slow2=0', text)
        self.assertIn('triggers=start stop=elapsed frames=3', text)
        self.assertIn('heap_delta_kb=1000', text)
        self.assertIn('gap50=1', text)
        vm.execute('''assert(kyohud.draw==original_draw and kyohud.hud.runtime.update==original_update)
            local c,r=clocks,reads;for t=35,133 do frame(t) end;assert(c==clocks and r==reads)''')
        self.assertEqual(perf(vm), text)
        self.assertEqual(list(vm.globals().installed.values()), [
            'update:KyoDebug_Update', 'show_stats_screen:KyoDebug_Tab', 'destroy:KyoDebug_Destroy'])

    def test_overlays_include_page_layout_feeds_and_short_frames_only_inside_window(self):
        vm = boot()
        vm.execute("""
            local h=kyohud.hud
            for _,kind in ipairs({'subtitles','suspicion'}) do
                h[kind]={}
                local path='@mods/kyodev/lua/hud/'..kind..'.lua'
                for _,key in ipairs(kind=='subtitles' and {'publish','layout','step'} or {'feed','paint','step'}) do
                    local fn=assert(loadstring('return function(self,x) cpu=cpu+.001;return x,nil,17 end',path))()
                    h[kind][key]=fn;h[kind]['old_'..key]=fn
                end
            end
            local function episode()
                for _,kind in ipairs({'subtitles','suspicion'}) do
                    local obj=h[kind]
                    local a,b,c=(obj.publish or obj.feed)(obj,true)
                    assert(a and b==nil and c==17)
                    assert((obj.layout or obj.paint)(obj,true))
                    obj:step(.001);obj:step(.01)
                end
            end
            frame(0);episode();assert(clocks==0);frame(3.1);episode();frame(23.2)
            local stop=clocks;episode();assert(clocks==stop)
            for _,obj in pairs({h.subtitles,h.suspicion}) do
                for key,fn in pairs(obj) do
                    if key:sub(1,4)=='old_' then assert(obj[key:sub(5)]==fn) end
                end
            end
        """)
        report = perf(vm)
        for key in ('subtitle_page','subtitle_layout','suspicion_feed','suspicion_paint',
                    'subtitle_step','suspicion_step'):
            count = 2 if key.endswith('_step') else 1
            self.assertIn(f'phase={key} n={count} valid={count}', report)

    def test_tab_before_warmup_and_combat_after_idle(self):
        vm = boot('@G:\\Game\\MODS\\KyoDev\\', (MENU, HUD))
        vm.execute("""
            kyohud.team_tab_view={}
            assert(loadstring([[
                local V=kyohud.team_tab_view
                function V.create(root,hud) cpu=cpu+.006;return true,nil,42,nil end
                function V:waves() cpu=cpu+.001;return true end
                function V:ransom() cpu=cpu+.001;return true end
                function V:update(t,dt) cpu=cpu+.001;return true,t==nil end
            ]], '@mods/kyodev/lua/hud/team_tab_view.lua'))()
            frame(1)
        """)
        self.assertEqual(vm.execute("return dispatch('show_stats_screen')"), (True, None, 42, None))
        vm.execute("""
            frame(1.1);kyohud.team_tab_view:update();kyohud.team_tab_view:update(1,.01)
            assert(kyohud.team_tab_view:waves() and kyohud.team_tab_view:ransom())
            frame(4);frame(23.9);frame(24);dispatch('show_stats_screen')
            frame(110);kyohud._heist_kill_count=1;frame(111);frame(131)
            kyohud._event_assault_active=true;frame(140);frame(160)
            for i=161,1000 do kyohud._heist_kill_count=i;frame(i) end
        """)
        text = perf(vm)
        self.assertIn('phase=tab_build n=1 valid=1 avg_ms=6.000', text)
        self.assertIn('phase=tab_waves n=1 valid=1', text)
        self.assertIn('phase=tab_ransom n=1 valid=1', text)
        self.assertIn('phase=tab_update n=2 valid=2', text)
        self.assertIn('triggers=tab+start stop=elapsed', text)
        self.assertIn('id=2 trigger=kill', text)
        self.assertIn('id=3 trigger=assault', text)
        self.assertEqual(text.count(' trigger=kill '), 1)
        self.assertEqual(text.count(' trigger=combat '), 2)
        self.assertIn(' trigger=periodic ', text)
        self.assertLessEqual(text.count('PERF BEGIN '), 12)

    def test_only_exact_sources_and_no_probe_collision(self):
        for path in ('@mods/kyodev2/', '@mods/copy/', '@notmods/kyodev/', '@mods/kyodev-old/'):
            vm = boot(path)
            vm.execute('frame(0);frame(3);frame(4);frame(26);assert(kyohud.draw==original_draw)')
            self.assertEqual((vm.globals().clocks, perf(vm)), (0, ''))
        vm = boot()
        vm.execute("""
            local rt=kyohud.hud.runtime
            rt._residual_probe={active=true};frame(0);frame(3);frame(4)
            assert(rt._residual_probe.active and rt.update==original_update)
        """)
        self.assertEqual(vm.globals().clocks, 0)
        self.assertIn('reason=manual_probe', perf(vm))

    def test_phase_scope_short_updates_arity_and_original_errors(self):
        vm = boot()
        for file, body in {
            'hud/player': 'kyohud.hud.player={update=function(self,v) self._update_ran_now=v;cpu=cpu+.002 end}',
            'hud/crew': 'kyohud.hud.crew={update=function(self) self._update_ran_now=true;return nil,false,nil end}',
            'ky_killfeed_render': 'function kyohud:render_killfeed(x) if x then error(x) end;cpu=cpu+.005 end',
            'hudlist': 'kyohud.hudlist={update=function() cpu=cpu+.003 end}',
        }.items():
            vm.execute(body, name='@mods/kyodev/lua/'+file+'.lua')
        vm.execute("""
            function kyohud:RefreshCalculatedBuffValues() end
            local foreign=kyohud.RefreshCalculatedBuffValues
            frame(0);frame(3)
            assert(foreign==kyohud.RefreshCalculatedBuffValues)
            kyohud.hud.player:update(true);kyohud.hud.player:update(false)
            kyohud.hudlist:update();kyohud:render_killfeed()
            local err={};local ok,e=pcall(kyohud.render_killfeed,kyohud,err);assert(not ok and e==err)
        """)
        self.assertEqual(vm.execute('return kyohud.hud.crew:update()'), (None, False, None))
        vm.execute('dispatch("destroy");assert(hud.dead and kyohud.draw==original_draw)')
        text = perf(vm)
        for label in ('player', 'player_short', 'crew', 'buff_provider', 'killfeed'):
            self.assertIn(f'phase={label} n=1 valid=1', text)
        self.assertNotIn('phase=buff_values', text)
        self.assertIn('stop=destroy', text)

    def test_report_reads_real_captures_independently_of_markers_and_errors(self):
        vm = boot()
        vm.execute('frame(0);frame(3);frame(3.05);frame(23);kyohud._event_assault_active=true;frame(24)')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '2026_12_14_log.txt'
            old = '11:01:00 Lua: [KyoDebug] PERF BEGIN mods/kyodev/ id=3 trigger=tab\n'
            path.write_text(f'11:00:00 {START}\n{old}11:04:00 {START}\n' + ''.join(
                f'11:04:01 Lua: {line}\n' for line in vm.globals().lines.values()) +
                '11:04:03 Lua: [KyoDebug] PERF SUMMARY mods/kyodev-old/ id=9 triggers=other\n' +
                '11:04:04 Lua: [KyoDebug] MARK #1 role=client\n' * 24, encoding='utf-8')
            text = '\n'.join(log_report(path, False)[0])
            self.assertIn('Aucun signal reconnu', text)
            self.assertIn('Profilage automatique', text)
            self.assertIn('triggers=start stop=elapsed frames=2', text)
            self.assertIn('runtime : 2/2', text)
            self.assertIn('pic 4.000 ms', text)
            self.assertIn('sans bilan', text)
            self.assertIn('trigger=assault', text)
            self.assertNotIn('trigger=tab', text)
            self.assertNotIn('other', text)
            self.assertIn('trigger=tab', '\n'.join(log_report(path, True)[0]))
            self.assertNotIn('[LUA?]', text)

    def test_invalid_missing_or_flat_clock_is_not_a_fast_sample(self):
        vm = boot()
        vm.execute("""
            os.clock=function() error('disabled') end;collectgarbage=nil
            frame(0);frame(3);frame(3.1);frame(2)
            assert(kyohud.draw==original_draw)
            os.clock=function() return 5 end
            kyohud._sentry_kill_count=1;frame(5);frame(25)
        """)
        text = perf(vm)
        self.assertIn('stop=time_reset', text)
        self.assertIn('phase=runtime n=2 valid=0 avg_ms=? max_ms=?', text)
        self.assertIn('heap_delta_kb=?', text)
        self.assertIn('phase=runtime n=1 valid=1 avg_ms=0.000 max_ms=0.000', text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '2026_12_14_log.txt'
            path.write_text(''.join(f'12:01:00 Lua: {line}\n' for line in text.splitlines()))
            result = '\n'.join(log_report(path, False)[0])
            self.assertIn('horloge indisponible', result)
            self.assertIn('résolution insuffisante', result)

    def test_interrupt_and_foreign_replacement_are_not_undone(self):
        vm = boot()
        vm.execute("""
            frame(0);frame(3);frame(4)
            local captured=kyohud.draw
            local replacement=function() return captured(kyohud) end
            kyohud.draw=replacement;player.dead=true;frame(5)
            local c=clocks
            assert(kyohud.draw==replacement and kyohud.hud.runtime.update==original_update)
            frame(6);assert(c==clocks)
        """)
        self.assertIn('stop=player_lost', perf(vm))

    def test_frozen_time_is_bounded_even_if_the_game_clock_stops(self):
        vm = boot()
        vm.execute('frame(0);for i=1,13000 do frame(3) end;assert(kyohud.draw==original_draw)')
        self.assertIn('stop=frame_limit frames=12000', perf(vm))
        self.assertLess(vm.globals().reads, 4)
        self.assertLess(len(vm.globals().lines), 20)

    def test_manager_handoff_rearms_without_reusing_a_stale_capture(self):
        vm = boot()
        vm.execute("""
            frame(0);frame(3);frame(3.1)
            local old=hud
            hud={}; managers.hud=hud;kyohud.hud.runtime._manager=hud
            frame(0);assert(kyohud.draw==original_draw);frame(3)
            for _,cb in ipairs(before.destroy) do cb(old) end
            frame(3.1);frame(23)
        """)
        text = perf(vm)
        self.assertIn('stop=manager_changed frames=2', text)
        self.assertIn('id=2 trigger=start', text)
        self.assertIn('stop=elapsed frames=2', text)
        self.assertEqual(text.count('PERF SUMMARY '), 2)

    def test_lost_source_during_capture_is_reported_without_replacing_it(self):
        vm = boot()
        vm.execute("""
            frame(0);frame(3)
            function replacement() end
            kyohud.hud.runtime.update=replacement
            frame(3.25);frame(4);frame(25)
            assert(kyohud.hud.runtime.update==replacement and kyohud.draw==original_draw)
        """)
        self.assertIn('stop=target_changed', perf(vm))

    def test_capture_is_self_describing_without_a_manual_mark(self):
        vm = boot()
        vm.execute("""
            game_state_machine={current_state_name=function() return 'ingame_standard' end}
            managers.network={session=function() return {} end};Network={is_server=function() return false end}
            frame(0);frame(3);frame(3.1);frame(23)
        """)
        self.assertIn('state=ingame_standard role=client', perf(vm))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '2026_12_14_log.txt'
            path.write_text(''.join(f'12:01:00 Lua: {line}\n' for line in perf(vm).splitlines()))
            result = '\n'.join(log_report(path, False)[0])
            self.assertIn('state=ingame_standard role=client', result)
            self.assertNotIn('sans bilan', result)

    def test_idle_sampling_stays_bounded_across_hud_changes(self):
        vm = boot()
        vm.execute('''
            frame(0);frame(3);frame(23);frame(122);frame(123);frame(143)
            for i=2,30 do frame(3+120*i);frame(23+120*i) end
            local c,r=clocks,reads
            hud={}; managers.hud=hud; kyohud.hud.runtime._manager=hud
            frame(0); frame(3); frame(124); assert(clocks==c and reads==r)
            assert(kyohud.draw==original_draw and kyohud.hud.runtime.update==original_update)
        ''')
        text = perf(vm)
        self.assertIn('profile=redesign', text)
        self.assertEqual(text.count('PERF SUMMARY '), 12)
        self.assertEqual(text.count(' trigger=periodic '), 11)
        self.assertEqual(text.count('phase=runtime n=1 '), 12)

    def test_active_capture_is_closed_when_the_manager_disappears(self):
        vm = boot()
        vm.execute('frame(0);frame(3);managers.hud=nil;frame(4)')
        self.assertIn('stop=manager_changed', perf(vm))
        self.assertTrue(vm.eval('kyohud.draw==original_draw'))
