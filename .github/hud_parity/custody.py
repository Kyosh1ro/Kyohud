"""Native spectator UI: actual auto-respawn and hostage-exchange state machines."""
import test_hud_local_custody_native as host
from .model import Scenario, Signal


PATHS = {'IngameWaitingForRespawnState': 'states/ingamewaitingforrespawn.lua',
         'HUDPlayerCustody': 'managers/hud/hudplayercustody.lua', 'PlayerManager': 'managers/playermanager.lua'}
ROUTES = {'auto': host.AUTO, 'trade': host.TRADE}


def replay(ref, modded):
    chunks = host.game_chunks()
    result = {}
    for key, steps in ROUTES.items():
        trace, _, _, foreign = host.replay(modded, host.COMMON + steps, chunks, key == 'auto')
        for phase, f in trace.items():
            result[key + '.' + phase] = dict(
                custody=f['custody'], down=f['downed'], unit=f.get('unit'), spawns=f['spawns'], fades=f['fades'],
                clocks=f['clocks'], titles=f['titles'], offers=f['offers'], negotiations=f['negotiations'],
                time=f['clock'] if f['clock_visible'] else None, title=f['title'] if f['title_visible'] else None,
                offer=f['offer_text'] if f['can_trade'] else None, controls=f['controls'], foreign=len(foreign))
    return result


def spectator(e, frames, modded):
    clocks = {'spectating': '02:00', 'next': '01:59', 'previous': '01:59', 'trade_delay_over': '01:55'}
    for point, f in frames.items():
        route, phase = point.split('.')
        watching = phase not in ('pre', 'down', 'still_downed', 'death', 'returned')
        timed = watching and route == 'auto'
        offered = phase in ('offered', 'offered_again', 'accepted', 'release_deadline', 'released')
        replaced = phase in ('spawned', 'released', 'returned')
        expected = dict(custody=watching, spawns=int(replaced), fades=int(replaced or phase in ('fade', 'fade_boundary')),
                        clocks=int(timed), titles=int(timed), time=clocks.get(phase, '00:00') if timed else None,
                        title='HUD_RESPAWNING_IN' if timed else None, offers=int(offered),
                        offer='MENU_SPECTATOR_BEING_TRADED' if offered else None,
                        negotiations=int(phase in ('enter', 'spectating', 'next', 'previous')),
                        unit=102 if replaced else 101 if phase in ('pre', 'down', 'still_downed') else None,
                        foreign=0, controls=watching, down=phase in ('down', 'still_downed', 'death'))
        for key, value in expected.items():
            e.expect(point + '.' + key, f[key], value)


def signal(key):
    auto = key == 'auto'
    case = Scenario('R13.2 · Garde à vue', 'Hôte', 'Expiration à terre et spectateur, avec ' +
                    ('retour automatique.' if auto else 'échange d’otage.'),
                    'Mise à jour spectateur puis TradeManager ; délai de 5 s distinct du retour.',
                    'Nouvelle unité puis sortie du mode spectateur.', 'Interface spectateur native non remplacée.',
                    'Changer deux fois de coéquipier suivi puis ' +
                    ('attendre le zéro et le fondu.' if auto else 'perdre le premier otage puis réussir l’échange.'))
    sources = ('PlayerManager:on_enter_custody', 'IngameWaitingForRespawnState:update')
    sources += (('HUDPlayerCustody:set_respawn_time',) if auto else
                ('IngameWaitingForRespawnState:begin_trade', 'IngameWaitingForRespawnState:cancel_trade',
                 'HUDPlayerCustody:set_can_be_trade_visible'))
    return Signal('custody.' + key, 'Retour automatique' if auto else 'Offre d’échange et retrait', 'P1', case,
                  sources, 'État spectateur → HUDPlayerCustody ; KyoHUD actif avant et après',
                  'Horloge, titre, négociation et proposition visibles, commandes du spectateur',
                  'Un seul retour après le fondu, jamais au premier 00:00.' if auto else
                  'Aucune horloge automatique ; une seule offre, retrait puis nouvelle proposition et un seul retour.',
                  tuple(key + '.' + phase for phase, _ in host.COMMON + ROUTES[key]), spectator,
                  'test_hud_parity_campaign.CustodyReplay.test_zero_offer_withdrawal_and_release_are_distinct', 'native')


SIGNALS = tuple(map(signal, ROUTES))
