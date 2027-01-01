"""R13.8 — native death and scoring hooks, then effective combat primitives."""
from pathlib import Path
import json
from lupa.luajit21 import LuaRuntime
from test_hud_r12_scored_routes import COP, ROOT, bind_deaths, fight
from .model import Scenario, Signal


PATHS = {'CopDamage': COP, 'CopDamage.is_civilian': COP, 'PlayerManager': 'managers/playermanager.lua',
         'HuskCopDamage': 'units/enemies/cop/huskcopdamage.lua', 'CivilianDamage': 'units/civilians/civiliandamage.lua',
         'UnitNetworkHandler': 'network/handlers/unitnetworkhandler.lua', 'table.list_to_set': '../core/lib/utils/coretable.lua'}
BASE = ('CopDamage:_on_death', 'CopDamage:_on_damage_received', 'CopDamage:chk_killshot',
        'PlayerManager:on_killshot', 'CopDamage.is_civilian', 'table.list_to_set')
SHOT = ('CopDamage:damage_bullet', 'CopDamage:_apply_damage_reduction', 'CopDamage:_apply_min_health_limit',
        'CopDamage:_apply_damage_to_health', 'CopDamage:_send_bullet_attack_result')
SYNC = ('CopDamage:_send_bullet_attack_result', 'UnitNetworkHandler:damage_bullet',
        'CopDamage:sync_damage_bullet', 'CopDamage:_send_sync_bullet_attack_result')

FIXTURE = Path(__file__).with_suffix('.lua').read_text('utf-8')
STOCK = r'''
function ignore() end
function alive(o) return o and not o.dead end
function math.clamp(v,a,b) return math.min(b,math.max(v,a)) end
Message={OnEnemyKilled='kills'};Network={is_server=function() return server end}
Application={time=function() return app end};app=200;clock=100.06
session={};PlayerManager={};pm=setmetatable({_message_system={}},{__index=PlayerManager})
managers={hud={},player=pm};tweak_data={upgrades={},blackmarket={}}
player={};move={};function player:movement() return move end
function player:character_damage() return nil end
function pm:player_unit() return player end
function pm:has_category_upgrade() return false end
function pm:has_activate_temporary_upgrade() return false end
function pm:upgrade_value(cat,k,default) return default end
'''


def boot(ref, modded, host, language='english', mode=1, style=2):
    if modded:
        vm = fight(host)
    else:
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.globals().server = host
        vm.execute(STOCK)
        bind_deaths(vm)
        assert vm.eval('kyohud==nil and Hooks==nil')
    for key in dict.fromkeys(SHOT + SYNC + ('CopDamage:_on_damage_received', 'CopDamage.is_civilian', 'table.list_to_set')):
        path = PATHS.get(key) or PATHS[key.partition(':')[0]]
        vm.execute(ref.method(path, key), name='@lib/' + path)
    vm.execute(ref.extract(COP, 'civilian_types', r'^CopDamage\.civilian_types = .*?^\}\)$'))
    vm.execute(ref.extract(COP, 'body_limit', r'^CopDamage\.BODY_INDEX_MAX = \d+$'))
    if modded:
        catalog = json.loads((ROOT / 'loc' / (language + '.json')).read_bytes())
        vm.globals().catalog = vm.table_from(catalog)
        vm.globals().mode, vm.globals().style = mode, style
    vm.execute(FIXTURE, name='@hud_parity/combat.lua')
    return vm


# Last column is the number of distinct deaths credited to the player so far. The first
# two publications concern one damaged target; the third repeats the fatal hit.
SHOTS = {
    'graze': ("shoot('cop',false,10)", .08, 0), 'first': ('shoot(nil,true)', .10, 1),
    'dead': ('shoot(nil,false)', .08, 1), 'two': ("shoot('security')", .23, 2),
    'three': ("shoot('swat')", .23, 3), 'four': ("shoot('gangster')", .23, 4),
    'five': ("shoot('heavy_swat')", .23, 5), 'six': ("shoot('fbi_vet')", .23, 6),
    'spray': ('', .56, 6), 'hold': ('', .30, 6), 'tail': ('', 1.10, 6),
    'weapon': ('', .72, 6), 'no_combo': ('', 1.05, 6), 'fade': ('', .77, 6), 'clear': ('', .51, 6),
}
# Last column: native civilian callbacks, including the repeated death notice.
MIXED = {
    'remote': ("receive_bullet('remote',true)", .08, 0), 'reject': ("receive_bullet('local',false)", .06, 0),
    'local': ('receive_bullet(nil,true)', .16, 0), 'duplicate': ('receive_bullet(nil,true)', .13, 0),
    'hurt': ("civil('hurt')", .08, 1), 'penalty': ("civil('death')", .21, 2),
    'repeat': ("civil('death')", .25, 3), 'fade': ('', 4.28, 3), 'clear': ('', .51, 3),
}
STEPS = {'shots': SHOTS, 'mixed': MIXED}
SKULL = 'guis/textures/pd2/cn_miniskull|×'
FIELDS = ('cards score burst multiplier banner medal emblem faults progress penalty_color total_color '
          'combo family enemies sentries violations').split()


def observe(vm, modded):
    row = dict(vm.globals().effects())
    if modded:
        row.update(zip(FIELDS, vm.globals().read_ink(), strict=True))
        if row['progress'] is not None:
            row['progress'] = round(row['progress'], 6)
    return row


def advance(vm, modded, action, dt):
    if action:
        vm.execute(action, name='@combat/input')
    vm.globals().app += dt
    if modded:
        vm.globals().step(dt)
    else:
        vm.globals().clock += dt
    return observe(vm, modded)


def replay(ref, modded):
    trace = {}
    for role, host in (('host', True), ('client', False)):
        for name, script in STEPS.items():
            vm = boot(ref, modded, host, mode=1 if host else 2)
            for key, (action, dt, _) in script.items():
                trace[f'combat.{role}.{name}.{key}'] = advance(vm, modded, action, dt)
    return trace


def publications(family, key, host):
    if family == 'shots':
        n = SHOTS[key][2]
        return dict(confirm=n+1, heads=int(n > 0), lethal=int(n > 0), stat=n, all=n, shots=n+1,
                    notices=n, enemy=n, damage=n+1, sent=n+1, wire=n, mutator=n if host else 0,
                    listeners=n+1, unregister=0, disabled=0, health=0 if n else 90, personal=n, deaths=n)
    calls = MIXED[key][2]
    local = key not in ('remote', 'reject')
    deaths = 2 if local else 1
    sent = 1 if key == 'remote' else 2
    return dict(confirm=0, heads=0, lethal=0, stat=0, all=0, shots=0, notices=0, enemy=deaths,
                damage=int(local)+calls, sent=sent, wire=sent, mutator=deaths if host else 0,
                listeners=deaths+calls, unregister=max(0, calls-1), disabled=0 if host else max(0, calls-1),
                health=100 if key == 'reject' else 0, personal=0, deaths=deaths)


# Expected strings and timings are independent of the mod tables, timer records
# and measured positions. On this desktop the record precedes the heist total.
CARDS = ('test/pd2_kill|Cop|+1', 'Guard|+1', 'SWAT|+1', 'Gangster|+1', 'Heavy SWAT|+1', 'Fbi vet|+2')
BANNERS = ('', '', 'DOUBLE KILL', 'TRIPLE KILL', 'OVERKILL', 'FRENZY', 'CARNAGE')


def paint(family, key, mode, style=2):
    dynamic = mode == 2
    first = 'FIRST BLOOD' if style == 2 else 'First Blood'
    spray = 'SPRAY DOWN' if style == 2 else 'Spray Down'
    values = dict(cards='', score='', burst='', multiplier='', banner='', medal='', emblem='',
                  faults='', progress=None, penalty_color='', total_color='', combo=0, family=0,
                  enemies=0, sentries=0, violations=0)
    if family == 'shots':
        n = SHOTS[key][2]
        if not n:
            return values
        timed_out = key in ('no_combo', 'fade', 'clear')
        total = ('', '+1', '+2', '+3', '+4', '+5', '+7')[n]
        values.update(score=f'TOTAL SCORE|BEST|{total}|{total}', combo=0 if timed_out else n,
                      family=n, enemies=n, banner='' if timed_out else BANNERS[n])
        if key in ('spray', 'hold', 'tail'):
            values.update(medal=spray, emblem='test/csb_switch')
        elif key in ('weapon', 'no_combo'):
            values.update(medal='SHOTGUN SPREE')
        elif key not in ('fade', 'clear'):
            values.update(medal=first, emblem='test/pd2_kill')
        cards = CARDS[:n][-2:] if key == 'fade' else CARDS[:n][-5:]
        # Age of the last scored kill at the observation, not the last callback.
        age = {'first': .10, 'dead': .18, 'spray': .79, 'hold': 1.09, 'tail': 2.19,
               'weapon': 2.91, 'no_combo': 3.96, 'fade': 4.73}.get(key, .23)
    else:
        if key in ('remote', 'reject'):
            return values
        charged = MIXED[key][2] > 1
        total, n = ('-24', 2) if charged else ('+1', 1)
        values.update(score=f'TOTAL SCORE|BEST|+1|{total}', enemies=1, sentries=1,
                      total_color='FF381F' if charged else '')
        cards = ['test/equipment_sentry|Cop|+1'] if key != 'fade' else []
        if charged:
            cards.append('Civilian|-25')
        age = {'local': .16, 'duplicate': .29, 'hurt': .37, 'penalty': .21,
               'repeat': .46, 'fade': 4.74, 'clear': 5.25}[key]
    if key != 'clear':
        values.update(cards=cards[-1] if dynamic else '|'.join(cards), burst=total,
                      penalty_color='FF5C4D' if total == '-24' else '')
        if dynamic:
            values.update(multiplier=SKULL + str(n) if n >= 2 else '', progress=round(1-age/5, 6))
    return values


def check(e, frames, modded):
    for point, row in frames.items():
        _, role, family, key = point.split('.')
        host = role == 'host'
        want = publications(family, key, host)
        if modded:
            want.update(paint(family, key, 1 if host else 2))
        for field, value in want.items():
            e.expect(point + '.' + field, row[field], value)


LIMITS = ['Combat : on compare les effets natifs, pas un score vanilla inexistant. Les points et les titres sont '
          'des règles KyoHUD. Message et destinataire Lua réels, transport et corps simulés. Les marques utilisent '
          'les identifiants de textures du double. Style Facettes sur 1920 × 1080 ; les autres combinaisons sont '
          'des contrôles complémentaires. La largeur simulée tient compte des glyphes, pas de leur forme Diesel.']
WITNESS = 'test_hud_parity_combat.CombatReplay.test_native_delivery_and_display_are_independent'


def signal(role, family):
    host, shots = role == 'host', family == 'shots'
    death = 'CopDamage:die' if host else 'HuskCopDamage:die'
    observer = 'CopDamage:die' if host else 'PlayerManager:on_killshot'
    word, view = ('Hôte', 'cartes') if host else ('Client', 'Impact')
    sources = SHOT if shots else SYNC + ('CivilianDamage:_on_damage_received',)
    title = 'Tir, série et file de médailles' if shots else 'Sentry, perte civile et record'
    scenario = Scenario('R13.8 · Combat', word,
                        'Éraflure, tête, doublon puis six victimes au total.' if shots else 'Propriétaire tiers puis local, refus, blessure et décès civil.',
                        'Tir : combo 3 s, médaille 1,75 s et cumul 5 s.' if shots else 'Doublons avant expiration distincte des cartes, cumul 5 s.',
                        'Retrait progressif et maintien du total et du record.',
                        'Aucune substitution aux statistiques et notifications du jeu.',
                        'Enchaîner six tirs mortels au fusil à pompe.' if shots else 'Faire tirer une tourelle, puis blesser et tuer un civil.')
    return Signal(f'combat.{role}.{family}', f'{title} · {word} / {view}', 'P1', scenario,
                  sources + (death,) + BASE, ('damage_bullet → ' + observer) if shots else
                  ('damage_bullet RPC → ' + death + ' ; CivilianDamage:_on_damage_received'),
                  'Noms, icônes, gains, cumul, record, série et médailles, ordre des cartes ou jauge Impact.',
                  'Six éliminations pour +7 ; trois médailles successives.' if shots else
                  'Tourelle +1, civil −25 une seule fois : −24, record +1 sans combo ni médaille.',
                  tuple(f'combat.{role}.{family}.{key}' for key in STEPS[family]), check, WITNESS)


SIGNALS = tuple(signal(role, name) for role in ('host', 'client') for name in STEPS)
