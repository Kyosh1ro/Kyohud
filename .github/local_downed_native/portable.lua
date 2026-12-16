-- Only the exercised desktop/host branches. With KYOHUD_PD2_LUA these doubles are
-- NOT loaded: the scenario calls the original Lua methods against the same host.
local D,H,V,N=PlayerDamage,HUDManager,HUDPlayerDowned,UnitNetworkHandler
local pm,hud=managers.player,managers.hud
function PlayerManager:set_player_state(name)
    self._current_state=name
    game_state_machine:change_state_by_name(self._player_states[name])
end
function D:down_time() return self._down_time end
function D:get_revives() return self._revives end
function D:bleed_out() return self._bleed_out end
function D:need_revive() return self:bleed_out() or self._incapacitated end
function D:_check_bleed_out()
    if self:get_real_health()~=0 then return end
    self._revives=self._revives-1; self._bleed_out=true; pm:set_player_state("bleed_out")
    self:on_downed()
end
function D:on_downed()
    self._downed_timer=self:down_time(); self._downed_start_time=self._downed_timer; self._downed_paused_counter=0
    hud:pd_start_timer({time=self._downed_timer}); hud:on_downed(); self._listener_holder:call("on_enter_bleedout")
end
function D:update_downed(t,dt)
    if self._downed_timer and self._downed_paused_counter==0 then
        self._downed_timer=self._downed_timer-dt; return self._downed_timer<=0
    end
    return false
end
function D:get_paused_counter_name_by_peer(id) return (self._paused_counter_name_by_peer_map or {})[id] end
function D:set_peer_paused_counter(id,value)
    self._paused_counter_name_by_peer_map=self._paused_counter_name_by_peer_map or {}
    self._paused_counter_name_by_peer_map[id]=value
end
function D:pause_downed_timer(duration,id)
    self._downed_paused_counter=self._downed_paused_counter+1; self:set_peer_paused_counter(id,"downed")
    if self._downed_paused_counter==1 then
        hud:pd_pause_timer(); hud:pd_start_progress(0,duration,"debug_interact_being_revived","interaction_help")
    end
    managers.network:session():send_to_peers("pause_downed_timer",self._unit)
end
function D:unpause_downed_timer(id)
    self._downed_paused_counter=self._downed_paused_counter-1; self:set_peer_paused_counter(id,nil)
    if self._downed_paused_counter==0 then hud:pd_unpause_timer(); hud:pd_stop_progress() end
    managers.network:session():send_to_peers("unpause_downed_timer",self._unit)
end
function D:revive()
    if self:get_revives()==0 then return end
    pm:set_player_state("standard"); self._bleed_out=false; self._downed_timer=nil; self._downed_start_time=nil
    self:set_health(self:_max_health()*tweak_data.player.damage.REVIVE_HEALTH_STEPS[self._revive_health_i])
    self:set_armor(self:_max_armor()); hud:set_player_health({current=self:get_real_health(),total=self:_max_health(),revives=self:get_revives()})
    hud:pd_stop_progress(); self._listener_holder:call("on_revive")
end
local function actor(self,sender,filter)
    local peer=self._verify_sender(sender); local unit=pm:player_unit()
    if peer and self._verify_gamestate(filter) and alive(unit) then return unit:character_damage(),peer:id() end
end
function N:start_revive_player(timer,sender)
    local d,id=actor(self,sender,self._gamestate_filter.downed); if d then d:pause_downed_timer(timer,id) end
end
function N:interupt_revive_player(sender)
    local d,id=actor(self,sender,self._gamestate_filter.downed); if d then d:unpause_downed_timer(id) end
end
function N:revive_player(level,reduction,sender)
    local d=actor(self,sender,self._gamestate_filter.need_revive); if d then d:revive() end
end
function IngameBleedOutState:update(t,dt)
    local unit=pm:player_unit()
    if unit:movement():nav_tracker() and unit:character_damage():update_downed(t,dt) then pm:on_enter_custody(unit) end
end
local function overlay(method)
    for _,id in ipairs({PlayerBase.PLAYER_INFO_HUD,PlayerBase.PLAYER_INFO_HUD_FULLSCREEN,PlayerBase.PLAYER_DOWNED_HUD}) do hud[method](hud,id) end
end
function IngameBleedOutState:at_enter() overlay("show") end
function IngameBleedOutState:at_exit() overlay("hide") end
function H:script(id) local c=self._component_map[id:key()]; return c and c.panel:script() end
local function pd2(id)
    if id==PlayerBase.PLAYER_INFO_HUD then return PlayerBase.PLAYER_INFO_HUD_PD2 end
    if id==PlayerBase.PLAYER_INFO_HUD_FULLSCREEN then return PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2 end
    return id
end
function H:show(id) self:script(pd2(id)).panel:show() end
function H:hide(id) self:script(pd2(id)).panel:hide() end
function H:_create_downed_hud() self._hud_player_downed=V:new(self:script(PlayerBase.PLAYER_DOWNED_HUD)) end
function V:init(gui)
    self._hud,self._hud_panel=gui,gui.panel
    gui.panel:panel({name="downed_panel"}):text({name="timer_msg",text="BLEH BLEH IN"})
end
local function caption(self) return self._hud_panel:child("downed_panel"):child("timer_msg") end
function H:on_downed() self._hud_player_downed:on_downed() end
function V:on_downed() caption(self):set_text(utf8.to_upper(managers.localization:text("hud_custody_in"))) end
function V:show_timer()
    for _,p in ipairs({caption(self),self._hud.timer}) do p:set_visible(true); p:set_alpha(1) end
end
function V:hide_timer() caption(self):set_alpha(0.65); self._hud.timer:set_alpha(0.65) end
function H:pd_stop_timer()
    local gui=self:script(PlayerBase.PLAYER_DOWNED_HUD)
    if self._hud.timer_thread then gui.timer:stop(self._hud.timer_thread); self._hud.timer_thread=nil end
    gui.unpause_timer()
end
function H:pd_start_timer(data)
    self:pd_stop_timer(); local gui=self:script(PlayerBase.PLAYER_DOWNED_HUD)
    self._hud.timer_thread=gui.timer:animate(gui.start_timer,data.time); gui.arrest_finished_text:set_visible(false)
end
function H:pd_pause_timer() self:script(PlayerBase.PLAYER_DOWNED_HUD).pause_timer() end
function H:pd_unpause_timer() self:script(PlayerBase.PLAYER_DOWNED_HUD).unpause_timer() end
function HUDInteraction:init(gui)
    self._hud_panel=gui.panel
    gui.panel:text({name="interact_text",visible=false}); gui.panel:text({name="interact_invalid_text",visible=false})
end
function HUDInteraction:show_interact(data)
    local text=self._hud_panel:child("interact_text"); text:set_text(data.text); text:set_visible(true)
end
function HUDInteraction:show_interaction_bar()
    self._interact_circle={_circle=self._hud_panel:bitmap({texture="guis/textures/pd2/hud_progress_active",color=Color(0,1,1)}),
        _bg_circle=self._hud_panel:bitmap({texture="guis/textures/pd2/hud_progress_bg"})}
end
function HUDInteraction:set_interaction_bar_width(elapsed,total)
    self._interact_circle._circle:set_color(Color(math.clamp(elapsed/total,0,1),1,1))
end
function HUDInteraction:destroy()
    local p=self._hud_panel
    p:remove(p:child("interact_text")); p:remove(p:child("interact_invalid_text"))
    p:remove(self._interact_circle._circle); p:remove(self._interact_circle._bg_circle)
end
function H:pd_start_progress(current,total,msg,icon_id)
    local view=HUDInteraction:new(self:script(PlayerBase.PLAYER_DOWNED_HUD)); self._pd2_hud_interaction=view
    view:show_interact({text=utf8.to_upper(managers.localization:text(msg))}); view:show_interaction_bar(current,total)
    self._hud_player_downed:hide_timer()
    view._interact_circle._circle:stop()
    view._interact_circle._circle:animate(function(_,limit)
        local t=0; while t<limit do t=t+coroutine.yield(); self._pd2_hud_interaction:set_interaction_bar_width(t,limit) end
    end,total)
end
function H:pd_stop_progress()
    if self._pd2_hud_interaction then self._pd2_hud_interaction:destroy(); self._pd2_hud_interaction=nil end
    self._hud_player_downed:show_timer()
end
