"""R13.9 — menu, down, reload and HUD/session boundaries during live combat."""
import json
from pathlib import Path

from test_hud_mission_acceptance import _KY_OPTS_STUBS
from test_hud_r12_languages import localized
from test_hud_r12_overlay_options import data
from test_hud_r12_scored_routes import ROOT
from . import combat
from .model import Scenario, Signal


LIFE = Path(__file__).with_suffix('.lua').read_text('utf-8')
HUD = 'managers/hudmanager.lua'
DAMAGE = 'units/beings/player/playerdamage.lua'
PATHS = dict(combat.PATHS, HUDManager=HUD, PlayerDamage=DAMAGE)
PATHS['HUDManager:on_downed'] = 'managers/hudmanagerpd2.lua'
MANAGER = tuple('HUDManager:' + s for s in ('exists', 'init_finalize', 'update', 'resolution_changed',
                                             'destroy', 'on_downed', 'pd_start_timer', 'pd_stop_timer'))
DOWNS = ('PlayerDamage:on_downed', 'PlayerDamage:down_time', 'PlayerDamage:disable_berserker')


def load(vm, script):
    hook, = [h for h in data('mod.txt')['hooks'] if h['script_path'] == script]
    vm.globals().RequiredScript = hook['hook_id']
    vm.eval('dofile')((ROOT / script).as_posix())


def bind_options(vm, choice, mode):
    vm.execute(_KY_OPTS_STUBS)
    g = vm.globals()
    g.json.decode = lambda raw: vm.table_from(json.loads(raw), recursive=True)
    g._ky_mem_files[g.SavePath + 'kyohud_settings.json'] = json.dumps({
        'language': choice, 'killfeed_mode': mode, 'combat_style': 2, 'enable_buffs': False,
        'enable_killfeed': True, 'show_total_score': True, 'show_best_streak': True,
        'killfeed_size': 5, 'score_position_x': 65, 'score_position_y': 100})
    load(vm, 'lua/ky_options.lua')
    items = data('menu/menu.json')['items']
    g.callbacks = vm.table_from({entry['id']: entry['callback'] for entry in items if 'callback' in entry})
    vm.execute("""
        function choose(id,value)
            local fn=assert(MenuCallbackHandler[assert(callbacks['ky_'..id],id)])
            fn(MenuCallbackHandler,{value=function() return value end})
            return assert(_ky_mem_files[kh._settings_path])
        end
    """)
    _, words = localized('english' if choice == 3 else 'french', choice=g.kyohud.settings.language)
    g.catalog = vm.table_from(words)


def boot(ref, modded, host, choice=3, mode=1):
    vm = combat.boot(ref, modded, host, mode=mode)
    vm.execute('HUDManager={PLAYER_PANEL=4};PlayerDamage=PlayerDamage or {};clock=100.12')
    for key in MANAGER + (() if modded else DOWNS):
        path = PATHS.get(key) or PATHS[key.partition(':')[0]]
        vm.execute(ref.method(path, key), name='@lib/' + path)
    vm.execute(LIFE, name='@hud_parity/lifecycle.lua')
    if modded:
        load(vm, 'lua/ky_playerdamage.lua')
        load(vm, 'lua/core.lua')
        bind_options(vm, choice, mode)
    vm.globals().new_manager()
    return vm


def advance(vm, modded, action, dt):
    if action:
        vm.execute(action, name='@lifecycle/input')
    if dt:
        vm.globals().app += dt
        vm.globals().step(dt)
    row = combat.observe(vm, modded)
    lifecycle = dict(vm.globals().boundary())
    assert row.keys().isdisjoint(lifecycle)
    return row | lifecycle


# Zero delta observes the callback itself, not a frame that could repair it.
STEPS = {
    'init': ('', .06), 'first': ("shoot('cop',true)", .08), 'pair': ("shoot('security')", .15),
    'sentry': ("receive_bullet('local',true)", .08),
    'record_off': (('show_best_streak', 'off'), 0), 'total_off': (('show_total_score', 'off'), 0),
    'disabled': (('enable_killfeed', 'off'), 0), 'loaded': ('', .001),
    'enabled': (('enable_killfeed', 'on'), 0), 'total': (('show_total_score', 'on'), 0),
    'record': (('show_best_streak', 'on'), 0), 'classic': (('combat_style', 1), 0),
    'switch': (('killfeed_mode', None), 0), 'facets': (('combat_style', 2), 0),
    'down': ('dm:on_downed()', .06), 'short': ('', .002),
    'resize': ('resize(1280,800)', .06), 'back': ('resize(1920,1080)', .06),
    'reload': ('', .06), 'third': ("shoot('swat')", .14),
    'restart': ('hud:init_finalize()', .06), 'fresh': ("shoot('cop',true)", .1),
    'lobby': ('leave()', 0), 'heist': ('new_manager()', .06), 'last': ("shoot('security')", .1),
}


def run(vm, modded, key, mode):
    act, dt = STEPS[key]
    if isinstance(act, tuple):
        if modded:
            name, value = act
            vm.globals().choose(name, str(3-mode if value is None else value))
        act = ''
    if modded:
        if key == 'loaded':
            vm.execute("""
                kh.settings.enable_killfeed=true;kh.settings.show_best_streak=true
                kh.settings.show_total_score=true;kh.Load()
            """)
        if key == 'reload':
            load(vm, 'lua/core.lua')
    row = advance(vm, modded, act, dt)
    if modded:
        g = vm.globals()
        keys = ('language', 'killfeed_mode', 'combat_style', 'enable_killfeed', 'show_total_score',
                'show_best_streak', 'score_position_x', 'score_position_y')
        stored = json.loads(g._ky_mem_files[g.kyohud._settings_path])
        row['options'] = [g.kyohud.settings[k] for k in keys]
        row['saved'] = [stored[k] for k in keys if k in stored]
        row['blood'], row['dedup'], row['bound'] = vm.execute("""
            return kh._first_blood_done, next(kh._recorded_kill_units)~=nil,
                   kh._combat_parent==native and alive(kh._panel) and kh._combat_width==native.width
                   and kh._combat_height==native.height and kh==kyohud and kh==Kyosh1roHUD
        """)
    return row


# Independent oracle: each credited kill opens a new five-second window.
ORDER = tuple(STEPS)
KILLS = ('first', 'pair', 'sentry', 'third', 'fresh', 'last')


def current_kills(seen):
    start = max(i for i, key in enumerate(seen) if key in ('init', 'restart', 'heist'))
    return [key for key in seen[start:] if key in KILLS]


def native(key, host):
    seen = ORDER[:ORDER.index(key)+1]
    shots = sum(name in seen for name in ('first', 'pair', 'third', 'fresh', 'last'))
    heads = int('first' in seen) + int('fresh' in seen)
    deaths = shots + int('sentry' in seen)
    frames = sum(bool(STEPS[k][1]) for k in seen)
    changes = int('resize' in seen) + int('back' in seen)
    down = int('down' in seen)
    return dict(confirm=shots, heads=heads, lethal=heads, stat=shots, all=shots, shots=shots,
                notices=shots, personal=shots, damage=deaths, sent=deaths, wire=deaths,
                enemy=deaths, mutator=deaths if host else 0, listeners=deaths, deaths=deaths,
                unregister=0, disabled=0, health=0 if deaths else -1, labels=frames, frames=frames,
                waypoints=frames, changes=changes, components=8*changes, layouts=4*changes,
                loads=16 if 'heist' in seen else 8, destroyed=int('lobby' in seen),
                down=down, unpaused=down, timer=30*down, empty=down, swan=down, events=down)


def display(key, choice, mode):
    seen = ORDER[:ORDER.index(key)+1]
    french = choice == 3
    cards = ('test/pd2_kill|Policier|+1', 'Garde|+1', 'test/equipment_sentry|Policier|+1', 'SWAT|+1') if french else (
        'test/pd2_kill|Cop|+1', 'Guard|+1', 'test/equipment_sentry|Cop|+1', 'SWAT|+1')
    if 'switch' in seen:
        mode = 3-mode
    style = 1 if key in ('classic', 'switch') else 2
    on = key not in ('disabled', 'loaded')
    total = on and key not in ('total_off', 'enabled')
    record = total and key not in ('record_off', 'total')
    settings = [choice, mode, style, on, total, record, 65, 100]
    credited = current_kills(seen)
    n = len(credited)
    sentry = int('sentry' in credited)
    shots = n - sentry
    family = shots
    if 'down' in seen and 'restart' not in seen:
        family = int('third' in seen)
    values = dict(options=settings, saved=settings, bound=key != 'lobby', blood=n > 0, dedup=n > 0,
                  combo=shots, enemies=n, sentries=sentry, family=family, faults='', violations=0,
                  cards='', score='', burst='', multiplier='', progress=None, banner='', medal='',
                  emblem='', penalty_color='', total_color='')
    if n and on and key != 'lobby':
        gain = f'+{n}'
        current = cards[1:2] if key == 'last' else cards[:n]
        label = 'Premier sang' if french else 'First Blood'
        banners = ('', '', 'DOUBLE ÉLIMINATION', 'TRIPLE ÉLIMINATION') if french else ('', '', 'DOUBLE KILL', 'TRIPLE KILL')
        values.update(cards=current[-1] if mode == 2 else '|'.join(current), burst=gain,
                      medal=label.upper() if style == 2 else label, emblem='test/pd2_kill', banner=banners[shots])
        if mode == 2:
            age = sum(STEPS[k][1] for k in seen[seen.index(credited[-1]):])
            values.update(multiplier=combat.SKULL + str(n) if n >= 2 else '', progress=round(1-age/5, 6))
        if total:
            title, best = ('SCORE TOTAL', 'RECORD') if french else ('TOTAL SCORE', 'BEST')
            values['score'] = f'{title}|{best}|{gain}|{gain}' if record else f'{title}|{gain}'
    return values


CASES = {'host': (True, 3, 1), 'client': (False, 2, 2)}


def replay(ref, modded):
    trace = {}
    for tag, (host, choice, mode) in CASES.items():
        vm = boot(ref, modded, host, choice, mode)
        for key in STEPS:
            trace[f'life.{tag}.{key}'] = run(vm, modded, key, mode)
    return trace


def check(e, frames, modded):
    for point, row in frames.items():
        _, tag, key = point.split('.')
        host, choice, mode = CASES[tag]
        expected = native(key, host)
        if modded:
            expected.update(display(key, choice, mode))
        for field, value in expected.items():
            e.expect(point + '.' + field, row[field], value)


LIMITS = ['Cycle de vie : vrais callbacks, chargement/écriture en mémoire et localisation initiale, '
          'pas de bascule de langue à chaud. Chute par on_downed, sans simulation d’une partie complète. '
          'Le contrôleur est détruit par HUDManager ; la mise au rebut de son arbre Diesel est simulée. '
          'Le même état Lua survit jusqu’au prochain init_finalize pour éprouver le reset.']
WITNESS = 'test_hud_parity_lifecycle.LifecycleReplay.test_stock_clocks_and_manager_boundaries'


def signal(tag):
    role = 'Hôte · FR · Cartes puis Impact' if tag == 'host' else 'Client · EN · Impact puis Cartes'
    scene = Scenario('R13.9 · Cycle de vie', role,
                     'Deux tirs et tourelle, désactivation avec relecture des booléens puis bascule de mode.',
                     'Retour du callback, +1 et +2 ms, trames pleines, chrono de chute du jeu.',
                     'Redémarrage sur le même HUD, destruction puis nouveau gestionnaire.',
                     'Sans killfeed aucun texte de combat ; le jeu conserve timer, statistiques et mises à jour.',
                     'Basculer record, score et killfeed pendant le cumul, tomber, changer de format puis relancer.')
    death = 'CopDamage:die' if tag == 'host' else 'HuskCopDamage:die'
    sources = tuple(dict.fromkeys(MANAGER + DOWNS + combat.SHOT + combat.SYNC + (death,) + combat.BASE))
    return Signal('life.' + tag, 'Options, chute et nouveau braquage', 'P1', scene, sources,
                  'HUDManager, PlayerDamage → core, ky_playerdamage et callbacks JSON → rendu de combat',
                  'Carte ou jauge, médaille, titre de série, total et record, horloge transmise au script natif.',
                  'La chute réinitialise la série d’arme, pas le score ni le cumul en cours. Recharger core ou redimensionner ne réarme pas First Blood. '
                  'Chaque init_finalize repart à vide, puis récompense la première élimination.',
                  tuple(f'life.{tag}.{key}' for key in STEPS), check, WITNESS)


SIGNALS = tuple(signal(tag) for tag in CASES)
