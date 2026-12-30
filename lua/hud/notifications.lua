-- R7.1: replace only the visual coroutine. The stock presenters still own
-- localization, audio, cancellation, FIFO and end-of-frame dispatch.
if RequiredScript ~= "lib/managers/hudmanagerpd2" or _G.IS_VR then return end
local H = kyohud and kyohud.hud
if not H or not H.runtime or H.notifications or not Hooks or not Hooks.GetFunction
    or not Hooks.OverrideFunction or not debug or not debug.getinfo then return end
local rt = H.runtime
local M = {}
H.notifications = M

local function stock(class, key, file)
    if not class then return end
    local fn = Hooks:GetFunction(class, key)
    if type(fn) ~= "function" then return end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if not ok or not info or not info.source then return end
    local path = info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "")
    if path == "lib/managers/hud/" .. file then return fn end
end

local function enabled()
    return not _G.IS_VR and kyohud.settings and kyohud.settings.enable_hud_foundation == true
        and managers and managers.hud and rt._manager == managers.hud and rt._mounted
        and not rt._disabled and not rt._freeflight and alive(rt._root_panel)
end
local function attached(v)
    return alive(v.parent) and alive(v.panel) and v.parent:child(v.name) == v.panel
        and v.panel:parent() == v.parent
end
local function remove(v)
    if attached(v) then
        v.panel:set_visible(false)
        v.parent:remove(v.panel)
    end
end
-- HUDManager loads the two scripts on different workspaces. Keep all ink
-- and the gradient in the safe script; the two flat ends never cover it.
local EDGE_NAME = "kyohud_notice_edges"
-- Choose representable values up front, including the first animation sample.
-- Keep strict readback: an ignored setter still fails, even during a fade.
local function opacity(value)
    return math.floor(value*255+.5)/255
end
local LEFT_ALPHA, RIGHT_ALPHA = opacity(.86), opacity(.31)
-- Keep the plate, its ends and the retained title on the same RGB byte grid.
local BG_R, BG_G, BG_B = 8/255, 11/255, 15/255
local GOLD_G, GOLD_B = 201/255, 87/255
local function finite(n)
    return type(n)=="number" and n>-math.huge and n<math.huge
end
local function near(a,b)
    return finite(a) and math.abs(a-b)<.001
end
local function shape(p,x,y,w,h)
    return near(p:x(),x) and near(p:y(),y) and near(p:w(),w) and near(p:h(),h)
end

-- Accumulate the origin and the intersection of all clipping rectangles in
-- workspace units. Do not follow parent() above the known screen reference.
local function bounds(p,reference)
    local x,y,l,t,r,b = 0,0,0,0,math.huge,math.huge
    for _=1,8 do
        if not alive(p) or not p:visible() or not near(p:alpha(),1) then return end
        local w,h = p:w(),p:h()
        if not finite(w) or not finite(h) or w<=0 or h<=0 then return end
        l,t,r,b = math.max(l,0),math.max(t,0),math.min(r,w),math.min(b,h)
        if r<=l or b<=t then return end
        if p==reference then return x,y,l,t,r,b end
        local dx,dy = p:x(),p:y()
        if not finite(dx) or not finite(dy) then return end
        x,y,l,t,r,b = x+dx,y+dy,l+dx,t+dy,r+dx,b+dy
        if not finite(x) or not finite(y) then return end
        p=p:parent()
    end
end

-- A fullscreen sibling outlives a safe-root rebuild. Keep at most one
-- unretired handle and never reuse a name as proof of ownership.
local function retire_edges(e)
    remove(e)
    return not attached(e)
end
function M:retry_edges()
    if not self.retiring then return true end
    local ok,gone=pcall(retire_edges,self.retiring)
    if ok and gone then self.retiring=nil; return true end
    return false
end
local function drop_edges(v)
    if v and v.edges then
        M.retiring,v.edges=v.edges,nil
        return M:retry_edges()
    end
    return true
end

local function side(e,name,x,w,h,opacity,fade)
    local panel,p = e.panel,e[name]
    if w<=0 then return not panel:child(name) end
    if p and not alive(p) then e[name]=nil; p=nil end
    if not p then
        if panel:child(name) then return false end
        p=panel:rect({name=name,x=x,y=0,w=w,h=h,color=Color(1,BG_R,BG_G,BG_B)})
        if not alive(p) then return false end
        e[name]=p
        p:set_alpha(opacity)
    end
    if not alive(p) or panel:child(name)~=p or p:parent()~=panel or not p:visible()
        or not shape(p,x,0,w,h) then return false end
    local c=p:color()
    -- The two local alphas are already bytes. Their product need not be:
    -- color().a may return the composited byte rather than the float product.
    local effective=opacity*fade
    return near(p:alpha(),opacity) and near(c.r,BG_R) and near(c.g,BG_G) and near(c.b,BG_B)
        and (near(c.a,effective) or near(c.a,math.floor(effective*255+.5)/255))
end

local function margins(v)
    local hud,gui = managers.hud,managers.gui_data
    if not gui or not gui.convert_pos_float or not hud.workspace then return end
    local safe,full = hud:workspace("saferect"),hud:workspace("workspace")
    if not alive(safe) or not alive(full) or safe==full then return end
    local config = gui._workspace_configuration
    local from,to = config and config[safe:key()],config and config[full:key()]
    if not from or from.workspace_object~="screen" or not to or to.workspace_object~="screen" then return end
    local safe_root,screen = safe:panel(),full:panel()
    if not alive(safe_root) or not alive(screen) then return end
    local script = hud:script(PlayerBase.PLAYER_INFO_HUD_PD2)
    if not script or script.panel~=rt._parent_panel or v.parent:parent()~=script.panel then return end
    local x,y,x1,y1,x2,y2 = bounds(v.parent,safe_root)
    if not x then return end
    local p = v.panel
    x,y = x+p:x(),y+p:y()
    local w,h = p:w(),p:h()
    if x<x1-.001 or y<y1-.001 or x+w>x2+.001 or y+h>y2+.001 then return end
    local l,t = gui:convert_pos_float(safe,full,x,y)
    local r,b = gui:convert_pos_float(safe,full,x+w,y+h)
    local width = screen:w()
    if not finite(width) or not finite(l) or not finite(t) or not finite(r) or not finite(b)
        or l<-.001 or r<=l or r>width+.001 or t<0 or b<=t or b>screen:h()
        or not near((r-l)/w,(b-t)/h) then return end
    if l<.001 then l=0 end
    if width-r<.001 then r=width end
    if l==0 and r==width then return drop_edges(v) end
    local full_script = hud:script(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2)
    local parent = full_script and full_script.panel
    local px,py,left,top,right,bottom = bounds(parent,screen)
    if not px or left>.001 or top>t+.001 or right<width-.001 or bottom<b-.001 then return end
    return parent,-px,t-py,width,b-t,l,r
end

function M.extend_margins(v,alpha)
    if M.retiring and not M:retry_edges() then return end
    local parent,x,y,w,h,l,r=margins(v)
    if not parent or parent==true then return parent end
    local e=v.edges
    if e and (e.parent~=parent or not attached(e) or not shape(e.panel,x,y,w,h)
        or e.left_end~=l or e.right_start~=r) then
        if not drop_edges(v) then return end
        e=nil
    end
    if not e then
        if parent:child(EDGE_NAME) then return end
        local p=parent:panel({name=EDGE_NAME,x=x,y=y,w=w,h=h,layer=30,visible=false})
        e={parent=parent,panel=p,name=EDGE_NAME,left_end=l,right_start=r}
        v.edges=e
        if not attached(e) or not shape(p,x,y,w,h) then return end
    end
    local p=e.panel
    if not near(p:alpha(),alpha) then p:set_alpha(alpha) end
    if not side(e,"left",0,l,h,LEFT_ALPHA,alpha) or not side(e,"right",r,w-r,h,RIGHT_ALPHA,alpha) then return end
    if not p:visible() then p:set_visible(true) end
    return p:visible() and near(p:alpha(),alpha)
end

local function backdrop(v,alpha)
    local bg=v.gradient
    if not alive(bg) or bg:parent()~=v.panel or v.panel:child("notice_gradient")~=bg
        or not bg:visible() or not near(bg:alpha(),1) or bg:layer()~=0 then return false end
    local ok,wide=pcall(M.extend_margins,v,alpha)
    if not ok or not wide then drop_edges(v) end
    -- An unqualified fullscreen script must not turn a strong, opaque edge
    -- into a crop at the safe-area boundary. Fade out before either edge;
    -- keep the same text, stroke, surface, queue position and animation clock.
    local soft=not (ok and wide)
    local x=0
    if bg.set_gradient_points then
        if soft~=v.soft then
            if soft and not v.soft_points then
                local edge=math.min(.04,(v.padding-22*v.scale)/v.width)
                local a=v.wide_points
                v.soft_points={0,Color(0,BG_R,BG_G,BG_B),edge,a[2],.52,a[4],1-edge,a[6],1,Color(0,BG_R,BG_G,BG_B)}
            end
            if bg:set_gradient_points(soft and v.soft_points or v.wide_points)==false then return false end
            v.soft=soft
        end
    elseif soft then
        x=v.inset
    end
    local w,h=v.width-2*x,v.panel:h()
    if shape(bg,x,0,w,h) then return true end
    bg:set_shape(x,0,w,h)
    return shape(bg,x,0,w,h)
end

function M:destroy()
    -- The runtime removes the safe root, not its fullscreen siblings.
    drop_edges(self.announce)
    self:retry_edges()
    self.announce, self.hint, self.wave = nil, nil, nil
end

local function release(v)
    if not v then return end
    if M[v.key] == v then M[v.key] = nil end
    drop_edges(v)
    if v.panel then pcall(remove, v) end
end

local function label(panel, name, value, x, y, w, h, size, color, align)
    local font = tweak_data.hud.medium_font_noshadow or tweak_data.hud_present.text_font
    size = math.floor(size+.5)
    local text = panel:text({name=name, text=value, font=font, font_size=size, color=color,
        align=align, vertical="center", x=x, y=y, w=w, h=h, layer=3, wrap=false})
    local _, _, tw, th = text:text_rect()
    if tw > w or th > h then
        size = math.floor(size * math.min(w/tw, h/th) * .98)
        text:set_font_size(size)
        _, _, tw, th = text:text_rect()
    end
    local effective = text:font_size()
    assert(tw > 0 and th > 0 and tw <= w+.5 and th <= h+.5 and size >= 9
        and text:text() == value and text:visible() and text:alpha() > 0 and text:parent() == panel
        and math.abs(effective-size) < .6 and math.abs(text:w()-w) < .6)
    -- Certify subsequent frames against the size that actually fit the ink.
    return tw,effective
end

local function strip(p, name, x, y, w, h, color, slant)
    if slant and rt.mark_bitmap then
        local shape, mark = rt:mark_bitmap(p, {name=name, x=x, y=y, w=w+slant, h=h,
            color=color, layer=1}, "band", slant)
        if shape then return shape end
        assert(mark ~= false)
    end
    assert(not p:child(name))
    return assert(p:rect({name=name,x=x+(slant or 0)*.5,y=y,w=w,h=h,color=color,layer=1}))
end

local function wave_accent(prim, ink)
    local c = prim:color()
    return prim:visible() and prim:alpha() > 0 and prim:w() > 0 and prim:h() > 0
        and math.abs(c.r-ink.r)<.001 and math.abs(c.g-ink.g)<.001 and math.abs(c.b-ink.b)<.001
end

-- Gold tier: same safe band for the fullscreen reward workspace and waves.
-- The left wing holds the actual icon; the right one lists real rewards.
local function emblem(p, texture, rect, x, y, size)
    local icon = p:bitmap({texture=texture,texture_rect=rect,x=x,y=y,w=size,h=size,layer=3})
    assert(alive(icon) and icon:visible() and icon:alpha()>0)
end
local function gold_band(v, title, body, w, h, e)
    local width, height, center = math.min(w*.90,1260*e),80*e,h*.15
    if v.key == "wave" then
        -- Keep the banner centered even when the two corner cards differ.
        local half = math.min(w*.26,420*e)
        local mission = H.mission and H.mission._root_panel
        local assault = H.assault and H.assault._root_panel
        if alive(mission) and mission:parent()==v.parent and mission:visible() then
            half = math.min(half,w/2-mission:right()-20*e)
        end
        if alive(assault) and assault:parent()==v.parent and assault:visible() then
            half = math.min(half,assault:x()-w/2-20*e)
        end
        width, center = math.max(360*e,2*half),h*.17
    end
    local p = v.parent:panel({name=v.name,x=(w-width)/2,y=center-height/2,w=width,h=height,
        layer=v.key == "challenge" and 1000 or 30,visible=false})
    v.panel = p
    local gold, white = Color(1,1,.82,.41),Color(1,1,1,1)
    local ink = v.accent or gold
    local wing = 72*e
    local count = v.rewards and #v.rewards or 0
    assert(count <= 3)
    local right = count>0 and width*.26 or wing
    local inner = width-wing-right
    strip(p,"notice_band_1",0,0,width-14*e,height,Color(.89,.065,.060,.047),14*e)
    strip(p,"notice_band_2",wing,0,inner,height,Color(.86,.43,.28,.085),12*e)
    local top = strip(p,"wave_accent_top",wing+12*e,0,inner,2*e,ink)
    local bottom = strip(p,"wave_accent_bottom",wing,height-2*e,inner,2*e,ink)
    if v.accent then assert(wave_accent(top, ink) and wave_accent(bottom, ink)) end
    local texture, rect
    if v.icon then texture,rect = tweak_data.hud_icons:get_icon_or(v.icon,nil) end
    if texture then
        emblem(p,texture,rect,14*e,14*e,52*e)
    else
        strip(p,"notice_band_3",33*e,22*e,6*e,36*e,ink,9*e)
    end
    if count == 0 then strip(p,"notice_band_4",width-47*e,22*e,6*e,36*e,ink,9*e) end
    for i=1,count do
        local item = v.rewards[i]
        local value = managers.localization:text(item.name_id)
        if item.amount then value = item.amount.."x "..value end
        local y = height/2+(i-(count+1)/2)*24*e
        emblem(p,item.texture,nil,width-right+18*e,y-11*e,22*e)
        label(p,"reward"..i,value,width-right+45*e,y-12*e,right-64*e,24*e,18*e,white,"left")
    end
    label(p,"title",utf8.to_upper(title),wing+22*e,5*e,inner-32*e,29*e,22*e,gold,"center")
    label(p,"body",utf8.to_upper(body),wing+22*e,33*e,inner-32*e,41*e,31*e,white,"center")
    p:set_visible(true)
    assert(attached(v) and p:visible() and p:alpha()>0 and p:w()>0 and p:h()>0)
    return true
end

local function announcement_label(v,name,text,value,y,h,size)
    if not alive(text) or text:parent()~=v.panel or v.panel:child(name)~=text
        or not text:visible() or not near(text:alpha(),1) or text:layer()~=3 or text:text()~=value
        or not near(text:font_size(),size) then return false end
    local color=text:color()
    local title=name=="title"
    -- alpha() is local; Diesel color().a also includes the parent fade.
    if not near(color.a,v.alpha) or not near(color.r,1) or not near(color.g,title and GOLD_G or 1)
        or not near(color.b,title and GOLD_B or 1) then return false end
    local w=v.label_width
    if not shape(text,v.padding,y,w,h) then return false,name.."_geometry" end
    local _,_,tw,th=text:text_rect()
    if not (finite(tw) and finite(th) and tw>0 and th>0 and tw<=w+.5 and th<=h+.5) then
        return false,name.."_ink"
    end
    return true
end

local ANNOUNCE_Y, ANNOUNCE_HEIGHT = .326, 70
function M:announcement_bottom(w,h)
    return h*ANNOUNCE_Y + math.floor(ANNOUNCE_HEIGHT*math.min(w/1280,h/900)+.5)*.5
end

-- Some surfaces snap origins to whole units. At construction only, select
-- the designed origin or its nearest grid point. Never adopt an arbitrary
-- readback or relax the comparisons on subsequent animation frames.
local function origin(requested, actual)
    if near(actual,requested) then return requested end
    return math.floor(requested+.5)
end

local function announcement_ink(v)
    local h,split=v.band_height,v.split
    if v.panel:layer()~=30 or not shape(v.panel,0,v.top,v.width,h) then return false,"panel" end
    local ok,reason=announcement_label(v,"body",v.body,v.body_text,split,h-split,v.body_size)
    if not ok then return false,reason or "body" end
    if split~=0 then
        ok,reason=announcement_label(v,"title",v.title,v.title_text,v.title_y,split,v.title_size)
        if not ok then return false,reason or "title" end
    end
    return true
end

local function compose(v, title, body)
    local parent, key = v.parent, v.key
    local w,h = parent:w(),parent:h()
    local e = math.min(w/1280,h/900)
    assert(e > 0 and not parent:child(v.name) and parent:visible() and parent:alpha() > 0)
    if key == "wave" or key == "challenge" then return gold_band(v,title,body,w,h,e) end
    local hint = key == "hint"
    local height = hint and 44*e or math.floor(ANNOUNCE_HEIGHT*e+.5)
    local top = h*(hint and .234 or ANNOUNCE_Y)-height/2
    local p = parent:panel({name=v.name,x=0,y=top,
        w=w,h=height,layer=30,visible=false})
    v.panel = p
    local gold, white = Color(1,1,GOLD_G,GOLD_B), Color(1,1,1,1)
    if hint then
        local tw = label(p,"body",body,w*.05,0,w*.90,height,24*e,white,"center")
        local width = tw+46*e
        local x = (w-width)/2
        strip(p,"notice_band_1",x,0,width,height,Color(.84,.035,.06,.085),7*e)
        strip(p,"notice_band_2",x,0,5*e,height,gold,7*e)
    else
        local x = math.max(w*.052,(w-1440*e)/2)
        v.inset=math.floor(math.min(w*.02,x-24*e)+.5)
        v.top=origin(top,p:y())
        v.scale,v.soft,v.soft_points=e,false,nil
        v.wide_points={0,Color(LEFT_ALPHA,BG_R,BG_G,BG_B),.52,Color(.67,BG_R,BG_G,BG_B),1,Color(RIGHT_ALPHA,BG_R,BG_G,BG_B)}
        v.gradient=p:gradient({name="notice_gradient",x=0,y=0,w=w,h=height,layer=0,orientation="horizontal",
            gradient_points=v.wide_points})
        strip(p,"notice_band_1",x-19*e,10*e,5*e,50*e,gold,9*e)
        local split = title and title ~= "" and math.floor(27*e+.5) or 0
        v.split,v.band_height=split,height
        v.label_width,v.title_y=math.floor(w-2*x),math.floor(2*e+.5)
        local ignored
        if split > 0 then ignored,v.title_size=label(p,"title",title,x,v.title_y,v.label_width,split,20*e,gold,"left") end
        ignored,v.body_size=label(p,"body",body,x,split,v.label_width,height-split,30*e,white,"left")
        v.padding=x
        -- The coroutine starts immediately, before its first dt. A graphical
        -- reflow keeps the existing fade rather than restarting the message.
        v.alpha = v.alpha or opacity(.01)
        p:set_alpha(v.alpha)
        assert(near(p:alpha(),v.alpha))
    end
    p:set_visible(true)
    assert(attached(v) and p:visible() and p:alpha()>0 and p:w()==w and p:h()>0)
    if hint and M.wave then v.wave=M.wave; p:set_center_y(h*.25) end
    v.body, v.title = assert(p:child("body")), p:child("title")
    v.body_text, v.title_text = body, title
    v.width, v.height = w,h
    if hint then return true end
    v.padding=origin(v.padding,v.body:x())
    local valid,reason=announcement_ink(v)
    if not valid then return false,reason end
    if not backdrop(v,p:alpha()) then return false,"backdrop" end
    return true
end

local function build(v, title, body)
    local ok, valid, reason = pcall(compose, v, title, body)
    if not ok or not valid then release(v); return nil,reason or "compose" end
    M[v.key] = v
    return v
end
local function start(owner, surface, key, has_title, hint)
    -- show() stops the preceding hint animation without invoking show_done.
    if key == "hint" and M.hint and M.hint.owner == owner then release(M.hint) end
    if not enabled() then return nil,"inactive" end
    if surface:visible() or owner._hud_panel ~= rt._parent_panel then return nil,"surface" end
    if M[key] and M[key].owner ~= owner then release(M[key]) end
    if M[key] then return nil,"busy" end
    local title, body
    if key == "hint" then
        if owner ~= managers.hud._hud_hint or surface ~= owner._hint_panel then return end
        body = hint
    else
        if owner ~= managers.hud._hud_presenter or owner._hud_panel:child("present_panel") ~= surface then return nil,"owner" end
        title = has_title and owner._bg_box:child("title"):text() or nil
        body = owner._bg_box:child("text"):text()
    end
    return build({owner=owner,key=key,parent=rt._root_panel,name="kyohud_"..key},title,body)
end

local function readable(text,value)
    return alive(text) and text:visible() and text:alpha()>0 and text:text()==value
end
local function frame(v, alpha)
    if not enabled() then return false end
    if v.key=="announce" then
        local root=rt._root_panel
        if v.owner~=managers.hud._hud_presenter or v.owner._hud_panel~=rt._parent_panel then return false end
        if v.parent~=root or v.width~=root:w() or v.height~=root:h() then
            drop_edges(v)
            if v.parent==root then remove(v) end
            v.parent,v.panel,v.alpha=root,nil,alpha
            return compose(v,v.title_text,v.body_text)
        end
    end
    if v.parent~=rt._root_panel or not attached(v) then return false end
    if v.key~="announce" and (v.width ~= v.parent:w() or v.height ~= v.parent:h() or not readable(v.body,v.body_text)) then
        return false
    end
    if v.key == "hint" and v.wave ~= M.wave then
        v.wave = M.wave
        v.panel:set_center_y(v.height*(v.wave and .25 or .234))
    end
    if alpha ~= v.alpha then
        v.panel:set_alpha(alpha)
        v.alpha=alpha
    end
    if not v.panel:visible() or not v.parent:visible() or not near(v.panel:alpha(),alpha) then return false,"fade" end
    if v.key=="announce" then
        local valid,reason=announcement_ink(v)
        if not valid then return false,reason end
    end
    if v.key~="hint" and not backdrop(v,alpha) then return false,"backdrop" end
    return true
end

-- Runtime layout/visibility can change without the animation receiving dt.
-- The fullscreen sibling is not destroyed with the safe root. Never access
-- the old root's children on teardown, or advance the native FIFO here.
function M:layout_announcement(show)
    local v=self.announce
    if not v then return end
    if show then
        local ok,valid=pcall(frame,v,v.alpha)
        if ok and valid then return end
    end
    drop_edges(v)
end

-- Synchronous boundaries only: opt-in timing must not include coroutine suspension.
function M:open_announcement(owner,panel,has_title)
    local ok,v,reason=pcall(start,owner,panel,"announce",has_title)
    if not ok then return nil,"source" end
    return v,reason
end
function M:advance_announcement(v,alpha)
    local ok,shown,reason=pcall(frame,v,alpha)
    if not ok or not shown then return false,reason or "frame" end
    return true
end

local function playback(v, seconds, hint)
    local elapsed, closing = 0, nil
    while true do
        local dt = coroutine.yield()
        if M[v.key] ~= v then return nil,true end
        elapsed = elapsed + dt
        if not closing and ((not hint or seconds ~= -1) and elapsed >= seconds+.12
            or hint and v.owner._stop) then closing = hint and .14 or .5 end
        if closing then
            closing = closing-dt
            if closing <= 0 then release(v); return end
        end
        -- Positive sub-byte remainders must not leave a blank frame before release.
        local alpha=math.min(1,math.max(.01,elapsed/.12),closing and math.max(1/255,closing/.18) or 1)
        local valid
        if hint then
            local ok,shown=pcall(frame,v,opacity(alpha))
            valid=ok and shown
        else
            valid=M:advance_announcement(v,opacity(alpha))
        end
        if not valid then
            release(v)
            if not closing then return seconds == -1 and -1 or math.max(.01,seconds-elapsed) end
            return
        end
    end
end

-- Recheck the callable when the game constructs its presenter, not on every
-- frame. SuperBLT can dispatch pre/post observers around the actual writer.
local presenter_key = "_animate_present_information"
local presenter_class, writer, dispatch
local function bind_presenter()
    local class = HUDPresenter
    M.presenter_installed = false
    if not class or _G.IS_VR then return end
    local live = class[presenter_key]
    if class == presenter_class and live == dispatch and Hooks:GetFunction(class,presenter_key) == writer then
        M.presenter_installed = true
        return
    end
    local present = stock(class,presenter_key,"hudpresenter")
    -- A direct assignment can leave the hook registry pointing to an old
    -- original. Do not replace an unknown live function with that original.
    if not present or (class == presenter_class and live ~= present) then return end
    local function replacement(owner,panel,params)
        local v = M:open_announcement(owner,panel,params.has_title)
        if not v then return present(owner,panel,params) end
        local left,cancelled = playback(v,params.seconds,false)
        if cancelled then return end
        if left then
            params.seconds = left
            return present(owner,panel,params)
        end
        params.done_cb()
    end
    Hooks:OverrideFunction(class,presenter_key,replacement)
    presenter_class,writer,dispatch = class,replacement,class[presenter_key]
    M.presenter_installed = Hooks:GetFunction(class,presenter_key) == writer and dispatch ~= live
end
bind_presenter()
if HUDManager and type(HUDManager._create_present_panel) == "function" and Hooks.PostHook then
    Hooks:PostHook(HUDManager,"_create_present_panel","KyoHUD_PresenterReady",bind_presenter)
end
local show = stock(HUDHint,"_animate_show","hudhint")
if show then
    Hooks:OverrideFunction(HUDHint,"_animate_show",function(owner,panel,done,seconds,text)
        local ok,v = pcall(start,owner,panel,"hint",false,text)
        if not ok or not v then return show(owner,panel,done,seconds,text) end
        local left,cancelled = playback(v,seconds,true)
        if cancelled then return end
        if left then return show(owner,panel,done,left,text) end
        owner._stop = false
        done()
    end)
end

-- Keep the original constructor's queue and close() contract. No stock popup
-- is constructed until the owned alternative has failed and been discarded.
local challenge = HudChallengeNotification
local init = stock(challenge,"init","hudchallengenotification")
local function reward_animation(panel,v)
    local elapsed = 0
    while elapsed < 2.5 do
        coroutine.yield()
        elapsed = elapsed + TimerManager:main():delta_time()
        if elapsed < 2.5 then
            panel:set_alpha(math.min(1,elapsed/.25,(2.5-elapsed)/.25))
        end
    end
    -- close() can synchronously construct the next entry.
    if M.challenge == v then M.challenge = nil end
    v.owner:close()
end
local function open_reward(v,title,body,queue)
    v.ws = managers.gui_data:create_fullscreen_workspace()
    v.parent = v.ws:panel()
    if not build(v,title,body) then return end
    challenge.super.init(v.owner,v.panel,{use_given=true})
    v.owner._ws, v.owner._queue = v.ws,queue
    v.panel:animate(reward_animation,v)
    return true
end
if init and challenge.super and challenge.super.init and stock(challenge,"close","hudchallengenotification") then
    Hooks:OverrideFunction(challenge,"init",function(owner,title,body,icon,rewards,queue)
        if enabled() and queue and queue == challenge.default_queue and title and body and not M.challenge then
            local v = {key="challenge",owner=owner,icon=icon,rewards=rewards,name="kyohud_challenge"}
            local ok,ready = pcall(open_reward,v,title,body,queue)
            if ok and ready then return end
            release(v)
            if v.ws then pcall(managers.gui_data.destroy_workspace,managers.gui_data,v.ws) end
        end
        return init(owner,title,body,icon,rewards,queue)
    end)
end

local function wave_animation(panel,v)
    local elapsed = 0
    while elapsed < 3 and M.wave == v do
        local dt = coroutine.yield()
        if M.wave ~= v then return end
        if not enabled() or rt._root_panel ~= v.parent or managers.hud._hud_assault_corner ~= v.owner then break end
        if M.challenge then
            panel:set_visible(false)
        else
            elapsed = elapsed+dt
            if not panel:visible() then panel:set_visible(true) end
            panel:set_alpha(math.max(0,math.min(1,elapsed/.25,(3-elapsed)/.25)))
        end
    end
    release(v)
end
local function wave(corner,mode,body,finished,color)
    if not enabled() or kyohud.settings.enable_assault ~= true or managers.hud._hud_assault_corner ~= corner
        or corner._hud_panel ~= rt._parent_panel or not corner:should_display_waves() then return end
    local job = managers.job
    if job:current_level_data().group_ai_state ~= mode or corner._max_waves ~= job:current_level_wave_count()
        or corner._max_waves < 1 then return end
    if mode == "safehouse" then
        if job:current_level_id() ~= "chill_combat" or managers.skirmish:is_skirmish() then return end
        if finished then body,color = corner:wave_popup_string_end(),corner._assault_survived_color
        else body,color = corner:wave_popup_string_start(),corner._assault_color end
    end
    local title = corner:get_completed_waves_string()
    release(M.wave)
    -- The same wording can be used on entry and survival. Use the actual
    -- corner tint, never the translated label or a guessed wave number.
    if color ~= nil and not (color.r >= 0 and color.r <= 1 and color.g >= 0 and color.g <= 1
        and color.b >= 0 and color.b <= 1 and color.a > 0 and color.a <= 1) then return end
    local v = build({key="wave",name="kyohud_wave",parent=rt._root_panel,owner=corner,accent=color},title,body)
    if not v then return end
    if M.challenge then v.panel:set_visible(false) end
    local ok = pcall(v.panel.animate,v.panel,wave_animation,v)
    if not ok then release(v) end
    return ok
end

-- Holdout already calls _popup_wave. The raid only changes assault state;
-- repeated ticker rebuilds are not wave transitions.
local corner = HUDAssaultCorner
local popup = stock(corner,"_popup_wave","hudassaultcorner")
if popup then
    Hooks:OverrideFunction(corner,"_popup_wave",function(owner,text,color)
        local ok,shown = pcall(wave,owner,"skirmish",text,nil,color)
        if not ok or not shown then return popup(owner,text,color) end
    end)
end
local function transition(method,id,active)
    if not stock(corner,method,"hudassaultcorner") then return end
    local changed
    Hooks:PreHook(corner,method,id.."Before",function(owner)
        changed = ((not not owner._assault) ~= active) and owner or nil
    end)
    Hooks:PostHook(corner,method,id.."After",function(owner)
        if changed == owner and (not not owner._assault) == active then
            changed = nil
            pcall(wave,owner,"safehouse",nil,not active)
        end
        changed = nil
    end)
end
if Hooks.PreHook and Hooks.PostHook then
    transition("_start_assault","KH_NoticeWaveStart",true)
    transition("_end_assault","KH_NoticeWaveEnd",false)
end
