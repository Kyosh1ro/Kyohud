-- Desktop test host. The game owns notification creation, FIFO and coroutines;
-- only the Diesel GUI, catalog, clock and platform/account boundaries are doubles.
local original=... -- Only source-free hosts supply the fixed popup surface below.
local s,g,n=scene,notice_gui,notices
local a={opened=0,closed=0,events={},writes={},native={},mission={},errors={},signed=true}
popups=a
local P=getmetatable(panel_double).__index
local function root(p) while p:parent() do p=p:parent() end; return p end
local function world(p)
    local x,y=0,0
    while p do x=x+p:x(); y=y+p:y(); p=p:parent() end
    return x,y
end
P.root=root; P.world_position=world; P.left=P.x; P.top=P.y; P.width=P.w; P.set_width=P.set_w
P.lefttop=function(p) return p:x(),p:y() end; P.set_lefttop=P.set_position
P.rightbottom=function(p) return p:right(),p:bottom() end
P.move=function(p,x,y) p:set_position(p:x()+x,p:y()+y) end
P.set_size=function(p,w,h) p:set_shape(p:x(),p:y(),w,h) end
P.grow=function(p,w,h) p:set_size(p:w()+w,p:h()+h) end
P.shape=function(p) return p:x(),p:y(),p:w(),p:h() end
P.set_world_position=function(p,x,y) local l,t=world(p:parent()); p:set_position(x-l,y-t) end
P.word_wrap=function(p) return p._word_wrap==true end; P.wrap=function(p) return p._wrap==true end
local function popup(p) return root(p)._popup_id end
local text,bitmap,measure=P.text,P.bitmap,P.text_rect
function P:text(cfg)
    local p=text(self,cfg)
    if type(cfg)=='table' and popup(self) then p._word_wrap,p._wrap=cfg.word_wrap,cfg.wrap end
    return p
end
function P:bitmap(cfg)
    local p=bitmap(self,cfg)
    if popup(self) and not cfg.w and not cfg.h then
        local r=cfg.texture_rect; p:set_size(r and r[3] or 16,r and r[4] or 16)
    end
    return p
end
function P:text_rect()
    if not popup(self) then return measure(self) end
    -- Monospace font metrics, not Diesel pixels. Only a wrapping text may break at spaces.
    local size=self:font_size(); local step=size/2
    local function width(str) return #str:gsub('[\128-\191]','')*step end
    local w,h=width(self:text()),size
    if self:word_wrap() then
        local line,maximum=0,0
        for word in self:text():gmatch('%S+') do
            local next_w=width(word); local joined=line==0 and next_w or line+step+next_w
            if line>0 and joined>self:w() then maximum=math.max(maximum,line); line=next_w; h=h+size else line=joined end
        end
        w=math.max(maximum,line)
    end
    local x,y=world(self); return x,y,w,h
end

local function log_write(id,method,node,arg)
    local value=type(arg)
    if value=='table' then value=arg._kind or arg.text or arg.texture or arg.name or 'table'
    elseif value~='function' then value=tostring(arg) end
    local line=id..':'..node..':'..method..':'..value
    if s.writer then a.writes[#a.writes+1]=s.writer..':'..line else a.native[#a.native+1]=line end
end
local mutators={panel=true,text=true,textbox=true,bitmap=true,rect=true,gradient=true,polygon=true,
    remove=true,clear=true,show=true,hide=true,animate=true,stop=true,move=true,grow=true,add_triangles=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (mutators[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            local id=popup(p)
            if id and (method~='text' or type(arg)=='table') then
                log_write(id,method,p:name():gsub('_%d+$',''),arg)
            end
            return fn(p,arg,...)
        end
    end
end

local engine={hud_spaces=0}
Overlay={gui=function() return engine end}
function engine:create_scaled_screen_workspace()
    if a.setting_up then self.hud_spaces=self.hud_spaces+1 end
    local id=a.setting_up and ('hud'..self.hud_spaces) or a.opened+1
    local p=panel_double:new('ws_'..id)
    local ws={panel=function() return p end,key=function() return id end,gui=function() return engine end}
    function ws:set_screen(w,h,x,y,screen_w)
        self.mapping={x=x,y=y,scale=screen_w/w}; p:set_shape(0,0,w,h)
    end
    if not a.setting_up then
        assert(not a.live,'concurrent default popup workspaces'); assert(not s.writer,'KyoHUD created a popup workspace')
        a.opened=id; a.live=ws; p._popup_id=id; a.events[#a.events+1]='+'..id
    end
    return ws
end
function engine:destroy_workspace(ws)
    assert(ws==a.live and ws~=a.safe and not s.writer,'wrong owner destroyed popup workspace')
    assert(not next(ws:panel():children()),'popup still attached on workspace destruction')
    ws:panel()._alive=false; a.live=nil; a.closed=a.closed+1; a.events[#a.events+1]='-'..ws:key()
end
-- All named requires below have already been loaded from this checkout in dependency order.
for _,name in ipairs({'ExtendedPanel','UiPlacer','ScrollablePanel'}) do
    package.preload['lib/managers/menu/'..name]=function() return assert(_G[name]) end
end
ChallengeManager,AchievmentManager,CustomSafehouseManager,HudIconsTweakData,LocalizationManager={},{},{},{},{}
local loc=managers.localization; local old_text=loc.text
local strings={hud_challenge_popup='Défi accompli',hud_achieved_popup='Succès débloqué',hud_achievement_milestone_popup='Palier atteint',
    hud_trophy_popup='Trophée obtenu',job_name='Récupérez les deux dossiers et ouvrez la salle des archives',ach_name='Archives ouvertes',
    daily_name='Défi quotidien',trophy_name='Collection privée',coins='Pièces',mask='Masque'}
function loc:text(id,params)
    if id=='menu_milestone_item_title' then return 'Seuil de '..assert(params.AT)..' succès' end
    return strings[id] or old_text(self,id,params)
end
local main={delta_time=function() return a.main_dt end}; TimerManager.main=function() return main end
Application.editor=function() return a.editor==true end
Application.error=function(_,msg) a.errors[#a.errors+1]=msg end
-- Keep diagnostics from the original managers out of unittest stdout.
print=function() end
tweak_data.menu.pd2_medium_font,tweak_data.menu.pd2_medium_font_size='fonts/font_medium_mf',24
tweak_data.menu.pd2_small_font,tweak_data.menu.pd2_small_font_size='fonts/font_small_mf',20
tweak_data.screen_colors=tweak_data.screen_colors or {text=Color.white}

function a.setup(w,h)
    a.setting_up=true
    if original then
        -- Win32 safe-rectangle fraction from ViewportManager:get_safe_rect. The original
        -- GuiDataManager chooses logical sizes, letterboxing and both workspace transforms.
        local f=.936; local safe={x=.032,y=.032,width=f,height=f}
        local px={x=math.round(w*safe.x),y=math.round(h*safe.y),width=math.round(w*f),height=math.round(h*f)}
        managers.gui_data=GuiDataManager:new(engine,{x=w,y=h},px,safe,w/h)
        s.hud:_setup_workspaces() -- The player uses corner_saferect_1280, not mid_saferect.
        a.safe=s.hud:workspace('saferect')
    else
        -- Deliberately unequal scale and origin: comparing raw rectangles is wrong.
        a.safe=engine:create_scaled_screen_workspace(); a.safe:set_screen(w,h,32,20,w*.9)
        function s.hud:workspace(name) if name=='saferect' then return a.safe end end
        managers.gui_data={_workspace_configuration={[a.safe:key()]={workspace_object='screen'}}}
        function managers.gui_data:convert_pos_float(from,to,x,y)
            local f,t=from.mapping,to.mapping
            return (f.x+x*f.scale-t.x)/t.scale,(f.y+y*f.scale-t.y)/t.scale
        end
    end
    a.setting_up=false
    local parent=a.safe:panel(); local player=s.player.panel
    parent._children[player:name()]=player; player._parent=parent; player:set_shape(0,0,parent:w(),parent:h())

    if not original then n.portable(); n.remember(); return end
    loc.to_upper_text=LocalizationManager.to_upper_text
    n.original(); n.remember()
    a.job={id='records',name_id='job_name',objectives={{progress_id='cases',progress=0,max_progress=2},{achievement_id='archive'}}}
    managers.challenge=setmetatable({_global={validated=true,active_challenges={records=a.job}}},{__index=ChallengeManager})
    tweak_data.achievement={inventory={},visual={archive={name_id='ach_name',icon_id='archive_icon'}}}
    local icons=tweak_data.hud_icons or {}; tweak_data.hud_icons=icons; icons.get_icon_or=HudIconsTweakData.get_icon_or
    for _,id in ipairs({'archive_icon','milestone_trophy','placeholder_circle'}) do
        icons[id]={texture='test/'..id,texture_rect={0,0,64,64}}
    end
    local daily={id='daily',name_id='daily_name'}; tweak_data.safehouse={dailies={daily}}
    managers.custom_safehouse=setmetatable({_global={trophies={{id='trophy',name_id='trophy_name'},
        {id='hidden',hidden_in_list=true,name_id='hidden_name'}}},on_achievement_awarded=function() end},{__index=CustomSafehouseManager})
    managers.generic_side_jobs={award=function() end}; managers.event_jobs={award=function() end}
    managers.mutators={are_achievements_disabled=function() return false end}
    managers.network.account={signin_state=function() return a.signed and 'signed in' or 'offline' end}
    Message=Message or {}; Message.OnAchievement='achievement'; Message.OnSideJobComplete='sidejob'
    managers.mission={call_global_event=function(_,event) a.mission[#a.mission+1]=event end}
    local info={id='platform_archive'}; a.info=info
    a.milestone={id='first',at=1,rewards={{name_id='coins',texture='test/coins',amount=3},{name_id='mask',texture='test/mask'}}}
    local handler={achievement_store_callback=function(_,fn) a.confirm=assert(fn) end,
        set_achievement=function(_,id) a.platform_id=id end,store_data=function() a.stores=(a.stores or 0)+1 end}
    managers.achievment=setmetatable({achievments={archive=info},_forced={},_with_progress={},_milestones={a.milestone},
        handler=handler,do_award=AchievmentManager.award_steam},{__index=AchievmentManager})
    -- Observe actual instances (the native queue doesn't return them), never create/advance the queue in the observer.
    local make=HudChallengeNotification.new
    function HudChallengeNotification:new(...)
        local o=make(self,...); a.obj=o
        assert(o._ws==a.live and o._panel:parent()==a.live:panel()); return o
    end
end

if not original then
    -- Constructor and removal only. FIFO, producers and animations are tested with the originals.
    local C=class(); C.default_queue={}; HudChallengeNotification=C
    function C:init(title,body,icon,rewards,queue)
        local ws=engine:create_scaled_screen_workspace(); ws:set_screen(1280,720,0,0,1280)
        managers.gui_data._workspace_configuration[ws:key()]={}
        local p=ws:panel():panel({name='notice',x=450,y=400,w=380,h=100,layer=1000})
        local t=p:panel({name='header'}); t:text({name='title',text=title,w=180,h=20})
        local b=p:panel({name='details',y=20,w=380,h=80}); b:text({name='body',text=body,w=220,h=24})
        self._panel,self._top,self._box=p,{_panel=t},{_panel=b}
        self._ws,self._box_bg,self._queue=ws,p:panel({name='frame',w=380,h=80}),queue
    end
    function C:close()
        self._ws:panel():remove(self._panel); managers.gui_data._workspace_configuration[self._ws:key()]=nil
        engine:destroy_workspace(self._ws); self._ws=nil; table.remove(self._queue,1)
    end
    function a.portable_open(queue)
        queue=queue or C.default_queue; queue[1]={'DÉFI ACCOMPLI','ARCHIVES OUVERTES'}
        a.obj=C:new(queue[1][1],queue[1][2],nil,nil,queue)
    end
    function a.portable_close() a.obj:close() end
end
function a.step(main_dt,game_dt)
    game_dt=game_dt or .125; a.main_dt=main_dt or game_dt; s.time=s.time+game_dt
    g.advance(game_dt); s.hud:update(s.time,game_dt); if n.msg_owner then n.end_frame() end
end
function a.steps(num,main_dt) for _=1,num do a.step(main_dt) end end
local function direct(p,kind)
    local item; for _,v in pairs(p:children()) do if v._kind==kind then assert(not item); item=v end end; return assert(item)
end
function a.body() return direct(a.obj._box._panel,'text') end
function a.count(label) return g.count(label)+(a.live and g.count_in(a.live:panel(),label) or 0) end
function a.snapshot()
    local q=HudChallengeNotification and HudChallengeNotification.default_queue
    local r={opened=a.opened,closed=a.closed,events=table.concat(a.events,','),sounds=table.concat(n.sound,','),
        mission=table.concat(a.mission,','),queue=q and #q,errors=#a.errors,stores=a.stores or 0,
        progress=a.job and a.job.objectives[1].progress,job_done=a.job and not not a.job.completed,
        awarded=a.info and not not a.info.awarded,shown=a.info and not not a.info.showed_awarded,milestone=a.milestone and a.milestone.awarded,
        hint=a.count('ACTIVEZ LE PANNEAU AVEC [F]'),message=a.count('ÉVACUATION'),
        coins=a.count('3x Pièces'),masks=a.count('Masque')}
    if a.live then
        local o=a.obj; local p=o._panel; local body,title=a.body(),direct(o._top._panel,'text')
        assert(o._ws==a.live and p:parent()==a.live:panel() and root(p)~=root(s.player.panel) and p:layer()==1000)
        assert(o._box._panel:parent()==p and o._top._panel:parent()==p and o._box_bg:parent()==p)
        if q then assert(o._queue==q and q[1][1]==title:text() and q[1][2]==body:text()) end
        r.title,r.body=title:text(),body:text(); r.titles,r.bodies=a.count(r.title),a.count(r.body)
        r.width,r.target=o._box_bg:w(),o._box._panel:w(); r.body_h=body:h()
        for _,child in pairs(o._box._panel:children()) do
            if child._kind=='bitmap' and g.visible(child) then r.icon=child:texture_name() end
        end
    end
    return r
end
function a.until_open()
    for _=1,64 do if a.live and g.visible(a.body()) then return end; a.step() end
    error('native popup did not reveal the body')
end
function a.until_closed(id)
    for _=1,64 do if a.closed>=id then return end; a.step() end
    error('native popup did not close')
end

function a.feed_y()
    local y
    g.walk_combat(function(v)
        if v._kind=='text' and v:text()=='Patrouille' and g.visible(v) then
            assert(not y, 'duplicate feed')
            local _,top=world(v); y=top
        end
    end)
    if y then return y end
    error('no visible KyoHUD killfeed row')
end
function a.check_layout()
    local ws=a.obj._ws; local p=a.obj._panel
    -- Project using the set_screen arguments at the Diesel boundary, not the converter under test.
    local function bounds(v,from)
        local x,y=world(v); local m=from.mapping
        x,y=m.x+x*m.scale,m.y+y*m.scale
        return x,y,x+v:w()*m.scale,y+v:h()*m.scale
    end
    local l,t,r,b=bounds(p,ws)
    assert(p:left()>=0 and p:top()>=0 and p:right()<=ws:panel():w() and p:bottom()<=ws:panel():h() and g.visible(a.body()))
    if original then assert(math.abs(p:center_x()-ws:panel():w()/2)<.01 and math.abs(p:bottom()-ws:panel():h()*5/7)<.01) end
    local function outside(v)
        local x,y,right,bottom=bounds(v,a.safe)
        assert(x>=r or right<=l or y>=b or bottom<=t,
            ('popup overlaps %s (%s): %.1f..%.1f vs %.1f..%.1f'):format(v:name(),v:text(),y,bottom,t,b))
    end
    for _,v in ipairs({n.box,n.clip}) do assert(g.visible(v)); outside(v) end
    if kyohud.hud.runtime then
        local function scan(v)
            if not g.visible(v) then return end
            if v._kind~='panel' and v:w()>0 and v:h()>0 and (v._kind~='text' or v:text()~='') then outside(v) end
            for _,child in pairs(v:children()) do scan(child) end
        end
        assert(g.count_in(notice_gui.combat(),'Patrouille')==1,'no visible KyoHUD killfeed at layout check')
        scan(notice_gui.combat()); scan(kyohud.hud.runtime._root_panel)
    end
end
