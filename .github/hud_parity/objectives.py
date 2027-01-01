"""R13.4: reuse one native objective across ascending and descending publications."""
from lupa.luajit21 import LuaRuntime
import test_hud_objectives as host
from hud_presentation_fixture import PRESENTATION_DIESEL
from test_hud_objectives_visibility import NATIVE_HUD_OBJECTIVES_FIXTURE
from .model import Scenario, Signal


PATHS = {'ElementObjective': 'managers/mission/elementobjective.lua',
         'ObjectivesManager': 'managers/objectivesmanager.lua',
         'HUDManager': 'managers/hudmanagerpd2.lua', 'HUDObjectives': 'managers/hud/hudobjectives.lua'}
SOURCES = ('ElementObjective:on_executed', 'ObjectivesManager:activate_objective',
           'ObjectivesManager:activate_objective_countdown', 'ObjectivesManager:complete_objective',
           'ObjectivesManager:complete_objective_countdown', 'ObjectivesManager:update_objective',
           'ObjectivesManager:_remind_objetive', 'HUDManager:activate_objective', 'HUDManager:update_amount_objective',
           'HUDManager:complete_objective', 'HUDObjectives:activate_objective', 'HUDObjectives:open_right_done',
           'HUDObjectives:update_amount_objective', 'HUDObjectives:complete_objective')
LIMITS = ['Objectifs : même identifiant réutilisé avec des opérations valides de mission, sans présumer '
          'qu’une carte particulière les combine. Ouverture menée à son callback ; pas de rasterisation du clignotement.']
SETUP = '''
    print=function() end; inspect=tostring
    local function noop() end
    Telemetry={send_on_player_tutorial=noop,on_start_objective=noop,on_end_objective=noop}
    function ObjectivesManager:get_stinger_id() return 'objective' end
    ElementObjective={super={on_executed=noop}}
    function ElementObjective:value(key) return self._values[key] end
    local make=_make_panel
    function _make_panel(name)
        local p=make(name)
        function p:stop() self.fn=nil end
        function p:animate(fn) self.fn=fn end
        function p:set_h(h) self._h=h end
        return p
    end
    parent=_make_parent();_make_mgr(parent);hud=managers.hud;om=_make_om()
    om._completed_objectives={};om._completed_objectives_ordered={}
    om._objectives.collect={id='collect',text='Collect bags',sub_objectives={}}
    finishes=0;notices=0;reminders=0
    managers.statistics={objective_completed=function() finishes=finishes+1 end}
    function hud:present_mid_text(data) assert(data.text=='Collect bags');notices=notices+1 end
    function hud:remind_objective(id) assert(id=='collect');reminders=reminders+1 end
    local panel=parent:panel({name='objectives_panel',w=500,h=100})
    local function leaf(p,n,y)
        return p:text({name=n,text='',x=32,y=y or 0,w=185,h=24,font_size=16})
    end
    leaf(panel,'icon_objectivebox');leaf(panel,'objective_text');native=leaf(panel,'amount_text',24)
    local box=panel:panel({name='test_bg_box',w=240,h=60})
    for _,id in ipairs({'bg','left_top','left_bottom','right_top','right_bottom'}) do leaf(box,id) end
    native_obj=setmetatable({_bg_box=box,_hud_panel=parent},HUDObjectives)
    hud._hud_objectives=native_obj
    function publish(state,countdown,amount)
        ElementObjective._values={state=state,enabled=true,objective='collect',countdown=countdown,amount=amount}
        ElementObjective:on_executed()
        if state~='complete' then native_obj:open_right_done(true) end
    end
    function readable(p)
        if not p then return nil end
        local _,_,w,h=p:text_rect()
        if not (w>0 and w<=p:w()+.5 and h>0 and h<=p:h()+.5) then return nil end
        local node=p
        while alive(node) and node:visible() and node:alpha()>0 do
            if node==parent then return p:text() end
            local owner=node:parent()
            if not alive(owner) or owner:child(node._name)~=node then return nil end
            node=owner
        end
    end
    local clock=1
    function ticks(n)
        for i=1,n do
            clock=clock+.06;Application._time=clock
            if modded then kyohud.hud.runtime:update(hud,clock,.06) end
        end
    end
    function toggle(enabled)
        if not modded then return end
        kyohud.settings.enable_objectives=enabled;kyohud.hud.runtime:refresh_settings(hud)
    end
    function observe()
        local o=kyohud.hud and kyohud.hud.objectives
        local row=o and o._slot_prims[1]
        local item=om._objectives.collect
        return native:text(),readable(native)~=nil,row and readable(row.amount),item.countdown==true,
            item.current_amount,finishes,notices,reminders
    end
'''
# action, native amount, raw current_amount (reset on completion), statistics, central messages, reminders
STEPS = {
    'first': ("publish('activate',true,5);ticks(10)", '5/5', 0, 0, 1, 0),
    'down': ("publish('complete',true)", '4/5', 1, 0, 2, 1),
    'update': ("publish('update');ticks(10)", '1/5', 1, 0, 3, 1),
    'back': ("publish('complete',true);ticks(10)", '3/5', 2, 0, 4, 2),
    'done': ("for i=1,3 do publish('complete',true) end", '0/5', 0, 1, 6, 4),
    'ascending': ("ticks(24);publish('activate',false,5);ticks(1)", '0/5', 0, 1, 7, 4),
    'regular': ("publish('complete',false)", '1/5', 1, 1, 8, 5),
    'poll': ('ticks(10)', '1/5', 1, 1, 8, 5),
    'off': ('toggle(false)', '1/5', 1, 1, 8, 5),
    'return': ('toggle(true);ticks(10)', '1/5', 1, 1, 8, 5),
    'end': ("for i=1,4 do publish('complete',false) end", '5/5', 0, 2, 11, 8),
}


def boot(ref, modded):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.globals().ModPath = host.ROOT.as_posix() + '/'
    vm.globals().modded = modded
    for chunk in (host.STUBS, host.DIESEL, PRESENTATION_DIESEL, NATIVE_HUD_OBJECTIVES_FIXTURE, SETUP):
        vm.execute(chunk)
    for symbol in SOURCES:
        path = PATHS[symbol.partition(':')[0]]
        vm.execute(ref.method(path, symbol), name='@lib/' + path)
    if modded:
        vm.execute('Hooks={}\n' + ref.hooks)
        vm.execute('kyohud.settings.enable_hud_foundation=true;kyohud.settings.enable_objectives=true')
        for context in ('hud/hudobjectives', 'objectivesmanager', 'hudmanagerpd2'):
            vm.globals().RequiredScript = 'lib/managers/' + context
            if context == 'hudmanagerpd2':
                for path in (host.LAYOUT_PATH, host.NATIVE_VIS_PATH, host.RUNTIME_PATH):
                    vm.execute(path.read_text(encoding='utf-8-sig'), name='@' + str(path))
            vm.execute(host.OBJECTIVES_PATH.read_text(encoding='utf-8-sig'), name='@lua/hud/objectives.lua')
        vm.execute('kyohud.hud.runtime:mount(hud)')
    return vm


def replay(ref, modded):
    vm = boot(ref, modded)
    fields = ('native', 'native_visible', 'owned', 'sticky', 'raw', 'finishes', 'notices', 'reminders')
    trace = {}
    for key, (action, *_) in STEPS.items():
        vm.execute(action, name='@objective/' + key)
        trace['objective.' + key] = dict(zip(fields, vm.globals().observe(), strict=True))
    return trace


def check(e, frames, modded):
    for point, frame in frames.items():
        phase = point.split('.')[-1]
        _, value, raw, finishes, notices, reminders = STEPS[phase]
        native = not modded or phase == 'off'
        expected = dict(native=value, native_visible=native, owned=None if native else value, sticky=True,
                        raw=raw, finishes=finishes, notices=notices, reminders=reminders)
        for key, want in expected.items():
            e.expect(point + '.' + key, frame[key], want)


SIGNALS = (Signal('objective.direction', 'Progression ou quantité restante', 'P1',
           Scenario('R13.4 · Objectifs', 'Local', 'Un même objectif change de sens après actualisation et réactivation.',
                    'Événements puis première image et relecture périodique du registre.',
                    'Deux fins, dont une à zéro ; contrôle de la statistique.', 'Désactivation puis remontage.',
                    'Décompter une unité sur cinq, actualiser, terminer, puis reprendre le même identifiant en progression.'),
           SOURCES, 'ElementObjective → ObjectivesManager → HUDObjectives et ligne KyoHUD',
           'Texte de quantité, visibilité des parents et restitution native',
           'Respecter le sens de chaque publication même si le champ countdown reste vrai. Ni rappel ni statistique supplémentaire.',
           tuple('objective.' + k for k in STEPS), check,
           'test_hud_parity_campaign.ObjectiveReplay.test_writer_and_registry_are_independent'),)
