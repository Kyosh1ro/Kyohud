-- Test host extending local_downed_native/host.lua. No copy of the game's custody
-- state machine. Camera, controller, localization and unit creation are Diesel seams.
local s, hud, pm = scene, scene.hud, scene.pm
local noop = function() end
local no = function() return false end
custody = {mission={}, network={}, spawns=0, fades=0, written={}, foreign={}}
local c=custody
local WAIT="ingame_waiting_for_respawn"
local P=getmetatable(panel_double).__index
function P:set_right(v) self:set_x(v-self:w()) end
function P:set_valign(v) self._valign=v end
local function gui(id,name)
    local p=panel_double:new(name); p:set_shape(0,0,1920,1080); p:hide()
    p._script={panel=p}; hud._component_map[id:key()]={panel=p,overlay_list={},mutex_list={}}
    return p._script
end
PlayerBase.PLAYER_CUSTODY_HUD=Idstring("guis/spectator_mode")
PlayerBase.PLAYER_HUD=Idstring("guis/player_hud")
c.screen=gui(PlayerBase.PLAYER_CUSTODY_HUD,"spectator_mode")
c.black=gui(Idstring("guis/spectator_fullscreen"),"spectator_fullscreen")
c.game=gui(PlayerBase.PLAYER_HUD,"player_hud")
for _,name in ipairs({"trade_text1","trade_text2"}) do c.screen[name]=c.screen.panel:text({name=name}) end
local function protected(p)
    while p do
        if p==c.screen.panel or p==c.black.panel then return true end
        p=p:parent()
    end
    return false
end
-- Also record writes immediately restored by a callback, not just end-of-frame state.
local mutators={panel=true,text=true,textbox=true,rect=true,bitmap=true,polygon=true,remove=true,clear=true,
    show=true,hide=true,animate=true,stop=true,add_triangles=true}
for method,fn in pairs(P) do
    if type(fn)=="function" and (mutators[method] or method:match("^set_")) then
        P[method]=function(p,arg,...)
            if protected(p) and (method~="text" or type(arg)=="table") then
                local v=arg
                if type(arg)=="table" then v=arg._name or arg.name or arg.texture or arg.r or "table"
                elseif type(arg)=="function" then v="callback" end
                local line=p:name()..":"..method..":"..tostring(v)
                if s.writer then table.insert(c.foreign,s.writer..":"..line) else table.insert(c.written,line) end
            end
            return fn(p,arg,...)
        end
    end
end
local localization=managers.localization.text
function managers.localization:text(key,macros)
    if macros and (macros.TIME or macros.AMOUNT) then return key..":"..(macros.TIME or macros.AMOUNT) end
    return localization(self,key)
end
Global={game_settings={single_player=false},level_data={level_id="fixture"}}
tweak_data.levels={fixture={}}
tweak_data.group_ai={optimal_trade_distance={0,0}}
tweak_data.hud_custody={custody_font="fonts/font_medium_mf",custody_font_large="fonts/font_large_mf",small_font_size=16,font_size=24}
tweak_data.player.damage.base_respawn_time_penalty=5
tweak_data.overlay_effects={fade_in={},spectator={fade_in=3}}
tweak_data.blackmarket={projectiles={frag={}},characters={american={fps_unit="fixture/local_unit"}}}
PlayerTweakData, GroupAIStateBase, IngameStandardState = {}, {}, {}
GameState={init=noop}
package.preload["lib/states/GameState"]=function() return GameState end
core={import=function(_,name) assert(name=="CoreUnit") end}
function callback(_,receiver,method) return function(...) return receiver[method](receiver,...) end end
function table.size(t) local n=0; for _ in pairs(t) do n=n+1 end; return n end

-- Only the no-look, no-collision desktop camera path is exercised. Keep positions
-- distinct so selecting another teammate without moving the camera cannot pass.
local vec_mt={__mul=function(v,n) return Vector3(v.x*n,v.y*n,v.z*n) end}
function Vector3(x,y,z) return setmetatable({x=x or 0,y=y or 0,z=z or 0},vec_mt) end
math.UP=Vector3(0,0,1)
Rotation=function() return {} end
mvector3.set=function(a,b) a.x,a.y,a.z=b.x,b.y,b.z end
mvector3.add=function(a,b) a.x,a.y,a.z=a.x+b.x,a.y+b.y,a.z+b.z end
mvector3.subtract=function(a,b) a.x,a.y,a.z=a.x-b.x,a.y-b.y,a.z-b.z end
mvector3.multiply=function(a,n) a.x,a.y,a.z=a.x*n,a.y*n,a.z*n end
mvector3.negate=function(a) mvector3.multiply(a,-1) end
mvector3.x=function(a) return a.x end
mvector3.length=function(a) return math.sqrt(a.x*a.x+a.y*a.y+a.z*a.z) end
mvector3.distance_sq=function(a,b) return (a.x-b.x)^2+(a.y-b.y)^2+(a.z-b.z)^2 end
mvector3.normalize=function(a) local n=mvector3.length(a); if n>0 then mvector3.multiply(a,1/n) end; return n end
mrotation={set_look_at=noop}
math.lerp=function(a,b,k) return a+(b-a)*k end
CoreManagerBase={PRIO_WORLDCAMERA=1}
managers.slot={get_mask=function() return 1 end}
World={raycast=noop,create_camera=function() return {set_near_range=noop,set_far_range=noop,set_fov=noop,
    set_rotation=noop,set_position=function(_,p) c.eye_x=p.x end} end,delete_camera=noop}
managers.viewport={new_vp=function() return {set_camera=noop,set_active=noop,destroy=noop} end}
local bindings={}; c.bindings=bindings
managers.controller={get_default_wrapper_index=function() return 1 end,set_ingame_mode=noop,
    create_controller=function() return {add_trigger=function(_,k,fn) bindings[k]=fn end,
        remove_trigger=function(_,k,fn) assert(bindings[k]==fn); bindings[k]=nil end,
        get_input_pressed=no,get_input_released=no,get_default_controller_id=function() return "keyboard" end,
        get_input_axis=function() return Vector3() end,set_enabled=noop,destroy=noop} end}
managers.listener={add_listener=noop,add_set=noop,activate_set=noop,remove_listener=noop,remove_set=noop}
managers.sound_environment={add_check_object=noop,remove_check_object=noop}
managers.menu={set_mouse_sensitivity=noop}; managers.job={current_level_id=function() return "fixture" end}
managers.statistics.in_custody=noop; managers.environment_controller.set_dof_distance=noop
managers.overlay_effect={play_effect=function(_,desc)
    if desc==tweak_data.overlay_effects.spectator then c.fades=c.fades+1; return 7 end
end,fade_out_effect=noop}
function managers.statistics:downed(data) if data.death then c.deaths=(c.deaths or 0)+1 end end
managers.mission={call_global_event=function(_,event) table.insert(c.mission,event) end}

local old=pm:player_unit(); c.old=old
local human, bot = 201,301
local function target(key,x)
    local head={m_position=function(_,p) mvector3.set(p,Vector3(x,0,170)) end}
    local movement={get_object=function(_,id) assert(id==Idstring("Head")); return head end}
    return {key=function() return key end,movement=function() return movement end,network=noop,
        position=function() return Vector3(x,0,0) end,rotation=Rotation}
end
old.key=function() return 101 end; old.id=function() return 41 end
old.network=function() return {send=function(_,msg,state,dt,id)
    assert(msg=="sync_player_movement_state" and state=="dead" and dt==s.damage:down_time() and id==old:id())
    c.synced_dead=(c.synced_dead or 0)+1
end} end
local base=setmetatable({_unit=old,_id=1,set_enabled=noop},{__index=PlayerBase})
old.base=function() return base end
old:movement().attention_handler=function() return {set_attention=noop} end
local original={unit=old}; local remote={unit=target(human,1000)}; local ai={unit=target(bot,2000)}
local group=setmetatable({_is_server=true,_criminals={[101]=original,[human]=remote,[bot]=ai},
    _player_criminals={[101]=original,[human]=remote},_char_criminals={[101]=original,[human]=remote,[bot]=ai}}, {__index=GroupAIStateBase})
managers.groupai={state=function() return group end}
group.whisper_mode=no; group._bain_state=false; group._ai_enabled=true
group._hostage_headcount=0; group._hostage_keys={}; group._converted_police={}
group.check_gameover_conditions=noop
function group:unregister_criminal(u)
    local k=u:key(); self._criminals[k]=nil; self._player_criminals[k]=nil; self._char_criminals[k]=nil
end
local cr=managers.criminals
function cr:local_character_name() return "american" end
function cr:character_name_by_peer_id(id) if id==1 then return "american" end end
function cr:character_peer_id_by_name(name) if name=="american" then return 1 end end
function cr:character_data_by_name(name) if name=="american" then return self:characters()[1].data end end
function cr:character_static_data_by_name(name) assert(name=="american"); return {} end -- generic narrator branch
cr.on_last_valid_player_spawn_point_updated=noop
function cr:get_valid_player_spawn_pos_rot() return {Vector3(12,10,5),Rotation()} end
local lp=s.session:local_peer(); lp._unit=old; s.helper._unit=remote.unit
BaseNetworkSession=getmetatable(s.session); NetworkPeer=getmetatable(lp)
s.session._peers_all={[lp:id()]=lp,[s.helper:id()]=s.helper}; s.session._old_players={}
function s.session:send_to_peers_synched(msg,...) table.insert(c.network,msg) end
function managers.network:get_local_peer_id_safe() return lp:id() end
function managers.network:get_peer_unit_safe(id) return s.session:peer(id):unit() end
function managers.network:get_peer_by_unit_safe(u) return s.session:peer_by_unit(u) end
function managers.network:register_spawn_point(id,sp) assert(sp.position and not c.spawn_id); c.spawn_id=id end
function managers.network:unregister_spawn_point(id) assert(c.spawn_id==id); c.spawn_id=nil end
lp._character,lp._synced="american",true
lp.character_id=function(self) return self:character() end
lp.profile=function() return {outfit_string=""} end; lp.outfit_version=function() return 1 end
lp._update_equipped_armor=noop; lp.update_character_visual_state=noop
lp.set_used_deployable=noop; lp.set_used_body_bags=noop; lp.user_id=lp.name
group.remove_one_teamAI=noop; group.team_data=function() return {} end
tweak_data.levels.get_default_team_ID=function() return "criminal1" end
CriminalsManager=CriminalsManager or {}; CriminalsManager.get_new_visual_seed=function() return 1 end
function cr:set_unit(name,u) assert(name==lp:character()); self:characters()[1].unit=u end
managers.vehicle={find_active_vehicle_with_player=noop}
PlayerManager.set_property=noop; PlayerManager.force_drop_carry=noop; PlayerManager.transfer_special_equipment=noop
PlayerManager.clear_timers=noop; PlayerManager.setup_viewports=noop; PlayerManager._internal_load=noop
PlayerManager.total_body_bags=function() return 0 end; PlayerManager._set_body_bags_amount=noop
pm._custody_state="custody"
pm.player_unit=nil -- the shared fixture returns a fixed unit; this scenario needs the actual registry
PlayerManager.player_unit=function(self,id) return self._players[id or 1] end
managers.blackmarket={equipped_grenade=function() return "frag" end}
MenuCallbackHandler={_update_outfit_information=noop}
HUDManager.set_teammate_weapon_firemode=noop
HUDManager.set_mugshot_talk=noop
UnitBase={pre_destroy=noop}; HUDManager.hide_stats_screen=noop
function World:delete_unit(u)
    assert(u==old and base._unregistered and not c.deleted); c.deleted=true
    base:pre_destroy(u); u._alive=false
end
-- World returns an engine unit. The host peer binds it synchronously; do not
-- invent a network round trip or manually notify PlayerManager that it spawned.
function World:spawn_unit(id,pos,rot)
    assert(id==Idstring("fixture/local_unit") and pos and rot and c.spawn_id)
    assert(s.active==WAIT and s.queued==WAIT and c.screen.panel:visible())
    assert(not pm:player_unit() and not lp:unit() and not alive(old))
    c.spawns=c.spawns+1; c.spawn_source=c.spawn_id
    local weapon={fire_mode=function() return "single" end,alt_fire_active=no}
    local inv={unit_by_selection=function() return {base=function() return weapon end} end,set_melee_weapon_by_peer=noop}
    local movement={change_state=noop,set_team=noop,set_character_anim_variables=noop}
    c.new={key=function() return 102 end, movement=function() return movement end,camera=old.camera,
        base=function() return {set_enabled=noop,sync_unit_upgrades=noop} end,inventory=function() return inv end,
        character_damage=function() return c.new_damage end}
    c.new_damage=setmetatable({_unit=c.new,_health=100,_armor=50,_revives=3},{__index=PlayerDamage})
    return c.new
end
-- Keep game debug prints (the trade queue) out of unittest output.
print=noop; inspect=tostring
function game_state_machine:current_state_name() return s.active end
function game_state_machine:current_state() if s.active==WAIT then return c.view end end

-- World inputs for one normal hostage exchange. Selection, offer, cancellation,
-- both delays and the spawn are TradeManager's; no NPC AI or sound is rendered.
EnemyManager={}
local enemy=setmetatable({_queued_tasks={},_delayed_clbks={},_queue_buffer=0,_tick_rate=1/60,
    _civilian_data={unit_data={}},_enemy_data={unit_data={}}},{__index=EnemyManager})
managers.enemy=enemy
function SoundDevice:create_source()
    return {set_position=noop,post_event=function(source,event,cb,cookie,signal)
        assert(event=="mga_t01a_con_plu" and signal=="end_of_event" and not c.voice_end)
        c.voice_end=cb; return true
    end}
end
function c.finish_voice()
    local cb=assert(c.voice_end); c.voice_end=nil; cb()
end
function c.add_hostage()
    assert(group._hostage_headcount==0)
    local key=401
    local damage={dead=no,pickup=no,add_listener=function(self,k,_,cb) self[k]=cb end,
        remove_listener=function(self,k) self[k]=nil end}
    local unit_base={add_destroy_listener=function(self,k,cb) self[k]=cb end,
        remove_destroy_listener=function(self,k) self[k]=nil end}
    local brain={set_logic=function(_,logic) assert(logic=="trade") end,cancel_trade=noop}
    c.civ={unit={key=function() return key end,brain=function() return brain end,
        character_damage=function() return damage end,base=function() return unit_base end},m_pos=Vector3(10,0,0)}
    group._hostage_keys,group._hostage_headcount={key},1; enemy._civilian_data.unit_data[key]=c.civ
end
local function release_hostage()
    local record=assert(c.civ); assert(managers.trade._hostage_to_trade==record)
    c.civ=nil; group._hostage_keys,group._hostage_headcount={},0
    enemy._civilian_data.unit_data[record.unit:key()]=nil
    return record
end
function c.lose_hostage()
    local record=release_hostage(); record.unit._alive=false
    local notify=assert(record.unit:base()[record.destroyed_clbk_key]); notify(record.unit)
end
function c.accept_hostage()
    local record=release_hostage()
    managers.trade:on_hostage_traded(record.m_pos,Rotation()) -- event from CopLogicTrade.on_trade
end

function c.flush()
    local prev=s.active
    if prev==s.queued then return end
    if prev==WAIT then c.view:at_exit() elseif prev=="ingame_standard" then IngameStandardState:at_exit() end
    s.flush_transition() -- commits the queued name and dispatches the bleedout side
    if s.active==WAIT then c.entered=s.time; c.view:at_enter()
    elseif s.active=="ingame_standard" then IngameStandardState:at_enter() end
end
function c.step(dt)
    s.advance(dt)
    -- Setup:update dispatches the state; GameSetup then runs enemy, HUD, trade.
    -- In particular, do not let the spectator display a new penalty one tick early.
    if s.active==WAIT then c.view:update(s.time,dt) end
    enemy:_update_queued_tasks(s.time,dt)
    hud:update(s.time,dt)
    managers.trade:update(s.time,dt)
end
function c.advance_to(deadline)
    assert(s.time<=deadline)
    while s.time<deadline do c.step(math.min(0.25,deadline-s.time)) end
end
function c.until_offset(offset) c.advance_to(c.entered+offset) end
function c.run_delayed(id)
    c.advance_to(assert(enemy:get_delayed_clbk_exec_t(id))); c.step(0.125)
end

local function visible(p)
    while p do if not alive(p) or not p:visible() or p:alpha()<=0 then return false end; p=p:parent() end
    return true
end
local function readout(p,totals)
    if not alive(p) or not p:visible() or p:alpha()<=0 then return end
    if p._kind=="text" then
        local text=p:text()
        if text:match("^%d%d:%d%d$") then totals.clocks=totals.clocks+1 end
        if text=="HUD_RESPAWNING_IN" or text=="HUD_AI_TRADED_IN" then totals.titles=totals.titles+1 end
        if text=="MENU_SPECTATOR_BEING_TRADED" then totals.offers=totals.offers+1 end
        if text:match("^MENU_SPECTATOR_BEING_TRADED_HESITANT_") then totals.negotiations=totals.negotiations+1 end
    end
    for _,q in pairs(p:children()) do readout(q,totals) end
end
function c.snapshot()
    local gui=c.screen; local panel=assert(gui.panel:child("custody_panel")); local timer=assert(panel:child("timer"))
    local msg=assert(panel:child("timer_msg")); local delay=assert(panel:child("trade_delay")); local killed=assert(panel:child("civilians_killed"))
    assert(panel:parent()==gui.panel and msg:parent()==panel and timer:parent()==panel and delay:parent()==panel and killed:parent()==panel)
    assert(gui.trade_text1:parent()==gui.panel and gui.trade_text2:parent()==gui.panel and gui.panel~=s.gui_hud.panel)
    local totals={clocks=0,titles=0,offers=0,negotiations=0}
    for _,item in pairs(hud._component_map) do readout(item.panel,totals) end
    local trade=managers.trade; local v=c.view; local unit=pm:player_unit()
    if v then
        local owner=assert(hud._hud_player_custody)
        assert(owner._hud==gui and owner._hud_panel==gui.panel and owner._timer==timer)
    end
    return {time=s.time,active=s.active,queued=s.queued,pm_state=pm:current_state(),unit=unit and unit:key(),old_alive=alive(old),
        peer_unit=lp:unit() and lp:unit():key(),spawn_source=c.spawn_source,
        playing=visible(c.game.panel),condition=hud._teammate_panels[HUDManager.PLAYER_PANEL].condition_icon,
        custody=visible(gui.panel),black=visible(c.black.panel),downed=visible(s.gui_hud.panel),
        clock=timer:text(),clock_visible=visible(timer),title=msg:text(),title_visible=visible(msg),
        clocks=totals.clocks,titles=totals.titles,delay=delay:text(),delay_visible=visible(delay),
        killed=killed:text(),killed_visible=visible(killed),negotiating=visible(gui.trade_text2),can_trade=visible(gui.trade_text1),
        offer_text=gui.trade_text1:text(),voice=c.voice_end~=nil,pending=trade and enemy:is_clbk_registered("Respawn_criminal_on_trade"),
        offers=totals.offers,negotiations=totals.negotiations,
        watch=v and v._spectator_data and v._spectator_data.watch_u_key,eye=c.eye_x,
        penalty=trade and trade:respawn_delay_by_name("american"),in_queue=trade and #trade._criminals_to_respawn,
        ready=v and v._ready_to_spawn_t,auto=v and v._auto_respawn_t,spawns=c.spawns,fades=c.fades,
        deaths=c.deaths,synced_dead=c.synced_dead,mission=table.concat(c.mission,","),events=table.concat(s.events,","),
        network=table.concat(c.network,","),controls=not not c.bindings.right}
end
