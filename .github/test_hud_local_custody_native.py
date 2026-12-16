"""Local multiplayer host: bleedout expiry -> native custody/spectator -> spawn handoff.

Portable checks exercise the mod over a populated spectator HUD, not a second copy
of the game state machine. Set KYOHUD_PD2_LUA for the actual death, trade queue,
controller, clock selection, spawn request and state exit. No Diesel rendering.
"""
import json
import os
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime

import test_hud_local_downed_native as downed

HERE = Path(__file__).resolve().parent
WAIT = 'ingame_waiting_for_respawn'
FULL = ('managers/hud/hudplayercustody', 'managers/trademanager', 'states/ingamewaitingforrespawn')
EXTRA = {
    'managers/hudmanager': ('HUDManager', 'alive exists visible clear_weapons _get_mugshot_data _set_mugshot_state set_mugshot_normal set_mugshot_custody'),
    'managers/hudmanagerpd2': ('HUDManager', '''_create_custody_hud set_custody_respawn_time set_custody_timer_visibility
        set_custody_respawn_type set_custody_civilians_killed set_custody_trade_delay set_custody_trade_delay_visible
        set_custody_negotiating_visible set_custody_can_be_trade_visible set_player_condition remove_interact'''),
    'managers/playermanager': ('PlayerManager', 'on_enter_custody _is_all_in_custody player_unit player_destroyed need_send_player_status spawned_player spawn_dropin_penalty'),
    'units/beings/player/playerbase': ('PlayerBase', '_unregister pre_destroy set_stats_screen_visible'),
    'units/beings/player/playerdamage': ('PlayerDamage', 'set_invulnerable'),
    'managers/group_ai_states/groupaistatebase': ('GroupAIStateBase', '''on_player_criminal_death all_char_criminals all_player_criminals
        all_criminals all_hostages hostage_count all_converted_enemies num_alive_players is_ai_trade_possible
        is_AI_enabled bain_state _determine_spawn_objective_for_criminal_AI set_dropin_hostages_killed'''),
    'managers/enemymanager': ('EnemyManager', '''add_delayed_clbk get_delayed_clbk_exec_t is_clbk_registered
        remove_delayed_clbk _update_queued_tasks all_civilians all_enemies'''),
    'network/base/basenetworksession': ('BaseNetworkSession', 'peer all_peers peer_by_unit spawn_member_by_id'),
    'network/base/networkpeer': ('NetworkPeer', 'synched character is_vr _get_old_entry spawn_unit set_unit'),
    'states/ingamestandard': ('IngameStandardState', 'at_enter at_exit'),
    'tweak_data/playertweakdata': ('PlayerTweakData', '_set_normal _set_overkill'),
}
CONTEXTS = tuple(dict.fromkeys((*downed.CLASSES, *downed.METHODS, *FULL, *EXTRA)))


def definitions(path, symbols):
    if not path.is_file():
        raise unittest.SkipTest(f'PAYDAY 2 source unavailable: {path}')
    src = downed.read(path)
    for symbol in symbols:
        match = re.search(rf'^function {re.escape(symbol)}\([^\n]*\).*?^end$', src, re.M | re.S)
        if not match:
            raise AssertionError(f'missing native {symbol} in {path}')
        yield symbol, match[0]


def game_chunks():
    checkout = os.environ.get('KYOHUD_PD2_LUA')
    if not checkout:
        raise unittest.SkipTest('set KYOHUD_PD2_LUA for original custody/spectator methods')
    chunks = list(downed.original_chunks(checkout))
    chunks.extend(definitions(Path(checkout) / 'core/lib/utils/coreevent.lua', ['callback']))
    for module in (*FULL, *EXTRA):
        path = Path(checkout) / 'lib' / (module + '.lua')
        if module in FULL:
            if not path.is_file():
                raise unittest.SkipTest(f'PAYDAY 2 source unavailable: {path}')
            chunks.append((module, downed.read(path)))  # Keep the file-local vector bindings.
        else:
            cls, methods = EXTRA[module]
            chunks.extend(definitions(path, (f'{cls}:{method}' for method in methods.split())))
    return chunks


# Data at the GUI boundary only. The optional original replay independently proves
# who publishes these values, what 00:00 means, and when custody actually ends.
PORTABLE_VIEW = '''
local root=c.screen.panel:panel({name="custody_panel"})
for _,pair in ipairs({{"timer","01:59"},{"timer_msg","HUD_RESPAWNING_IN"},
                       {"civilians_killed","HUD_CIVILIANS_KILLED:00"},{"trade_delay","HUD_TRADE_DELAY:00:04"}}) do
    root:text({name=pair[1],text=pair[2]})
end
c.screen.trade_text1:set_text('MENU_SPECTATOR_BEING_TRADED'); c.screen.trade_text1:hide()
c.screen.trade_text2:set_text('MENU_SPECTATOR_BEING_TRADED_HESITANT_BAIN'); c.screen.trade_text2:show()
'''


def boot(mod, originals=None, fault=None, timed=True):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = downed.ROOT.as_posix() + '/'
    lua.execute(downed.STUBS + downed.ROSTER_SETUP)
    lua.execute(downed.read(downed.FIXTURE / 'host.lua'), name='@downed/host')
    lua.execute(downed.read(HERE / 'local_custody_native.lua'), name='@custody/host')
    lua.execute('s=scene; c=custody; hud=s.hud; d=s.damage; math.randomseed(17)')
    for name, src in originals if originals is not None else [('downed/portable', downed.read(downed.FIXTURE / 'portable.lua'))]:
        lua.execute(src, name='@pd2/' + name)
    if mod:
        hooks = json.loads(downed.read(downed.ROOT / 'mod.txt'))['hooks']
        for module in CONTEXTS:
            context = 'lib/' + module
            lua.globals().RequiredScript = context
            for hook in hooks:
                if hook['hook_id'] == context:
                    path = hook['script_path']
                    lua.globals().s.writer = path
                    lua.execute(downed.read(downed.ROOT / path), name='@' + path)
        lua.globals().s.writer = None
        lua.execute('kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true')
    if fault:
        lua.execute(fault, name='@custody/injected_fault')
    if originals is not None:
        lua.globals().timed = timed
        lua.execute('''
            if timed then PlayerTweakData._set_normal(tweak_data.player) else PlayerTweakData._set_overkill(tweak_data.player) end
            managers.trade=TradeManager:new(); c.view=IngameWaitingForRespawnState:new(game_state_machine)
            assert(c.view.GUI_SPECTATOR==PlayerBase.PLAYER_CUSTODY_HUD)
        ''')
    lua.execute('s.bind_hooks(); hud:_create_downed_hud()')
    lua.execute('hud:_create_custody_hud()' if originals is not None else PORTABLE_VIEW)
    if originals is not None:
        lua.execute('IngameStandardState:at_enter()')
    lua.execute('hud:init_finalize(); hud:update(s.time,0.1)')
    if mod:
        lua.execute('assert(s.calls.KyohHUD_Runtime_InitFinalize==1 and s.card_health()=="75%")')
    else:
        lua.execute('assert(#Hooks._all==0 and not kyohud.hud.runtime)')
    return lua


COMMON = (
    ('pre', 'c.step(0.5)'),  # separate the native one-second trade tick from the instant of death
    ('down', 'd:set_health(0); d:set_armor(0); d:_check_bleed_out(false); c.flush()'),
    ('still_downed', 'c.advance_to(s.time+29.5); assert(d._downed_timer==0.5)'),
    ('death', 'c.step(0.5)'),  # deletion and queued transition, not spectator entry yet
    ('enter', 'c.flush()'),
    ('spectating', 'c.step(0)'),
    ('next', 'c.bindings.right(); c.step(0.5)'),
    ('previous', 'c.bindings.left(); c.until_offset(1)'),
    ('trade_delay_over', 'c.until_offset(5)'),
)
AUTO = (
    ('display_zero', 'c.until_offset(119.75)'), ('deadline', 'c.until_offset(120)'),
    ('fade', 'c.until_offset(120.25)'), ('fade_boundary', 'c.until_offset(123.25)'),
    ('spawned', 'c.until_offset(123.5)'),
    ('returned', 'c.flush(); c.step(0.5)'),
)
NO_AUTO = (('still_waiting', 'c.until_offset(124)'),)
TRADE = (
    ('dialog', 'c.add_hostage(); c.step(0.125); c.run_delayed("TradeManager")'),
    ('offered', 'c.finish_voice(); c.run_delayed("TradeManager"); c.step(0.125)'),
    ('withdrawn', 'c.lose_hostage(); c.step(0.125)'),
    ('offered_again', '''c.add_hostage(); c.step(0.125); c.run_delayed("TradeManager");
                         c.finish_voice(); c.run_delayed("TradeManager")'''),
    ('accepted', 'c.accept_hostage()'),
    ('release_deadline', 'c.advance_to(assert(managers.enemy:get_delayed_clbk_exec_t("Respawn_criminal_on_trade")))'),
    ('released', 'c.step(0.125)'),
    ('returned', 'c.flush(); c.step(0.5)'),
)
SURFACE = (
    ('pre', ''),
    ('shown', '''s.queued="ingame_waiting_for_respawn"; s.flush_transition(); s.pm._players={};
                 s.session:local_peer()._unit=nil;
                 hud:show(PlayerBase.PLAYER_CUSTODY_HUD); s.frame(0.1)'''),
    ('updated', 's.frame(0.01); s.frame(0.1)'),
    ('no_clock', '''local p=c.screen.panel:child("custody_panel"); p:child("timer"):hide();
                    p:child("timer_msg"):hide(); s.frame(0.1)'''),
    ('closed', 'hud:hide(PlayerBase.PLAYER_CUSTODY_HUD); s.frame(0.1)'),
)


def replay(mod, steps, originals, timed, fault=None):
    lua = boot(mod, originals, fault, timed)
    trace = {}
    for phase, action in steps:
        lua.execute(action, name='@custody/' + phase)
        trace[phase] = dict(lua.globals().c.snapshot().items())
        if mod and phase in ('shown', 'spectating'):
            before = lua.eval('assert(s.calls.KyohHUD_Runtime_Update)')
        if mod and phase in ('updated', 'next'):
            if lua.eval('s.calls.KyohHUD_Runtime_Update') <= before:
                raise AssertionError('no HUD update callback ran while watching a teammate')
        if mod and phase == 'still_downed':
            lua.execute('assert(s.calls.KH_ResetWeaponStreaks_on_downed==1 and s.card_health()=="0%")')
        if mod and phase == 'returned':
            lua.execute('assert(s.calls.KH_RegisterFlashGrenadeListener==1 and s.card_health()=="100%")')
    c, s = lua.globals().c, lua.globals().s
    return trace, list(c.written.values()), list(s.native_writes.values()), list(c.foreign.values()) + list(s.mod_writes.values())


class LocalCustodyNativeTests(unittest.TestCase):
    def compare(self, steps, originals=None, timed=True, fault=None):
        base, writes, down_writes, none = replay(False, steps, originals, timed)
        self.assertEqual(none, [])
        active, tracked, down_tracked, foreign = replay(True, steps, originals, timed, fault)
        self.assertEqual(foreign, [], 'KyoHUD wrote to a native spectator or downed HUD')
        for phase, _ in steps:
            for key in sorted(active[phase].keys() | base[phase].keys()):
                self.assertEqual(active[phase].get(key), base[phase].get(key), f'{phase}.{key}')
        self.assertEqual(tracked, writes, 'native spectator writes changed')
        self.assertEqual(down_tracked, down_writes, 'native downed/parent writes changed')
        return base

    def expect(self, trace, phase, **fields):
        for key, value in fields.items():
            self.assertEqual(trace[phase].get(key), value, f'{phase}.{key}')

    def test_portable_populated_native_hud_survives_updates_and_hide(self):
        trace = self.compare(SURFACE)
        self.expect(trace, 'pre', custody=False, clocks=0, titles=0)
        for phase in ('shown', 'updated'):
            self.expect(trace, phase, custody=True, clocks=1, titles=1, clock='01:59', title='HUD_RESPAWNING_IN',
                        delay='HUD_TRADE_DELAY:00:04', delay_visible=True, negotiating=True, negotiations=1, offers=0)
        self.expect(trace, 'no_clock', custody=True, clocks=0, titles=0, delay_visible=True)
        self.expect(trace, 'closed', custody=False, clocks=0, titles=0, delay_visible=False)

    def test_detects_transient_parent_hide_even_if_restored(self):
        with self.assertRaisesRegex(AssertionError, 'KyoHUD wrote to a native spectator'):
            self.compare(SURFACE, fault='''
                Hooks:PostHook(HUDManager,"update","InjectedSpectatorWriter",function()
                    local p=c.screen.panel; if p:visible() then p:hide(); p:show() end
                end)
            ''')

    def test_detects_second_negotiation_on_ordinary_hud(self):
        with self.assertRaisesRegex(AssertionError, r'shown\.negotiations'):
            self.compare(SURFACE, fault='''
                Hooks:PostHook(HUDManager,"update","InjectedSecondNotice",function()
                    local notice=c.screen.trade_text2
                    if c.screen.panel:visible() and notice:visible() and not c.duplicate then
                        c.duplicate=kyohud.hud.runtime._root_panel:text({name="extra_notice",text=notice:text()})
                    end
                end)
            ''')

    def check_entry(self, trace, timed):
        self.expect(trace, 'pre', active='ingame_standard', playing=True, custody=False, downed=False, unit=101, peer_unit=101)
        self.expect(trace, 'still_downed', active='ingame_bleed_out', queued='ingame_bleed_out', unit=101,
                    old_alive=True, custody=False, downed=True, in_queue=0, deaths=None)
        self.expect(trace, 'death', active='ingame_bleed_out', queued=WAIT, downed=True, custody=False, unit=None,
                    old_alive=False, peer_unit=None, in_queue=1, penalty=5, deaths=1, synced_dead=1,
                    mission='player_in_custody,player_criminal_death', events='on_enter_bleedout')
        self.expect(trace, 'enter', active=WAIT, queued=WAIT, custody=True, downed=False, watch=201,
                    playing=False, condition='mugshot_in_custody', negotiating=True, negotiations=1, can_trade=False,
                    offers=0, delay='HUD_TRADE_DELAY:00:05', delay_visible=True,
                    killed='HUD_CIVILIANS_KILLED:00', killed_visible=True, controls=True)
        for phase in ('spectating', 'next', 'previous', 'trade_delay_over'):
            self.expect(trace, phase, custody=True, black=False, downed=False, unit=None, active=WAIT, queued=WAIT,
                        pm_state='standard', clock_visible=timed, title_visible=timed, clocks=int(timed),
                        titles=int(timed), spawns=0, fades=0, ready=None)
        self.expect(trace, 'spectating', watch=201, eye=1000-150)
        # GameSetup updates the state/HUD before TradeManager: the new queue
        # penalty and the previously published number can coexist for this frame.
        self.expect(trace, 'next', watch=301, eye=2000-150, penalty=4, delay='HUD_TRADE_DELAY:00:05')
        self.expect(trace, 'previous', watch=201, eye=1000-150, delay='HUD_TRADE_DELAY:00:04')
        self.expect(trace, 'trade_delay_over', penalty=0, in_queue=1, negotiating=False,
                    delay_visible=False, killed_visible=False, can_trade=False)

    def test_original_timed_respawn_waits_for_deadline_fade_and_new_unit(self):
        trace = self.compare(COMMON + AUTO, game_chunks())
        self.check_entry(trace, True)
        self.expect(trace, 'spectating', clock='02:00', title='HUD_RESPAWNING_IN')
        self.expect(trace, 'next', clock='01:59')
        for phase in ('display_zero', 'deadline'):
            self.expect(trace, phase, clock='00:00', clock_visible=True, active=WAIT, queued=WAIT,
                        unit=None, ready=None, in_queue=1, fades=0, spawns=0)
        for phase in ('fade', 'fade_boundary'):
            self.expect(trace, phase, active=WAIT, queued=WAIT, auto=None, ready=trace['enter']['time']+120.25+3,
                        unit=None, custody=True, in_queue=1, fades=1, spawns=0)
        self.expect(trace, 'spawned', custody=True, unit=102, peer_unit=102, old_alive=False,
                    active=WAIT, queued='ingame_standard', spawn_source='IngameWaitingForRespawnState',
                    in_queue=0, fades=1, spawns=1, network='set_trade_countdown,set_trade_death,set_trade_spawn,set_unit')
        self.expect(trace, 'returned', unit=102, active='ingame_standard', playing=True, condition='mugshot_normal', old_alive=False, custody=False,
                    downed=False, clocks=0, titles=0, controls=False, ready=None, spawns=1, events='on_enter_bleedout')

    def test_original_without_auto_respawn_trade_eligibility_is_not_a_respawn(self):
        trace = self.compare(COMMON + NO_AUTO, game_chunks(), timed=False)
        self.check_entry(trace, False)
        self.expect(trace, 'still_waiting', active=WAIT, queued=WAIT, unit=None, watch=201, custody=True,
                    clocks=0, titles=0, clock_visible=False, title_visible=False, auto=None, ready=None,
                    in_queue=1, penalty=0, negotiating=False, spawns=0, fades=0)

    def test_original_hostage_offer_withdrawal_and_completed_exchange(self):
        trace = self.compare(COMMON + TRADE, game_chunks(), timed=False)
        self.check_entry(trace, False)
        for phase in ('dialog', 'offered', 'withdrawn', 'offered_again', 'accepted', 'release_deadline'):
            self.expect(trace, phase, active=WAIT, queued=WAIT, unit=None, peer_unit=None, custody=True,
                        in_queue=1, penalty=0, clocks=0, negotiating=False, fades=0, spawns=0)
        self.expect(trace, 'dialog', can_trade=False, voice=True)
        for phase in ('offered', 'offered_again'):
            self.expect(trace, phase, can_trade=True, offers=1, negotiations=0, offer_text='MENU_SPECTATOR_BEING_TRADED', pending=False)
        self.expect(trace, 'withdrawn', can_trade=False, offers=0, pending=False)
        for phase in ('accepted', 'release_deadline'):
            self.expect(trace, phase, pending=True)
        # Unlike automatic respawn, the accepted trade spawns on the host from
        # the trade callback, not from a later spectator update after fade-in.
        self.expect(trace, 'released', active=WAIT, queued='ingame_standard', custody=True, unit=102,
                    peer_unit=102, spawn_source='clbk_respawn_criminal', spawns=1, fades=1, in_queue=0,
                    pending=False, mission='player_in_custody,player_criminal_death,player_release_ai')
        self.expect(trace, 'returned', active='ingame_standard', playing=True, condition='mugshot_normal', custody=False,
                    can_trade=False, offers=0, negotiations=0, downed=False,
                    unit=102, peer_unit=102, clocks=0, titles=0, controls=False, spawns=1, events='on_enter_bleedout')


if __name__ == '__main__':
    unittest.main()
