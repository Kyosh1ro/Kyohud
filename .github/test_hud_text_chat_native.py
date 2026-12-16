"""P2, desktop heist chat. No live keyboard, network, Diesel font or compositor.

Without a checkout only the populated GUI and the fault detectors run. With
KYOHUD_PD2_LUA the game owns both receivers, keyboard callbacks and fade clocks.
"""
import unittest
from itertools import product

from lupa.luajit21 import LuaError

import hud_notice_fixture as fixture

HUD = 'lib/managers/hudmanager'
PD2 = HUD + 'pd2'
FULL = ('core/lib/utils/coreevent', 'core/lib/utils/coreinput', 'core/lib/managers/coreguidatamanager',
        'lib/managers/chatmanager', 'lib/managers/hud/hudchat')
METHODS = {
    HUD: 'HUDManager:alive HUDManager:script HUDManager:update HUDManager:_setup_workspaces '
         'HUDManager:workspace HUDManager:add_chatinput_changed_callback',
    PD2: 'HUDManager:_create_hud_chat HUDManager:_create_hud_chat_access HUDManager:toggle_chatinput '
         'HUDManager:chat_focus HUDManager:set_chat_focus HUDManager:showing_stats_screen',
    'lib/managers/menumanager': 'MenuManager:toggle_chatinput',
    'lib/setups/setup': 'Setup:add_end_frame_callback Setup:end_frame',
    'lib/utils/game_state_machine/gamestatemachine': 'GameStateMachine:init_finilize '
        'GameStateMachine:chatinput_changed_callback GameStateMachine:is_controller_enabled GameStateMachine:_set_controller_enabled',
    'lib/network/base/handlers/basenetworkhandler': 'BaseNetworkHandler._verify_sender',
    'lib/network/base/handlers/connectionnetworkhandler': 'ConnectionNetworkHandler:send_chat_message',
    'lib/network/base/basenetworksession': 'BaseNetworkSession:peer_by_user_id BaseNetworkSession:send_to_peers_ip_verified',
    'lib/network/base/networkpeer': 'NetworkPeer:user_id NetworkPeer:ip_verified',
    'lib/managers/experiencemanager': 'ExperienceManager:rank_icon',
    'lib/tweak_data/hudiconstweakdata': 'HudIconsTweakData:get_icon_data',
}
CONTEXTS = ('lib/managers/menumanager', 'lib/managers/playermanager', 'lib/units/beings/player/playerdamage',
            'lib/network/base/networkpeer', 'lib/managers/hud/hudteammate', *FULL, *METHODS)
LOCAL, FIRST = 'Prêt côté cour.', 'Attendez mon signal.'
LONG = ('Récupérez les dossiers dans la salle des archives, puis rejoignez la sortie côté cour. '
        'Gardez la dernière porte ouverte pour le reste de l’équipe.')
PORTABLE = (('live', 'c.step(.125)'), ('hidden', 'c.output():set_alpha(0); c.step(.125)'))
FOCUS = (
    ('incoming', 'c.receive(first); c.step(.25)'),
    ('opening', 'assert(managers.menu:toggle_chatinput())'),
    ('focused', 'c.step(.25)'), ('draft', 'c.type_text(message); c.step(.125)'),
    ('peer_during_draft', 'c.receive(long); c.step(.125)'),
    ('enter', "c.key('enter')"), ('released', 'c.step(.25)'),
    ('cancel_draft', "assert(managers.menu:toggle_chatinput()); c.step(.25); c.type_text('Ne pas envoyer')"),
    ('escape', "c.key('esc'); c.step(.25)"),
    ('empty_enter', "assert(managers.menu:toggle_chatinput()); c.step(.25); c.key('enter'); c.step(.25)"),
)
FADE = (
    ('first', 'c.receive(first); c.step(.25)'), ('held', 'c.step(9.5); c.combat_event(); c.step(.25)'),
    ('fading', 'c.step(.5)'), ('hidden', 'c.step(.5)'),
    ('focus_waking', 'assert(managers.menu:toggle_chatinput()); c.step(.125)'), ('awake', 'c.step(.125)'),
    ('held_focused', 'c.step(11.75); c.combat_event(); c.step(.25)'), ('blur', "c.key('esc'); c.step(.25)"),
    ('hidden_again', 'c.step(9.75); c.combat_event(); c.step(1)'), ('new_waking', 'c.receive(long); c.step(.125)'),
    ('both', 'c.step(.125)'),
)


def injected(body):
    return "Hooks:PostHook(HUDManager,'update','InjectedChatFault',function() " \
           "local chat=hud._hud_chat; local line=chat and chat._lines[1] and chat._lines[1][1]; " \
           "if line and not c.injected then c.injected=true; " + body + ' end end)'


FLASH = injected('local old=line:alpha(); line:set_alpha(0); line:set_alpha(old)')
COPY = injected("kyohud.hud.runtime._root_panel:text({name='unrelated',text=line:text(),x=620,y=40,w=300,h=24})")
COVER = injected("local p=kyohud.hud.runtime._root_panel; p:rect({name='opaque_cover',color=Color.white,"
                 "x=line:world_x()-p:world_x()+3,y=line:world_y()-p:world_y()+4,w=10,h=8})")


def boot(mod, chunks, size, scale, client, fault):
    def configure(vm):
        vm.globals().c.setup(*size, client)
        vm.globals().first, vm.globals().message, vm.globals().long = FIRST, LOCAL, LONG
        if mod:
            # Use ky_options' actual defaults instead of the roster double's partial settings.
            vm.globals().kyohud.settings = None

    vm = fixture.scene(('hud_notice_gui.lua', 'text_chat_gui.lua', 'text_chat_host.lua'), chunks,
                       mod=mod, contexts=CONTEXTS, before_mod=configure, fault=fault)
    if mod:
        vm.globals().kyohud.settings.hud_scale = scale
    vm.execute('c.mount(); hud:init_finalize(); c.step(.125); c.combat_event(); c.step(.125)')
    return vm


class HeistTextChatTests(unittest.TestCase):
    def compare(self, steps, chunks=None, *, size=(1920, 1080), scale=1, client=False, fault=None):
        runs = []
        for mod in (False, True):
            vm = boot(mod, chunks, size, scale, client, fault if mod else None)
            c, s, gui = vm.globals().c, vm.globals().s, vm.globals().notice_gui
            frames = {}
            for phase, action in steps:
                before, start = gui.draws, s.time
                vm.execute(action, name='@chat/' + phase)
                frames[phase] = dict(c.snapshot().items())
                if mod:
                    if s.time > start:
                        self.assertGreater(gui.draws, before, 'no combat redraw during ' + phase)
                    self.assertEqual(s.card_health(), '75%')
                    self.assertEqual(gui.count_in(vm.globals().notice_gui.combat(), 'Patrouille'), 1, phase)
            self.assertEqual([*c.foreign.values(), *s.mod_writes.values()], [], 'non-native write to chat')
            runs.append((frames, list(c.native.values())))
        (stock, writes), (active, observed) = runs
        for phase, state in stock.items():
            for key in sorted(state.keys() | active[phase].keys()):
                self.assertEqual(active[phase].get(key), state.get(key), f'{phase}.{key}')
        self.assertEqual(observed, writes, 'native write sequence changed')
        return stock

    def expect(self, frame, **fields):
        for key, value in fields.items():
            self.assertEqual(frame.get(key), value, key)

    def test_portable_populated_chat_survives_combat_draw(self):
        t = self.compare(PORTABLE)
        self.expect(t['live'], shown='Éclaireur: ' + FIRST, extra=0)
        self.expect(t['hidden'], shown='', history=t['live']['history'], extra=0)

    def test_portable_rejects_restored_native_write_and_off_panel_copy(self):
        for fault, reason in ((FLASH, 'non-native write to chat'), (COPY, r'live\.extra')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(PORTABLE, fault=fault)

    def test_original_local_send_remote_delivery_order_and_keyboard_handoff(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        first, long, local = 'Éclaireur: ' + FIRST, 'Éclaireur: ' + LONG, 'Gant: ' + LOCAL
        history = '\n'.join((first, long, local))
        for client in (False, True):
            with self.subTest(client=client):
                t = self.compare(FOCUS, chunks, client=client)
                self.expect(t['incoming'], shown=first, wire='', receivers=2, extra=0)
                self.expect(t['opening'], manager_focus=False, focus=True, keyboard=True, control=False,
                            press=True, release=True, text_event=False, layer=1100)
                self.expect(t['focused'], manager_focus=True, input_alpha=1)
                self.expect(t['draft'], draft=LOCAL, selection=len(LOCAL), text_event=True, history=first)
                self.expect(t['peer_during_draft'], draft=LOCAL, shown=first+'\n'+long, wire='')
                wire = f'{1 if client else 2}:send_chat_message:1:{LOCAL}'
                self.expect(t['enter'], manager_focus=True, focus=False, control=True, keyboard=False,
                            press=False, release=False, text_event=False, draft='', selection=0, layer=1, wire=wire, shown=history)
                self.expect(t['released'], manager_focus=False, input_alpha=0, shown=history)
                self.expect(t['cancel_draft'], draft='Ne pas envoyer', control=False)
                for phase in ('escape', 'empty_enter'):
                    self.expect(t[phase], shown=history, history=history, access_history=history, wire=wire,
                                extra=0, focus=False, manager_focus=False, control=True, keyboard=False, draft='')

    def test_original_fade_hold_reopen_and_wake_on_peer_message(self):
        t = self.compare(FADE, fixture.game_chunks(METHODS, FULL))
        old = 'Éclaireur: ' + FIRST
        both = old + '\nÉclaireur: ' + LONG
        for phase in ('first', 'held', 'awake', 'held_focused', 'blur'):
            self.expect(t[phase], output_alpha=1, shown=old)
        for phase in ('fading', 'focus_waking'):
            self.expect(t[phase], output_alpha=.5, shown=old)
        for phase in ('hidden', 'hidden_again'):
            self.expect(t[phase], output_alpha=0, shown='', history=old, extra=0)
        self.expect(t['new_waking'], shown=both, output_alpha=.5, keyboard=False)
        self.expect(t['both'], shown=both, output_alpha=1, wire='', extra=0)

    def test_original_long_line_fits_saferect_without_covering_chat_or_draft(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for size, scale in product(((1024, 768), (1920, 1080)), (.95, 1.05)):
            with self.subTest(size=size, scale=scale):
                t = self.compare(FOCUS[:5], chunks, size=size, scale=scale)['peer_during_draft']
                self.assertGreater(t['last_rows'], 1, 'long message did not wrap')
                self.expect(t, draft=LOCAL, shown='Éclaireur: '+FIRST+'\nÉclaireur: '+LONG, extra=0)
                self.assertGreaterEqual(t['output_h'], t['last_h'] + 20)

    def test_original_full_history_scrolls_without_reordering_or_retransmission(self):
        steps = (('filled', "for i=1,12 do c.receive(('Balise %02d'):format(i)) end; c.step(.25)"),
                 ('bottom', 'assert(managers.menu:toggle_chatinput()); c.step(.25)'),
                 ('top', "c.key('up'); c.key('up'); c.step(.125)"),
                 ('back', "c.key('down'); c.key('down'); c.step(.125)"))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL), size=(1024, 768))
        lines = [f'Éclaireur: Balise {i:02}' for i in range(1, 13)]
        for phase in t:
            self.expect(t[phase], history='\n'.join(lines), access_history='\n'.join(lines),
                        shown='\n'.join(lines[:10] if phase == 'top' else lines[-10:]), extra=0, wire='')
        self.expect(t['bottom'], up=True, down=False)
        self.expect(t['top'], up=False, down=True)

    def test_original_ignores_muted_wrong_channel_and_unknown_peer(self):
        steps = (('valid', 'c.receive(first); c.step(.25)'),
                 ('ignored', "managers.chat:mute_peer(s.helper); c.receive('muet'); managers.chat:unmute_peer(s.helper); "
                             "c.receive('inconnu','unknown'); c.receive('hors canal',nil,ChatManager.CREW); c.step(.25)"),
                 ('accepted', 'c.receive(long); c.step(.25)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.expect(t['ignored'], history=t['valid']['shown'], shown='Éclaireur: '+FIRST, wire='')
        self.expect(t['accepted'], shown='Éclaireur: '+FIRST+'\nÉclaireur: '+LONG, wire='')

    def test_original_detectors_reject_flash_duplicate_and_opaque_cover(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for fault, error, reason in ((FLASH, AssertionError, 'non-native write to chat'),
                                     (COPY, AssertionError, r'incoming\.extra'),
                                     (COVER, LuaError, 'opaque_cover overlaps chat')):
            with self.subTest(reason=reason), self.assertRaisesRegex(error, reason):
                self.compare(FOCUS[:1], chunks, size=(1024, 768), fault=fault)


if __name__ == '__main__':
    unittest.main()
