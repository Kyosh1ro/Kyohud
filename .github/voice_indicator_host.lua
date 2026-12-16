-- Test host only: sample the Steam boundary, not the microphone or a voice codec.
-- The optional checkout owns the clock window, peer lookup, menu gate and slot writer.
local original=...
local s,g,hud=scene,notice_gui,scene.hud
local session,remote=s.session,s.helper
local function noop() end
local function no() return false end
v={playing={},foreign={}}
NetworkManager,Manager,Renderer,MenuCallbackHandler,HudIconsTweakData={},{},{},{},{}
MenuManager=setmetatable({},{__index=Manager}); MenuLobbyRenderer=setmetatable({},{__index=Renderer})
NetworkPeer,BaseNetworkSession,CriminalsManager=getmetatable(remote),getmetatable(session),getmetatable(managers.criminals)
HUDMissionBriefing=class()
managers.menu=setmetatable({_registered_menus={}},{__index=MenuManager})
local net=managers.network
setmetatable(net,{__index=NetworkManager}); if original then net.session=nil end
session.update=noop
Global=Global or {}; Global.game_settings={single_player=false}; print=noop
-- ky_options sees no prior save and does not read or write the user's files.
SavePath='fixture-memory:/'
io.open=function(_,mode) assert(mode=='r','unexpected file write'); return nil end
os.rename=function(a,b) assert(a:sub(1,#SavePath)==SavePath and b:sub(1,#SavePath)==SavePath); return nil end
hud._updators={}; HUDManager._update_waypoints=noop; HUDManager._update_name_labels=noop

local handler={}
function handler:update() end
function handler:get_voice_receivers_playing() v.reads=v.reads+1; return v.playing end
function handler:mute_voice_receiver(id,muted) table.insert(v.audio,'mute:'..id..(muted and '+' or '-')) end
for method,event in pairs({open='open',start_recording='start',stop_recording='stop',close='close'}) do
    handler[method]=function() table.insert(v.audio,event) end
end
Steam={voip_handler=function() return handler end}
function v.sample(id,playing) v.playing[id]=playing end
function v.mute(muted)
    MenuCallbackHandler:mute_player({parameters=function() return {peer=remote} end,
        value=function() return muted and 'on' or 'off' end})
end

-- Only the workspaces and backdrop decorations are doubled; the original factory
-- builds its four real slots before HUDMissionBriefing:init's no-active-job return.
IngameWaitingForPlayersState={GUI_FULLSCREEN=Idstring('guis/waiting_fullscreen')}
v.screen=panel_double:new('briefing_workspace'); v.screen:set_shape(0,0,1280,720); v.screen:hide()
v.screen._script={panel=v.screen}
hud._component_map[IngameWaitingForPlayersState.GUI_FULLSCREEN:key()]={panel=v.screen}
hud._workspaces={overlay={fullscreen_workspace={panel=function() return v.screen end}}}
MenuBackdropGUI=class()
function MenuBackdropGUI:init(ws) self.root=ws:panel() end
function MenuBackdropGUI:get_new_background_layer() return self.root:panel({w=self.root:w(),h=self.root:h()}) end
MenuBackdropGUI.get_new_foreground_layer=MenuBackdropGUI.get_new_background_layer
MenuBackdropGUI.create_black_borders=noop; MenuBackdropGUI.set_panel_to_saferect=noop; BoxGuiObject={new=noop}
managers.job={has_active_job=no,interupt_stage=no}
tweak_data.menu.pd2_small_font,tweak_data.menu.pd2_small_font_size='fonts/font_small_mf',20
tweak_data.gui={LONGEST_CHAR_NAME='JOHN WICK'}; tweak_data.screen_colors={text=Color.white}; tweak_data.max_players=4
tweak_data.chat_colors={Color(.4,.7,1),Color(1,.7,.3),Color(.6,1,.6),Color(1,.5,.5)}
local icon={texture='guis/textures/hud_icons',texture_rect={240,288,16,16}}
local crop=table.concat(icon.texture_rect,',')
tweak_data.hud_icons=setmetatable({mugshot_talk=icon},{__index=HudIconsTweakData})
local P=getmetatable(panel_double).__index
function P:gradient(cfg) local p=self:rect(cfg); p._kind='gradient'; return p end
function P:texture_width() return self:w() end -- decor: the briefing's mirrored detection rings only
function P:texture_height() return self:h() end
function P:set_texture_rect(...) self._texture_rect={...} end

local function observe(cls,key,record)
    local fn=assert(cls[key]); cls[key]=function(self,...) record(...); return fn(self,...) end
end
local function flag(active) return active and '+' or '-' end
function v.configure(client,ptt,enabled)
    local lp=session:local_peer(); local second=NetworkPeer:new(4,'Bravo',7,0,nil)
    v.a,v.b=client and 1 or 2,second:id()
    lp._id,remote._id,remote._user_id=client and 3 or 1,v.a,'remote-player'
    Network.is_client=function() return client end; Network.is_server=function() return not client end
    session._peers={[v.a]=remote,[v.b]=second}; session._peers_all={[lp:id()]=lp,[v.a]=remote,[v.b]=second}
    v.roster=managers.criminals:characters(); v.roster[1].peer_id=lp:id()
    v.roster[2].peer_id,v.roster[2].data.mugshot_id=v.a,51
    v.roster[3].peer_id,v.roster[3].data.ai,v.roster[3].data.mugshot_id=v.b,false,83
    hud._teammate_panels[2]._peer_id=v.a; hud._teammate_panels[1]._ai=false; hud._teammate_panels[1]._peer_id=v.b
    local settings={push_to_talk=ptt,voice_chat=enabled}; managers.user={get_setting=function(_,key) return settings[key] end}
    v.renderer=setmetatable({_open=false},{__index=MenuLobbyRenderer}); managers.menu._registered_menus.kit_menu={renderer=v.renderer}
    if original then
        observe(MenuManager,'set_slot_voice',function(peer,id,active)
            assert(peer==session:peer(id)); table.insert(v.events,'menu:'..id..flag(active)) end)
        observe(HUDManager,'set_mugshot_voice',function(id,active) table.insert(v.events,'mug:'..tostring(id)..flag(active)) end)
    end
end
function v.mount()
    v.audio={}
    if original then
        hud:setup_mission_briefing_hud(); v.ready=hud._hud_mission_briefing._ready_slot_panel
        managers.chat=ChatManager:new()
        net.voice_chat=NetworkVoiceChatSTEAM:new(); net.voice_chat:open()
    else
        -- No imitation of the game's activity detector, menu gate or input callbacks.
        v.ready=v.screen:panel({name='player_slot_panel'})
        for id=1,4 do v.ready:panel({name='slot_'..id}):bitmap({name='voice',visible=false,w=16,h=16,
            texture=icon.texture,texture_rect=icon.texture_rect}) end
    end
    v.opening=table.concat(v.audio,' ')
end
function v.slot(id) return assert(assert(v.ready:child('slot_'..id)):child('voice')) end
function v.kit(open) v.renderer._open=open; v.screen:set_visible(open) end
function v.draw(at) local dt=at-s.time; s.time=at; g.advance(dt); hud:update(at,dt) end
function v.begin_frame(at)
    assert(at>s.time); s.time=at; v.started=true; v.audio,v.events,v.writes,v.ops,v.reads={},{},{},{},0
end
function v.frame(dt)
    if original then net:update(s.time,dt) end
    g.advance(dt); hud:update(s.time,dt)
end

-- Watch the actual briefing objects even while their workspace is hidden. Attribute
-- *calls*, not just final visibility, so restoring the prior value is not a pass.
local function in_briefing(p) while p do if p==v.screen then return true end; p=p:parent() end end
local mutator={panel=true,bitmap=true,polygon=true,rect=true,text=true,textbox=true,remove=true,clear=true,
    show=true,hide=true,animate=true,stop=true,add_triangles=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (mutator[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            if in_briefing(p) and (method~='text' or type(arg)=='table') then
                if s.writer then table.insert(v.foreign,s.writer..':'..p:name()..':'..method) end
                if v.started then table.insert(v.ops,p:name()..':'..method) end -- includes untagged method wrappers
                if v.started and method=='set_visible' and p:name()=='voice' then
                    table.insert(v.writes,assert(p:parent():name():match('^slot_(%d+)$'))..flag(arg))
                end
            end
            return fn(p,arg,...)
        end
    end
end
function v.snapshot()
    local requested,visible={},{}
    for id=1,4 do
        local p=v.slot(id); assert(p:texture_name()==icon.texture and table.concat(p._texture_rect,',')==crop)
        assert(p:parent():parent()==v.ready and alive(p) and p:w()==16 and p:h()==16)
        if p:visible() then requested[#requested+1]=id end; if g.visible(p) then visible[#visible+1]=id end
    end
    return {requested=table.concat(requested,','),visible=table.concat(visible,','),events=table.concat(v.events,' '),
        writes=table.concat(v.writes,' '),reads=v.reads,opening=v.opening,audio=table.concat(v.audio,' '),
        briefing_ops=table.concat(v.ops,' '),peer_muted=original and not not remote:is_muted() or false,
        enabled=original and net.voice_chat:enabled() or false}
end

-- Compare gameplay to its own silent twin, not to an empty stock tree. Include
-- unnamed and off-card primitives; ignore allocation IDs and child enumeration order.
function v.gameplay_ink()
    local out,badges={},0
    local function walk(p,key,x,y,alpha,layer)
        if not alive(p) or not p:visible() or p:alpha()<=0 then return end
        x,y,alpha,layer=x+p:x(),y+p:y(),alpha*p:alpha(),layer+p:layer()
        if p._kind~='panel' then
            local tex=p:texture_name(); if type(tex)=='table' then tex=tex:key() end
            local rect=table.concat(p._texture_rect or {},',')
            if p._kind=='bitmap' and tex==icon.texture and rect==crop then badges=badges+1 end
            local c=p:color() or Color.white
            out[#out+1]=table.concat({key,p._kind,p._kind=='text' and p:text() or '',tex or '',
                rect,x,y,p:w(),p:h(),layer,alpha,c.r,c.g,c.b},'|')
        end
        for _,q in pairs(p:children()) do walk(q,key,x,y,alpha,layer) end
    end
    for id,screen in pairs(hud._component_map) do
        if screen.panel~=v.screen then walk(screen.panel,id,0,0,1,0) end
    end
    return out,badges
end
