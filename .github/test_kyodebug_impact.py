"""Bounded combat timings through KyoDebug's real HUDManager prehook."""
import os
import unittest

from kyodebug.report import MAX_PHASES, timing
from test_kyodebug_focus import boot, load, perf


class ImpactCapture(unittest.TestCase):
    def test_wait_is_silent_and_capture_never_rearms(self):
        for stop, action in (
            ('elapsed', 'frame(70)'),
            ('frame_limit', 'for i=1,1200 do frame(50) end'),
            ('disabled', 'kyohud.settings.enable_killfeed=false;frame(51)'),
            ('destroy', "dispatch('destroy')"),
        ):
            with self.subTest(stop=stop):
                vm = boot('impact')
                vm.execute('''
                    local k=kyohud
                    k._kills={{start_t=1,t_end=6}}
                    frame(1); k.settings.enable_killfeed=true; frame(25)
                    k._kills={{action='pager_answered',start_t=26,t_end=31}}; frame(26)
                    k._kills={}; frame(49)
                    assert(reads==0 and clocks==0 and #lines==0)
                    k._kills={{start_t=50,t_end=55}}; frame(50)
                ''')
                self.assertIn('trigger=impact ', perf(vm))
                vm.execute(action)
                vm.execute('''
                    local n,r=clocks,reads
                    assert(original_update==h.runtime.update and n>0 and r>0)
                    kyohud.settings.enable_killfeed=true; kyohud._kills={{start_t=90,t_end=95}}
                    frame(90);frame(110);assert(clocks==n and reads==r)
                ''')
                report = perf(vm)
                self.assertEqual(report.count('PERF SUMMARY '), 1)
                self.assertIn('triggers=impact stop=' + stop + ' ', report)
                if stop == 'frame_limit':
                    self.assertIn('frames=1200 ', report)

    def test_no_capture_outside_wait_budget_or_on_unverified_sources(self):
        for path, before in (('@mods/kyodev/', 'frame(601)'),
                             ('@mods/other/', ''), ('@mods/kyodev/', 'h.runtime._residual_probe=true')):
            vm = boot('impact', path)
            vm.execute('kyohud.settings.enable_killfeed=true; frame(1);' + before)
            vm.execute('''
                kyohud._kills={{start_t=602, t_end=607}};frame(602);frame(623)
                assert(clocks==0 and reads==0 and original_update==h.runtime.update)
            ''')
            self.assertEqual(perf(vm), '')

    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
    def test_real_feed_groups_rapid_events_and_times_only_active_motion(self):
        from test_hud_r12_chat import capture_scene

        states = []
        for enabled in (False, True):
            vm = capture_scene(False)
            vm.execute('''
                c.step(6);assert(#kyohud._kills==0 and not kyohud._dynamic_feed)
                local kh=kyohud
                saved={kh.draw,kh.add_kill,kh.render_killfeed,kh.render_dynamic_feed,
                       kh.animate_dynamic_feed,kh.animate_notices,kh.clear_dynamic_feed}
                clock_value=1; os.clock=function() clocks=clocks+1;return clock_value end
            ''')
            if enabled:
                load(vm, 'impact')
            states.append(vm.execute('''
                local k,g=kyohud,notice_gui
                c.step(.1);c.step(25);assert(#lines==0 and clocks==0)
                k:add_kill('Start',4,true);c.step(.06)
                local d=assert(k._dynamic_feed);assert(g.count_in(d.panel,'Start')==1)
                for i=1,5 do k:add_kill('Cible privée',4,true) end
                c.step(.06);assert(k._dynamic_feed==d and g.count_in(d.panel,'×6')==1)
                assert(k._feed_banner_view and k._feed_medal_view and g.count_in(d.panel,'+24')==1)
                local mt=getmetatable(d.fill).__index
                local set=mt.set_w
                function mt:set_w(w)
                    if self==d.fill then clock_value=clock_value+.003 end
                    return set(self,w)
                end
                local width=d.fill:w();c.step(.01);assert(d.fill:w()<width)
                mt.set_w=set
                local value,name,span=d.total:text(),d.title:text(),d.fill:w()
                k.settings.killfeed_mode=1;k:RefreshHUD();assert(k._killfeed_row and not k._dynamic_feed)
                c.step(.01);k.settings.killfeed_mode=2;k:RefreshHUD()
                assert(g.count_in(k._dynamic_feed.panel,'×6')==1 and not k._killfeed_row)
                c.step(5.1);c.step(.01);assert(not k._dynamic_feed and #k._kills==0)
                c.step(21)
                assert(k.draw==saved[1] and k.add_kill==saved[2] and k.render_killfeed==saved[3])
                assert(k.render_dynamic_feed==saved[4] and k.animate_dynamic_feed==saved[5]
                    and k.animate_notices==saved[6] and k.clear_dynamic_feed==saved[7])
                local n=clocks;c.combat_event();c.step(.06);c.step(.01);assert(clocks==n)
                return value,name,span,k._heist_score_total
            '''))
            if not enabled:
                self.assertEqual((vm.globals().clocks, perf(vm)), (0, ''))
        self.assertEqual(states[0], states[1])
        report = perf(vm)
        self.assertEqual(report.count('PERF SUMMARY '), 1)
        self.assertIn('triggers=impact stop=elapsed', report)
        self.assertNotIn('Cible privée', report)
        self.assertIn('phase=impact_motion n=1 valid=1 avg_ms=3.000 max_ms=3.000', report)
        self.assertIn('phase=kill_event n=5 ', report)  # The opening kill predates the bracket.
        self.assertIn('phase=feed_group n=1 ', report)
        self.assertIn('phase=impact_build n=2 ', report)
        self.assertIn('phase=impact_reuse n=1 ', report)
        for key in ('feed_idle', 'feed_build', 'feed_motion', 'feed_refresh', 'feed_retire',
                    'impact_draw', 'impact_retire', 'feed_banner', 'feed_medal', 'notice_motion',
                    'feed_coexist', 'feed_entry'):
            self.assertRegex(report, 'phase=' + key + r' n=[1-9]')
        phases = [line[line.index('phase='):] for line in report.splitlines() if ' PERF PHASE ' in line]
        self.assertLessEqual(len(phases), MAX_PHASES)
        self.assertNotIn('mesure incomplète', [timing(p) for p in phases])
