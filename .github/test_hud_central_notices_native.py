"""P2: native presenter FIFO and replaceable hints are independent HUD channels.

Compare the same publications with/without KyoHUD. Localized fixture strings
and text metrics stand in for game assets; no pixel or VR qualification.
"""
from itertools import product
import unittest

from lupa.luajit21 import LuaError

import hud_notice_fixture as fixture

FULL = ('lib/utils/game_state_machine/gamestatefilters', 'lib/managers/hud/hudobjectives',
        'lib/managers/hud/hudpresenter', 'lib/managers/hud/hudhint',
        'lib/managers/actionmessagingmanager', 'lib/managers/hintmanager')
METHODS = {
    'core/lib/utils/coreevent': 'callback wait',
    'lib/setups/setup': 'Setup:add_end_frame_clbk Setup:end_update',
    'lib/utils/game_state_machine/gamestatemachine': 'GameStateMachine:verify_game_state',
    'lib/network/base/handlers/basenetworkhandler': 'BaseNetworkHandler._verify_gamestate BaseNetworkHandler._verify_sender',
    'lib/network/base/basenetworksession': 'BaseNetworkSession:peer_by_user_id',
    'lib/network/base/networkpeer': 'NetworkPeer:user_id',
    'lib/network/handlers/unitnetworkhandler': 'UnitNetworkHandler:sync_show_hint',
    'lib/managers/hudmanager': 'HUDManager:script HUDManager:present_mid_text',
    'lib/managers/hudmanagerpd2': 'HUDManager:_create_present_panel HUDManager:present HUDManager:_create_hint HUDManager:show_hint HUDManager:stop_hint',
}
CONTEXTS = ('lib/managers/playermanager', 'lib/units/beings/player/playerdamage', *FULL, *METHODS)
GATE = 'REJOIGNEZ LE POSTE DE CONTRÔLE AVANT LA FIN DU COMPTE À REBOURS'
PRESS = 'ACTIVEZ LE PANNEAU AVEC [F]'


def boot(mod, chunks, size, scale, fault):
    lua = fixture.scene(('hud_notice_gui.lua', 'central_notices_native.lua'), chunks, mod=mod, contexts=CONTEXTS, fault=fault)
    lua.globals().unicode_upper = str.upper  # Diesel's utf8.to_upper; not Python's model of a message/queue.
    lua.execute('n=notices; utf8.to_upper=function(text) return unicode_upper(text) end')
    panel = lua.globals().s.player.panel
    panel.set_shape(panel, 0, 0, *size)
    if mod:
        lua.globals().kyohud.settings.hud_scale = scale
        lua.execute('kyohud.settings.enable_killfeed=true; kyohud.settings.show_total_score=false')
    lua.execute('n.original()' if chunks is not None else 'n.portable()')
    lua.execute('n.remember(); hud:init_finalize(); n.ticks(1)')
    if mod:
        lua.execute('assert(s.card_health()=="75%"); kyohud:add_kill("Patrouille",5,false)')
    return lua


SURFACE = (('both', 'n.present:show(); n.hint:show(); n.ticks(1)'), ('updated', 'n.ticks(1)'),
           ('hint_only', 'n.present:hide(); n.ticks(1)'), ('closed', 'n.hint:hide(); n.ticks(1)'))
QUEUE = (
    ('start', "n.action('gate'); managers.hint:show_hint('press',-1)"),
    ('pending', "hud:present_mid_text({text='Message sans titre',event='second',time=1}); n.action('done')"),
    ('both', 'n.ticks(12)'),
    ('handoff', 'n.until_deferred()'), ('second_start', 'n.end_frame()'), ('second', 'n.ticks(7)'),
    ('handoff_again', 'n.until_deferred()'), ('third_start', 'n.end_frame()'), ('third', 'n.ticks(7)'),
    ('hint_only', 'n.ticks(54)'), ('stopping', 'hud:stop_hint()'), ('closed', 'n.ticks(8)'),
)
HINTS = (
    ('only_sync', "managers.hint:show_hint('remote',nil,true); n.sync_hint('unknown')"),
    ('first', "managers.hint:show_hint('press',-1); n.ticks(8)"),
    ('cooldown', "managers.hint:show_hint('press',1); n.ticks(1)"),
    ('replacement', "n.sync_hint('remote-fixture')"), ('opening', 'n.ticks(1)'),
    ('timed', 'n.ticks(17)'), ('expired', 'n.ticks(21)'),
    ('again', "managers.hint:show_hint('press',-1); n.ticks(40)"),
    ('limit', "managers.hint:show_hint('press',1)"),
    ('stop_request', 'hud:stop_hint()'), ('stopped', 'n.ticks(8)'),
)


def replay(mod, steps, chunks, size, scale, fault):
    lua = boot(mod, chunks, size, scale, fault)
    n, gui, scene = lua.globals().n, lua.globals().notice_gui, lua.globals().s
    trace = {}
    for phase, action in steps:
        before = gui.draws
        lua.execute(action, name='@notices/' + phase)
        trace[phase] = dict(n.snapshot().items())
        if mod and (phase in ('both', 'updated', 'second', 'timed', 'again') or phase.startswith('item_')):
            if gui.draws <= before or scene.card_health() != '75%':
                raise AssertionError('KyoHUD did not render alongside the native notices')
        if phase == 'both' and chunks is not None:
            n.assert_layout()
    return trace, list(gui.native.values()), [*gui.writes.values(), *scene.mod_writes.values()]


class CentralNoticeTests(unittest.TestCase):
    def compare(self, steps, chunks=None, *, size=(1280, 720), scale=1, fault=None):
        baseline, native, none = replay(False, steps, chunks, size, scale, None)
        active, tracked, foreign = replay(True, steps, chunks, size, scale, fault)
        self.assertEqual(none, [])
        self.assertEqual(foreign, [], 'KyoHUD wrote to a native central notice')
        for phase, _ in steps:
            for k in sorted(baseline[phase].keys() | active[phase].keys()):
                self.assertEqual(active[phase].get(k), baseline[phase].get(k), f'{phase}.{k}')
        self.assertEqual(tracked, native, 'native notice writes changed')
        return baseline

    def expect(self, trace, phase, **fields):
        for key, value in fields.items():
            self.assertEqual(trace[phase].get(key), value, f'{phase}.{key}')

    def test_portable_messages_and_hints_are_independent(self):
        t = self.compare(SURFACE)
        for phase in ('both', 'updated'):
            self.expect(t, phase, done=1, presses=1, titles=1, hint=True, present=True)
        self.expect(t, 'hint_only', done=0, presses=1, titles=0)
        self.expect(t, 'closed', done=0, presses=0, titles=0)

    def test_detects_transient_hint_mutation(self):
        with self.assertRaisesRegex(AssertionError, 'KyoHUD wrote to a native central notice'):
            self.compare(SURFACE, fault="""Hooks:PostHook(HUDManager,'update','InjectedHintWrite',function()
                if n and n.hint:visible() then n.tip:set_text('lost'); n.tip:set_text('ACTIVEZ LE PANNEAU AVEC [F]') end end)""")

    def test_detects_duplicate_hint_drawn_outside_both_native_panels(self):
        with self.assertRaisesRegex(AssertionError, r'both\.presses'):
            self.compare(SURFACE, fault="""Hooks:PostHook(HUDManager,'update','InjectedExtraHint',function()
                if n and n.hint:visible() and not n.extra then n.extra=kyohud.hud.runtime._root_panel:text({
                    name='other_notice',text=n.tip:text(),w=300,h=30}) end end)""")

    def test_original_fifo_handoff_and_long_localized_message_alongside_hint(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        for size, scale in product(((800, 600), (1280, 720)), (.85, 1.10)):
            with self.subTest(saferect=size, hud_scale=scale):
                t = self.compare(QUEUE, chunks, size=size, scale=scale)
                self.expect(t, 'start', width=0, title_vis=False, clip=0, sounds='gate,hint_press', voice='gate_voice', queue=0)
                self.expect(t, 'pending', queue=2, sounds='gate,hint_press', voice='gate_voice')
                self.expect(t, 'both', title='ALPHA:', body=GATE, tip=PRESS, gates=1, titles=1, presses=1,
                            done=0, follows=0, height=68, queue=2, presenting=True)
                self.expect(t, 'handoff', present=False, presenting=False, width=0, pending=1, queue=1,
                            gates=0, follows=0, done=0, presses=1, sounds='gate,hint_press')
                self.expect(t, 'second_start', width=0, pending=0, queue=1, sounds='gate,hint_press,second')
                self.expect(t, 'second', title_vis=False, title='', body='MESSAGE SANS TITRE', height=34,
                            follows=1, gates=0, done=0, presses=1)
                self.expect(t, 'handoff_again', follows=0, done=0, pending=1, queue=0, sounds='gate,hint_press,second')
                self.expect(t, 'third', title='ALPHA:', body='ACCÈS AUTORISÉ', titles=1, done=1, presses=1,
                            follows=0, height=68, sounds='gate,hint_press,second,done', voice='gate_voice')
                self.expect(t, 'hint_only', present=False, queue=0, presenting=False, pending=0, titles=0, done=0, presses=1)
                self.expect(t, 'stopping', hint=True, presses=1)
                self.expect(t, 'closed', hint=False, clip=0, present=False, presses=0, sounds='gate,hint_press,second,done')

    def test_layout_detects_owned_obstruction_without_duplicate_text(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        with self.assertRaisesRegex(LuaError, 'owned content covers a central notice: opaque_cover'):
            self.compare(QUEUE[:3], chunks, fault="""Hooks:PostHook(HUDManager,'update','InjectedCover',function()
                if n and n.hint:visible() and not n.extra then
                    n.extra=kyohud.hud.runtime._root_panel:rect({name='opaque_cover',color=Color.white,
                        x=n.clip:x()+n.hint:x(),y=n.hint:y(),w=24,h=24})
                end end)""")

    def test_original_burst_drains_once_in_order_without_evicting_persistent_hint(self):
        # A finite input burst is not an asserted capacity/policy of the stock presenter.
        size = 8
        steps = [('burst', f"managers.hint:show_hint('press',-1); for i=1,{size} do "
                  "hud:present_mid_text({text='Notice '..i,event='s'..i,time=1}) end")]
        for i in range(1, size + 1):
            steps.append((f'item_{i}', ('n.until_deferred(); n.end_frame(); ' if i > 1 else '') + 'n.ticks(6)'))
        steps.append(('drained', 'n.ticks(24)'))
        t = self.compare(steps, fixture.game_chunks(METHODS, FULL))
        self.expect(t, 'burst', queue=size-1, sounds='hint_press,s1')
        sounds = ['hint_press']
        for i in range(1, size + 1):
            sounds.append(f's{i}')
            self.expect(t, f'item_{i}', body=f'NOTICE {i}', body_copies=1, presses=1, title_vis=False,
                        queue=size-i, pending=0, sounds=','.join(sounds))
        self.expect(t, 'drained', body_copies=0, presenting=False, queue=0, pending=0, sounds=','.join(sounds), presses=1)

    def test_original_hint_cooldown_sync_replacement_expiry_and_stop(self):
        t = self.compare(HINTS, fixture.game_chunks(METHODS, FULL))
        self.expect(t, 'only_sync', hint=False, trigger=0, received=0, sounds='', sent='remote')
        for phase in ('first', 'cooldown'):
            self.expect(t, phase, tip=PRESS, trigger=1, presses=1, received=0, sounds='hint_press')
        self.expect(t, 'replacement', clip=0, presses=0, tip='SUIVEZ LE SIGNAL', received=1, sounds='hint_press,hint_remote')
        self.assertGreater(t['opening']['clip'], 0)
        self.assertLess(t['opening']['clip'], t['timed']['clip'])
        self.expect(t, 'timed', hint=True, presses=0, remote=1, sent='remote')
        self.expect(t, 'expired', hint=False, presses=0, remote=0, clip=0)
        for phase in ('again', 'limit', 'stop_request'):
            self.expect(t, phase, hint=True, presses=1, remote=0, trigger=2, sounds='hint_press,hint_remote,hint_press')
        self.expect(t, 'stopped', hint=False, clip=0, presses=0, remote=0, present=False, sent='remote')


if __name__ == '__main__':
    unittest.main()
