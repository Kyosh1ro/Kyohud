"""Local host receiving a human revive: native custody clock vs the helper's circle.

Replay identical inputs with no mod, then with the manifest's HUD/player callbacks.
The optional checkout supplies the actual game Lua, not the unavailable GUI script
or Diesel pixels. The portable doubles are not loaded in that replay.
"""
import json
import os
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime

from test_hud_crew import ROSTER_SETUP, STUBS

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name('local_downed_native')
# Full single-purpose HUD classes; select top-level methods from larger game classes.
CLASSES = ('managers/hud/hudplayerdowned', 'managers/menu/circleguiobject', 'managers/hud/hudinteraction')
METHODS = {
    'states/ingamebleedout': ('IngameBleedOutState', 'at_enter update at_exit'),
    'network/handlers/unitnetworkhandler': ('UnitNetworkHandler', 'start_revive_player interupt_revive_player revive_player'),
    'managers/playermanager': ('PlayerManager', 'current_state set_player_state _change_player_state'),
    'units/beings/player/playerdamage': ('PlayerDamage', '''_check_bleed_out on_downed update_downed down_time
        pause_downed_timer unpause_downed_timer get_paused_counter_name_by_peer set_peer_paused_counter
        get_revives need_revive bleed_out arrested revive'''),
    'managers/hudmanager': ('HUDManager', '''script show hide _validate_components pd_start_timer pd_stop_timer
        pd_pause_timer pd_unpause_timer pd_start_progress pd_stop_progress'''),
    'managers/hudmanagerpd2': ('HUDManager', '_create_downed_hud on_downed'),
}


def read(path):
    return path.read_text(encoding='utf-8-sig')


def original_chunks(checkout):
    lib = Path(checkout) / 'lib'
    for module in (*CLASSES, *METHODS):
        path = lib / (module + '.lua')
        if not path.is_file():
            raise unittest.SkipTest(f'PAYDAY 2 source unavailable: {path}')
        source = read(path)
        if module not in METHODS:
            yield module, source
            continue
        cls, names = METHODS[module]
        for name in names.split():
            symbol = f'{cls}:{name}'
            match = re.search(rf'^function {re.escape(symbol)}\([^\n]*\).*?^end$', source, re.M | re.S)
            if not match:
                raise AssertionError(f'missing native method {symbol} in {path}')
            yield symbol, match[0]


# Leave 26 seconds on the first attempt, 25 on the second. Advance the scheduler
# independently of HUDManager:update to inspect both sides of the mid-help update.
STEPS = (
    ('ready', ''),
    ('downed', 'd:set_health(0); d:set_armor(0); d:_check_bleed_out(false); s.flush_transition()'),
    ('elapsed', 's.frame(4)'),
    ('started', 'rpc:start_revive_player(6,s.sender)'),
    ('half_before_hud', 's.advance(3)'),
    ('half_after_hud', 'hud:update(s.time,3)'),
    ('interrupted', 'rpc:interupt_revive_player(s.sender)'),
    ('resumed', 's.frame(1)'),
    ('restarted', 'rpc:start_revive_player(6,s.sender)'),
    ('full', 's.frame(6)'),
    ('awaiting_confirmation', 's.frame(0.125)'),
    ('confirmed', 'rpc:revive_player(0,0,s.sender)'),
    ('exited', 's.flush_transition(); s.frame(0.125)'),
)


def replay(*, mod, originals=None, inject=None):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = ROOT.as_posix() + '/'
    lua.execute(STUBS + ROSTER_SETUP)
    lua.execute(read(FIXTURE / 'host.lua'), name='@downed/host')
    chunks = originals if originals is not None else [('portable', read(FIXTURE / 'portable.lua'))]
    for name, source in chunks:
        lua.execute(source, name='@pd2/' + name)
    if mod:
        hooks = json.loads(read(ROOT / 'mod.txt'))['hooks']
        for module in (*CLASSES, *METHODS):
            context = 'lib/' + module
            lua.globals().RequiredScript = context
            for hook in hooks:
                if hook['hook_id'] == context:
                    path = hook['script_path']
                    lua.globals().scene.writer = path
                    lua.execute(read(ROOT / path), name='@' + path)
        lua.globals().scene.writer = None
        lua.execute('kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true')
    if inject:
        lua.execute(inject, name='@test_fault')
    lua.execute('''
        s=scene; hud=s.hud; d=s.damage; rpc=s.rpc
        s.bind_hooks(); hud:_create_downed_hud(); hud:init_finalize(); hud:update(s.time,0.1)
    ''')
    if mod:
        lua.execute('kyohud._weapon_streaks.test_sentinel={count=3}')
    else:
        lua.execute('assert(#Hooks._all==0 and not kyohud.hud.runtime)')
    trace = {}
    for phase, action in STEPS:
        lua.execute(action, name='@scenario/' + phase)
        trace[phase] = dict(lua.globals().s.snapshot(phase).items())
        if mod and phase in ('ready', 'elapsed', 'half_before_hud', 'half_after_hud', 'full'):
            actual = lua.globals().s.card_health()
            expected = '75%' if phase == 'ready' else '0%'
            if actual != expected:
                raise AssertionError(f'{phase}: rendered player health {actual!r}, expected {expected}')
        if mod and phase in ('downed','elapsed','half_after_hud','resumed','full','confirmed','exited'):
            # Compare to the live damage clock. qualify_control checks absolute times;
            # a deliberately broken original must still fail at the first divergence.
            seconds=trace[phase].get('remaining') if phase not in ('confirmed','exited') else None
            text, ink=lua.execute("""
                local p=kyohud.hud.player; local label=p._downs_text
                return label:text(), p._root:visible() and p._root:alpha()>0 and label:visible() and label:alpha()==1
            """)
            if not ink or (seconds is not None and text != f'{seconds}s') or (seconds is None and text.endswith('s')):
                raise AssertionError(f'{phase}: incorrect local phase ink {text!r}, visible={ink}')
        if mod and phase == 'downed':
            lua.execute('assert(s.calls.KH_ResetWeaponStreaks_on_downed==1 and not kyohud._weapon_streaks.test_sentinel)')
        if mod and phase == 'half_before_hud':
            callbacks_before = lua.eval('assert(s.calls.KyohHUD_Runtime_Update)')
        if mod and phase == 'half_after_hud' and lua.eval('s.calls.KyohHUD_Runtime_Update') != callbacks_before + 1:
            raise AssertionError('mid-help HUD callback did not run')
    s = lua.globals().s
    return trace, list(s.native_writes.values()), list(s.mod_writes.values())


class LocalDownedNativeTests(unittest.TestCase):
    def qualify_control(self, trace):
        def expect(phase, **values):
            for key, want in values.items():
                self.assertEqual(trace[phase].get(key), want, f'vanilla {phase}.{key}')

        expect('ready', down=False, state='standard', overlay=False, remaining=None, events='', gui_calls='', built=0)
        for phase in ('downed', 'elapsed', 'started', 'half_before_hud', 'half_after_hud', 'interrupted',
                      'resumed', 'restarted', 'full', 'awaiting_confirmation'):
            expect(phase, down=True, state='bleed_out', active='ingame_bleed_out', queued='ingame_bleed_out',
                   overlay=True, caption='HUD_CUSTODY_IN', caption_visible=True, number_visible=True,
                   start_time=30, events='on_enter_bleedout')
        # Authoritative time and actual live foreground/background: an empty or frozen control cannot pass.
        cases = {
            # phase: (remaining, fraction or absent, cumulative rings constructed)
            'downed': (30, None, 0), 'elapsed': (26, None, 0), 'started': (26, 0, 1),
            'half_before_hud': (26, .5, 1), 'half_after_hud': (26, .5, 1), 'interrupted': (26, None, 1),
            'resumed': (25, None, 1), 'restarted': (25, 0, 2), 'full': (25, 1, 2),
            'awaiting_confirmation': (25, 1, 2),
        }
        for phase, (remaining, fraction, built) in cases.items():
            helping = fraction is not None
            alpha = .65 if helping else 1
            expect(phase, remaining=remaining, fraction=fraction, foreground=int(helping), background=int(helping),
                   built=built, paused=int(helping), helper='downed' if helping else None,
                   help_text='DEBUG_INTERACT_BEING_REVIVED' if helping else None, caption_alpha=alpha, number_alpha=alpha)
        first = 'unpause,start:30'  # pd_start_timer calls pd_stop_timer before scheduling GUI start
        for phase, gui, broadcasts in (
            ('downed', first, ''), ('half_after_hud', first+',pause', 'pause_downed_timer'),
            ('resumed', first+',pause,unpause', 'pause_downed_timer,unpause_downed_timer'),
            ('awaiting_confirmation', first+',pause,unpause,pause', 'pause_downed_timer,unpause_downed_timer,pause_downed_timer'),
        ):
            expect(phase, gui_calls=gui, broadcasts=broadcasts)
        for phase in ('confirmed', 'exited'):
            expect(phase, down=False, state='standard', queued='ingame_standard', remaining=None, start_time=None,
                   events='on_enter_bleedout,on_revive', fraction=None, foreground=0, background=0, built=2)
        expect('confirmed', active='ingame_bleed_out', overlay=True, caption_alpha=1, number_alpha=1)
        expect('exited', active='ingame_standard', overlay=False, number_visible=False, caption_visible=False)

    def compare(self, *, originals=None, inject=None):
        vanilla, writes, vanilla_mod = replay(mod=False, originals=originals)
        self.qualify_control(vanilla)
        self.assertEqual(vanilla_mod, [])
        for leaf in ('gui_timer', 'timer_msg'):
            self.assertEqual(writes.count(f'{leaf}:set_alpha:0.65'), 2)
            self.assertEqual(writes.count(f'{leaf}:set_alpha:1'), 2)
        active, native_writes, mod_writes = replay(mod=True, originals=originals, inject=inject)
        for phase, _ in STEPS:
            for key in sorted(vanilla[phase].keys() | active[phase].keys()):
                self.assertEqual(active[phase].get(key), vanilla[phase].get(key), f'{phase}.{key}')
        self.assertEqual(mod_writes, [], 'KyoHUD wrote to a protected native primitive')
        self.assertEqual(native_writes, writes, 'vanilla writes changed with KyoHUD active')

    def test_portable_interruption_and_confirmed_revive(self):
        self.compare()

    def test_original_game_methods_with_and_without_kyohud(self):
        checkout = os.environ.get('KYOHUD_PD2_LUA')
        if not checkout:
            self.skipTest('set KYOHUD_PD2_LUA to replay original PAYDAY 2 methods')
        self.compare(originals=list(original_chunks(checkout)))

    def test_detects_timer_reset_on_interruption(self):
        with self.assertRaisesRegex(AssertionError, r'interrupted\.remaining'):
            self.compare(inject='''
                local original=PlayerDamage.unpause_downed_timer
                function PlayerDamage:unpause_downed_timer(id)
                    original(self,id); self._downed_timer=self:down_time()
                end
            ''')

    def test_detects_same_value_write_during_hud_update(self):
        with self.assertRaisesRegex(AssertionError, 'KyoHUD wrote to a protected native primitive'):
            self.compare(inject='''
                Hooks:PostHook(HUDManager,"update","InjectedDownedWriter",function(self)
                    if self._pd2_hud_interaction then scene.gui_hud.timer:set_alpha(0.65) end
                end)
            ''')

    def test_detects_second_circle_on_ordinary_player_hud(self):
        # A duplicate need not use the stock foreground texture or touch the downed HUD.
        with self.assertRaisesRegex(AssertionError, r'half_after_hud\.extra_graphic'):
            self.compare(inject='''
                Hooks:PostHook(HUDManager,"update","InjectedSecondCircle",function(self)
                    local view=self._pd2_hud_interaction
                    if not view then return end
                    local p=kyohud.hud.runtime._root_panel
                    local copy=p:child("second_help_circle") or p:bitmap({name="second_help_circle",
                        texture="test/alternate_radial",w=128,h=128})
                    copy:set_color(view._interact_circle._circle:color())
                end)
            ''')


if __name__ == '__main__':
    unittest.main()
