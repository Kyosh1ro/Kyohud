"""One event-driven development capture. Nothing here loads in the shipped mod."""
import unittest
from unittest.mock import patch

from lupa.luajit21 import LuaRuntime

from test_kyodebug_auto import HOST, HUD, TOOL, perf
from test_hud_assault_r28 import render, scene
from test_hud_r12_winters import OBSERVE


PROFILER = (TOOL / 'lua/profiler.lua').read_text('utf-8-sig')


def load(vm, mode):
    vm.globals().selection = mode
    vm.execute('''
        ModPath='mods/KyoDebug/'
        opens,closes=0,0
        local open=io.open
        function io.open(path, kind)
            if path~='mods/KyoDebug/r12_capture.txt' then return open(path,kind) end
            opens=opens+1
            if not selection then return nil end
            return {read=function(_,n) assert(n<=64);return selection:sub(1,n) end,
                    close=function() closes=closes+1 end}
        end
    ''')
    for context in ('unrelated', HUD, HUD):
        vm.globals().RequiredScript = context
        vm.execute(PROFILER, name='@mods/KyoDebug/lua/profiler.lua')
    vm.execute("ModPath='mods/elsewhere/'")


def boot(mode, path='@mods/kyodev/'):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.execute(HOST + '''
        HUDManager.PLAYER_PANEL=4
        local me={id=function() return 1 end}
        local session={local_peer=function() return me end,peer=function(_,i) if i==3 then return {} end end}
        managers.network={session=function() return session end}
        managers.objectives={}
        hud._teammate_panels={[2]={_peer_id=3,_ai=false},[4]={_peer_id=1}}
        managers.player._global={synced_carry={[3]={carry_id='gold'}}}
        hud._hud_objectives={_active_objective_id='live'}
        for _,id in ipairs({'add_teammate_panel','set_player_health','set_player_armor',
                'activate_teammate_ability_radial','set_teammate_ability_radial','set_copr_indicator',
                'temp_show_carry_bag','set_teammate_carry_info','add_teammate_special_equipment',
                'set_buff_enabled','show_point_of_no_return_timer','remind_objective','present_mid_text'}) do
            HUDManager[id]=function(self,...) return ...,nil,7,nil end
        end
        function event(method,...)
            local function result(...) assert(select('#',...)==4 and select(3,...)==7) end
            result(dispatch(method,...))
        end
    ''')
    load(vm, mode)
    vm.execute('''
        kyohud={hud={runtime={_manager=hud,_mounted=true},native_visibility={},crew={},player={},
                 equipment={},assault={},alerts={},objectives={},pickups={},carry={},actors={}},
                 settings={enable_hud_foundation=true,enable_assault=true,enable_alerts=true,
                 enable_equipment=true,enable_player=true,enable_crew=true,enable_objectives=true}}
        function kyohud:draw() cpu=cpu+.002 end
        h=kyohud.hud
        h.crew._pickup_rows={[2]={peer_id=3,items={{id='key'}}}}
    ''', name=path+'lua/core.lua')
    vm.execute('''
        function h.native_visibility:_read_value() return false,false end
        function h.native_visibility:_write_value() return true end
        function h.native_visibility:acquire() return false end
        function h.native_visibility:release() return true end
    ''', name=path+'lua/hud/native_visibility.lua')
    vm.execute('''
        function h.runtime:update(manager,t,dt)
            local nv=h.native_visibility
            local value,err=nv:_read_value();assert(value==false and err==false)
            assert(nv:_write_value() and not nv:acquire() and nv:release())
            cpu=cpu+.003
            return 'a',nil,2,nil
        end
        original_update=h.runtime.update
    ''', name=path+'lua/hud/runtime.lua')
    return vm


class FocusTests(unittest.TestCase):
    def test_vitals_times_the_live_gauge_only_and_reports_lost_coverage(self):
        vm = boot('vitals')
        vm.execute('''
            methods = {}
            function methods:apply_dodge(x) cpu=cpu+.002;return true,false end
            function methods:apply_info_meter(x) cpu=cpu+.001;return false,nil,2,nil end
            g = setmetatable({}, {__index=methods})
            h.player._gauge=g
        ''', name='@mods/kyodev/lua/hud/components/gauge.lua')
        vm.execute('''
            local d,m = g.apply_dodge,g.apply_info_meter
            frame(1); event('set_player_health',{current=9,total=10})
            assert(g.apply_dodge==d and g.apply_info_meter==m and clocks==0)
            event('set_player_health',{current=6,total=10})
            assert(methods.apply_dodge==d and methods.apply_info_meter==m)
            local ok,changed=g:apply_dodge(.42,true);assert(ok and changed==false)
            local function check(...) assert(select('#',...)==4 and (...)==false and select(3,...)==2) end
            check(g:apply_info_meter({}))
            local replacement=setmetatable({}, {__index=methods})
            h.player._gauge=replacement
            frame(22)
            assert(not rawget(g,'apply_dodge') and not rawget(g,'apply_info_meter'))
            assert(replacement.apply_dodge==d and replacement.apply_info_meter==m)
            local n=clocks;g:apply_dodge(.41,true);replacement:apply_info_meter({});assert(clocks==n)
        ''')
        report = perf(vm)
        self.assertIn('phase=dodge_start n=1 valid=1 avg_ms=2.000', report)
        self.assertIn('phase=meter_apply n=1 valid=1 avg_ms=1.000', report)
        self.assertIn('stats=partial', report)

    def test_reminder_reports_first_rejected_announcement_without_message_text(self):
        vm = boot('reminder')
        vm.execute('''
            h.notifications={presenter_installed=true}
            function h.notifications:open_announcement() return {},nil end
            function h.notifications:advance_announcement() return false,'body',nil end
            saved=h.notifications.advance_announcement
        ''', name='@mods/kyodev/lua/hud/notifications.lua')
        vm.execute('''
            frame(1);frame(10);event('remind_objective','live')
            local n=h.notifications
            assert(n:open_announcement())
            local function observed(...) assert(select('#',...)==3 and select(2,...)=='body') end
            observed(n:advance_announcement('secret'));frame(11);frame(35)
            assert(n.advance_announcement==saved)
        ''')
        report = perf(vm)
        self.assertIn('phase=announcement_open n=1 ', report)
        self.assertIn('phase=announcement_frame n=1 ', report)
        self.assertIn('notice=body ', report)
        self.assertNotIn('secret', report)

    def test_announcement_focus_catches_open_before_reminder_without_logging_dialogue(self):
        vm=boot('announcement')
        vm.execute("""
            h.notifications={presenter_installed=true}
            function h.notifications:open_announcement() return nil,'body_geometry' end
            function h.notifications:advance_announcement() return true end
            original=h.notifications.open_announcement
        """,name='@mods/kyodev/lua/hud/notifications.lua')
        vm.execute("""
            frame(1);frame(10);event('present_mid_text',{text=''})
            assert(h.notifications.open_announcement==original and clocks==0)
            event('present_mid_text',{title='private',text='private',time=4})
            assert(h.notifications.open_announcement~=original)
            local msg,reason=h.notifications:open_announcement()
            assert(not msg and reason=='body_geometry')
            event('remind_objective','live');frame(11);frame(32)
            assert(h.notifications.open_announcement==original and h.runtime.update==original_update)
        """)
        report=perf(vm)
        self.assertIn('phase=announcement_open n=1 ',report)
        self.assertIn('notice=body_geometry ',report)
        self.assertNotIn('private',report)

    def test_selected_dispatch_only_then_one_bounded_window(self):
        cases = {
            'arrival': ("'add_teammate_panel','x','secret',true,3", "'add_teammate_panel','x','secret',false,3"),
            'vitals': ("'set_player_health',{current=9,total=10}", "'set_player_health',{current=6,total=10}"),
            'ability': ("'activate_teammate_ability_radial',2,3,6", "'activate_teammate_ability_radial',4,3"),
            'peer': ("'activate_teammate_ability_radial',4,3,6", "'activate_teammate_ability_radial',2,3,6"),
            'bag': ("'set_teammate_carry_info',4,'gold',2", "'set_teammate_carry_info',2,'gold',2"),
            'vip': ("'set_buff_enabled','other',true", "'set_buff_enabled','vip',true"),
            'pnr': ("'show_point_of_no_return_timer','rescue_vlad'", "'show_point_of_no_return_timer','noreturn'"),
            'reminder': ("'remind_objective','stale'", "'remind_objective','live'"),
        }
        for mode, (bad, good) in cases.items():
            with self.subTest(mode=mode):
                vm = boot(mode+'\r\n')
                vm.execute(f'''
                    frame(1);frame(10);frame(500); event({bad});event({bad});frame(501)
                    assert(reads==0 and clocks==0 and original_update==h.runtime.update,'profiled before trigger')
                    event({good})
                    assert(original_update~=h.runtime.update,'missing accepted event')
                    local function result(...) assert(select('#',...)==4 and select(3,...)==2) end
                    result(h.runtime:update(hud,501,.01))
                    frame(501.01);frame(501.08);event({good});frame(520);event({good});frame(521)
                    assert(h.runtime.update==original_update and opens==1 and closes==1)
                    local n,r=clocks,reads;frame(590);event({good});frame(610);assert(n==clocks and r==reads)
                ''')
                output = perf(vm)
                self.assertEqual(output.count('PERF BEGIN'), 1)
                self.assertEqual(output.count('PERF SUMMARY'), 1)
                self.assertIn('trigger='+mode+' ', output)
                self.assertIn('stop=elapsed frames=3 gap33=2 gap50=2', output)
                self.assertIn('first_refusal=native_acquire', output)
                self.assertIn('refusals=4', output)
                for name in ('runtime', 'native_read', 'native_write', 'native_acquire', 'native_release'):
                    self.assertIn(f'phase={name} n=4 ', output)
                self.assertNotIn('secret', output)
                self.assertLessEqual(output.count('PERF PHASE'), 48)

    def test_only_a_combined_bag_and_item_or_changed_local_value_starts(self):
        for mode, before, accepted in [
                ('bag', "h.crew._pickup_rows=nil;event('set_teammate_carry_info',2,'gold',100)",
                 "event('add_teammate_special_equipment',2,{id='key'})"),
                ('bag', "event('temp_show_carry_bag','gold',500)",
                 "h.player._pickup_row={items={{id='key'}}};event('temp_show_carry_bag','gold',500)"),
                ('vitals', "event('set_player_armor',{current=0/0,total=3});event('set_player_armor',{current=3,total=3})",
                 "event('set_player_armor',{current=0,total=3})"),
                ('ability', "event('set_teammate_ability_radial',4,{current=0,total=8})",
                 "event('set_teammate_ability_radial',4,{current=3,total=8})")]:
            with self.subTest(mode=mode, before=before):
                vm = boot(mode)
                vm.execute(f'''
                    frame(1);{before};frame(250);assert(reads==0 and clocks==0)
                    {accepted};frame(251);frame(270)
                ''')
                self.assertIn('triggers='+mode+' stop=elapsed frames=1', perf(vm))

    def test_frozen_interrupted_disabled_or_wrong_source(self):
        for action, expected in [('for i=1,1300 do frame(8) end', 'frame_limit frames=1200'),
                                 ("dispatch('destroy')", 'destroy frames=0'),
                                 ('frame(7)', 'time_reset frames=0'),
                                 ('player.dead=true;frame(9)', 'player_lost frames=0'),
                                 ('kyohud.settings.enable_assault=false;frame(9)', 'disabled frames=0')]:
            with self.subTest(expected=expected):
                vm = boot('vip')
                vm.execute(f'''
                    frame(8);event('set_buff_enabled','vip',true)
                    {action};assert(h.runtime.update==original_update)
                    local n,r=clocks,reads;frame(55);event('set_buff_enabled','vip',true);frame(75)
                    assert(n==clocks and r==reads)
                ''')
                self.assertIn('stop='+expected, perf(vm))
                self.assertEqual(perf(vm).count('PERF SUMMARY'), 1)
        for mode, root, pre in [('vip', '@mods/kyodev/', 'kyohud.settings.enable_hud_foundation=false'),
                                ('vip', '@mods/other/', ''), ('vip', '@mods/kyodev/', 'h.runtime._residual_probe=true'),
                                ('invalid mode', '@mods/kyodev/', '')]:
            with self.subTest(root=root, mode=mode, pre=pre):
                vm = boot(mode, root)
                vm.execute(pre+"\nframe(8);event('set_buff_enabled','vip',true);frame(20);frame(200)")
                self.assertNotIn('PERF BEGIN', perf(vm))
                self.assertTrue(vm.eval('clocks==0 and reads==0 and h.runtime.update==original_update'))

    def test_real_vip_handoff_and_recovery_with_and_without_instrumentation(self):
        original = render._read

        def named(p):
            path = p.relative_to(render.ROOT).as_posix()
            return f"assert(loadstring([====[{original(p)}]====], '@mods/kyodev/{path}'))()"

        states = []
        for mode in ('off', 'vip'):
            with patch.object(render, '_read', named):
                vm = scene('besiege', True, None)
            vm.execute('''
                lines={};function log(s) lines[#lines+1]=s end
                managers.player={player_unit=function() return H end}
                function HUDManager:show_stats_screen() end
            ''')
            vm.execute('function kyohud:draw() end', name='@mods/kyodev/lua/core.lua')
            if mode != 'off':
                load(vm, mode)
            states.append(vm.execute(OBSERVE + '''
                function G:_get_law1_team() return team() end
                local original=A._sync_vip_event
                RT:mount(H);start(2);tick(.51);team().damage_reduction=.2
                vip(true,true);local line=see(20);tick(.001);see(20)
                team().damage_reduction=.35;H:set_buff_enabled('vip',true);assert(line==see(35))
                local label=line:text();local x=A._title_x
                local broken=line.set_text;line:set_text('bad');line.set_text=function() end
                tick(.001);assert(not visible() and shield:visible() and #NV._entries==0)
                line.set_text=broken;tick(.6);assert(see(35)==line)
                H:set_buff_enabled('vip',false);see();tick(21);see()
                assert(A._sync_vip_event==original)
                return label,x,#NV._entries,A._root_panel:y(),A._title_a:text(),A._banner_clock
            '''))
            if mode == 'vip':
                output = perf(vm)
                for phase in ('vip_event','vip_caption','assault_light','assault_full','native_write','native_read'):
                    self.assertRegex(output, 'phase='+phase+r' n=[1-9]')
                self.assertIn('first_refusal=assault_light', output)
        self.assertEqual(states[0], states[1])
