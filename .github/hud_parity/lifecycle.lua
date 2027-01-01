-- Force a real class dispatch. A per-instance :on_downed double from a health
-- test would hide the game's forwarding method and the original timer call.
local function key(n) return {key=function() return n end} end
PlayerBase={PLAYER_INFO_HUD_PD2=key(1), PLAYER_INFO_HUD_FULLSCREEN_PD2=key(2),
    PLAYER_DOWNED_HUD=key(3), PLAYER_CUSTODY_HUD=key(4), PLAYER_HUD=key(5)}
IngameAccessCamera={GUI_SAFERECT=key(6),GUI_FULLSCREEN=key(7)}
HUDManager.WAITING_FOR_PLAYERS_SAFERECT=key(8)
local e={loads=0,frames=0,labels=0,waypoints=0,layouts=0,components=0,changes=0,
    down=0,timer=0,unpaused=0,events=0,empty=0,swan=0,destroyed=0}
local function bump(k) return function() e[k]=e[k]+1 end end
local layout=bump('layouts')
RenderSettings={resolution={}}
managers.viewport={get_safe_rect_pixels=ignore,get_safe_rect=ignore}
managers.gui_data={layout_corner_saferect_1280_workspace=layout,layout_fullscreen_workspace=layout,
    layout_workspace=layout,layout_fullscreen_16_9_workspace=layout}
local function start() end
local clock_ui={start_timer=start,unpause_timer=bump('unpaused'),timer={stop=ignore}}
function clock_ui.timer:animate(fn,time) assert(fn==start);e.timer=time;return {} end
function new_manager()
    hud=setmetatable({_component_map={},_hud={},_controller={destroy=bump('destroyed')},
        _updators={probe=bump('frames')},_update_name_labels=bump('labels'),_update_waypoints=bump('waypoints'),
        _additional_layout=bump('changes'),layout=bump('components'),
        _hud_player_downed={hide_arrest_finished=ignore,on_downed=bump('down')}}, {__index=HUDManager})
    hud.on_hit_confirmed=assert(managers.hud.on_hit_confirmed)
    managers.hud=hud
    function hud:load_hud(id) self._component_map[id:key()]={idstring=id};e.loads=e.loads+1 end
    function hud:script(id)
        if id==PlayerBase.PLAYER_INFO_HUD_PD2 then return {panel=native} end
        if id==PlayerBase.PLAYER_DOWNED_HUD then return clock_ui end
    end
    function hud:set_teammate_condition(i,v) assert(i==4 and v=='mugshot_normal') end
    function hud:set_player_custom_radial(t) assert(t.current==0 and t.total==100);e.empty=e.empty+1 end
    hud:init_finalize()
end
function step(dt) clock=clock+dt;hud:update(clock,dt) end
function resize(w,h)
    if native then native.width,native.height=w,h end
    RenderSettings.resolution={x=w,y=h};hud:resolution_changed()
end
function leave()
    hud:destroy()
    -- Controller destruction is vanilla; workspace disposal belongs to Diesel.
    if native then
        for _,p in ipairs(native.kids) do retire(p) end
        native.dead=true; native=host();native.width,native.height=1920,1080
    end
end
function boundary() return e end

if not dm then
    dm=setmetatable({_unit=player,_down_time=30,_stop_tinnitus=ignore,clear_armor_stored_health=ignore,
        clear_delayed_damage=ignore,remove_listener=ignore},{__index=PlayerDamage})
end
function dm:_max_health() return 100 end
dm._revives=2
dm._listener_holder={call=function(_,name) assert(name=='on_enter_bleedout');e.events=e.events+1 end}
function Application:digest_value(v) return v end
pm.force_end_copr_ability=ignore;pm.deactivate_temporary_upgrade=ignore
managers.network={session=function() return session end}
local id=server and 1 or 3
function session:local_peer() return {id=function() return id end} end
function session:send_to_peers(event,unit,value,total,lives,who)
    assert(event=='sync_swansong_timer' and unit==player and value==0 and total==100 and lives==2 and who==id)
    e.swan=e.swan+1
end
