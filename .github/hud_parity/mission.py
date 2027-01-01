"""R13.4: accepted timer writes, authoritative snapshots and native notices."""
from lupa.luajit21 import LuaRuntime
import test_hud_central_notices_native as notices
import test_hud_mission_acceptance as host
from .model import Scenario, Signal


PATHS = {'GamePlayCentralManager': 'managers/gameplaycentralmanager.lua',
         'UnitNetworkHandler': 'network/handlers/unitnetworkhandler.lua',
         'HUDManager': 'managers/hudmanagerpd2.lua', 'HUDHeistTimer': 'managers/hud/hudheisttimer.lua',
         'HUDPresenter': 'managers/hud/hudpresenter.lua', 'HUDHint': 'managers/hud/hudhint.lua'}
CLOCK = ('GamePlayCentralManager:load', 'GamePlayCentralManager:update', 'GamePlayCentralManager:sync_heist_time',
         'GamePlayCentralManager:start_inverted_heist_timer', 'UnitNetworkHandler:sync_heist_time',
         'HUDManager:feed_heist_time', 'HUDManager:modify_heist_time', 'HUDHeistTimer:set_time',
         'HUDHeistTimer:modify_time', 'HUDHeistTimer:reset')
SETUP = '''
    parent=_make_parent();_make_mgr(parent);mgr=managers.hud;gpc=managers.game_play_central
    gpc._dropped_weapons={units={}}
    function gpc:_update_projectile_trails() end
    function gpc:set_flashlights_on() end
    function gpc:set_flashlights_on_player_on() end
    Network={is_server=function() return false end}
    managers.groupai={state=function(self) return self end, get_point_of_no_return_timer=function() return 30,'k' end,
        sync_point_of_no_return_timer=function(self,t,id) assert(id=='k');pnr=t end}
    UnitNetworkHandler={_gamestate_filter={any_ingame=true},_verify_gamestate=function(ok) return ok end,
        _verify_sender=function(sender) return sender=='host' end}
    function tick(time) Application:_set_time(time); gpc:update(time,.016) end
    function option(enabled)
        if modded then kyohud.settings.enable_mission=enabled;kyohud.hud.runtime:refresh_settings(mgr) end
    end
    function visible_clock()
        if not modded then return nil end
        local rt=kyohud.hud.runtime._root_panel
        local root=kyohud.hud.mission._root_panel
        local text=kyohud.hud.mission._timer_prim
        local p=parent
        if not (alive(p) and p:visible() and p:alpha()>0 and text and root and rt) then return nil end
        for _,leaf in ipairs({rt,root,text}) do
            if not (alive(leaf) and p:child(leaf._name)==leaf and leaf:visible() and leaf:alpha()>0
                and leaf:x()>=-.01 and leaf:y()>=-.01 and leaf:x()+leaf:w()<=p:w()+.01
                and leaf:y()+leaf:h()<=p:h()+.01) then return nil end
            p=leaf
        end
        local _,_,w,h=text:text_rect()
        if w>0 and h>0 and w<=text:w()+.01 and h<=text:h()+.01 then return text:text() end
    end
'''
# action, native text, expected visible replacement (None = restored native leaf)
STEPS = {
    'load': ('''gpc:load({GamePlayCentralManager={heist_timer=3661,heist_timer_running=false}})
        tick(100);mgr:_create_heist_timer({});stock=mgr._hud_heist_timer._timer_text
        if modded then kyohud.hud.runtime:mount(mgr) end''', '00:00', '01:01:01'),
    'feed': ('mgr:feed_heist_time(100)', '01:40', '01:40'),
    'sync': ("UnitNetworkHandler:sync_heist_time(580,1,'host')", '01:40', '09:40'),
    'pnr': ("UnitNetworkHandler:sync_heist_time(55,2,'host')", '01:40', '09:40'),
    'rejected': ("UnitNetworkHandler:sync_heist_time(33,1,'other')", '01:40', '09:40'),
    'descending': ('gpc:start_inverted_heist_timer(100);tick(107)', '01:33', '01:33'),
    'modify': ('mgr:modify_heist_time(7)', '01:40', '01:40'),
    'guard': ('mgr:feed_heist_time(3)', '01:40', '01:40'),
    'zero': ('mgr._hud_heist_timer:reset();mgr:feed_heist_time(0)', '00:00', '00:00'),
    'off': ('option(false);mgr:feed_heist_time(65)', '01:05', None),
    'on': ('option(true)', '01:05', '01:05'),
}
NOTICE_KEYS = 'gates titles follows done presses pending queue sounds voice'.split()


def timer(ref, modded):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.globals().ModPath = host.ROOT.as_posix() + '/'
    vm.globals().modded = modded
    for chunk in (host._STUBS, host._DIESEL, host.PRESENTATION_DIESEL, host._ENH_TIMER,
                  host._ENH_HM, host._GPC, SETUP):
        vm.execute(chunk)
    for symbol in CLOCK:
        path = PATHS[symbol.partition(':')[0]]
        vm.execute(ref.method(path, symbol), name='@lib/' + path)
    if modded:
        vm.execute('Hooks={}\n' + ref.hooks)
        vm.execute('kyohud.settings.enable_hud_foundation=true;kyohud.settings.enable_mission=true')
        vm.globals().RequiredScript = 'lib/managers/hudmanagerpd2'
        for path in (host.LAYOUT_PATH, host.NATIVE_VIS_PATH, host.RUNTIME_PATH, host.MISSION_PATH):
            vm.execute(host._read(path), name='@' + str(path))
        vm.globals().RequiredScript = 'lib/managers/gameplaycentralmanager'
        vm.execute(host._read(host.MISSION_PATH), name='@lua/hud/mission.lua')
    trace = {}
    for phase, (action, _, _) in STEPS.items():
        vm.execute(action, name='@heist/' + phase)
        values = vm.execute('return stock:text(),stock:alpha(),stock:visible(),visible_clock(),pnr,gpc._heist_timer.offset_time')
        trace['heist.' + phase] = dict(zip(('native', 'alpha', 'shown', 'owned', 'pnr', 'offset'), values, strict=True))
    return trace


def replay(ref, modded):
    trace = timer(ref, modded)
    chunks = notices.fixture.game_chunks(notices.METHODS, notices.FULL)
    frames, _, foreign = notices.replay(modded, notices.QUEUE, chunks, (1280, 720), 1, None)
    for key, frame in frames.items():
        sample = {field: frame[field] for field in NOTICE_KEYS}
        trace['notice.' + key] = dict(sample, foreign=len(foreign))
    return trace


def clock(e, frames, modded):
    for point, frame in frames.items():
        phase = point.split('.')[-1]
        _, native, owned = STEPS[phase]
        offset = 3661 if phase in ('load', 'feed') else 580 if phase in ('sync', 'pnr', 'rejected') else 0
        expected = dict(native=native, shown=True, owned=owned if modded else None, offset=offset,
                        alpha=0 if modded and owned else .37, pnr=None if phase in ('load', 'feed', 'sync') else 55)
        for key, value in expected.items():
            e.expect(point + '.' + key, frame[key], value)


def queue(e, frames, modded):
    sounds = 'gate,hint_press'
    count = 0
    for point, frame in frames.items():
        phase = point.split('.')[-1]
        if phase == 'pending':
            count = 2
        deferred = phase in ('handoff', 'handoff_again')
        if deferred:
            count -= 1
        if phase in ('second_start', 'third_start'):
            sounds += ',second' if phase == 'second_start' else ',done'
        expected = dict(gates=int(phase == 'both'), titles=int(phase in ('both', 'third')),
                        follows=int(phase == 'second'), done=int(phase == 'third'), presses=int(phase != 'closed'),
                        pending=int(deferred), queue=count, sounds=sounds, voice='gate_voice', foreign=0)
        for key, value in expected.items():
            e.expect(point + '.' + key, frame[key], value)


WITNESS = 'test_hud_parity_campaign.MissionReplay.test_stopped_time_pnr_and_end_frame_queue'
SIGNALS = (
    Signal('mission.clock', 'Horloge de mission', 'P1', Scenario('R13.4 · Mission', 'Client',
           'Chargement arrêté, temps synchronisé et compte à rebours.', 'Application:time et publications acceptées.',
           'Remise à zéro puis désactivation.', 'Restitution de l’alpha initial ; nouveau départ à la réactivation.',
           'Charger une heure arrêtée, avancer de 100 s, recevoir les deux canaux puis inverser le temps.'),
           CLOCK, 'GPC → HUDManager → HUDHeistTimer ; load/sync → mission', 'Texte cadré et alpha du natif',
           'Ne pas faire avancer le temps arrêté ; ignorer le PNR et suivre le prochain texte natif accepté.',
           tuple('heist.' + k for k in STEPS), clock, WITNESS),
    Signal('notice.queue', 'Annonce centrale et indication simultanée', 'P2', Scenario('R13.4 · Notifications',
           'Local', 'Trois messages dont un sans titre, avec indication persistante.', 'Coroutines et fin de trame.',
           'Fermeture de la file puis de l’indication.', 'Aucune substitution du presenter ni de l’indication.',
           'Intercaler un message sans titre entre deux annonces, arrêter ensuite l’indication.'),
           ('HUDPresenter:present', 'HUDPresenter:_present_done', 'HUDHint:show', 'HUDHint:stop'),
           'HUDPresenter et HUDHint natifs pendant le rendu de combat', 'Occurrences visibles et appels sonores',
           'Respecter l’ordre, chaque relais différé, le retrait et la voix sans dédoublement.',
           tuple('notice.' + k for k, _ in notices.QUEUE), queue, WITNESS, 'native'),
)
