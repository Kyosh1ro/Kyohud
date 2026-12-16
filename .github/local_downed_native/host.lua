-- Test host only. The GUI script guis/player_downed_hud is not in the Lua checkout:
-- record its three calls, but do not synthesize countdown digits or a second clock.
local function noop() end
local function no() return false end
scene = {time=0, active="ingame_standard", queued="ingame_standard", gui={}, broadcasts={},
    events={}, calls={}, native_writes={}, mod_writes={}, rings_built=0}
local s = scene
function class(super)
    local c = setmetatable({super=super}, {__index=super})
    c.__index = c
    function c:new(...) local o=setmetatable({},self); o:init(...); return o end
    return c
end
local ids = {}
function Idstring(value)
    if not ids[value] then ids[value] = {key=function() return value end} end
    return ids[value]
end
local colors = {}
Color = setmetatable({}, {__call=function(_, a, r, g, b)
    if b == nil then a,r,g,b = 1,a,r,g end
    return setmetatable({a=a,r=r,g=g,b=b,alpha=a,red=r,green=g,blue=b}, {__index=colors})
end})
function colors:with_red(r) return Color(self.a,r,self.g,self.b) end
function colors:with_alpha(a) return Color(a,self.r,self.g,self.b) end
Color.white, Color.black = Color(1,1,1), Color(0,0,0)
function deep_clone(t)
    local copy = {}; for k,v in pairs(t) do copy[k] = v end; return copy -- bitmap options; colors are values
end
function math.clamp(v, lo, hi) return math.max(lo,math.min(hi,v)) end
math.mod = math.mod or math.fmod -- Diesel's Lua 5.1 name, used by CircleBitmapGuiObject:set_current
function table.contains(t,v) for _,x in pairs(t) do if x==v then return true end end return false end
utf8 = {to_upper=string.upper}
Network = {is_server=function() return true end, is_client=no}
IS_VR = false
Application = {time=function() return s.time end, digest_value=function(_,v) return v end, error=error}
TimerManager = {game=function() return Application end}
SoundDevice = {set_rtpc=noop}
managers.statistics = {downed=noop}
managers.environment_controller = {set_downed_value=noop,set_last_life=noop}
managers.localization.btn_macro = function(_,id) return id end
tweak_data.hud = {medium_font_noshadow="fonts/font_medium_mf"}
tweak_data.hud_present = {text_font=tweak_data.hud.medium_font_noshadow,text_size=24}
tweak_data.menu = {pd2_large_font_id="fonts/font_large_mf"}
tweak_data.hud_mask_off, tweak_data.hud_downed = {text_size=24},{timer_message_size=24}
tweak_data.interaction = {revive={timer=6}}
tweak_data.player = {damage={REVIVE_HEALTH_STEPS={0.4}, BLEED_OUT_HEALTH_INIT=10}}

local P = getmetatable(panel_double).__index
function P:set_h(v) self._h=v end
function P:set_x(v) self._x=v end
function P:set_y(v) self._y=v end
function P:center_x() return self:x()+self:w()/2 end
function P:center_y() return self:y()+self:h()/2 end
function P:bottom() return self:y()+self:h() end
function P:set_center_x(v) self._x=v-self:w()/2 end
function P:set_center_y(v) self._y=v-self:h()/2 end
function P:set_render_template(v) self._template=v end
function P:set_color(c) self._color=c; self._alpha=c.a end
function P:set_alpha(a) self:set_color((self._color or Color.white):with_alpha(a)) end
function P:show() self:set_visible(true) end
function P:hide() self:set_visible(false) end
function P:has_script() return self._script ~= nil end
function P:script() return self._script end
local animations = {}
function P:stop() animations[self]=nil end
function P:animate(fn,...)
    local co=coroutine.create(fn)
    assert(coroutine.resume(co,self,...))
    if coroutine.status(co)~="dead" then animations[self]=co end
    return co
end

local hud, pm = managers.hud, managers.player
s.hud, s.pm = hud, pm
s.session = managers.network:session()
s.helper, s.sender = assert(s.session:peer(2)), {} -- verified remote human, not the local host
function s.session:send_to_peers(msg,unit)
    assert(unit==pm:player_unit()); table.insert(s.broadcasts,msg)
end
HUDManager.disabled, hud._component_map, hud._visible_huds_states = {}, {}, {}
hud.script = nil -- discard the player fixture's catch-all: lookup by actual HUD id
for _,suffix in ipairs({"INFO_HUD", "INFO_HUD_FULLSCREEN", "INFO_HUD_PD2", "INFO_HUD_FULLSCREEN_PD2", "DOWNED_HUD"}) do
    PlayerBase["PLAYER_"..suffix]=Idstring("guis/player_"..suffix:lower())
end
local function component(id, panel)
    panel:set_shape(0,0,1920,1080)
    panel._script={panel=panel}
    hud._component_map[id:key()]={panel=panel,mutex_list={},overlay_list={}}
    return panel._script
end
s.player=component(PlayerBase.PLAYER_INFO_HUD_PD2,panel_double)
s.full=component(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2,panel_double:new("fullscreen"))
s.gui_hud=component(PlayerBase.PLAYER_DOWNED_HUD,panel_double:new("overlay"))
local gui=s.gui_hud
gui.panel:hide()
gui.timer=gui.panel:text({name="gui_timer"})
gui.arrest_finished_text=gui.panel:text({name="gui_finished"})
function gui.start_timer(primitive, time)
    assert(primitive==gui.timer); table.insert(s.gui,"start:"..time)
end
function gui.pause_timer() table.insert(s.gui,"pause") end
function gui.unpause_timer() table.insert(s.gui,"unpause") end

PlayerManager, PlayerDamage, UnitNetworkHandler, IngameBleedOutState = {}, {}, {}, {}
HUDPlayerDowned, HUDInteraction, CircleBitmapGuiObject = class(), class(), class()
PlayerStandard={say_line=noop}
local unit=pm:player_unit()
local movement={nav_tracker=function() return true end, zipline_unit=no,
    current_state=function() return {bleed_out_blocked=no} end, change_state=noop}
unit.movement=function() return movement end
unit.camera=function() return {viewport=function() return {set_active=noop} end} end
unit.base=function() return {set_enabled=noop} end
unit.sound=function() return {play=noop} end
setmetatable(pm,{__index=PlayerManager})
pm._current_state, pm._player_states = "standard", {bleed_out="ingame_bleed_out",standard="ingame_standard"}
pm._sync_states, pm._listener_holder, pm._players = {}, {call=noop}, {unit}
PlayerManager.players=function(self) return self._players end
PlayerManager.current_state=function(self) return self._current_state end
PlayerManager.get_my_carry_data=noop
PlayerManager.send_message=noop
PlayerManager.remove_copr_risen_cooldown=noop
PlayerManager.force_end_copr_ability=noop
PlayerManager.has_activate_temporary_upgrade=no
PlayerManager.has_inactivate_temporary_upgrade=no
PlayerManager.upgrade_value=function(_,category,id,default) return default end
PlayerManager.on_enter_custody=function() error("unexpected custody") end
game_state_machine={last_queued_state_name=function() return s.queued end,
    change_state_by_name=function(_,name) s.queued=name end}
local d=setmetatable({_unit=unit,_health=75,_armor=20,_revives=3,_down_time=30,_revive_health_i=1,
    _uppers_elapsed=0,_UPPERS_COOLDOWN=20}, {__index=PlayerDamage})
s.damage=d
unit.character_damage=function() return d end
d._listener_holder={call=function(_,event) table.insert(s.events,event) end}
for _,name in ipairs({"disable_berserker","_send_set_revives","_drop_blood_sample","_stop_tinnitus",
    "clear_armor_stored_health","clear_delayed_damage","remove_listener","_regenerate_armor",
    "_send_set_health","_set_health_effect"}) do PlayerDamage[name]=noop end
function PlayerDamage:get_real_health() return self._health end
function PlayerDamage:_max_health() return 100 end
function PlayerDamage:get_real_armor() return self._armor end
function PlayerDamage:_max_armor() return 50 end
function PlayerDamage:set_health(v) self._health=v end
function PlayerDamage:set_armor(v) self._armor=v end
UnitNetworkHandler._gamestate_filter={downed={ingame_bleed_out=true},need_revive={ingame_bleed_out=true}}
UnitNetworkHandler._verify_gamestate=function(filter) return filter[s.active] end
UnitNetworkHandler._verify_sender=function(sender) if sender==s.sender then return s.helper end end
s.rpc=setmetatable({}, {__index=UnitNetworkHandler})
s.state=setmetatable({}, {__index=IngameBleedOutState})
function s.flush_transition()
    if s.active==s.queued then return end
    if s.active=="ingame_bleed_out" then s.state:at_exit() end
    s.active=s.queued
    if s.active=="ingame_bleed_out" then s.state:at_enter() end
end
function s.advance(dt)
    s.time=s.time+dt
    if s.active=="ingame_bleed_out" then s.state:update(s.time,dt) end
    for p,co in pairs(animations) do
        if alive(p) then assert(coroutine.resume(co,dt)) end
        if not alive(p) or coroutine.status(co)=="dead" then animations[p]=nil end
    end
end
function s.frame(dt) s.advance(dt); hud:update(s.time,dt) end

-- Dispatch the actual registered callbacks on the original instance, including nested relays.
-- Methods outside this scenario need no implementation in the host.
function s.bind_hooks()
    local bound={}
    for _,entry in ipairs(Hooks._all) do
        local c,m=entry.class,entry.method
        if type(c[m])=="function" then
            bound[c]=bound[c] or {}
            local group=bound[c][m]
            if not group then
                group={pre={},post={}}; bound[c][m]=group
                local original=c[m]
                local function fire(list,...)
                    for _,e in ipairs(list) do
                        local old=s.writer; s.writer=e.id; s.calls[e.id]=(s.calls[e.id] or 0)+1
                        e.fn(...); s.writer=old
                    end
                end
                local function pack(...) return {n=select('#',...),...} end
                c[m]=function(...)
                    fire(group.pre,...); local result=pack(original(...)); fire(group.post,...)
                    return unpack(result,1,result.n)
                end
            end
            table.insert(group[entry.kind],entry)
        end
    end
end

local fg="guis/textures/pd2/hud_progress_active"
local bg="guis/textures/pd2/hud_progress_bg"
local function under(p,root)
    while p do if p==root then return true end; p=p:parent() end
    return false
end
local function visible(p)
    if not p then return false end
    while p do if not alive(p) or not p:visible() or p:alpha()<=0 then return false end; p=p:parent() end
    return true
end
local function label(p) return p:texture_name() or p:name() end
local constructors={panel=true,bitmap=true,polygon=true,rect=true,text=true,textbox=true}
for method,fn in pairs(P) do
    if type(fn)=="function" and (method:match("^set_") or constructors[method] or
        method=="show" or method=="hide" or method=="clear" or method=="remove" or method=="add_triangles" or
        method=="animate" or method=="stop") then
        P[method]=function(p,arg,...)
            if method=="bitmap" and arg.texture==fg then s.rings_built=s.rings_built+1 end
            if not (method=="text" and type(arg)~="table") and (under(p,gui.panel) or
                ((p==s.player.panel or p==s.full.panel) and (method=="show" or method=="hide" or
                method=="set_visible" or method=="set_alpha"))) then
                local value=arg
                if type(arg)=="table" then value=arg._kind and label(arg) or arg.name or arg.texture or arg.r or "table"
                elseif type(arg)=="function" then value="fn" end
                local record=label(p)..":"..method..":"..tostring(value)
                if s.writer then table.insert(s.mod_writes,s.writer..":"..record) else table.insert(s.native_writes,record) end
            end
            return fn(p,arg,...)
        end
    end
end
local function attached(p,parent) return alive(p) and p:parent()==parent and parent:child(p:name())==p end
local before_help
local function scan(p, rings, other, shown)
    local tex=p:texture_name()
    if tex==fg then rings.foreground=rings.foreground+1 end
    if tex==bg then rings.background=rings.background+1 end
    shown=shown and p:visible() and p:alpha()>0
    if shown and other and p._kind~="panel" then
        -- Count visible types/assets, not allocation IDs: a redraw is not a duplicate.
        local name=p:name():gsub("^"..p._kind.."_%d+$", p._kind)
        local key=p._kind..":"..(tex or name)
        other[key]=(other[key] or 0)+1
    end
    for _,child in pairs(p:children()) do scan(child,rings,other,shown) end
end
function s.snapshot(phase)
    local down=hud._hud_player_downed
    local panel=gui.panel:child("downed_panel")
    local msg=assert(panel:child("timer_msg"))
    assert(down._hud==gui and down._hud_panel==gui.panel and attached(panel,gui.panel))
    assert(attached(msg,panel) and attached(gui.timer,gui.panel) and gui.panel~=s.player.panel)
    local interaction=hud._pd2_hud_interaction
    local fraction, help_text
    if interaction then
        local ring=interaction._interact_circle
        local text=gui.panel:child("interact_text")
        assert(interaction._hud_panel==gui.panel and attached(text,gui.panel) and visible(text))
        assert(attached(ring._circle,gui.panel) and attached(ring._bg_circle,gui.panel))
        assert(visible(ring._circle) and visible(ring._bg_circle))
        assert(label(ring._circle)==fg and label(ring._bg_circle)==bg)
        fraction,help_text=ring._circle:color().r,text:text()
        s.last_fg,s.last_bg=ring._circle,ring._bg_circle
    else
        assert(not gui.panel:child("interact_text") and not gui.panel:child("interact_invalid_text"))
        assert(not alive(s.last_fg) and not alive(s.last_bg),"detached help circle still alive")
    end
    local rings,other={foreground=0,background=0},{}
    scan(gui.panel,rings,nil,true); scan(s.player.panel,rings,other,true); scan(s.full.panel,rings,other,true)
    -- These two HUDs receive no unrelated visual event between settling down and revival.
    -- A second mod-owned signal can use a different primitive, parent or texture.
    if phase=="elapsed" then before_help=other elseif phase=="confirmed" then before_help=nil end
    local extra
    if before_help then
        for key,n in pairs(other) do if n>(before_help[key] or 0) then extra=key; break end end
    end
    return {remaining=d._downed_timer,start_time=d._downed_start_time,paused=d._downed_paused_counter,
        helper=d:get_paused_counter_name_by_peer(s.helper:id()), down=not not d:need_revive(),
        state=pm:current_state(),active=s.active,queued=s.queued,events=table.concat(s.events,","),
        overlay=visible(gui.panel),caption=msg:text(),caption_visible=visible(msg),number_visible=visible(gui.timer),
        caption_alpha=msg:alpha(),number_alpha=gui.timer:alpha(),fraction=fraction,help_text=help_text,
        foreground=rings.foreground,background=rings.background,built=s.rings_built,extra_graphic=extra,
        gui_calls=table.concat(s.gui,","),broadcasts=table.concat(s.broadcasts,",")}
end
function s.card_health()
    local player=kyohud.hud.player
    local root=kyohud.hud.runtime._root_panel
    assert(player:verify() and attached(root,s.player.panel) and attached(player._root,root))
    local health=player._gauge.health_text
    assert(under(health,player._root) and visible(health))
    return health:text()
end
