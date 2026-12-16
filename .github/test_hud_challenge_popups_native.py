"""P2: desktop challenge/achievement popups own a fullscreen workspace, not HUDPresenter.

With KYOHUD_PD2_LUA, exercise the game producers, native FIFO, UI construction,
main-clock animations and teardown. No Steam account, game assets or compositor.
"""
import unittest
from itertools import product

from lupa.luajit21 import LuaError

import hud_notice_fixture as fixture
import test_hud_central_notices_native as central
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel

FULL = (*central.FULL, 'core/lib/managers/coreguidatamanager', 'lib/managers/menu/extendedpanel',
        'lib/managers/menu/uiplacer', 'lib/managers/menu/scrollablepanel', 'lib/managers/menu/extendeduielemets',
        'lib/utils/gui/guiobjectwrapper', 'lib/utils/gui/finetext', 'lib/managers/hud/hudchallengenotification')
METHODS = {
    **central.METHODS,
    'lib/managers/hudmanager': central.METHODS['lib/managers/hudmanager'] + ' HUDManager:post_event HUDManager:_setup_workspaces HUDManager:workspace',
    'lib/managers/hudmanagerpd2': central.METHODS['lib/managers/hudmanagerpd2'] + ''' HUDManager:achievement_popup
        HUDManager:challenge_popup HUDManager:achievement_milestone_popup HUDManager:safe_house_challenge_popup
        HUDManager:custom_ingame_popup HUDManager:custom_ingame_popup_text''',
    'lib/tweak_data/hudiconstweakdata': 'HudIconsTweakData:get_icon_or',
    'lib/managers/localizationmanager': 'LocalizationManager:to_upper_text',
    'lib/managers/challengemanager': '''ChallengeManager:award_progress ChallengeManager:can_progress_challenges
        ChallengeManager:on_achievement_awarded ChallengeManager:on_achievement_progressed
        ChallengeManager:_check_challenge_completed ChallengeManager:get_active_challenge''',
    'lib/managers/achievmentmanager': '''AchievmentManager:exists AchievmentManager:get_info AchievmentManager:award
        AchievmentManager:award_steam AchievmentManager.steam_unlock_result AchievmentManager:_give_reward
        AchievmentManager:track AchievmentManager:force_track AchievmentManager:total_unlocked
        AchievmentManager:_update_current_milestone AchievmentManager:get_milestone''',
    'lib/managers/customsafehousemanager': 'CustomSafehouseManager:get_trophy CustomSafehouseManager:get_daily',
    'core/lib/utils/coretable': 'table.get_vector_index table.delete',
}
CONTEXTS = (*central.CONTEXTS, *FULL, *METHODS)
JOB = 'RÉCUPÉREZ LES DEUX DOSSIERS ET OUVREZ LA SALLE DES ARCHIVES'
LIVE = "hud:present_mid_text({title='Extraction',text='Évacuation',time=35}); managers.hint:show_hint('press',-1); a.steps(8)"
FEED = "if kyohud.hud.runtime then kyohud:add_kill('Patrouille',5,false) end; a.steps(2)"
MUTATION = """Hooks:PostHook(HUDManager,'update','InjectedPopupFlash',function()
    if a.live and a.obj and notice_gui.visible(a.body()) then local p=a.body(); local alpha=p:alpha()
        p:set_alpha(0); p:set_alpha(alpha) end end)"""
DUPLICATE = """Hooks:PostHook(HUDManager,'update','InjectedExtraPopup',function()
    if a.live and a.obj and notice_gui.visible(a.body()) and not a.extra then
        a.extra=kyohud.hud.runtime._root_panel:text({name='unrelated',text=a.body():text(),w=300,h=24}) end end)"""
PORTABLE = (('before', ''), ('both', 'n.present:show(); n.hint:show(); a.portable_open(); '+FEED),
            ('after', 'a.portable_close(); a.step()'))


def boot(mod, chunks, size, scale, fault=None):
    lua = fixture.scene(('hud_notice_gui.lua', 'central_notices_native.lua', 'challenge_popups_native.lua'),
                        chunks, mod=mod, contexts=CONTEXTS, fault=fault)
    lua.globals().unicode_upper = str.upper
    lua.execute('a=popups; n=notices; utf8.to_upper=function(text) return unicode_upper(text) end')
    if mod:
        lua.globals().kyohud.settings.hud_scale = scale
        lua.execute('kyohud.settings.enable_killfeed=true')
    lua.globals().a.setup(*size)
    lua.execute('hud:init_finalize(); a.step()')
    return lua


def replay(mod, chunks, steps, size, scale, fault):
    lua = boot(mod, chunks, size, scale, fault)
    a, g, s = lua.globals().a, lua.globals().notice_gui, lua.globals().s
    phases = {}
    for name, action in steps:
        before = g.draws
        lua.execute(action, name='@popups/' + name)
        if name == 'both' and mod:
            if g.draws <= before or s.card_health() != '75%' or g.count_in(lua.globals().notice_gui.combat(), 'Patrouille') != 1:
                raise AssertionError('KyoHUD did not draw beside the live notification')
        phases[name] = dict(a.snapshot().items())
    return phases, [*a.native.values(), *g.native.values()], [*a.writes.values(), *g.writes.values(), *s.mod_writes.values()]


class ChallengePopupTests(unittest.TestCase):
    def compare(self, steps, chunks=None, *, size=(1920, 1080), scale=1, fault=None):
        baseline, native, none = replay(False, chunks, steps, size, scale, None)
        active, tracked, foreign = replay(True, chunks, steps, size, scale, fault)
        self.assertEqual(none, [])
        self.assertEqual(foreign, [], 'KyoHUD wrote to a native popup')
        for phase in baseline:
            for k in sorted(baseline[phase].keys() | active[phase].keys()):
                self.assertEqual(active[phase].get(k), baseline[phase].get(k), f'{phase}.{k}')
        self.assertEqual(tracked, native, 'native writes changed')
        return baseline

    def expect(self, phase, **fields):
        for key, value in fields.items():
            self.assertEqual(phase.get(key), value, key)

    def test_portable_fullscreen_popup_and_player_hud_have_distinct_owners(self):
        t = self.compare(PORTABLE)
        self.expect(t['both'], title='DÉFI ACCOMPLI', body='ARCHIVES OUVERTES', titles=1, bodies=1, hint=1, events='+1')
        self.expect(t['after'], events='+1,-1', hint=1, closed=1)

    def test_detects_restored_native_write_and_duplicate_outside_popup_workspace(self):
        for fault, reason in ((MUTATION, 'KyoHUD wrote to a native popup'), (DUPLICATE, r'both\.bodies')):
            with self.subTest(fault=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(PORTABLE, fault=fault)

    def test_portable_clearance_uses_projected_visible_content(self):
        lua = boot(True, None, (1024, 768), 1)
        lua.execute('n.present:show(); n.hint:show(); kyohud.settings.circle_radius=128; ' + FEED)
        y = lua.globals().a.feed_y
        idle = y()
        lua.execute('a.portable_open()')
        with self.assertRaisesRegex(LuaError, 'popup overlaps'):
            lua.execute('a.check_layout()')  # Existing feed before the first HUD update; same text count.
        lua.execute('a.step(0,.001); a.check_layout()')
        shifted = y()
        self.assertGreater(shifted, idle)
        for invalidate, restore in (
            ('a.obj._panel:hide()', 'a.obj._panel:show()'),
            ('a.live:panel():set_alpha(0)', 'a.live:panel():set_alpha(1)'),
            ('managers.gui_data._workspace_objects={default={}}', 'managers.gui_data._workspace_objects=nil'),
            ('local ws=a.live; saved_gui=ws.gui; ws.gui=function() return {} end', 'a.live.gui=saved_gui'),
            ('gd=managers.gui_data; convert=gd.convert_pos_float; gd.convert_pos_float=function() return 0/0,0 end',
             'gd.convert_pos_float=convert'),
        ):
            with self.subTest(invalidate=invalidate):
                lua.execute(invalidate + '; a.step(0,.051)')
                self.assertEqual(y(), idle)
                lua.execute(restore + '; a.step(0,.051); a.check_layout()')
                self.assertEqual(y(), shifted)
        lua.execute('a.portable_close(); a.step(0,.001)')
        self.assertEqual(y(), idle)
        lua.execute('a.portable_open({}); a.step(0,.051)')
        self.assertEqual(y(), idle, 'a private queue must not reserve the stock channel')
        self.assertEqual(list(lua.globals().a.writes.values()), [])

    def test_empty_banner_does_not_displace_a_clear_feed_row(self):
        lua = boot(True, None, (1024, 768), 1)
        lua.execute('n.present:show(); n.hint:show(); kyohud.settings.circle_radius=128; ' + FEED)
        idle = lua.globals().a.feed_y()
        lua.execute('a.portable_open(); a.obj._panel:set_left(595); a.check_layout(); a.step(0,.001)')
        self.assertEqual(lua.globals().a.feed_y(), idle, 'only the empty banner slot overlaps this popup')

    def test_popup_probe_measures_only_transitions_and_actual_redraws(self):
        lua = boot(True, None, (1024, 768), 1)
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        lua.execute('kyohud.settings.circle_radius=128; ' + FEED + '; a.portable_open(); a.step(0,.001); '
                    'a.portable_close(); a.step(0,.001)')
        self.assertEqual(lua.execute('return clock_reads,#log_texts'), (0, 0))
        _rearm_with_sentinel(lua)
        lua.execute('rt=kyohud.hud.runtime; probe=rt._residual_probe; rt:_residual_tick(s.time); '
                    's.time=s.time+5.25; rt:_residual_tick(s.time); assert(probe.active); '+FEED)
        for action, expected in (('a.portable_open()', (1, 0)), ('a.step(0,.001)', (1, 1)),
                                 ('a.step(0,.001)', (1, 1)), ('a.portable_close()', (2, 1)),
                                 ('a.step(0,.001)', (2, 1))):
            lua.execute(action)
            self.assertEqual(lua.execute('return probe.phases.challenge_popup_event.count,'
                                         'probe.phases.challenge_popup_layout.count'), expected)
        lua.execute('rt:_residual_tick(s.time+26); assert(probe.done); stopped=clock_reads; '
                    'a.portable_open(); a.step(0,.001); a.portable_close()')
        self.assertEqual(lua.globals().stopped, lua.globals().clock_reads)
        report, = lua.globals().log_texts.values()
        self.assertIn('challenge_popup_event 2 ', report)
        self.assertIn('challenge_popup_layout 1 ', report)

    def test_original_challenge_achievement_and_confirmed_milestone_drain_in_order(self):
        steps = (('partial', LIVE + "; managers.challenge:award_progress('cases')"),
                 ('objective', "managers.challenge:award_progress('cases',5)"),
                 ('request', "managers.achievment:award('archive')"),
                 ('confirmed', 'a.confirm(a.platform_id); a.confirm(a.platform_id)'),
                 ('both', 'a.until_open(); ' + FEED),
                 ('second_start', 'a.until_closed(1)'), ('second', 'a.until_open()'),
                 ('third_start', 'a.until_closed(2)'), ('third', 'a.until_open()'),
                 ('drained', "a.until_closed(3); managers.challenge:award_progress('cases'); managers.achievment:award('archive'); a.steps(2)"))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.expect(t['partial'], progress=1, job_done=False, queue=0, opened=0, message=1, hint=1)
        self.expect(t['objective'], progress=2, job_done=False, queue=0)
        self.expect(t['request'], job_done=True, shown=True, awarded=False, stores=1, queue=2, events='+1',
                    sounds='hint_press,Achievement_challenge', mission='sidejob,achievement', titles=1, bodies=0, width=0)
        self.expect(t['confirmed'], milestone=0, awarded=True, queue=3, events='+1')
        self.expect(t['both'], title='DÉFI ACCOMPLI', body=JOB, bodies=1, titles=1, icon=None, hint=1, message=1)
        self.assertGreater(t['both']['body_h'], 24, 'long localized description did not wrap')
        self.expect(t['second_start'], queue=2, events='+1,-1,+2', bodies=0, width=0)
        self.expect(t['second'], title='SUCCÈS DÉBLOQUÉ', body='ARCHIVES OUVERTES', icon='test/archive_icon', bodies=1, titles=1)
        self.expect(t['third_start'], queue=1, events='+1,-1,+2,-2,+3', width=0, coins=0, masks=0)
        self.expect(t['third'], title='PALIER ATTEINT', body='SEUIL DE 1 SUCCÈS', icon='test/milestone_trophy',
                    bodies=1, titles=1, coins=1, masks=1, hint=1, message=1)
        self.expect(t['drained'], queue=0, opened=3, closed=3, coins=0, masks=0, hint=1, message=1,
                    stores=1, mission='sidejob,achievement', sounds='hint_press,Achievement_challenge')

    def test_original_main_clock_open_hold_close_and_reuse_after_empty(self):
        launch = "hud:custom_ingame_popup_text('Signal','Annonce brute',nil)"
        steps = (('opening', launch), ('half', 'a.step(.0625)'), ('held_opening', 'a.steps(6,0)'),
                 ('visible', 'a.until_open()'), ('held_body', 'a.steps(24,0); a.steps(15,.125)'),
                 ('closing', 'a.step(.125)'), ('shrinking', 'a.step(.0625)'), ('gone', 'a.until_closed(1)'),
                 ('restart', "hud:custom_ingame_popup('hud_trophy_popup','trophy_name',nil); a.until_open()"))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.expect(t['opening'], queue=1, width=0, titles=1, bodies=0)
        self.assertTrue(0 < t['half']['width'] < t['half']['target'])
        self.expect(t['held_opening'], width=t['half']['width'], bodies=0, titles=1)
        for phase in ('visible', 'held_body'):
            self.expect(t[phase], width=t[phase]['target'], body='Annonce brute', bodies=1, titles=1, closed=0)
        self.expect(t['closing'], bodies=0, titles=1, width=t['visible']['target'], queue=1)
        self.assertTrue(0 < t['shrinking']['width'] < t['visible']['width'])
        self.expect(t['gone'], queue=0, opened=1, closed=1)
        self.expect(t['restart'], queue=1, events='+1,-1,+2', title='TROPHÉE OBTENU', body='COLLECTION PRIVÉE', bodies=1)

    def test_original_suppression_daily_trophy_and_unknown_visual_fallback(self):
        steps = (('blocked', "a.signed=false; hud:achievement_popup('missing'); a.editor=true; "
                  "hud:custom_ingame_popup_text('x','y'); a.editor=false; hud:safe_house_challenge_popup('hidden','trophy'); "
                  "hud:safe_house_challenge_popup('missing','daily')"),
                 ('daily', "hud:safe_house_challenge_popup('daily','daily'); hud:safe_house_challenge_popup('trophy','trophy'); "
                  "a.signed=true; hud:achievement_popup('missing'); a.until_open()"),
                 ('trophy', 'a.until_closed(1); a.until_open()'), ('fallback', 'a.until_closed(2); a.until_open()'),
                 ('empty', 'a.until_closed(3)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.expect(t['blocked'], queue=0, opened=0, closed=0, errors=1)
        self.expect(t['daily'], queue=3, title='DÉFI ACCOMPLI', body='DÉFI QUOTIDIEN', bodies=1, icon=None)
        self.expect(t['trophy'], queue=2, title='TROPHÉE OBTENU', body='COLLECTION PRIVÉE', bodies=1, icon=None)
        self.expect(t['fallback'], queue=1, title='SUCCÈS DÉBLOQUÉ', body='missing', bodies=1, icon='test/placeholder_circle')
        self.expect(t['empty'], opened=3, closed=3, queue=0)

    def test_original_layout_compares_fullscreen_to_actual_saferect(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        steps = (('publish', LIVE + "; hud:challenge_popup(a.job)"), ('both', 'a.until_open(); '+FEED+'; a.check_layout()'))
        for size, scale in product(((1920, 1080), (1024, 768)), (.85, 1.10)):
            with self.subTest(size=size, scale=scale):
                self.expect(self.compare(steps, chunks, size=size, scale=scale)['both'], bodies=1, hint=1, message=1)

    def test_full_feed_banner_and_medal_clear_a_milestone_with_rewards(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for size in ((1024, 768), (1920, 1080), (2560, 1080)):
            with self.subTest(size=size):
                lua = boot(True, chunks, size, 1.1)
                lua.execute(LIVE + '; hud:achievement_milestone_popup(a.milestone.id); a.until_open()')
                lua.execute('''local kh=kyohud; local names={'Patrouille','Deux','Trois','Quatre','Cinq'}
                    kh.settings.icon_size,kh.settings.killfeed_size,kh.settings.circle_radius=40,5,128
                    for _,name in ipairs(names) do kh:add_kill(name,5,true,'dozer') end
                    a.step(0,.06); a.check_layout(); n.assert_layout()
                    local coords={}; local row_y=a.feed_y(); local totals=0
                    notice_gui.walk_combat(function(v)
                        if v._kind=='text' and notice_gui.visible(v) then
                            local x,y=notice_gui.origin(v)
                            assert(y>=0 and y+v:h()<=kh._panel:h())
                            coords[v:text()]={x=x,y=y,right=x+v:w(),bottom=y+v:h()}
                            if v:text()=='+25' and y==row_y then totals=totals+1 end
                        end
                    end)
                    assert(coords[kh._special_kill_banner.label].bottom<coords[kh._medal_card.label].y)
                    assert(coords[kh._medal_card.label].bottom<row_y and totals==1)
                    for i,name in ipairs(names) do
                        assert(notice_gui.count_in(notice_gui.combat(),name)==1 and coords[name].y==row_y)
                        if i>1 then assert(coords[names[i-1]].right<=coords[name].x) end
                    end''')
                self.expect(dict(lua.globals().a.snapshot().items()), coins=1, masks=1, bodies=1, message=1, hint=1)

    def test_existing_feed_yields_on_first_hud_update_and_resumes_after_fifo(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for size, radius, collision in (((1024, 768), 250, True), ((1920, 1080), 128, True),
                                        ((1920, 1080), 250, False), ((2560, 1080), 128, True)):
            with self.subTest(size=size, radius=radius):
                lua = boot(True, chunks, size, 1, None)
                lua.globals().kyohud.settings.circle_radius = radius
                lua.execute(LIVE + '; ' + FEED + '; entry=kyohud._kills[1]; deadline=entry.t_end; score=kyohud._heist_score_total')
                y = lua.globals().a.feed_y
                idle = y()
                lua.execute("hud:challenge_popup(a.job); hud:achievement_popup('archive'); a.step(0,.001)")
                first = y()
                self.assertEqual(first != idle, collision, 'incorrect placement on the first (normally throttled) HUD update')
                lua.execute('a.until_open(); a.check_layout()')
                self.assertEqual(y(), first)
                # Advance only the main clock so the original kill survives both real close callbacks.
                lua.execute('for i=1,24 do a.step(.25,.001); if a.closed==1 then break end end; assert(a.closed==1)')
                lua.execute('a.step(.25,.001); a.step(.25,.001); a.check_layout()')
                self.assertEqual(y(), first)
                lua.execute('for i=1,24 do a.step(.25,.001); if not a.live then break end end; assert(not a.live)')
                self.assertEqual(y(), idle, 'feed kept the last popup clearance')
                lua.execute('assert(kyohud._kills[1]==entry and entry.t_end==deadline and kyohud._heist_score_total==score)')
                self.assertEqual(list(lua.globals().a.writes.values()), [])

    def test_original_animation_rejects_transient_write_and_off_workspace_duplicate(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        steps = (('start', 'hud:challenge_popup(a.job)'), ('both', 'a.until_open(); '+FEED))
        for fault, reason in ((MUTATION, 'KyoHUD wrote to a native popup'), (DUPLICATE, r'both\.bodies')):
            with self.subTest(fault=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(steps, chunks, fault=fault)


if __name__ == '__main__':
    unittest.main()
