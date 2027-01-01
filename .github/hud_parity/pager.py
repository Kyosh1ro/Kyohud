"""R13.6: replay native pager decisions and forward the host's radio ID to a second VM."""
import json

from lupa.luajit21 import LuaRuntime

from test_classic_render import ROOT
from test_hud_r12_scored_routes import fight
from hud_parity.model import Scenario, Signal


PATHS = {'CopBrain': 'units/enemies/cop/copbrain.lua', 'CopSound': 'units/enemies/cop/copsound.lua',
         'IntimitateInteractionExt': 'units/interactions/interactionext.lua',
         'GroupAIStateBase': 'managers/group_ai_states/groupaistatebase.lua',
         'UnitNetworkHandler': 'network/handlers/unitnetworkhandler.lua'}
SOURCES = ('IntimitateInteractionExt:interact', 'CopBrain:on_alarm_pager_interaction', 'CopBrain:_get_radio_id',
           'GroupAIStateBase:get_nr_successful_alarm_pager_bluffs', 'GroupAIStateBase:on_successful_alarm_pager_bluff',
           'GroupAIStateBase:sync_alarm_pager_bluff', 'CopSound:corpse_play', 'UnitNetworkHandler:corpse_sound_play',
           'CopSound:play')

SETUP = '''
    if not kyohud then
        function ignore() end
        pm={};player={};session={};tweak_data={player={}}
        managers={player=pm,localization={},network={session=function()return session end}}
        Network={is_server=function()return server end,is_client=function()return not server end}
        UnitNetworkHandler={_gamestate_filter={any_ingame='ok'},_verify_gamestate=function(k)return k=='ok' end}
    end
    CopBrain={};CopSound={};IntimitateInteractionExt={}; GroupAIStateBase={_nr_successful_alarm_pager_bluffs=0}
    managers.groupai={state=function() return GroupAIStateBase end}
    local radio,missions,alarms,removed,sends=0,0,0,0,0
    local last
    local corpse,ext,brain,sound={},{},{},{}
    local group=GroupAIStateBase
    function group:whisper_mode() return true end
    function group:on_police_called(reason) assert(reason=='alarm_pager_bluff_failed');alarms=alarms+1 end
    managers.enemy={get_corpse_unit_data_from_key=function(_,id) assert(id==71);return {u_id=98} end,
        get_corpse_unit_data_from_id=function(_,id) if id==98 then return {unit=corpse} end end}
    managers.interaction={active_unit=ignore}
    managers.mission={call_global_event=function(_,name) assert(name=='player_answer_pager');missions=missions+1 end}
    tweak_data.character={security={radio_prefix='g_'}};tweak_data.achievement={}
    tweak_data.player.alarm_pager={bluff_success_chance=outcome=='first' and {1,1,0} or outcome=='last' and {1,0} or {0}}
    function player:base() return {is_local_player=true} end
    function pm:has_special_equipment() return false end
    function pm:has_category_upgrade() return false end
    function corpse:base() return {_tweak_table='security'} end
    function corpse:key() return 71 end
    function corpse:sound() return sound end
    function corpse:character_damage() return {dead=function() return true end} end
    function corpse:interaction() return ext end
    function corpse:brain() return brain end
    function corpse:damage() end
    local ids={g_dsp_radio_fooled_1=101,g_dsp_radio_fooled_4=104,g_dsp_radio_alarm_1=201}
    SoundDevice={string_to_id=function(_,name) return assert(ids[name],name) end}
    setmetatable(ext,{__index=IntimitateInteractionExt});setmetatable(sound,{__index=CopSound})
    setmetatable(brain,{__index=CopBrain});brain._alarm_pager_data={}
    ext._unit,brain._unit,sound._unit=corpse,corpse,corpse
    ext.tweak_data='corpse_alarm_pager';ext._tweak_data={}
    function ext:can_interact() return true end
    function ext:remove_interact() removed=removed+1 end
    function ext:set_active() end
    function IntimitateInteractionExt:sync_interacted() end
    function IntimitateInteractionExt:_at_interact_interupt() end
    function brain:end_alarm_pager() self._alarm_pager_data=nil end
    function brain:_chk_enable_bodybag_interaction() return true end
    sound.stop=ignore
    function sound:_play(event) radio=radio+1;last=ids[event] or event;return true end
    local function send(_,op,id,data,status)
        assert(id==98)
        if op=='corpse_sound_play' then cue=data
        else assert(op=='alarm_pager_interaction' and data=='corpse_alarm_pager' and status==3) end
        sends=sends+1
    end
    session.send_to_peers_synched=send;session.send_to_host=send
    function request() ext:interact(player) end
    function answer(id) UnitNetworkHandler:corpse_sound_play(id,cue,'') end
    function managers.localization:text(k) return catalog[k] or k end
    function report()
        return group._nr_successful_alarm_pager_bluffs,missions,alarms,removed,sends,radio,last
    end
'''

SURFACE = '''
    -- Unlike the combat host's constant seven-unit glyphs, follow the
    -- requested size (not the width allocated by the layout being tested).
    local P=getmetatable(native).__index
    function P:text_rect()
        local em=self.font_size or 14
        return 0,0,#self.label*em*.5,em
    end
    local function shown(p)
        local result=visible(p,true)
        assert(type(result)=='boolean','missing pager visibility measurement')
        return result
    end
    function surface()
        local cards,banners,amounts=0,0,0
        for _,p in ipairs(leaves('text')) do
            local _,_,w,h=p:text_rect()
            if w>0 and w<=p.width+.001 and h>0 and h<=p.height+.001 and p.y>=0
                    and p.y+p.height<=p.parent.height+.001 and shown(p) then
                if p.layer==102 and p.label=='Pager answered' then cards=cards+1 end
                if p.layer==107 and p.label=='PAGER ANSWERED' then banners=banners+1 end
                if p.layer==103 and p.label=='+5' then amounts=amounts+1 end
            end
        end
        return cards,banners,amounts,kh._heist_score_total,kh._kill_combo.count,kh._heist_kill_count,violations
    end
'''


def boot(ref, modded, server, outcome):
    vm = fight(server) if modded else LuaRuntime(unpack_returned_tuples=True)
    vm.globals().server = server
    vm.globals().catalog = vm.table_from(json.loads((ROOT / 'loc/english.json').read_bytes()))
    vm.globals().outcome = outcome
    vm.execute(SETUP)
    for name in SOURCES:
        path = PATHS[name.partition(':')[0]]
        vm.execute(ref.method(path, name), name='@lib/' + path)
    if modded:
        vm.execute(SURFACE)
        for entry in json.loads((ROOT / 'mod.txt').read_bytes())['hooks']:
            if entry['script_path'] == 'lua/ky_pager.lua':
                vm.globals().RequiredScript = entry['hook_id']
                vm.eval('dofile')((ROOT / entry['script_path']).as_posix())
    return vm


CUES = {'first': 101, 'last': 104, 'alarm': 201}
STEPS = {'request': 'request()', 'other': 'answer(99)', 'reply': 'answer(98)',
         'duplicate': 'answer(98)', 'expiry': ''}
LIMITS = ['Pager : deux décisions locales séparées. Seul l’identifiant radio réellement envoyé par le bras '
          'hôte est réinjecté côté client. Corps et préfixe de test, événements Wwise doublés, police à '
          'demi-cadratin. Ni transport du jeu, ni arbitrage de requêtes simultanées par le serveur.']


def sample(vm, modded, action, delay):
    vm.execute(action)
    result = dict(zip(('bluffs', 'missions', 'alarms', 'removed', 'sends', 'played', 'cue'),
                      vm.globals().report(), strict=True))
    if modded:
        vm.globals().step(delay)
        result.update(zip(('cards', 'banners', 'amounts', 'score', 'combo', 'kills', 'violations'),
                          vm.globals().surface(), strict=True))
    return result


def replay(ref, modded):
    frames = {}
    for case in CUES:
        server, client = (boot(ref, modded, host, case) for host in (True, False))
        tag = 'pager.' + case + '.'
        frames[tag + 'host'] = sample(server, modded, 'request()', .2)
        client.globals().cue = server.globals().cue
        for k, action in STEPS.items():
            frames[tag + k] = sample(client, modded, action, 12 if k == 'expiry' else .2)
    return frames


def check(e, frames, modded):
    for point, frame in frames.items():
        _, case, phase = point.split('.')
        host, success = phase == 'host', case != 'alarm'
        played = 1 if host or phase == 'reply' else 2 if phase in ('duplicate', 'expiry') else 0
        expected = dict(bluffs=int(success or not host), missions=int(host), alarms=int(host and not success),
                        removed=1, sends=2 if host else 1, played=played, cue=CUES[case] if played else None)
        if modded:
            earned = success and played > 0
            shown = int(earned and phase != 'expiry')
            # Card and running sum expire. Total and personal record remain.
            expected.update(cards=shown, banners=shown, amounts=2*shown + 2*int(earned),
                            score=5 if earned else 0, combo=0, kills=0, violations=0)
        for name, value in expected.items():
            e.expect(point + '.' + name, frame[name], value)


SIGNALS = (Signal('stealth.pager', 'Réponse au pager : autorité, radio et récompense', 'P2',
           Scenario('R13.6 · Furtivité', 'Hôte et client', 'Succès ordinaire, dernier succès ou alarme.',
                    'Demande puis réponse différée ; horloge de jeu.', 'Nouvelle réception, puis douze secondes.',
                    'Autre cadavre ou échec : aucun crédit ; radio conservée.',
                    'Répondre au pager en furtivité ; comparer la demande locale à la décision radio.'),
           SOURCES, 'Interaction → CopBrain → CopSound → RPC → récompense',
           'Carte et bandeau anglais ; montants signés ; appels radio et mission',
           'Ne jamais créditer le compteur optimiste. +5 une fois au succès, aucun kill ou combo.',
           tuple(f'pager.{case}.{phase}' for case in CUES for phase in ('host', *STEPS)), check,
           'test_hud_parity_campaign.PagerReplay.test_radio_qualifies_the_reply_not_the_request'),)
