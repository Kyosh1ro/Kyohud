"""Desktop voice: heist mugshots, the separate kit-menu icon and local push-to-talk.

KYOHUD_PD2_LUA supplies the original Lua; the Steam handler supplies samples, not
real audio. Without the checkout only the GUI witnesses and fault detectors run.
"""
from collections import Counter
import unittest

import hud_notice_fixture as fixture

HUD = 'lib/managers/hudmanager'
PD2 = HUD + 'pd2'
FULL = ('lib/network/matchmaking/networkvoicechatsteam', 'lib/managers/chatmanager')
METHODS = {
    HUD: 'HUDManager:alive HUDManager:script HUDManager:workspace HUDManager:update HUDManager:set_mugshot_voice',
    PD2: 'HUDManager:setup_mission_briefing_hud HUDManager:set_slot_voice',
    'lib/network/base/networkmanager': 'NetworkManager:session NetworkManager:update',
    'lib/network/base/basenetworksession': 'BaseNetworkSession:peer BaseNetworkSession:local_peer',
    'lib/network/base/networkpeer': 'NetworkPeer:id NetworkPeer:user_id NetworkPeer:set_muted NetworkPeer:is_muted',
    'lib/managers/criminalsmanager': 'CriminalsManager:character_by_peer_id CriminalsManager:character_data_by_peer_id',
    'core/lib/managers/menu/coremenumanager': 'Manager:get_menu',
    'core/lib/managers/menu/reference_renderer/coremenurenderer': 'Renderer:is_open',
    'lib/managers/menumanager': 'MenuManager:push_to_talk MenuManager:set_slot_voice MenuCallbackHandler:mute_player',
    'lib/managers/menu/menulobbyrenderer': 'MenuLobbyRenderer:set_slot_voice',
    'lib/managers/hud/hudmissionbriefing': 'HUDMissionBriefing:init HUDMissionBriefing:set_slot_voice',
    'lib/tweak_data/hudiconstweakdata': 'HudIconsTweakData:get_icon_data',
}
CONTEXTS = ('lib/managers/playermanager', 'lib/units/beings/player/playerdamage',
            'lib/managers/hud/hudteammate', *FULL, *METHODS)
HOSTS = ('hud_notice_gui.lua', 'voice_indicator_host.lua')
# (absolute application time, common environment, sound stimulus). The quiet twin
# receives identical HUD frames, roster and menu changes, just no sound stimulus.
HEIST = ((2, '', 'v.sample(v.a,true)'), (2.125, '', 'v.sample(v.a,true)'),
         (2.25, '', 'v.sample(v.a,false)'), (2.28125, '', ''), (2.375, '', ''),
         (2.5, '', 'v.sample(v.a,true)'))
BRIEFING = ((2, 'v.kit(true)', 'v.sample(v.a,true)'), (2.125, '', 'v.sample(v.b,true)'),
            (2.25, '', 'v.sample(v.a,false)'), (2.3125, '', ''),
            (2.4375, '', 'v.sample(v.b,false)'), (2.5, '', ''),
            (2.625, 'v.kit(false)', 'v.sample(v.a,true)'))
PORTABLE = ((2, 'v.kit(true); v.slot(v.a):set_visible(true)', ''), (2.125, 'v.kit(false)', ''))
FLASH = """Hooks:PostHook(HUDManager,'update','InjectedVoiceFlash',function()
    if v.started then local p=v.slot(v.a); local old=p:alpha(); p:set_alpha(0); p:set_alpha(old) end end)"""
RAW_FLASH = """local original=HUDManager.set_mugshot_voice
    HUDManager.set_mugshot_voice=function(self,...)
        local p=v.slot(v.a); local old=p:alpha(); p:set_alpha(0); p:set_alpha(old); return original(self,...) end"""
STUCK = """Hooks:PostHook(HUDManager,'update','InjectedPermanentCopy',function()
    if v.started and not v.copy then local p=v.slot(v.a); v.copy=s.player.panel:bitmap({name='other_icon',
        texture=p:texture_name(),texture_rect=p._texture_rect,w=16,h=16}) end end)"""
EXTRA = """if HUDManager.set_mugshot_voice then
    Hooks:PostHook(HUDManager,'set_mugshot_voice','InjectedVoiceListener',function(_,id,active)
        if id==51 then v.pending_copy=active end end)
    end
    Hooks:PostHook(HUDManager,'update','InjectedDeferredVoiceCopy',function()
    if v.started and (v.pending_copy or v.slot(v.a):visible()) and not v.copy then v.copy=s.full.panel:text({name='unrelated',
        text=s.helper:name(),w=180,h=24}) end end)"""


def boot(mod, chunks, client, ptt, enabled, fault):
    def configure(vm):
        vm.globals().v.configure(client, ptt, enabled)
        if mod:
            vm.globals().kyohud.settings = None  # ky_options installs actual defaults

    vm = fixture.scene(HOSTS, chunks, mod=mod, contexts=CONTEXTS, before_mod=configure, fault=fault)
    vm.execute('v.mount(); hud:init_finalize(); v.draw(1); '
               "if kyohud.hud.runtime then kyohud:add_kill('Patrouille',5,false) end; v.draw(1.125)")
    return vm


class HeistVoiceTests(unittest.TestCase):
    def compare(self, steps, chunks=None, *, client=False, ptt=True, enabled=True, fault=None):
        results = []
        for mod in (False, True):
            twins = [boot(mod, chunks, client, ptt, enabled, fault if mod else None) for _ in range(2)]
            trace = []
            for at, common, sound in steps:
                pictures = []
                for quiet, vm in enumerate(twins):
                    v, s, g = vm.globals().v, vm.globals().s, vm.globals().notice_gui
                    before, dt = g.draws, at - s.time
                    v.begin_frame(at)
                    vm.execute(common)
                    if not quiet:
                        vm.execute(sound)
                    v.frame(dt)
                    writes = [*v.foreign.values(), *s.mod_writes.values()]
                    self.assertFalse(writes, f'foreign GUI write: {writes}')
                    picture, icons = v.gameplay_ink()
                    self.assertEqual(icons, 0, 'briefing icon on gameplay HUD')
                    pictures.append(Counter(picture.values()))
                    if not quiet:
                        trace.append(dict(v.snapshot().items()))
                    if mod:
                        self.assertEqual(s.card_health(), '75%')
                        self.assertEqual(g.count_in(vm.globals().notice_gui.combat(), 'Patrouille'), 1)
                        if dt >= .0625:
                            self.assertGreater(g.draws, before, f'no combat redraw at {at}')
                a, b = pictures
                if a != b:
                    self.fail(f'voice changed gameplay ink at {at}: {a-b or b-a}')
            results.append(trace)
        for (at, _, _), stock, mod in zip(steps, *results):
            for key in stock.keys() | mod.keys():
                self.assertEqual(stock.get(key), mod.get(key), f'{at}: stock and KyoHUD differ on {key}')
        return results[0]

    def test_portable_populated_briefing_leaf_is_independent_of_combat_hud(self):
        shown, hidden = self.compare(PORTABLE)
        self.assertEqual((shown['requested'], shown['visible']), ('2', '2'))
        self.assertEqual((hidden['requested'], hidden['visible']), ('2', ''))

    def test_portable_oracles_reject_restored_write_and_deferred_copy(self):
        for fault, reason in ((FLASH, 'foreign GUI write'), (EXTRA, 'voice changed gameplay ink')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(((2, '', 'v.slot(v.a):set_visible(true)'),), fault=fault)

    def test_original_remote_hysteresis_without_a_heist_badge(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for client, peer in ((False, 2), (True, 1)):
            with self.subTest(client=client):
                t = self.compare(HEIST, chunks, client=client)
                on, off = f'menu:{peer}+ mug:51+', f'menu:{peer}- mug:51-'
                self.assertEqual([x['events'] for x in t], [on, '', '', off, '', on])
                self.assertTrue(all(x['reads'] == 1 and x['visible'] == x['writes'] == '' for x in t))

    def test_original_two_speakers_use_only_their_open_kit_slots(self):
        t = self.compare(BRIEFING, fixture.game_chunks(METHODS, FULL))
        self.assertEqual([x['visible'] for x in t], ['2', '2,4', '2,4', '4', '4', '', ''])
        self.assertEqual([x['writes'] for x in t], ['2+', '4+', '', '2-', '', '4-', ''])
        self.assertEqual([x['events'] for x in t], ['menu:2+ mug:51+', 'menu:4+ mug:83+', '',
                         'menu:2- mug:51-', '', 'menu:4- mug:83-', 'menu:2+ mug:51+'])

    def test_original_push_to_talk_is_capture_not_a_local_speaker_notification(self):
        steps = ((2, '', 'managers.menu:push_to_talk(true)'), (2.125, '', 'managers.menu:push_to_talk(false)'),
                 (2.25, '', 'managers.network.voice_chat:destroy_voice()'))
        chunks = fixture.game_chunks(METHODS, FULL)
        for ptt, opening, capture in ((True, 'open', ['start', 'stop']), (False, 'open start', ['', ''])):
            with self.subTest(ptt=ptt):
                t = self.compare(steps, chunks, ptt=ptt)
                self.assertEqual(t[0]['opening'], opening)
                self.assertEqual([x['audio'] for x in t], capture + ['stop close'])
                self.assertTrue(all(x['events'] == x['visible'] == x['writes'] == '' for x in t))
        off, = self.compare(((2, '', ''),), chunks, enabled=False)
        self.assertEqual((off['opening'], off['audio'], off['enabled']), ('', '', False))

    def test_original_unknown_peer_unassigned_criminal_and_missing_session(self):
        steps = ((2, '', 'v.sample(9,true)'), (2.125, 'v.roster[2].taken=false', 'v.sample(v.a,true)'),
                 (2.25, 'v.roster[2].taken=true', 'v.sample(v.a,false)'), (2.3125, '', ''),
                 (2.4375, 'managers.network._session=nil', 'v.sample(v.a,true)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.assertEqual([x['events'] for x in t], ['', 'menu:2+', '', 'menu:2- mug:51-', ''])
        self.assertTrue(all(x['reads'] == 1 and x['writes'] == '' for x in t))

    def test_original_mute_targets_the_selected_peer_while_another_keeps_talking(self):
        # The Steam samples are inputs. Do not have the double implement a mute policy.
        steps = ((2, 'v.kit(true)', 'v.sample(v.a,true)'),
                 (2.125, 'v.mute(true)', 'v.sample(v.a,false); v.sample(v.b,true)'),
                 (2.1875, '', ''), (2.3125, 'v.mute(false)', 'v.sample(v.a,true)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.assertEqual([x['audio'] for x in t], ['', 'mute:2+', '', 'mute:2-'])
        self.assertEqual([x['peer_muted'] for x in t], [False, True, True, False])
        self.assertEqual([x['visible'] for x in t], ['2', '2,4', '4', '2,4'])

    def test_original_oracles_reject_transient_writes_and_both_kinds_of_copy(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for fault, reason in ((FLASH, 'foreign GUI write'), (RAW_FLASH, 'briefing_ops'),
                              (EXTRA, 'voice changed gameplay ink'), (STUCK, 'briefing icon on gameplay HUD')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(HEIST[:1], chunks, fault=fault)


if __name__ == '__main__':
    unittest.main()
