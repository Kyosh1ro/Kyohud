-- Test-only inputs at the sound-bank, screen, catalog and animation-clock boundaries.
local original=...
local s,g,hud=scene,notice_gui,scene.hud
local function noop() end
local function no() return false end
-- Each native core chunk writes to its module's environment; imports resolve
-- the already loaded modules, not a second approximate subtitle implementation.
core={}; CoreCode={alive=alive}; CoreDebug={cat_print=noop}; CoreTable={}
CoreMissionScriptElement={MissionScriptElement=class()}
CoreMissionScriptElement.MissionScriptElement.init=noop
CoreMissionScriptElement.MissionScriptElement.on_executed=noop
CoreMissionScriptElement.MissionScriptElement._trigger_execute_on_executed=function() u.done=u.done+1 end
function core:module(name)
    local m=setmetatable({},{__index=_G}); _G[name]=m; setfenv(2,m)
end
function core:import(name) assert(_G[name],'missing core import '..name); return _G[name] end
CoreSetup,ViewportManager,GenericUserManager,MenuManager,MenuCallbackHandler,DialogManager={},{},{},{},{},{}
Global=Global or {}; Global.game_settings={single_player=false}
SavePath='fixture-memory:/'
io.open=function(_,mode) assert(mode=='r','unexpected file write'); return nil end
os.rename=function(src,dst) assert(src:sub(1,#SavePath)==SavePath and dst:sub(1,#SavePath)==SavePath); return nil end
Application.editor=no; print=noop
hud._updators={}; HUDManager._update_name_labels=noop; HUDManager._update_waypoints=noop
local loc=managers.localization.text
function managers.localization:text(k,...)
    if k=='short' then return short elseif k=='next' or k=='vld_moon_01_01' then return second elseif k=='long' then return long_line end
    return hud_strings[k] or loc(self,k,...)
end
tweak_data.menu.pd2_medium_font,tweak_data.menu.pd2_medium_font_size='fonts/font_medium_mf',24
tweak_data.menu.pd2_small_font,tweak_data.menu.pd2_small_font_size='fonts/font_small_mf',20
tweak_data.dialog={DURATION_PER_CHAR=.07,MINIMUM_DURATION=2}
local clock={time=function() return u.anim end,delta_time=function() return u.dt end}
TimerManager.game_animation=function() return clock end
for _,k in ipairs({'controller','cutscene','sequence','worldcamera','environment_effects','sound_environment',
    'environment_area','expression','overlay_effect','mission','slave','environment_controller'}) do
    managers[k]=managers[k] or {}; managers[k].update=noop
end
local function fit(ws,p)
    local r=ws:panel(); p._parent=r; r._children[p:name()]=p; p:set_shape(0,0,r:w(),r:h()); ws.component=p
end
local function sound()
    local source={}
    function source:post_event(event,cb,cookie,...)
        self.cb,self.cookie=cb,cookie; self.instance={stop=noop}; self.types={}
        for i=1,select('#',...) do self.types[select(i,...)]=true end
        return self.instance
    end
    function source:emit(kind,label)
        assert(self.types[kind]); self.cb(self.instance,self,kind,self.cookie,label)
    end
    source.stop=noop; return source
end
function u.setup(w,h,client)
    u.w,u.h,u.client=w,h,client; RenderSettings={resolution={x=w,y=h}}
    Network.is_client=function() return client end; Network.is_server=function() return not client end
    local lp,remote=s.session:local_peer(),s.helper
    lp._id,remote._id=client and 3 or 1,client and 1 or 2
    s.session._peers={[remote:id()]=remote}; s.session._peers_all={[lp:id()]=lp,[remote:id()]=remote}
    local roster=managers.criminals:characters(); roster[1].peer_id,roster[2].peer_id=lp:id(),remote:id()
    hud._teammate_panels[2]._peer_id=remote:id()
    if original then
        callback=CoreEvent.callback
        managers.viewport=setmetatable({_resolution_changed_event_handler=CoreEvent.CallbackEventHandler:new(),
            viewports=function() return {} end,update=noop,aspect_ratio=function() return u.w/u.h end,
            get_safe_rect=function() return {x=.032,y=.032,width=.936,height=.936} end},{__index=ViewportManager})
        managers.gui_data=CoreGuiDataManager.GuiDataManager:new(Overlay:gui()); hud:_setup_workspaces()
        for key,component in pairs(hud._component_map) do component.idstring=Idstring(key) end
        managers.viewport:add_resolution_changed_func(callback(hud,hud,'resolution_changed'))
        managers.savefile={setting_changed=function() u.saves=u.saves+1 end}
        managers.user=setmetatable({_setting_changed_callback_handler_map={}},{__index=GenericUserManager})
        Global.user_manager={setting_map={},setting_data_map={},setting_data_id_to_name_map={}}
        managers.user:setup_setting(7,'subtitle',true); managers.user:setup_setting(76,'mute_heist_vo',false)
        managers.menu=setmetatable({},{__index=MenuManager})
        managers.subtitle=CoreSubtitleManager.SubtitleManager:new()
        managers.user:add_setting_changed_callback('subtitle',callback(managers.menu,managers.menu,'subtitle_changed'),true)
        tweak_data.subtitles=SubtitleTweakData:new(tweak_data)
        managers.job=managers.job or {}; managers.job.current_real_job_id=function() return 'moon' end
        managers.platform={presence=function() return 'Playing' end}
        managers.criminals.character_name_by_unit=function() return 'american' end
        local unit=s.pm:player_unit(); u.speech=sound(); unit.sound_source=function() return u.speech end
        unit.set_extension_update_enabled=noop; u.drama=DramaExt:new(unit); unit.drama=function() return u.drama end
        managers.dialog=setmetatable({_dialog_list={pln_test={string_id='short',sound='line',priority=1}}},{__index=DialogManager})
        u.element=ElementDialogue:new(); u.element._values={enabled=true,dialogue='pln_test',use_instigator=true,execute_on_executed_when_done=true}
        SoundDevice.create_source=function() u.brief_sound=sound(); return u.brief_sound end
    else
        hud._saferect=Overlay:gui():create_scaled_screen_workspace(); hud._saferect:set_screen(w,h,0,0,w)
        hud._workspace=Overlay:gui():create_scaled_screen_workspace(); hud._workspace:set_screen(w,h,0,0,w)
        -- No simulated sequence, menu or game clock: expose only the two UI
        -- notifications and a 1:1 projection so CI can exercise the mod's layout.
        local p={_on_resolution_changed=noop}; p.__index=p
        function p:show_text(t) self.__subtitle_panel:child('label'):set_text(t); self.__subtitle_panel:child('shadow'):set_text(t) end
        function p:hide() self.__ws:hide() end
        CoreSubtitlePresenter={OverlayPresenter=p}
        hud._workspaces={overlay={saferect=hud._saferect,workspace=hud._workspace}}
        function HUDManager:workspace(k) return self._workspaces.overlay[k] end
        managers.gui_data={_workspace_configuration={},convert_pos_float=function(_,src,dst,x,y)
            assert(src==u.ws and dst==hud._saferect and src.scale==1 and dst.scale==1)
            return x,y
        end}
        managers.gui_data._workspace_configuration[hud._saferect:key()]={workspace_object='screen'}
    end
    fit(hud._saferect,s.player.panel); fit(hud._workspace,s.full.panel)
end
function u.mount()
    u.capture_ws=true
    if original then
        u.briefing=VoiceBriefingManager:new() -- real setup installs the stock 2D OverlayPresenter
        local presenter=managers.subtitle:presenter(); u.ws,u.box=presenter.__ws,presenter.__subtitle_panel
        assert(getmetatable(presenter)==CoreSubtitlePresenter.OverlayPresenter and u.surfaces[u.ws:panel()])
    else
        u.ws=Overlay:gui():create_scaled_screen_workspace(); u.ws:set_screen(u.w,u.h,0,0,u.w)
        u.box=u.ws:panel():panel({layer=150,w=u.w,h=u.h-120})
        u.box:text({name='label',align='center',vertical='bottom',layer=1,color=Color.white,font_size=24})
        u.box:text({name='shadow',align='center',vertical='bottom',visible=false,font_size=24})
        managers.gui_data._workspace_configuration[u.ws:key()]={workspace_object='screen'}
        u.surface=setmetatable({__ws=u.ws,__subtitle_panel=u.box},CoreSubtitlePresenter.OverlayPresenter)
        managers.subtitle={__presenter=u.surface}
    end
    u.capture_ws=false; u.known[short]=true; u.known[second]=true; u.known[long_line]=true
end
function u.fixture_text(text) assert(not original); u.surface:show_text(text) end
function u.mission()
    local method=u.client and 'client_on_executed' or 'on_executed'; u.element[method](u.element,s.pm:player_unit())
end
function u.marker(id) u.speech:emit('marker',id) end
function u.finish() u.speech:emit('end_of_event') end
function u.toggle(on) MenuCallbackHandler:toggle_subtitle({value=function() return on and 'on' or 'off' end}) end
function u.mute(on) managers.user:set_setting('mute_heist_vo',on) end
function u.brief(show)
    assert(u.briefing:post_event('brief',{show_subtitle=show,cookie='case',listener={marker=true,duration=true,end_of_event=true,
        clbk=function(kind,value,...) assert(select(-1,...)=='case'); u.events[#u.events+1]=kind..':'..value end}}))
end
function u.brief_event(kind,label) u.brief_sound:emit(kind,label) end
function u.resize(w,h) u.w,u.h=w,h; RenderSettings.resolution={x=w,y=h}; managers.viewport:resolution_changed() end
function u.combat() if kyohud.hud.runtime then kyohud:add_kill('Patrouille',5,false) end end
-- Keep wall/game and animation dt independent; dispatch the original CoreSetup
-- order. Only the unrelated manager updates and the game's call into HUD update are seams.
local setup=setmetatable({update=function(_,t,dt) hud:update(t,dt) end},{__index=CoreSetup})
function u.frame(dt,animation_delta)
    s.time=s.time+dt; u.dt=animation_delta or dt; u.anim=u.anim+u.dt; g.advance(dt)
    if original then setup:__update(s.time,dt) else hud:update(s.time,dt) end
end
