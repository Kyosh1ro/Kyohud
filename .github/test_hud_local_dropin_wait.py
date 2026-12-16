"""Joining client waiting for the host, NOT a dead player waiting to respawn.

Portable checks use populated GUI surfaces. KYOHUD_PD2_LUA adds the original
RPCs, transition queue, spectator/controller, presenter coroutines and local
unit handoff. No sockets, briefing assets, Diesel compositor or game install.
"""
import unittest

import hud_notice_fixture as fixture

BRIEF, WAIT, PLAY = 'ingame_waiting_for_players', 'ingame_waiting_for_spawn_allowed', 'ingame_standard'
TITLE, BODY = 'HUD_WAITING_HOST_ACCEPT_TITLE', 'HUD_WAITING_HOST_ACCEPT_TEXT'
FULL = ('lib/gamemodes/gamemode', 'lib/utils/game_state_machine/gamestatefilters',
        'lib/states/ingameplayerbase', 'lib/states/ingamestandard', 'lib/states/ingamewaitingforrespawn',
        'lib/states/ingamewaitingforspawnallowed', 'lib/managers/hud/hudplayercustody',
        'lib/managers/hud/hudobjectives', 'lib/managers/hud/hudpresenter')
METHODS = {
    'core/lib/utils/coreevent': 'callback wait',
    'core/lib/utils/corecode': 'add_prints',
    'core/lib/utils/game_state_machine/coreinternalgamestate': 'GameState:init GameState:name GameState:gsm GameState:at_enter GameState:at_exit',
    'core/lib/utils/game_state_machine/coregamestatemachine': '''GameStateMachine:add_transition GameStateMachine:change_state GameStateMachine:can_change_state
        GameStateMachine:current_state GameStateMachine:current_state_name GameStateMachine:last_queued_state_name
        GameStateMachine:update GameStateMachine:end_update GameStateMachine:_do_state_change''',
    'lib/utils/game_state_machine/gamestatemachine': '''GameStateMachine:change_state_by_name GameStateMachine:gamemode
        GameStateMachine:is_controller_enabled GameStateMachine:verify_game_state''',
    'lib/states/gamestate': 'GameState:default_transition GameState:set_controller_enabled',
    'lib/setups/setup': 'call_on_next_update call_next_update_functions',
    'lib/network/base/handlers/basenetworkhandler': 'BaseNetworkHandler._verify_gamestate',
    'lib/network/base/handlers/connectionnetworkhandler': 'ConnectionNetworkHandler:set_waiting ConnectionNetworkHandler:kick_to_briefing',
    'lib/network/handlers/unitnetworkhandler': 'UnitNetworkHandler:set_unit',
    'lib/network/base/networkpeer': 'NetworkPeer:set_unit NetworkPeer:waiting_for_player_ready NetworkPeer:set_waiting_for_player_ready',
    'lib/network/base/basenetworksession': '''BaseNetworkSession:peer BaseNetworkSession:server_peer BaseNetworkSession:chk_send_local_player_ready
        BaseNetworkSession:on_set_member_ready''',
    'lib/network/base/clientnetworksession': 'ClientNetworkSession:is_host ClientNetworkSession:on_set_member_ready',
    'lib/managers/playermanager': 'PlayerManager:player_unit PlayerManager:need_send_player_status PlayerManager:spawned_player PlayerManager:_change_player_state',
    'lib/managers/group_ai_states/groupaistatebase': 'GroupAIStateBase:all_char_criminals GroupAIStateBase:all_player_criminals',
    'lib/managers/hudmanager': 'HUDManager:alive HUDManager:exists HUDManager:visible HUDManager:script HUDManager:show HUDManager:hide HUDManager:_validate_components HUDManager:present_mid_text',
    'lib/managers/hudmanagerpd2': '''HUDManager:_create_present_panel HUDManager:present HUDManager:_create_custody_hud
        HUDManager:set_custody_can_be_trade_visible HUDManager:set_custody_negotiating_visible
        HUDManager:set_custody_trade_delay_visible HUDManager:set_custody_timer_visibility HUDManager:set_player_condition''',
}


def boot(mod, originals=None, fault=None):
    lua = fixture.scene(('local_custody_native.lua', 'hud_notice_gui.lua', 'local_dropin_wait.lua'), originals,
                        mod=mod, contexts=(*FULL, *METHODS), fault=fault)
    lua.execute('c=custody; w=dropin_wait')
    lua.execute('w.original()' if originals is not None else 'w.portable()')
    lua.execute('w.remember(); hud:init_finalize()')
    return lua


COMMON = (
    ('start', ''), ('queued', 'w.conn:set_waiting()'), ('entered', 'w.flush()'),
    ('opening', 'w.ticks(1)'), ('open', 'w.until_open(); w.ticks(5)'),
    ('next', 'assert(w.enabled); c.bindings.right(); w.ticks(1)'),
    ('last_hold', 'w.before_expiry()'), ('closing', 'w.ticks(5)'), ('expired', 'w.ticks(12)'),
)
RETURN = (('handoff', 'w.conn:kick_to_briefing()'), ('exit', 'w.flush()'))
SPAWN = (('unknown_peer', 'w.deliver(99)'), ('handoff', 'w.deliver(s.session:local_peer():id())'), ('exit', 'w.flush(); w.ticks(1)'))
SURFACE = (('start', ''), ('shown', f"s.active='{WAIT}'; s.queued=s.active; c.screen.panel:show(); w.panel:show(); w.ticks(1)"),
           ('updated', 'w.ticks(2)'), ('hidden', 'w.panel:hide(); w.ticks(1)'))
TRANSIENT_WRITE = '''Hooks:PostHook(HUDManager,'update','InjectedWriter',function()
    if w.panel:visible() then local v=w.body:visible(); w.body:set_visible(not v); w.body:set_visible(v) end end)'''
DUPLICATE = '''Hooks:PostHook(HUDManager,'update','InjectedDuplicate',function()
    if w.panel:visible() and w.body:visible() and not w.extra then
        w.extra=kyohud.hud.runtime._root_panel:text({name='duplicate',text=w.body:text(),w=350,h=24})
    end end)'''


def replay(mod, steps, originals, fault=None):
    lua = boot(mod, originals, fault)
    w, s, c, gui = lua.globals().w, lua.globals().s, lua.globals().c, lua.globals().notice_gui
    trace = {}
    previous = 0
    for phase, action in steps:
        lua.execute(action, name='@dropin/' + phase)
        trace[phase] = dict(w.snapshot().items())
        if mod and phase in ('shown', 'updated', 'open', 'next', 'last_hold'):
            if gui.draws <= previous:
                raise AssertionError('no KyoHUD combat panel redraw during the waiting notice')
            w.assert_render()  # A visible human name on the mod's own crew card, with no local unit.
            previous = gui.draws
    return (trace, [list(a.values()) for a in (gui.native, c.written, s.native_writes)],
            [entry for a in (gui.writes, c.foreign, s.mod_writes) for entry in a.values()], list(w.frames.values()))


class LocalDropinWaitTests(unittest.TestCase):
    def compare(self, steps, originals=None, fault=None):
        base, writes, none, frames = replay(False, steps, originals)
        active, tracked, foreign, mod_frames = replay(True, steps, originals, fault)
        self.assertEqual(none, [])
        self.assertEqual(foreign, [], 'KyoHUD wrote to a native waiting or spectator surface')
        for phase, _ in steps:
            for key in sorted(base[phase].keys() | active[phase].keys()):
                self.assertEqual(active[phase].get(key), base[phase].get(key), f'{phase}.{key}')
        self.assertEqual(mod_frames, frames, 'visible message or animation diverged between checkpoints')
        self.assertEqual(tracked, writes, 'native write sequence changed')
        return base

    def expect(self, trace, phase, **fields):
        for key, value in fields.items():
            self.assertEqual(trace[phase].get(key), value, f'{phase}.{key}')

    def check_wait(self, t):
        self.expect(t, 'start', active=BRIEF, queued=BRIEF, spectator=False, shown=False, unit=None, peer=None, ready=True)
        self.expect(t, 'queued', active=BRIEF, queued=WAIT, spectator=False, camera=False, controls=False,
                    watch=None, shown=False, titles=0, bodies=0, unit=None, peer=None)
        self.expect(t, 'entered', active=WAIT, queued=WAIT, spectator=True, camera=True, watch=201,
                    controls=True, enabled=False, shown=True, box_w=0, titles=0, bodies=0)
        self.expect(t, 'opening', watch=201, eye=850, enabled=True, titles=0, bodies=0)
        self.assertGreater(t['opening']['box_w'], 0)
        self.assertLess(t['opening']['box_w'], t['open']['box_w'])
        for phase in ('entered', 'opening', 'open', 'next', 'last_hold', 'closing', 'expired'):
            self.expect(t, phase, active=WAIT, queued=WAIT, spectator=True, black=False, camera=True,
                        custody_texts=0, clock=False, caption=False, offer=False, negotiation=False, delay=False, killed=False,
                        title=TITLE, body=BODY, unit=None, peer=None, playing=False, queue=0, readiness='')
        for phase, watch, eye in (('open', 201, 850), ('next', 301, 1850), ('last_hold', 301, 1850)):
            self.expect(t, phase, watch=watch, eye=eye, titles=1, bodies=1, title_vis=True, body_vis=True, shown=True)
        self.expect(t, 'closing', title_vis=False, body_vis=False, titles=0, bodies=0, shown=True)
        self.expect(t, 'expired', title_vis=False, body_vis=False, titles=0, bodies=0, shown=False, presenting=False,
                    watch=301, eye=1850, box_w=0, controls=True)

    def test_return_to_briefing_without_local_unit(self):
        t = self.compare(COMMON + RETURN, fixture.game_chunks(METHODS, FULL))
        self.check_wait(t)
        self.expect(t, 'handoff', active=WAIT, queued=BRIEF, sync=True, brief_sync=None, ready=False, readiness='send,update',
                    spectator=True, camera=True, unit=None, peer=None, flushes=None)
        self.expect(t, 'exit', active=BRIEF, queued=BRIEF, brief_sync=True, spectator=False, controls=False, camera=False,
                    unit=None, peer=None, playing=False, flushes=None)

    def test_replicated_unit_precedes_effective_exit_to_play(self):
        t = self.compare(COMMON + SPAWN, fixture.game_chunks(METHODS, FULL))
        self.check_wait(t)
        self.expect(t, 'unknown_peer', active=WAIT, queued=WAIT, spectator=True, unit=None, peer=None, flushes=None)
        self.expect(t, 'handoff', active=WAIT, queued=PLAY, spectator=True, camera=True, controls=True, playing=False,
                    unit=102, peer=102, flushes=1, readiness='')
        self.expect(t, 'exit', active=PLAY, queued=PLAY, spectator=False, camera=False, controls=False, playing=True,
                    unit=102, peer=102, flushes=1, titles=0, bodies=0)

    def test_portable_populated_notice_and_expiry_do_not_hide_spectator(self):
        t = self.compare(SURFACE)
        for phase in ('shown', 'updated'):
            self.expect(t, phase, active=WAIT, title=TITLE, body=BODY, titles=1, bodies=1,
                        spectator=True, custody_texts=0, clock=False, offer=False, unit=None)
        self.expect(t, 'hidden', spectator=True, title_vis=False, body_vis=False, titles=0, bodies=0, unit=None)

    def test_detects_transient_native_write_even_when_restored(self):
        with self.assertRaisesRegex(AssertionError, 'KyoHUD wrote to a native waiting'):
            self.compare(SURFACE, fault=TRANSIENT_WRITE)

    def test_detects_duplicate_body_outside_presenter(self):
        with self.assertRaisesRegex(AssertionError, r'shown\.bodies'):
            self.compare(SURFACE, fault=DUPLICATE)

    def test_real_animation_rejects_both_injected_faults(self):
        chunks = fixture.game_chunks(METHODS, FULL)
        through_open = COMMON[:5]
        for fault, reason in ((TRANSIENT_WRITE, 'KyoHUD wrote to a native waiting'), (DUPLICATE, r'open\.bodies')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(through_open, chunks, fault=fault)


if __name__ == '__main__':
    unittest.main()
