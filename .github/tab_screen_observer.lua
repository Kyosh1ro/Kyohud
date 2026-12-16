-- Test oracle only: observe the live trees, never place/repair/hide a HUD item.
local t,s,g,hud=tab,scene,notice_gui,scene.hud
local P=getmetatable(panel_double).__index
local create={panel=true,text=true,bitmap=true,rect=true,gradient=true,polygon=true,textbox=true}
local other={animate=true,stop=true,clear=true,remove=true,show=true,hide=true,add_triangles=true,grow=true}
local function surface(p)
    while p do
        if p==t.full then return 'stats/full' elseif p==t.safe then return 'stats/safe' end
        if p:parent()==s.player.panel and t.hud_labels[p:name()] then return p:name() end
        p=p:parent()
    end
end
local function value(v)
    if type(v)=='table' then return v.text or v.text_id or v.texture or (type(v.name)=='string' and v.name) or '<object>' end
    return type(v)=='function' and '<callback>' or tostring(v)
end
for method,fn in pairs(P) do
    if type(fn)=='function' and (create[method] or other[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            if method=='text' and type(arg)~='table' then return fn(p,arg,...) end
            local dest=surface(p)
            if not dest and method=='remove' then dest=surface(type(arg)=='string' and p:child(arg) or arg) end
            if dest then
                local node=p:name():gsub('_%d+$','')
                local log=s.writer and t.foreign or t.writes
                log[#log+1]=dest..':'..node..':'..method..':'..value(arg)
            end
            local q=fn(p,arg,...)
            if s.writer and create[method] and type(q)=='table' then q._tab_mod_primitive=true end
            return q
        end
    end
end
local function walk(p,fn)
    fn(p); for _,q in pairs(p:children()) do walk(q,fn) end
end
function t.label(root,caption)
    local found
    walk(root,function(p) if p._kind=='text' and p:text()==caption then assert(not found,'duplicate native '..caption); found=p end end)
    return assert(found,'missing native '..caption)
end
function t.attached(p,root)
    while p and p~=root do
        local parent=p:parent()
        if not parent or parent:child(p:name())~=p then return false end
        p=parent
    end
    return p~=nil
end
local function alpha(p)
    local a=1; while p do if not p:visible() then return 0 end; a=a*p:alpha(); p=p:parent() end; return a
end
local function screen_box(ws,b)
    return {ws.x+b[1]*ws.scale,ws.y+b[2]*ws.scale,ws.x+b[3]*ws.scale,ws.y+b[4]*ws.scale}
end
local function clip(r)
    if not r then return end
    local l,u,x,b=math.max(0,r[1]),math.max(0,r[2]),math.min(t.width,r[3]),math.min(t.height,r[4])
    if l<x and u<b then return {l,u,x,b} end
end
local function ink(ws,p)
    local b=c.ink(p)
    if p._kind=='polygon' and p._triangles and #p._triangles>0 then
        local l,u,r,d=math.huge,math.huge,-math.huge,-math.huge
        for _,vertex in ipairs(p._triangles) do
            l=math.min(l,vertex.x); u=math.min(u,vertex.y); r=math.max(r,vertex.x); d=math.max(d,vertex.y)
        end
        b={p:world_x()+l,p:world_y()+u,p:world_x()+r,p:world_y()+d}
    end
    if b then return screen_box(ws,b) end
end
local function info(p)
    if p._kind=='text' then return p:text() end
    local tex=p:texture_name()
    if tex and tex~='guis/textures/test_blur_df' and tex~='guis/textures/pd2/hud_corner' then return tex end
    local view=hud._hud_statsscreen
    if view and view._tracked_items then
        for _,item in ipairs(view._tracked_items) do
            if item._bar and p==item._bar._progress then return '<progress>' end
        end
    end
end
local function signal(p,id)
    if not id or id=='' then return end
    -- Standalone numbers may legitimately also occur on the ordinary HUD.
    if p._kind=='text' and not id:match('^%d+$') then return 'text:'..id end
    if p._kind=='bitmap' then return 'icon:'..id..':'..table.concat(p._texture_rect or {},',') end
end
local known={}
function t.snapshot(settled,...)
    local fs,ss=hud:script(hud.STATS_SCREEN_FULLSCREEN),hud:script(hud.STATS_SCREEN_SAFERECT)
    assert(t.full==(fs and fs.panel) and t.safe==(ss and ss.panel))
    assert(t.attached(s.player.panel,hud._saferect:panel()) and t.attached(s.full.panel,hud._workspace:panel()))
    if t.full then
        assert(hud._workspace:gui()==hud._saferect:gui()) -- common desktop Overlay, different coordinates
        assert(t.attached(t.full,hud._workspace:panel()) and t.attached(t.safe,hud._saferect:panel()))
    end
    local rows,labels,targets,paint={},{},{},{}
    local cards={}; for i=1,select('#',...) do cards[select(i,...)]=0 end
    t.underlays={} -- observed behind native ink; evidence, not a whitelist
    for _,side in ipairs({t.left,t.right,t.bottom}) do
        assert(side:parent()==t.full and t.full:child(side:name())==side)
        walk(side,function(p)
            local id=info(p); local key=signal(p,id); if key then known[key]=true end
            if p._kind=='panel' or not g.visible(p) then return end
            local r=ink(hud._workspace,p); local painted=clip(r)
            if painted then paint[#paint+1]={box=painted,layer=p:world_layer()} end
            if not id or id=='' then return end
            if settled then
                assert(painted and r[1]>=0 and r[2]>=0 and r[3]<=t.width and r[4]<=t.height,'clipped Tab information: '..id)
                if p._kind=='text' then
                    local _,_,tw,th=p:text_rect(); assert(tw<=p:w()+1 and th<=p:h()+1,'clipped text: '..id)
                end
            end
            if painted then
                targets[#targets+1]={id=id,box=painted,layer=p:world_layer()}; labels[#labels+1]=id
                rows[#rows+1]=('%s:%s:%.4f:%.4f:%.4f:%.4f:%.5f:%d'):format(side==t.left and 'L' or side==t.right and 'R' or 'B',
                    key or id,painted[1],painted[2],painted[3],painted[4],alpha(p),p:world_layer())
            end
        end)
    end
    table.sort(rows); table.sort(labels)
    local extra={}
    for _,ws in ipairs(c.workspaces) do c.walk(ws:panel(),function(p)
        if t.under(p,t.full) or p._kind=='panel' then return end
        local r=ink(ws,p); local box=clip(r); if not box then return end
        local key=signal(p,info(p)); if key and known[key] then extra[#extra+1]=key end
        local layer=p:world_layer()
        if p._kind=='text' and cards[p:text()]~=nil then
            assert(t.attached(p,notice_gui.combat()),'off-panel killfeed copy: '..p:text())
            assert(r[1]>=0 and r[2]>=0 and r[3]<=t.width and r[4]<=t.height,'clipped killfeed: '..p:text())
            for _,native in ipairs(paint) do
                assert(layer>native.layer or not c.intersects(box,native.box),'Tab covers killfeed: '..p:text())
            end
            cards[p:text()]=cards[p:text()]+1
        end
        if p._tab_mod_primitive then
            for _,target in ipairs(targets) do
                if c.intersects(box,target.box) then
                    -- Crossing from behind is not occlusion. Reject ties, too:
                    -- the test does not claim to emulate Diesel's equal-layer order.
                    assert(layer<target.layer,('%s (%d vs %d) covers Tab: %s'):format(p:name(),layer,target.layer,target.id))
                    t.underlays[p:name()..'/'..target.id]=true
                end
            end
        end
    end) end
    for name,count in pairs(cards) do assert(count==1,'missing or duplicated killfeed: '..name) end
    table.sort(extra)
    local out={labels=table.concat(labels,'\n'),geometry=table.concat(rows,'\n'),extra=table.concat(extra,'\n'),
        loaded=t.full~=nil,full=t.full and t.full:visible() or false,safe=t.safe and t.safe:visible() or false,
        left=t.left and t.left:x(),right=t.right and t.right:x(),bottom=t.bottom and t.bottom:y(),
        left_alpha=t.left and t.left:alpha(),right_alpha=t.right and t.right:alpha(),bottom_alpha=t.bottom and t.bottom:alpha(),
        player=g.visible(s.player.panel),player_full=g.visible(s.full.panel)}
    if t.original then
        out.pressed=not not t.base:stats_screen_visible(); out.showing=not not hud:showing_stats_screen()
        out.updater=type(hud._updators._hud_statsscreen)=='function'; out.secured=#managers.loot._global.secured
        out.requested=not not hud._visible_huds_states[hud.STATS_SCREEN_FULLSCREEN:key()]
    end
    for name,p in pairs(t.hud_labels) do
        assert(p:text()==name..' sentinel' and p:parent()==s.player.panel:child(name) and p:parent():child(p:name())==p)
        out[name]=alpha(p)
    end
    return out
end

-- Passive readback, not player:verify()/crew:_verify_render(): those write receipts.
function t.actor_labels()
    local k=kyohud.hud
    local function caption(p)
        assert(t.attached(p,s.player.panel) and g.visible(p),'missing actor label')
        return p:text()
    end
    local cards=k.crew._cards
    return caption(k.player._gauge.health_text),caption(cards[1]._name_text),caption(cards[2]._name_text),caption(cards[3]._name_text)
end
