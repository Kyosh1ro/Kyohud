-- Fondu. The stock manager owns the workspace, visibility, dialogue, line
-- breaking and clock. Route only the final show_text of a live desktop page.
if RequiredScript ~= "lib/managers/hudmanagerpd2" or _G.IS_VR then return end
local KH = kyohud
local H = KH and KH.hud
if not H or not H.runtime or H.subtitles or not KH._subtitle_changed or not Hooks
    or not Hooks.GetFunction or not Hooks.OverrideFunction or not debug or not debug.getinfo then return end
local module = CoreSubtitlePresenter
if not module and core and type(core._name_to_module) == "function" then
    local ok, result = pcall(core._name_to_module, core, "CoreSubtitlePresenter")
    if ok then module = result end
end
local overlay = module and module.OverlayPresenter
if not overlay then return end
local function stock(name)
    local fn = Hooks:GetFunction(overlay, name)
    if type(fn) ~= "function" then return end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if ok and info and info.source and info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "")
        == "core/lib/managers/subtitle/coresubtitlepresenter" then return fn end
end
local native = stock("show_text")
if not native or not stock("preprocess_sequence") or not stock("_on_resolution_changed") then return end

local rt, M = H.runtime, {vertical_padding=8}
local route, writer
local NAME = "kyohud_subtitles"
local function finite(n) return type(n) == "number" and n > -math.huge and n < math.huge end
local function near(a,b,epsilon) return finite(a) and math.abs(a-b) <= (epsilon or .25) end
local function unit(x) return math.floor(x*255+.5)/255 end
local function eligible(p)
    local settings = KH.settings
    return not _G.IS_VR and settings and settings.enable_subtitles == true and settings.enable_hud_foundation == true
        and managers and managers.hud and rt._manager == managers.hud and rt._mounted
        and not rt._disabled and not rt._freeflight and alive(rt._root_panel)
        and managers.subtitle and managers.subtitle.__presenter == p and getmetatable(p) == overlay
        and p.show_text == writer and overlay.show_text == writer and Hooks:GetFunction(overlay,"show_text") == route
        and p.__font_name == tweak_data.menu.pd2_medium_font
end

local function attached(v)
    return alive(v.ws) and alive(v.parent) and v.ws:panel() == v.parent and alive(v.panel)
        and v.parent:child(NAME) == v.panel and v.panel:parent() == v.parent
end
local function dismiss(v,discard)
    if not attached(v) then return end
    pcall(v.panel.set_visible,v.panel,false)
    if not attached(v) then return end
    if v.panel:visible() then pcall(v.panel.set_alpha,v.panel,0) end
    if attached(v) and (discard or (v.panel:visible() and v.panel:alpha()>0)) then v.parent:remove(v.panel) end
end
local function retire(discard)
    M.active = nil
    local v = M.view
    if v then pcall(dismiss,v,discard); KH._subtitle_changed(v.presenter) end
    if discard then M.view=nil end
end
local function build(p, parent)
    if parent:child(NAME) or not parent.gradient then return end
    local box = parent:panel({name=NAME,layer=150,visible=false})
    local v = {panel=box,ws=p.__ws,parent=parent,presenter=p,font=p.__font_name}
    M.view = v
    if not attached(v) then return end
    local edge, dark = Color(0,0,0,0), Color(1,0,0,0)
    local clear, silver = Color(0,.77,.88,1), Color(.55,.77,.88,1)
    local function strip(name,points)
        return box:gradient({name=name,layer=0,orientation="horizontal",gradient_points=points})
    end
    v.shade = strip("shade",{0,edge,.09,dark,.91,dark,1,edge})
    v.top = strip("top",{0,clear,.15,silver,.5,clear,.85,silver,1,clear})
    v.bottom = strip("bottom",{0,clear,.15,silver,.5,clear,.85,silver,1,clear})
    local function label(name,layer,color)
        return box:text({name=name,layer=layer,text="",font=v.font,font_size=p.__font_size,
            align="center",vertical="center",color=color,wrap=false,word_wrap=false})
    end
    v.shadow = label("shadow",1,Color.black)
    v.caption = label("caption",2,Color.white)
    v.ready = true
    return v
end

local function owned_child(v,key,q)
    return alive(v.panel) and alive(q) and v.panel:child(key)==q and q:parent()==v.panel
end

-- A setter or a measurement can invalidate the next write on the same page.
-- The stable-frame verifier never calls this layout-only helper.
local function write_child(v,key,method,...)
    local q = v[key]
    return attached(v) and owned_child(v,key,q) and q[method](q,...) ~= false
end

-- Only a new page, an actual resize or a settings change measures the glyphs.
-- Keep the game's exact page (including explicit line breaks); fit, never trim.
function M:layout(v, text, w, h)
    if not owned_child(v,"caption",v.caption) or not owned_child(v,"shadow",v.shadow)
        or not owned_child(v,"shade",v.shade) or not owned_child(v,"top",v.top)
        or not owned_child(v,"bottom",v.bottom) then return false end
    local s, t = KH.settings, v.caption
    local size = s.subtitle_size or 20
    local offset, opacity = s.subtitle_offset or 0, unit((s.subtitle_opacity or 80)/100)
    local limit = w-28
    if not finite(w) or not finite(h) or limit < 80 or h < 90 then return false end
    if not write_child(v,"caption","set_text",text)
        or not write_child(v,"caption","set_shape",0,0,w,h)
        or not write_child(v,"caption","set_font_size",size)
        or not owned_child(v,"caption",t) then return false end
    local _,_,tw,th = t:text_rect()
    if not finite(tw) or not finite(th) or tw <= 0 or th <= 0 then return false end
    if tw > limit then
        size = math.floor(size*limit/tw)
        if size < 16 or not write_child(v,"caption","set_font_size",size)
            or not owned_child(v,"caption",t) then return false end
        _,_,tw,th = t:text_rect()
        if not finite(tw) or not finite(th) or tw > limit or tw <= 0 or th <= 0 then return false end
    end
    local bw, bh = math.min(w, math.max(164,math.ceil(tw*1.35)+40)), math.ceil(th)+M.vertical_padding
    if bh > h or bw < tw+24 then return false end
    v.base_opacity = opacity
    -- Equivalent to two black passes, without a second gradient primitive.
    if th > size * 1.5 and offset == 0 then
        opacity = unit(1 - (1 - opacity)^2)
    end
    local x, y = (w-bw)*.5, math.max(0, math.min(h+8-bh-offset, v.parent:h()-bh))
    if not attached(v) then return false end
    v.panel:set_shape(x,y,bw,bh)
    if not write_child(v,"shade","set_shape",0,0,bw,bh)
        or not write_child(v,"shade","set_alpha",opacity)
        or not write_child(v,"top","set_shape",0,0,bw,1)
        or not write_child(v,"bottom","set_shape",0,bh-1,bw,1)
        or not write_child(v,"shadow","set_text",text)
        or not write_child(v,"shadow","set_font_size",size)
        or not write_child(v,"shadow","set_visible",s.subtitle_shadow ~= false)
        or not write_child(v,"shadow","set_shape",7,4,bw-12,bh-4)
        or not write_child(v,"caption","set_shape",6,2,bw-12,bh-4)
        or not attached(v) then return false end
    v.x,v.y,v.w,v.h,v.size,v.opacity = x,y,bw,bh,size,opacity
    v.width,v.height,v.text,v.shadow_on = w,h,text,s.subtitle_shadow ~= false
    v.requested,v.offset = s.subtitle_size,offset
    v.home,v.chat_page = y,nil
    v.panel:set_visible(true)
    KH._subtitle_changed(v.presenter)
    return true
end

local function shape(q,x,y,w,h)
    return near(q:x(),x) and near(q:y(),y) and near(q:w(),w) and near(q:h(),h)
end
local function child(v,q,name,layer,x,y,w,h,alpha,visible)
    return owned_child(v,name,q) and q:layer()==layer
        and q:visible()==visible and near(q:alpha(),alpha,.003) and shape(q,x,y,w,h)
end
local function ink(v,q,channel)
    local c = q:color()
    return q:text()==v.text and near(q:font_size(),v.size) and q:align()=="center" and q:vertical()=="center"
        and near(c.r,channel,.005) and near(c.g,channel,.005) and near(c.b,channel,.005)
end
local function verified(v,a)
    local box,w,h = v.panel,v.w,v.h
    return box:visible() and box:layer()==150 and near(box:alpha(),a,.003) and shape(box,v.x,v.y,w,h)
        and child(v,v.caption,"caption",2,6,2,w-12,h-4,1,true) and ink(v,v.caption,1)
        and child(v,v.shadow,"shadow",1,7,4,w-12,h-4,1,v.shadow_on) and ink(v,v.shadow,0)
        and child(v,v.shade,"shade",0,0,0,w,h,v.opacity,true)
        and child(v,v.top,"top",0,0,0,w,1,1,true) and child(v,v.bottom,"bottom",0,0,h-1,w,1,1,true)
end
-- An audio end marker can hide the workspace without expiring its page.
-- Remember only the pair actually published through our stock fallback. A
-- later marker may end that page via the original presenter, never by writing
-- or hiding either label directly. Unrecognized ink keeps the whole page native.
local fallback
local function remember(p,text)
    local box = p.__subtitle_panel
    if not alive(box) then return end
    local label,shadow = box:child("label"),box:child("shadow")
    if alive(label) and alive(shadow) and label:text()==text and shadow:text()==text then
        fallback = {presenter=p,box=box,label=label,shadow=shadow,text=text}
    end
end
local function stock_page(p,text,duration,...)
    fallback = nil
    native(p,text,duration,...)
    if text and text~="" and managers and managers.subtitle and managers.subtitle.__presenter==p then
        pcall(remember,p,text)
    end
end
local function present(v,text,alpha,force)
    local p,s = v.presenter,KH.settings
    if not v.ready or not attached(v) or p.__ws~=v.ws or not alive(p.__subtitle_panel)
        or p.__subtitle_panel:parent()~=v.parent or not v.parent:visible() or not (v.parent:alpha()>0)
        or not p.__subtitle_panel:visible() or not near(p.__subtitle_panel:alpha(),1,.005) then return false end
    local old = p.__subtitle_panel:child("label")
    local previous
    if old then
        if not alive(old) then return false end
        if old:text()~="" then
            previous = fallback
            if not force or not previous or previous.presenter~=p or previous.box~=p.__subtitle_panel
                or previous.label~=old or previous.text~=old:text() or old:parent()~=previous.box
                or not alive(previous.shadow) or previous.box:child("shadow")~=previous.shadow
                or previous.shadow:parent()~=previous.box or previous.shadow:text()~=previous.text then return false end
        end
    end
    local w,h = p.__subtitle_panel:w(),p.__subtitle_panel:h()
    if not near(p.__subtitle_panel:x(),0) or not near(p.__subtitle_panel:y(),0)
        or not near(v.parent:w(),w,.5) then return false end
    if force or w~=v.width or h~=v.height or v.requested~=s.subtitle_size or v.offset~=(s.subtitle_offset or 0)
        or v.shadow_on~=(s.subtitle_shadow~=false) or v.base_opacity~=unit((s.subtitle_opacity or 80)/100) then
        if not M:layout(v,text,w,h) then return false end
    end
    -- Explicit offsets retain the stock-relative home selected in layout.
    local y = v.home
    if KH.chat_caption_y and v.offset == 0 then
        local ok, target = pcall(KH.chat_caption_y,KH,v,rt._parent_panel)
        if ok and target then y = target end
    end
    if y~=v.y then
        if not attached(v) or v.panel:set_y(y)==false then return false end
        v.y=y
        KH._subtitle_changed(p)
    end
    if force or v.alpha~=alpha then
        if not attached(v) then return false end
        v.panel:set_alpha(alpha);v.alpha=alpha
    end
    if not verified(v,alpha) then return false end
    if previous then
        native(p,"")
        fallback = nil
        if old:text()~="" or previous.shadow:text()~="" then return false end
    end
    return true
end

-- Only consume the publication made by evaluate_at_time, before it assigns
-- __previous_subtitle. The next HUD tick observes that assignment, not a
-- second timer. A frozen game_animation clock therefore freezes both fades.
function M:publish(p,text,duration)
    if not eligible(p) or not finite(duration) or duration<=0 or not alive(p.__ws) then return false end
    local player = managers.subtitle.__player
    if not player or player.__presenter~=p or not finite(player.__time)
        or player._last_evaluated_time==player.__time then return false end
    local parent = p.__ws:panel()
    if not alive(parent) then return false end
    local v = self.view
    if not v or v.presenter~=p or v.parent~=parent or not attached(v) then
        if v then retire();self.view=nil end
        v = build(p,parent)
    end
    if not v or not present(v,text,1/255,true) then return false end
    v.player,v.page,v.duration = player,nil,duration
    self.active = v
    return true
end
local function tick(v)
    local p,player = v.presenter,v.player
    if not eligible(p) or managers.subtitle.__player~=player or player.__presenter~=p then return false end
    local page = player.__previous_subtitle
    if not page or not finite(player.__time) then return false end
    if not v.page then
        if page:string()~=v.text or page:duration()~=v.duration then return false end
        v.page,v.start,v.finish = page,page:start_time(),page:end_time()
    end
    if page~=v.page or not finite(v.start) or not finite(v.finish) then return false end
    local elapsed,remaining = player.__time-v.start,v.finish-player.__time
    if elapsed<=0 or remaining<=0 then return false end
    local f = math.min(1,elapsed/math.min(.12,v.duration*.25),remaining/math.min(.16,v.duration*.25))
    return present(v,v.text,math.max(1/255,unit(f*f*(3-2*f))),false)
end
local function handoff(v)
    local p = v.presenter
    local sm = managers and managers.subtitle
    if not sm or sm.__presenter~=p or sm.__player~=v.player or not alive(v.ws) or p.__ws~=v.ws
        or not alive(p.__subtitle_panel) then return end
    local page = v.player.__previous_subtitle
    local old = p.__subtitle_panel:child("label")
    if page and page:string()==v.text and (not old or (alive(old) and old:text()=="")) then
        stock_page(p,v.text,v.duration)
        KH._subtitle_changed(p)
    end
end
function M:step()
    local v = self.active
    if not v then
        -- Only refresh_settings calls step without a live page.
        local sm = managers and managers.subtitle
        if type(sm) == "table" then KH._subtitle_changed(rawget(sm, "__presenter")) end
        return
    end
    local ok, valid = pcall(tick,v)
    if not ok or not valid then
        retire(true)
        pcall(handoff,v)
    end
end
function M:destroy()
    if self.view then retire(true) end
    fallback = nil
end
route = function(p,text,duration,...)
    if type(text)=="string" and text~="" then
        local ok,accepted = pcall(M.publish,M,p,text,duration)
        if ok and accepted then return end
    end
    if M.view and M.view.presenter==p then retire(text~="") end
    return stock_page(p,text,duration,...)
end
Hooks:OverrideFunction(overlay,"show_text",route)
writer = overlay.show_text
Hooks:PreHook(overlay,"destroy","KH_FadeWorkspaceEnd",function(p)
    if fallback and fallback.presenter==p then fallback=nil end
    if M.view and M.view.presenter==p then M.active,M.view = nil,nil end
end)
H.subtitles = M
