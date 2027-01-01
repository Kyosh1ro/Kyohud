"""R13.2: local damage → transition to fatal → interruption and confirmed revival."""
import json
from pathlib import Path

from lupa.luajit21 import LuaRuntime

import test_hud_local_downed_native as host
from test_hud_r12_detection import interaction_sources
from .model import Scenario, Signal


EXTRA = {
    'units/beings/player/playerdamage': ('PlayerDamage', 'damage_simple incapacitated _bleed_out_damage on_fatal_state_enter'),
    'states/ingamefatalstate': ('IngameFatalState', 'update at_enter at_exit'),
    'states/ingamestandard': ('IngameStandardState', 'at_enter'),
    'units/beings/player/states/playerbleedout': ('PlayerBleedOut', 'exit'),
    'units/beings/player/states/playerfatal': ('PlayerFatal', 'enter exit'),
}
PATHS = {cls: path + '.lua' for path, (cls, _) in {**host.METHODS, **EXTRA}.items()}
PATHS['HUDManager'] = 'managers/hudmanager.lua'
STEPS = {
    'down': host.STEPS[1][1] + ';s.frame(4)',
    'enter': 'to_fatal()',
    'short': 'fatal_step(.001)',
    'fatal': 'fatal_step(.999)',
    'pause': 'rpc:start_revive_player(5,s.sender);fatal_step(1)',
    'resume': 'rpc:interupt_revive_player(s.sender);fatal_step(1)',
    'restart': 'rpc:start_revive_player(5,s.sender);fatal_step(.5)',
    'revive': '''rpc:revive_player(0,0,s.sender);IngameFatalState:at_exit()
                 s.active=s.queued;IngameStandardState:at_enter();s.frame(.1)''',
}


def boot(ref, modded, client):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.globals().ModPath = host.ROOT.as_posix() + '/'
    vm.execute(host.STUBS + host.ROSTER_SETUP)
    vm.execute(host.read(host.FIXTURE / 'host.lua'), name='@downed/host')
    vm.execute('PlayerFatal={};PlayerBleedOut={};IngameFatalState={};IngameStandardState={}')
    vm.execute(ref.read('utils/game_state_machine/gamestatefilters.lua'))
    vm.execute('''UnitNetworkHandler._gamestate_filter=GameStateFilters
        assert(GameStateFilters.need_revive.ingame_fatal and GameStateFilters.downed.ingame_fatal)''')
    for module in host.CLASSES:
        vm.execute(ref.read(module + '.lua'), name='@lib/' + module + '.lua')
    for methods in (host.METHODS, EXTRA):
        for path, (cls, names) in methods.items():
            for method in names.split():
                vm.execute(ref.method(path + '.lua', cls + ':' + method), name='@lib/' + path + '.lua')
    vm.execute(interaction_sources())
    vm.execute('Hooks={}\n' + ref.hooks, name='@Hooks.lua')
    vm.execute('''LogLevel={ERROR=1}; BLT={Log=function(_,level,msg)
        if msg:find('pd_start_progress') or msg:find('pd_stop_progress') then error(msg) end
    end}''')
    vm.execute(host.read(Path(__file__).with_suffix('.lua')), name='@parity/player.lua')
    if client:
        vm.execute('Network.is_client=function() return true end;Network.is_server=function() return false end')
    if modded:
        hooks = json.loads(host.read(host.ROOT / 'mod.txt'))['hooks']
        for module in (*host.CLASSES, *host.METHODS):
            vm.globals().RequiredScript = 'lib/' + module
            for hook in hooks:
                if hook['hook_id'] == vm.globals().RequiredScript:
                    path = hook['script_path']
                    vm.execute(host.read(host.ROOT / path), name='@' + path)
        vm.execute('''kyohud.settings.enable_hud_foundation=true;kyohud.settings.enable_player=true
                      kyohud.settings.enable_interaction_bar=true''')
    vm.execute('hud:_create_downed_hud();hud:init_finalize();hud:update(s.time,0.1)')
    return vm


def frame(vm):
    scene = vm.globals().scene
    snap = scene.snapshot('parity')
    value, count = scene.tile()
    return dict(state=snap.state, active=snap.active, time=snap.remaining, paused=snap.paused,
                down=snap.down, caption=snap.caption if snap.caption_visible else None,
                timer=snap.number_visible, gui=snap.gui_calls, wire=snap.broadcasts,
                contours=list(scene.contours.values()), value=value, count=count)


def replay(ref, modded):
    result = {}
    for role in ('host', 'client'):
        vm = boot(ref, modded, role == 'client')
        for name, action in STEPS.items():
            vm.execute(action, name='@parity/' + name)
            result[role + '.' + name] = frame(vm)
    return result


def clock(e, frames, modded):
    times = (26, 26, 25.999, 25, 25, 24, 24, None)
    labels = ('26s', '26s', '26s', '25s', '25s', '24s', '24s', '1')
    for point, remaining, value in zip(frames, times, labels, strict=True):
        f = frames[point]
        phase = point.split('.')[1]
        state = 'standard' if phase == 'revive' else 'bleed_out' if phase == 'down' else 'fatal'
        e.expect(point + '.state', f['state'], state)
        e.expect(point + '.active', f['active'], 'ingame_' + state)
        e.expect(point + '.time', f['time'], remaining)
        e.expect(point + '.down', f['down'], phase != 'revive')
        e.expect(point + '.value', f['value'], value if modded else None)
        e.expect(point + '.count', f['count'], '1x' if modded and phase != 'revive' else None)


def native(e, frames, modded):
    calls = ['unpause', 'start:30']
    network, contours = [], []
    for point, f in frames.items():
        role, phase = point.split('.')
        if phase == 'enter':
            contours.extend(['sync_contour_remove', 'sync_contour_add'])
        if phase == 'revive':
            contours.append('sync_contour_remove')
        if phase in ('pause', 'resume', 'restart'):
            op = 'unpause' if phase == 'resume' else 'pause'
            calls.append(op)
            if role == 'host':
                network.append(op + '_downed_timer')
        if phase != 'revive':
            e.expect(point + '.paused', f['paused'], int(phase in ('pause', 'restart')))
        e.expect(point + '.gui', f['gui'], ','.join(calls))
        e.expect(point + '.wire', f['wire'], ','.join(network))
        e.expect(point + '.contours', f['contours'], contours)
        e.expect(point + '.timer', f['timer'], phase != 'revive')
        e.expect(point + '.caption', f['caption'], None if phase == 'revive' else 'HUD_CUSTODY_IN')


def signals(role):
    case = Scenario('R13.2 · Joueur', 'Hôte' if role == 'host' else 'Client',
                    'Joueur à terre depuis 4 s, puis dégâts épuisant sa santé à terre.',
                    'PlayerDamage:update_downed ; pause pendant la relève.',
                    'Relève confirmée par RPC puis retour à l’état standard.',
                    'Durée inconnue : -- ; ne pas toucher au chronomètre de détention natif.',
                    'Subir un second coup à terre, interrompre puis confirmer une aide de 5 s.')
    points = tuple(role + '.' + name for name in STEPS)
    witness = 'test_hud_parity_campaign.PlayerReplay.test_clock_witness_rejects_bad_reference_and_lost_or_hidden_value'
    return (
        Signal('player.clock.' + role, 'Temps restant en état fatal', 'P1', case,
               ('PlayerDamage:damage_simple', 'PlayerDamage:_bleed_out_damage', 'PlayerFatal:enter',
                'IngameFatalState:update', 'PlayerDamage:update_downed'),
               'actors.local_status → player.sync_down_dock', 'Text de temps et nombre de relèves de la tuile',
               'Garder 26s puis 25s, pause à 25s, reprise à 24s ; retour au compteur seul.',
               points, clock, witness),
        Signal('player.overlay.' + role, 'Horloge centrale et effets de la relève', 'P1', case,
               ('PlayerDamage:on_downed', 'HUDManager:pd_start_timer', 'UnitNetworkHandler:start_revive_player',
                'UnitNetworkHandler:interupt_revive_player', 'UnitNetworkHandler:revive_player'),
               'Le bandeau de relève ne remplace pas PLAYER_DOWNED_HUD', 'Légende et conteneur du chiffre natif',
               'Conserver les appels de pause, les contours et le panneau. Le script GUI du chiffre n’est pas simulé.',
               points, native, witness, 'native'),
    )


SIGNALS = signals('host') + signals('client')
