"""R13.9 — compare native effects and painted output at session boundaries."""
from itertools import product
import os
import unittest

from hud_parity import handoff, lifecycle, zones
from hud_parity.model import evaluate
from test_hud_parity_campaign import reference


SOURCES = os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28')


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class LifecycleReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = reference()
        cls.stock = lifecycle.replay(cls.ref, False)

    def test_stock_clocks_and_manager_boundaries(self):
        for signal in lifecycle.SIGNALS:
            with self.subTest(signal=signal.id):
                point = signal.id + '.down'
                for field in ('events', 'down', 'unpaused', 'timer', 'swan'):
                    broken = self.stock | {point: self.stock[point] | {field: 0}}
                    row = evaluate(signal, broken, self.stock)
                    self.assertEqual(row['status'], 'uncovered', field)
                    self.assertIn('vanilla · ' + point + '.' + field, row['issues'][0])
                self.assertEqual(self.stock[point]['timer'], 30)
                self.assertEqual(self.stock[signal.id + '.lobby']['destroyed'], 1)
                self.assertEqual(self.stock[signal.id + '.heist']['loads'], 16)

    def test_no_reset_on_reload_or_resize_no_carry_over_between_heists(self):
        active = lifecycle.replay(self.ref, True)
        for signal in lifecycle.SIGNALS:
            row = evaluate(signal, self.stock, active)
            self.assertEqual(row['status'], 'verified', row['issues'])
            for key, fault in (('record_off', {'score': ''}), ('total_off', {'score': '+3'}),
                               ('disabled', {'cards': 'stale'}), ('loaded', {'saved': []}),
                               ('switch', {'cards': ''}), ('down', {'family': 2}), ('short', {'combo': 0}),
                               ('resize', {'faults': 'clipped'}), ('back', {'bound': False}),
                               ('reload', {'blood': False}), ('third', {'score': '+1'}),
                               ('restart', {'dedup': True}), ('lobby', {'medal': 'stale'}),
                               ('heist', {'enemies': 1}), ('last', {'medal': ''})):
                point = signal.id + '.' + key
                with self.subTest(point=point):
                    broken = active | {point: active[point] | fault}
                    result = evaluate(signal, self.stock, broken)
                    self.assertEqual(result['status'], 'loss', result['issues'])
                    self.assertTrue(any(point + '.' + next(iter(fault)) in x for x in result['issues']))

    def test_language_is_not_selected_by_the_network_role_or_killfeed_mode(self):
        for host, language, mode in product((False, True), (2, 3), (1, 2)):
            if (host, language, mode) in lifecycle.CASES.values():
                continue
            vm = lifecycle.boot(self.ref, True, host, language, mode)
            for key in lifecycle.STEPS:
                with self.subTest(host=host, language=language, mode=mode, step=key):
                    observation = lifecycle.run(vm, True, key, mode)
                    expected = lifecycle.native(key, host) | lifecycle.display(key, language, mode)
                    self.assertEqual(observation, expected)

    def test_hud_scale_and_format_keep_the_editor_prompt_and_low_row_readable(self):
        formats = ((1920, 1080), (1280, 800), (3440, 1440), (5120, 1440))
        for size, scale, style, wide in product(formats, (.95, 1.05), (1, 2), (False, True)):
            with self.subTest(size=size, scale=scale, style=style, wide=wide):
                vm, page = zones.boot(self.ref, True, size, 13, scale=scale, style=style, wide=wide, mode=3-style)
                self.assertEqual(vm.eval('r._layout.scale'), scale)
                for key in zones.STEPS:
                    row = zones.capture(vm, page, key)
                    if key == 'idle':
                        initial = row['y']
                    self.assertTrue(row['clear'] and row['footer'] and row['label'], key)
                    self.assertEqual((row['values'], row['slots'], row['totals']), (13, 13, 2), key)
                    if key != 'idle':
                        self.assertEqual(row['prompt'], 'MASQUE [K]', key)
                        self.assertTrue(row['bar'] and not row['circle'], key)
                    if key not in ('idle', 'mask'):
                        self.assertTrue(row['caption'], key)
                        top = vm.eval('fade():world_y()')
                        if key == 'page':
                            first_line = top
                        self.assertEqual(top, first_line, key)
                    if key in ('idle', 'faded'):
                        self.assertFalse(row['buff_overlap'], key)
                    self.assertTrue(row['fixed'] and row['between'], key)
                    self.assertEqual(row['y'], initial, key)
                    if key in ('focus', 'draft', 'open'):
                        self.assertTrue(row['editor'] and row['reserved'], key)
                        self.assertEqual(row['width'], 380 if wide else 300, key)


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class ChatHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = reference()
        cls.stock = handoff.replay(cls.ref, False)

    def test_stock_receiver_keeps_the_draft_and_sends_once(self):
        for signal in handoff.SIGNALS:
            prefix = signal.points[0].split('.')[0] + '.'
            for key in ('late', 'foreign', 'returned', 'refresh'):
                point = prefix + key
                with self.subTest(point=point):
                    self.assertEqual(self.stock[point]['draft'], 'Prêt côté cour.')
                    self.assertTrue(self.stock[point]['clear'])
                    self.assertEqual(self.stock[point]['calls'], 1)
                    self.assertEqual(self.stock[point]['foreign'], key in ('late', 'foreign'))
                    bad = {point: self.stock[point] | {'focus': False}}
                    row = evaluate(signal, self.stock | bad, self.stock)
                    self.assertEqual(row['status'], 'uncovered')
                    self.assertIn('vanilla · ' + point + '.focus', row['issues'][0])
            self.assertEqual(self.stock[prefix + 'enter']['wire'], '1:send_chat_message:1:Prêt côté cour.')
            self.assertEqual(self.stock[prefix + 'fade']['wire'], self.stock[prefix + 'enter']['wire'])

    def test_late_instance_writer_yields_and_recovers_without_replacing_chat(self):
        active = handoff.replay(self.ref, True)
        for signal in handoff.SIGNALS:
            prefix = signal.points[0].split('.')[0] + '.'
            for key in ('late', 'foreign', 'returned', 'refresh'):
                point = prefix + key
                self.assertEqual(active[point]['calls'], 1)
                self.assertEqual(active[point]['foreign'], key in ('late', 'foreign'))
            self.assertEqual(active[prefix + 'enter']['wire'], self.stock[prefix + 'enter']['wire'])
            self.assertEqual(active[prefix + 'first']['width'], 380 if signal.id == 'chat.relay' else 300)
            self.assertEqual(active[prefix + 'release']['width'], 300)
            wrong_width = 300 if signal.id == 'chat.relay' else 380
            with self.subTest(signal=signal.id):
                result = evaluate(signal, self.stock, active)
                self.assertEqual(result['status'], 'verified', result['issues'])
                for key, fault in (('late', {'clear': False}), ('foreign', {'calls': 2}),
                                   ('returned', {'owner': True}), ('refresh', {'width': wrong_width}),
                                   ('enter', {'wire': ''}), ('rebuilt', {'same': False}), ('fade', {'seen': True})):
                    point = prefix + key
                    broken = {point: active[point] | fault}
                    self.assertEqual(evaluate(signal, self.stock, active | broken)['status'], 'loss', point)

    def test_standard_reservation_requires_a_stock_surface_even_if_the_writer_leaves(self):
        vm = handoff.boot(self.ref, True, wide=False)
        vm.execute("""
            local m=kyohud.hud.chat
            c.receive(long);c.step(.25);c.snapshot()
            local output=c.output();local scroll=output:child('scroll_panel')
            assert(kyohud._placement.chat and not m.owner and output:w()==300)
            claim();local foreign=c.chat._layout_output_panel
            output:set_w(380);scroll:set_w(380);c.step(.06)
            assert(not kyohud._placement.chat and c.chat._layout_output_panel==foreign)
            detach();c.step(.06)
            assert(not kyohud._placement.chat,'a foreign wide viewport was trusted')
            wide(true);assert(not m.owner and not rawget(c.chat,'_layout_output_panel'))
            c.receive(long);c.step(.06);c.snapshot()
            assert(output:w()==300 and not m.owner and kyohud._placement.chat)
        """)

    def test_handoff_during_refresh_before_the_next_message(self):
        for restore in ('nil', 'previous'):
            with self.subTest(restore=restore):
                vm = handoff.boot(self.ref, True)
                vm.globals().keep = restore == 'previous'
                vm.execute("""
                    local m=kyohud.hud.chat
                    c.receive(long);c.step(.25)
                    local previous=rawget(c.chat,'_layout_output_panel')
                    local out=c.output()
                    assert(m.owner==c.chat and out:w()==380 and previous)
                    claim();local writer=c.chat._layout_output_panel
                    wide(true)
                    assert(not m.owner and not m.view and not m.output,'stale writer on refresh')
                    assert(writer==c.chat._layout_output_panel and out:w()==380)
                    c.step(.001);c.snapshot();assert(kyohud._placement.chat)
                    c.receive(long);c.step(.001);c.snapshot()
                    assert(out:w()==300 and writer==c.chat._layout_output_panel)
                    detach()
                    if keep then c.chat._layout_output_panel=previous end
                    wide(true);c.step(.06);c.snapshot()
                    assert(m.owner==c.chat and c.output()==out and out:w()==380)
                    wide(false);c.step(.06);c.snapshot()
                    assert(not m.owner and out:w()==300 and not rawget(c.chat,'_layout_output_panel'))
                    assert(#c.foreign==0 and #s.mod_writes==0 and #c.wire==0 and #c.chat._lines==2)
                """)

    def test_toggle_while_displaced_keeps_the_existing_history_clear_until_handback(self):
        # No delivery after the takeover: the previous wide lines are still painted.
        for step, saved in product((False, True), (False, True)):
            with self.subTest(update_before_toggle=step, saved=saved):
                vm, _ = zones.boot(self.ref, True, (1280, 800), 13, style=1, mode=1, wide=True)
                vm.execute(handoff.RECEIVER)
                vm.globals().step_first, vm.globals().saved = step, saved
                vm.execute("""
                    local m=kyohud.hud.chat
                    local out,prev=c.output(),rawget(c.chat,'_layout_output_panel')
                    c.receive(long);c.receive(long);c.step(.25)
                    assert(managers.menu:toggle_chatinput());c.step(.25);c.type_text(message)
                    local before=c.snapshot()
                    assert(before.last_rows==4 and before.keyboard and m.owner==c.chat)
                    claim();local foreign=c.chat._layout_output_panel
                    if step_first then c.step(.001) end
                    wide(false);c.step(.06)
                    local during=c.snapshot()
                    assert(not m.owner and c.chat._layout_output_panel==foreign and out:w()==380)
                    assert(during.draft==message and during.history==before.history and kyohud._placement.chat)
                    detach()
                    if saved then c.chat._layout_output_panel=prev end
                    c.step(.001);c.snapshot()
                    wide(true);c.step(.06);c.snapshot()
                    assert(m.owner==c.chat and out==c.output() and out:w()==380)
                    wide(false);c.step(.06);local after=c.snapshot()
                    assert(not m.owner and not rawget(c.chat,'_layout_output_panel'))
                    assert(out:w()==300 and after.last_rows==5 and after.history==before.history)
                    assert(after.draft==message and after.keyboard and #c.wire==0 and #c.foreign==0)
                """)

    def test_disabled_refresh_after_handback_restores_only_the_previous_viewport(self):
        for saved in (False, True):
            with self.subTest(saved=saved):
                vm = handoff.boot(self.ref, True)
                vm.globals().saved = saved
                vm.execute("""
                    local m=kyohud.hud.chat
                    c.receive(long);c.step(.25)
                    local prev,out=c.chat._layout_output_panel,c.output()
                    local before=c.snapshot()
                    assert(m.owner==c.chat and out:w()==380 and before.last_rows==4)
                    claim();local foreign=c.chat._layout_output_panel
                    wide(false);wide(false)
                    assert(out:w()==380 and c.chat._layout_output_panel==foreign)
                    detach()
                    if saved then c.chat._layout_output_panel=prev end
                    wide(false);c.step(.06)
                    assert(out==c.output() and out:w()==300,'wide lines stranded after handback')
                    local after=c.snapshot()
                    assert(not m.owner and not rawget(c.chat,'_layout_output_panel'))
                    assert(after.last_rows==5 and after.history==before.history and kyohud._placement.chat)
                    assert(#c.foreign==0 and #s.mod_writes==0 and #c.wire==0)
                """)

    def test_chat_recovers_on_focus_loss_without_combat_widgets(self):
        vm = handoff.boot(self.ref, True)
        vm.execute("""
            local m=kyohud.hud.chat
            settings.enable_killfeed=false;settings.enable_buffs=false;wide(true);c.step(.06)
            c.receive(long);c.step(.25);assert(managers.menu:toggle_chatinput());c.step(.25)
            c.type_text(message);local before=c.snapshot()
            assert(m.owner==c.chat and before.last_rows==4 and before.draft==message)
            claim();local foreign=c.chat._layout_output_panel
            c.receive(long);c.step(.001)
            assert(c.output():w()==300 and c.chat._layout_output_panel==foreign)
            assert(not m.owner,'stale layout owner with combat off')
            detach();c.receive(long);c.step(.001)
            assert(c.snapshot().draft==message and c.output():w()==300)
            c.key('esc');c.step(.25);local after=c.snapshot()
            assert(m.owner==c.chat and c.output():w()==380 and after.last_rows==4)
            assert(not after.keyboard and after.history==after.access_history and #c.wire==0)
        """)

    def test_scoped_yield_probe_counts_transitions_not_frames_or_messages(self):
        from test_hud_r12_chat import capture_scene, crowded_combat
        from test_kyodebug_focus import perf
        states = []
        for capture in (False, True):
            vm = capture_scene(capture, dialogue=True)
            crowded_combat(vm, 1, 40, 13, objectives=False)
            vm.execute(handoff.RECEIVER)
            vm.execute("""
                c.receive(long);c.step(.25);assert(#lines==0 and clocks==0)
                local chat=kyohud.hud.chat
                local before=chat._yield_layout
                assert(managers.menu:toggle_chatinput());c.step(.25);c.type_text(message)
                claim();c.receive(long);c.step(.001)
                for i=1,5 do c.step(.001) end
                wide(true);c.step(.06);detach();c.receive(long);c.step(.001)
                wide(true);c.step(.06);c.key('enter');c.step(.25)
                c.step(21);assert(before==chat._yield_layout)
                local stopped=clocks;wide(false);c.step(.06)
                c.receive(first);c.step(.25);assert(stopped==clocks)
            """)
            states.append(dict(vm.globals().c.snapshot()))
            report = perf(vm)
            if not capture:
                self.assertEqual(report, '')
        self.assertEqual(states[0], states[1])
        self.assertEqual(report.count('PERF SUMMARY'), 1)
        self.assertIn('triggers=chat stop=elapsed', report)
        self.assertIn('phase=chat_yield n=1 valid=1 ', report)
        self.assertLessEqual(report.count('PERF PHASE'), 48)
        for text in ('Prêt côté cour.', 'Éclaireur', 'Récupérez les dossiers'):
            self.assertNotIn(text, report)

    def test_foreign_wide_lines_need_an_unbroken_kyohud_layout(self):
        # Same receiver, same output panel. A mod can produce the same width
        # before our first reflow, or after it replaced our earlier layout.
        cases = ((False, None, True), (True, None, True), (True, 300, True),
                 (True, 350, True), (True, 350, False))
        for prior, between, deliver in cases:
            with self.subTest(prior=prior, intervening_width=between, deliver=deliver):
                vm = handoff.boot(self.ref, True)
                g = vm.globals()
                g.prior, g.between, g.deliver = prior, between, deliver
                vm.execute("""
                    local m,out=kyohud.hud.chat,c.output()
                    assert(m.owner==c.chat and out:w()==300)
                    if prior then c.receive(long);c.step(.25);assert(out:w()==380) end
                    claim();local foreign=c.chat._layout_output_panel
                    local function paint(width)
                        c.chat._output_width=width
                        if deliver then c.receive(long) else c.chat:_layout_output_panel() end
                        c.chat._output_width=300
                        c.step(.06);assert(c.output()==out and out:w()==width)
                        assert(not m.owner and c.chat._layout_output_panel==foreign)
                    end
                    if between then paint(between) end
                    paint(380)
                    local line=c.chat._lines[#c.chat._lines][1]
                    assert(line:number_of_lines()==4 and not kyohud._placement.chat,'foreign width accepted')
                    detach();wide(false);c.step(.06)
                    assert(out:w()==380 and line:number_of_lines()==4,'foreign layout rewritten')
                    wide(true);assert(not m.owner and not rawget(c.chat,'_layout_output_panel'))
                    c.receive(long);c.step(.06);c.snapshot()
                    assert(out:w()==300 and line:number_of_lines()==5 and kyohud._placement.chat)
                    wide(true);c.step(.06);c.snapshot()
                    assert(m.owner==c.chat and out:w()==380 and line:number_of_lines()==4)
                    assert(#c.foreign==0 and #s.mod_writes==0 and #c.wire==0)
                """)

    def test_live_foundation_toggle_does_not_orphan_displaced_lines(self):
        for detach_first, step in product((False, True), (False, True)):
            with self.subTest(detach_before_remount=detach_first, update_before_unmount=step):
                vm, _ = zones.boot(self.ref, True, (1280, 800), 13, style=1, mode=1, wide=True)
                vm.execute(handoff.RECEIVER)
                vm.globals().detach_first, vm.globals().step_first = detach_first, step
                vm.execute("""
                    local m,out=kyohud.hud.chat,c.output()
                    c.receive(long);c.receive(long);c.step(.25)
                    assert(managers.menu:toggle_chatinput());c.step(.25);c.type_text(message)
                    local history=c.snapshot().history
                    assert(m.owner==c.chat and out:w()==380)
                    claim();local foreign=c.chat._layout_output_panel
                    if step_first then c.step(.001) end
                    settings.enable_hud_foundation=false;r:refresh_settings(hud);c.step(.06)
                    assert(not r._mounted and not m.owner and not m.covers_dialogue)
                    assert(c.chat._layout_output_panel==foreign and out:w()==380)
                    if detach_first then detach() end
                    settings.enable_hud_foundation=true;r:refresh_settings(hud);c.step(.06)
                    assert(r._mounted and out==c.output() and kyohud._buff_views.count==13)
                    local live=c.snapshot()
                    assert(live.history==history and live.draft==message and live.keyboard)
                    assert(kyohud._placement.chat and out:w()==380)
                    if not detach_first then
                        assert(not m.owner and c.chat._layout_output_panel==foreign)
                        detach();wide(true)
                    end
                    assert(m.owner==c.chat)
                    wide(false);c.step(.06);assert(out:w()==300 and c.snapshot().last_rows==5)
                    assert(#c.foreign==0 and #s.mod_writes==0 and #c.wire==0)
                """)

    def test_returned_writer_waits_for_the_reader_to_leave_scrolled_history(self):
        for saved in (False, True):
            with self.subTest(saved=saved):
                vm = handoff.boot(self.ref, True)
                vm.globals().saved = saved
                vm.execute("""
                    local m,prev=kyohud.hud.chat,c.chat._layout_output_panel
                    c.receive(long);c.step(.25);claim();for i=1,5 do c.receive(long) end;c.step(.25)
                    assert(managers.menu:toggle_chatinput());c.step(.25);c.key('up');c.step(.01)
                    local out=c.output();local scroll=out:child('scroll_panel');local top=scroll:top()
                    local before=c.snapshot();assert(before.down and before.up and scroll:bottom()>out:h())
                    detach();if saved then c.chat._layout_output_panel=prev end
                    wide(true);c.step(.01);local during=c.snapshot()
                    assert(not m.owner and out:w()==300 and scroll:top()==top and during.shown==before.shown)
                    c.key('esc');c.step(.25);local after=c.snapshot()
                    assert(m.owner==c.chat and out:w()==380 and after.last_rows==4 and after.history==before.history)
                    assert(scroll:bottom()==out:h() and #c.foreign==0 and #c.wire==0)
                """)

    def test_destroy_forgets_the_displaced_receiver_without_reflow(self):
        for stage in ('before_update', 'suspended', 'saved', 'rebuilt'):
            with self.subTest(stage=stage):
                vm = handoff.boot(self.ref, True)
                vm.globals().stage = stage
                vm.execute("""
                    local m,out,original=kyohud.hud.chat,c.output(),c.chat
                    local prev=rawget(original,'_layout_output_panel')
                    c.receive(long);c.step(.25);assert(out:w()==380 and m.owner==original)
                    claim();local foreign=rawget(original,'_layout_output_panel')
                    if stage~='before_update' then c.step(.001) end
                    if stage=='suspended' then settings.enable_hud_foundation=false;r:refresh_settings(hud) end
                    if stage=='saved' then detach();original._layout_output_panel=prev end
                    local reads,w=0,out.w
                    out.w=function(...) reads=reads+1;return w(...) end
                    if stage=='rebuilt' then
                        hud:_create_hud_chat();c.chat=hud._hud_chat;c.receive(long);c.step(.25)
                        assert(m.owner==c.chat and not m.stock_chat and not m.yielded_output)
                        assert(out~=c.output() and c.output():w()==380 and c.snapshot().last_rows==4)
                    end
                    hud:destroy();hud:destroy()
                    assert(not m.owner and not m.view and not m.output and not m.stock_chat)
                    assert(not m.stock_output and not m.yielded_output and not m.wide_tail)
                    local writer=rawget(original,'_layout_output_panel')
                    if stage=='saved' then assert(writer==nil) else assert(writer==foreign) end
                    assert(reads==0 and #c.foreign==0 and #s.mod_writes==0 and #c.wire==0)
                """)

    def test_foreign_geometry_cannot_be_accepted_as_our_layout(self):
        vm = handoff.boot(self.ref, True)
        vm.execute("""
            local m=kyohud.hud.chat
            c.receive(long);c.step(.25);c.snapshot()
            local output=c.output();local scroll=output:child('scroll_panel')
            claim();local foreign=c.chat._layout_output_panel
            output:set_w(350);scroll:set_w(350)
            wide(true);c.step(.06)
            assert(not m.owner and c.chat._layout_output_panel==foreign and output:w()==350)
            assert(not kyohud._placement.chat,'unsupported viewport was trusted')
            detach();wide(true);c.step(.06)
            assert(not m.owner and not rawget(c.chat,'_layout_output_panel') and output:w()==350)
            c.receive(long);c.step(.06);c.snapshot();assert(output:w()==300 and kyohud._placement.chat)
            wide(true);c.step(.06);c.snapshot();assert(m.owner==c.chat and output:w()==380)
        """)
