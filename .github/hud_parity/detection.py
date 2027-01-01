"""R13.6 — distinguish the player feed, the animated dial and the sound latch."""
import test_hud_r12_detection as meter
from .model import Scenario, Signal


PATHS = {'PlayerMovement': 'units/beings/player/playermovement.lua',
         'UnitNetworkHandler': 'network/handlers/unitnetworkhandler.lua',
         'HUDManager': 'managers/hudmanagerpd2.lua', 'HUDSuspicion': 'managers/hud/hudsuspicion.lua',
         'math.lerp': '../core/lib/utils/coremath.lua'}
SOURCES = ('PlayerMovement:on_suspicion', 'PlayerMovement:_calc_suspicion_ratio_and_sync',
           'PlayerMovement:_feed_suspicion_to_hud', 'HUDManager:set_suspicion', 'HUDSuspicion:feed_value',
           'HUDSuspicion:discovered', 'HUDSuspicion:back_to_stealth', 'HUDSuspicion:animate_eye',
           'HUDSuspicion:hide', 'math.lerp')
LIMITS = ['Détection : méthodes et coroutine du jeu, répartiteur de test R12. Horloge de 125 ms pour '
          'isoler les reprises. Le cadran est lissé, les barres montrent directement la cible, pas la '
          'même interpolation. Les marqueurs des gardes dans le monde ne font pas partie du cadran.']
START = 'hud_suspicion_start'
FOUND = 'hud_suspicion_discovered'
# Expected unscaled player state, visible KyoHUD value and native signal history.
# A nil reading and the boolean clear are different. The first client 255 is for another peer.
PUBLISH = {
    'host': {
        'idle': (None, None, '', ''),
        'low': (.25, '40%', START, '1:64'),
        'high': (.75, '80%', START, '1:64,1:191'),
        'unchanged': (.75, '80%', START, '1:64,1:191'),
        'lower_remains': (.25, '40%', START, '1:64,1:191,1:64'),
        'clearing': (False, '40%', START, '1:64,1:191,1:64,1:0'),
        'clear': (False, None, START, '1:64,1:191,1:64,1:0'),
        'restarted': (.5, '60%', f'{START},{START}', '1:64,1:191,1:64,1:0,1:127'),
        'alarm': (False, None, f'{START},{START}', '1:64,1:191,1:64,1:0,1:127,1:0'),
    },
    'client': {
        'idle': (None, None, '', ''), 'other': (None, None, '', ''),
        'partial': (.5, '60%', START, ''), 'numeric_full': (1, '100%', START, ''),
        'pending': (True, '100%', START, ''), 'detected': (True, '!', f'{START},{FOUND}', ''),
        'clearing': (False, '!', f'{START},{FOUND}', ''), 'clear': (False, None, f'{START},{FOUND}', ''),
    },
}
# Accepted successive messages before a single animation resume, then a repeat
# on the last frame of the *same* episode. The native eye starts at 0, not 1.
EDGES = {
    'clear': (
        ('start', 'rpc:suspicion(2,127,s.sender);k.ticks(4)', .5, '60%', START),
        ('pair', 'rpc:suspicion(2,0,s.sender);rpc:suspicion(2,127,s.sender);k.ticks(20)', .5, None, START),
        ('again', 'rpc:suspicion(2,127,s.sender);k.ticks(4)', .5, '60%', f'{START},{START}'),
    ),
    'repeat': (
        ('start', 'rpc:suspicion(2,255,s.sender);k.ticks(3)', True, '!', f'{START},{FOUND}'),
        ('four', 'k.ticks(29)', True, '!', f'{START},{FOUND}'),
        ('last', 'rpc:suspicion(2,255,s.sender);k.ticks(1)', True, '!', f'{START},{FOUND}'),
        ('end', 'k.ticks(1)', True, None, f'{START},{FOUND}'),
        ('new', 'rpc:suspicion(2,255,s.sender);k.ticks(3)', True, '!', f'{START},{FOUND},{START},{FOUND}'),
    ),
}
READ = '''
    function read_meter()
        local p=meter and meter()
        if not p or not p:visible() or not (p:alpha()>0) then return nil,nil,nil,nil end
        local root=r._root_panel
        if p:parent()~=root or root:parent()~=s.player.panel then return 'detached',nil,nil,nil end
        for _,q in ipairs({root,s.player.panel}) do
            if not q:visible() or not (q:alpha()>0) then return 'hidden',nil,nil,nil end
        end
        local label=p:child('value')
        local _,_,w,h=label:text_rect()
        if not (w>0 and w<=label:w() and h>0 and h<=label:h()) then return 'clipped',nil,nil,nil end
        local function band(x)
            if not x:visible() or x:parent()~=p or not (x:alpha()>0) then return end
            local c=x:color()
            if c.b>c.g and c.g>c.r then return 'blue' end
            if c.r>.85 and c.b<.4 and c.g<.35 then return 'red' end
            if c.r>c.g and c.g>.35 and c.g<.7 and c.b<.4 then return 'orange' end
            if c.r>=c.g and c.g>.77 and c.b<.5 then return 'yellow' end
        end
        local tint=band(label)
        local function arm(side)
            local leaf,track=p:child(side),p:child(side..'_track')
            if not tint or band(leaf)~=tint or not track:visible() or not (track:alpha()>0)
                or track:layer()>=leaf:layer() or not (track:w()>0) then return nil end
            return math.floor(100*leaf:w()/track:w()+.5)
        end
        return label:text(),tint,arm('left'),arm('right')
    end
'''


def boot(ref, modded, host):
    vm = (meter.scene(host=host) if modded else
          meter.native.boot(False, chunks=tuple(meter.native.game_chunks()), host=host, size=(1198, 674)))
    vm.execute(ref.method(PATHS['math.lerp'], 'math.lerp'), name='@core/lib/utils/coremath.lua')
    vm.execute(READ)
    return vm


def replay(ref, modded):
    trace = {}
    for key, steps in [('host', meter.native.HOST), ('client', meter.native.CLIENT), *EDGES.items()]:
        vm = boot(ref, modded, key == 'host')
        for phase, action, *_ in steps:
            vm.execute(action, name=f'@detection/{key}/{phase}')
            dial = vm.globals().k.snapshot()
            label, tint, left, right = vm.globals().read_meter()
            rings = [round(dial[side], 5) if dial[side + '_visible'] else None for side in ('left', 'right')]
            trace[f'detect.{key}.{phase}'] = dict(
                source=dial.source, remote=dial.remote, wire=dial.wire, sounds=dial.sounds,
                stock=dial.visible, rings=rings, confirmed=dial.detected, copies=dial.copies,
                text=label, tint=tint, arms=[left, right])
    return trace


def check(e, frames, modded):
    for point, frame in frames.items():
        _, key, phase = point.split('.')
        if key in PUBLISH:
            source, text, sounds, wire = PUBLISH[key][phase]
        else:
            source, text, sounds = next(row[2:] for row in EDGES[key] if row[0] == phase)
            wire = ''
        number, color = {None: (None, None), '40%': (40, 'blue'), '60%': (60, 'yellow'),
                         '80%': (80, 'orange'), '100%': (100, 'orange'), '!': (100, 'red')}[text]
        native = not modded and text is not None
        ring = .52 if (key, phase) == ('host', 'clearing') else .5 + (number or 0) / 200
        expected = dict(source=source, remote=True if key == 'client' and phase != 'idle' else None,
                        sounds=sounds, wire=wire, stock=native, confirmed=native and text == '!', copies=0,
                        rings=[ring if native else None]*2, arms=[number if modded else None]*2,
                        tint=color if modded else None, text=text if modded else None)
        for name, value in expected.items():
            e.expect(point + '.' + name, frame[name], value)


WITNESS = 'test_hud_parity_campaign.DetectionReplay.test_native_arcs_messages_latches_and_rearm'
SIGNALS = tuple(
    Signal('detect.' + key, title, 'P1', Scenario('R13.6 · Détection', role, condition,
           'Cible, puis reprises de 125 ms.', withdrawal, 'Épisode natif préexistant prioritaire ; essai de repli séparé.',
           reproduce), SOURCES + (() if key == 'host' else ('UnitNetworkHandler:suspicion',)),
           'PlayerMovement → HUDManager → œil ou étau', 'Deux arcs ou deux barres, couleur, texte, sons et envois',
           expected, tuple(f'detect.{key}.{p}' for p in (PUBLISH[key] if key in PUBLISH else [s[0] for s in EDGES[key]])),
           check, WITNESS)
    for key, role, title, condition, withdrawal, reproduce, expected in (
        ('host', 'Hôte', 'Maximum de deux observateurs', 'Décalage de HUD actif.', 'Lâcher le dernier puis passer en alarme.',
         'Croiser deux cônes de vue puis les quitter séparément.', '40 → 80 → 40 %, sans renvoi identique.'),
        ('client', 'Client', 'Maximum numérique et confirmation', 'Message étranger puis local.', 'Retour furtif et extinction.',
         'Recevoir 127, 254, 255 puis zéro.', '100 % orange avant le ! rouge et le son de découverte.'),
        ('clear', 'Client', 'Retrait et nouvelle valeur avant reprise', 'Deux messages sur la même trame.', 'Fin du premier épisode.',
         'Après 127, recevoir 0 puis 127 avant la trame suivante et republier après 2,5 s.',
         'Ne pas annuler le retour furtif en attente ; conserver le signal sonore de la reprise.'),
        ('repeat', 'Client', 'Confirmation reçue deux fois', 'Première découverte depuis le repos.', 'Fin selon le cadran animé.',
         'Recevoir une seconde confirmation à 4 s, puis une autre après extinction.',
         'Un seul départ et une seule découverte par épisode. Ne pas couper le ! avant le témoin natif.'),
    )
)
