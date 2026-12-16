-- Test-only Diesel seams shared by the client wait and central notice replays.
local s=scene
local g={native={},writes={},draws=0}
notice_gui=g
local P=getmetatable(panel_double).__index
function g.visible(p)
    if not p then return false end
    while p do if not alive(p) or not p:visible() or p:alpha()<=0 then return false end; p=p:parent() end
    return true
end
function g.combat() return kyohud._combat_root or kyohud._panel end
function g.origin(p)
    local x,y=0,0
    while p do x,y=x+p:x(),y+p:y(); p=p:parent() end
    return x,y
end
function g.walk_combat(fn)
    local function walk(p)
        fn(p)
        for _,child in pairs(p:children()) do walk(child) end
    end
    walk(g.combat())
end
function g.count_in(p,text)
    if not alive(p) or not p:visible() or p:alpha()<=0 then return 0 end
    local n=p._kind=='text' and p:text()==text and 1 or 0
    for _,q in pairs(p:children()) do n=n+g.count_in(q,text) end
    return n
end
function g.count(text)
    local n=0
    for _,v in pairs(s.hud._component_map) do n=n+g.count_in(v.panel,text) end
    return n
end

P.set_w=function(p,n) p:set_shape(p:x(),p:y(),n,p:h()) end
P.set_height=P.set_h; P.height=P.h; P.set_left=P.set_x; P.set_top=P.set_y
function P:set_bottom(v) self:set_y(v-self:h()) end
function P:right() return self:x()+self:w() end
function P:set_right(v) self:set_x(v-self:w()) end
local panel=P.panel
function P:panel(cfg)
    local p=panel(self,cfg)
    if self==s.player.panel and (cfg.name=='present_panel' or cfg.name=='hint_panel') then
        g[cfg.name]=p
        p:set_shape(p:x(),p:y(),cfg.w or self:w(),cfg.h or self:h())
    elseif self==g.hint_panel and cfg.name=='clip_panel' then
        p:set_shape(p:x(),p:y(),self:w(),self:h())
    end
    return p
end
-- Unspecified dimensions of a Diesel text element inherit its parent size.
local text=P.text
function P:text(cfg)
    local p=text(self,cfg)
    if type(cfg)=='table' and cfg.name=='hint_text' and self:parent()==g.hint_panel then
        p:set_shape(p:x(),p:y(),cfg.w or self:w(),cfg.h or self:h())
    end
    return p
end
local sin,cos=math.sin,math.cos
math.sin=function(d) return sin(math.rad(d)) end; math.cos=function(d) return cos(math.rad(d)) end
tweak_data.hud_present.title_font=tweak_data.hud.medium_font_noshadow; tweak_data.hud_present.title_size=26

-- A completion callback can start a second coroutine on the *same* primitive.
-- Start it immediately, but do not deliver this frame's dt a second time.
local jobs={}
function P:animate(fn,...)
    local j={co=coroutine.create(fn),p=self,writer=s.writer}; jobs[#jobs+1]=j
    assert(coroutine.resume(j.co,self,...)); return j
end
function P:stop(which)
    for _,j in ipairs(jobs) do if j.p==self and (not which or j==which) then j.stopped=true end end
end
function g.advance(dt)
    for i=1,#jobs do local j=jobs[i]
        if not j.stopped and alive(j.p) and coroutine.status(j.co)~='dead' then
            local old=s.writer; s.writer=j.writer; assert(coroutine.resume(j.co,dt)); s.writer=old
        end
    end
    for i=#jobs,1,-1 do local j=jobs[i]
        if j.stopped or not alive(j.p) or coroutine.status(j.co)=='dead' then table.remove(jobs,i) end
    end
end

local function surface(p)
    while p do
        if p==g.present_panel or p==g.hint_panel then return p:name() end
        p=p:parent()
    end
end
local mutators={panel=true,text=true,textbox=true,bitmap=true,polygon=true,rect=true,remove=true,clear=true,
    show=true,hide=true,animate=true,stop=true,add_triangles=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (mutators[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            local owner=surface(p) or (method=='remove' and surface(arg))
            if owner and (method~='text' or type(arg)=='table') then
                local v=arg
                if type(arg)=='table' then v=arg._name or arg.name or arg.texture or arg.r or 'table'
                elseif type(arg)=='function' then v='callback' end
                -- The engine double auto-names anonymous boxes by allocation order.
                local node=p:name():gsub('^panel_%d+$','<box>')
                local line=owner..':'..node..':'..method..':'..tostring(v)
                if s.writer then g.writes[#g.writes+1]=s.writer..':'..line else g.native[#g.native+1]=line end
            end
            return fn(p,arg,...)
        end
    end
end
