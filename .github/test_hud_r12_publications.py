"""R12: unknown queues, missing risk data and actual host-to-client wave snapshots."""
import os
from pathlib import Path
import unittest

from test_hud_assault_r28 import scene, stock_dispatch, STOCK_SURFACE
from test_hud_assault_split_presentation import make_banner
from test_hud_notifications import fixture, challenges, install
from test_hud_r12_abilities import nested
from test_hud_r12_side_effects import methods


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
class Announcements(unittest.TestCase):
    def test_foreign_queue_keeps_native_identity_fifo_and_close(self):
        chunks = fixture.game_chunks(challenges.METHODS, challenges.FULL)
        for active in (False, True):
            with self.subTest(active=active):
                vm = challenges.boot(active, chunks, (1920, 1080), 1)
                if active:
                    for path, src in chunks:
                        if path == 'lib/managers/hud/hudchallengenotification':
                            vm.execute(src, name='@' + path)
                    install(vm)
                vm.execute(r'''
                    local q,cls={},HudChallengeNotification
                    cls.queue('First','PRIVATE A','archive_icon',{},q)
                    cls.queue('Next','PRIVATE B','archive_icon',{},q)
                    local function check(index,body,other)
                        assert(a.obj._queue==q and #q==3-index and #cls.default_queue==0)
                        assert(a.opened==index and a.closed==index-1)
                        assert(a.obj._panel:name()~='kyohud_challenge' and notice_gui.visible(a.body()))
                        assert(a.body():text()==body and a.count(body)==1 and a.count(other)==0)
                    end
                    a.steps(4);check(1,'PRIVATE A','PRIVATE B')
                    local first=a.obj
                    a.steps(18);check(2,'PRIVATE B','PRIVATE A');assert(a.obj~=first)
                    a.steps(24);assert(#q==0 and a.closed==2 and not a.live)
                ''')
                if active:
                    vm.execute(r'''
                        hud:custom_ingame_popup_text('Signal','Standard','archive_icon');a.steps(4)
                        assert(a.obj._panel:name()=='kyohud_challenge' and a.count('STANDARD')==1)
                        a.steps(24);assert(a.closed==3 and not a.live and #HudChallengeNotification.default_queue==0)
                    ''')

    def test_zero_risk_unknown_level_and_recovery_on_the_same_ticker(self):
        for language,hard,neutral in [('french','DIFFICILE','ASSAUT'),('english','HARD','ASSAULT')]:
            with self.subTest(language=language):
                vm = make_banner(language=language)
                vm.globals().hard, vm.globals().neutral = hard, neutral
                vm.execute('JobManager=managers.job; TweakData=tweak_data; HUDAssaultCorner=managers.hud._hud_assault_corner')
                vm.execute('local self=tweak_data\n' + nested('tweak_data/tweakdata.lua', 'self.difficulties = {',
                                                           'self.difficulty_level_locks =')
                           + nested('tweak_data/tweakdata.lua','self.difficulty_name_ids = {}','self.permissions = {'))
                vm.execute(methods('managers/hud/hudassaultcorner.lua','HUDAssaultCorner:_get_assault_strings'))
                vm.execute(nested('../core/lib/utils/coretable.lua', 'function table.index_of(', 'function table.get_key('))
                vm.execute(methods('tweak_data/tweakdata.lua', 'TweakData:difficulty_to_index'))
                vm.execute(methods('managers/jobmanager.lua', 'JobManager:current_difficulty_stars'))
                vm.execute(r'''
                    local job=managers.job;local stars=job.current_difficulty_stars
                    function Idstring(k) return k end
                    HUDAssaultCorner._assault_mode='normal'
                    _strings.menu_difficulty_normal='Normal'
                    local state=managers.groupai:state();state._task_data.assault.phase='build'
                    state._assault_mode=true;managers.hud._hud_assault_corner._assault=true
                    managers.hud:sync_start_assault(1)
                    local label,t=A._ticker_a,1
                    local function view(id,n,risk,expected)
                        Global.game_settings.difficulty=id
                        if n then
                            assert(job:current_difficulty_stars()==n)
                            local ids=HUDAssaultCorner:_get_assault_strings()
                            assert((ids[3]=='risk')==(n>0))
                        end
                        assert(A:_resolve_difficulty_text()==risk,A:_resolve_difficulty_text())
                        -- Without another assault event the job data is sampled every 0.5 game seconds.
                        local last=label:text()
                        t=t+.01;A:update(managers.hud,t,.01)
                        assert(label:text()==last or label:text()==expected)
                        t=t+.50;A:update(managers.hud,t,.50)
                        assert(label:text()==expected and A._ticker_b:text()==expected)
                        t=t+.16;A:update(managers.hud,t,.16)
                        assert(A:_verify_render() and A._native_acquired and label==A._ticker_a)
                        assert(label:text()==expected,label:text()..' vs '..expected)
                        assert(label:w()>0 and label:h()>0)
                        local p=label
                        while p do assert(p:visible() and p:alpha()>0);p=p:parent() end
                    end
                    view('hard',1,'S',hard)
                    view('normal',0,'','NORMAL')
                    view('missing_level',0,'',neutral)
                    managers.crime_spree={is_active=function()return true end,server_spree_level=function()end}
                    view('hard',1,'S',hard)
                    managers.crime_spree=nil
                    job.current_difficulty_stars=nil;view('missing_level',nil,'--',neutral)
                    job.current_difficulty_stars=stars;view('hard',1,'S',hard)
                ''')

    def test_host_snapshot_does_not_restart_the_wave_or_send_a_phase_to_the_joiner(self):
        setup = stock_dispatch(Path(os.environ['BLT28']), Path(os.environ['KYOHUD_PD2_LUA']))
        setup += '\n' + methods('managers/hudmanager.lua','HUDManager:save','HUDManager:start_assault',
                                 'HUDManager:end_assault')
        setup += '\n' + methods('managers/hud/hudassaultcorner.lua','HUDAssaultCorner:get_assault_mode')
        setup += '\nGroupAIStateBase=GroupAIState\n' + methods(
            'managers/group_ai_states/groupaistatebase.lua','GroupAIStateBase:get_assault_number',
            'GroupAIStateBase:save','GroupAIStateBase:load','GroupAIStateBase:sync_assault_mode',
            'GroupAIStateBase:_calculate_difficulty_ratio','GroupAIStateBase:set_ambience_flag')
        for mode,limit in [('safehouse',3),('skirmish',9)]:
            with self.subTest(mode=mode):
                host = scene(mode, True, limit, before_load=setup)
                # The host publishes the joining client's snapshot, not a second start.
                packet = host.execute(STOCK_SURFACE + r'''
                    local messages,starts={},0
                    local net={is_host=function()return true end,send_to_peers_synched=function(_,key,n)
                        messages[#messages+1]={key,n} end}
                    function managers.network:session()return net end
                    function managers.music:post_event(event)if event=='assault' then starts=starts+1 end end
                    H._hud={waypoints={}};HUDManager.ASSAULTS_MAX=1024
                    G._teams={law1={}};G._hostage_headcount=0;C._assault_mode='normal'
                    RT:mount(H);G._assault_number=2;G._assault_mode=true
                    G._task_data.assault={active=true,phase='sustain'}
                    H:start_assault(2);tick(.51);covered(2)
                    local text=A._wave_text;local before=text:text();local data={}
                    H:save(data);G:save(data);tick(.01);covered(2);tick(.51);covered(2)
                    assert(text==A._wave_text and text:text()==before and A._state.phase=='sustain')
                    assert(starts==1 and #messages==1 and messages[1][1]=='sync_start_assault' and messages[1][2]==2)
                    assert(not data.group_ai._task_data and not data.HUDManager.phase)
                    assert(data.HUDManager.assault_number==2 and data.group_ai.assault_number==2)
                    G._task_data.assault.active=false;G._assault_mode=false;H:end_assault(0);tick(.1);covered(2)
                    assert(#messages==2 and not A._state.active and A._title_run_base=='SURVÉCU')
                    RT:destroy(H);released()
                    return data.HUDManager.in_assault,data.HUDManager.assault_mode,data.HUDManager.assault_number,
                           data.group_ai._assault_mode,data.group_ai.assault_number
                ''')
                self.assertEqual(packet, (True, 'normal', 2, True, 2))
                for hud_first in (True, False):
                    guest = scene(mode, False, limit, before_load=setup)
                    guest.globals().hud_first = hud_first
                    # Pass only the five observed scalars; never transfer a Lua object between VMs.
                    guest.globals().packet = guest.table_from(packet)
                    guest.execute(STOCK_SURFACE + r'''
                        local saved={HUDManager={waypoints={},in_assault=packet[1],assault_mode=packet[2],
                            assault_number=packet[3]},group_ai={_assault_mode=packet[4],assault_number=packet[5]}}
                        saved.group_ai.teams={law1={}}
                        local starts=0;function managers.music:post_event(k) if k=='assault' then starts=starts+1 end end
                        local wave_flags=0;SoundDevice={set_state=function(_,k,v)
                            if k=='wave_flag' then assert(v=='assault');wave_flags=wave_flags+1 end end}
                        G._groupai_tweak_data={difficulty_curve_points={.5}};G._difficulty_value=0
                        for _,method in ipairs({'set_fake_assault_mode','set_whisper_mode','set_bain_state',
                                                'set_point_of_no_return_timer'}) do
                            G[method]=function(_,value)assert(value==nil) end
                        end
                        function G:_call_listeners(k)assert(k=='team_def') end
                        G._task_data.assault.phase='fade'
                        RT:mount(H)
                        if hud_first then H:load(saved);G:load(saved) else G:load(saved);H:load(saved) end
                        for _,dt in ipairs({.06,.01,.51}) do
                            tick(dt);covered(2);assert(A:_verify_render() and A._state.active and not A._state.phase)
                            assert(wave_flags==1 and A._title_run_base=='POLICE ASSAULT IN PROGRESS')
                            assert(A._ticker_a:text()=='SSS' and A._ticker_a:visible() and A._ticker_a:alpha()>0)
                            assert(A._wave_text:text()==C:get_completed_waves_string() and starts==1)
                        end
                        G._assault_mode=false;H:sync_end_assault(0);tick(.1);covered(2)
                        assert(not A._state.active and A._title_run_base=='SURVÉCU')
                        RT:destroy(H);released()
                    ''')
