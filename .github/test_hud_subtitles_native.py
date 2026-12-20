"""P2: desktop subtitles beside a live combat HUD. No sound bank, Diesel font or compositor.

With KYOHUD_PD2_LUA, the real producers, setting callback, sequence player, overlay
and workspace layouts own the result. Without it, exercise GUI witnesses and owned placement only.
"""
import json
import unittest
from itertools import product

import hud_notice_fixture as fixture
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel

HUD = 'lib/managers/hudmanager'
MENU = 'lib/managers/menumanager'
SUB = 'core/lib/managers/subtitle/coresubtitle'
FULL = ('core/lib/utils/coreclass', 'core/lib/utils/coreevent', 'core/lib/managers/coreguidatamanager',
        SUB+'sequence', SUB+'sequenceplayer', SUB+'presenter', SUB+'manager', 'lib/tweak_data/subtitletweakdata',
        'lib/units/dramaext', 'lib/managers/voicebriefingmanager', 'lib/managers/mission/elementdialogue')
METHODS = {
    HUD: 'HUDManager:_setup_workspaces HUDManager:workspace HUDManager:alive HUDManager:script '
         'HUDManager:update HUDManager:layout HUDManager:resolution_changed HUDManager:_additional_layout',
    MENU: 'MenuManager:subtitle_changed MenuCallbackHandler:toggle_subtitle',
    'lib/managers/usermanager': 'GenericUserManager:setup_setting GenericUserManager:get_clone_value '
        'GenericUserManager:get_default_setting GenericUserManager:get_setting GenericUserManager:set_setting '
        'GenericUserManager:add_setting_changed_callback GenericUserManager:has_setting_changed',
    'core/lib/managers/viewport/coreviewportmanager': 'ViewportManager:add_resolution_changed_func '
        'ViewportManager:remove_resolution_changed_func ViewportManager:resolution_changed ViewportManager:get_safe_rect_pixels',
    'core/lib/setups/coresetup': 'CoreSetup:__update',
    'core/lib/utils/corestring': 'string.trim',
    'core/lib/utils/coretable': 'table.inject table.collect table.insert_sorted',
    'lib/managers/dialogmanager': 'DialogManager:queue_dialog DialogManager:_play_dialog DialogManager:_stop_dialog '
        'DialogManager:finished DialogManager:_call_done_callback DialogManager:quit_dialog',
}
CONTEXTS = (MENU, 'lib/managers/playermanager', 'lib/units/beings/player/playerdamage',
            'lib/managers/hud/hudteammate', *FULL, *METHODS, HUD+'pd2')
HOSTS = ('hud_notice_gui.lua', 'text_chat_gui.lua', 'subtitle_gui.lua', 'subtitle_host.lua')
SHORT = 'Par ici !'
NEXT = 'La porte est ouverte.'
# Distinct words across batches: missing/repeated/reordered pages cannot pass by counting them.
LONG = ('Rendez-vous à la réception pour récupérer les dossiers de la première équipe. '
        'Les archives contiennent aussi le registre des visiteurs et les notes de la réunion. '
        'Avant de rejoindre la sortie, vérifiez le numéro de chaque boîte et prévenez vos collègues. '
        'Le dernier véhicule attendra près de la cour intérieure, juste après le vieux portail.')
PORTABLE = (('visible', 'u.fixture_text(short); u.frame(.125)'), ('hidden', 'u.surface:hide(); u.frame(.125)'))


def injection(body):
    return "Hooks:PostHook(HUDManager,'update','InjectedSubtitleFault',function() " \
           "local p=u.box and u.box:child('label'); if p and p:text()~='' and not u.fault then " \
           "u.fault=true; " + body + ' end end)'


FLASH = injection('local a=p:alpha(); p:set_alpha(0); p:set_alpha(a)')
COPY = injection("s.full.panel:text({name='other',text=p:text(),w=220,h=28})")
COVER = injection("local r=u.rows_on_screen(p,u.ws)[1]; local ws=hud._workspace; "
                  "s.full.panel:rect({name='opaque_cover',color=Color.white,w=6,h=4,"
                  "x=(r[1]+r[3])/(2*ws.scale)-ws.x/ws.scale,y=(r[2]+2-ws.y)/ws.scale})")


def boot(mod, chunks, size, scale, client, fault):
    def configure(vm):
        g = vm.globals()
        g.short, g.second, g.long_line = SHORT, NEXT, LONG
        g.hud_strings = vm.table_from(json.loads(fixture.downed.read(fixture.downed.ROOT / 'loc/french.json')))
        g.u.setup(*size, client)
        if mod:
            g.kyohud.settings = None  # load ky_options' actual defaults, not the partial roster settings

    vm = fixture.scene(HOSTS, chunks, mod=mod, contexts=CONTEXTS, before_mod=configure, fault=fault)
    if mod:
        vm.globals().kyohud.settings.hud_scale = scale
    vm.execute('u.mount(); hud:init_finalize(); u.frame(.125); u.combat(); u.frame(.125)')
    return vm


def feed_y(vm):
    return vm.execute("local y; c.walk(notice_gui.combat(),function(p) if p._kind=='text' and p:text()=='Patrouille' "
                      "then y=p:world_y() end end); return assert(y)")


class DesktopSubtitleTests(unittest.TestCase):
    def compare(self, steps, chunks=None, *, size=(1920, 1080), scale=1, client=False, fault=None):
        runs = []
        for mod in (False, True):
            vm = boot(mod, chunks, size, scale, client, fault if mod else None)
            u, s, g = vm.globals().u, vm.globals().s, vm.globals().notice_gui
            frames = {}
            for name, action in steps:
                before, start = g.draws, s.time
                vm.execute(action, name='@subtitles/' + name)
                state = dict(u.snapshot().items())
                self.assertFalse(list(u.foreign.values()) + list(s.mod_writes.values()), 'foreign write to subtitles')
                self.assertEqual(state.pop('copies'), 0, name + ': extra visible subtitle')
                hits = state.pop('overlap')
                self.assertEqual(hits, '', name + ': HUD intersects subtitle ink: ' + hits)
                if mod:
                    if s.time > start:
                        self.assertGreater(g.draws, before, name + ': no combat redraw')
                    self.assertEqual(s.card_health(), '75%')
                    self.assertEqual(g.count_in(vm.globals().notice_gui.combat(), 'Patrouille'), 1, name)
                frames[name] = state
            runs.append((frames, list(u.native.values())))
        self.assertEqual(runs[0][0], runs[1][0], 'native subtitle output differs')
        self.assertEqual(runs[0][1], runs[1][1], 'native subtitle writes differ')
        return runs[0][0]

    def test_portable_populated_overlay_and_fault_witnesses(self):
        t = self.compare(PORTABLE, size=(1024, 768))
        self.assertEqual((t['visible']['shown'], t['hidden']['shown']), (SHORT, ''))
        for fault, reason in ((FLASH, 'foreign write'), (COPY, 'extra visible subtitle'), (COVER, 'opaque_cover')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(PORTABLE, size=(1024, 768), fault=fault)

    def test_buff_only_layout_follows_subtitles_even_on_throttled_frames(self):
        vm = boot(True, None, (1024, 768), 1, False, None)
        vm.execute("""
            local kh=kyohud
            kh.settings.enable_killfeed=false
            kh.settings.enable_buffs=true
            kh.settings.buff_position_y,kh.settings.buff_position_x=70,50
            kh:add_buff('a',{texture='a'},nil,nil,true,false,'+10%'); u.frame(.06)
            local cell=assert(kh._buff_views[1]).panel
            local idle,draws=cell:y(),notice_gui.draws
            local p=u.box:child('label'); p:set_h(535+p:font_size())
            u.fixture_text(short); u.frame(.001)
            assert(cell:y()<idle and notice_gui.draws==draws+1,'subtitle did not move retained buff')
            local shifted=cell:y(); u.frame(.06)
            assert(cell:y()==shifted and kh._buff_views[1].panel==cell,'placement drift')
            u.surface:hide(); u.frame(.001)
            assert(cell:y()==idle and notice_gui.count_in(notice_gui.combat(),'+10%')==2) -- face + shadow
        """)

    def test_replacement_presenter_uses_classic_projection_without_stock_events(self):
        vm = boot(True, None, (1024, 768), 1, False, None)
        idle = feed_y(vm)
        vm.globals().row = idle
        vm.execute("""
            local sm=managers.subtitle
            function sm:presenter() return self.__presenter end
            local p=u.box:child('label'); p:set_h(row+p:font_size())
            sm.__presenter={__ws=u.ws,__subtitle_panel=u.box}
            u.fixture_text(short); u.frame(.06); u.frame(.2)
        """)
        self.assertNotEqual(feed_y(vm), idle)
        self.assertEqual(vm.globals().u.snapshot().overlap, '')
        vm.execute("u.fixture_text(''); u.frame(.06); u.frame(.2)")
        self.assertEqual(feed_y(vm), idle)
        vm.execute('managers.subtitle.__presenter=u.surface; u.fixture_text(short); u.frame(.001)')
        self.assertNotEqual(feed_y(vm), idle)
        vm.execute("managers.gui_data._workspace_configuration[u.ws:key()].workspace_object='world'; "
                   'u.surface:_on_resolution_changed(); u.frame(.001)')
        self.assertEqual(feed_y(vm), idle, 'never reproject a rejected stock workspace')

    def test_portable_visible_feed_yields_only_to_projectable_screen_ink(self):
        vm = boot(True, None, (1024, 768), 1, False, None)
        idle = feed_y(vm)
        vm.globals().row = idle
        vm.execute("local p=u.box:child('label'); p:set_h(row+p:font_size()); u.fixture_text(short)")
        self.assertIn('Patrouille', vm.globals().u.snapshot().overlap, 'control before any HUD update')
        vm.execute('u.frame(.001)')
        shifted = feed_y(vm)
        self.assertNotEqual(shifted, idle)
        self.assertEqual(vm.globals().u.snapshot().overlap, '')
        vm.execute("cfg=managers.gui_data._workspace_configuration[u.ws:key()]; cfg.workspace_object='world'; "
                   'u.surface:_on_resolution_changed(); u.frame(.001)')
        self.assertEqual(feed_y(vm), idle)
        vm.execute("cfg.workspace_object='screen'; u.surface:_on_resolution_changed(); u.frame(.001)")
        self.assertEqual(feed_y(vm), shifted)
        vm.execute('u.surface:hide(); u.frame(.001)')
        self.assertEqual(feed_y(vm), idle)
        self.assertEqual(list(vm.globals().u.foreign.values()), [])

    def test_original_mission_marker_uses_animation_delta_and_native_minimum(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        steps = (('queued', 'u.mission(); u.frame(.125)'),
                 ('marker', "u.marker('next'); u.frame(.125,.25)"), ('frozen', 'u.frame(.75,0)'),
                 ('last', 'u.frame(.125,1.6875)'), ('expired', 'u.frame(.125,.0625)'),
                 ('new', "u.marker('short'); u.frame(.125)"), ('end', 'u.finish(); u.frame(.125)'))
        for client in (False, True):
            with self.subTest(client=client):
                t = self.compare(steps, chunks, client=client)
                self.assertEqual([t[n]['shown'] for n, _ in steps], [SHORT, NEXT, NEXT, NEXT, '', SHORT, ''])
                self.assertEqual(t['frozen']['animation'], t['marker']['animation'])
                self.assertFalse(t['expired']['playing'])
                self.assertEqual((t['end']['enabled'], t['end']['done']), (False, 1))

    def test_original_preference_gates_current_and_new_cues_without_restarting_them(self):
        steps = (('seen', 'u.mission(); u.frame(.125)'), ('off', 'u.toggle(false); u.frame(.125)'),
                 ('hidden_marker', "u.marker('next'); u.frame(.125,.75)"),
                 ('on', 'u.toggle(true); u.frame(.125,0)'), ('end', 'u.frame(.125,1.25)'),
                 ('off_again', "u.toggle(false); u.marker('short'); u.frame(.125,.25)"),
                 ('ended_off', 'u.finish(); u.toggle(true); u.frame(.125)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.assertEqual([t[n]['shown'] for n, _ in steps], [SHORT, '', '', NEXT, '', '', ''])
        self.assertEqual((t['hidden_marker']['text'], t['hidden_marker']['setting']), (NEXT, False))
        self.assertEqual((t['ended_off']['saves'], t['ended_off']['done']), (4, 1))

    def test_original_long_translation_pages_resize_and_restore(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        # Explicit duration isolates pagination from the producer's per-byte estimate.
        for start, target, scale in product(((1024, 768), (1920, 1080)), ((1920, 1080), (1024, 768)), (.95, 1.05)):
            if start == target:
                continue
            with self.subTest(start=start, target=target, scale=scale):
                steps = [('page0', "u.drama:play_subtitle('long',4); u.frame(.125,.125)"),
                         ('resized', f'u.resize{target}; u.frame(.125,0)')]
                steps += [(f'tick{i}', 'u.frame(.125,.25)') for i in range(1, 17)]
                t = self.compare(steps, chunks, size=start, scale=scale)
                pages = []
                for name, _ in steps:
                    shown = t[name]['shown']
                    if shown and (not pages or shown != pages[-1]):
                        pages.append(shown)
                    self.assertLessEqual(t[name]['lines'], 2)
                self.assertGreaterEqual(len(pages), 2)
                self.assertIn('\n', pages[0])
                self.assertEqual(' '.join(' '.join(pages).split()), LONG)
                self.assertEqual(t['resized']['shown'], t['page0']['shown'])
                self.assertNotEqual(t['resized']['screen_bottom'], t['page0']['screen_bottom'])
                self.assertEqual(t['tick16']['shown'], '')

    def test_original_job_duration_override_and_mission_voice_setting(self):
        steps = (('muted', "u.mute(true); u.mission(); u.frame(.125)"),
                 ('allowed', "u.mute(false); u.mission(); u.marker('vld_moon_01_01'); u.frame(.125,5.125)"),
                 ('over', 'u.frame(.125,.125)'), ('done', 'u.finish(); u.frame(.125)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.assertEqual([t[n]['shown'] for n, _ in steps], ['', NEXT, '', ''])
        # A muted mission element still fires its mission continuation, without playing audio.
        self.assertEqual((t['muted']['done'], t['done']['done']), (1, 2))

    def test_original_first_throttled_frame_clears_and_restores_only_colliding_rows(self):
        vm = boot(True, fixture.game_chunks(METHODS, FULL), (1920, 1080), 1.05, False, None)
        u = vm.globals().u
        def positions():
            return vm.execute("local f,q; c.walk(notice_gui.combat(),function(p) if p._kind=='text' then "
                              "if p:text()=='Patrouille' then f=p:world_y() elseif p:text()==hud_strings.ky_hud_score_total "
                              "then q=p:world_y() end end end); return assert(f),assert(q),kyohud.hud.player._condition_text:y()")
        idle = positions()
        vm.execute('u.mission(); u.frame(.001)')
        self.assertEqual(u.snapshot().overlap, '')
        short = positions()
        self.assertNotEqual(short[0], idle[0]); self.assertEqual(short[1:], idle[1:])
        vm.execute("u.drama:play_subtitle('long',4); u.frame(.001)")
        self.assertEqual(u.snapshot().overlap, '')
        long = positions()
        for value, baseline in zip(long, idle):
            self.assertNotEqual(value, baseline)
        vm.execute('u.toggle(false); u.frame(.001)')
        self.assertEqual(positions(), idle)
        vm.execute('u.toggle(true); u.frame(.001,0)')
        self.assertEqual(positions(), long)
        vm.execute('u.finish(); u.frame(.001)')
        self.assertEqual(positions(), idle)
        self.assertEqual(vm.globals().s.card_health(), '75%')

    def test_original_cue_survives_combat_panel_recreation(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for already_visible in (False, True):
            with self.subTest(already_visible=already_visible):
                vm = boot(True, chunks, (1920, 1080), 1.05, False, None)
                vm.execute('u.mission()')
                if already_visible:
                    vm.execute('u.frame(.001)')
                    self.assertEqual(vm.globals().u.snapshot().overlap, '')
                vm.execute('old=notice_gui.combat(); old:parent():remove(old); u.frame(.051)')
                self.assertTrue(vm.eval('notice_gui.combat() ~= old and alive(notice_gui.combat())'))
                self.assertEqual(vm.eval("notice_gui.count_in(notice_gui.combat(),'Patrouille')"), 1)
                state = vm.globals().u.snapshot()
                self.assertEqual((state.shown, state.overlap), (SHORT, ''))

    def test_original_presenter_handoff_releases_old_workspace_and_observes_new_one(self):
        vm = boot(True, fixture.game_chunks(METHODS, FULL), (1920, 1080), 1, False, None)
        idle = feed_y(vm)
        vm.execute('u.mission(); u.frame(.001)')
        self.assertNotEqual(feed_y(vm), idle)
        vm.execute('old=u.ws; managers.subtitle:set_presenter(CoreSubtitlePresenter.DebugPresenter:new()); u.frame(.001)')
        self.assertTrue(vm.eval('old.dead and not managers.subtitle:is_showing_subtitles()'))
        self.assertEqual(feed_y(vm), idle)
        vm.execute("u.mount(); u.marker('next'); u.frame(.001)")
        self.assertTrue(vm.eval('u.ws~=old and not u.ws.dead'))
        state = vm.globals().u.snapshot()
        self.assertEqual((state.shown, state.overlap, state.copies), (NEXT, '', 0))
        self.assertNotEqual(feed_y(vm), idle)
        self.assertEqual(list(vm.globals().u.foreign.values()), [])

    def test_original_short_second_line_releases_clear_player_condition(self):
        vm = boot(True, fixture.game_chunks(METHODS, FULL), (1024, 768), .95, False, None)
        vm.execute('''local p=kyohud.hud.player._condition_text; local ws=hud._saferect
            local r=c.ink(p); idle_y=p:y()
            idle_ink={ws.x+r[1]*ws.scale,ws.y+r[2]*ws.scale,ws.x+r[3]*ws.scale,ws.y+r[4]*ws.scale}
            function hits_idle()
                for _,line in ipairs(u.rows_on_screen(u.box:child('label'),u.ws)) do
                    if c.intersects(line,idle_ink) then return true end
                end
                return false
            end
            u.drama:play_subtitle('long',4); u.frame(.001)''')
        self.assertTrue(vm.eval('hits_idle()'))
        self.assertNotEqual(vm.eval('kyohud.hud.player._condition_text:y()'), vm.globals().idle_y)
        vm.execute('u.frame(.001,2)')
        self.assertFalse(vm.eval('hits_idle()'))
        self.assertEqual(vm.globals().u.snapshot().overlap, '')
        self.assertEqual(vm.eval('kyohud.hud.player._condition_text:y()'), vm.globals().idle_y)

    def test_original_mixed_direction_page_does_not_assume_logical_ends_are_visual_edges(self):
        vm = boot(True, fixture.game_chunks(METHODS, FULL), (1024, 768), .95, False, None)
        vm.globals().long_line = LONG.replace('aussi', 'שלום')
        # Model only the ambiguous endpoints, not a Diesel bidi shaper: the last
        # logical glyph need not be the rightmost glyph in a mixed-direction line.
        vm.execute('''u.mission(); u.frame(.001); local p=u.box:child('label'); local chr=p.character_rect
            p.character_rect=function(p,i)
                local breaks=p:line_breaks()
                if #breaks==2 and i==utf8.len(p:text())-1 then return chr(p,breaks[2]) end
                return chr(p,i)
            end
            u.drama:play_subtitle('long',4); u.frame(.001)''')
        state = vm.globals().u.snapshot()
        self.assertIn('שלום', state.shown)
        self.assertEqual(state.overlap, '')

    def test_original_probe_coalesces_events_and_skips_stable_throttled_frames(self):
        vm = boot(True, fixture.game_chunks(METHODS, FULL), (1920, 1080), 1, False, None)
        vm.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        vm.execute('u.mission(); u.frame(.001); u.finish(); u.frame(.001)')
        self.assertEqual(vm.execute('return clock_reads,#log_texts'), (0, 0))
        _rearm_with_sentinel(vm)
        vm.execute('rt=kyohud.hud.runtime; pr=rt._residual_probe; rt:_residual_tick(s.time); '
                   's.time=s.time+5.25; rt:_residual_tick(s.time); assert(pr.active); u.combat()')
        def counts():
            return vm.execute('local ph=pr.phases; return ph.subtitle_event.count,ph.subtitle_layout.count,'
                              'ph.subtitle_place and ph.subtitle_place.count or 0')
        vm.execute('u.mission(); u.frame(.001)')
        events, reads, places = counts()
        self.assertGreater(events, 1)  # show/hide and the sequence's show_text coalesce into one native read
        self.assertEqual(reads, 1)
        self.assertGreater(places, 0)
        vm.execute('local p=u.box:child("label"); local measure=p.text_rect; measurements=0; '
                   'p.text_rect=function(...) measurements=measurements+1; return measure(...) end; u.frame(.001)')
        self.assertEqual(counts(), (events, reads, places))
        vm.execute('u.frame(.051)')
        self.assertEqual(counts()[:2], (events, reads))
        self.assertGreater(counts()[2], places)
        self.assertEqual(vm.globals().measurements, 0, 'stable draws must not remeasure native text')
        vm.execute('u.toggle(false); u.frame(.001)')
        self.assertEqual(counts()[:2], (events + 1, reads + 1))
        vm.execute('rt:_residual_tick(s.time+26); assert(pr.done); stopped=clock_reads; u.finish(); u.frame(.001)')
        self.assertEqual(vm.globals().clock_reads, vm.globals().stopped)
        report, = vm.globals().log_texts.values()
        for name, count in zip(('subtitle_event', 'subtitle_layout', 'subtitle_place'), counts()):
            self.assertIn(f'{name} {count} ', report)

    def test_original_briefing_markers_opt_in_duration_listeners_and_end(self):
        steps = (('no', "u.brief(false); u.brief_event('marker','short'); u.frame(.125)"),
                 ('yes', "u.brief(true); u.brief_event('duration',7); u.brief_event('marker','next'); u.frame(.125)"),
                 ('replace', "u.brief_event('marker','short'); u.frame(.125)"),
                 ('end', "u.brief_event('end_of_event'); u.frame(.125)"))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.assertEqual([t[n]['shown'] for n, _ in steps], ['', NEXT, SHORT, ''])
        self.assertEqual(t['end']['listeners'], 'marker:short,end_of_event:brief,duration:7,marker:next,marker:short,end_of_event:brief')

    def test_original_oracles_reject_transient_write_copy_and_front_cover(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for fault, reason in ((FLASH, 'foreign write'), (COPY, 'extra visible subtitle'), (COVER, 'opaque_cover')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare((('cue', 'u.mission(); u.frame(.125)'),), chunks, size=(1024, 768), fault=fault)


if __name__ == '__main__':
    unittest.main()
