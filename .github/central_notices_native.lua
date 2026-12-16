-- Playing client. Data at package/localization/audio/network boundaries is a
-- test input; the two native renderers and their scheduling policies are not.
local s,g=scene,notice_gui
local hud,session=s.hud,s.session
local n={sound={},voice={},sent={}}
notices=n
local P=getmetatable(panel_double).__index
function P:gradient(cfg) local p=self:rect(cfg); p._kind='gradient'; return p end
local lp,remote=session:local_peer(),s.helper
lp._id,remote._id=2,1
session._peers_all={[1]=remote,[2]=lp}; session._peers=session._peers_all
lp._user_id,remote._user_id='local-fixture','remote-fixture'
local records=managers.criminals:characters(); records[1].peer_id,records[2].peer_id=lp:id(),remote:id()
hud._teammate_panels[2]._peer_id=remote:id()
local unit=s.pm:player_unit(); unit.key=function() return 101 end; lp._unit=unit
remote._unit={key=function() return 201 end,base=function() return {nick_name=function() return remote:name() end} end}
records[1].unit,records[2].unit=unit,remote:unit()
Network.is_client=function() return true end; Network.is_server=function() return false end
NetworkPeer,BaseNetworkSession=getmetatable(lp),getmetatable(session)
GameStateMachine,BaseNetworkHandler,Setup={},{},{}
setmetatable(game_state_machine,{__index=GameStateMachine}); game_state_machine.end_update=function() end -- no state change in play
setup=setmetatable({_end_frame_clbks={}},{__index=Setup})
function n.sender(id)
    return {protocol_at_index=function(_,i) assert(i==0); return 'STEAM' end,
        ip_at_index=function(_,i) assert(i==0); return id end}
end
function session:send_to_peers_synched(msg,id) assert(msg=='sync_show_hint'); n.sent[#n.sent+1]=id end
hud._sound_source={post_event=function(_,event) n.sound[#n.sound+1]=event end}
managers.dialog={queue_narrator_dialog=function(_,id) n.voice[#n.voice+1]=id end}
local translations={notice_gate='Rejoignez le poste de contrôle avant la fin du compte à rebours',
    notice_done='Accès autorisé', notice_remote='Suivez le signal', notice_press='Activez le panneau avec '}
local localize=managers.localization.text
function managers.localization:text(id,params)
    if id=='notice_press' then return translations[id]..assert(params.BTN_INTERACT) end
    return translations[id] or localize(self,id,params)
end
function managers.localization:btn_macro(id) return id=='interact' and '[F]' or id end
function n.original()
    UnitNetworkHandler._gamestate_filter=GameStateFilters; UnitNetworkHandler._verify_gamestate=BaseNetworkHandler._verify_gamestate
    UnitNetworkHandler._verify_sender=BaseNetworkHandler._verify_sender
    Global=Global or {}; Global.hint_manager={hints={}}
    managers.hint=HintManager:new()
    managers.hint:_parse_hint({id='press',text_id='notice_press',event='hint_press',trigger_times=2})
    managers.hint:_parse_hint({id='remote',text_id='notice_remote',event='hint_remote',sync=true})
    managers.action_messaging=setmetatable({_messages={}},ActionMessagingManager)
    managers.action_messaging:_parse_message({id='gate',text_id='notice_gate',event='gate',dialog_id='gate_voice'})
    managers.action_messaging:_parse_message({id='done',text_id='notice_done',event='done'})
    hud:_create_present_panel(); hud:_create_hint()
    n.box=hud._hud_presenter._bg_box
end
function n.portable()
    -- Populated snapshots, not a local reimplementation of scheduling or animation.
    local p=s.player.panel:panel({name='present_panel',visible=false}); n.box=p:panel({name='box',w=420,h=68})
    n.box:set_center_x(p:center_x()); n.box:set_center_y(p:h()/5)
    n.box:text({name='title',text='ALPHA:',x=8,y=5,w=140,h=24}); n.box:text({name='text',text='ACCÈS AUTORISÉ',x=8,y=34,w=240,h=24})
    local h=s.player.panel:panel({name='hint_panel',visible=false,h=30}); h:set_center_y(p:h()/3.2)
    local clip=h:panel({name='clip_panel'}); clip:set_w(350); clip:set_center_x(h:center_x())
    clip:text({name='hint_text',text='ACTIVEZ LE PANNEAU AVEC [F]'})
end
function n.remember()
    n.present,n.hint=assert(g.present_panel),assert(g.hint_panel)
    n.title,n.body=assert(n.box:child('title')),assert(n.box:child('text'))
    n.clip=assert(n.hint:child('clip_panel')); n.tip=assert(n.clip:child('hint_text'))
    n.msg_owner,n.hint_owner=hud._hud_presenter,hud._hud_hint
end
function n.action(id) managers.action_messaging:show_message(id,remote:unit()) end
function n.sync_hint(sender) s.rpc:sync_show_hint('remote',n.sender(sender)) end
function n.end_frame() setup:end_update(s.time,0) end
function n.tick(drain)
    local dt=.125; s.time=s.time+dt; g.advance(dt); hud:update(s.time,dt)
    if n.msg_owner and drain~=false then n.end_frame() end
end
function n.ticks(num) for _=1,num do n.tick() end end
function n.until_deferred()
    for _=1,96 do
        n.tick(false)
        if #setup._end_frame_clbks>0 then return end
        n.end_frame()
    end
    error('native presenter did not schedule its next item at end of frame')
end
function n.snapshot()
    assert(s.player.panel:child('present_panel')==n.present and s.player.panel:child('hint_panel')==n.hint)
    assert(n.box:parent()==n.present and n.box:child('title')==n.title and n.box:child('text')==n.body)
    assert(n.clip:parent()==n.hint and n.hint:child('clip_panel')==n.clip and n.clip:child('hint_text')==n.tip)
    assert(hud._hud_presenter==n.msg_owner and (not n.msg_owner or n.msg_owner._bg_box==n.box))
    assert(hud._hud_hint==n.hint_owner and (not n.hint_owner or n.hint_owner._hint_panel==n.hint))
    return {present=g.visible(n.present),hint=g.visible(n.hint),title=n.title:text(),body=n.body:text(),tip=n.tip:text(),
        title_vis=g.visible(n.title),body_vis=g.visible(n.body),body_copies=g.count(n.body:text()),
        width=n.box:w(),height=n.box:h(),clip=n.clip:w(),
        title_alpha=n.title:alpha(),tip_alpha=n.tip:alpha(),pending=#setup._end_frame_clbks,
        queue=n.msg_owner and #(n.msg_owner._present_queue or {}),presenting=n.msg_owner and n.msg_owner._presenting,
        sounds=table.concat(n.sound,','),voice=table.concat(n.voice,','),sent=table.concat(n.sent,','),
        titles=g.count('ALPHA:'),gates=g.count(utf8.to_upper(translations.notice_gate)),
        follows=g.count('MESSAGE SANS TITRE'),done=g.count(utf8.to_upper(translations.notice_done)),
        presses=g.count(utf8.to_upper(translations.notice_press..'[F]')),remote=g.count(utf8.to_upper(translations.notice_remote)),
        trigger=managers.hint and managers.hint:hint('press').trigger_count,
        received=managers.hint and managers.hint:hint('remote').trigger_count}
end

local function bounds(p)
    local x,y=p:x(),p:y(); local ancestor=p:parent()
    while ancestor do x=x+ancestor:x(); y=y+ancestor:y(); ancestor=ancestor:parent() end
    return x,y,x+p:w(),y+p:h()
end
local function overlaps(p,x,y,r,b)
    local a,t,d,z=bounds(p); return a<r and x<d and t<b and y<z
end
function n.assert_layout()
    -- Compare ink-bearing leaves in one saferect, not the transparent canvases.
    local x,y,r,b=bounds(n.box); local a,t,d,z=bounds(n.clip)
    assert(g.visible(n.body) and g.visible(n.tip) and x>=0 and y>=0 and r<=s.player.panel:w() and b<=t)
    assert(a>=0 and d<=s.player.panel:w() and z<=s.player.panel:h())
    for _,p in ipairs({n.title,n.body,n.tip}) do
        local _,_,width,height=p:text_rect()
        assert(width>0 and height>0 and width<=p:w() and height<=p:h() and p:alpha()==1)
    end
    assert(n.clip:w()==n.tip:w() and n.clip:w()>0 and n.box:w()>=n.body:w()+16)
    local function scan(p)
        if not alive(p) or not p:visible() or p:alpha()<=0 then return end
        if p._kind~='panel' and p:w()>0 and p:h()>0 and (p._kind~='text' or p:text()~='') then
            assert(not overlaps(p,x,y,r,b) and not overlaps(p,a,t,d,z),'owned content covers a central notice: '..p:name())
        end
        for _,q in pairs(p:children()) do scan(q) end
    end
    if kyohud.hud.runtime then
        scan(kyohud.hud.runtime._root_panel); scan(notice_gui.combat())
        assert(g.count_in(notice_gui.combat(),'Patrouille')==1,'no visible combat feed during coexistence')
    end
end
