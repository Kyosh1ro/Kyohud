"""R13.3: the stock witness ends at the RPC destinations, not a simulated native card."""
from unittest.mock import patch

from lupa.luajit21 import LuaRuntime
import test_hud_crew_dropin_h5 as dropin
from test_hud_r12_arrival import arrival
from .model import Scenario, Signal


PATHS = {'UnitNetworkHandler': 'network/handlers/unitnetworkhandler.lua'}
SOURCES = tuple('UnitNetworkHandler:set_' + kind for kind in ('health', 'armor', 'revives'))
LIMITS = ['Équipe : réception isolée de trois RPC réels, identité et attribution du panneau simulées. '
          'Le témoin sans mod mesure les publications et player_damaged, pas l’art natif ni le transport réseau.']
STOCK = '''
    host_unit={};other={};host={id=function() return 1 end};record={data={panel_id=2}}
    function alive(u) return u==host_unit or u==other end
    function host_unit:character_damage() end
    function other:character_damage() end
    function host_unit:unit_data() return {} end
    UnitNetworkHandler={_gamestate_filter={any_ingame={}},_verify_gamestate=function() return true end,
        _verify_sender=function(sender) if sender==host then return host end end}
    managers={hud={},criminals={},mission={}}
    function managers.criminals:character_data_by_peer_id(id) assert(id==1);return record.data end
    damage_events=0
    function managers.mission:call_global_event(k) assert(k=='player_damaged');damage_events=damage_events+1 end
    function frame() end
'''
OBSERVE = '''
    function Network:is_server() return server end
    function Network:is_client() return not server end
    local function exposed(p)
        while p do
            if not (p:visible() and p:alpha()>0) then return false end
            if p==panel_double then return true end
            p=p:parent()
        end
        return false
    end
    local function ink(p)
        if not exposed(p) then return nil end
        local _,_,w,h=p:text_rect()
        if w>0 and w<=p:w()+.01 and h>0 and h<=p:h()+.01 then return p:text() end
    end
    local function ratio(fill,bg)
        if not exposed(bg) or bg:w()<=0 or bg:h()<=0 then return nil end
        if fill:w()==0 then return 0 end
        if exposed(fill) and fill:h()>0 then return fill:w()/bg:w() end
    end
    function view()
        local c=C._cards[2]
        return ink(c._name_text),ratio(c._health_fill,c._hp_bg),ratio(c._armor_fill,c._ar_bg),
            ink(c._downs_text),ink(c._health_text)=='--'
    end
'''
RECEIVERS = '''
    local log={}
    function received() return table.concat(log,',') end
    for _,id in ipairs({'mugshot_armor','mugshot_health','teammate_armor','teammate_health','teammate_revives'}) do
        local key='set_'..id
        local previous=managers.hud[key]
        managers.hud[key]=function(self,i,data)
            local value=type(data)=='table' and data.current/data.total or data
            log[#log+1]=id..':'..tostring(i)..':'..tostring(value)
            if previous then return previous(self,i,data) end
        end
    end
    function replace()
        if session then
            host=getmetatable(host):new(1,'Replacement',8,0,other)
            session:_register_peer(host)
        else host={id=host.id} end
        record.unit=other;record.data.panel_id=2;frame(3.62)
    end
'''
PUBLISH = ('UnitNetworkHandler:set_health(host_unit,65,.4,host)',
           'UnitNetworkHandler:set_armor(host_unit,80,.3,host)',
           'UnitNetworkHandler:set_revives(host_unit,4,true,host)')
STEPS = {
    'early': 'record.data.panel_id=nil;frame(2.03)',
    'bound': 'record.data.panel_id=2;frame(2.55)',
    'zero': 'UnitNetworkHandler:set_health(host_unit,0,.4,host)',
    'short': 'frame(2.57)', 'shown': 'frame(2.62)', 'gone': 'record.data.panel_id=nil;frame(3.08)',
    'new': 'replace()', 'armor': 'UnitNetworkHandler:set_armor(other,45,.3,host);frame(3.68)',
    'late': 'UnitNetworkHandler:set_health(host_unit,90,.5,host);UnitNetworkHandler:set_revives(host_unit,3,true,host);frame(3.74)',
    'left': 'record.data.panel_id=nil;frame(4.21)',
}


def replay(ref, modded):
    relay = '\n'.join(ref.method(PATHS['UnitNetworkHandler'], symbol) for symbol in SOURCES)
    trace = {}
    for role in ('host', 'client'):
        if modded:
            with patch.object(dropin, 'NATIVE_RPC', relay):
                vm = arrival()
            vm.globals().server = role == 'host'
            vm.execute(OBSERVE)
        else:
            vm = LuaRuntime(unpack_returned_tuples=True)
            vm.execute(STOCK + relay)
        vm.execute(RECEIVERS)
        for phase, action in STEPS.items():
            vm.execute(action)
            if phase == 'early':
                for command in PUBLISH if role == 'host' else reversed(PUBLISH):
                    vm.execute(command)
            frame = dict(messages=vm.globals().received(), events=vm.globals().damage_events)
            if modded:
                keys = ('name', 'health', 'armor', 'downs', 'unknown')
                frame.update(zip(keys, vm.globals().view(), strict=True))
            trace['peer.' + role + '.' + phase] = frame
    return trace


def check(e, frames, modded):
    first = ['mugshot_health:nil:0.65', 'mugshot_armor:nil:0.8']
    if next(iter(frames)).startswith('peer.client.'):
        first.reverse()
    count = 1
    for point, f in frames.items():
        phase = point.split('.')[-1]
        if phase == 'zero':
            first.append('teammate_health:2:0')
            count += 1
        if phase == 'armor':
            first.append('teammate_armor:2:0.45')
        if phase == 'late':
            first.extend(['teammate_health:2:0.9', 'teammate_revives:2:3'])
            count += 1
        e.expect(point + '.messages', f['messages'], ','.join(first))
        e.expect(point + '.events', f['events'], count)
        if modded:
            if phase in ('early', 'gone', 'left'):
                expected = (None, None, None, None, False)
            elif phase in ('new', 'armor', 'late'):
                expected = ('Replacement', 0, 0 if phase == 'new' else .45, '--', True)
            else:
                expected = ('Existing host', .65 if phase == 'bound' else 0, .8, '3', False)
            for key, value in zip(('name', 'health', 'armor', 'downs', 'unknown'), expected, strict=True):
                e.expect(point + '.' + key, f[key], value)


def signal(role):
    case = Scenario('R13.3 · Équipe', 'Récepteur hôte' if role == 'host' else 'Récepteur client',
                    'Trois publications avant la liaison du slot 2 au pair 1, ordre inversé côté client.',
                    'RPC, trame intermédiaire à +20 ms, présentation puis rapprochement du registre.',
                    'Départ sans nouvelle donnée, même numéro réattribué puis paquet de l’ancienne unité.',
                    'Sans propriétaire confirmé, aucune carte ; canal inconnu distinct de zéro.',
                    'Faire arriver un pair, publier une santé nulle, remplacer le pair et ne publier que son armure.')
    key = 'peer.' + role
    return Signal(key, 'Attribution des jauges et relèves à la liaison tardive', 'P1', case, SOURCES,
                  'dropin_health → actors → crew_card', 'Nom, étendue des deux jauges, -- et relèves',
                  '65 %, 80 % et 3 relèves ; zéro réel puis nouvel occupant à 45 % d’armure sans PV connus. '
                  'Ne pas bloquer les effets du gestionnaire réseau.', tuple(key + '.' + k for k in STEPS), check,
                  'test_hud_parity_campaign.CrewReplay.test_unbound_order_zero_and_reused_peer_are_not_interchangeable')


SIGNALS = signal('host'), signal('client')
