"""Local desktop stealth meter. Compare vanilla and KyoHUD, not observer waypoints.

Portable checks use populated UI inputs. Set KYOHUD_PD2_LUA for the real guard
callback, host aggregation, client RPC, HUD factory and animation coroutines.
"""
import json
import os
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime
import test_hud_local_downed_native as downed
from test_hud_local_custody_native import definitions

HERE = Path(__file__).resolve().parent
METHODS = {
    'units/beings/player/playermovement': ('PlayerMovement', 'clbk_attention_notice_sneak on_suspicion _calc_suspicion_ratio_and_sync _feed_suspicion_to_hud clbk_enemy_weapons_hot'),
    'units/beings/player/huskplayermovement': ('HuskPlayerMovement', '_feed_suspicion_to_hud'),
    'network/handlers/unitnetworkhandler': ('UnitNetworkHandler', 'suspicion'),
    'managers/hudmanager': ('HUDManager', 'script'),
    'managers/hudmanagerpd2': ('HUDManager', '_create_suspicion set_suspicion'),
}
HUD = 'managers/hud/hudsuspicion'
CONTEXTS = ('managers/playermanager', 'units/beings/player/playerdamage', HUD, *METHODS)


def game_chunks():
    where = os.environ.get('KYOHUD_PD2_LUA')
    if not where:
        raise unittest.SkipTest('set KYOHUD_PD2_LUA for the native suspicion replay')
    root = Path(where)
    yield from definitions(root/'core/lib/utils/coreevent.lua', ('wait', 'over'))
    yield HUD, downed.read(root/'lib'/(HUD+'.lua'))
    for module, (cls, names) in METHODS.items():
        path = root/'lib'/(module+'.lua')
        yield from definitions(path, (f'{cls}:{name}' for name in names.split()))
        if cls == 'HuskPlayerMovement':
            for name in ('on_suspicion', '_calc_suspicion_ratio_and_sync'):
                match = re.search(rf'^HuskPlayerMovement\.{name} = PlayerMovement\.{name}$', downed.read(path), re.M)
                if not match:
                    raise AssertionError(f'missing native husk alias: {name}')
                yield name, match[0]


def boot(mod, *, chunks=(), host=True, fault=None, size=(1920, 1080)):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = downed.ROOT.as_posix()+'/'
    lua.execute(downed.STUBS+downed.ROSTER_SETUP)
    lua.execute(downed.read(downed.FIXTURE/'host.lua'), name='@downed/host')
    lua.execute(downed.read(HERE/'local_suspicion_native.lua'), name='@suspicion/host')
    lua.execute('s=scene; k=suspicion_scene; hud=s.hud; rpc=s.rpc')
    for name, src in chunks:
        lua.execute(src, name='@pd2/'+name)
    lua.globals().k.prepare(host)
    if mod:
        hooks = json.loads(downed.read(downed.ROOT/'mod.txt'))['hooks']
        for module in CONTEXTS:
            context = 'lib/'+module
            lua.globals().RequiredScript = context
            for hook in hooks:
                if hook['hook_id'] == context:
                    path = hook['script_path']
                    lua.globals().s.writer = path
                    lua.execute(downed.read(downed.ROOT/path), name='@'+path)
        lua.globals().s.writer = None
        lua.execute('kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true')
        if fault:
            lua.execute(fault, name='@fault')
    else:
        lua.execute('assert(#Hooks._all==0 and not kyohud.hud.runtime)')
    lua.eval('function(w,h) s.player.panel:set_shape(0,0,w,h) end')(*size)
    lua.execute('s.bind_hooks()')
    lua.execute('hud:_create_suspicion(s.player)' if chunks else 'k.portable_surface()')
    lua.execute('k.remember(); hud:init_finalize(); hud:update(s.time,.1)')
    return lua


PORTABLE = (
    ('idle', ''),
    ('partial', 'k.panel:show(); k.left:set_color(Color(.8,1,1)); k.right:set_color(Color(.8,1,1)); k.eye:set_alpha(1); k.exclam:set_alpha(.2); k.ticks(2)'),
    ('clear', 'k.panel:hide(); k.ticks(1)'),
)
HOST = (
    ('idle', ''),
    ('low', 'k.m:clbk_attention_notice_sneak(k.a,.25); k.ticks(4)'),
    ('high', 'k.m:clbk_attention_notice_sneak(k.b,.75); k.ticks(4)'),
    ('unchanged', 'k.m:clbk_attention_notice_sneak(k.a,.25); k.ticks(1)'),
    ('lower_remains', 'k.m:clbk_attention_notice_sneak(k.b,false); k.ticks(4)'),
    ('clearing', 'k.m:clbk_attention_notice_sneak(k.a,false); k.ticks(1)'),
    ('clear', 'k.ticks(24)'),
    ('restarted', 'k.m:clbk_attention_notice_sneak(k.a,.5); k.ticks(4)'),
    ('alarm', 'k.whisper=false; k.m:clbk_enemy_weapons_hot(); k.ticks(24)'),
)
CLIENT = (
    ('idle', ''),
    ('other', 'rpc:suspicion(1,255,s.sender); rpc:suspicion(99,127,s.sender); k.ticks(4)'),
    ('partial', 'rpc:suspicion(2,127,s.sender); k.ticks(4)'),
    ('numeric_full', 'rpc:suspicion(2,254,s.sender); k.ticks(4)'),
    ('pending', 'rpc:suspicion(2,255,s.sender)'),
    ('detected', 'k.ticks(4)'),
    ('clearing', 'rpc:suspicion(2,0,s.sender); k.ticks(1)'),
    ('clear', 'k.ticks(56)'),
)


def replay(mod, steps, chunks, host, fault=None):
    lua = boot(mod, chunks=chunks, host=host, fault=fault)
    states = {}
    for phase, action in steps:
        lua.execute(action, name='@suspicion/'+phase)
        states[phase] = dict(lua.globals().k.snapshot().items())
        if mod:
            if lua.globals().s.card_health() != '75%':
                raise AssertionError(f'{phase}: player card not rendered')
            if phase == 'idle':
                initial = lua.eval('assert(s.calls.KyohHUD_Runtime_Update)')
            elif phase == 'clear' and lua.eval('s.calls.KyohHUD_Runtime_Update') <= initial:
                raise AssertionError('no live KyoHUD update')
    return states, [*lua.globals().k.writes.values(), *lua.globals().s.mod_writes.values()]


class SuspicionNativeTests(unittest.TestCase):
    def compare(self, steps, *, original=False, host=True, fault=None):
        chunks = tuple(game_chunks()) if original else ()
        clean, writes = replay(False, steps, chunks, host)
        self.assertFalse(writes)
        mod, writes = replay(True, steps, chunks, host, fault)
        self.assertFalse(writes, 'KyoHUD wrote to native suspicion or its HUD parent: '+str(writes[:2]))
        for phase, baseline in clean.items():
            self.assertEqual((baseline['copies'], baseline['extra']), (0, 0))
            self.assertEqual((mod[phase]['copies'], mod[phase]['extra']), (0, 0), f'{phase}: duplicate suspicion display')
            self.assertEqual(mod[phase], baseline, phase)
        return clean

    def meter(self, state, *, left, exclam):
        self.assertTrue(state['visible'] and state['left_visible'] and state['right_visible'])
        self.assertAlmostEqual(state['left'], left)
        self.assertAlmostEqual(state['right'], left)
        self.assertAlmostEqual(state['exclam'], exclam)
        self.assertEqual(state['eye'], 1)

    def test_portable_populated_overlay_and_return(self):
        t = self.compare(PORTABLE)
        self.assertFalse(t['idle']['visible'])
        self.meter(t['partial'], left=.8, exclam=.2)
        self.assertFalse(t['clear']['left_visible'])

    def test_rejects_same_value_native_setter(self):
        with self.assertRaisesRegex(AssertionError, 'KyoHUD wrote to native suspicion'):
            self.compare(PORTABLE, fault='''Hooks:PostHook(HUDManager,'update','InjectedWriter',function()
                if k.panel:visible() then k.eye:set_alpha(k.eye:alpha()) end end)''')

    def test_rejects_second_meter_outside_native_tree(self):
        with self.assertRaisesRegex(AssertionError, 'partial: duplicate suspicion display'):
            self.compare(PORTABLE, fault='''Hooks:PostHook(HUDManager,'update','InjectedMeter',function()
                if k.panel:visible() and not k.copy then k.copy=s.full.panel:bitmap({texture='test/alternate_detection_dial'}) end end)''')

    def test_original_host_observers_release_individually_then_alarm_clears(self):
        t = self.compare(HOST, original=True)
        self.assertFalse(t['idle']['visible'])
        for phase in ('low', 'lower_remains'):
            self.meter(t[phase], left=.7, exclam=0)
            self.assertEqual(t[phase]['source'], .25)
        self.meter(t['high'], left=.9, exclam=.6)
        self.assertEqual(t['high']['wire'], '1:64,1:191')
        self.assertEqual(t['unchanged']['wire'], t['high']['wire'])
        self.assertEqual(t['lower_remains']['wire'], '1:64,1:191,1:64')
        self.assertIs(t['clearing']['source'], False)
        self.assertTrue(t['clearing']['visible'])
        self.assertFalse(t['clear']['visible'] or t['clear']['anim'])
        self.meter(t['restarted'], left=.8, exclam=.2)
        self.assertFalse(t['alarm']['visible'] or t['alarm']['anim'])
        self.assertEqual(t['alarm']['wire'], '1:64,1:191,1:64,1:0,1:127,1:0')
        self.assertNotIn('hud_suspicion_discovered', t['alarm']['sounds'])

    def test_original_client_full_meter_is_not_a_confirmed_detection(self):
        t = self.compare(CLIENT, original=True, host=False)
        self.assertIs(t['other']['remote'], True)
        self.assertFalse(t['other']['visible'] or t['other']['sounds'])
        self.meter(t['partial'], left=.8, exclam=.2)
        self.meter(t['numeric_full'], left=1, exclam=1)
        self.assertNotIsInstance(t['numeric_full']['source'], bool)
        self.assertEqual(t['numeric_full']['source'], 1)
        self.assertIs(t['pending']['source'], True)
        self.assertFalse(t['numeric_full']['detected'] or t['pending']['detected'])
        self.assertEqual(t['pending']['sounds'], 'hud_suspicion_start')
        self.assertTrue(t['detected']['detected'])
        self.assertEqual(t['detected']['label'], 'HUD_SUSPICION_DETECTED')
        self.assertIs(t['clearing']['source'], False)
        self.assertTrue(t['clearing']['visible'])
        self.assertFalse(t['clear']['visible'] or t['clear']['detected'] or t['clear']['anim'])
        self.assertEqual(t['clear']['sounds'], 'hud_suspicion_start,hud_suspicion_discovered')
        self.assertEqual(t['clear']['wire'], '')
