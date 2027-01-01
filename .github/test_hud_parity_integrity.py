"""An absent replay or witness response is not evidence of a HUD regression."""
import os
import unittest
from unittest.mock import patch

import audit_hud_parity as cli


class WitnessSelection(unittest.TestCase):
    def test_only_discoverable_test_methods_can_be_witnesses(self):
        from hud_parity.witnesses import run
        valid = 'test_hud_parity_campaign.Campaign.test_opt_in_marks_an_unavailable_source_incomplete'
        for suffix in ('Campaign.setUp', 'Campaign.tearDown', 'SOURCES', 'Campaign', 'Campaign.test_missing'):
            name = 'test_hud_parity_campaign.' + suffix
            with self.subTest(witness=name):
                self.assertEqual(run([valid, name]), {valid: 'ok', name: 'non exécuté'})


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT required')
class IncompleteAudit(unittest.TestCase):
    def incomplete(self, extended, detail):
        report = cli.audit(campaign=extended)
        self.assertEqual(cli.exit_code(report), 2)
        self.assertIn(detail, str(report['errors']))
        text = cli.markdown(report)
        self.assertIn('Audit incomplet', text)
        self.assertNotIn('Aucune perte établie', text)
        with self.assertRaises(ValueError):
            cli.snapshot(report)
        return report

    def test_missing_trace_identifies_the_replay_and_arm(self):
        from hud_parity import campaign, handoff, replay

        with patch.object(campaign, 'DOMAINS', (handoff,)):
            for extended, domain in ((False, replay), (True, handoff)):
                original = domain.replay
                for target, arm in ((False, 'vanilla'), (True, 'kyohud')):
                    def missing(ref, modded):
                        return None if modded == target else original(ref, modded)

                    with self.subTest(domain=domain.__name__, arm=arm), patch.object(domain, 'replay', missing):
                        self.incomplete(extended, 'handoff · ' + arm if extended else arm)

    def check_unqualified(self, report, affected):
        rows = {r['id']: r for r in report['signals'] if r['points']}
        expected = {s.id for s in affected if s.points}
        self.assertEqual({key for key, row in rows.items() if row['status'] == 'uncovered'}, expected)
        for key in rows.keys() - expected:
            self.assertEqual(report['tests'][rows[key]['witness']], 'ok')

    def test_missing_height_does_not_turn_other_zones_into_losses(self):
        from hud_parity import campaign, zones
        replay = zones.replay

        def partial(ref, modded):
            trace = replay(ref, modded)
            if modded:
                trace['zone.wide.focus']['height'] = None
            return trace

        with patch.object(campaign, 'DOMAINS', (zones,)), patch.object(zones, 'replay', partial):
            report = self.incomplete(True, 'zone.wide.focus.height')
        self.check_unqualified(report, [s for s in zones.SIGNALS if s.id == 'zone.wide'])
        self.assertEqual(report['counts']['loss'], 0)
        self.assertEqual(report['tests'][zones.WITNESS], 'ok')

    def test_nonfinite_sample_still_writes_an_incomplete_report_without_snapshot(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from hud_parity import campaign, replay, zones

        for extended, domain, point in ((False, replay, 'tap_bad.at'), (True, zones, 'zone.wide.focus')):
            original = domain.replay

            def partial(ref, modded, **kwargs):
                trace = original(ref, modded, **kwargs)
                if modded and not kwargs:
                    if extended:
                        trace[point]['height'] = float('nan')
                    else:
                        trace[point]['received']['current'] = float('inf')
                return trace

            with self.subTest(point=point), TemporaryDirectory() as output, patch('builtins.print'), \
                    patch.object(campaign, 'DOMAINS', (zones,)), patch.object(domain, 'replay', partial):
                folder = Path(output)
                target = folder / 'reference.json'
                args = ['--output', output, '--snapshot', str(target)]
                self.assertEqual(cli.main(args + (['--campaign'] if extended else [])), 2)
                self.assertFalse(target.exists())
                self.assertTrue((folder / 'report.json').is_file())
                data = json.loads((folder / 'report.json').read_text('utf-8'))
                self.assertIn('kyohud · ' + point, str(data['errors']))
                self.assertIn('Audit incomplet', (folder / 'report.md').read_text('utf-8'))
                with self.assertRaises(ValueError):
                    cli.snapshot(data)

    def test_absent_results_disqualify_only_the_affected_witnesses(self):
        from hud_parity import campaign, handoff

        with patch.object(campaign, 'DOMAINS', (handoff,)):
            for extended, runner in ((False, cli), (True, campaign)):
                with self.subTest(campaign=extended), patch.object(runner, 'witnesses', return_value=None):
                    report = self.incomplete(extended, handoff.WITNESS if extended else 'Témoin non validé')
                    self.check_unqualified(report, handoff.SIGNALS if extended else cli.SIGNALS)

    def test_failed_class_teardown_after_success_invalidates_the_audit(self):
        from hud_parity import campaign, handoff
        from test_hud_parity import InteractionReplay
        from test_hud_parity_lifecycle import ChatHandoff

        with patch.object(campaign, 'DOMAINS', (handoff,)):
            for extended, case in ((False, InteractionReplay), (True, ChatHandoff)):
                with self.subTest(case=case.__name__), patch.object(
                        case, 'tearDownClass', side_effect=ValueError('bad teardown')) as teardown:
                    report = self.incomplete(extended, 'hors méthode')
                    teardown.assert_called_once()
                    self.check_unqualified(report, handoff.SIGNALS if extended else cli.SIGNALS)

    def test_footer_reader_failure_is_not_a_hidden_crew(self):
        from lupa.luajit21 import LuaError
        from hud_parity import zones
        from test_hud_parity_campaign import reference

        vm, page = zones.boot(reference(), True, (3440, 1440), 13)
        self.assertTrue(zones.capture(vm, page, 'idle')['footer'])
        vm.execute('crew_root=kyohud.hud.crew._root;crew_root:set_visible(false)')
        self.assertIs(vm.globals().stage()[-2], False)
        with self.assertRaisesRegex(LuaError, 'crew lost'):
            vm.globals().c.check_footer()
        vm.execute('crew_root:set_visible(true)')
        self.assertIs(vm.globals().stage()[-2], True)
        for fault in ("error('footer reader unavailable')", 'return nil'):
            vm.execute('function c.check_footer() ' + fault + ' end')
            with self.subTest(fault=fault), self.assertRaisesRegex(LuaError, 'footer'):
                vm.globals().stage()

    def test_chat_readers_measure_an_overlap_not_an_error_message(self):
        from lupa.luajit21 import LuaError
        from hud_parity import handoff
        from test_hud_parity_campaign import reference

        vm = handoff.boot(reference(), True)
        vm.execute(handoff.STEPS['first'])
        readers = (vm.globals().chat_state, vm.globals().receiver)
        self.assertEqual([read()[0] for read in readers], [True, True])
        vm.execute('''
            local line=c.chat._lines[1][1]
            local root=kyohud.hud.runtime._root_panel
            cover=root:rect({name='opaque_cover',color=Color.white,w=10,h=8,
                x=line:world_x()-root:world_x()+3,y=line:world_y()-root:world_y()+4})
        ''')
        self.assertEqual([read()[0] for read in readers], [False, False])
        with self.assertRaisesRegex(LuaError, 'opaque_cover overlaps chat'):
            vm.globals().c.snapshot()
        vm.execute('cover:set_visible(false)')
        self.assertEqual([read()[0] for read in readers], [True, True])
        for fault in ("error('reader overlaps chat')", 'return {}'):
            vm.execute('function c.snapshot() ' + fault + ' end')
            for name, read in zip(('zones', 'handoff'), readers, strict=True):
                with self.subTest(reader=name, fault=fault), self.assertRaisesRegex(LuaError, 'chat'):
                    read()

    def test_pager_reader_failure_is_not_an_invisible_reward(self):
        from lupa.luajit21 import LuaError
        from hud_parity import pager
        from test_hud_parity_campaign import reference

        vm = pager.boot(reference(), True, True, 'first')
        self.assertEqual(pager.sample(vm, True, 'request()', .2)['cards'], 1)
        vm.execute("card=assert(label('Pager answered')).parent;opacity=card.alpha;card:set_alpha(0)")
        self.assertEqual(vm.globals().surface()[:2], (0, 1))
        with self.assertRaises(LuaError):
            vm.execute("visible(label('Pager answered'))")
        vm.execute('card:set_alpha(opacity)')
        self.assertEqual(vm.globals().surface()[:2], (1, 1))
        for fault in ("error('pager reader unavailable')", 'return nil'):
            vm.execute('function visible() ' + fault + ' end')
            with self.subTest(fault=fault), self.assertRaisesRegex(LuaError, 'pager'):
                vm.globals().surface()
