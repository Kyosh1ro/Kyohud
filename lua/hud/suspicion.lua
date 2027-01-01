-- Étau. Consume only the desktop HUD feed, after PlayerMovement's offset,
-- local observer arbitration and network decoding. World waypoints are separate.
local CONTEXT = "lib/managers/hudmanagerpd2"
if RequiredScript ~= CONTEXT or _G.IS_VR then return end
local KH = kyohud
local H = KH and KH.hud
if not H or not H.runtime or H.suspicion or not HUDManager or not HUDSuspicion
    or not Hooks or not Hooks.GetFunction or not Hooks.OverrideFunction or not debug or not debug.getinfo then return end
local function stock(class, name, file)
    local fn = Hooks:GetFunction(class,name)
    if type(fn) ~= "function" then return end
    local ok, info = pcall(debug.getinfo,fn,"S")
    if ok and info and info.source and info.source:lower():gsub("\\","/"):gsub("^[@=]",""):gsub("%.lua$","")==file then return fn end
end
local original = stock(HUDManager,"set_suspicion",CONTEXT)
local factory = stock(HUDManager,"_create_suspicion",CONTEXT)
if not original or not factory then return end
local methods = {"init","feed_value","show","animate_eye","discovered","back_to_stealth","hide"}
local writers = {}
for i,key in ipairs(methods) do
    writers[i] = stock(HUDSuspicion,key,"lib/managers/hud/hudsuspicion")
    if not writers[i] then return end
end

local rt,M,route = H.runtime,{}
local NAME = "kyohud_suspicion"
local START,FOUND = "hud_suspicion_start","hud_suspicion_discovered"
local function finite(n) return type(n)=="number" and n > -math.huge and n < math.huge end
local function near(a,b,epsilon) return finite(a) and math.abs(a-b) <= (epsilon or .05) end
local function attached(parent,key,q)
    return alive(q) and parent:child(key)==q and q:parent()==parent
end
local function stock_idle(manager,owner)
    if not owner or manager._hud_suspicion~=owner or owner._eye_animation or getmetatable(owner)~=HUDSuspicion
        or manager.set_suspicion~=HUDManager.set_suspicion or Hooks:GetFunction(HUDManager,"set_suspicion")~=route
        or manager._create_suspicion~=HUDManager._create_suspicion or Hooks:GetFunction(HUDManager,"_create_suspicion")~=factory
        or not owner._sound_source or owner._sound_source~=manager._sound_source
        or type(owner._sound_source.post_event)~="function" then return false end
    for i=1,#methods do
        local key = methods[i]
        if owner[key]~=writers[i] or HUDSuspicion[key]~=writers[i] then return false end
    end
    local panel = owner._suspicion_panel
    return alive(owner._hud_panel) and attached(owner._hud_panel,"suspicion_panel",panel)
        and not panel:visible() and attached(panel,"misc_panel",owner._misc_panel)
end
local function enabled(manager)
    local s=KH.settings
    return s and s.enable_hud_foundation==true and s.enable_suspicion==true and not _G.IS_VR
        and managers and managers.hud==manager and rt._manager==manager and rt._mounted
        and not rt._disabled and not rt._freeflight
end
local function valid_root(owner)
    local root = rt._root_panel
    return owner._hud_panel==rt._parent_panel and alive(root) and root:parent()==rt._parent_panel
        and root:visible() and near(root:alpha(),1,.005)
end
local function hide(v)
    if not alive(v.parent) or not attached(v.parent,NAME,v.panel) then return end
    pcall(v.panel.set_visible,v.panel,false)
    if not alive(v.parent) or not attached(v.parent,NAME,v.panel) then return end
    if v.panel:visible() then pcall(v.panel.set_alpha,v.panel,0) end
    if alive(v.parent) and attached(v.parent,NAME,v.panel)
        and v.panel:visible() and v.panel:alpha()>0 then v.parent:remove(v.panel) end
end
local function retire(v,discard)
    M.active=nil
    pcall(hide,v)
    v.owner,v.manager,v.ratio,v.code,v.text=nil,nil,nil,nil,nil
    if discard then
        -- Recreate a damaged meter next time; never adopt a same-name sibling.
        local function remove()
            if alive(v.parent) and attached(v.parent,NAME,v.panel) then v.parent:remove(v.panel) end
        end
        pcall(remove)
        M.view=nil
    end
end

-- The relay contains precisely three visual actions. Keep its distinction
-- between the numeric maximum (100%) and boolean discovery (red !).
local relay = {}
function relay:feed_value(value)
    -- feed_value resets the timeout, not a pending back_to_stealth.
    -- Only the next eye animation step consumes that request.
    self.target,self.timeout = value,5
end
function relay:discovered() self.pending=true end
function relay:back_to_stealth() self.back=true end
local function build(parent)
    if parent:child(NAME) then return end
    local box=parent:panel({name=NAME,layer=18,visible=false})
    if not attached(parent,NAME,box) then return end
    local v=setmetatable({panel=box,parent=parent},{__index=relay})
    v.receiver={_hud_suspicion=v}
    M.view=v
    v.blue,v.yellow=Color(1,.32,.78,1),Color(1,1,.86,.22)
    v.orange,v.red=Color(1,1,.51,.14),Color(1,1,.19,.22)
    local dark=Color(1,.021,.029,.045)
    v.left_track=box:rect({name="left_track",color=dark,layer=0,alpha=.8})
    v.right_track=box:rect({name="right_track",color=dark,layer=0,alpha=.8})
    v.left=box:rect({name="left",color=v.blue,layer=1})
    v.right=box:rect({name="right",color=v.blue,layer=1})
    v.label=box:text({name="value",text="",font=tweak_data.menu.pd2_medium_font,
        align="center",vertical="center",color=v.blue,font_size=22,layer=2})
    v.ready=true
    return v
end
local function shape(q,x,y,w,h)
    return near(q:x(),x) and near(q:y(),y) and near(q:w(),w) and near(q:h(),h)
end
local function colored(q,c)
    local got=q:color()
    return near(got.r,c.r,.006) and near(got.g,c.g,.006) and near(got.b,c.b,.006)
end
local function bar(v,q,name,x,y,w,h,color)
    return attached(v.panel,name,q) and q:visible() and q:layer()==(color and 1 or 0)
        and near(q:alpha(),color and 1 or .8,.005) and shape(q,x,y,w,h) and (not color or colored(q,color))
end
local function verify(v,ratio,color,alpha)
    local box,q=v.panel,v.label
    local w,h,x,y=v.w,v.h,v.arm,v.row
    local fill=x*ratio
    return box:visible() and box:layer()==18 and near(box:alpha(),alpha,.004) and shape(box,v.x,v.y,w,h)
        and bar(v,v.left_track,"left_track",0,y-1,x,v.line+2)
        and bar(v,v.right_track,"right_track",w-x,y-1,x,v.line+2)
        and bar(v,v.left,"left",0,y,fill,v.line,color)
        and bar(v,v.right,"right",w-fill,y,fill,v.line,color)
        and attached(box,"value",q) and q:visible()==v.show_number and q:layer()==2
        and shape(q,x,0,w-2*x,h) and near(q:alpha(),1,.005) and colored(q,color)
        and q:align()=="center" and q:text()==v.text and near(q:font_size(),v.font_size)
end

-- Only called on a changed reading or layout. An earlier setter may have
-- detached a retained child even though the preflight accepted the pair.
local function write_child(v,key,q,method,...)
    return alive(v.parent) and attached(v.parent,NAME,v.panel) and attached(v.panel,key,q)
        and q[method](q,...)~=false
end

-- The alert always needs the wider centre, even with percentages off.
-- Combat can reserve this envelope before the first published reading.
local function dimensions(scale,number)
    local arm=math.floor(93*scale+.5)
    local gap=number and math.floor(66*scale+.5) or 10
    return arm*2+gap,math.floor(32*scale+.5),arm
end
M.max_width,M.max_height=dimensions(1.05,true)

local function supported(w,h,scale)
    return finite(w) and finite(h) and w>=340 and h>=270 and finite(scale) and scale>=.95 and scale<=1.05
end

-- A reading may arrive before the next combat draw. Reserve only a shared
-- desktop surface on which the meter could actually present that reading.
function M:can_reserve(manager,parent,w,h)
    return enabled(manager) and parent==rt._parent_panel and supported(w,h,KH.settings.hud_scale or 1)
end

-- Centre the meter above the kill row even while it has no cards.
-- No rebuilt tracks, strings or colours during a stable publication.
function M:paint(v,ratio,alpha)
    local p,box=v.parent,v.panel
    if not v.ready or p~=rt._root_panel or not alive(p) or not attached(p,NAME,box)
        or not alive(v.label) or not alive(v.left) or not alive(v.right)
        or not alive(v.left_track) or not alive(v.right_track) then return false end
    if ratio<=0 then
        if box:visible() then box:set_visible(false) end
        v.ratio=nil
        return not box:visible()
    end
    local w,h,scale=p:w(),p:h(),KH.settings.hud_scale or 1
    if not supported(w,h,scale) then return false end
    local alert=v.confirmed==true
    local number=alert or KH.settings.suspicion_percent~=false
    local layout=w~=v.width or h~=v.height or v.scale~=scale or v.show_number~=number
    local color=alert and v.red or ratio>=.8 and v.orange or ratio>=.5 and v.yellow or v.blue
    local code=alert and -1 or math.max(1,math.floor(ratio*100+.000001))
    -- Check ownership before writing a changed reading. Unchanged frames
    -- still run the full readback after paint, including all five parents.
    if layout or v.ratio~=ratio or v.color~=color or v.code~=code then
        if not attached(box,"value",v.label) or not attached(box,"left",v.left)
            or not attached(box,"right",v.right) or not attached(box,"left_track",v.left_track)
            or not attached(box,"right_track",v.right_track) then return false end
    end
    if layout then
        v.width,v.height,v.scale,v.show_number=w,h,scale,number
        v.w,v.h,v.arm=dimensions(scale,number)
        v.line=math.floor(5*scale+.5)
        v.font_size=math.floor(22*scale+.5)
        v.x=(w-v.w)*.5
        v.row=math.floor((v.h-v.line)*.5)
    end
    local y=KH:suspicion_top(rt._parent_panel,w,h,v.w,v.h)
    if not finite(y) or v.x<0 then return false end
    if layout or v.y~=y then
        if not attached(p,NAME,box) then return false end
        box:set_shape(v.x,y,v.w,v.h)
        v.y=y
    end
    if layout then
        local gap=v.w-v.arm*2
        if not write_child(v,"left_track",v.left_track,"set_shape",0,v.row-1,v.arm,v.line+2)
            or not write_child(v,"right_track",v.right_track,"set_shape",v.w-v.arm,v.row-1,v.arm,v.line+2)
            or not write_child(v,"value",v.label,"set_shape",v.arm,0,gap,v.h)
            or not write_child(v,"value",v.label,"set_font_size",v.font_size)
            or not write_child(v,"value",v.label,"set_visible",number) then return false end
    end
    if layout or v.ratio~=ratio then
        local fill=v.arm*ratio
        if not write_child(v,"left",v.left,"set_shape",0,v.row,fill,v.line)
            or not write_child(v,"right",v.right,"set_shape",v.w-fill,v.row,fill,v.line) then return false end
    end
    if v.color~=color then
        if not write_child(v,"left",v.left,"set_color",color)
            or not write_child(v,"right",v.right,"set_color",color)
            or not write_child(v,"value",v.label,"set_color",color) then return false end
        v.color=color
    end
    if layout or code~=v.code then
        v.text=alert and "!" or number and (tostring(code).."%") or ""
        if not write_child(v,"value",v.label,"set_text",v.text) then return false end
        if number then
            if not attached(box,"value",v.label) then return false end
            local _,_,tw,th=v.label:text_rect()
            if not finite(tw) or not finite(th) or tw<=0 or th<=0 or tw>v.w-v.arm*2 or th>v.h then return false end
        end
        v.code=code
    end
    if not v.ratio or v.alpha~=alpha then
        if not alive(p) or not attached(p,NAME,box) then return false end
        box:set_alpha(alpha);v.alpha=alpha
    end
    if not v.ratio then
        if not alive(p) or not attached(p,NAME,box) then return false end
        box:set_visible(true)
    end
    v.ratio=ratio
    return verify(v,ratio,color,alpha)
end

-- On a live handoff let the actual HUDSuspicion start its own coroutine.
-- It writes to its usual owner. Only this call's private receiver filters the
-- two one-shot sounds already played; the game's sound source is never edited.
local function restore(manager,owner,status,confirmed,back)
    if not stock_idle(manager,owner) then return false end
    local source=owner._sound_source
    local skip_start,skip_found=true,confirmed
    local audio={}
    function audio:post_event(event,...)
        if skip_start and event==START then skip_start=false;return end
        if skip_found and event==FOUND then skip_found=false;return end
        return source:post_event(event,...)
    end
    local cursor=setmetatable({_sound_source=audio},{__index=owner,__newindex=owner})
    local receiver={_hud_suspicion=cursor}
    original(receiver,status)
    if back then original(receiver,false) end
    return true
end
local function release(v,discard)
    local manager,owner,back=v.manager,v.owner,v.back
    local status=v.confirmed or v.pending or v.target
    local confirmed=v.confirmed
    retire(v,discard)
    if manager and managers and managers.hud==manager and status and status~=0 then
        local ok,replayed=pcall(restore,manager,owner,status,confirmed,back)
        return ok and replayed
    end
    return false
end
local function deliver(manager,status)
    local owner=manager._hud_suspicion
    if not stock_idle(manager,owner) or not valid_root(owner) then return false end
    local v=M.active
    if not v then
        if status==false then return false end
        local root=rt._root_panel
        v=M.view
        if not v or v.parent~=root or not attached(root,NAME,v.panel) then v=build(root) end
        if not v then return false end
        v.manager,v.owner,v.pending,v.confirmed,v.back=manager,owner,nil,nil,nil
        v.life,v.fade,v.eye=4,nil,0
        original(v.receiver,status)
    end
    if status~=false then
        v.fade=nil
        if not M:paint(v,v.confirmed and 1 or v.target,1) then return false end
    end
    if not M.active then
        owner._sound_source:post_event(START)
        M.active=v
    end
    return true
end
function M:feed(manager,status)
    local active=self.active
    if active and active.manager~=manager then return false end
    if active and active.owner~=manager._hud_suspicion then
        retire(active,true);active=nil
    end
    if not enabled(manager) or (type(status)~="boolean" and (not finite(status) or status<0 or status>1)) then
        if active then release(active,false) end
        return false
    end
    -- Record the new target before any UI getter: even a first refusal must
    -- hand back this publication, not the previous reading.
    if active then original(active.receiver,status) end
    local ok,accepted=pcall(deliver,manager,status)
    if ok and accepted then return true end
    if active then
        if release(active,true) then return true end
    elseif self.view and (self.view.manager or not self.view.ready) then
        retire(self.view,true)
    end
    return false
end

-- The stock coroutine expires an unrenewed feed after 5 s; it holds a
-- confirmed detection for at least 2 s and ends a full meter at 4 s. A
-- zero reading leaves the screen immediately, retaining only the sound latch.
local function advance(v,dt)
    if not enabled(v.manager) or not stock_idle(v.manager,v.owner) or not valid_root(v.owner) then return false end
    local alpha=1
    if dt then
        if not finite(dt) or dt<0 then return false end
        v.timeout=v.timeout-dt
        if v.timeout<0 then v.back=true end
        if v.pending then
            v.pending=nil
            if not v.confirmed then
                v.owner._sound_source:post_event(FOUND)
                v.confirmed=true
            end
        end
        if v.back and (not v.confirmed or v.life<2) then
            v.target,v.confirmed,v.back=0,nil,nil
            if v.ratio then v.fade=.15 end
        end
        -- HUDSuspicion:animate_eye starts its expiry clock at the animated
        -- endpoint, not when the target arrives. Keep the two bars instant.
        local target=v.confirmed and 1 or v.target
        if v.eye~=target then
            v.eye=v.eye*(1-.9)+target*.9
            if math.abs(v.eye-target)<.01 then v.eye=target end
        end
        if v.eye==1 then v.life=v.life-dt
        elseif v.eye<=0 then v.life=v.life-dt*2
        else v.life=4 end
        if v.life<=0 then retire(v,false);return true end
        if v.fade then
            v.fade=v.fade-dt
            if v.fade<=0 then v.fade=nil end
        end
    end
    if v.fade then alpha=math.max(1,math.floor(v.fade/.15*255+.5))/255 end
    return M:paint(v,v.confirmed and 1 or v.fade and v.ratio or v.target,alpha)
end
function M:step(dt)
    local v=self.active
    if not v then return end
    local ok,valid=pcall(advance,v,dt)
    if not ok or not valid then release(v,true) end
end
function M:unmount()
    if self.active then release(self.active,false) end
    self.view=nil
end
function M:destroy()
    -- The foundation owns the tree during HUD destruction. Never wake the dial.
    self.active,self.view=nil,nil
end
route=function(manager,status,...)
    if M:feed(manager,status) then return end
    return original(manager,status,...)
end
Hooks:OverrideFunction(HUDManager,"set_suspicion",route)
H.suspicion=M
