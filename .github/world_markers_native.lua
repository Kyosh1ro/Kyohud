-- Observe the separate world surfaces, not all children of the native player HUD.
-- No portable reimplementation of the game's waypoint state machine or animation.
local original=...
local s,g,hud=scene,notice_gui,scene.hud
local P=getmetatable(panel_double).__index
local atlas='guis/textures/pd2/pd2_waypoints'
local progress='guis/textures/pd2/hud_progress_active'
local name='Éclaireur des archives (5)'
local function surface(p)
    while p do
        local n=p:name(); local parent=p:parent()
        if parent==s.full.panel and n:match('^name_label%d+$') then return n end
        if parent==s.player.panel and n:match('^%a+%d+$') and
            (n:match('^bitmap') or n:match('^arrow') or n:match('^text') or n:match('^distance') or n:match('^timer')) then return n end
        p=parent
    end
end
local function value(v)
    if type(v)=='table' then
        if v._kind then return v:texture_name() or v:name():gsub('_%d+$','') end
        if v.red then return ('%.4f,%.4f,%.4f,%.4f'):format(v.red,v.green,v.blue,v.alpha) end
        return v.name or v.text or v.texture or 'table'
    end
    return type(v)=='function' and 'callback' or tostring(v)
end
local creators={text=true,textbox=true,bitmap=true,polygon=true,rect=true,panel=true,gradient=true}
local other={show=true,hide=true,animate=true,stop=true,clear=true,remove=true,add_triangles=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (creators[method] or other[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            if method=='text' and type(arg)~='table' then return fn(p,arg,...) end
            local owner=surface(p) or (method=='remove' and type(arg)=='table' and surface(arg))
            if not owner and s.writer and (p==s.player.panel or p==s.full.panel or
                p==s.player.panel:parent() or p==s.full.panel:parent()) and
                (method=='clear' or method=='hide' or method=='show' or method:match('^set_')) then owner='shared HUD parent' end
            local result=fn(p,arg,...)
            if not owner and creators[method] and type(result)=='table' then owner=surface(result) end
            if owner then
                local node=p:name():gsub('^bitmap_%d+$','<bitmap>')
                local args={value(arg)}; for i=1,select('#',...) do args[#args+1]=value(select(i,...)) end
                local key=owner..':'..node..':'..method; local event=table.concat(args,',')
                if s.writer then w.writes[#w.writes+1]=s.writer..':'..key
                else w.native[key]=(w.native[key] or '')..'|'..event end
            end
            return result
        end
    end
end
local function attached(p,parent) return alive(p) and p:parent()==parent and parent:child(p:name())==p end
local function count(p,test)
    if not g.visible(p) then return 0 end
    local n=test(p) and 1 or 0; for _,child in pairs(p:children()) do n=n+count(child,test) end; return n
end
local function all(test)
    local n=0; for _,v in pairs(hud._component_map) do n=n+count(v.panel,test) end; return n
end
local function texts(str) return all(function(p) return p._kind=='text' and p:text()==str end) end
local function atlas_at(p,y)
    local r=p._texture_rect; return p:texture_name()==atlas and r and r[2]==y
end
function w.portable_open()
    local root=s.player.panel; local icon=root:bitmap({name='bitmap41',texture=atlas,texture_rect={0,64,32,32},w=32,h=32})
    icon:set_center(root:w()*.61,root:h()*.4)
    local label=s.full.panel:panel({name='name_label1',w=310,h=72}); label:set_center(s.full.panel:w()*.36,s.full.panel:h()*.45)
    local text=label:text({name='text',text=name,w=260,h=24}); label:text({name='action',text='CROCHETAGE',visible=false,w=200,h=24})
    hud._hud.waypoints[41]={bitmap=icon}; hud._hud.name_labels[1]={id=1,panel=label,text=text}
end
function w.hide_portable() hud._hud.waypoints[41].bitmap:hide(); hud._hud.name_labels[1].panel:hide() end
function w.mission(unit)
    if w.client then w.element:client_on_executed(unit) else w.element:on_executed(unit) end
end
function w.add_label()
    local peer=s.helper
    w.id=hud:_add_name_label({name=peer:name(),unit=peer:unit()})
    w.label=assert(hud:_get_name_label(w.id))
end
function w.interact(enabled,success,sender)
    s.rpc:sync_teammate_progress(1,enabled,'lockpick_locker',2,success,sender or w.sender)
end
function w.check_card(expected)
    local values={}
    for _,card in ipairs(kyohud.hud.crew._cards) do
        local p=card._interaction_text
        if g.visible(p) then
            assert(attached(p,card.root) and attached(card.root,kyohud.hud.crew._root) and card:verify())
            assert(not g.visible(card._name_text) and card._name_text:text()==s.helper:name(),'action shown on the wrong crew card')
            assert(g.visible(card._rank_text))
            values[#values+1]=p:text()..' '..card._rank_text:text()
        end
    end
    assert(#values==(expected and 1 or 0) and values[1]==expected,'unexpected owned card action: '..table.concat(values,','))
end

-- Convert ink rectangles to physical test-screen coordinates before comparing spaces.
-- Only certify the sampled sightlines: a moving world point can cross any fixed HUD.
local function bounds(p,ws)
    local x,y,width,height=p:x(),p:y(),p:w(),p:h()
    if p._kind=='text' then
        if not p:text():match('%S') then return end
        local _,_,tw,th=p:text_rect(); tw,th=math.min(tw,width),math.min(th,height)
        if p:align()=='center' then x=x+(width-tw)/2 elseif p:align()=='right' then x=x+width-tw end
        if p._vertical=='center' then y=y+(height-th)/2 elseif p._vertical=='bottom' then y=y+height-th end
        width,height=tw,th
    end
    if width<=0 or height<=0 then return end
    local parent=p:parent(); while parent do x=x+parent:x(); y=y+parent:y(); parent=parent:parent() end
    return ws.ox+x*ws.scale,ws.oy+y*ws.scale,ws.ox+(x+width)*ws.scale,ws.oy+(y+height)*ws.scale
end
function w.clear_sightline()
    local world={}
    local function collect(p,ws)
        if not g.visible(p) then return end
        if p._kind~='panel' then
            local l,t,r,b=bounds(p,ws); if l then world[#world+1]={l,t,r,b,p:name()} end
        end
        for _,q in pairs(p:children()) do collect(q,ws) end
    end
    for _,item in pairs(hud._hud.waypoints) do
        for _,k in ipairs({'bitmap','arrow','text','distance','timer_gui'}) do if item[k] then collect(item[k],hud._saferect) end end
    end
    for _,label in ipairs(hud._hud.name_labels) do collect(label.panel,hud._workspace) end
    assert(#world>0,'no visible native target in sampled sightline')
    local function scan(p)
        if not g.visible(p) then return end
        if p._kind~='panel' then
            local l,t,r,b=bounds(p,hud._saferect)
            if l then for _,q in ipairs(world) do
                assert(l>=q[3] or t>=q[4] or r<=q[1] or b<=q[2],p:name()..' covers projected '..q[5])
            end end
        end
        for _,q in pairs(p:children()) do scan(q) end
    end
    if kyohud.hud.runtime then scan(kyohud.hud.runtime._root_panel); scan(notice_gui.combat()) end
end
function w.snapshot()
    local wp=hud._hud.waypoints[41]; local label=hud._hud.name_labels[1]
    if label and label.vehicle then label=nil end
    local t={icons=all(function(p) return atlas_at(p,64) end),arrows=all(function(p) return atlas_at(p,96) end),
        names=texts(name),actions=texts('CROCHETAGE'),mission_forwards=w.mission_calls,labels=#hud._hud.name_labels,
        safe_calls=w.safe_projections,full_calls=w.full_projections,relay=w.relay}
    if wp then
        assert(attached(wp.bitmap,s.player.panel),'waypoint detached from saferect')
        t.wx,t.wy=wp.bitmap:center(); t.ww=wp.bitmap:w(); t.icon_alpha=wp.bitmap:alpha(); t.state=wp.state
        if original then
            for _,p in ipairs({wp.text,wp.arrow}) do assert(attached(p,s.player.panel)) end
            local ws=hud._saferect; t.screen_wx,t.screen_wy=ws.ox+t.wx*ws.scale,ws.oy+t.wy*ws.scale
            t.atlas_x=wp.bitmap._texture_rect[1]; t.arrow=g.visible(wp.arrow); t.ax,t.ay=wp.arrow:center(); t.angle=wp.arrow._rotation
            t.caption=wp.text:text(); t.caption_alpha=wp.text:alpha(); t.request=wp.init_data.text
            if wp.distance then
                assert(attached(wp.distance,s.player.panel)); t.distance=wp.distance:text(); t.show_distance=g.visible(wp.distance)
            end
            if wp.timer_gui then
                assert(attached(wp.timer_gui,s.player.panel)); t.time=wp.timer; t.digits=wp.timer_gui:text(); t.show_time=g.visible(wp.timer_gui)
            end
        end
    end
    if label then
        local p=label.panel; assert(attached(p,s.full.panel) and attached(label.text,p),'name detached from fullscreen')
        t.lx,t.ly=p:center(); t.lalpha=p:alpha(); t.lvisible=g.visible(p); t.label=label.text:text()
        if original then
            assert(label==w.label and label.peer_id==s.helper:id() and label.movement==s.helper:unit():movement())
            t.name_r,t.name_g=label.text:color().r,label.text:color().g
            local action=p:child('action'); local ring=label.interact._circle
            assert(attached(action,p) and attached(ring,p) and attached(label.interact._bg_circle,p))
            t.action=action:text(); t.show_action=g.visible(action); t.ring=g.visible(ring); t.fraction=ring:color().red
            t.world_rings=count(p,function(q) return q:texture_name()==progress end)
            local ws=hud._workspace; t.screen_lx,t.screen_ly=ws.ox+t.lx*ws.scale,ws.oy+(t.ly+p:child('cheater'):h()/2)*ws.scale
            for _,q in pairs(p:children()) do
                if q:texture_name()==progress and q~=ring and g.visible(q) and q:layer()==2 then
                    t.flash_alpha,t.flash_size=q:alpha(),q:w()
                end
            end
        end
    end
    if original then
        t.all_rings=all(function(p) return p:texture_name()==progress end)
        t.stored=hud._hud.stored_waypoints[41]~=nil; t.vehicles=texts('FOURGON')
        local vehicle=w.vehicle_label
        if vehicle and alive(vehicle.panel) then
            assert(hud:_get_name_label(vehicle.id)==vehicle and attached(vehicle.panel,s.full.panel))
            t.vx,t.vy=vehicle.panel:center()
        end
        local prop=hud:get_waypoint_data('73')
        if prop then
            assert(prop.position==w.ext._icon_pos and attached(prop.bitmap,s.player.panel)); t.prop_z=prop.position.z
            t.px,t.py=prop.bitmap:center(); t.prop_no_sync=prop.no_sync
        end
        t.mate_ring=g.visible(w.mate._interact._circle); t.mate_fraction=w.mate._interact._circle:color().red
    end
    return t
end
