-- Test-only screen workspace, font and inspection boundary. The checkout chooses
-- the words, batches, timing, layout and visibility. No font files or compositor.
local original=...
local s,g=scene,notice_gui
local P=getmetatable(panel_double).__index
u={native={},foreign={},known={},owners={},surfaces={},events={},done=0,saves=0,anim=0}
local function record(node,method,arg)
    if type(arg)=='table' then arg=arg.key and arg:key() or arg.name or arg._kind or '' end
    local e=node..':'..method..':'..tostring(arg)
    local t=s.writer and u.foreign or u.native; t[#t+1]=(s.writer and s.writer..':' or '')..e
end
local function root(p) while p and p:parent() do p=p:parent() end; return p end
local engine=Overlay:gui(); local allocate=engine.create_scaled_screen_workspace
function engine:create_scaled_screen_workspace(...)
    local ws=allocate(self,...); local p=ws:panel(); local set=ws.set_screen
    if u.capture_ws then u.surfaces[p]=true end
    ws.open=true
    function ws:visible() return self.open end
    function ws:show() self.open=true; if u.surfaces[p] then record('ws','show') end end
    function ws:hide() self.open=false; if u.surfaces[p] then record('ws','hide') end end
    function ws:set_screen(...)
        set(self,...)
        if u.surfaces[p] then record('ws','set_screen',table.concat({...},',')) end
        if self.component then self.component:set_shape(0,0,p:w(),p:h()) end
    end
    return ws
end
function engine:destroy_workspace(ws)
    assert(ws:gui()==self and not ws.dead); ws.dead=true; ws.open=false
    if u.surfaces[ws:panel()] then record('ws','destroy') end
end
P.width,P.set_width=P.w,P.set_w
function P:world_position() return self:world_x(),self:world_y() end
function P:vertical() return self._valign_text end
local make={panel=true,text=true,rect=true,bitmap=true,polygon=true,gradient=true,textbox=true}
local structural={remove=true,clear=true,show=true,hide=true,animate=true,stop=true}
for method,fn in pairs(P) do
    if type(fn)=='function' and (make[method] or structural[method] or method:match('^set_')) then
        P[method]=function(p,arg,...)
            if method=='text' and type(arg)~='table' then return fn(p,arg,...) end
            local native=u.surfaces[root(p)]
            if native then
                local name=p==root(p) and 'root' or p:name():gsub('^panel_%d+$','<panel>')
                record(name,method,arg)
                if method=='set_text' and name=='label' and arg~='' then u.known[arg]=true end
            end
            local q=fn(p,arg,...)
            if q and make[method] and type(arg)=='table' then
                if s.writer then u.owners[q]=s.writer end
                if native then
                    q._w,q._h=arg.w or arg.width or p:w(),arg.h or arg.height or p:h()
                    q._wrap,q._words,q._font=arg.wrap,arg.word_wrap,arg.font
                    q._valign_text=arg.vertical
                end
            end
            return q
        end
    end
end

local cp='[%z\1-\127\194-\244][\128-\191]*'
utf8.sub=function(text,a,b)
    local chars={}; for ch in text:gmatch(cp) do chars[#chars+1]=ch end
    if b<0 then b=#chars+b+1 end
    return table.concat(chars,'',a,b)
end
-- Zero-based UTF-8 character indices as returned by Diesel's line_breaks().
-- Word boundaries, explicit newlines and a deterministic advance, not real glyph metrics.
local function lines(p)
    local text,adv=p:text(),p:font_size()*.45
    local starts,widths={},{}
    local offset=0
    for para in (text..'\n'):gmatch('(.-)\n') do
        local first,last=0,0
        for byte,word in para:gmatch('()(%S+)') do
            local pos=utf8.len(para:sub(1,byte-1)); local stop=pos+utf8.len(word)
            if p._wrap and last>first and (stop-first)*adv>p:w() then
                starts[#starts+1]=offset+first; widths[#widths+1]=(last-first)*adv; first=pos
            end
            last=stop
        end
        starts[#starts+1]=offset+first; widths[#widths+1]=(last-first)*adv; offset=offset+utf8.len(para)+1
    end
    return starts,widths
end
local previous_rect,previous_breaks=P.text_rect,P.line_breaks
function P:line_breaks() if not u.surfaces[root(self)] then return previous_breaks(self) end; return (lines(self)) end
function P:character_rect(i)
    assert(u.surfaces[root(self)] and i>=0 and i<utf8.len(self:text()))
    local starts,widths=lines(self); local fs,lh=self:font_size(),self:line_height(); local advance=fs*.45
    for row=#starts,1,-1 do if i>=starts[row] then
        return self:world_x()+(self:w()-widths[row])*.5+(i-starts[row])*advance,
            self:world_y()+self:h()-fs-(#starts-row)*lh,advance,fs
    end end
end
function P:text_rect()
    if not u.surfaces[root(self)] then return previous_rect(self) end
    local _,widths=lines(self); return 0,0,math.max(unpack(widths)),self:font_size()+(#widths-1)*self:line_height()
end
local function pixels(ws,x,y,x2,y2)
    return {ws.x+x*ws.scale,ws.y+y*ws.scale,ws.x+x2*ws.scale,ws.y+y2*ws.scale}
end
function u.rows_on_screen(p,ws)
    local rows={}; if not p or not ws:visible() or not g.visible(p) or p:text()=='' then return rows end
    local _,widths=lines(p); local fs,lh=p:font_size(),p:line_height()
    local top=p:world_y()+p:h()-fs-(#widths-1)*lh
    for i,w in ipairs(widths) do
        local x=p:world_x()+(p:w()-w)/2; local y=top+(i-1)*lh
        assert(w<=p:w() and y>=p:world_y(),'native subtitle outside text field')
        rows[i]=pixels(ws,x,y,x+w,y+fs)
        local r=rows[i]; assert(r[1]>=0 and r[2]>=0 and r[3]<=u.w and r[4]<=u.h,'subtitle outside screen')
    end
    return rows
end
function u.snapshot()
    local ws,box=u.ws,u.box; assert(not ws.dead and ws:panel()==box:parent() and box:layer()==150)
    local p,shadow=box:child('label'),box:child('shadow'); local rows=u.rows_on_screen(p,ws)
    local t={text=p and p:text() or '', shown=#rows>0 and p:text() or '',lines=#rows,
        screen_bottom=#rows>0 and rows[#rows][4] or nil, workspace=ws:visible(),copies=0,
        animation=u.anim,done=u.done,saves=u.saves,listeners=table.concat(u.events,',')}
    if p then
        assert(p:parent()==box and p:align()=='center' and p._valign_text=='bottom' and p:layer()==1)
        assert(p:visible() and p:alpha()==1 and p:color().r==1 and p:color().g==1 and p:color().b==1)
        assert(shadow:parent()==box and not shadow:visible() and shadow:text()==p:text(),'native shadow changed')
        local layout=box:child('layout'); assert(not layout or not layout:visible(),'native measurer became visible')
        t.font=p:font_size(); t.face=type(p:font())=='table' and p:font():key() or p:font()
        local fmt={}; for i,r in ipairs(rows) do fmt[i]=('%.3f,%.3f,%.3f,%.3f'):format(unpack(r)) end
        t.bounds=table.concat(fmt,';')
    end
    local hits={}
    for _,other in ipairs(c.workspaces) do if not other.dead and other:visible() then c.walk(other:panel(),function(q)
        if q~=p and q._kind=='text' and u.known[q:text()] then t.copies=t.copies+1 end
        if #rows==0 or not u.owners[q] then return end
        local ink=c.ink(q); if not ink then return end
        local rect=pixels(other,unpack(ink))
        for _,r in ipairs(rows) do if c.intersects(r,rect) then
            hits[#hits+1]=q._kind..':'..(q._kind=='text' and q:text() or q:name()); break
        end end
    end) end end
    table.sort(hits); t.overlap=table.concat(hits,', ')
    if original then
        t.setting=managers.user:get_setting('subtitle'); t.enabled=managers.subtitle:enabled()
        t.requested=managers.subtitle:visible(); t.playing=managers.subtitle:is_showing_subtitles()
    end
    return t
end
