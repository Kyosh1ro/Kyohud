"""R13.9 — a late layout writer on the existing desktop chat receiver."""
from . import zones
from .model import Scenario, Signal


PATHS = dict(zones.PATHS, ChatManager='managers/chatmanager.lua',
             ConnectionNetworkHandler='network/base/handlers/connectionnetworkhandler.lua',
             MenuManager='managers/menumanager.lua',
             GameStateMachine='utils/game_state_machine/gamestatemachine.lua')
SOURCES = ('HUDManager:_create_hud_chat', 'ConnectionNetworkHandler:send_chat_message',
           'ChatManager:receive_message_by_peer', 'ChatManager:_receive_message',
           'MenuManager:toggle_chatinput', 'GameStateMachine:chatinput_changed_callback',
           'HUDChat:_layout_output_panel', 'HUDChat:enter_key_callback', 'ChatManager:send_message',
           'HUDChat:_animate_fade_output') + zones.EDITOR
LIMITS = ['Chat : concurrence injectée sur une instance après montage. Le relais tiers appelle le calcul '
          'du jeu, sans changer l’arbre. Aucune garantie pour un autre HUD, une classe ou des panneaux modifiés.']
STEPS = {
    'first': 'c.receive(long);c.step(.25)',
    'draft': 'assert(managers.menu:toggle_chatinput());c.step(.25);c.type_text(message)',
    'late': 'claim();c.receive(long);c.step(.001)',
    'foreign': 'wide(chat_setting);c.step(.06)',
    'returned': 'detach();c.receive(long);c.step(.001)',
    'refresh': 'wide(chat_setting);c.step(.06)',
    'enter': "c.key('enter');c.step(.25)",
    'rebuilt': 'hud:_create_hud_chat();c.chat=hud._hud_chat;c.receive(long);c.step(.25)',
    'release': 'wide(false);c.step(.06)',
    'fade': 'c.step(10);c.step(1)',
}
RECEIVER = """
    local original,calls=c.chat,0
    local function other(self,...)
        assert(self==original)
        calls=calls+1
        return HUDChat._layout_output_panel(self,...)
    end
    function claim() original._layout_output_panel=other end
    function detach()
        assert(original._layout_output_panel==other)
        original._layout_output_panel=nil
    end
    function wide(on)
        if kyohud.hud.runtime then
            kyohud.settings.enable_wide_chat=on
            kyohud.hud.runtime:refresh_settings(hud)
        end
    end
    function receiver(local_echo)
        -- Keep measuring focus, the native payload and the last line even on an overlap.
        local clear=c.chat_clear()
        local a,b=c.chat,hud._hud_chat_access
        local slot=rawget(a,'_layout_output_panel')
        local module=kyohud.hud.chat
        local line=a._lines[#a._lines][1]
        local same=#a._lines==#b._lines
        for i,row in ipairs(a._lines) do same=same and row[1]:text()==b._lines[i][1]:text() end
        local out=c.output()
        local ink=c.ink(line)
        local seen=ink and ink[2]<out:world_y()+out:h() and ink[4]>out:world_y()
        return clear,a==original,slot==other,slot==nil,not not (module and module.owner==a),calls,
            out:w(),#a._lines,line:number_of_lines(),not not seen,same,
            a._ws.keyboard~=nil,not not a:input_focus(),not not hud:chat_focus(),
            a._input_panel:child('input_text'):text(),game_state_machine:is_controller_enabled(),
            table.concat(c.wire,';'),#c.foreign,#s.mod_writes,
            line:text()==(local_echo and 'Gant: '..message or 'Éclaireur: '..long),
            not not (kyohud._placement and kyohud._placement.chat)
    end
"""
FIELDS = ('clear original foreign plain owner calls width lines rows seen same keyboard focus manager draft '
          'control wire writes native content reserved').split()


CASES = {'chat': True, 'stock_chat': False}


def boot(ref, modded, wide=True):
    vm, _ = zones.boot(ref, modded, (1280, 800), 13, style=1, wide=wide)
    vm.execute(RECEIVER, name='@hud_parity/handoff')
    vm.globals().chat_setting = wide
    return vm


def replay(ref, modded):
    trace = {}
    for prefix, wide in CASES.items():
        vm = boot(ref, modded, wide)
        for key, action in STEPS.items():
            vm.execute(action, name='@handoff/' + key)
            row = vm.globals().receiver(key == 'enter')
            trace[prefix + '.' + key] = dict(zip(FIELDS, row, strict=True))
    return trace


def check(e, frames, modded):
    for name, row in frames.items():
        prefix, key = name.split('.')
        focused = key in ('draft', 'late', 'foreign', 'returned', 'refresh')
        foreign = key in ('late', 'foreign')
        wide = modded and CASES[prefix] and key in ('first', 'draft', 'refresh', 'enter', 'rebuilt')
        sent = key in ('enter', 'rebuilt', 'release', 'fade')
        count = {'late': 2, 'foreign': 2, 'returned': 3, 'refresh': 3, 'enter': 4}.get(key, 1)
        expected = dict(clear=True, original=key not in ('rebuilt', 'release', 'fade'),
                        foreign=foreign, plain=not foreign and not wide, owner=wide,
                        calls=int(key not in ('first', 'draft')), width=380 if wide else 300,
                        lines=count, rows=1 if key == 'enter' else 4 if wide else 5,
                        seen=key != 'fade', same=True, keyboard=focused, focus=focused, manager=focused,
                        draft='Prêt côté cour.' if focused else '', control=not focused,
                        wire='1:send_chat_message:1:Prêt côté cour.' if sent else '',
                        writes=0, native=0, content=True, reserved=modded and key != 'fade')
        for field, value in expected.items():
            e.expect(name + '.' + field, row[field], value)


WITNESS = 'test_hud_parity_lifecycle.ChatHandoff.test_stock_receiver_keeps_the_draft_and_sends_once'


def signal(prefix, wide):
    label = 'Chat élargi' if wide else 'Chat standard'
    scene = Scenario('R13.9 · Chat', 'Client', label + ', 13 buffs, tiers installé pendant une saisie.',
                     'Mise à jour 1 ms à chaque changement de relais, puis rafraîchissement du HUD.',
                     'Départ du tiers, envoi, reconstruction, désactivation et fin du fondu.' if wide else
                     'Départ du tiers, envoi, reconstruction et fin du fondu, sans activer l’élargissement.',
                     'Le tiers garde son relais ; le chat peut croiser la rangée fixe.',
                     'Recevoir un long message en saisie pendant le conflit puis après son retrait ; valider une fois.')
    contract = ('Reprendre 380 au rafraîchissement qualifié, revenir à 300 à la désactivation.' if wide else
                'Conserver la largeur native de 300 sans installer de relais, même au rafraîchissement.')
    return Signal('chat.relay' if wide else 'chat.stock',
                  'Relais tardif sur le chat de braquage' if wide else 'Relais tardif sur le chat standard',
                  'P1', scene, SOURCES,
                  'RPC et clavier → ChatManager → HUDChat → observation des zones de combat',
                  'Dernière ligne, hauteur de texte, clavier, brouillon, envoi et emprise des surfaces visibles.',
                  f'Réserver le chat hors buffs fixes sans réécrire le tiers. {contract} Conserver les deux historiques.',
                  tuple(prefix + '.' + k for k in STEPS), check, WITNESS)


SIGNALS = tuple(signal(prefix, wide) for prefix, wide in CASES.items())
