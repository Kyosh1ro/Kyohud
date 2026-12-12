-- Joining desktop client. Reuse the spectator camera/roster, not the custody
-- state, trade queue, respawn clock, or the host's World:spawn_unit path.
local s,c=scene,custody
local hud,pm,session=s.hud,s.pm,s.session
local g=notice_gui
local w={readiness={},frames={}}
dropin_wait=w
local function noop() end
local visible=g.visible

Network.is_client=function() return true end; Network.is_server=function() return false end
BaseNetworkHandler,ConnectionNetworkHandler,GameStateMachine={},{},{}
GameState=class(); IngameStandardState=nil -- the source defines it on IngamePlayerBaseState
ClientNetworkSession=class(BaseNetworkSession); setmetatable(session,ClientNetworkSession)
local lp,host=session:local_peer(),s.helper
lp._id,host._id=2,1; session._server_peer=host; session._peers_all={[1]=host,[2]=lp}; session._peers={[1]=host}
local incoming=c.old -- replicated engine unit, not yet registered with either the peer or PlayerManager
local group=managers.groupai:state(); group:unregister_criminal(incoming); group._is_server=false
pm._players={}; lp._unit=nil; lp._waiting_for_player_ready=true
local records=managers.criminals:characters()
records[1].peer_id,records[2].peer_id=lp:id(),host:id()
records[1].taken,records[1].unit=false,nil
records[2].unit=host:unit(); records[3].unit=group._char_criminals[301].unit; records[4].taken=false
hud._teammate_panels[2]._peer_id=host:id()
local cr=managers.criminals
function cr:character_peer_id_by_name(name) for _,v in ipairs(records) do if v.taken and v.name==name then return v.peer_id end end end
function cr:character_name_by_peer_id(id) for _,v in ipairs(records) do if v.taken and v.peer_id==id then return v.name end end end
function cr:is_taken(name) return self:character_peer_id_by_name(name)~=nil end
function cr:add_character(name,u,id,ai)
    assert(name==records[1].name and u==incoming and id==lp:id() and not ai and not records[1].taken)
    records[1].unit=u; records[1].taken=true
end
incoming.key=function() return 102 end
incoming:movement().set_team=noop; incoming:movement().set_character_anim_variables=noop
incoming:base().controller=function() return {set_enabled=noop,clear_input_pressed_state=noop,get_input_bool=function() return false end} end
local gun={fire_mode=function() return 'single' end,alt_fire_active=function() return false end}
incoming.inventory=function() return {set_melee_weapon_by_peer=noop,unit_by_selection=function() return {base=function() return gun end} end} end
function session:send_to_host(msg,id,value,kind,extra)
    assert(msg=='set_member_ready' and id==lp:id() and value==0 and kind==1 and extra=='')
    table.insert(w.readiness,'send')
end
function managers.menu:get_menu(id) assert(id=='kit_menu'); table.insert(w.readiness,'update'); return nil end
UnitNetworkHandler._chk_flush_unit_too_early_packets=function(_,u)
    assert(u==incoming and lp:unit()==u and pm:player_unit()==u and records[1].unit==u)
    w.flushes=(w.flushes or 0)+1
end
function w.deliver(id) s.rpc:set_unit(incoming,records[1].name,'',1,id,'criminal1',23) end
cat_print=noop
_next_update_funcs={}
local create_controller=managers.controller.create_controller
function managers.controller:create_controller(...)
    local ctl=create_controller(self,...); ctl.set_enabled=function(_,on) w.enabled=on end; return ctl
end

local function tick(dt)
    s.time=s.time+dt
    if w.view then call_next_update_functions(); game_state_machine:update(s.time,dt) end
    g.advance(dt)
    hud:update(s.time,dt)
    if w.title then
        local nt,nb=g.count('HUD_WAITING_HOST_ACCEPT_TITLE'),g.count('HUD_WAITING_HOST_ACCEPT_TEXT')
        -- Include blinking/closing frames, not just settled screenshots.
        w.frames[#w.frames+1]=table.concat({nt,nb,w.box:w(),w.title:alpha(),w.body:alpha()},':')
    end
end
function w.ticks(n) for _=1,n do tick(.125) end end
function w.flush() game_state_machine:end_update(s.time,0) end
function w.until_open()
    for _=1,16 do w.ticks(1); if w.title:visible() then w.open_at=s.time; return end end
    error('native presenter did not open')
end
function w.before_expiry()
    while s.time < w.open_at+8-.125 do w.ticks(1) end
    assert(s.time==w.open_at+8-.125)
end

function w.assert_render()
    local rt=kyohud.hud.runtime
    assert(visible(rt._root_panel) and rt._root_panel:parent()==s.player.panel)
    assert(g.count_in(rt._root_panel,host:name())==1,'no visible rendered host card')
end
function w.original()
    UnitNetworkHandler._gamestate_filter=GameStateFilters; UnitNetworkHandler._verify_gamestate=BaseNetworkHandler._verify_gamestate
    w.conn=setmetatable({_gamestate_filter=GameStateFilters,_verify_gamestate=BaseNetworkHandler._verify_gamestate},{__index=ConnectionNetworkHandler})
    -- Only these three edges of GamemodeStandard are relevant. Use the actual
    -- core transition queue, end_update and default_transition; briefing menu
    -- assets/audio are outside this client HUD contract.
    game_state_machine=setmetatable({_states={},_transitions={},_controller_enabled_count=1,_gamemode=Gamemode},{__index=GameStateMachine})
    local gsm=game_state_machine
    local brief=GameState:new('ingame_waiting_for_players',gsm)
    function brief:at_enter(_,params) w.brief_sync=params.sync_data end
    w.view=IngameWaitingForSpawnAllowed:new(gsm); local play=IngameStandardState:new(gsm)
    gsm._current_state=brief
    gsm:add_transition(brief,w.view,brief.default_transition); gsm:add_transition(w.view,brief,w.view.default_transition)
    gsm:add_transition(w.view,play,w.view.default_transition)
    hud:_create_custody_hud(); hud:_create_present_panel()
end
function w.portable()
    -- GUI boundary data only; never pretend to execute a waiting RPC without sources.
    s.active='ingame_waiting_for_players'; s.queued=s.active
    function session:peer(id) return self._peers_all[id] end
    local p=s.player.panel:panel({name='present_panel',visible=false}); w.box=p:panel({name='portable_box',w=420,h=68})
    w.box:set_center_x(p:center_x()); w.box:set_center_y(p:h()/5)
    w.box:text({name='title',text='HUD_WAITING_HOST_ACCEPT_TITLE',x=8,y=8,w=350,h=24})
    w.box:text({name='text',text='HUD_WAITING_HOST_ACCEPT_TEXT',x=8,y=34,w=350,h=24})
    local custody=c.screen.panel:panel({name='custody_panel'})
    for _,v in ipairs({{'timer','00:00'},{'timer_msg','HUD_RESPAWNING_IN'},
            {'trade_delay','Trade delay'},{'civilians_killed','Civilians killed'}}) do
        custody:text({name=v[1],text=v[2],visible=false})
    end
    c.screen.trade_text1:set_text('MENU_SPECTATOR_BEING_TRADED')
    c.screen.trade_text2:set_text('MENU_SPECTATOR_BEING_TRADED_HESITANT_BAIN')
    c.screen.trade_text1:hide(); c.screen.trade_text2:hide()
end
function w.remember()
    w.panel=assert(g.present_panel)
    w.presenter=hud._hud_presenter; w.box=w.presenter and w.presenter._bg_box or w.box
    w.title=assert(w.box:child('title')); w.body=assert(w.box:child('text'))
    w.custody=assert(c.screen.panel:child('custody_panel')); w.clock=assert(w.custody:child('timer'))
end
function w.snapshot()
    assert(s.player.panel:child('present_panel')==w.panel and w.panel:parent()==s.player.panel and w.box:parent()==w.panel)
    assert(w.panel:child(w.box:name())==w.box and w.box:child('title')==w.title and w.box:child('text')==w.body)
    assert(w.presenter==hud._hud_presenter and (not w.presenter or w.presenter._bg_box==w.box))
    assert(c.screen.panel:child('custody_panel')==w.custody and w.custody:child('timer')==w.clock)
    local unit=pm:player_unit(); local peer=lp:unit(); local spec=w.view and w.view._spectator_data
    local gsm=game_state_machine; local transitions=gsm._queued_transitions
    local params=transitions and transitions[#transitions][2]
    local other=0
    for _,p in ipairs({w.clock,w.custody:child('timer_msg'),w.custody:child('trade_delay'),
            w.custody:child('civilians_killed'),c.screen.trade_text1,c.screen.trade_text2}) do
        assert(p:text()~=''); other=other+g.count(p:text())
    end
    return {active=gsm:current_state_name(),queued=gsm:last_queued_state_name(),spectator=visible(c.screen.panel),black=visible(c.black.panel),
        custody_texts=other,clock=visible(w.clock),caption=visible(w.custody:child('timer_msg')),offer=visible(c.screen.trade_text1),
        negotiation=visible(c.screen.trade_text2),delay=visible(w.custody:child('trade_delay')),killed=visible(w.custody:child('civilians_killed')),
        title=w.title:text(),body=w.body:text(),title_vis=visible(w.title),body_vis=visible(w.body),
        titles=g.count('HUD_WAITING_HOST_ACCEPT_TITLE'),bodies=g.count('HUD_WAITING_HOST_ACCEPT_TEXT'),
        queue=w.presenter and #(w.presenter._present_queue or {}),presenting=w.presenter and w.presenter._presenting,
        shown=visible(w.panel),box_w=w.box:w(),box_x=w.box:x(),box_y=w.box:y(),unit=unit and unit:key(),peer=peer and peer:key(),
        watch=spec and spec.watch_u_key,eye=c.eye_x,camera=w.view and w.view._camera_object~=nil,controls=c.bindings.right~=nil,
        enabled=w.enabled,ready=lp._waiting_for_player_ready,readiness=table.concat(w.readiness,','),sync=params and params.sync_data,
        brief_sync=w.brief_sync,flushes=w.flushes,playing=visible(c.game.panel)}
end
