-- Test host for the local desktop stealth meter. No guard AI or world waypoints.
local s, hud = scene, scene.hud
local P = getmetatable(panel_double).__index
PlayerMovement, HuskPlayerMovement = {}, {}
function HUDManager:script(id)
    local component = self._component_map[id:key()]
    return component and component.panel:script()
end
function P:set_size(w,h) self:set_shape(self:x(), self:y(), w, h) end
function P:center() return self:center_x(), self:center_y() end
function P:set_center(x,y) self:set_center_x(x); self:set_center_y(y) end
function P:top() return self:y() end
function P:set_texture_rect(...) self._texture_rect = {...} end
function P:font_scale() return self._font_scale or 1 end
function P:set_font_scale(x) self._font_scale = x end
function math.lerp(a,b,k) return a+(b-a)*k end
function managers.localization:to_upper_text(id) return string.upper(self:text(id)) end
tweak_data.menu.pd2_medium_font, tweak_data.menu.pd2_medium_font_size = 'fonts/font_medium_mf', 24
local sw = {sounds={}, wire={}, writes={}}
suspicion_scene = sw
hud._sound_source = {post_event=function(_, id) table.insert(sw.sounds,id) end}

-- Only jobs present at a frame's start can resume; nested animations start at their first yield.
local jobs = {}
function P:animate(fn,...)
    local job = {co=coroutine.create(fn), owner=self, writer=s.writer}
    function job:stop() self.stopped = true end
    assert(coroutine.resume(job.co,self,...)); jobs[#jobs+1] = job
    return job
end
function P:stop() for _,job in ipairs(jobs) do if job.owner==self then job:stop() end end end
local advance = s.advance
function s.advance(dt)
    advance(dt)
    local n = #jobs
    for i=1,n do
        local job=jobs[i]
        if not job.stopped and alive(job.owner) and coroutine.status(job.co)~='dead' then
            local writer=s.writer; s.writer=job.writer
            assert(coroutine.resume(job.co,dt)); s.writer=writer
        end
    end
    for i=#jobs,1,-1 do
        local j=jobs[i]; if j.stopped or not alive(j.owner) or coroutine.status(j.co)=='dead' then table.remove(jobs,i) end
    end
end
local function below(p,root)
    while p do if p==root then return true end; p=p:parent() end
    return false
end
local function visible(p)
    if not p then return false end
    while p do if not alive(p) or not p:visible() or p:alpha()<=0 then return false end; p=p:parent() end
    return true
end
local constructors={panel=true,bitmap=true,polygon=true,rect=true,text=true,textbox=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (constructors[method] or method:match('^set_') or method=='remove' or
        method=='clear' or method=='show' or method=='hide' or method=='stop' or method=='animate') then
        P[method]=function(p,arg,...)
            if s.writer and (method~='text' or type(arg)=='table') and
                (below(p,sw.panel) or (method=='remove' and sw.panel~=nil and arg==sw.panel)) then
                table.insert(sw.writes,s.writer..':'..method)
            end
            local result=fn(p,arg,...)
            if constructors[method] and type(arg)=='table' and arg.alpha~=nil then result:set_alpha(arg.alpha) end
            return result
        end
    end
end

function sw.prepare(is_host)
    Network.is_server=function() return is_host end; Network.is_client=function() return not is_host end
    local guards={}
    sw.whisper, sw.disable_meter=true,false
    function guards:whisper_mode() return sw.whisper end
    function guards:stealth_hud_disabled() return sw.disable_meter end
    managers.groupai={state=function() return guards end}
    local local_peer, other=s.session:local_peer(), s.session:peer(2)
    if not is_host then
        local_peer._id, other._id=2,1
        s.session._peers={[2]=local_peer,[1]=other}
        local roster=managers.criminals:characters(); roster[1].peer_id,roster[2].peer_id=2,1
        hud._teammate_panels[2]._peer_id=1
    end
    local u=s.pm:player_unit(); local_peer._unit=u
    sw.m=setmetatable(u:movement(),{__index=PlayerMovement}); sw.m._unit=u
    local base=u:base(); function base:suspicion_settings() return {hud_offset=.2} end
    u.base=function() return base end
    other._unit={}; sw.remote=setmetatable({_unit=other._unit},{__index=HuskPlayerMovement})
    other._unit.movement=function() return sw.remote end
    function s.session:peer_by_unit(unit)
        for _,peer in pairs(self._peers) do if peer:unit()==unit then return peer end end
    end
    function s.session:send_to_peers_synched(name,peer_id,value)
        if name=='suspicion' then table.insert(sw.wire,peer_id..':'..tostring(value)) end
    end
    UnitNetworkHandler._gamestate_filter.any_ingame={ingame_standard=true}
    sw.a,sw.b={},{}
    for i,guard in ipairs({sw.a,sw.b}) do
        guard.key=function() return i end; guard.name=function() return 'guard'..i end
        guard.movement=function() return {cool=function() return true end} end
    end
end

local texture='guis/textures/pd2/hud_stealthmeter'
-- Portable contract is populated presentation data, not a second implementation of native movement/animation.
function sw.portable_surface()
    local panel=s.player.panel:panel({name='suspicion_panel',visible=false,w=200,h=200})
    panel:set_center(s.player.panel:center()); local misc=panel:panel({name='misc_panel'})
    for _,side in ipairs({'left','right'}) do panel:bitmap({name='suspicion_'..side,texture=texture,color=Color(0,1,1)}) end
    panel:text({name='suspicion_detected',text='HUD_SUSPICION_DETECTED',alpha=0})
    for _,id in ipairs({'hud_stealth_eye','hud_stealth_exclam','hud_stealthmeter_bg'}) do
        misc:bitmap({name=id,texture='guis/textures/pd2/'..id,alpha=0})
    end
    hud._hud_suspicion={_hud_panel=s.player.panel,_suspicion_panel=panel,_misc_panel=misc}
end
local assets={}
for _,id in ipairs({'hud_stealthmeter','hud_stealthmeter_bg','hud_stealth_eye','hud_stealth_exclam'}) do assets['guis/textures/pd2/'..id]=true end
function sw.remember()
    sw.owner=hud._hud_suspicion; sw.panel=sw.owner._suspicion_panel; sw.misc=sw.owner._misc_panel
    sw.left,sw.right=sw.panel:child('suspicion_left'),sw.panel:child('suspicion_right')
    sw.label=sw.panel:child('suspicion_detected'); sw.eye=sw.misc:child('hud_stealth_eye')
    sw.exclam=sw.misc:child('hud_stealth_exclam'); sw.bg=sw.misc:child('hud_stealthmeter_bg')
end
function sw.snapshot()
    local function attached(p,owner) return alive(p) and p:parent()==owner and owner:child(p:name())==p end
    assert(hud._hud_suspicion==sw.owner and sw.owner._hud_panel==s.player.panel and sw.owner._suspicion_panel==sw.panel)
    assert(attached(sw.panel,s.player.panel) and attached(sw.misc,sw.panel) and sw.misc==sw.owner._misc_panel)
    assert(attached(sw.left,sw.panel) and attached(sw.right,sw.panel) and attached(sw.label,sw.panel))
    assert(attached(sw.eye,sw.misc) and attached(sw.exclam,sw.misc) and attached(sw.bg,sw.misc))
    assert(sw.left:texture_name()==texture and sw.right:texture_name()==texture)
    local copies, outside=0,{}
    local function walk(p)
        if p==sw.panel or not visible(p) then return end
        if assets[p:texture_name()] or (p._kind=='text' and p:text()==sw.label:text()) then copies=copies+1 end
        if p._kind~='panel' then
            local key=p._kind..':'..(p:texture_name() or p:name():gsub('^'..p._kind..'_%d+$',p._kind))
            outside[key]=(outside[key] or 0)+1
        end
        for _,ch in pairs(p:children()) do walk(ch) end
    end
    for _,c in pairs(hud._component_map) do walk(c.panel) end
    -- No other presentation event in these replays: also detect alternate art on the mod HUD.
    local extra=0
    if not sw.baseline then sw.baseline=outside else
        for key,n in pairs(outside) do extra=extra+math.max(0,n-(sw.baseline[key] or 0)) end
    end
    return {visible=visible(sw.panel), left_visible=visible(sw.left), right_visible=visible(sw.right),
        left=sw.left:color().r,right=sw.right:color().r,eye=sw.eye:alpha(),exclam=sw.exclam:alpha(),
        bg=sw.bg:alpha(),label=sw.label:text(),detected=visible(sw.label),copies=copies,extra=extra,
        anim=not not sw.owner._eye_animation, sounds=table.concat(sw.sounds,','),wire=table.concat(sw.wire,','),
        source=sw.m._suspicion_ratio,target=sw.owner._suspicion_value,remote=sw.remote._suspicion_ratio}
end
function sw.ticks(n) for _=1,n do s.frame(.125) end end
