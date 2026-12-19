"""One card timer per ally; the separate world label always stays native."""
import unittest
from test_hud_crew_header_buff_lag import ACTORS_PATH, NATIVE_PROGRESS
from test_hud_crew_online_native import online_runtime
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel


SLOT = r'''
function HUDTeammate:teammate_progress(enabled, id, duration, success)
    local p = self._player_panel:child('interact_panel')
    self._player_panel:child('radial_health_panel'):set_alpha(enabled and .2 or 1)
    p:stop(); p:set_visible(enabled)
    if enabled then p:animate(nil, self._interact, duration)
    elseif success then flashes=flashes+1 end
end
'''
RELAY = r'''
function HUDManager:teammate_progress(peer, kind, enabled, id, duration, success)
    world.interact:set_visible(enabled)
    world.panel:child('action'):set_visible(enabled)
    if enabled then world.panel:animate(nil, world.interact, duration) end
    local data = managers.criminals:character_data_by_peer_id(peer)
    if data then self._teammate_panels[data.panel_id]:teammate_progress(enabled,id,duration,success) end
end
'''
SETUP = r'''
    mgr=managers.hud; card=C._cards[2]; slot=mgr._teammate_panels[2]
    slot._main_player=false; slot._id=2
    setmetatable(slot,{__index=HUDTeammate})
    slot._player_panel=slot._panel:child('player')
    radial=slot._player_panel:panel({name='radial_health_panel'})
    native=slot._player_panel:panel({name='interact_panel',visible=false})
    native:set_visible(false); radial:set_alpha(1)
    slot._interact={_panel=native, _circle=native:bitmap({}), _bg_circle=native:bitmap({})}
    world={interact={}, panel=panel_double:panel({name='name_label'})}
    world.panel:text({name='action'})
    function world.panel:stop() end
    function world.interact:set_visible(v) self.shown=v end
    function world.panel:animate(fn, obj, t) assert(obj==world.interact); world.calls=world.calls+1 end
    function HUDManager:_name_label_by_peer_id(id) if id==2 then return world end end
    world.calls, starts, flashes = 0,0,0
    function native:stop() end
    function native:animate(fn, obj, t)
        assert(obj==slot._interact); starts=starts+1; last_duration=t
    end
    _now=1
    TimerManager={game=function() return {time=function() return _now end} end}
    function frame(t) local dt=t-_now; _now=t; R:update(mgr,t,dt) end
    function progress(on,success,dt)
        mgr:teammate_progress(2,1,on,'lockpick',dt or (on and 10 or 0),success or false)
    end
'''


ARRIVAL = r'''
    local pre=Hooks.PreHook
    function Hooks:PreHook(cls,key,id,fn)
        pre(self,cls,key,id,fn)
        local original=cls[key]
        cls[key]=function(self,...) fn(self,...);return original(self,...) end
    end
    function HUDManager:add_teammate_panel(character, name, ai, id)
        local entry=self._teammate_panels[3]
        entry._peer_id,entry._ai=id,ai
        self:set_teammate_callsign(3,id)
    end
    function HUDManager:set_teammate_callsign(i,id) end
    function HUDManager:remove_teammate_panel(i)
        local e=self._teammate_panels[i]; e._peer_id,e._ai=nil,nil
    end
    function managers.criminals:character_unit_by_peer_id(id)
        for _,r in ipairs(self:characters()) do if r.taken and r.peer_id==id then return r.unit end end
    end
    function incoming(on, success)
        mgr:teammate_progress(3,1,on,'lockpick',on and 10 or 0,success or false)
    end
    function arrive()
        local rec=managers.criminals:characters()[4]
        local session=managers.network:session()
        mgr:remove_teammate_panel(3)
        local unit={}; session:_register_peer(getmetatable(session:peer(2)):new(3,'Guest',20,0,unit))
        rec.peer_id,rec.data.ai,rec.data.panel_id,rec.unit=3,false,nil,unit
        guest=mgr._teammate_panels[3]
        guest._id,guest._main_player=3,false
        guest._panel=panel_double:panel({name='3'})
        guest._player_panel=guest._panel:panel({name='player'})
        guest._player_panel:panel({name='radial_health_panel'})
        other=guest._player_panel:panel({name='interact_panel'})
        other:set_visible(false); other_starts=0
        function other:stop() end
        function other:animate(fn, obj, dt) other_starts=other_starts+1; remaining=dt end
        guest._interact={_panel=other,_circle=other:bitmap({}),_bg_circle=other:bitmap({})}
        setmetatable(guest,getmetatable(slot))
        mgr:add_teammate_panel(rec.name,'Guest',false,3)
        rec.data.panel_id=3
        assert(A._crew_human_add_manager==mgr and A._mgr_txn_depth[mgr]==0)
    end
'''


def progress_runtime(extra=''):
    vm = online_runtime()
    vm.execute(NATIVE_PROGRESS + '''
        HUDTeammate={}
        function Hooks:GetFunction(c,k) return c[k] end
        function Hooks:OverrideFunction(c,k,f) c[k]=f end
    ''')
    vm.execute(SLOT, name='@lib/managers/hud/hudteammate.lua')
    vm.execute(RELAY, name='@lib/managers/hudmanagerpd2.lua')
    vm.execute(SETUP + extra)
    vm.globals().RequiredScript = 'lib/managers/hudmanagerpd2'
    vm.execute(ACTORS_PATH.read_text(encoding='utf-8-sig'))
    crew = (ACTORS_PATH.parent / 'crew.lua').read_text(encoding='utf-8-sig')
    vm.execute(crew)
    vm.execute(crew)
    vm.execute('C:refresh_settings(mgr); frame(1.1); assert(C:_verify_render() and card.root:visible())')
    return vm


class CrewProgressTests(unittest.TestCase):
    def test_live_card_geometry_is_batched_not_cached(self):
        progress_runtime().execute('''
            local scalar, shapes, writes = 0, 0, 0
            local fill = card._interaction_fill
            for _,p in ipairs({card.root, card._backdrop, card._name_text, card._health_fill,
                               card._deployable_icon, card._down_left, fill}) do
                local x,y,w,h,write = p.x,p.y,p.w,p.h,p.set_shape
                function p:shape()
                    shapes=shapes+1
                    return x(self), y(self), w(self), h(self)
                end
                for _,key in ipairs({'x','y','w','h'}) do
                    local get = p[key]
                    p[key]=function(self) scalar=scalar+1; return get(self) end
                end
                function p:set_shape(...) writes=writes+1; return write(self,...) end
            end
            progress(true); frame(1.2)
            assert(starts==0 and fill:visible() and card:verify())
            scalar,shapes,writes=0,0,0
            assert(card:verify())
            assert(shapes==7 and scalar==0, 'verify reads: '..shapes..' tuples, '..scalar..' scalars')
            scalar,shapes,writes=0,0,0
            frame(1.3)
            assert(C._update_ran_now and C._render_verified and starts==0)
            assert(shapes>=14 and scalar<20 and writes==1, 'paint and proof must read live bounds separately')
            local geometry=fill.shape
            for _,bad in ipairs({function() error('lost bounds') end,
                                 function() return 0,0,1 end, function() return 0,0,0/0,1 end}) do
                fill.shape=bad
                assert(not card:verify(), 'invalid tuple must not fall through to scalar getters')
                fill.shape=geometry; assert(card:verify())
            end
            fill:set_shape(0,0,1,1); assert(not card:verify())
            frame(1.4); assert(card:verify() and fill:w()>1 and starts==0)
            frame(1.41); assert(not C._update_ran_now and starts==0)
            progress(false); frame(1.42); assert(not fill:visible() and card:verify())
        ''')

    def test_arrival_before_first_card_keeps_both_timers_and_poll_cadence(self):
        vm = progress_runtime(ARRIVAL)
        vm.execute('''
            progress(true); frame(1.2)
            local polls, refresh, since = 0, A.refresh_crew, C._last_poll_time
            function A:refresh_crew(...) polls=polls+1; return refresh(self,...) end
            arrive(); frame(1.21); assert(not C._update_ran_now)
            incoming(true)
            assert(other_starts==0 and polls==0, 'stock start or roster scan inside writer')
            frame(1.22)
            local newcomer=C._cards[3]
            assert(C._render_verified and newcomer._interaction_text:visible() and newcomer._interaction_fill:visible())
            assert(polls==1 and C._last_poll_time==since and not A._crew_human_add_manager)
            frame(1.23); assert(not C._update_ran_now)
            frame(1.72); assert(polls==2 and C:_verify_render())
            assert(math.abs(newcomer._interaction_fill:w()/newcomer._hp_bg:w()-.051)<.001)
            assert(math.abs(card._interaction_fill:w()/card._hp_bg:w()-.062)<.001)
            assert(starts==0 and other_starts==0 and world.calls==2 and _parent_writes==0)
            incoming(false,true); frame(1.73)
            assert(card._interaction_text:visible() and not newcomer._interaction_text:visible())
            progress(false,true); frame(1.74)
            assert(flashes==0 and not C._progress_routes and not native:visible() and not other:visible())
        ''')

    def test_arrival_cancellation_or_failed_presentation_never_restarts_world(self):
        progress_runtime(ARRIVAL).execute('''
            arrive(); incoming(true); incoming(false,true); frame(1.11)
            assert(not C._progress_routes and other_starts==0 and flashes==0 and world.calls==1)
            assert(not C._cards[3]._interaction_text:visible())
        ''')
        progress_runtime(ARRIVAL).execute('''
            arrive(); incoming(true); assert(other_starts==0)
            local c=C._cards[3]; local verify=c.verify
            c.verify=function() return false end; frame(1.12)
            assert(other_starts==1 and math.abs(remaining-9.98)<.001 and other:visible())
            c.verify=verify; frame(1.13); frame(1.72)
            assert(C:_verify_render() and not c._interaction_text:visible())
            assert(world.calls==1 and other_starts==1 and not C._progress_routes)
        ''')

    def test_arrival_requires_matching_live_sources_before_start_and_after_reuse(self):
        for loss in ('A._crew_human_add_manager=nil', 'guest._custom_player_panel=guest._panel',
                     'managers.criminals:characters()[4].unit={}', 'A._mgr_txn_depth[mgr]=1',
                     'managers.criminals.character_unit_by_peer_id=function() error("invalid") end'):
            with self.subTest(loss=loss):
                progress_runtime(ARRIVAL).execute('arrive(); '+loss+'''
                    incoming(true); assert(other_starts==1 and other:visible() and not C._progress_routes)
                ''')
        for loss in ('managers.criminals:characters()[4].unit={}', 'guest._panel=panel_double',
                     'managers.criminals=setmetatable({},{__index=managers.criminals})',
                     'local next_session=setmetatable({},{__index=session}); '
                     'function managers.network:session() return next_session end',
                     "session:_register_peer(getmetatable(peer):new(3,'Reuse',20,0,peer:unit()))"):
            with self.subTest(loss=loss):
                progress_runtime(ARRIVAL).execute('''
                    local session=managers.network:session()
                    arrive(); incoming(true); assert(other_starts==0)
                    local peer=session:peer(3)
                '''+loss+'''
                    frame(1.12); frame(1.3)
                    assert(not C._progress_routes and not C._cards[3]._interaction_text:visible())
                    assert(other_starts==0 and world.calls==1)
                ''')

    def test_two_concurrent_progress_bars_end_independently(self):
        vm = progress_runtime('''
            local session=managers.network:session()
            session:_register_peer(getmetatable(session:peer(2)):new(3,'Guest',20,0,nil))
            local rec=managers.criminals:characters()[3]
            rec.peer_id,rec.data.ai,rec.data.panel_id,rec.unit=3,false,1,{}
            local guest=mgr._teammate_panels[1]
            guest._id,guest._main_player,guest._peer_id,guest._ai=1,false,3,false
            guest._panel=panel_double:panel({name='1'})
            guest._player_panel=guest._panel:panel({name='player'})
            guest._player_panel:panel({name='radial_health_panel'})
            other=guest._player_panel:panel({name='interact_panel'})
            other:set_visible(false)
            function other:stop() end
            function other:animate() starts=starts+1 end
            guest._interact={_panel=other,_circle=other:bitmap({}),_bg_circle=other:bitmap({})}
            setmetatable(guest,getmetatable(slot))
        ''')
        vm.execute('''
            frame(1.7); progress(true); mgr:teammate_progress(3,1,true,'lockpick',20,false)
            frame(3.1)
            local guest=C._cards[1]
            assert(math.abs(guest._interaction_fill:w()/guest._hp_bg:w()-.07)<.001)
            assert(math.abs(card._interaction_fill:w()/card._hp_bg:w()-.14)<.001)
            progress(false,true); frame(3.11)
            assert(guest._interaction_fill:visible() and not card._interaction_fill:visible())
            mgr:teammate_progress(3,1,false,'lockpick',0,false); frame(3.12)
            assert(not guest._interaction_fill:visible() and not C._progress_routes)
            assert(starts==0 and flashes==0 and not native:visible() and not other:visible())
        ''')

    def test_native_world_and_owned_card_only_even_at_completion(self):
        progress_runtime().execute('''
            progress(true); frame(1.11); frame(7.0)
            assert(world.calls==1 and world.interact.shown and world.panel:child('action'):visible())
            assert(card._interaction_text:visible() and card._interaction_fill:visible() and C:_verify_render())
            assert(math.abs(card._interaction_fill:w()/card._hp_bg:w()-.59)<.001)
            assert(starts==0 and not native:visible(), 'vanilla circle started over the card')
            assert(radial:alpha()==1 and _parent_writes==0)
            progress(false,true); frame(7.01)
            assert(not world.interact.shown and not card._interaction_text:visible())
            assert(flashes==0 and starts==0 and not native:visible())
            progress(true); frame(7.09); progress(false); frame(7.15)
            assert(not native:visible() and not card._interaction_fill:visible())
        ''')

    def test_deployable_finishes_with_empty_tweak_id_without_card_flash(self):
        progress_runtime().execute('''
            mgr:teammate_progress(2,2,true,'ammo_bag',4,false); frame(1.3)
            assert(starts==0 and card._interaction_fill:visible())
            mgr:teammate_progress(2,2,false,'',0,true); frame(1.31)
            assert(not world.interact.shown and world.calls==1)
            assert(flashes==0 and not card._interaction_text:visible(), 'deployable flash on card')
        ''')

    def test_native_fallback_once_on_render_loss_or_disable(self):
        for failure in ("card.verify=function() return false end; frame(3.1)",
                        "kyohud.settings.enable_crew=false; R:refresh_settings(mgr)"):
            with self.subTest(failure=failure):
                progress_runtime().execute('''
                    progress(true); frame(2.1); frame(2.11)
                    assert(starts==0 and card._interaction_fill:visible())
                    local verify=card.verify
                ''' + failure + '''
                    assert(starts==1 and native:visible() and last_duration>0 and last_duration<10)
                    card.verify=verify; kyohud.settings.enable_crew=true; R:refresh_settings(mgr); frame(3.5)
                    local remounted=assert(C._cards[2]); assert(remounted.root:visible() and C:_verify_render())
                    assert(starts==1 and world.calls==1 and native:visible() and not remounted._interaction_text:visible())
                    progress(false); frame(3.6); assert(not native:visible())
                ''')

    def test_unqualified_and_foreign_slots_keep_their_own_writer(self):
        for extra in ('slot._custom_player_panel=slot._panel',
                      'local original=HUDTeammate.teammate_progress; function HUDTeammate:teammate_progress(...) return original(self,...) end',
                      'slot._main_player=true'):
            with self.subTest(extra=extra):
                progress_runtime(extra).execute('''
                    progress(true); frame(1.2)
                    assert(starts==1 and native:visible() and world.calls==1)
                    assert(not card._interaction_text:visible(), 'second competing timer')
                    progress(false); frame(1.3); assert(not native:visible())
                ''')

    def test_no_replay_into_reused_peer_or_retired_hud(self):
        for retire in ("slot._peer_id=3; frame(2.1)", "R:destroy(mgr)",
                       "managers.criminals:characters()[2].unit=nil; frame(2.1)"):
            progress_runtime().execute('''
                progress(true); frame(1.2); assert(card._interaction_fill:visible())
            ''' + retire + '''
                assert(starts==0 and not native:visible() and not C._progress_routes)
            ''')

    def test_loss_on_throttled_frame_relinquishes_just_the_card_timer(self):
        for loss in ("card._rank_text:set_text('99%')", "card._interaction_text:set_text('')", "card._interaction_fill:set_visible(false)",
                     "card._interaction_text.text=function() error('unreadable') end"):
            with self.subTest(loss=loss):
                progress_runtime().execute('''
                    progress(true); frame(1.3); assert(starts==0)
                    local read=card._interaction_text.text
                ''' + loss + '''
                    frame(1.31); assert(not C._update_ran_now)
                    assert(starts==1 and native:visible() and math.abs(last_duration-9.79)<.001)
                    assert(not card._interaction_fill:visible() and not card._interaction_text:visible())
                    assert(card._name_text:visible() and world.calls==1)
                    card._interaction_text.text=read; frame(1.32); frame(2)
                    assert(C:_verify_render() and starts==1 and not card._interaction_text:visible())
                ''')

    def test_arrival_proof_is_specific_to_the_announced_peer(self):
        progress_runtime(ARRIVAL).execute('''
            arrive()
            local session=managers.network:session()
            local peer=session:peer(3)
            session:_register_peer(getmetatable(peer):new(3,'Reused',20,0,peer:unit()))
            incoming(true)
            assert(other_starts==1 and other:visible() and not C._progress_routes)
        ''')

    def test_probe_separates_early_start_from_stock_and_throttled_handoff(self):
        vm = progress_runtime(ARRIVAL)
        vm.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        _rearm_with_sentinel(vm)
        vm.execute('''
            frame(2); frame(7); arrive(); incoming(true); frame(7.1)
            assert(other_starts==0 and C._cards[3]._interaction_fill:visible())
            C._cards[3]._interaction_fill:set_visible(false); frame(7.11)
            assert(other_starts==1 and not C._update_ran_now)
            incoming(false); guest._custom_player_panel=guest._panel; incoming(true)
            assert(other_starts==2); frame(27.1)
        ''')
        report = vm.eval("table.concat(log_texts,'\\n')")
        for phase in ('arrival', 'native', 'handoff'):
            self.assertIn('; crew_progress_' + phase + ' 1 ', report)

    def test_probe_includes_active_and_throttled_checks_only(self):
        vm = progress_runtime()
        vm.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        vm.execute('progress(true); frame(1.25); progress(false); frame(1.4); assert(clock_reads==0)')
        _rearm_with_sentinel(vm)
        vm.execute('frame(2); frame(7); progress(true); frame(7.1); frame(7.11); progress(false); frame(7.2); frame(27.1)')
        log = vm.eval("table.concat(log_texts,'\\n')")
        self.assertIn('; crew_progress_check 2 ', log)
        self.assertIn('; crew_progress_event 2 ', log)

    def test_presentation_buffers_reused_but_never_count_as_live_proof(self):
        progress_runtime().execute('''
            progress(true); frame(1.2)
            local boxes={}
            for key,box in pairs(card._exp) do
                if key:match('_geo$') then boxes[key]=box end
            end
            local fill=assert(boxes.interaction_fill_geo); local w=fill.w
            assert(w>0 and card:verify())
            frame(1.3); frame(1.8)
            for key,box in pairs(boxes) do
                assert(card._exp[key]==box, 'reallocated card geometry: '..key)
            end
            assert(fill.w>w and fill.w==card._interaction_fill:w())
            card._interaction_fill:set_shape(0,0,1,1)
            assert(not card:verify(), 'stale geometry was certified')
            frame(1.9); assert(C:_verify_render() and fill.w==card._interaction_fill:w())
            progress(false); frame(2); assert(fill.w==0 and not card._interaction_fill:visible())
            mgr:set_teammate_condition(2,'mugshot_downed','DOWN'); frame(2.1)
            assert(card._down_top:visible() and card._exp.down_top_geo==boxes.down_top_geo)
            mgr:set_teammate_condition(2,'mugshot_normal',''); frame(2.2)
            assert(C:_verify_render() and not card._down_top:visible() and boxes.down_top_geo.w==0)
            assert(not card._exp.condition_icon_texture and not card._exp.down_top_color)
        ''')

    def test_roster_and_snapshot_probes_distinguish_throttled_updates(self):
        vm = progress_runtime()
        vm.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        _rearm_with_sentinel(vm)
        vm.execute('frame(2); frame(7); frame(7.01); frame(7.1); frame(7.6); frame(27.1)')
        report = vm.eval("table.concat(log_texts,'\\n')")
        self.assertIn('; crew_roster 2 ', report)
        self.assertIn('; crew_snapshot 3 ', report)

    def test_crew_readers_forward_args_without_pack_unpack(self):
        progress_runtime().execute('''
            local orig,raw=unpack,getmetatable(managers.network:session()).peer
            local calls,packed=0,0
            local function observer(s, id, ...)
                assert(type(id)=='number' and select('#',...)==0)
                calls=calls+1; return raw(s, id)
            end
            local session=managers.network:session();session.peer=observer
            unpack=function(...)
                if debug.getinfo(2,'n').name=='safe_invoke' then packed=packed+1 end
                return orig(...)
            end
            local snap=A:get_crew_snapshot(); unpack=orig
            assert(calls>0 and snap[2].peer_id==2)
            assert(packed==0, 'transient varargs table in actor reads')
            session.peer=function() error('session lost') end
            assert(not A:get_crew_snapshot()[2] or A:get_crew_snapshot()[2].peer_id~=2)
        ''')
