"""R13.7 shared-space effects through live hooks, not a second placement solver."""
import os
import re
import unittest

from hud_parity import zones
from hud_parity.model import evaluate
from test_hud_parity_campaign import reference


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT required')
class ZoneReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = reference()
        cls.stock = zones.replay(cls.ref, False)

    def test_native_keyboard_and_page_are_required(self):
        for signal in zones.SIGNALS:
            with self.subTest(signal=signal.id):
                point = signal.id + '.draft'
                for field, wrong in (('editor', False), ('caption', False), ('draft', ''), ('circle', False)):
                    bad = self.stock | {point: self.stock[point] | {field: wrong}}
                    result = evaluate(signal, bad, self.stock)
                    self.assertEqual(result['status'], 'uncovered')
                    self.assertIn('vanilla · ' + point + '.' + field, result['issues'][0])
                self.assertTrue(self.stock[point]['editor'] and self.stock[point]['caption'])
                self.assertTrue(self.stock[point]['circle'])
                self.assertEqual(self.stock[point]['draft'], 'prêt '*9)

    def test_fixed_footer_across_chat_and_page_height(self):
        vm, _ = zones.boot(self.ref, True, (1920, 1080), 10, icon=32)
        vm.execute('''
            local k=kyohud
            local timer=k._buff_views[1].timer
            local y=timer:world_y()
            local function stable()
                local b=k._placement.buff_box
                assert(k._placement.fixed_buffs and timer:world_y()==y,'buff moved')
                assert(math.abs(b.bottom-k._placement.h+58)<.01,'row not bottom aligned')
            end
            stable();u.mission();c.step(.16,.16);stable()
            local q=check(short);local top=q:y()
            assert(k._subtitle_bounds.b<k._placement.buff_box.top)
            u.drama:play_subtitle('long',5);c.step(.06,.16);stable()
            local page=sm.__player.__previous_subtitle
            local function both()
                stable();assert(check(page:string())==q and q:y()==top,'first line moved')
                assert(k._subtitle_bounds.b>k._placement.buff_box.top,'second line not over buffs')
                assert(q:child('shade'):alpha()>.9,'weak contrast')
            end
            both();c.receive(long);c.step(.001);both()
            assert(managers.menu:toggle_chatinput());c.step(.25);both()
            c.key('esc');c.step(.25);both();c.step(10);c.step(1);both()
            u.toggle(false);c.step(.06);stable();assert(not k._subtitle_bounds)
        ''')

    def test_compressed_row_still_ends_at_the_footer(self):
        vm, _ = zones.boot(self.ref, True, (1920, 1080), 50)
        vm.execute('''
            local k=kyohud
            local function pinned()
                local timer=k._buff_views[1].timer
                assert(c.ink(timer) and k._placement.fixed_buffs)
                assert(math.abs(timer:world_y()+timer:h()-k._combat_root:world_y()-k._placement.h+58)<.01)
            end
            pinned();c.receive(long);c.step(.06);pinned()
            assert(managers.menu:toggle_chatinput());c.step(.25);pinned()
        ''')

    def test_hold_page_open_editor_and_last_fade(self):
        active = zones.replay(self.ref, True)
        for signal in zones.SIGNALS:
            with self.subTest(signal=signal.id):
                result = evaluate(signal, self.stock, active)
                self.assertEqual(result['status'], 'verified', result['issues'])
                point = signal.id + '.draft'
                broken = active | {point: active[point] | {'clear': False}}
                loss = evaluate(signal, self.stock, broken)
                self.assertEqual(loss['status'], 'loss')
                self.assertTrue(any(point + '.clear' in issue for issue in loss['issues']))

    def test_an_unreadable_or_offscreen_coordinate_is_not_a_stable_position(self):
        active = zones.replay(self.ref, True)
        signal = zones.SIGNALS[0]
        self.assertEqual(evaluate(signal, self.stock, active)['status'], 'verified')
        # A constant invalid Y must not verify against itself at rest or after the fade.
        for field in ('height', 'y', 'top', 'bottom'):
            for value in (None, False, 'unknown', float('nan'), float('inf')):
                with self.subTest(field=field, value=value):
                    trace = {p: active[p] | {field: value} for p in signal.points}
                    result = evaluate(signal, self.stock, trace)
                    self.assertEqual(result['status'], 'uncovered', result['issues'])
                    self.assertIn(signal.points[0] + '.' + field, result['issues'][0])
        point = signal.id + '.focus'
        for field in ('height', 'y', 'top', 'bottom'):
            bad = dict(active[point])
            del bad[field]
            result = evaluate(signal, self.stock, active | {point: bad})
            self.assertEqual(result['status'], 'uncovered', field)
            self.assertIn(point + '.' + field, result['issues'][0])
        missing_root = active | {point: active[point] | {'height': 0}}
        self.assertEqual(evaluate(signal, self.stock, missing_root)['status'], 'uncovered')
        for field, value in (('y', -1), ('y', 3000), ('top', -1), ('top', 3000), ('bottom', 0)):
            with self.subTest(field=field, value=value):
                trace = {p: active[p] | {field: value} for p in signal.points}
                result = evaluate(signal, self.stock, trace)
                self.assertEqual(result['status'], 'loss', result['issues'])
                self.assertIn(signal.points[0], result['issues'][0])

    def test_double_label_not_card_count_drives_edge_fit(self):
        for width, n, style, scale in ((3440, 6, 1, .95), (3440, 13, 2, 1), (5120, 6, 2, 1.05), (5120, 13, 1, 1)):
            with self.subTest(width=width, n=n, style=style):
                vm, _ = zones.boot(self.ref, True, (width, 1440), n, style=style, scale=scale, mode=1)
                vm.execute('''
                    local kh=kyohud
                    kh._buffs.a11.label_text='HP+'
                    c.step(.06)
                    local v=kh._buff_views
                    local function read()
                        local a,b=kh._subtitle_lane,kh._placement.buff_box
                        assert(kh._placement.fixed_buffs and b.top>a.t+28*(a.b-a.t)/52 and b.bottom<=kh._fixed_score.top,'lost lane')
                        assert(v.count==n and notice_gui.count_in(v[1].panel,'HP+')>0)
                        assert(notice_gui.count_in(kh._killfeed_row.panel,'Patrouille')==5)
                        c.check_footer()
                        return v[1].timer:world_y()
                    end
                    local y=read();mask();c.step(.001);assert(read()==y)
                    u.drama:play_subtitle('long',5);c.step(.003,.16);assert(read()==y)
                    for i=1,6 do c.step(.01);assert(read()==y) end
                    hud:hide_progress_timer_bar(false);hud:remove_progress_timer();c.step(.001);assert(read()==y)
                    u.toggle(false);c.step(.06);assert(read()==y)
                ''')

    def test_a_real_score_overlap_is_still_refused(self):
        vm, _ = zones.boot(self.ref, True, (1920, 1080), 6)
        vm.execute('''
            local kh=kyohud
            local old=kh.ClassicOffset
            local collide=false
            function kh:ClassicOffset(key,w,h,x,y,width,height,band,top)
                if key=='buffs' and collide then
                    -- Put the real fixed obstacle slightly inside the proposed
                    -- row. Every positive intersection must remain disqualifying.
                    self._fixed_score.top=top+height-.00001
                end
                return old(self,key,w,h,x,y,width,height,band,top)
            end
            c.step(.06);assert(kh._placement.fixed_buffs)
            collide=true;c.step(.06);assert(not kh._placement.fixed_buffs)
            collide=false;c.step(.06);assert(kh._placement.fixed_buffs)
        ''')

    def test_new_messages_expand_history_while_the_editor_is_already_open(self):
        for missing in ('', 'enable_subtitles', 'enable_buffs', 'enable_interaction_bar'):
            with self.subTest(disabled=missing):
                vm, _ = zones.boot(self.ref, True, (1920, 1080), 6)
                if missing:
                    vm.globals().settings[missing] = False
                    vm.execute('r:refresh_settings(hud);c.step(.06)')
                vm.execute('''
                    local kh=kyohud
                    assert(not kh.hud.chat.owner)
                    assert(managers.menu:toggle_chatinput());c.step(.06)
                    for i=1,3 do
                        c.receive(long);c.step(.001)
                        local state=c.snapshot()
                        assert(state.keyboard and state.focus and state.extra==0 and state.wire=='')
                        assert(kh._placement.chat_top==c.output():world_y(),'stale viewport')
                        c.step(.06)
                    end
                    assert(c.output():w()==300 and #c.foreign==0)
                    c.key('esc');c.step(.001);c.snapshot();c.step(.25);c.snapshot()
                    c.step(10);c.step(1)
                    assert(not kh.hud.chat.covers_dialogue and c.output():alpha()==0)
                    -- With no buffs, a lone pinned score skips collection. Check
                    -- the next effective placement, not the expired cache entry.
                    assert(not kh._placement.ready or not kh._placement.chat)
                    c.combat_event();c.step(.06);c.snapshot()
                    assert(kh._placement.ready and not kh._placement.chat)
                ''')

    def test_caption_and_pinned_score_bound_the_whole_live_row(self):
        # Read timer and value ink (including shadows), not only the solver box.
        for size in ((1024, 768), (1280, 1024), (1920, 1080), (3440, 1440), (5120, 1440)):
            for count in (6, 13):
                for icon in (32, 34, 40):
                    with self.subTest(size=size, count=count, icon=icon):
                        vm, _ = zones.boot(self.ref, True, size, count, icon=icon)
                        vm.execute("""
                            local k,g=kyohud,notice_gui
                            local function sample()
                                local v,p=k._buff_views,k._placement
                                local a,b=k._subtitle_lane, p.buff_box
                                local first_bottom=a.t+28*(a.b-a.t)/52
                                assert(p.ready and p.fixed_buffs and v.count==n)
                                local low,high=math.huge,0
                                for i=1,n do
                                    local cell=v[i]
                                    assert(g.count_in(cell.panel,'v'..i)>0 and c.ink(cell.timer))
                                    assert(c.ink(v.timed[i][6]) and cell.timer:world_y()==v[1].timer:world_y())
                                    c.walk(cell.panel,function(leaf)
                                        local ink=c.ink(leaf)
                                        if ink then
                                            low=math.min(low,ink[2]);high=math.max(high,ink[4])
                                        end
                                    end)
                                end
                                assert(low>first_bottom and high<=k._fixed_score.top,'painted overlap')
                                assert(b.top>first_bottom and b.bottom<=k._fixed_score.top,'reserved overlap')
                                c.check_footer()
                                return v[1].timer:world_y()
                            end
                            c.step(.06);local y=sample()
                            mask();c.step(.001);assert(sample()==y)
                            u.drama:play_subtitle('long',5);c.step(.003,.16)
                            assert(shown()~='' and sample()==y)
                            c.step(.06);assert(sample()==y)
                        """)

    def test_standard_chat_probe_is_bounded_and_does_not_read_the_draft(self):
        from test_hud_r12_chat import capture_scene, crowded_combat
        from test_kyodebug_focus import load, perf
        states = []
        for record in (False, True):
            vm = capture_scene(False, dialogue=True)
            if record:
                load(vm, 'zones')
            crowded_combat(vm, 2, 40, 6, objectives=False)
            vm.execute('''
                settings.enable_wide_chat=false;r:refresh_settings(hud);c.step(.06)
                c.receive(long);c.step(.06);assert(#lines==0 and clocks==0)
                assert(managers.menu:toggle_chatinput());c.step(.001)
                c.type_text('Brouillon privé');c.step(.005)
                for i=1,5 do c.step(.001) end
                c.receive(long);c.step(.001);c.step(.06)
            ''')
            states.append(dict(vm.globals().c.snapshot()))
            vm.execute('''
                c.key('esc');c.step(.25);c.step(21)
                local stop=clocks
                assert(managers.menu:toggle_chatinput());c.step(.06);assert(stop==clocks)
            ''')
            report = perf(vm)
            if not record:
                self.assertEqual(report, '')
        self.assertEqual(states[0], states[1])
        self.assertEqual(report.count('PERF SUMMARY'), 1)
        self.assertIn('triggers=zones stop=elapsed', report)
        phases = {name: int(n) for name, n in re.findall(r'phase=(\w+) n=(\d+)', report)}
        for key in ('chat_reserve', 'chat_dialogue', 'hold_buffs', 'feed_request', 'combat_offset', 'killfeed'):
            self.assertGreater(phases.get(key, 0), 0, key)
        self.assertGreater(phases['chat_dialogue'], phases['killfeed'])
        self.assertLessEqual(len(report.splitlines()), 50)
        self.assertNotIn('Brouillon privé', report)
        self.assertNotIn(zones.chat.stock.LONG, report)
