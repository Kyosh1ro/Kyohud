-- Test-only Diesel keyboard/text/geometry boundary. No chat delivery or fade policy here.
local s,g=scene,notice_gui
local P=getmetatable(panel_double).__index
c={native={},foreign={},wire={},workspaces={}}
local function surface(p)
    while p do
        if p:name()=='chat_panel' then
            if p:parent()==s.player.panel then return 'ingame' end
            if p:parent()==c.access then return 'access' end
        end
        p=p:parent()
    end
end
P.left,P.top=P.x,P.y
function P:shape() return self:x(),self:y(),self:w(),self:h() end
function P:set_size(w,h) self:set_shape(self:x(),self:y(),w,h) end
function P:set_righttop(x,y) self:set_right(x); self:set_top(y) end
function P:set_rightbottom(x,y) self:set_right(x); self:set_bottom(y) end
function P:world_x() local p=self:parent(); return self:x()+(p and p:world_x() or 0) end
function P:world_y() local p=self:parent(); return self:y()+(p and p:world_y() or 0) end
function P:set_world_shape(x,y,w,h) self:set_shape(x-self:parent():world_x(),y-self:parent():world_y(),w,h) end
function P:gradient(cfg) local p=self:rect(cfg); p._kind='gradient'; return p end
function P:set_gradient_points(v) self._points=v end
function P:set_range_color(a,b,color) self._ranges=self._ranges or {}; self._ranges[a]={b,color} end
function P:kern() return self._kern or 0 end
function P:set_kern(v) self._kern=v end
for _,k in ipairs({'key_press','key_release','enter_text'}) do P[k]=function(p,fn) p['on_'..k]=fn end end
local creators={panel=true,text=true,rect=true,bitmap=true,gradient=true,polygon=true,textbox=true}
for _,k in ipairs({'panel','text','rect','bitmap'}) do
    local make=P[k]
    P[k]=function(p,cfg,...)
        local q=make(p,cfg,...)
        if type(cfg)=='table' then
            q._valign_text=cfg.vertical
            if surface(q) then
                local atlas=k=='bitmap' and cfg.texture_rect
                q._w,q._h=cfg.w or (atlas and atlas[3]) or p:w(),cfg.h or (atlas and atlas[4]) or p:h()
                q._wrap,q._words,q._font=cfg.wrap,cfg.word_wrap,cfg.font
                if cfg.alpha~=nil then q._alpha=cfg.alpha end
            end
        end
        return q
    end
end

local char_pattern='[%z\1-\127\194-\244][\128-\191]*'
utf8.len=function(str) return #str:gsub('[\128-\191]','') end
function P:line_height() return self:font_size()+1 end
-- Fixed glyph advances, word breaks only when the primitive requests them. Return
-- measured ink, not min(ink, allocated box): clipping must be able to fail the test.
local function measure(p)
    local str,advance=p:text(),p:font_size()*.45
    local n=utf8.len(str)
    if not p._wrap or p:w()<=0 or n*advance<=p:w() then return n*advance,1 end
    if not p._words then
        local fit=math.max(1,math.floor(p:w()/advance)); return math.min(fit,n)*advance,math.ceil(n/fit)
    end
    local rows,w,max_w=1,0,0
    for word in str:gmatch('%S+') do
        local next_w=utf8.len(word)*advance
        if w>0 and w+advance+next_w>p:w() then rows,max_w,w=rows+1,math.max(w,max_w),0 end
        w=w+(w>0 and advance or 0)+next_w
    end
    return math.max(w,max_w),rows
end
local natural=P.text_rect
function P:text_rect()
    if not surface(self) then return natural(self) end
    local w,n=measure(self); return 0,0,w,(n-1)*self:line_height()+self:font_size()
end
function P:number_of_lines() local _,n=measure(self); return n end
function P:line_breaks() -- only requested on the single-line editor, in code points
    local breaks={0}; local fit=math.max(1,math.floor(self:w()/(self:font_size()*.45)))
    for i=2,self:number_of_lines() do breaks[i]=(i-1)*fit end; return breaks
end
function P:selection() return self._start or 0,self._end or 0 end
function P:set_selection(a,b) self._start,self._end=a,b end
function P:replace_text(str)
    local chars={}; for cp in self:text():gmatch(char_pattern) do chars[#chars+1]=cp end
    local a,b=self:selection(); a,b=math.min(a,b),math.max(a,b)
    self:set_text(table.concat(chars,'',1,a)..str..table.concat(chars,'',b+1))
    local pos=a+utf8.len(str); self:set_selection(pos,pos)
end
function P:selection_rect()
    local a,b=self:selection(); local adv=self:font_size()*.45
    return self:world_x()+math.min(a,b)*adv,self:world_y(),math.abs(b-a)*adv,self:line_height()
end

local function value(v)
    if type(v)=='function' then return '<callback>' end
    if type(v)~='table' then return tostring(v) end
    if v._kind then return (v:name():gsub('_%d+$','')) end
    if v.red then return ('%g,%g,%g,%g'):format(v.r,v.g,v.b,v.a) end
    local fields={}
    for k,item in pairs(v) do fields[#fields+1]=tostring(k)..'='..value(item) end
    table.sort(fields); return '{'..table.concat(fields,',')..'}'
end
local function record(node,method,...)
    local args={}; for i=1,select('#',...) do args[i]=value(select(i,...)) end
    local event=node..':'..method..':'..table.concat(args,';')
    if s.writer then c.foreign[#c.foreign+1]=s.writer..':'..event else c.native[#c.native+1]=event end
end
local other={animate=true,stop=true,clear=true,remove=true,hide=true,show=true,add_triangles=true,
    replace_text=true,key_press=true,key_release=true,enter_text=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (creators[method] or other[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            if method~='text' or type(arg)=='table' then
                local target=surface(p)
                if not target and method=='remove' then
                    local child=arg; if type(child)=='string' then child=p:child(child) end; target=surface(child)
                end
                if not target and method=='panel' and arg and arg.name=='chat_panel' then target='chat root' end
                if not target and not creators[method] and (p==s.player.panel or p==s.full.panel or p==c.access
                    or p==s.player.panel:parent()) and method~='remove' then target='shared HUD parent' end
                if target then record(target..'/'..p:name():gsub('_%d+$',''),method,arg,...) end
            end
            return fn(p,arg,...)
        end
    end
end

local keyboard={down=function() return false end}
Input={keyboard=function() return keyboard end}
local engine={}; Overlay={gui=function() return engine end}
function engine:create_scaled_screen_workspace()
    local root=panel_double:new('ws'..(#c.workspaces+1)); local ws={}
    c.workspaces[#c.workspaces+1]=ws
    function ws:key() return root:name() end
    function ws:gui() return engine end
    function ws:panel() return root end
    function ws:set_screen(w,h,x,y,sw) self.x,self.y,self.scale=x,y,sw/w; root:set_shape(0,0,w,h) end
    function ws:connect_keyboard(k) assert(k==keyboard); record(self:key(),'connect'); self.keyboard=k end
    function ws:disconnect_keyboard() record(self:key(),'disconnect'); self.keyboard=nil end
    return ws
end

-- All protected text and both owned roots share the player's corner saferect.
-- Test painted leaves, not transparent canvases or the entire 500x500 chat panel.
function c.ink(p)
    if not g.visible(p) or p._kind=='panel' then return end
    local x,y,w,h=p:world_x(),p:world_y(),p:w(),p:h()
    if p._kind=='text' then
        if not p:text():match('%S') then return end
        local _,_,tw,th=p:text_rect()
        if p:align()=='center' then x=x+(w-tw)/2 elseif p:align()=='right' then x=x+w-tw end
        if p._valign_text=='center' then y=y+(h-th)/2 elseif p._valign_text=='bottom' then y=y+h-th end
        w,h=tw,th
    end
    if w>0 and h>0 then return {x,y,x+w,y+h} end
end
function c.intersects(a,b) return a and b and a[1]<b[3] and a[2]<b[4] and b[1]<a[3] and b[2]<a[4] end
function c.walk(p,fn)
    if not g.visible(p) then return end
    fn(p); for _,q in pairs(p:children()) do c.walk(q,fn) end
end
