-- Desktop heist inputs. The checkout, not this host, chooses the receivers,
-- edits/sends messages, switches input owner and animates the output.
local original=...
local s,g,hud=scene,notice_gui,scene.hud
local session,peer=s.session,s.helper
local function noop() end
local function no() return false end
core={module=noop,import=noop}; CoreClass={class=class} -- run the native CoreInput module with its local key IDs
Setup,GameStateMachine,MenuManager,MenuCallbackHandler={},{},{},{}
BaseNetworkHandler,ExperienceManager,HudIconsTweakData={},{},{}
ConnectionNetworkHandler=setmetatable({},{__index=BaseNetworkHandler})
NetworkPeer,BaseNetworkSession=getmetatable(peer),getmetatable(session)
IngameAccessCamera={GUI_SAFERECT=Idstring('guis/access_camera_saferect')}
-- Decorative scrollbar borders only. The scroll geometry, arrows and visibility are HUDChat's.
BoxGuiObject={new=function() return {create_sides=noop} end}
-- Empty virtual filesystem for ky_options' settings and menu-definition reads. No menu is opened in play.
SavePath='fixture-memory:/'
io.open=function(_,mode) assert(mode=='r','unexpected file write'); return nil end
os.rename=function(src,dst) assert(src:sub(1,#SavePath)==SavePath and dst:sub(1,#SavePath)==SavePath); return nil end
Application.editor=no; print=noop -- suppress native RPC and GUI setup diagnostics
Global=Global or {}; Global.game_settings={single_player=false}
managers.menu=setmetatable({active_menu=no},{__index=MenuManager})
managers.network.account={username=function() return 'Local account, not the peer name' end}
managers.experience=setmetatable({},{__index=ExperienceManager})
local localize=managers.localization.text
function managers.localization:text(k,...) if k=='debug_chat_say' then return 'Dire :' end; return localize(self,k,...) end
tweak_data.menu.pd2_small_font,tweak_data.menu.pd2_small_font_size='fonts/font_small_mf',20
tweak_data.infamy={icon_rank_step=100,infamy_icons={{hud_icon='infamy_icon_1'}}}
tweak_data.hud_icons=setmetatable({scrollbar_arrow={texture='guis/textures/pd2/scrollbar_arrows',texture_rect={1,1,9,10}},
    scrollbar={texture='guis/textures/scroll_items',texture_rect={30,0,15,32}},
    infamy_icon_1={texture='guis/textures/pd2/infamous_symbol',texture_rect={32,4,16,16}}},{__index=HudIconsTweakData})
tweak_data.chat_colors={Color(.4,.7,1),Color(1,.7,.3),Color(.6,1,.6)}
-- This heist has no world marker events. Keep the HUD update and all its installed hooks callable.
hud._updators={}; HUDManager._update_name_labels=noop; HUDManager._update_waypoints=noop
setup=setmetatable({},{__index=Setup})
local controller={active=true,set_controller_enabled=function(self,v) self.active=v end}
setmetatable(game_state_machine,{__index=GameStateMachine}); game_state_machine._controller_enabled_count=1
game_state_machine.current_state=function() return controller end

local function attach(ws,p)
    local root=ws:panel(); root._children[p:name()]=p; p._parent=root; p:set_shape(0,0,root:w(),root:h())
end
function c.setup(width,height,client)
    c.width,c.height=width,height
    if original then
        local safe={x=.032,y=.032,width=.936,height=.936}; local px={x=math.round(width*safe.x),y=math.round(height*safe.y),
            width=math.round(width*safe.width),height=math.round(height*safe.height)}
        managers.gui_data=GuiDataManager:new(Overlay:gui(),{x=width,y=height},px,safe,width/height)
        hud:_setup_workspaces(); hud._chatinput_changed_callback_handler=CallbackEventHandler:new()
        managers.chat=ChatManager:new()
    else
        hud._saferect=Overlay:gui():create_scaled_screen_workspace(); hud._saferect:set_screen(width,height,0,0,width)
        hud._workspace=Overlay:gui():create_scaled_screen_workspace(); hud._workspace:set_screen(width,height,0,0,width)
    end
    attach(hud._saferect,s.player.panel); attach(hud._workspace,s.full.panel)
    -- The stock desktop factory registers a SECOND HUDChat. Access-camera HUD is hidden in ordinary play.
    c.access=hud._saferect:panel():panel({name='access_camera',w=s.player.panel:w(),h=s.player.panel:h(),visible=false})
    c.access._script={panel=c.access}; hud._component_map[IngameAccessCamera.GUI_SAFERECT:key()]={panel=c.access}
    hud._chat_focus=false
    local lp=session:local_peer(); lp._name,peer._name='Gant','Éclaireur'
    lp._user_id,peer._user_id='local','remote'; lp._id,peer._id=client and 3 or 1,client and 1 or 2
    Network.is_client=function() return client end; Network.is_server=function() return not client end
    session._peers={[peer:id()]=peer}; session._peers_all={[lp:id()]=lp,[peer:id()]=peer}
    local roster=managers.criminals:characters(); roster[1].peer_id,roster[2].peer_id=lp:id(),peer:id()
    hud._teammate_panels[2]._peer_id=peer:id(); peer._ip_verified=true
    function peer:send(rpc,channel,body) c.wire[#c.wire+1]=table.concat({self:id(),rpc,channel,body},':') end
end
function c.mount()
    if original then
        hud:_create_hud_chat(); game_state_machine:init_finilize()
    else
        -- Source-free smoke test: two fixed surfaces; NOT a second implementation of chat or focus.
        local p=s.player.panel:panel({name='chat_panel',y=s.player.panel:h()-612,w=500,h=500})
        local out=p:panel({name='output_panel',x=13,y=455,w=300,h=21})
        local scroll=out:panel({name='scroll_panel',w=300,h=21})
        local line=scroll:text({text='Éclaireur: '..first,w=300,h=20,font_size=20})
        local input=p:panel({name='input_panel',y=476,w=500,h=24,alpha=0}); input:text({name='input_text',text=''})
        hud._hud_chat_ingame={_hud_panel=s.player.panel,_ws=hud._saferect,_panel=p,_input_panel=input,_lines={{line}}}
        hud._hud_chat=hud._hud_chat_ingame
    end
    c.chat=hud._hud_chat
end
function c.output() return c.chat._panel:child('output_panel') end
function c.receive(text,user,channel)
    local rpc={protocol_at_index=function(_,i) assert(i==0); return 'STEAM' end,
        ip_at_index=function(_,i) assert(i==0); return user or 'remote' end}
    ConnectionNetworkHandler:send_chat_message(channel or ChatManager.GAME,text,rpc)
end
-- Deliver to the handlers *actually bound* to the connected workspace, never call HUDChat:enter_text directly.
function c.key(name,text)
    local p=c.chat._input_panel; assert(c.chat._ws.keyboard==Input:keyboard(),'keyboard disconnected')
    assert(p.on_key_press)(p,Idstring(name))
    if text then assert(p.on_enter_text)(p,text) end
    if p.on_key_release then p.on_key_release(p,Idstring(name)) end -- Enter/Esc unbind synchronously
end
function c.type_text(text)
    for ch in text:gmatch('[%z\1-\127\194-\244][\128-\191]*') do c.key(ch:lower(),ch) end
end
-- Same combat stimulus in each VM; stock has no KyoHUD killfeed. Publish a new
-- event during long holds rather than changing the mod's clock or extending a kill.
function c.combat_event() if kyohud.hud.runtime then kyohud:add_kill('Patrouille',5,false) end end
function c.step(dt)
    s.time=s.time+dt; g.advance(dt); hud:update(s.time,dt)
    if original then setup:end_frame(s.time,dt) end
end

local function attached(p,parent) return alive(p) and p:parent()==parent and parent:child(p:name())==p end
local function same_color(a,b) return a and b and a.r==b.r and a.g==b.g and a.b==b.b and a.a==b.a end
local function history(chat)
    local texts={}; for i,row in ipairs(chat._lines) do texts[i]=row[1]:text() end; return table.concat(texts,'\n')
end
function c.snapshot(measure_overlap)
    local chat=c.chat; local panel,input,out=chat._panel,chat._input_panel,c.output()
    local scroll,edit=out:child('scroll_panel'),input:child('input_text')
    assert(chat==hud._hud_chat and chat==hud._hud_chat_ingame and chat._ws==hud._saferect)
    assert(attached(panel,s.player.panel) and attached(input,panel) and attached(out,panel) and attached(scroll,out))
    local top,bottom=out:world_y(),out:world_y()+out:h(); local previous,shown,targets,known,lines=nil,{},{},{},{}
    local t={history=history(chat),input_alpha=input:alpha(),output_alpha=out:alpha(),output_h=out:h(),draft=edit:text(),
        keyboard=chat._ws.keyboard~=nil,press=input.on_key_press~=nil,release=input.on_key_release~=nil,
        text_event=input.on_enter_text~=nil,manager_focus=hud._chat_focus,focus=not not chat._focus,layer=panel:layer(),
        control=controller.active,extra=0,wire=table.concat(c.wire,'\n')}
    for _,row in ipairs(chat._lines) do
        local line,icon=row[1],row[2]; local caption=line:text(); assert(attached(line,scroll))
        known[caption]=true; known[assert(caption:match('^.-: (.*)$'))]=true; lines[line]=true
        if previous then assert(previous:world_y()+previous:h()<=line:world_y(),'history order or row overlap') end
        previous=line
        local _,_,w,h=line:text_rect(); t.last_rows,t.last_h=line:number_of_lines(),line:h()
        assert(w>0 and w<=line:w() and h<=line:h() and line:right()<=out:w(),'clipped chat text')
        if original then
            local name=caption:match('^(.-): '); local author=name==peer:name() and peer or session:local_peer()
            local split=utf8.len(name)+1; local prefix,body=line._ranges[0],line._ranges[split]
            assert(prefix[1]==split and same_color(prefix[2],tweak_data.chat_colors[author:id()]),'sender colour lost')
            assert(body[1]==utf8.len(caption) and same_color(body[2],Color.white),'body colour lost')
            assert((icon~=nil)==(author:rank()>0) and (not icon or attached(icon,scroll) and icon:right()<=line:left()))
        end
        local ink=c.ink(line)
        if ink and ink[2]<bottom and ink[4]>top then
            shown[#shown+1]=caption; ink[2],ink[4]=math.max(top,ink[2]),math.min(bottom,ink[4]); targets[#targets+1]=ink
        end
    end
    t.shown=table.concat(shown,'\n')
    if original then
        local access=hud._hud_chat_access
        assert(access~=chat and attached(access._panel,c.access) and not g.visible(access._panel))
        local receivers=assert(managers.chat._receivers[ChatManager.GAME]); t.receivers=#receivers
        assert(receivers[1]==chat and receivers[2]==access); t.access_history=history(access)
        t.focus=not not chat:input_focus(); t.manager_focus=hud:chat_focus()
        local a,b=edit:selection(); assert(a==b,'unexpected selection in the draft'); t.selection=b
        t.up=g.visible(panel:child('scroll_up_indicator_arrow')); t.down=g.visible(panel:child('scroll_down_indicator_arrow'))
        assert(controller.active==game_state_machine:is_controller_enabled())
        for _,p in ipairs({input:child('say'),edit,input:child('caret')}) do
            local ink=c.ink(p); if ink then targets[#targets+1]=ink end
        end
    end
    -- Search every workspace, not merely _lines or the native scroll panel. Exclude
    -- retained native lines (including scrolled history) and the genuine editing field.
    for _,ws in ipairs(c.workspaces) do c.walk(ws:panel(),function(p)
        if p._kind=='text' and p~=edit and not lines[p] and known[p:text()] then t.extra=t.extra+1 end
    end) end
    for _,r in ipairs(targets) do
        local ws=hud._saferect
        assert(ws.x+r[1]*ws.scale>=0 and ws.y+r[2]*ws.scale>=0 and ws.x+r[3]*ws.scale<=c.width
            and ws.y+r[4]*ws.scale<=c.height,'chat ink outside screen')
    end
    if measure_overlap then t.clear,t.buff_overlap=true,false end
    local function clear(p)
        local ink=c.ink(p); for _,r in ipairs(targets) do
            if c.intersects(ink,r) then
                -- A fixed buff may cross chat by design. Match only leaves
                -- belonging to the actual retained cell or its timed frame.
                local v=kyohud._buff_views
                if v and kyohud._placement and kyohud._placement.fixed_buffs then
                    for i=1,v.count do
                        local frame=v.timed[i]
                        if p:parent()==v[i].panel or frame and p:parent()==frame.panel then
                            t.buff_overlap=true
                            return
                        end
                    end
                end
                assert(measure_overlap==true,p:name()..' overlaps chat')
                t.clear=false
            end
        end
    end
    if kyohud.hud.runtime then c.walk(kyohud.hud.runtime._root_panel,clear); c.walk(notice_gui.combat(),clear) end
    return t
end
