"""R13: observations of actual Lua writers, not the renderer's own verdict."""
import json
import os
import unittest
from pathlib import Path


R12 = Path(__file__).resolve().parent / 'hud_parity' / 'r12.json'


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'),
                     'PAYDAY 2 checkout and SuperBLT Hooks.lua required for differential replay')
class InteractionReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from hud_parity.replay import Reference, replay
        cls.source = Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))
        cls.stock = replay(cls.source, modded=False)
        cls.mod = replay(cls.source, modded=True)

    def test_effective_relay_owners_and_isolated_fault_window(self):
        from hud_parity.replay import boot, relay_owners, replay
        from unittest.mock import patch
        stock = relay_owners(boot(self.source, False), self.source, False)
        vm = boot(self.source, True)
        mod = relay_owners(vm, self.source, True)
        self.assertEqual(len(mod), 11)
        self.assertEqual(stock['show_progress_timer'], mod['show_progress_timer'])
        self.assertEqual(mod['set_progress_timer_bar_valid']['file'], 'lua/hud/interaction.lua')
        self.assertEqual(sum(r['file'] == 'lua/hud/interaction.lua' for r in mod.values()), 7)
        vm.execute("Hooks:OverrideFunction(HUDManager, 'set_progress_timer_bar_valid', function() end)")
        with self.assertRaisesRegex(ValueError, 'set_progress_timer_bar_valid'):
            relay_owners(vm, self.source, True)
        with patch('hud_parity.replay.boot', wraps=boot) as boots:
            segment = replay(self.source, True, through='deploy.invalid')
            self.assertEqual(boots.call_count, 1)
            self.assertEqual(list(segment), ['deploy.start', 'deploy.valid', 'deploy.invalid'])
            self.assertEqual(segment['deploy.invalid'], self.mod['deploy.invalid'])
        with self.assertRaises(ValueError):
            replay(self.source, False, through='deploy.unknown')

    def test_equal_progress_exposes_the_native_placement_channel(self):
        stock, mod = self.stock, self.mod
        self.assertEqual(stock['deploy.valid']['circle']['ratio'], .5)
        self.assertEqual(stock['deploy.invalid']['circle']['ratio'], .5)
        self.assertNotEqual(stock['deploy.valid']['circle']['texture'],
                            stock['deploy.invalid']['circle']['texture'])
        for trace in (stock, mod):
            good, bad = trace['deploy.valid'], trace['deploy.invalid']
            self.assertTrue(good['prompt']['readable'])
            self.assertFalse(good['warning']['visible'])
            self.assertFalse(bad['prompt']['visible'])
            self.assertTrue(bad['warning']['readable'])
            self.assertEqual(bad['warning']['rgb'], [1, .3, .3])
        self.assertIsNone(mod['deploy.invalid']['circle'])
        self.assertTrue(mod['deploy.invalid']['bar']['visible'])
        self.assertEqual(mod['deploy.invalid']['fill']['w'], mod['deploy.invalid']['track']['w'] / 2)
        self.assertEqual(mod['deploy.invalid']['seconds']['text'], '1,0 s')
        self.assertTrue(mod['deploy.invalid']['icon']['visible'])

    def test_deploy_fill_keeps_validity_across_tap_prompt_change(self):
        for step in ('before', 'at', 'after'):
            good = self.mod['tap_good.' + step]
            bad = self.mod['tap_bad.' + step]
            self.assertTrue(bad['fill']['readable'])
            self.assertEqual(bad['fill']['rgb'], [1, .3, .3])
            self.assertEqual(good['fill']['rgb'], [.35, .7, .95])
            for key in ('track', 'seconds', 'icon'):
                self.assertEqual(bad[key], good[key])

    def test_drill_reads_the_real_hold_then_both_completion_animations(self):
        for trace in (self.stock, self.mod):
            self.assertTrue(trace['drill.start']['prompt']['readable'])
            self.assertIn('[V]', trace['drill.start']['prompt']['text'])
            self.assertEqual(trace['drill.half']['effects']['sounds'], ['bar_drill_fix'])
            self.assertTrue(trace['drill.done']['cue']['readable'])
            self.assertFalse(trace['drill.done']['prompt']['visible'])
            self.assertAlmostEqual(trace['drill.fade']['cue']['alpha'], .5)
            self.assertFalse(trace['drill.gone']['cue']['visible'])
            self.assertEqual(trace['drill.gone']['effects']['requests'], 1)
            self.assertEqual(trace['drill.gone']['effects']['sequences'], 1)
            self.assertEqual(trace['drill.gone']['effects']['unjams'], 0)
        self.assertEqual(self.stock['drill.half']['circle']['ratio'], .5)
        self.assertEqual(self.mod['drill.half']['seconds']['text'], '4,0 s')
        self.assertEqual(self.mod['drill.last']['seconds']['text'], '0,1 s')
        self.assertEqual(self.mod['drill.done']['cue']['w'], self.mod['drill.last']['track']['w'])
        self.assertGreater(self.stock['drill.fade']['cue']['w'], self.stock['drill.done']['cue']['w'])
        self.assertEqual(self.mod['drill.done']['effects'], self.stock['drill.done']['effects'])

    def test_invalid_fallback_uses_new_tuple_without_replaying_the_action(self):
        a, b = self.mod['fallback.invalid'], self.mod['fallback.handoff']
        self.assertTrue(a['bar']['visible'])
        self.assertIsNone(a['circle'])
        self.assertEqual(a['received']['text_id'], 'hud_int_release_cancel')
        self.assertIs(a['received']['valid'], False)
        self.assertEqual(a['warning']['text'], self.mod['fallback.start']['prompt']['text'])
        self.assertIn('[H]', a['warning']['text'])
        self.assertTrue(b['warning']['readable'])
        self.assertEqual(b['circle']['ratio'], .625)
        self.assertTrue(b['circle']['texture'].endswith('hud_progress_invalid'))
        self.assertFalse(b['bar']['visible'])
        self.assertEqual(b['circles'], 1)
        self.assertEqual(self.mod['fallback.recovered']['circles'], 1)
        self.assertEqual(self.mod['fallback.recovered']['circle']['ratio'], .75)
        self.assertEqual(self.mod['fallback.cancel']['effects'], self.stock['fallback.cancel']['effects'])
        self.assertEqual(self.mod['fallback.cancel']['radials'], 0)
        self.assertTrue(self.mod['fallback.next']['bar']['visible'])
        self.assertIsNone(self.mod['fallback.next']['circle'])

    def test_distinguish_release_rejection_and_effect_withdrawal(self):
        for trace in (self.stock, self.mod):
            for point in ('deploy.cancel', 'fallback.cancel', 'drill_cancel.cancel', 'invalid_end.done'):
                frame = trace[point]
                self.assertEqual((frame['radials'], frame['cues']), (0, 0), point)
                self.assertFalse(frame['bar']['visible'] or frame['warning']['visible'], point)
                self.assertEqual(len(frame['effects']['peers']), 2)
                self.assertIs(frame['effects']['peers'][-1][-1], False)
            self.assertTrue(trace['drill_cancel.cancel']['prompt']['readable'])
            self.assertFalse(trace['deploy.cancel']['prompt']['visible'])
            self.assertEqual(trace['deploy.cancel']['effects']['uses'], 0)
            self.assertEqual(trace['invalid_end.done']['effects']['uses'], 1)
            self.assertTrue(trace['deploy.done']['cue']['readable'])
            self.assertFalse(trace['deploy.gone']['cue']['visible'])
            self.assertEqual(trace['drill_refused.done']['effects']['sequences'], 0)
            self.assertTrue(trace['drill_refused.done']['cue']['readable'])
        self.assertEqual(self.mod['drill_cancel.handoff']['circle']['ratio'], .5625)
        self.assertFalse(self.mod['drill_cancel.handoff']['bar']['visible'])

    def injected(self, point, fault):
        from hud_parity.replay import replay
        # Isolate a single measurement. No later recovery or stale write from
        # the injected VM can make a different observation fail instead.
        trial = replay(self.source, True, through=point, before_read=fault)
        self.assertEqual(trial[point]['received'], self.mod[point]['received'])
        return {**self.mod, point: trial[point]}

    def test_warning_audit_distinguishes_input_from_output(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        signal = next(s for s in SIGNALS if s.id == 'deploy.warning')
        # Native labels have identical contracts on both arms. Qualify the
        # reference, not the current mod, as the positive control for this test.
        self.assertEqual(evaluate(signal, self.stock, self.stock)['status'], 'native')
        for point in ('deploy.start', 'deploy.restart', 'deploy.progress'):
            with self.subTest(point=point):
                self.assert_detected('deploy.warning', point,
                                     "panel_double:child('progress_timer_text'):set_visible(false)")
        for point in ('deploy.start', 'deploy.valid'):
            # A matching final label cannot prove the game publication order.
            frame = self.mod[point]
            swapped = dict(frame, published=list(reversed(frame['published'])))
            result = evaluate(signal, self.stock, {**self.mod, point: swapped})
            self.assertEqual(result['status'], 'loss')
            self.assertIn(point, str(result['issues']))
        for fault in ("p:set_visible(false)", "p:set_alpha(0)", "p:set_alpha(.001)", "p:set_text('POSE...')",
                      "p:set_shape(0,440,64,64)", "p:set_color(Color.white)",
                      "panel_double:child('progress_timer_text'):set_visible(true)"):
            with self.subTest(fault=fault):
                def corrupt(vm, point):
                    if point == 'deploy.invalid':
                        vm.execute("local p=panel_double:child('progress_timer_invalid_text'); " + fault)
                trace = self.injected('deploy.invalid', corrupt)
                self.assertIs(trace['deploy.invalid']['received']['valid'], False)
                self.assertEqual(trace['deploy.invalid']['bar'], self.mod['deploy.invalid']['bar'])
                result = evaluate(signal, self.stock, trace)
                self.assertEqual(result['status'], 'loss')
                self.assertIn('deploy.invalid', str(result['issues']))
                self.assertEqual(evaluate(signal, trace, self.mod)['status'], 'uncovered')
        self.assertEqual(evaluate(signal, self.stock, self.stock)['status'], 'native')

    def placement_trial(self, point, fault=''):
        # Start from the paired valid appearance, not an assumed R12 palette.
        # Keep the real invalid input; remove any independent cue before the fault.
        valid = self.mod['deploy.valid' if point == 'deploy.invalid' else 'tap_good.at']

        def inject(vm, name):
            if name != point:
                return
            if point == 'tap_bad.at':
                vm.execute("local p=panel_double:child('progress_timer_text'); local text,r,g,b=...; "
                           "p:set_text(text); p:set_color(Color(r,g,b)); p:set_visible(true); "
                           "panel_double:child('progress_timer_invalid_text'):set_visible(false)",
                           valid['prompt']['text'], *valid['prompt']['rgb'])
            vm.execute("bar():set_visible(true); local f,t=bar():child('fill'),bar():child('track'); "
                       "local r,g,b,x,y,z=...; f:set_color(Color(r,g,b)); t:set_color(Color(x,y,z)); " + fault,
                       *valid['fill']['rgb'], *valid['track']['rgb'])

        return self.injected(point, inject)

    def test_gauge_verdict_needs_a_real_distinction_and_a_control(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        signal = next(s for s in SIGNALS if s.id == 'deploy.gauge')

        valid = self.placement_trial('deploy.invalid', 'f:set_color(Color(1,.3,.3))')
        self.assertEqual(evaluate(signal, self.stock, valid)['status'], 'verified')
        missing = self.placement_trial('deploy.invalid')
        self.assertEqual(evaluate(signal, self.stock, missing)['status'], 'loss')
        partial = dict(self.mod)
        partial.pop('deploy.invalid')
        self.assertEqual(evaluate(signal, self.stock, partial)['status'], 'uncovered')

        # A wrong timer, a moving bar, or a changing fill length alone is not
        # a second validity channel. The output must qualify at constant ratio.
        for fault in ("bar():child('seconds'):set_text('0,7 s')", "bar():set_y(489)",
                      "bar():child('fill'):set_w(15)", "bar():child('fill'):set_visible(false)"):
            with self.subTest(fault=fault):
                measured = evaluate(signal, self.stock, self.placement_trial('deploy.invalid', fault))
                self.assertEqual(measured['status'], 'loss')
                self.assertIn('repère propre', str(measured['issues']))

    def test_unrelated_or_invisible_changes_cannot_qualify_a_placement_cue(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        for key, point in (('deploy.gauge', 'deploy.invalid'), ('deploy.threshold', 'tap_bad.at')):
            signal = next(s for s in SIGNALS if s.id == key)
            for fault in ("bar():child('icon'):set_image('wrong')",
                          'f:set_color(Color(r<.5 and r+1e-8 or r-1e-8,g,b))',
                          'f:set_color(t:color())',
                          'f:set_color(Color(1,.3,.3)); f:set_alpha(.001)',
                          'f:set_color(Color(1,.3,.3)); f:set_position(1,1)'):
                with self.subTest(point=point, fault=fault):
                    result = evaluate(signal, self.stock, self.placement_trial(point, fault))
                    self.assertEqual(result['status'], 'loss')
                    self.assertIn(point, str(result['issues']))

    def test_tap_publications_and_terminal_prompts(self):
        for trace in (self.stock, self.mod):
            before, at, after = [trace['tap_bad.' + step] for step in ('before', 'at', 'after')]
            self.assertEqual(before['warning']['text'], 'APPUYER [H]')
            self.assertTrue(before['warning']['readable'])
            self.assertIs(at['received']['valid'], False)
            self.assertEqual(at['received']['text_id'], 'hud_int_press_cancel')
            self.assertEqual(at['published'], ['validity', 'width', 'prompt'])
            shown = at['warning'] if at['warning']['visible'] else at['prompt']
            self.assertEqual(shown['text'], 'RELÂCHER [H]')
            self.assertTrue(shown['readable'])
            self.assertEqual(after['published'], ['validity', 'width'])
            self.assertTrue(after['warning']['readable'])
            self.assertEqual(after['warning']['text'], 'RELÂCHER [H]')
            self.assertFalse(trace['tap_bad.cancel']['warning']['visible'])

    def test_tap_threshold_observes_last_writer_not_just_the_warning_callback(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        self.assertFalse(self.stock['tap_bad.at']['warning']['visible'])
        self.assertEqual(self.stock['tap_good.at']['prompt'], self.stock['tap_bad.at']['prompt'])
        self.assertNotEqual(self.stock['tap_good.at']['circle']['texture'],
                            self.stock['tap_bad.at']['circle']['texture'])
        signal = next(s for s in SIGNALS if s.id == 'deploy.threshold')

        at = 'tap_bad.at'
        good = self.placement_trial(at, 'f:set_color(Color(1,.3,.3))')
        self.assertEqual(evaluate(signal, self.stock, good)['status'], 'verified')
        bad = self.placement_trial(at)
        result = evaluate(signal, self.stock, bad)
        self.assertEqual(result['status'], 'loss')
        self.assertIn(at, str(result['issues']))
        self.assertEqual(evaluate(signal, {**self.stock, at: self.stock['tap_good.at']}, bad)['status'], 'uncovered')

        # A red release instruction on the ordinary Text must convey the same
        # information as the warning Text. A stale/hidden or duplicated hint cannot.
        colour = "local p=panel_double:child('progress_timer_text'); p:set_color(Color(1,.3,.3)); "
        same = self.placement_trial(at, colour)
        self.assertEqual(evaluate(signal, self.stock, same)['status'], 'verified')
        for fault in ("p:set_text('APPUYER [H]')", "p:set_visible(false)", "p:set_alpha(.001)",
                      "panel_double:child('progress_timer_invalid_text'):set_visible(true)"):
            with self.subTest(fault=fault):
                lost = evaluate(signal, self.stock, self.placement_trial(at, colour + fault))
                self.assertEqual(lost['status'], 'loss')
                self.assertIn(at, str(lost['issues']))

    def assert_detected(self, key, point, fault):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        signal = next(s for s in SIGNALS if s.id == key)
        # A witness qualifies the measurement, not the current candidate.
        # Positive regression assertions run independently of the CLI below.
        baseline = evaluate(signal, self.stock, self.mod)
        self.assertIn(baseline['status'], (signal.success, 'loss'), baseline)

        def break_one(vm, name):
            if point == name:
                vm.execute(fault)
        trial = self.injected(point, break_one)
        result = evaluate(signal, self.stock, trial)
        self.assertEqual(result['status'], 'loss', result)
        self.assertIn(point, str(result['issues']))

    def test_r12_supported_signals_keep_their_positive_controls(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        catalogue = {s.id: s for s in SIGNALS}
        for row in json.loads(R12.read_text('utf-8'))['signals']:
            if row['status'] in ('verified', 'native', 'intentional'):
                with self.subTest(signal=row['id']):
                    result = evaluate(catalogue[row['id']], self.stock, self.mod)
                    self.assertEqual(result['status'], row['status'], result['issues'])

    def test_withdrawing_one_live_primitive_is_detected_on_the_same_sample(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        # Sweep the detached observations, including the first and last instant
        # of every hold. Work from actual visible outputs, not the catalogue.
        # The witnesses below additionally inject faults on live Lua primitives.
        positive = {s.id: evaluate(s, self.stock, self.mod)['issues'] for s in SIGNALS}
        checked = set()
        for point, frame in self.mod.items():
            for name in ('bar', 'track', 'fill', 'seconds', 'icon', 'prompt', 'warning', 'cue', 'circle'):
                leaf = frame.get(name)
                if not leaf or not leaf['readable']:
                    continue
                with self.subTest(point=point, leaf=name):
                    hidden = dict(leaf, visible=False, readable=False)
                    trial = {**self.mod, point: {**frame, name: hidden}}
                    detected = []
                    for signal in SIGNALS:
                        if point in signal.points:
                            result = evaluate(signal, self.stock, trial)
                            detected.extend(i for i in result['issues'] if point in i and i not in positive[signal.id])
                    self.assertTrue(detected, (point, name))
                    checked.add(name)
        self.assertEqual(checked, {'bar', 'track', 'fill', 'seconds', 'icon', 'prompt', 'warning', 'cue', 'circle'})

    def test_other_channel_cannot_reappear_between_gestures_or_during_a_hold(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        for point, frame in self.mod.items():
            for name in ('other_prompt', 'other_warning'):
                with self.subTest(point=point, leaf=name):
                    self.assertIs(frame[name], False)
                    trial = {**self.mod, point: {**frame, name: True}}
                    issues = [i for s in SIGNALS if point in s.points
                              for i in evaluate(s, self.stock, trial)['issues']]
                    self.assertIn(point + '.autre canal', str(issues))

    def test_progress_checks_visible_extent_ink_and_icon_not_just_tuple(self):
        self.assert_detected('interaction.icons', 'drill.half', "bar():child('icon'):set_position(60,3)")
        self.assert_detected('interaction.icons', 'drill.start', "bar():child('icon'):set_position(270,3)")
        self.assert_detected('drill.prompt', 'drill.half', 'bar():set_y(440)')
        self.assert_detected('deploy.tap', 'fallback.handoff',
                             'manager._progress_timer._interact_circle._circle:set_y(440)')
        self.assert_detected('drill.progress', 'drill.half', "bar():child('fill'):set_w(5)")
        self.assert_detected('drill.progress', 'drill.last', "bar():child('seconds'):set_text('0,0 s')")
        self.assert_detected('drill.progress', 'drill.half', 'foundation:set_alpha(0)')
        self.assert_detected('drill.progress', 'drill.half', "bar():child('fill'):set_alpha(.001)")
        self.assert_detected('drill.prompt', 'drill.start', "panel_double:child('interact_text'):set_text('RÉPARER')")
        self.assert_detected('interaction.icons', 'deploy.start', "bar():child('icon'):set_image('wrong')")
        self.assert_detected('interaction.icons', 'deploy.start', "bar():child('icon'):set_alpha(.001)")
        self.assert_detected('deploy.progress', 'deploy.invalid',
                             "local t=bar():child('track'):color(); "
                             "bar():child('fill'):set_color(Color(t.r<.5 and t.r+1e-8 or t.r-1e-8,t.g,t.b))")
        self.assert_detected('deploy.progress', 'deploy.invalid', "bar():child('seconds'):set_w(5)")
        self.assert_detected('deploy.progress', 'tap_bad.before', "bar():child('fill'):set_visible(false)")
        self.assert_detected('deploy.progress', 'tap_good.at',
                             "panel_double:child('interact_invalid_text'):set_visible(true)")
        self.assert_detected('deploy.progress', 'tap_good.after', "bar():child('seconds'):set_visible(false)")
        self.assert_detected('interaction.icons', 'deploy.restored', "bar():child('icon'):set_visible(false)")
        self.assert_detected('drill.prompt', 'drill_release.half',
                             "panel_double:child('interact_text'):set_visible(false)")
        for fault in ("bar():child('seconds'):set_position(70,1)",
                      "bar():child('fill'):set_color(bar():child('track'):color())"):
            with self.subTest(fault=fault):
                self.assert_detected('deploy.progress', 'deploy.invalid', fault)
        self.assert_detected('deploy.tap', 'fallback.invalid',
                             "panel_double:child('progress_timer_invalid_text'):set_color(Color.white)")

    def test_clearance_uses_projected_ink_not_the_widget_or_its_hidden_twin(self):
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import evaluate
        signal = next(s for s in SIGNALS if s.id == 'deploy.warning')
        point = 'deploy.invalid'
        # The widget spans the viewport. Only the visible ink can cover a
        # neighbour. Make the leftmost bitmap touch its edge, then cross it.
        frame = self.mod[point]
        bar, icon, label = frame['bar'], frame['icon'], frame['warning']
        edge = label['x'] + label['ink'][2] - (icon['x'] - bar['x'])

        def move(vm, name):
            if name == point:
                vm.execute("bar():set_position(...); panel_double:child('progress_timer_text'):set_y(488)", x, y)

        for x, y, expected in ((bar['x'], label['y'], 'loss'), (edge - 1, label['y'], 'loss'),
                               (edge, label['y'], 'native'), (bar['x'], bar['y'], 'native')):
            with self.subTest(x=x, y=y):
                trial = self.injected(point, move)
                self.assertTrue(trial[point]['warning']['readable'] and trial[point]['track']['readable'])
                verdict = evaluate(signal, self.stock, trial)
                self.assertEqual(verdict['status'], expected, verdict['issues'])
                if expected == 'loss':
                    self.assertIn(point + '.chevauchement consigne', str(verdict['issues']))
                    self.assertEqual(evaluate(signal, trial, self.mod)['status'], 'uncovered')

    def test_chain_retains_prompts_and_gameplay_events(self):
        for trace in (self.stock, self.mod):
            self.assertTrue(trace['chain.drill']['prompt']['readable'])
            self.assertTrue(trace['chain.invalid']['warning']['readable'])
            self.assertFalse(trace['chain.restart']['warning']['visible'])
            self.assertTrue(trace['chain.done']['cue']['readable'])
            self.assertEqual(trace['chain.gone']['effects']['peers'], [
                [True, 8, False], [False, 0, True], [True, 2, False], [False, 0, False],
                [True, 2, False], [False, 0, True]])
        self.assertEqual(self.stock['chain.gone']['effects'], self.mod['chain.gone']['effects'])

    def test_same_hud_switches_actions_and_forgets_the_previous_channel(self):
        self.assert_detected('interaction.chain', 'chain.drill',
                             "panel_double:child('interact_text'):set_visible(false)")
        self.assert_detected('interaction.chain', 'chain.invalid',
                             "panel_double:child('interact_text'):set_visible(true)")
        self.assert_detected('interaction.chain', 'chain.restart',
                             "bar():child('icon'):set_image('guis/textures/pd2/hud_pickups')")
        self.assert_detected('interaction.chain', 'chain.gone', 'events.uses=2')

    def test_retirement_requires_preceding_writer_and_no_ghost(self):
        self.assert_detected('drill.cancel', 'drill_release.cancel', 'bar():set_visible(true)')
        self.assert_detected('deploy.cancel', 'deploy.cancel',
                             "panel_double:child('progress_timer_invalid_text'):set_visible(true)")
        self.assert_detected('drill.end', 'drill.fade', "foundation:child('kyohud_hold_end'):set_alpha(0)")
        self.assert_detected('deploy.end', 'deploy.gone', "foundation:child('kyohud_hold_end'):set_visible(true)")
        self.assert_detected('drill.end', 'drill.gone',
                             "panel_double:child('progress_timer_text'):set_visible(true)")
        self.assert_detected('drill.refusal', 'drill_refused.done', 'events.sequences=1')
        self.assert_detected('deploy.rejection', 'invalid_end.done', 'bar():set_visible(true)')

    def test_single_writer_on_handoff_disable_and_recovery(self):
        self.assert_detected('drill.handoff', 'drill_cancel.handoff',
                             "manager._hud_interaction._interact_circle:set_current(.5)")
        self.assert_detected('deploy.handoff', 'fallback.handoff',
                             "manager._progress_timer._interact_circle:set_image('active')")
        self.assert_detected('deploy.handoff', 'fallback.handoff',
                             'manager._progress_timer._interact_circle:set_alpha(.001)')
        self.assert_detected('deploy.handoff', 'fallback.recovered',
                             "HUDInteraction.show_interaction_bar(manager._progress_timer, 1.5, 2)")
        self.assert_detected('deploy.option', 'disabled.off',
                             'manager._progress_timer._interact_circle:set_visible(false)')

    def test_replayed_sounds_requests_and_sync_are_not_silent_successes(self):
        self.assert_detected('drill.audio', 'drill.done', "table.insert(events.sounds,'bar_drill_fix_finished')")
        self.assert_detected('drill.events', 'drill.gone', 'events.requests=2')
        self.assert_detected('drill.events', 'drill.done',
                             "managers.network:session():send_to_peers_synched('sync_interacted',drill,-2,'drill_jammed',1)")
        self.assert_detected('deploy.events', 'deploy.start', "events.ids[1]='drill_jammed'")
        self.assert_detected('deploy.events', 'deploy.cancel', 'table.insert(events.peers, {false,0,false})')
        self.assert_detected('deploy.events', 'fallback.handoff', 'events.uses=1')

    def test_references_resolve_to_the_exact_methods_and_refuse_stale_inputs(self):
        from unittest.mock import patch
        from hud_parity.interaction import SIGNALS
        from hud_parity.replay import Reference
        src = self.source
        for signal in SIGNALS:
            self.assertTrue(signal.sources)
            for symbol in signal.sources:
                where = src.location(symbol)
                self.assertEqual(where['symbol'], symbol)
                start, end = where['lines']
                lines = (src.checkout / where['file']).read_text('utf-8-sig').splitlines()
                self.assertIn(symbol.split('/')[-1], lines[start - 1])
                self.assertGreater(end, start)
        with self.assertRaisesRegex(ValueError, 'absent'):
            src.location('HUDInteraction:not_here')
        with patch('hud_parity.replay.PD2_REVISION', '0' * 40):
            with self.assertRaisesRegex(ValueError, 'obsolète'):
                Reference(src.checkout, Path(os.environ['BLT28']))
        with patch('hud_parity.replay.git', side_effect=[src.revision, ' M lib/managers/hud/hudinteraction.lua']):
            with self.assertRaisesRegex(ValueError, 'modifiée'):
                Reference(src.checkout, Path(os.environ['BLT28']))


class Catalogue(unittest.TestCase):
    def test_bundled_r12_reference_is_portable_and_identifies_known_losses(self):
        from hud_parity.report import snapshot
        self.assertTrue(R12.is_file())
        baseline = json.loads(R12.read_text('utf-8'))
        self.assertEqual(baseline, snapshot(baseline))
        self.assertNotIn('samples', baseline)
        self.assertNotIn(':/', json.dumps(baseline))
        self.assertEqual(baseline['context']['modified'], [])
        self.assertEqual(baseline['context']['kyohud'], 'c29e65c79cb5881745876d80bb73072652f35998')
        self.assertEqual(len(baseline['signals']), 23)
        self.assertEqual({s['id']: s['impact'] for s in baseline['signals'] if s['status'] == 'loss'},
                         {'deploy.threshold': 'P1', 'deploy.gauge': 'P2'})

    def test_numeric_zero_cannot_replace_false_in_nested_observations(self):
        from hud_parity.model import Evidence
        evidence = Evidence()
        evidence.expect('rpc', [[False, 0, False]], [[0, 0, False]])
        evidence.expect('timer', [0., 2.], [0, 2])
        self.assertEqual(len(evidence.issues), 1)
        self.assertIn('rpc', evidence.issues[0])

    def test_every_outcome_needs_an_explicit_contract(self):
        from dataclasses import replace
        from hud_parity.interaction import SIGNALS
        from hud_parity.model import LABELS, evaluate, validate
        validate(SIGNALS)
        first = SIGNALS[0]
        for broken in (replace(first, witness=''), replace(first, points=()), replace(first, sources=()),
                       replace(first, probe=None), replace(first, success='loss')):
            with self.assertRaises(ValueError):
                validate((broken,))
        with self.assertRaises(ValueError):
            validate((first, first))
        passive = {evaluate(s, {}, {})['status'] for s in SIGNALS if not s.probe}
        self.assertEqual(passive, {'uncovered', 'in_game'})
        self.assertEqual(set(LABELS), {'verified', 'native', 'loss', 'intentional', 'in_game', 'uncovered'})
        for row in SIGNALS:
            if row.probe:
                self.assertTrue(callable(getattr(InteractionReplay, row.witness)))
                self.assertEqual(evaluate(row, {}, {})['status'], 'uncovered')

    def test_bad_catalogue_is_an_incomplete_audit_not_an_uncaught_error(self):
        from unittest.mock import patch
        import audit_hud_parity as cli
        with patch.object(cli, 'SIGNALS', (cli.SIGNALS[0],) * 2):
            report = cli.audit()
        self.assertEqual(cli.exit_code(report), 2)
        self.assertIn('double', cli.markdown(report))

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_duplicate_and_uncatalogued_steps_cannot_disappear_from_the_audit(self):
        from unittest.mock import patch
        from hud_parity.replay import SCENES
        import audit_hud_parity as cli
        for label in ('gone', 'extra'):
            with self.subTest(label=label), patch.dict(SCENES, deploy=SCENES['deploy'] + ((label, ''),)):
                report = cli.audit()
                self.assertEqual(cli.exit_code(report), 2)
                self.assertIn('deploy.' + label, str(report['errors']))

    def test_cli_writes_an_inconclusive_report_without_external_sources(self):
        import tempfile
        from unittest.mock import patch
        import audit_hud_parity as cli
        with tempfile.TemporaryDirectory() as output, patch.dict(os.environ, {'KYOHUD_PD2_LUA': '', 'BLT28': ''}):
            with patch('builtins.print'):
                self.assertEqual(cli.main(['--output', output]), 2)
            data = json.loads((Path(output) / 'report.json').read_text('utf-8'))
            md = (Path(output) / 'report.md').read_text('utf-8')
            self.assertIn('KYOHUD_PD2_LUA', md)
            self.assertTrue(data['errors'])
            self.assertTrue(data['signals'])
            self.assertEqual({s['status'] for s in data['signals']}, {'uncovered'})
            self.assertNotIn('Perte confirmée : 0', md)

    def test_comparison_preserves_removed_rows_and_changes_without_a_new_status(self):
        from audit_hud_parity import compare, snapshot
        from copy import deepcopy
        context = {'kyohud': 'a' * 40, 'pd2': 'b' * 40, 'hooks_sha256': 'c' * 64, 'runtime_sha256': 'd' * 64}
        arms = ('vanilla', 'kyohud')
        report = {'schema': 1, 'context': context, 'errors': [], 'tests': {'test_label': 'ok'},
                  'samples': {arm: {'start': {'text': 'A'}} for arm in arms}, 'signals': [
                      {'id': name, 'status': 'native', 'impact': 'P1', 'issues': [],
                       'observations': {arm: {'text': 'A'} for arm in arms}, 'witness': 'test_label',
                       'points': ['start'], 'route': 'label', 'primitive': 'text', 'expected': 'A',
                       'scenario': {'block': 'test'}, 'sources': [{'symbol': 'show', 'file': 'test.lua',
                                                                'lines': [1, 2], 'revision': context['pd2']}]}
                       for name in ('same', 'removed', 'changed', 'regressed')]}
        prior = snapshot(report)
        changed = deepcopy(report)
        changed['signals'][1]['id'] = 'added'
        changed['signals'][2]['observations']['kyohud']['text'] = 'B'
        changed['signals'][3]['status'] = 'loss'
        changed['signals'][3]['issues'] = ['texte absent']
        delta = compare(changed, prior)
        self.assertEqual(delta, compare(changed, report))
        self.assertEqual(set(delta['changes']), {'added', 'removed', 'changed', 'regressed'})
        self.assertEqual(delta['changes']['regressed']['after'], 'loss')
        self.assertEqual(delta['changes']['removed']['after'], None)
        self.assertEqual(delta['changes']['added']['before'], None)
        shifted = deepcopy(report)
        shifted['signals'][0]['sources'][0]['lines'] = [4, 5]
        self.assertEqual(compare(shifted, prior)['changes'], {})
        shifted['signals'][0]['sources'][0]['symbol'] = 'different_writer'
        self.assertIn('same', compare(shifted, prior)['changes'])
        first = report['signals'][0]
        for field in context:
            broken = deepcopy(prior)
            del broken['context'][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                snapshot(broken)
        for invalid in ({}, dict(prior, schema=2), dict(prior, errors=['stale']), dict(report, signals=[]),
                        dict(prior, schema=True), dict(prior, context=dict(context, pd2='e' * 40)),
                        dict(prior, context=dict(context, hooks_sha256='e' * 64)),
                        dict(report, tests={'test_label': 'ignoré'}), dict(report, samples={'vanilla': {}}),
                        dict(report, signals=[dict(first, observations={'kyohud': {'text': 'A'}})]),
                        dict(report, signals=[dict(first, observations={'kyohud': {}, 'vanilla': {}})]),
                        dict(report, signals=[dict(first, status='loss')]),
                        dict(report, signals=[dict(first, sources=[])]),
                        dict(report, signals=[dict(first, sources=[dict(first['sources'][0], revision='e' * 40)])]),
                        dict(report, signals=[dict(first, points=['missing'])]),
                        dict(report, signals=[prior['signals'][0]]),
                        dict(report, signals=[dict(report['signals'][0], observations={})]),
                        dict(prior, signals=[dict(prior['signals'][0], status=[])]),
                        dict(prior, signals=prior['signals'] * 2), dict(prior, signals=[dict(prior['signals'][0], digest='')])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compare(changed, invalid)

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_invalid_lua_and_missing_witness_never_produce_a_green_report(self):
        from unittest.mock import patch
        from lupa.luajit21 import LuaError
        import audit_hud_parity as cli
        with patch('hud_parity.replay.boot', side_effect=LuaError('failed-to-load')):
            report = cli.audit()
            self.assertEqual(cli.exit_code(report), 2)
            self.assertIn('failed-to-load', str(report['errors']))
            self.assertEqual({s['status'] for s in report['signals']}, {'uncovered'})
        with patch('audit_hud_parity.witnesses', return_value={}):
            report = cli.audit()
            self.assertEqual(cli.exit_code(report), 2)
            self.assertEqual({r['status'] for r in report['signals'] if r['points']}, {'uncovered'})

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_incomplete_measurement_cannot_crash_the_error_report(self):
        from unittest.mock import patch
        import audit_hud_parity as cli
        from hud_parity.replay import replay

        def partial(ref, modded, **kwargs):
            trace = replay(ref, modded, **kwargs)
            if modded == target and not kwargs:
                if field:
                    del trace[point][leaf][field]
                else:
                    del trace[point][leaf]
            return trace

        # A leaf recorded as absent is evidence; a missing reading is not.
        for target, point, leaf, field in ((True, 'tap_bad.at', 'prompt', None),
                                           (False, 'tap_bad.before', 'track', None),
                                           (True, 'deploy.invalid', 'circle', None),
                                           (True, 'deploy.invalid', 'warning', 'ink'),
                                           (False, 'drill.half', 'circle', 'x')):
            with self.subTest(point=point, leaf=leaf, field=field), patch('hud_parity.replay.replay', side_effect=partial):
                report = cli.audit()
                self.assertEqual(cli.exit_code(report), 2)
                self.assertIn(leaf, str(report['errors']))
                self.assertIn('Audit incomplet', cli.markdown(report))
                with self.assertRaises(ValueError):
                    cli.snapshot(report)

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_real_render_loss_stays_comparable_without_disqualifying_unrelated_rows(self):
        from unittest.mock import patch
        import audit_hud_parity as cli
        from hud_parity.replay import replay

        def lost(ref, modded, **kwargs):
            original = kwargs.get('before_read')

            def hide(vm, name):
                if name == 'deploy.invalid':
                    vm.execute("panel_double:child('progress_timer_invalid_text'):set_visible(false)")
                if original:
                    original(vm, name)

            if modded:
                kwargs['before_read'] = hide
            return replay(ref, modded, **kwargs)

        # The regression must affect both the measurement and the witnesses.
        # Do not silently run the tests on a different, healthy HUD.
        with patch('hud_parity.replay.replay', side_effect=lost):
            report = cli.audit()
        self.assertEqual(report['errors'], [])
        self.assertEqual(cli.exit_code(report), 1)
        rows = {r['id']: r['status'] for r in cli.snapshot(report)['signals']}
        self.assertEqual(rows['deploy.warning'], 'loss')
        self.assertEqual(rows['drill.progress'], 'verified')

    @staticmethod
    def audit_candidate(changes):
        # Apply the same candidate to both the measurements and witness VMs,
        # before their own faults. Stop at each changed point to avoid spillover.
        from unittest.mock import patch
        import audit_hud_parity as cli
        from hud_parity.replay import replay

        def candidate(ref, modded, *, through=None, before_read=None):
            def apply(vm, name):
                if name == through and name in changes:
                    vm.execute(changes[name])
                if before_read:
                    before_read(vm, name)

            if not modded or through:
                return replay(ref, modded, through=through, before_read=apply if modded else before_read)
            trace = replay(ref, True)
            for point in changes:
                trace[point] = candidate(ref, True, through=point)[point]
            return trace

        with patch('hud_parity.replay.replay', side_effect=candidate):
            return cli.audit()

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_isolated_display_losses_do_not_invalidate_the_detector(self):
        import audit_hud_parity as cli
        report = self.audit_candidate({
            'chain.drill': "panel_double:child('interact_text'):set_visible(false)",
            'drill.half': "bar():child('icon'):set_position(270,3)",
            'fallback.handoff': 'manager._progress_timer._interact_circle._circle:set_y(440)',
            'tap_bad.at': "panel_double:child('progress_timer_text'):set_visible(false); "
                          "panel_double:child('progress_timer_invalid_text'):set_visible(false)",
            'deploy.invalid': 'bar():set_visible(false)',
        })
        self.assertEqual(cli.exit_code(report), 1, report['errors'])
        rows = {r['id']: r for r in report['signals']}
        for key, issue in (('interaction.chain', 'chain.drill.consigne lisible'),
                           ('interaction.icons', 'drill.half.chevauchement icône'),
                           ('deploy.tap', 'fallback.handoff.chevauchement consigne'),
                           ('deploy.threshold', 'tap_bad.at.consigne lisible'),
                           ('deploy.progress', 'deploy.invalid.barre'),
                           ('deploy.gauge', 'deploy.invalid.jauge')):
            self.assertEqual(rows[key]['status'], 'loss')
            self.assertIn(issue, str(rows[key]['issues']))
        self.assertEqual(rows['deploy.warning']['status'], 'native')
        self.assertTrue(cli.snapshot(report)['signals'])

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_isolated_positive_controls_leave_only_manual_cases_open(self):
        import audit_hud_parity as cli
        from hud_parity.replay import Reference, replay
        # Isolate each simulated cue from any real placement tint in the candidate.
        source = Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))
        trace = replay(source, modded=True)
        paired = {}
        for bad, good in (('deploy.invalid', 'deploy.valid'), ('tap_bad.at', 'tap_good.at')):
            paired[bad] = ''.join(
                f"bar():child('{leaf}'):set_color(Color({','.join(map(str, trace[good][leaf]['rgb']))})); "
                for leaf in ('fill', 'track'))
        fill = "bar():child('fill'):set_color(Color(1,.3,.3))"
        track = "bar():child('track'):set_color(Color(1,.3,.3))"
        warning = ("local a=panel_double:child('progress_timer_invalid_text'); "
                   "local p=panel_double:child('progress_timer_text'); "
                   "a:set_text(p:text()); p:set_visible(false); a:set_visible(true)")
        for cues in ({'deploy.invalid': fill, 'tap_bad.at': warning},
                     {'deploy.invalid': fill,
                      'tap_bad.at': "panel_double:child('progress_timer_text'):set_color(Color(1,.3,.3))"},
                     {'deploy.invalid': track, 'tap_bad.at': track}):
            with self.subTest(cues=cues):
                report = self.audit_candidate({
                    point: paired[point] + cue for point, cue in cues.items()
                })
                self.assertEqual(cli.exit_code(report), 0, report['errors'])
                self.assertEqual(report['counts']['loss'], 0)
                self.assertTrue(report['counts']['in_game'] and report['counts']['uncovered'])
                self.assertIn('Aucune perte établie', cli.markdown(report))

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_report_links_each_measurement_to_its_witness_and_revision(self):
        from audit_hud_parity import audit, markdown, snapshot, compare, exit_code
        from hud_parity.replay import PD2_REVISION
        from hud_parity.interaction import SIGNALS
        report = audit()
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['context']['pd2'], PD2_REVISION)
        self.assertEqual(len(report['context']['runtime_sha256']), 64)
        self.assertEqual(len(report['context']['relays']), 11)
        points = {p for s in SIGNALS for p in s.points}
        for arm in ('kyohud', 'vanilla'):
            self.assertEqual(set(report['samples'][arm]), points)
        self.assertEqual(len(report['signals']), len(SIGNALS))
        self.assertEqual(sum(report['counts'].values()), len(SIGNALS))
        self.assertEqual(compare(report, snapshot(report))['changes'], {})
        self.assertNotIn('function HUDInteraction:', json.dumps(report))
        text = markdown(report)
        for row in report['signals']:
            self.assertIn(row['id'], text)
            self.assertTrue(row['sources'][0]['lines'])
            if row['points']:
                self.assertTrue(row['witness'].startswith('test_hud_parity.InteractionReplay.test_'))
                self.assertEqual(report['tests'][row['witness']], 'ok')
                self.assertTrue(row['observations']['vanilla'])
                self.assertTrue(row['observations']['kyohud'])
        self.assertEqual(exit_code(report), 1 if report['counts']['loss'] else 0)
        self.assertIn('HUDInteraction:set_bar_valid', text)
        self.assertIn('deploy.gauge', text)
        self.assertIn('Diesel', text)
        self.assertIn('hud_progress_invalid', text)
        self.assertIn('RELÂCHER [H]', text)
        self.assertIn('tap_bad.at', text)
        self.assertIn('lua/hud/interaction.lua:', text)
        for arm, leaf in (('vanilla', 'track'), ('kyohud', 'circle')):
            raw = report['samples'][arm]['deploy.invalid']
            original = raw.pop(leaf)
            with self.subTest(arm=arm), self.assertRaisesRegex(ValueError, leaf):
                snapshot(report)
            raw[leaf] = original

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'local reference files')
    def test_reference_is_compact_comparable_and_never_rewritten(self):
        import tempfile
        from unittest.mock import patch
        import audit_hud_parity as cli
        with tempfile.TemporaryDirectory() as output, patch('builtins.print'):
            path = Path(output) / 'reference.json'
            args = ['--output', output, '--snapshot', str(path)]
            status = cli.main(args)
            self.assertIn(status, (0, 1))
            full = Path(output) / 'report.json'
            before = path.read_bytes()
            data = json.loads(full.read_text('utf-8'))
            self.assertEqual(cli.markdown(data), (full.parent / 'report.md').read_text('utf-8'))
            self.assertEqual(json.loads(before), cli.snapshot(data))
            self.assertNotIn('samples', json.loads(before))
            with patch('audit_hud_parity.audit', return_value=data):
                self.assertEqual(cli.main(args), 2)
                self.assertEqual(cli.main(['--output', output, '--compare', str(full)]), 2)
                self.assertEqual(cli.main(['--output', output, '--compare', str(path)]), status)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(json.loads(full.read_text('utf-8'))['comparison']['changes'], {})

            # A disappeared check is not a fix. The delta must remain readable
            # but this run cannot seed a baseline or exit successfully.
            prior = json.loads(before)
            prior['signals'].append(dict(prior['signals'][0], id='missing.proof', status='loss'))
            older = Path(output) / 'older.json'
            older.write_text(json.dumps(prior), 'utf-8')
            target = Path(output) / 'forbidden.json'
            with patch('audit_hud_parity.audit', return_value=data):
                self.assertEqual(cli.main(['--output', output, '--compare', str(older), '--snapshot', str(target)]), 2)
            self.assertFalse(target.exists())
            partial = json.loads(full.read_text('utf-8'))
            self.assertIn('missing.proof', str(partial['errors']))
            self.assertIsNone(partial['comparison']['changes']['missing.proof']['after'])

    def test_comparison_source_cannot_be_overwritten_through_a_second_name(self):
        import tempfile
        from unittest.mock import patch
        import audit_hud_parity as cli
        with tempfile.TemporaryDirectory() as output, patch('builtins.print'):
            prior = Path(output) / 'reference.json'
            prior.write_text('protected', 'utf-8')
            try:
                (Path(output) / 'report.json').hardlink_to(prior)
            except OSError as error:
                self.skipTest(f'Liens physiques non disponibles : {error}')
            with patch.dict(os.environ, {'KYOHUD_PD2_LUA': '', 'BLT28': ''}):
                self.assertEqual(cli.main(['--output', output, '--compare', str(prior)]), 2)
            self.assertEqual(prior.read_text('utf-8'), 'protected')
