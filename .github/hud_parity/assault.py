"""R13.5 — native finite-wave, hostage, Phalanx and escape publications."""
from contextlib import ExitStack, nullcontext
import os
from pathlib import Path
from unittest.mock import patch

import test_hud_alerts_casing as casing
from test_hud_assault_r28 import render, scene, stock_dispatch
from .model import Scenario, Signal


PATHS = {'GroupAIStateBase': 'managers/group_ai_states/groupaistatebase.lua',
         'GroupAIStateBesiege': 'managers/group_ai_states/groupaistatebesiege.lua',
         'UnitNetworkHandler': 'network/handlers/unitnetworkhandler.lua',
         'HUDAssaultCorner': 'managers/hud/hudassaultcorner.lua', 'HUDManager': 'managers/hudmanagerpd2.lua'}
COUNTERS = ('GroupAIStateBase:hostage_count', 'GroupAIStateBase:sync_hostage_headcount',
            'UnitNetworkHandler:sync_hostage_headcount', 'HUDManager:set_control_info',
            'HUDAssaultCorner:set_control_info', 'HUDAssaultCorner:_animate_wave_started')
WAVES = COUNTERS + ('HUDManager:sync_start_assault', 'HUDManager:sync_end_assault',
                    'HUDAssaultCorner:set_assault_wave_number', 'HUDAssaultCorner:get_completed_waves_string')
VIP = ('GroupAIStateBesiege:set_assault_endless', 'GroupAIStateBesiege:set_phalanx_damage_reduction_buff',
       'UnitNetworkHandler:sync_assault_endless', 'UnitNetworkHandler:sync_damage_reduction_buff',
       'GroupAIStateBesiege:set_damage_reduction_buff_hud', 'HUDManager:sync_set_assault_mode',
       'HUDAssaultCorner:_get_assault_strings', 'HUDAssaultCorner:set_buff_enabled')
ESCAPE = ('HUDManager:feed_point_of_no_return_timer', 'HUDAssaultCorner:feed_point_of_no_return_timer')
LIMITS = ['Assaut : relais et compteur du jeu sur cadre simulé ; début de vague exécuté à la frontière du '
          'callback. Ni délai d’ouverture, ni animations de fin, ni cadence audio qualifiés par ce rejeu.',
          'PNR : entrée et sortie du volume fournies au relais standard. Les bips et la synchronisation du '
          'producteur complet sont contrôlés séparément. Pas de conclusion sur les évacuations spéciales.']
# Same observation in both arms. Never use a module's verdict as the visibility oracle.
READ = '''
    function visible_leaf(p)
        for i=1,10 do
            if not (alive(p) and p:visible() and p:alpha()>0) then return false end
            if p==_init_fp then return true end
            local parent=p:parent()
            if not alive(parent) or (p._name and parent:child(p._name)~=p) then return false end
            p=parent
        end
        return false
    end
    function ink(p)
        if not visible_leaf(p) then return nil end
        local _,_,w,h=p:text_rect()
        if w>0 and w<=p:w()+.5 and h>0 and h<=p:h()+.5 then return p:text() end
    end
    function title()
        if not A or not A._title_panel then return nil end
        for _,p in ipairs({A._title_a,A._title_b}) do
            local s=ink(p)
            if s and p:x()<A._title_panel:w() and p:x()+p:w()>0 then return s:match('^(.-) ///') end
        end
    end
'''
SETUP = READ + '''
    G._hostage_headcount=0; G._teams={law1={}}
    captures,checks,flashes=0,0,0
    managers.player={captured_hostage=function() captures=captures+1 end,
        has_team_category_upgrade=function() return false end}
    function G:check_gameover_conditions() checks=checks+1 end
    local function noop() end
    _na.h_bg.stop=noop
    function _na.h_bg:animate() flashes=flashes+1 end
    local bg=V:child('bg'); bg.stop=noop; bg.animate=noop
    function _na.icon_assaultbox:set_image(path) self.image=path end
    function count(n)
        if host then G._hostage_headcount=n;G:sync_hostage_headcount()
        else UnitNetworkHandler:sync_hostage_headcount(n) end
    end
    function endless(on)
        if host then G:set_assault_endless(on) else UnitNetworkHandler:sync_assault_endless(on) end
    end
    function damage(v)
        if host then G:set_phalanx_damage_reduction_buff(v) else UnitNetworkHandler:sync_damage_reduction_buff(v) end
    end
    if WB then
        local wb=WB:child('bg');wb.stop=noop;wb.animate=noop
        WT:set_shape(0,0,WB:w(),WB:h())
    end
    if A then RT:mount(H) end
    function wave()
        return WT:text(),visible_leaf(WT),ink(A and A._wave_text),title(),music,
            _na.num_hostages:text(),visible_leaf(_na.num_hostages),ink(A and A._hostages_prim),
            ink(A and A._converted_prim),captures,checks,flashes,sent,visible_leaf(foreign)
    end
    function vip_read()
        return C.ids and C.ids[1],G._teams.law1.damage_reduction,visible_leaf(shield),
            B:visible(),title(),ink(A and A._vip_line),sent
    end
'''
NORMAL = 'POLICE ASSAULT IN PROGRESS'
CAPTAIN = 'ÉLIMINEZ LE VIP'
# action, hostages, number of publications, visible title
FINITE = {
    'start': ('start(2);C:_animate_wave_started(WB,C);tick(.51)', 0, 0, NORMAL),
    'capture': ('count(7);tick(.001)', 7, 1, NORMAL),
    'release': ('count(0);tick(.002)', 0, 2, NORMAL),
    'end': ('finish(2);tick(.6)', 0, 2, 'SURVÉCU'),
    'off': ('kyohud.settings.enable_assault=false;tick(.6)', 0, 2, None),
}
# action, authoritative protection, server messages, title
PHALANX = {
    'mode': ('start(2);tick(.51);endless(true);tick(.01)', None, 1, CAPTAIN),
    'weak': ('damage(.1);tick(.002)', .1, 2, CAPTAIN),
    'strong': ('damage(.35);tick(.001)', .35, 3, CAPTAIN),
    'off': ('kyohud.settings.enable_assault=false;tick(.6)', .35, 3, None),
    'on': ('kyohud.settings.enable_assault=true;tick(.6)', .35, 3, CAPTAIN),
    'gone': ('damage(-1);tick(.001)', None, 4, CAPTAIN),
    'end': ('endless(false);tick(.6)', None, 5, NORMAL),
}
PNR = {
    'out': (12, False, '00:12', 'ESCAPE NOW!'),
    'in': (11.9, True, '00:11', 'STAY IN THE ZONE'),
    'cross': (11.1, False, '00:11', 'ESCAPE NOW!'),
    'fraction': (.6, True, '00:00', 'STAY IN THE ZONE'),
    'terminal': (0, False, '00:00', 'POINT OF NO RETURN'),
    'hide': (None, None, '00:00', None),
}


def methods(ref, names):
    return '\n'.join(ref.method(PATHS[n.partition(':')[0]], n) for n in names)


def escape(ref, modded):
    # Install the real relay before registration, not over the resulting hook.
    with ExitStack() as stack:
        if not modded:
            for module in (render, casing):
                stack.enter_context(patch.object(module, '_read', return_value=''))
        stack.enter_context(patch.object(render, 'DIESEL', render.DIESEL + '\nkyohud.hud={};Hooks={}\n' + ref.hooks))
        stack.enter_context(patch.object(casing, 'NATIVE_PNR_SHOW_FIXTURE',
                                         casing.NATIVE_PNR_SHOW_FIXTURE + '\n' + methods(ref, ESCAPE)))
        vm, ok = casing._lua_with_assault_and_alerts_casing_slice(True)
    if not ok:
        raise ValueError('Hôte PNR incomplet')
    vm.execute(READ + '''
        math.round=function(v) return math.floor(v+.5) end
        H,RT,A=managers.hud,kyohud.hud.runtime,kyohud.hud.alerts
        S=managers.groupai:state(); t=1
        kyohud.settings.enable_assault=false
        if RT then RT:mount(H) end
        function pnr(value,inside,first)
            if value then
                S._point_of_no_return_timer=value; S._is_inside_point_of_no_return=inside
                if first then
                    S._point_of_no_return_id=91; S._point_of_no_return_tweak_id='noreturn'
                    H:show_point_of_no_return_timer('noreturn')
                end
                H:feed_point_of_no_return_timer(value,inside)
            else H:hide_point_of_no_return_timer() end
            t=t+.003; if RT then RT:update(H,t,.003) end
            return _na.pnr_timer:text(),visible_leaf(_na.pnr_timer),ink(A and A._timer_prim),
                ink(A and A._title_prim),_na.pnr_third_party:visible(),_na.pnr_timer:visible()
        end
    ''')
    fields = 'stamp native timer title foreign leaf'.split()
    return {'escape.' + k: dict(zip(fields, vm.globals().pnr(v, inside, k == 'out'), strict=True))
            for k, (v, inside, _, _) in PNR.items()}


def replay(ref, modded):
    trace = escape(ref, modded)
    source = stock_dispatch(Path(os.environ['BLT28']), ref.checkout)
    source += '\nGroupAIStateBase=GroupAIState; kyohud.hud=kyohud.hud or {}\n' + methods(ref, COUNTERS)
    for role in ('host', 'client'):
        for mode, total, key, steps, reader, fields in (
                ('skirmish', 9, 'wave', FINITE, 'wave',
                 'stock wave_visible wave title music hostages native count converts captures checks flashes sent foreign'),
                ('besiege', None, 'vip', PHALANX, 'vip_read', 'id damage shield panel title line sent')):
            # Keep the Diesel scaffolding but load no KyoHUD chunks in the control.
            with nullcontext() if modded else patch.object(render, '_read', return_value=''):
                vm = scene(mode, role == 'host', total, before_load=source)
            vm.execute(SETUP)
            for k, (action, *_) in steps.items():
                point = f'{key}.{role}.{k}'
                vm.execute(action, name='@' + point)
                trace[point] = dict(zip(fields.split(), vm.globals()[reader](), strict=True))
    return trace


def check(e, frames, modded):
    for point, frame in frames.items():
        key, *roles, k = point.split('.')
        host = roles == ['host']
        owned = modded and k not in ('off', 'hide')
        if key == 'wave':
            _, n, calls, title = FINITE[k]
            expected = dict(stock='VAGUE 2/9', wave_visible=not owned, wave='VAGUE 2/9' if owned else None,
                            music='control' if k in ('end', 'off') else 'assault', title=title if owned else None,
                            hostages=str(n), native=not owned, count=str(n) if owned else None,
                            converts='2' if owned else None, captures=int(not host and calls > 0), checks=calls,
                            flashes=calls, sent=calls if host else 0, foreign=True)
        elif key == 'vip':
            _, value, sends, title = PHALANX[k]
            line = f'POLICE DAMAGE REDUCTION: {round(value*100)}%' if value is not None and owned else None
            expected = dict(id='hud_assault_assault' if k == 'end' else 'hud_assault_vip', damage=value,
                            shield=not owned and value is not None, panel=value is not None, line=line,
                            title=title if owned else None, sent=sends if host else 0)
        else:
            _, _, stamp, title = PNR[k]
            expected = dict(stamp=stamp, native=not modded and k != 'hide', timer=stamp if owned else None,
                            title=title if owned else None, foreign=True, leaf=not owned)
        for field, want in expected.items():
            e.expect(point + '.' + field, frame[field], want)


WITNESS = 'test_hud_parity_campaign.CornerReplay.test_wave_vip_and_escape_are_independent'
SIGNALS = (
    Signal('assault.wave', 'Vague, otages et fin confirmée', 'P1', Scenario('R13.5 · Assaut', 'Hôte et client',
           'Escarmouche, vague 2 sur 9 ; capture puis libération de sept otages.', 'Relais, 1 et 2 ms, fin à 600 ms.',
           'Zéro et fin annoncée.', 'Option désactivée pendant la fin.', 'Libérer les otages et terminer la vague.'),
           WAVES, 'GroupAI ou RPC → HUDManager → coin et bandeau', 'Quantités, titre défilant et musique demandée',
           'Garder le zéro et distinguer les convertis. Une animation native par publication, sans double appel.',
           tuple(f'wave.{r}.{k}' for r in ('host', 'client') for k in FINITE), check, WITNESS),
    Signal('assault.vip', 'Protection de Winters', 'P1', Scenario('R13.5 · Assaut', 'Hôte et client',
           'Assaut sans fin puis protection modifiée indépendamment.', 'Mode et bonus séparés, trames courtes.',
           'Retirer la protection avant la fin du mode.', 'Bouclier seul quand la fonction est coupée.',
           'Faire varier le bonus, désactiver puis réactiver pendant la protection.'),
           VIP, 'Besiege ou RPC → coin → protection', 'Bouclier, titre et ligne de réduction',
           'Ne pas déduire une protection du titre ; aucun renvoi client.',
           tuple(f'vip.{r}.{k}' for r in ('host', 'client') for k in PHALANX), check, WITNESS),
    Signal('alert.pnr', 'Évacuation et changement de zone', 'P1', Scenario('R13.5 · Alertes', 'Local',
           'Sortie puis entrée dans le volume à seconde affichée constante.', 'Trames de 3 ms, durée fournie.',
           'Distinguer 0,6 s de la fin puis fermer.', 'Feuille restituée sous le parent fermé.',
           'Franchir la limite pendant la même seconde, attendre la fermeture.'),
           ESCAPE, 'HUDManager → HUDAssaultCorner → alertes', 'Chiffres et consigne ; visibilité héritée',
           'Conserver le temps natif et la vraie consigne même avant la dernière fraction de seconde.',
           tuple('escape.' + k for k in PNR), check, WITNESS),
)
