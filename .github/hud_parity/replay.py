"""Run the same local PlayerStandard inputs in isolated, stock and modded LuaJIT states."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from lupa.luajit21 import LuaRuntime, lua_type

from test_hud_exclusive_interaction_bar import CONTEXT, FIXTURE, HOST, MODULE, STUBS, contents
from test_hud_exclusive_interaction_drill import METHODS

HERE = Path(__file__).resolve().parent
PD2_REVISION = 'e3753dc4c34489cfa9d20f51ee592bf612440d85'
WRITERS = {
    'HUDInteraction': 'managers/hud/hudinteraction.lua',
    'HUDInteractionVR': 'managers/hud/vr/hudinteractionvr.lua',
    'CircleBitmapGuiObject': 'managers/menu/circleguiobject.lua',
}
MODULES = ('lua/ky_pager.lua', 'lua/hud/layout.lua', 'lua/hud/runtime.lua', MODULE,
           'lua/hud/equipment.lua', 'lua/hud/components/crew_card.lua')
PLAYER = 'units/beings/player/states/playerstandard.lua'
HUD = 'managers/hudmanagerpd2.lua'
RUNTIME_FILES = ('mod.txt', 'loc/french.json', *MODULES)
OVERRIDES = ('show_interaction_bar', 'set_interaction_bar_width', 'hide_interaction_bar',
             'show_progress_timer_bar', 'set_progress_timer_bar_width', 'set_progress_timer_bar_valid',
             'hide_progress_timer_bar')
NATIVE = ('show_interact', 'remove_interact', 'show_progress_timer', 'remove_progress_timer')
EXTRA = {
    HUD: {'HUDManager': 'hide_progress_timer_bar remove_progress_timer set_progress_timer_bar_valid'},
    PLAYER: {'PlayerStandard': '''_start_action_use_item _update_use_item_timers
        _interupt_action_use_item _end_action_use_item _check_use_item _interacting _is_meleeing
        _update_check_actions _check_tap_to_interact_tap'''},
    'units/beings/player/states/playermovementstate.lua': {'PlayerMovementState': '_clbk_sett_var_changed'},
    'managers/playermanager.lua': {'PlayerManager': '''equipment_data_by_name selected_equipment can_use_selected_equipment
        selected_equipment_id selected_equipment_name selected_equipment_deploying_text
        selected_equipment_sound_start selected_equipment_sound_interupt selected_equipment_sound_done
        check_selected_equipment_placement_valid check_equipment_placement_valid selected_equipment_deploy_timer'''},
    'tweak_data/hudiconstweakdata.lua': {'HudIconsTweakData': 'get_icon_data'},
}


def runtime_digest():
    # Hash the normalized sources actually read, even for an uncommitted candidate.
    sources = {path: contents(path) for path in RUNTIME_FILES}
    return hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()


def git(root, *args):
    process = subprocess.run(['git', '--no-optional-locks', '-C', str(root), *args],
                             capture_output=True, text=True, encoding='utf-8', errors='replace')
    if process.returncode:
        raise ValueError(f'Git {args[0]} : {process.stderr.strip()}')
    return process.stdout.strip()


class Reference:
    """Keep the source and its line references together. Never export the Lua bodies."""
    def __init__(self, checkout, hooks):
        self.checkout = checkout.resolve()
        self.revision = git(self.checkout, 'rev-parse', 'HEAD')
        if self.revision != PD2_REVISION:
            raise ValueError(f'Référence obsolète : PAYDAY 2 {self.revision} au lieu de {PD2_REVISION}')
        self.hooks = hooks.read_text(encoding='utf-8-sig')
        self.hooks_hash = hashlib.sha256(self.hooks.encode()).hexdigest()
        if not self.hooks.strip():
            raise ValueError('BLT28 : Hooks.lua vide')
        self.files = {}
        self.chunks = []
        self.refs = {}
        self.owners = {}
        for path in ('managers/menu/circleguiobject.lua', 'managers/hud/hudinteraction.lua',
                     'units/props/timergui.lua'):
            self.chunks.append((path, self.read(path)))
        for methods in (METHODS, EXTRA):
            for path, classes in methods.items():
                for cls, names in classes.items():
                    for name in names.split():
                        self.chunks.append((path, self.method(path, f'{cls}:{name}')))
        # Read just the selected records. PD2 replaces both original atlas crops.
        self.record('interactiontweakdata', 'InteractionTweakData:init', 'drill_jammed', 'tweak_data.interaction')
        self.record('equipmentstweakdata', 'EquipmentsTweakData:init', 'doctor_bag', 'tweak_data.equipments')
        for key in ('equipment_drill', 'equipment_doctor_bag'):
            self.record('tweakdatapd2', 'TweakData:_init_pd2', 'hud_icons.' + key, 'tweak_data')

        # VR is catalogue-only. Check every consumed file, including local
        # index edits; a matching HEAD alone cannot certify the checkout.
        paths = sorted({'lib/' + name for name in (*self.files, *WRITERS.values())})
        if git(self.checkout, 'status', '--porcelain', '--', *paths):
            raise ValueError('Référence PAYDAY 2 modifiée localement : rejeu non qualifié')
        git(self.checkout, 'ls-files', '--error-unmatch', '--', *paths)

    def location(self, symbol):
        if symbol not in self.refs:
            path = WRITERS.get(symbol.partition(':')[0])
            if not path:
                raise ValueError(f'Source absente : {symbol}')
            self.method(path, symbol)
        return self.refs[symbol]

    def read(self, path):
        if path not in self.files:
            self.files[path] = (self.checkout / 'lib' / path).read_text(encoding='utf-8-sig')
        return self.files[path]

    def extract(self, path, key, pattern):
        source = self.read(path)
        matches = list(re.finditer(pattern, source, re.M | re.S))
        if len(matches) != 1:
            raise ValueError(f'{path}: symbole absent ou ambigu : {key} ({len(matches)} définitions)')
        match = matches[0]
        start = source.count('\n', 0, match.start()) + 1
        self.refs[key] = {'file': 'lib/' + path, 'symbol': key, 'lines': [start, start + match[0].count('\n')]}
        return match[0]

    def method(self, path, symbol):
        return self.extract(path, symbol, rf'^function {re.escape(symbol)}\(.*?^end$')

    def record(self, filename, method, field, target):
        path = 'tweak_data/' + filename + '.lua'
        # The drill uses several assignments, the bag and atlas use table literals.
        stop = r'(?=\n\tself\.lance = )' if field == 'drill_jammed' else r'^\t\}$'
        body = self.extract(path, method + '/' + field, rf'^\tself\.{re.escape(field)} = \{{.*?{stop}')
        self.chunks.append((path, 'local self = ' + target + '\n' + body))


def relay_owners(vm, ref, modded):
    # Resolve the original under the actual SuperBLT posthooks, not a registry
    # of attempted registrations. Extracted game functions start at chunk line 1.
    locate = vm.eval("""function(name)
        local info = debug.getinfo(Hooks:GetFunction(HUDManager, name), 'S')
        return info.source, info.linedefined
    end""")
    result = {}
    for name in OVERRIDES + NATIVE:
        path, line = locate(name)
        owned = modded and name in OVERRIDES
        expected = MODULE if owned else 'lib/' + HUD
        if path != '@' + expected:
            raise ValueError(f'HUDManager:{name} : relais inattendu {path} au lieu de {expected}')
        if not owned:
            line = ref.location('HUDManager:' + name)['lines'][0]
        result[name] = {'file': expected, 'line': line}
    return result


def boot(ref, modded):
    vm = LuaRuntime(unpack_returned_tuples=True)
    for stub in (STUBS, FIXTURE, HOST, contents('.github/interaction_exclusive_spike/drill_host_fixture.lua')):
        vm.execute(stub)
    vm.execute('''
        Hooks = nil
        function manager:update(t, dt) end
        PlayerManager, PlayerMovementState, HudIconsTweakData = {}, {}, {}
        tweak_data.hud_icons = setmetatable({}, {__index=HudIconsTweakData})
        tweak_data.equipments = {}
    ''')
    for path, source in ref.chunks:
        vm.execute(source, name='@lib/' + path)
    vm.globals().modded = modded
    vm.execute(ref.hooks, name='@req/core/Hooks.lua')
    if modded:
        paths = [entry['script_path'] for entry in json.loads(contents('mod.txt'))['hooks']
                 if entry['hook_id'] == CONTEXT and entry['script_path'] in MODULES]
        if tuple(paths) != MODULES:
            raise ValueError(f'mod.txt: sous-ensemble {CONTEXT} absent, en double ou déplacé : {paths}')
        for path in paths:
            vm.globals().RequiredScript = CONTEXT
            vm.execute(contents(path), name='@' + path)
        vm.globals().decimal = json.loads(contents('loc/french.json'))['ky_interaction_decimal']
    else:
        # Only the inert neighbour required by setup_game(); no KyoHUD chunks.
        vm.execute('kyohud._pager_state={pending={},awarded={}}')
    vm.execute((HERE / 'interaction.lua').read_text(encoding='utf-8'), name='@hud_parity/interaction.lua')
    owners = relay_owners(vm, ref, modded)
    if ref.owners.setdefault(modded, owners) != owners:
        raise ValueError('Relais différents entre deux scènes du même audit')
    return vm


def detached(value):
    if lua_type(value) != 'table':
        return value
    if len(value):
        return [detached(value[i]) for i in range(1, len(value) + 1)]
    return {key: detached(item) for key, item in value.items()}


def tap_scene(placement):
    # Keep one second of a two-second deployment held across the tap threshold.
    return (
        ('start', f'placement={placement}; tap_setup(); input_step(10, true)'),
        ('before', 'input_step(10.99)'),
        ('at', 'input_step(11)'),
        ('after', 'input_step(11.01)'),
        ('cancel', 'input_step(11.02, false, true)'),
    )


# Each sequence starts with fresh objects, clocks, hooks and gameplay sinks.
# Labels denote observations after game callbacks, not synthetic renderer calls.
SCENES = {
    'tap_good': tap_scene('true'),
    'tap_bad': tap_scene('false'),
    'chain': (
        ('drill', 'start_drill(); tick(4)'),
        ('clear', 'assert(tick(4)); advance(.61)'),
        ('start', 'state:_start_action_use_item(10)'),
        ('invalid', 'placement=false; state:_update_use_item_timers(11)'),
        ('cancel', 'state:_check_use_item(11,{btn_use_item_release=true})'),
        ('restart', 'placement=true; state:_start_action_use_item(20)'),
        ('done', 'state:_update_use_item_timers(22)'),
        ('gone', 'advance(.61)'),
    ),
    'drill': (
        ('start', 'start_drill()'),
        ('half', 'tick(4)'),
        ('last', 'tick(3.95)'),
        ('done', 'assert(tick(.06))'),
        ('fade', 'advance(.30)'),
        ('gone', 'advance(.31)'),
    ),
    'drill_refused': (
        ('start', 'start_drill(); tick(4)'),
        ('done', 'ext._disabled=true; assert(tick(4))'),
        ('gone', 'advance(.61)'),
    ),
    'drill_release': (
        ('half', 'start_drill(); tick(4)'),
        ('cancel', 'state:_check_action_interact(4,{btn_interact_release=true})'),
    ),
    'drill_cancel': (
        ('half', 'start_drill(); tick(4)'),
        ('handoff', 'if modded then foundation:remove(bar()) end; tick(.5)'),
        ('cancel', 'state:_check_action_interact(5,{btn_interact_release=true})'),
    ),
    'deploy': (
        ('start', 'state:_start_action_use_item(10)'),
        ('valid', 'placement=true; state:_update_use_item_timers(11)'),
        ('invalid', 'placement=false; state:_update_use_item_timers(11)'),
        ('restored', 'placement=true; state:_update_use_item_timers(11)'),
        ('bad_again', 'placement=false; state:_update_use_item_timers(11.25)'),
        ('cancel', 'state:_interupt_action_use_item()'),
        ('restart', 'placement=true; state:_start_action_use_item(20)'),
        ('progress', 'state:_update_use_item_timers(21.5)'),
        ('done', 'state:_update_use_item_timers(22)'),
        ('fade', 'advance(.30)'),
        ('gone', 'advance(.31)'),
    ),
    'invalid_end': (
        ('start', 'state:_start_action_use_item(10)'),
        ('invalid', 'placement=false; state:_update_use_item_timers(11)'),
        ('done', 'state:_update_use_item_timers(12)'),
    ),
    'disabled': (
        ('invalid', 'state:_start_action_use_item(10); placement=false; state:_update_use_item_timers(11)'),
        ('off', 'option(false)'),
        ('on', 'option(true); placement=true; state:_update_use_item_timers(11.5)'),
        ('cancel', 'state:_interupt_action_use_item()'),
    ),
    'fallback': (
        ('start', 'state._setting_tap_to_interact_show_text=true; state:_start_action_use_item(30)'),
        ('invalid', 'placement=false; state:_update_use_item_timers(31)'),
        ('handoff', 'if modded then foundation:remove(bar()) end; state:_update_use_item_timers(31.25)'),
        ('recovered', 'placement=true; state:_update_use_item_timers(31.5)'),
        ('cancel', 'state:_interupt_action_use_item()'),
        ('next', 'state:_start_action_use_item(35)'),
    ),
}


def replay(ref, modded, *, before_read=None, through=None):
    """For a fault, replay only its own scene up to the exact observation."""
    trace = {}
    for scene, steps in SCENES.items():
        if through is not None and through.partition('.')[0] != scene:
            continue
        vm = boot(ref, modded)
        for step, code in steps:
            name = scene + '.' + step
            if name in trace:
                raise ValueError(f'Point en double : {name}')
            vm.execute(code, name='@scenario/' + name)
            if before_read:
                before_read(vm, name)
            drill = scene.startswith('drill') or name in ('chain.drill', 'chain.clear')
            frame = detached(vm.globals().observe(drill))
            frame.setdefault('circle', None)
            frame['published'] = frame['published'] or []
            for key in ('sounds', 'peers', 'animation'):
                frame['effects'][key] = frame['effects'][key] or []
            trace[name] = frame
            if name == through:
                return trace
    if through is not None:
        raise ValueError(f'Point inconnu : {through}')
    return trace
