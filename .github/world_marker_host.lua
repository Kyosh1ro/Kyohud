-- Test-only desktop boundaries. The checkout supplies both projection *decisions*;
-- only Vector3, the pinhole camera, the workspaces' world_to_screen and GUI primitives are doubles.
local original=...
local s,hud=scene,scene.hud
w={writes={},native={},relay=0,mission_calls=0,safe_projections=0,full_projections=0}
local P=getmetatable(panel_double).__index
function P:gradient(cfg) local p=self:rect(cfg); p._kind='gradient'; return p end
function P:size() return self:w(),self:h() end
function P:set_size(width,height) self:set_shape(self:x(),self:y(),width,height) end
function P:center() return self:center_x(),self:center_y() end
function P:set_center(x,y) self:set_center_x(x); self:set_center_y(y) end
P.top=P.y
function P:position() return self:x(),self:y() end
function P:outside(x,y) return x<0 or y<0 or x>self:w() or y>self:h() end
function P:set_rotation(angle) self._rotation=angle end
function P:set_range_color(first,last,color) self._range={first,last,color} end
local text=P.text
function P:text(cfg)
    local q=text(self,cfg); if type(cfg)=='table' then q._vertical=cfg.vertical end; return q
end
local color=P.color
function P:color() return color(self) or Color.white end
local function actor_color(r,g,b)
    local c=Color(r,g,b)
    getmetatable(c).__mul=function(a,n) return Color(a.a,a.r*n,a.g*n,a.b*n) end
    return c
end

local V={}; V.__index=V
function Vector3(x,y,z) return setmetatable({x=x or 0,y=y or 0,z=z or 0},V) end
function V.__add(a,b) return Vector3(a.x+b.x,a.y+b.y,a.z+b.z) end
function V.__mul(a,b) if type(a)=='number' then a,b=b,a end; return Vector3(a.x*b,a.y*b,a.z*b) end
function V:length() return math.sqrt(self.x*self.x+self.y*self.y+self.z*self.z) end
function V:angle(b) return math.deg(math.acos(math.clamp(mvector3.dot(self,b)/(self:length()*b:length()),-1,1))) end
function mvector3.set(a,b) a.x,a.y,a.z=b.x,b.y,b.z end
function mvector3.subtract(a,b) a.x,a.y,a.z=a.x-b.x,a.y-b.y,a.z-b.z end
function mvector3.add(a,b) a.x,a.y,a.z=a.x+b.x,a.y+b.y,a.z+b.z end
function mvector3.normalize(a) local n=a:length(); if n>0 then a.x,a.y,a.z=a.x/n,a.y/n,a.z/n end end
function mvector3.dot(a,b) return a.x*b.x+a.y*b.y+a.z*b.z end
function mvector3.distance_sq(a,b) return (a.x-b.x)^2+(a.y-b.y)^2+(a.z-b.z)^2 end
for _,k in ipairs({'x','y','z'}) do mvector3[k]=function(v) return v[k] end end
function mvector3.set_z(v,z) v.z=z end
mrotation={y=function(r,v) mvector3.set(v,r.forward) end,
    set_yaw_pitch_roll=function(r,y,p,b) r.y,r.p,r.b=y,p,b end}
math.X=Vector3(1,0,0); function math.sign(x) return x<0 and -1 or x>0 and 1 or 0 end
utf8.len=function(str) return #str:gsub('[\128-\191]','') end
print=function() end -- native GuiDataManager setup diagnostic
local cam={pos=Vector3(0,0,160),forward=Vector3(0,1,0)}; w.cam=cam; w.camera=true
managers.viewport={get_current_camera=function() return w.camera and cam or nil end,
    get_current_camera_position=function() return cam.pos end,get_current_camera_rotation=function() return cam end}
local engine={}; Overlay={gui=function() return engine end}
function engine:create_scaled_screen_workspace()
    local p=panel_double:new('ws'); local ws={panel=function() return p end,key=function(self) return self end}
    function ws:set_screen(width,height,x,y,screen_w)
        self.ox,self.oy,self.scale=x,y,screen_w/width; p:set_shape(0,0,width,height)
    end
    function ws:world_to_screen(camera,v)
        assert(camera==cam)
        if self==hud._saferect then w.safe_projections=w.safe_projections+1
        elseif self==hud._workspace then w.full_projections=w.full_projections+1 else error('wrong workspace') end
        local depth=math.abs(v.y-cam.pos.y); assert(depth>0)
        local focal=w.height/2
        return Vector3((w.width/2+(v.x-cam.pos.x)*focal/depth-self.ox)/self.scale,
            (w.height/2-(v.z-cam.pos.z)*focal/depth-self.oy)/self.scale,0)
    end
    return ws
end
local function attach(ws,p)
    local root=ws:panel(); root._children[p:name()]=p; p._parent=root; p:set_shape(0,0,root:w(),root:h())
end

HUDTeammate,HudIconsTweakData,ExperienceManager,IntimitateInteractionExt,BaseVehicleState={},{},{},{},{}
CriminalsManager=getmetatable(managers.criminals)
GameStateMachine,BaseNetworkHandler={},{}
BaseNetworkSession,NetworkPeer=getmetatable(s.session),getmetatable(s.helper)
ElementWaypoint=class({on_executed=function(_,unit) assert(unit); w.mission_calls=w.mission_calls+1 end})
PlayerBase.PLAYER_HUD=Idstring('guis/player_hud')
local localize=managers.localization.text
function managers.localization:text(key,...)
    if key=='hud_action_picking_lock' then return 'Crochetage' end
    if key=='fixture_marker' then return 'Rejoignez le point de rassemblement' end
    if key=='fixture_vehicle' then return 'Fourgon' end
    return localize(self,key,...)
end
local function network_sender(peer)
    return {protocol_at_index=function() return 'STEAM' end,ip_at_index=function() return peer end}
end
function w.setup(client,width,height)
    w.client,w.width,w.height=client,width,height
    Network.is_server=function() return not client end; Network.is_client=function() return client end
    local lp,remote=s.session:local_peer(),s.helper
    if client then lp._id,remote._id=3,1 end -- neither peer number identifies HUD slot 2
    lp._user_id,remote._user_id='local','remote'; remote._name='Éclaireur des archives'; remote._level=5
    s.session._peers={[lp:id()]=lp,[remote:id()]=remote}; s.session._peers_all=s.session._peers
    local me=s.pm:player_unit(); lp._unit=me; me.key=function() return 101 end
    local state={in_steelsight=function() return w.ads==true end}; me:movement().current_state=function() return state end
    s.pm.local_player=function() return me end
    local u={key=function() return 202 end}; remote._unit=u
    w.position=Vector3(-360,1200,0); w.head_height=160
    local mov={_unit=u,m_pos=function() return w.position end,m_head_pos=function() return w.position+Vector3(0,0,w.head_height) end,
        current_state_name=function() return w.driving and 'driving' or 'standard' end}
    u.movement=function() return mov end; u.base=function() return {is_husk_player=true,nick_name=function() return remote:name() end} end
    u.network=function() return {peer=function() return remote end} end
    local rec=managers.criminals:characters(); rec[1].peer_id,rec[1].unit=lp:id(),me; rec[2].peer_id,rec[2].unit=remote:id(),u
    w.mate=hud._teammate_panels[2]; w.mate._peer_id=remote:id()
    if not original then
        s.player.panel:set_shape(0,0,width,height); s.full.panel:set_shape(0,0,width,height)
        hud._hud.waypoints,hud._hud.name_labels={},{}; return
    end
    setmetatable(game_state_machine,{__index=GameStateMachine})
    UnitNetworkHandler._gamestate_filter=GameStateFilters; UnitNetworkHandler._verify_sender=BaseNetworkHandler._verify_sender
    UnitNetworkHandler._verify_gamestate=BaseNetworkHandler._verify_gamestate; w.sender=network_sender('remote'); w.unknown=network_sender('unknown')
    local safe={x=.032,y=.032,width=.936,height=.936}; local px={x=math.round(width*safe.x),y=math.round(height*safe.y),
        width=math.round(width*safe.width),height=math.round(height*safe.height)}
    managers.gui_data=GuiDataManager:new(engine,{x=width,y=height},px,safe,width/height)
    hud:_setup_workspaces(); attach(hud._saferect,s.player.panel); attach(hud._workspace,s.full.panel)
    hud._updators={}; hud:_init_player_hud_values()
    tweak_data.scale={hud_crosshair_offset_multiplier=1}; tweak_data.hud.medium_font='fonts/font_medium_mf'
    tweak_data.hud.small_font='fonts/font_small_mf'; tweak_data.hud.small_font_size=14
    tweak_data.hud.name_label_font_size=24; tweak_data.hud.default_font_size=32
    tweak_data.chat_colors={actor_color(.5,.8,1),actor_color(.9,.6,.2),actor_color(.5,1,.6)}
    tweak_data.screen_colors={pro_color=Color.white,infamy_color=Color.white}
    tweak_data.interaction.lockpick_locker={action_text_id='hud_action_picking_lock'}
    managers.experience=setmetatable({},{__index=ExperienceManager})
    -- Only the input atlas rectangles are fixture data; the icon lookup and HUD entries are native.
    tweak_data.hud_icons=setmetatable({pd2_goto={texture='guis/textures/pd2/pd2_waypoints',texture_rect={0,64,32,32}},
        wp_arrow={texture='guis/textures/pd2/pd2_waypoints',texture_rect={0,96,32,15}},
        pd2_defend={texture='guis/textures/pd2/pd2_waypoints',texture_rect={160,64,32,32}}},{__index=HudIconsTweakData})
    w.mate._id,w.mate._main_player=2,false
    w.mate._panel=s.player.panel:panel({name='2',x=0,y=s.player.panel:h()-52,w=52,h=52})
    local pp=w.mate._panel:panel({name='player',w=52,h=52})
    w.mate._player_panel=pp; pp:panel({name='radial_health_panel',w=48,h=48})
    local ip=pp:panel({name='interact_panel',w=52,h=52,visible=false})
    w.mate._interact=CircleBitmapGuiObject:new(ip,{radius=22,layer=0,use_bg=true,color=Color.white}); w.mate._interact:set_position(4,4)
    -- Count the dispatch outside the writer, like a SuperBLT hook. Both
    -- stock and mod still receive the original HUDManager relay exactly once.
    local writer=HUDTeammate.teammate_progress
    setmetatable(w.mate,{__index=HUDTeammate})
    function HUDTeammate:teammate_progress(...)
        w.relay=w.relay+1; return writer(self,...)
    end
    function Hooks:GetFunction(c,k)
        if c==HUDTeammate and k=='teammate_progress' then return writer end
        return c[k]
    end
    function Hooks:OverrideFunction(c,k,fn)
        assert(c==HUDTeammate and k=='teammate_progress')
        writer=fn
    end
    w.element=setmetatable({_id=41,_values={enabled=true,icon='pd2_goto',text_id='fixture_marker',
        position=Vector3(360,1200,360)}},ElementWaypoint)
end

-- Unit, locator and extension scheduler boundaries: leave ownership of _icon_pos to WaypointExt.
function w.create_prop()
    local rot={yaw=function() return 0 end,pitch=function() return 0 end,roll=function() return 0 end}
    w.locator=Vector3(300,1000,220); local locator={position=function() return w.locator end,rotation=function() return rot end}
    local u={key=function() return 73 end,position=function() return Vector3(-800,2400,0) end,
        get_object=function(_,id) assert(id==Idstring('sign')); return locator end,
        set_extension_update_enabled=function(_,id,on) assert(id==Idstring('waypoint')); w.extension_on=on end}
    w.ext=WaypointExt:new(u); w.ext:add_waypoint('pd2_defend',80,'sign',nil,true)
end

function w.create_vehicle()
    w.vehicle_pos=Vector3(480,1500,0)
    local data,driving={},{hud_label_offset=260,_tweak_data={name_id='fixture_vehicle'}}
    local u={position=function() return w.vehicle_pos end,vehicle_driving=function() return driving end,
        unit_data=function() return data end}
    w.vehicle=setmetatable({_unit=u},{__index=BaseVehicleState}); w.vehicle:create_name_hud()
    w.vehicle_label=assert(hud:_get_name_label(data.name_label_id))
end

function w.step(dt)
    s.time=s.time+dt
    if w.extension_on then w.ext:update(s.time,dt) end
    notice_gui.advance(dt); hud:update(s.time,dt)
end
