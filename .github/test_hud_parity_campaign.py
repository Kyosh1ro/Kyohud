"""R13 — differential replays and negative controls for the opt-in campaign."""
import os
from pathlib import Path
import unittest

from hud_parity.model import evaluate, validate


SOURCES = os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28')


def reference():
    from hud_parity.replay import Reference
    return Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))


def stock_only(domain):
    # CLI witnesses must not require the candidate to be correct. Exact
    # candidate assertions and deliberate losses belong to regression tests.
    validate(domain.SIGNALS)
    return domain.replay(reference(), False)


def paired(domain):
    ref = reference()
    validate(domain.SIGNALS)
    return domain.replay(ref, False), domain.replay(ref, True)


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class PlayerReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from hud_parity import player
        cls.ref = reference()
        cls.player = player
        cls.stock = player.replay(cls.ref, False)

    def test_damage_keeps_a_live_clock_and_rescue_releases_it(self):
        validate(self.player.SIGNALS)
        mod = self.player.replay(self.ref, True)
        for role in ('host', 'client'):
            with self.subTest(role=role):
                trace = [mod[f'{role}.{key}'] for key in self.player.STEPS]
                self.assertEqual([f['time'] for f in trace], [26, 26, 25.999, 25, 25, 24, 24, None])
                self.assertEqual([f['state'] for f in trace], ['bleed_out'] + ['fatal'] * 6 + ['standard'])
                self.assertEqual([f['value'] for f in trace], ['26s', '26s', '26s', '25s', '25s', '24s', '24s', '1'])
                self.assertEqual([f['count'] for f in trace], ['1x'] * 7 + [None])
        for signal in self.player.SIGNALS:
            result = evaluate(signal, self.stock, mod)
            self.assertEqual(result['status'], signal.success, result['issues'])

    def test_clock_witness_rejects_bad_reference_and_lost_or_hidden_value(self):
        for role in ('host', 'client'):
            with self.subTest(role=role):
                point = role + '.fatal'
                self.assertEqual(self.stock[point]['time'], 25)
                self.assertTrue(self.stock[point]['timer'])
                self.assertFalse(self.stock[role + '.revive']['timer'])
                for name, field, fault in (('clock', 'time', None), ('overlay', 'timer', False)):
                    signal = next(s for s in self.player.SIGNALS if s.id == f'player.{name}.{role}')
                    wrong = self.stock | {point: self.stock[point] | {field: fault}}
                    row = evaluate(signal, wrong, self.stock)
                    self.assertEqual(row['status'], 'uncovered')
                    self.assertIn('vanilla · ' + point + '.' + field, row['issues'][0])

    def test_nonterminal_hit_and_lost_or_hidden_tile(self):
        mod = self.player.replay(self.ref, True)
        # Compare with an actual non-terminal hit, not a phase label injected in a VM.
        for client in (False, True):
            for modded in (False, True):
                vm = self.player.boot(self.ref, modded, client)
                vm.execute(self.player.STEPS['down'] + '; d:damage_simple({damage=d._bleed_out_health-1});s.frame(1)')
                no_fatal = self.player.frame(vm)
                self.assertEqual((no_fatal['state'], no_fatal['time']), ('bleed_out', 25))
                if modded:
                    self.assertEqual(no_fatal['value'], '25s')
        signal = next(s for s in self.player.SIGNALS if s.id == 'player.clock.host')
        point = 'host.down'
        for fault in ("_downs_text:set_text('--')", '_root:set_alpha(0)', '_downs_text:set_shape(30,215,1,20)'):
            vm = self.player.boot(self.ref, True, False)
            vm.execute(self.player.STEPS['down'])
            self.assertEqual(self.player.frame(vm)['value'], '26s')
            vm.execute('kyohud.hud.player.' + fault)
            broken = mod | {point: self.player.frame(vm)}
            self.assertNotEqual(broken[point]['value'], '26s')
            result = evaluate(signal, self.stock, broken)
            self.assertEqual(result['status'], 'loss')
            self.assertTrue(any(point + '.value' in issue for issue in result['issues']))


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class CustodyReplay(unittest.TestCase):
    def test_zero_offer_withdrawal_and_release_are_distinct(self):
        from hud_parity import custody
        stock = stock_only(custody)
        self.assertEqual(stock['auto.deadline']['time'], '00:00')
        self.assertEqual(stock['auto.deadline']['clocks'], 1)
        self.assertEqual(stock['trade.withdrawn']['offers'], 0)
        self.assertEqual(stock['trade.released']['spawns'], 1)
        self.assertEqual(stock['trade.released']['unit'], 102)

    def test_timers_and_offers_preserve_the_native_handoff(self):
        from hud_parity import custody
        stock, active = (custody.replay(None, arm) for arm in (False, True))
        validate(custody.SIGNALS)
        for signal, point, fault in zip(custody.SIGNALS, ('auto.deadline', 'trade.withdrawn'),
                                        ({'clocks': 0}, {'offers': 1}), strict=True):
            self.assertEqual(evaluate(signal, stock, active)['status'], 'native')
            broken = {point: active[point] | fault}
            self.assertEqual(evaluate(signal, stock | broken, active)['status'], 'uncovered')
            self.assertEqual(evaluate(signal, stock, active | broken)['status'], 'loss')


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class CrewReplay(unittest.TestCase):
    def test_unbound_order_zero_and_reused_peer_are_not_interchangeable(self):
        from hud_parity import crew
        stock = stock_only(crew)
        self.assertEqual(stock['peer.host.bound']['messages'], 'mugshot_health:nil:0.65,mugshot_armor:nil:0.8')
        self.assertEqual(stock['peer.client.bound']['messages'], 'mugshot_armor:nil:0.8,mugshot_health:nil:0.65')
        for role in ('host', 'client'):
            prefix = 'peer.' + role + '.'
            self.assertTrue(stock[prefix + 'zero']['messages'].endswith('teammate_health:2:0'))
            self.assertEqual(stock[prefix + 'late']['events'], 3)
            self.assertTrue(stock[prefix + 'late']['messages'].endswith('teammate_health:2:0.9,teammate_revives:2:3'))

    def test_replacement_does_not_inherit_the_first_occupant(self):
        from hud_parity import crew
        stock, mod = paired(crew)
        validate(crew.SIGNALS)
        for signal in crew.SIGNALS:
            self.assertEqual(evaluate(signal, stock, mod)['status'], 'verified')
            for key, fault in [('bound', {'armor': 0}), ('zero', {'unknown': True}),
                               ('late', {'health': .90}), ('left', {'name': 'Replacement'})]:
                point = signal.id + '.' + key
                broken = mod | {point: mod[point] | fault}
                self.assertEqual(evaluate(signal, stock, broken)['status'], 'loss', point)
            point = signal.id + '.late'
            broken = stock | {point: stock[point] | {'events': 2}}
            self.assertEqual(evaluate(signal, broken, mod)['status'], 'uncovered')


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class MissionReplay(unittest.TestCase):
    def test_stopped_time_pnr_and_end_frame_queue(self):
        from hud_parity import mission
        stock = stock_only(mission)
        self.assertEqual(stock['heist.load']['offset'], 3661)
        self.assertEqual(stock['heist.pnr']['pnr'], 55)
        self.assertEqual(stock['heist.pnr']['native'], '01:40')
        self.assertEqual(stock['heist.zero']['native'], '00:00')
        self.assertEqual(stock['notice.handoff']['pending'], 1)
        self.assertEqual(stock['notice.third']['sounds'], 'gate,hint_press,second,done')

    def test_clock_and_notice_failures_are_distinguishable(self):
        from hud_parity import mission
        stock, active = paired(mission)
        for signal in mission.SIGNALS:
            row = evaluate(signal, stock, active)
            self.assertEqual(row['status'], signal.success, row['issues'])
        clock, notices = mission.SIGNALS
        for point, fault in [('heist.load', {'owned': '01:02:41'}), ('heist.pnr', {'owned': '00:55'}),
                             ('heist.off', {'alpha': 0}), ('notice.handoff', {'pending': 0}),
                             ('notice.both', {'presses': 2}), ('notice.closed', {'done': 1})]:
            signal = clock if point.startswith('heist.') else notices
            bad = {point: active[point] | fault}
            self.assertEqual(evaluate(signal, stock, active | bad)['status'], 'loss', point)
        for signal, point, fault in [(clock, 'heist.zero', {'native': '00:01'}),
                                     (notices, 'notice.third', {'sounds': 'gate,hint_press'})]:
            broken = stock | {point: stock[point] | fault}
            self.assertEqual(evaluate(signal, broken, active)['status'], 'uncovered', point)


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class ObjectiveReplay(unittest.TestCase):
    def test_writer_and_registry_are_independent(self):
        from hud_parity import objectives
        stock = stock_only(objectives)
        for name, current, shown in (('down', 1, '4/5'), ('update', 1, '1/5'), ('back', 2, '3/5'),
                                     ('ascending', 0, '0/5'), ('regular', 1, '1/5'), ('end', 0, '5/5')):
            frame = stock['objective.' + name]
            self.assertTrue(frame['sticky'] and frame['native_visible'], name)
            self.assertEqual((frame['raw'], frame['native']), (current, shown), name)

    def test_candidate_keeps_the_native_writer_and_exposes_a_missing_counter(self):
        from hud_parity import objectives
        stock, active = paired(objectives)
        signal, = objectives.SIGNALS
        for key in ('ascending', 'regular', 'update', 'back', 'end'):
            point = 'objective.' + key
            self.assertTrue(stock[point]['native_visible'], point)
            self.assertTrue(active[point]['sticky'], point)
            # Keep the reference and a known-good earlier point independent
            # of the renderer under audit, even while measuring a loss.
            self.assertEqual(active[point]['native'], stock[point]['native'])
        key = 'objective.down'
        self.assertEqual(active[key]['owned'], '4/5')
        bad = {key: stock[key] | {'native': '1/5'}}
        self.assertEqual(evaluate(signal, stock | bad, active)['status'], 'uncovered')
        bad = {key: active[key] | {'owned': None}}
        self.assertEqual(evaluate(signal, stock, active | bad)['status'], 'loss')

    def test_the_counter_follows_each_publication_across_polls_and_reuse(self):
        from hud_parity import objectives
        stock, active = paired(objectives)
        for point, frame in stock.items():
            with self.subTest(point=point):
                self.assertEqual(active[point]['owned'], frame['native'] if point != 'objective.off' else None)
        row = evaluate(objectives.SIGNALS[0], stock, active)
        self.assertEqual(row['status'], 'verified', row['issues'])

    def test_partial_terminal_and_new_record_do_not_inherit_the_wrong_direction(self):
        from hud_parity import objectives
        from hud_parity.replay import Reference
        ref = Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))
        for total in (2, 3):
            with self.subTest(total=total):
                vm = objectives.boot(ref, True)
                vm.globals().total = total
                vm.execute("publish('activate',true,total);ticks(10);publish('complete',true)")
                self.assertEqual(vm.globals().observe()[2], f'{total-1}/{total}')
                for i in range(2, total + 1):
                    vm.execute("publish('complete',false)")
                    self.assertEqual(vm.globals().observe()[:3], (f'{i}/{total}', False, f'{i}/{total}'))
                vm.execute("ticks(26);publish('activate',false,3);publish('complete',false);ticks(10)")
                self.assertEqual(vm.globals().observe()[:3], ('1/3', False, '1/3'))
                # A different registry entry with the same id but no new callback
                # must use its *own* direction, including after a poll.
                vm.execute("""
                    local item={id='collect',text='Fresh',amount=5,current_amount=1,countdown=true,sub_objectives={}}
                    om._objectives.collect=item;om._active_objectives.collect=item;ticks(10)
                """)
                self.assertEqual(vm.globals().observe()[2], '4/5')


def controls(case, domain, losses, invalid):
    stock, active = paired(domain)
    for signal in domain.SIGNALS:
        row = evaluate(signal, stock, active)
        case.assertEqual(row['status'], signal.success, (signal.id, row['issues']))
    for faults, arm in ((losses, 'kyohud'), (invalid, 'vanilla')):
        for point, changes in faults.items():
            signal, = [s for s in domain.SIGNALS if point in s.points]
            source = active if arm == 'kyohud' else stock
            with case.subTest(id=signal.id, arm=arm, point=point):
                case.assertTrue(changes.keys() <= source[point].keys())
                bad = source | {point: source[point] | changes}
                if arm == 'kyohud':
                    result, status = evaluate(signal, stock, bad), 'loss'
                else:
                    result, status = evaluate(signal, bad, active), 'uncovered'
                case.assertEqual(result['status'], status, result['issues'])
                case.assertTrue(result['issues'])


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class CornerReplay(unittest.TestCase):
    def test_wave_vip_and_escape_are_independent(self):
        from hud_parity import assault
        stock = stock_only(assault)
        for role in ('host', 'client'):
            self.assertEqual([stock[f'wave.{role}.{step}']['hostages'] for step in ('start', 'capture', 'release')],
                             ['0', '7', '0'])
            self.assertEqual(stock[f'vip.{role}.strong']['damage'], .35)
            self.assertFalse(stock[f'vip.{role}.gone']['shield'])
        self.assertEqual([stock['escape.' + step]['stamp'] for step in ('in', 'cross', 'fraction', 'terminal')],
                         ['00:11', '00:11', '00:00', '00:00'])

    def test_assault_and_alert_changes_are_observable(self):
        from hud_parity import assault
        controls(self, assault, {
            'wave.client.capture': {'count': '0'}, 'wave.host.release': {'flashes': 3},
            'wave.host.end': {'wave': None}, 'vip.host.off': {'shield': False},
            'vip.client.strong': {'line': 'POLICE DAMAGE REDUCTION: 10%'}, 'vip.client.gone': {'sent': 1},
            'escape.cross': {'title': 'STAY IN THE ZONE'}, 'escape.fraction': {'title': 'POINT OF NO RETURN'},
            'escape.hide': {'leaf': False},
        }, {'wave.client.capture': {'hostages': '0'}, 'vip.host.strong': {'damage': .1},
            'escape.cross': {'stamp': '00:12'}})


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class DetectionReplay(unittest.TestCase):
    def test_native_arcs_messages_latches_and_rearm(self):
        from hud_parity import detection
        stock = stock_only(detection)
        self.assertEqual(stock['detect.host.high']['wire'], '1:64,1:191')
        self.assertEqual(stock['detect.client.numeric_full']['rings'], [1, 1])
        self.assertFalse(stock['detect.client.numeric_full']['confirmed'])
        self.assertFalse(stock['detect.clear.pair']['stock'])
        self.assertTrue(stock['detect.repeat.last']['confirmed'])
        self.assertEqual(stock['detect.repeat.last']['sounds'], 'hud_suspicion_start,hud_suspicion_discovered')

    def test_duplicate_meter_and_invalid_source_are_distinct(self):
        from hud_parity import detection
        stock, active = paired(detection)
        for signal, point, field, invalid in zip(detection.SIGNALS,
                ('detect.host.high', 'detect.client.numeric_full', 'detect.clear.pair', 'detect.repeat.last'),
                ('wire', 'source', 'stock', 'sounds'), ('', True, True, ''), strict=True):
            with self.subTest(point=point):
                bad = stock | {point: stock[point] | {field: invalid}}
                self.assertEqual(evaluate(signal, bad, active)['status'], 'uncovered')
                broken = active | {point: active[point] | {'copies': 1}}
                self.assertEqual(evaluate(signal, stock, broken)['status'], 'loss')

    def test_stealth_reentry_and_duplicate_confirmation(self):
        from hud_parity import detection
        controls(self, detection, {
            'detect.host.lower_remains': {'arms': [80, 80]}, 'detect.client.pending': {'text': '!'},
            'detect.client.detected': {'tint': 'orange'}, 'detect.clear.pair': {'text': '60%'},
            'detect.repeat.four': {'text': None}, 'detect.repeat.new': {'sounds': detection.START},
        }, {'detect.client.partial': {'rings': [None, .8]}})

    def test_last_frame_matches_the_original_at_gameplay_dt(self):
        from hud_parity import detection
        from hud_parity.replay import Reference
        ref = Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))
        for fps in (30, 60, 120):
            stock, active = (detection.boot(ref, arm, False) for arm in (False, True))
            for vm in (stock, active):
                vm.globals().dt = 1 / fps
                vm.execute('rpc:suspicion(2,255,s.sender)')
            frames = []
            for i in range(4*fps+6):
                with self.subTest(fps=fps, frame=i):
                    for vm in (stock, active):
                        vm.execute('s.frame(dt)')
                    visible = stock.eval('k.panel:visible()')
                    frames.append(visible)
                    self.assertEqual(active.eval('shown()'), visible)
                    self.assertFalse(active.eval('k.panel:visible()'))
                    self.assertEqual(active.eval('events()'), stock.eval('k.snapshot().sounds'))
            self.assertTrue(frames[0] and not frames[-1])


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class PagerReplay(unittest.TestCase):
    def test_radio_qualifies_the_reply_not_the_request(self):
        from hud_parity import pager
        stock = stock_only(pager)
        self.assertIsNone(stock['pager.last.request']['cue'])
        self.assertEqual(stock['pager.first.reply']['cue'], 101)
        self.assertEqual(stock['pager.last.reply']['cue'], 104)
        self.assertEqual(stock['pager.alarm.host']['alarms'], 1)
        self.assertEqual(stock['pager.alarm.host']['cue'], 201)

    def test_rewards_are_not_granted_on_request_or_replayed(self):
        from hud_parity import pager
        controls(self, pager, {
            'pager.last.request': {'score': 5}, 'pager.first.other': {'cards': 1},
            'pager.last.reply': {'amounts': 0}, 'pager.first.host': {'banners': 0},
            'pager.alarm.reply': {'cards': 1}, 'pager.last.duplicate': {'score': 10},
            'pager.first.expiry': {'cards': 1},
        }, {'pager.first.reply': {'cue': 104}, 'pager.alarm.host': {'alarms': 0}})


class Campaign(unittest.TestCase):
    def test_opt_in_marks_an_unavailable_source_incomplete(self):
        from unittest.mock import patch
        from audit_hud_parity import audit, exit_code
        with patch.dict(os.environ, KYOHUD_PD2_LUA='', BLT28=''):
            report = audit(campaign=True)
        self.assertEqual(exit_code(report), 2)
        self.assertIn('KYOHUD_PD2_LUA', str(report['errors']))

    def test_a_witness_is_an_exact_method_not_an_import_or_an_empty_suite(self):
        from hud_parity.campaign import witnesses
        ok = __name__ + '.Campaign.test_opt_in_marks_an_unavailable_source_incomplete'
        missing = __name__ + '.Campaign.test_not_a_witness'
        results = witnesses([ok, missing])
        self.assertEqual(results[ok], 'ok')
        self.assertNotEqual(results[missing], 'ok')
        self.assertEqual(set(results), {ok, missing})

    @unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
    def test_domain_lua_error_and_missing_witness_fail_closed(self):
        from unittest.mock import patch
        from lupa.luajit21 import LuaError
        import audit_hud_parity as cli
        from hud_parity import campaign, handoff

        with patch.object(campaign, 'DOMAINS', (handoff,)):
            with self.subTest(failure='lua'), patch.object(handoff, 'replay', side_effect=LuaError('lost-chat-surface')):
                report = cli.audit(campaign=True)
                self.assertEqual(cli.exit_code(report), 2)
                self.assertIn('lost-chat-surface', str(report['errors']))
                self.assertIn('Audit incomplet', cli.markdown(report))
                with self.assertRaises(ValueError):
                    cli.snapshot(report)
            with self.subTest(failure='missing'), patch.object(campaign, 'witnesses', return_value={}):
                report = cli.audit(campaign=True)
                self.assertEqual(cli.exit_code(report), 2)
                self.assertIn(handoff.WITNESS, str(report['errors']))
                rows = {s['id']: s for s in report['signals']}
                for signal in handoff.SIGNALS:
                    self.assertEqual(rows[signal.id]['status'], 'uncovered')
                with self.assertRaises(ValueError):
                    cli.snapshot(report)

    @unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
    def test_a_candidate_loss_does_not_disqualify_the_native_witness(self):
        # A fault in the candidate must not turn its native-only witness
        # into a regression failure, even when both use the same domain.
        from contextlib import ExitStack
        from unittest.mock import patch
        import audit_hud_parity as cli
        from hud_parity import campaign

        faults = {
            'host.down': {'value': '--'}, 'auto.deadline': {'clocks': 0},
            'peer.host.bound': {'armor': 0}, 'heist.load': {'owned': '01:02:41'},
            'objective.down': {'owned': None}, 'wave.client.capture': {'count': '0'},
            'detect.clear.pair': {'text': '60%'}, 'pager.last.reply': {'amounts': 0},
            'zone.wide.draft': {'clear': False}, 'combat.host.shots.dead': {'burst': '+2'},
            'life.host.down': {'score': ''}, 'chat.enter': {'wire': ''},
        }

        measured = []

        def candidate(replay):
            def run(ref, modded):
                trace = replay(ref, modded)
                if modded:
                    point, = faults.keys() & trace.keys()
                    measured.append(point)
                    trace[point].update(faults[point])
                return trace
            return run

        with ExitStack() as stack:
            for domain in campaign.DOMAINS:
                stack.enter_context(patch.object(domain, 'replay', candidate(domain.replay)))
            report = cli.audit(campaign=True)
        self.assertCountEqual(measured, faults)
        self.assertEqual(report['errors'], [])
        self.assertEqual(cli.exit_code(report), 1)
        self.assertEqual(set(report['tests'].values()), {'ok'})
        losses = {s['id'] for s in cli.snapshot(report)['signals'] if s['status'] == 'loss'}
        self.assertEqual(losses, {
            'player.clock.host', 'custody.auto', 'peer.host', 'mission.clock', 'objective.direction',
            'assault.wave', 'detect.clear', 'stealth.pager', 'zone.wide', 'combat.host.shots',
            'life.host', 'chat.relay',
        })

    @unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
    def test_real_joint_campaign_and_compact_reference(self):
        from audit_hud_parity import audit, exit_code, markdown, snapshot, compare
        from hud_parity.interaction import SIGNALS
        report = audit(campaign=True)
        self.assertEqual(report['errors'], [])
        self.assertEqual(exit_code(report), 0, [s['id'] for s in report['signals'] if s['status']=='loss'])
        self.assertEqual(report['context']['scope'], 'R13')
        ids = {s['id'] for s in report['signals']}
        self.assertTrue({s.id for s in SIGNALS} < ids)
        self.assertIn('player.clock.client', ids)
        self.assertEqual(set(report['tests'].values()), {'ok'})
        self.assertEqual(compare(report, snapshot(report))['changes'], {})
        self.assertIn('R13.2', markdown(report))
        del report['samples']['kyohud']['host.pause']['value']
        with self.assertRaises(ValueError):
            snapshot(report)
