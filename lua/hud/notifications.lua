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

local function stamp()
    return rt._residual_probe and rt:_residual_stamp()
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
-- Only the two gutters live outside the safe HUD. Never stretch or reparent
-- the original message: its font, wrapping and anchor stay in safe units.
local function extend(v)
    local hud, gui = managers.hud, managers.gui_data
    if not gui or not gui.convert_pos_float or not hud.workspace then return end
    local safe, full = hud:workspace("saferect"), hud:workspace("workspace")
    if not alive(safe) or not alive(full) or rt._parent_panel:parent() ~= safe:panel() then return end
    local script = hud:script(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2)
    local parent = script and script.panel
    local name = "kyohud_notice_edges"
    if not alive(parent) or parent:parent() ~= full:panel() or parent:child(name) then return end
    local x,y = v.panel:world_position()
    local px,py = parent:world_position()
    local l,t = gui:convert_pos_float(safe,full,x,y)
    local r,b = gui:convert_pos_float(safe,full,x+v.panel:w(),y+v.panel:h())
    local w,h = parent:w(),b-t
    l,r = l-px,r-px
    if not (l>0 and r>l and r<w and h>0) then return end
    local edges = parent:panel({name=name,x=0,y=t-py,w=w,h=h,layer=30,visible=false})
    v.edges = {parent=parent,panel=edges,name=name}
    edges:rect({name="left",x=0,y=0,w=l,h=h,color=Color(.86,.03,.045,.06)})
    edges:rect({name="right",x=r,y=0,w=w-r,h=h,color=Color(.31,.03,.045,.06)})
    edges:set_visible(true)
end

local function drop_edges(v)
    if v and v.edges then pcall(remove,v.edges); v.edges=nil end
end

function M:destroy()
    -- The runtime removes the safe root, not its fullscreen siblings.
    drop_edges(self.announce)
    self.announce, self.hint, self.wave = nil, nil, nil
end

local function release(v)
    if not v then return end
    local t = stamp()
    if M[v.key] == v then M[v.key] = nil end
    drop_edges(v)
    if v.panel then pcall(remove, v) end
    if t then rt:_residual_record("notice_release", t) end
end

local function label(panel, name, value, x, y, w, h, size, color, align)
    local font = tweak_data.hud.medium_font_noshadow or tweak_data.hud_present.text_font
    local text = panel:text({name=name, text=value, font=font, font_size=size, color=color,
        align=align, vertical="center", x=x, y=y, w=w, h=h, layer=3, wrap=false})
    local _, _, tw, th = text:text_rect()
    if tw > w or th > h then
        size = size * math.min(w/tw, h/th) * .98
        text:set_font_size(size)
        _, _, tw, th = text:text_rect()
    end
    assert(tw > 0 and th > 0 and tw <= w+.5 and th <= h+.5 and size >= 9
        and text:text() == value and text:visible() and text:alpha() > 0 and text:parent() == panel
        and math.abs(text:font_size()-size) < .6 and math.abs(text:w()-w) < .6)
    return tw
end

local function strip(p, x, y, w, h, color, slant)
    if slant and p.polygon and Vector3 then
        local shape = p:polygon({x=x,y=y,w=w+slant,h=h,color=color,layer=1})
        local a,b,c,d = Vector3(slant,0,0),Vector3(w+slant,0,0),Vector3(w,h,0),Vector3(0,h,0)
        shape:add_triangles({a,b,c,a,c,d})
        return shape
    end
    return p:rect({x=x,y=y,w=w,h=h,color=color,layer=1})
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
    local wing = 72*e
    local count = v.rewards and #v.rewards or 0
    assert(count <= 3)
    local right = count>0 and width*.26 or wing
    local inner = width-wing-right
    strip(p,0,0,width-14*e,height,Color(.89,.065,.060,.047),14*e)
    strip(p,wing,0,inner,height,Color(.86,.43,.28,.085),12*e)
    strip(p,wing+12*e,0,inner,2*e,gold)
    strip(p,wing,height-2*e,inner,2*e,gold)
    local texture, rect
    if v.icon then texture,rect = tweak_data.hud_icons:get_icon_or(v.icon,nil) end
    if texture then
        emblem(p,texture,rect,14*e,14*e,52*e)
    else
        strip(p,33*e,22*e,6*e,36*e,gold,9*e)
    end
    if count == 0 then strip(p,width-47*e,22*e,6*e,36*e,gold,9*e) end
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
end

local function compose(v, title, body)
    local parent, key = v.parent, v.key
    local w,h = parent:w(),parent:h()
    local e = math.min(w/1280,h/900)
    assert(e > 0 and not parent:child(v.name) and parent:visible() and parent:alpha() > 0)
    if key == "wave" or key == "challenge" then return gold_band(v,title,body,w,h,e) end
    local hint = key == "hint"
    local height = (hint and 44 or 70)*e
    local p = parent:panel({name=v.name,x=0,y=h*(hint and .234 or .326)-height/2,
        w=w,h=height,layer=30,visible=false})
    v.panel = p
    local gold, white = Color(1,1,.79,.34), Color(1,1,1,1)
    if hint then
        local tw = label(p,"body",body,w*.05,0,w*.90,height,24*e,white,"center")
        local width = tw+46*e
        local x = (w-width)/2
        strip(p,x,0,width,height,Color(.84,.035,.06,.085),7*e)
        strip(p,x,0,5*e,height,gold,7*e)
    else
        local x = math.max(w*.052,(w-1440*e)/2)
        p:gradient({x=0,y=0,w=w,h=height,layer=0,orientation="horizontal",
            gradient_points={0,Color(.86,.03,.045,.06),.52,Color(.67,.03,.045,.06),1,Color(.31,.03,.045,.06)}})
        strip(p,x-19*e,10*e,5*e,50*e,gold,9*e)
        local split = title and title ~= "" and 27*e or 0
        if split > 0 then label(p,"title",title,x,2*e,w-2*x,split,20*e,gold,"left") end
        label(p,"body",body,x,split,w-2*x,height-split,30*e,white,"left")
    end
    p:set_visible(true)
    assert(attached(v) and p:visible() and p:alpha()>0 and p:w()==w and p:h()>0)
    if hint and M.wave then v.wave=M.wave; p:set_center_y(h*.25) end
    v.body, v.title = assert(p:child("body")), p:child("title")
    v.body_text, v.title_text = body, title
    v.width, v.height = w,h
    if not hint and not pcall(extend,v) then drop_edges(v) end
end

local function build(v, title, body)
    local t = stamp()
    local ok = pcall(compose, v, title, body)
    if t then rt:_residual_record("notice_build", t) end
    if not ok then release(v); return end
    M[v.key] = v
    return v
end
local function start(owner, surface, key, has_title, hint)
    -- show() stops the preceding hint animation without invoking show_done.
    if key == "hint" and M.hint and M.hint.owner == owner then release(M.hint) end
    if not enabled() or surface:visible() or owner._hud_panel ~= rt._parent_panel then return end
    if M[key] and M[key].owner ~= owner then release(M[key]) end
    if M[key] then return end
    local title, body
    if key == "hint" then
        if owner ~= managers.hud._hud_hint or surface ~= owner._hint_panel then return end
        body = hint
    else
        if owner ~= managers.hud._hud_presenter or owner._hud_panel:child("present_panel") ~= surface then return end
        title = has_title and owner._bg_box:child("title"):text() or nil
        body = owner._bg_box:child("text"):text()
    end
    return build({owner=owner,key=key,parent=rt._root_panel,name="kyohud_"..key},title,body)
end

local function readable(text,value)
    return alive(text) and text:visible() and text:alpha()>0 and text:text()==value
end
local function frame(v, alpha)
    if not enabled() or v.parent ~= rt._root_panel or not attached(v) then return false end
    if v.width ~= v.parent:w() or v.height ~= v.parent:h() or not readable(v.body,v.body_text)
        or (v.title and not readable(v.title,v.title_text)) then return false end
    if v.key == "hint" and v.wave ~= M.wave then
        v.wave = M.wave
        v.panel:set_center_y(v.height*(v.wave and .25 or .234))
    end
    if alpha ~= v.alpha then
        v.panel:set_alpha(alpha)
        if v.edges and attached(v.edges) then v.edges.panel:set_alpha(alpha) end
        v.alpha=alpha
    end
    return v.panel:visible() and v.parent:visible() and v.panel:alpha()>0
end
local function playback(v, seconds, hint)
    local elapsed, closing = 0, nil
    while true do
        local dt = coroutine.yield()
        if M[v.key] ~= v then return end
        elapsed = elapsed + dt
        if not closing and ((not hint or seconds ~= -1) and elapsed >= seconds+.12
            or hint and v.owner._stop) then closing = hint and .14 or .5 end
        if closing then
            closing = closing-dt
            if closing <= 0 then release(v); return end
        end
        local t = stamp()
        local ok, valid = pcall(frame,v,math.min(1,math.max(.01,elapsed/.12),closing and closing/.18 or 1))
        if t then rt:_residual_record("notice_frame", t) end
        if not ok or not valid then
            release(v)
            if not closing then return seconds == -1 and -1 or math.max(.01,seconds-elapsed) end
            return
        end
    end
end

local present = stock(HUDPresenter,"_animate_present_information","hudpresenter")
if present then
    Hooks:OverrideFunction(HUDPresenter,"_animate_present_information",function(owner,panel,params)
        local ok,v = pcall(start,owner,panel,"announce",params.has_title)
        if not ok or not v then return present(owner,panel,params) end
        local left = playback(v,params.seconds,false)
        if left then
            params.seconds = left
            return present(owner,panel,params)
        end
        params.done_cb()
    end)
end
local show = stock(HUDHint,"_animate_show","hudhint")
if show then
    Hooks:OverrideFunction(HUDHint,"_animate_show",function(owner,panel,done,seconds,text)
        local ok,v = pcall(start,owner,panel,"hint",false,text)
        if not ok or not v then return show(owner,panel,done,seconds,text) end
        local left = playback(v,seconds,true)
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
            local t = stamp()
            panel:set_alpha(math.min(1,elapsed/.25,(2.5-elapsed)/.25))
            if t then rt:_residual_record("notice_frame",t) end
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
        local t = stamp()
        if M.wave ~= v then return end
        if not enabled() or rt._root_panel ~= v.parent or managers.hud._hud_assault_corner ~= v.owner then break end
        if M.challenge then
            panel:set_visible(false)
        else
            elapsed = elapsed+dt
            if not panel:visible() then panel:set_visible(true) end
            panel:set_alpha(math.max(0,math.min(1,elapsed/.25,(3-elapsed)/.25)))
        end
        if t then rt:_residual_record("notice_frame",t) end
    end
    release(v)
end
local function wave(corner,mode,body,finished)
    if not enabled() or kyohud.settings.enable_assault ~= true or managers.hud._hud_assault_corner ~= corner
        or corner._hud_panel ~= rt._parent_panel or not corner:should_display_waves() then return end
    local job = managers.job
    if job:current_level_data().group_ai_state ~= mode or corner._max_waves ~= job:current_level_wave_count()
        or corner._max_waves < 1 then return end
    if mode == "safehouse" then
        if job:current_level_id() ~= "chill_combat" or managers.skirmish:is_skirmish() then return end
        if finished then body = corner:wave_popup_string_end() else body = corner:wave_popup_string_start() end
    end
    local title = corner:get_completed_waves_string()
    release(M.wave)
    local v = build({key="wave",name="kyohud_wave",parent=rt._root_panel,owner=corner},title,body)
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
        local ok,shown = pcall(wave,owner,"skirmish",text)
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
