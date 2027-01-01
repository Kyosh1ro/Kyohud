"""R13.8 — keep attribution, native effects and visible combat ink independent."""
from itertools import product
import os
from pathlib import Path
import unittest

from hud_parity.model import evaluate, validate
from test_hud_parity_campaign import SOURCES, controls


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class CombatReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from hud_parity import combat
        from hud_parity.replay import Reference
        cls.ref = Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))
        cls.combat = combat

    def test_native_delivery_and_display_are_independent(self):
        # The CLI must still be able to report a loss when a mod leaf goes missing.
        c = self.combat
        validate(c.SIGNALS)
        stock = c.replay(self.ref, False)
        for sig in c.SIGNALS:
            with self.subTest(signal=sig.id):
                for point in sig.points:
                    _, role, family, key = point.split('.')
                    self.assertEqual(stock[point], c.publications(family, key, role == 'host'))
                self.assertEqual(evaluate(sig, stock, stock)['status'], 'uncovered')

    def test_negative_witnesses_and_independent_losses(self):
        controls(self, self.combat, {
            'combat.host.shots.graze': {'cards': 'Cop|+1'},
            'combat.host.shots.first': {'cards': 'Cop|+1'},
            'combat.host.shots.dead': {'burst': '+2'},
            'combat.host.shots.six': {'cards': 'Fbi vet|+2'},
            'combat.host.shots.spray': {'emblem': 'test/pd2_kill'},
            'combat.client.shots.weapon': {'medal': ''},
            'combat.client.shots.three': {'banner': 'DOUBLE KILL'},
            'combat.client.shots.no_combo': {'progress': 1},
            'combat.client.shots.clear': {'multiplier': '×6'},
            'combat.host.mixed.remote': {'sentries': 1},
            'combat.host.mixed.reject': {'enemies': 1},
            'combat.host.mixed.penalty': {'penalty_color': ''},
            'combat.client.mixed.local': {'family': 1},
            'combat.client.mixed.duplicate': {'combo': 1},
            'combat.client.mixed.repeat': {'burst': '-49'},
            'combat.client.mixed.fade': {'total_color': ''},
            'combat.client.mixed.clear': {'score': 'TOTAL SCORE|BEST|-24|-24'},
        }, {
            'combat.host.shots.first': {'notices': 0},
            'combat.host.mixed.hurt': {'unregister': 1},
            'combat.client.shots.dead': {'deaths': 2},
            'combat.client.mixed.reject': {'health': 0},
        })

    def test_both_painters_on_both_roles_in_both_styles(self):
        c = self.combat
        for host, mode, style, family in product((False, True), (1, 2), (1, 2), c.STEPS):
            with self.subTest(host=host, mode=mode, style=style, family=family):
                vm = c.boot(self.ref, True, host, mode=mode, style=style)
                for key, (action, dt, _) in c.STEPS[family].items():
                    actual = c.advance(vm, True, action, dt)
                    want = c.publications(family, key, host) | c.paint(family, key, mode, style)
                    self.assertEqual(actual, want, key)

    def test_synced_player_bullet_enters_only_after_validation(self):
        c = self.combat
        for host in (False, True):
            reports = []
            for modded in (False, True):
                vm = c.boot(self.ref, modded, host)
                frames = []
                for act in ("receive_bullet('player',false)", 'receive_bullet(nil,true)', 'receive_bullet(nil,true)'):
                    frames.append(c.advance(vm, modded, act, .1))
                reports.append(frames)
            stock, measured = reports
            for i, orig in enumerate(stock):
                self.assertEqual({k: measured[i][k] for k in orig}, orig)
                n = int(i > 0)
                self.assertEqual((orig['notices'], orig['deaths'], orig['all'], orig['wire'], orig['health']),
                                 (n, n, n, 1, 0 if n else 100))
                self.assertEqual(measured[i]['cards'], 'test/pd2_kill|Cop|+1' if n else '')
                self.assertEqual(measured[i]['medal'], 'FIRST BLOOD' if n else '')
                self.assertEqual((measured[i]['family'], measured[i]['combo']), (n, n))

    def test_same_kill_count_but_distinct_medal_icons_and_lifetimes(self):
        c = self.combat
        for host, mode in ((True, 1), (False, 2)):
            with self.subTest(host=host):
                vm = c.boot(self.ref, True, host, mode=mode)
                for n in range(1, 51):
                    row = c.advance(vm, True, "receive_bullet('local',true)", .08)
                    self.assertEqual((row['sentries'], row['enemies'], row['deaths']), (n, n, n))
                    self.assertEqual((row['notices'], row['combo'], row['family'], row['faults']), (0, 0, 0, ''))
                    if n < 50:
                        self.assertEqual((row['medal'], row['emblem']), ('', ''))
                self.assertEqual(row['score'], 'TOTAL SCORE|BEST|+50|+50')
                self.assertEqual(row['medal'], '50 KILLS')
                self.assertEqual(row['emblem'], 'guis/dlcs/deep/textures/pd2/pre_planning/preplan_icon_types')
                if mode == 2:
                    self.assertEqual(row['multiplier'], c.SKULL + '50')
                second = c.advance(vm, True, '', 1.72)
                self.assertEqual((second['medal'], second['emblem']), ('50 KILLS', 'test/equipment_sentry'))
                end = c.advance(vm, True, '', 1.81)
                self.assertEqual((end['medal'], end['emblem'], end['burst']), ('', '', '+50'))
                self.assertEqual(c.advance(vm, True, '', 1.5)['burst'], '')

    def test_hidden_parent_and_zero_width_are_not_readable(self):
        vm = self.combat.boot(self.ref, True, True)
        shot = self.combat.advance(vm, True, "shoot('cop',true)", .10)
        self.assertEqual(shot['cards'], 'test/pd2_kill|Cop|+1')
        for mutation in ('p.parent.alpha=0', 'p.parent.visible=false', 'p.alpha=0'):
            vm.execute("local p=assert(label('Cop'));" + mutation)
            self.assertNotIn('Cop', self.combat.observe(vm, True)['cards'])
            vm.execute("local p=label('Cop');p.parent.alpha=1;p.parent.visible=true;p.alpha=1")
            self.assertEqual(self.combat.observe(vm, True)['cards'], shot['cards'])
        vm.execute("label('Cop').width=0")
        self.assertIn('outside:Cop', self.combat.observe(vm, True)['faults'])
