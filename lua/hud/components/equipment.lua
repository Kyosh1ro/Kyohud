kyohud = kyohud or {}
Kyosh1roHUD = kyohud
kyohud.hud = kyohud.hud or {}

-- Pure persistent row. Sources, localization and clocks belong to the consumer.
local C = {}
local Row = {}
Row.__index = Row
local FONT = "fonts/font_medium_mf"
local WHITE = Color(1, 1, 1)
local JOINED_TILE = Color(39/255, 52/255, 66/255) -- #273442
local TILE_ALPHA = .72
local STANDALONE_ALPHA = .91
local NIGHT = Color(18/255, 26/255, 34/255)
local DIM = Color(0.7, 0.7, 0.7)
local ACCENT = Color(1, 0.8, 0.3)
local ORANGE = Color(1, 0.63, 0.12)
local REVEAL_NAME = "recharge_reveal"
local REVEAL_ALPHA = .4
local FLASH_NAME = "grenade_flash"
local FLASH_LAYER = 3
local EVENT_COLOR = Color(1, .15, .85, 1)
local TILE_CROP = {11, 40, 42, 80}
local TILE_NAME = "cell_background"

local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end
local function live(p)
    if p == nil or type(alive) ~= "function" then return false end
    local ok, result = pcall(alive, p)
    return ok and result == true
end
-- Read one live Diesel tuple. A present but faulty shape getter must
-- reject certification, not fall back to an older or partial rectangle.
local function geometry(p)
    local get=p.shape
    if get~=nil then return get(p) end
    return p:x(),p:y(),p:w(),p:h()
end
local function shape(p, x, y, w, h)
    local px,py,pw,ph=geometry(p)
    if px ~= x or py ~= y or pw ~= w or ph ~= h then p:set_shape(x, y, w, h) end
end
local function remove(parent, root)
    if not live(parent) or not live(root) then return end
    pcall(function()
        if parent:child(root:name()) == root then parent:remove(root) end
    end)
end
local function near(a, b)
    return finite(a) and finite(b) and math.abs(a-b) <= 0.05
end
local function clamp(v, lo, hi)
    if v < lo then return lo end
    if v > hi then return hi end
    return v
end
local function near_style(a,b) return finite(a) and finite(b) and math.abs(a-b) <= 0.005 end
local function style(p,color,alpha)
    local c=p:color()
    return c and near_style(c.r,color.r) and near_style(c.g,color.g) and near_style(c.b,color.b) and near_style(p:alpha(),alpha)
end
local function trim(text)
    local n = #text
    while n > 0 and text:byte(n) >= 128 and text:byte(n) < 192 do n = n-1 end
    return text:sub(1, n-1)
end
local function measure(p)
    if type(p.text_rect) ~= "function" then return nil end
    local _, _, w, h = p:text_rect()
    assert(finite(w) and finite(h), "invalid equipment measurement")
    return w, h
end
local function geom(p,x,y,w,h)
    local px,py,pw,ph=geometry(p)
    return near(px,x) and near(py,y) and near(pw,w) and near(ph,h),pw,ph
end
function C.layout_matches(panel,g,certify)
    if certify then return geom(panel,g.x,g.y,g.w,g.h) end
    local x,y,w,h=geometry(panel)
    return math.abs(x-g.x)<.01 and math.abs(y-g.y)<.01
        and math.abs(w-g.w)<.01 and math.abs(h-g.h)<.01
end
local function rect(p,r)
    return geom(p,r[1],r[2],r[3],r[4])
end
local function verify_text(p,e,cell,width,height)
    if cell and not e then return false end
    if p:text()~=e.text then return false end
    if not near(p:font_size(),e.size) then return false end
    if cell then
        local w,h=measure(p)
        if not w or w>width+.5 or h>height+.5 then return false end
    else
        if not p:visible() then return false end
        local tw,th=measure(p)
        if tw and (tw>width+.05 or th>height+.05) then return false end
    end
    return true
end

function C.new(parent, name, cell_surface)
    if not live(parent) then return nil end
    local ok, existing = pcall(function() return parent:child(name) end)
    if not ok or existing then return nil end
    local self = setmetatable({_parent=parent, _cache={}, _cell_surface=cell_surface}, Row)
    ok = pcall(function()
        self._root = parent:panel({name=name, layer=1})
        self._label = self._root:text({name="label",font=FONT,layer=2,text=""})
        self._value = self._root:text({name="value",font=FONT,layer=2,text="",align="center",vertical="center"})
        self._track = self._root:rect({name="track",layer=1,color=DIM,alpha=0.2})
        self._fill = self._root:rect({name="fill",layer=2,color=ACCENT})
    end)
    if not ok then remove(parent,self._root); return nil end
    return self
end

function Row:layout(x, y, w, h)
    self._tile=nil
    if not finite(x) or not finite(y) or not finite(w) or not finite(h) or w <= 0 or h <= 0 then
        self._geometry = nil
        return
    end
    self._geometry = {x=x,y=y,w=w,h=h}
end

function Row:_fit(p, key, text, font)
    local cached = self._cache[key]
    local w,h = p:w(),p:h()
    if not cached or cached.source ~= text or cached.font ~= font or cached.w ~= w or cached.h ~= h then
        local fitted,size = text,font
        if p:text()~=fitted then p:set_text(fitted) end
        if p:font_size()~=size then p:set_font_size(size) end
        local tw,th = measure(p)
        if tw and (tw>w or th>h) then
            size=math.max(6,math.min(size,size*math.min(w/math.max(tw,1),h/math.max(th,1))))
            p:set_font_size(size)
            tw,th=measure(p)
            local remaining=text
            while key=="label" and tw>w and #remaining>0 do
                remaining=trim(remaining);fitted=remaining.."..."
                p:set_text(fitted);tw,th=measure(p)
            end
        end
        cached={source=text,font=font,w=w,h=h,text=fitted,size=size}
        self._cache[key]=cached
    end
    if p:text()~=cached.text then p:set_text(cached.text) end
    if p:font_size()~=cached.size then p:set_font_size(cached.size) end
    return cached
end

function Row:_live()
    return live(self._root) and live(self._label) and live(self._value)
        and live(self._track) and live(self._fill)
end

local function update_timer(self,g,value)
    if self._static_value ~= value then
        self._static_value = value
        self._expected_value=self:_fit(self._value,"value",value or "--",g.h*.56)
        self._value:set_color(WHITE)
        self._value:set_alpha(1)
        self._value:set_visible(true)
        if type(self._value.set_align)=="function" then self._value:set_align("center") end
    end
    local bar_h=math.max(2,g.h/6)
    shape(self._fill,0,g.h-bar_h,g.w*(self._progress or 0),bar_h)
    local shown=self._progress~=nil
    if self._fill:visible()~=shown then self._fill:set_visible(shown) end
    if self._track:visible()~=shown then self._track:set_visible(shown) end
end

function Row:render(label, value, progress, selected, icon)
    if self._tile then return self:_render_cell(label,value,progress,selected,icon) end
    self._verified = false
    if not self:_live() or not self._geometry then return end
    local g=self._geometry
    self._progress=finite(progress) and math.min(1,math.max(0,progress)) or nil
    self._selected=selected == true
    local static_same = self._static_geometry == g
        and self._static_label == label
        and self._static_selected == self._selected
        and self._static_icon == icon
    local ok
    if static_same then
        ok=pcall(update_timer,self,g,value)
        if not ok then self._static_geometry = nil end
    else
        ok=pcall(function()
            self._icon_descriptor = icon
            if icon and not live(self._icon) then
                self._icon = self._root:bitmap({name="icon",layer=2,texture=icon.texture,texture_rect=icon.rect})
            end
            self._icon_offset = icon and g.h or 0
            if live(self._icon) then
                if icon then
                    self._icon:set_image(icon.texture,unpack(icon.rect))
                    local iw = (g.h-6) * icon.rect[3] / icon.rect[4]
                    iw = math.min(g.h-6,iw)
                    shape(self._icon,0,2,iw,iw*icon.rect[4]/icon.rect[3])
                    self._icon:set_color(WHITE)
                    self._icon:set_alpha(1)
                end
                self._icon:set_visible(icon~=nil)
            end
            shape(self._root,g.x,g.y,g.w,g.h)
            shape(self._label,self._icon_offset,0,g.w*.61-self._icon_offset,g.h-4)
            shape(self._value,g.w*.62,0,g.w*.38,g.h-4)
            local bar_h=math.max(2,g.h/6)
            shape(self._track,0,g.h-bar_h,g.w,bar_h)
            shape(self._fill,0,g.h-bar_h,g.w*(self._progress or 0),bar_h)
            self._expected_label=self:_fit(self._label,"label",label or "",g.h*.56)
            self._expected_value=self:_fit(self._value,"value",value or "--",g.h*.56)
            self._label:set_color(self._selected and ACCENT or DIM)
            if type(self._value.set_align)=="function" then self._value:set_align("center") end
            self._value:set_color(WHITE)
            self._label:set_alpha(1);self._value:set_alpha(1)
            self._track:set_color(DIM);self._track:set_alpha(.38)
            self._fill:set_color(ACCENT);self._fill:set_alpha(1)
            self._label:set_visible(true);self._value:set_visible(true)
            self._track:set_visible(self._progress~=nil);self._fill:set_visible(self._progress~=nil)
            self._root:set_visible(true)
        end)
        if ok then
            self._static_geometry = g
            self._static_label = label
            self._static_value = value
            self._static_selected = self._selected
            self._static_icon = icon
        end
    end
    self._verified=ok and self:verify()
end

local function verify_temporal_body(self)
    local g=self._geometry
    if not geom(self._root,g.x,g.y,g.w,g.h) or not self._root:visible() then return false end
    if not style(self._label,self._selected and ACCENT or DIM,1) or not style(self._value,WHITE,1)
        or not style(self._track,DIM,.38) or not style(self._fill,ACCENT,1) then return false end
    local label_ok,lw,lh=geom(self._label,self._icon_offset or 0,0,g.w*.61-(self._icon_offset or 0),g.h-4)
    if not label_ok then return false end
    local value_ok,vw,vh=geom(self._value,g.w*.62,0,g.w*.38,g.h-4)
    local bar_h=math.max(2,g.h/6)
    if not value_ok or not geom(self._track,0,g.h-bar_h,g.w,bar_h)
        or not geom(self._fill,0,g.h-bar_h,g.w*(self._progress or 0),bar_h) then return false end
    local lp,le=self._label,self._expected_label
    local vp,ve=self._value,self._expected_value
    if not verify_text(lp,le,false,lw,lh) then return false end
    if not verify_text(vp,ve,false,vw,vh) then return false end
    if self._icon_descriptor then
        if not live(self._icon) or not self._icon:visible() then return false end
        local r=self._icon_descriptor.rect
        local iw=math.min(g.h-6,(g.h-6)*r[3]/r[4])
        if not geom(self._icon,0,2,iw,iw*r[4]/r[3]) or not style(self._icon,WHITE,1) then return false end
        local texture=self._icon:texture_name()
        local desired=Idstring(self._icon_descriptor.texture)
        if texture~=self._icon_descriptor.texture and texture:key()~=desired:key() then return false end
    end
    if type(self._value.align)=="function" and self._value:align()~="center" then return false end
    return self._fill:visible()==(self._progress~=nil) and self._track:visible()==(self._progress~=nil)
end

function Row:verify()
    if self._tile then return self:_verify_cell() end
    if not self:_live() or not self._geometry or not self._expected_label or not self._expected_value then return false end
    local ok,result=pcall(verify_temporal_body,self)
    return ok and result == true
end

-- A temporal render ends with a complete readback. Only its immediate,
-- unwrapped caller may consume that proof. A wrapper can mutate after
-- forwarding the render, so it always incurs the independent check.
local temporal_render, temporal_verify = Row.render, Row.verify
function C.render_timer(row,label,value,progress)
    local render, verify = row.render, row.verify
    local builtin = not row._tile and render==temporal_render and verify==temporal_verify
    render(row,label,value,progress)
    if builtin and row.render==render and row.verify==verify then return row._verified==true end
    return row:verify()==true
end

-- Measurement itself writes Text. Reject a moved leaf before measuring,
-- not only when checking the final composition for native replacement.
local function cell_attached(row)
    local root = row._root
    return root:parent() == row._parent and root:alpha() == 1
        and row._value:parent() == root and row._label:parent() == root
        and (not live(row._icon) or row._icon:parent() == root)
end

function Row:stock_renderer_current()
    return self.verify == Row.verify and self._verify_cell == Row._verify_cell
end

function Row:cell_width(value,e,both)
    if not self:_live() then return nil end
    local bound,attached=pcall(cell_attached,self)
    if not bound or not attached then return nil end
    local cache=self._cell_width_cache
    if cache and cache.value==value and cache.e==e and cache.both==both then self._cell_value_w=cache.ink;return cache.width end
    local ok,width=pcall(function()
        if self._value:text()~=value then self._value:set_text(value) end
        if self._value:font_size()~=23*e then self._value:set_font_size(23*e) end
        local w,h=measure(self._value)
        assert(finite(w) and finite(h),"missing equipment cell measurement")
        self._cell_value_w=math.ceil(w)+.5*e
        return math.max(34*e,self._cell_value_w+(both and 8*e or 0))+8*e
    end)
    if ok then self._cell_width_cache={value=value,e=e,width=width,ink=self._cell_value_w,both=both} end
    return ok and width or nil
end

function Row:cell_layout(x,y,w,h,e,both,joined)
    self._tile_tint=joined and JOINED_TILE or NIGHT
    self._tile_alpha=joined and TILE_ALPHA or STANDALONE_ALPHA
    local g=self._geometry
    if g and g.x==x and g.y==y and g.w==w and g.h==h and self._tile==e and self._cell_both==(both==true) then return end
    self:layout(x,y,w,h)
    self._tile=e
    self._cell_both=both==true
end

function Row:_cell_shapes(icon)
    local e,g=self._tile,self._geometry
    local both=self._cell_both==true
    -- Only entering/leaving recharge changes the text budget. The moving
    -- edge is owned by _sync_reveal, never by the hidden temporal bar.
    local charging=self._progress~=nil
    local icon_w=icon and icon.rect[3] or nil
    local icon_h=icon and icon.rect[4] or nil
    local cached=self._cell_shapes_cache
    if cached and cached.w==g.w and cached.h==g.h and cached.e==e and cached.both==both
        and cached.value_w==self._cell_value_w and cached.charging==charging
        and cached.icon==(icon~=nil) and cached.icon_w==icon_w and cached.icon_h==icon_h then
        return cached.shapes
    end
    local left=both and 8*e or 0
    local body_w=g.w-8*e-left
    local center=left+body_w/2
    local iw,ih=0,0
    local short=g.h<70*e
    local image_h,gap=(short and 23 or 29)*e,(short and 3 or 4)*e
    if icon then
        local k=math.min(34*e/icon.rect[3],image_h/icon.rect[4],body_w/icon.rect[3])
        iw,ih=icon.rect[3]*k,icon.rect[4]*k
    end
    -- Keep all values aligned even when the atlas mixes wide and square icons.
    local top=(g.h-image_h-gap-24*e)/2
    local value_w=charging and body_w or math.min(body_w,self._cell_value_w or body_w)
    local track_h=math.max(1,2*e)
    local track_y=g.h-3*e
    local shapes={label={center-body_w/2,top,body_w,image_h},value={center-value_w/2,top+image_h+gap,value_w,24*e},
        icon={center-iw/2,top+(image_h-ih)/2,iw,ih},background={left,0,body_w,g.h},cut={g.w-8*e,0,8*e,g.h},left={0,0,8*e,g.h},
        track={left,track_y,body_w,track_h},fill={left,track_y,0,track_h}}
    self._cell_shapes_cache={w=g.w,h=g.h,e=e,both=both,value_w=self._cell_value_w,
        charging=charging,icon=icon~=nil,icon_w=icon_w,icon_h=icon_h,shapes=shapes}
    return shapes
end

-- Both crops are cut out of the same tile used at nominal width. A wider
-- quantity changes only the rectangular centre. The fill samples the bottom
-- fraction of those very same columns: no clipping by the parent required.
local LEFT, RIGHT = {11,40,8,80}, {45,40,8,80}
local function whole_tile(self,g)
    local e=self._tile
    return self._cell_surface and self._cell_both and math.abs(g.w-42*e)<.001
        and (math.abs(g.h-80*e)<.001 or math.abs(g.h-60*e)<.001) or false
end

local function piece(self,root,key,name,layer,crop)
    local p=self[key]
    local surface=crop and self._cell_surface
    if not live(p) then
        if root:child(name) then return false end
        local cfg={name=name,layer=layer,visible=false}
        if surface then
            cfg.texture=surface.texture
            cfg.texture_rect=crop
            p=root:bitmap(cfg)
        else
            p=root:rect(cfg)
        end
        self[key]=p
    end
    if not live(p) or p:parent()~=root or root:child(name)~=p then return false end
    if surface and not surface:matches(p,layer==0 and crop or nil) then return false end
    p:set_layer(layer)
    if layer==0 then
        p:set_color(self._tile_tint);p:set_alpha(self._tile_alpha);p:set_visible(true)
    else
        p:set_color(ORANGE);p:set_alpha(REVEAL_ALPHA)
    end
    return true
end

local function retire(self,root,key,name)
    local p=self[key]
    if live(p) then
        if not live(root) or p:parent()~=root or root:child(name)~=p then return false end
        root:remove(p)
        if root:child(name) then return false end
    end
    self[key]=nil
    return true
end

local function discard_sides(self)
    self._reveal_crop=nil
    return retire(self,self._root,"_cell_bg",TILE_NAME)
        and retire(self,self._root,"_cell_cut","cell_cut")
        and retire(self,self._root,"_cell_left_cut","cell_left_cut")
        and retire(self,self._recharge_reveal,"_reveal_left","reveal_left")
        and retire(self,self._recharge_reveal,"_reveal_cut","reveal_cut")
end

local function slice_matches(p,x,h)
    -- Diesel need not expose the rectangle. Check it when observable, but
    -- always require a successful setter and a verified texture binding.
    if type(p.texture_rect)~="function" then return true end
    local cx,cy,cw,ch=p:texture_rect()
    return cx==x and cw==8 and near_style(cy,120-h) and near_style(ch,h)
end

local function set_slice(p,x,h)
    return type(p.set_texture_rect)=="function" and p:set_texture_rect(x,120-h,8,h)~=false
        and slice_matches(p,x,h)
end

function Row:_sync_reveal(s,p,repair)
    local rv,g=self._recharge_reveal,self._geometry
    if not live(rv) or not g then return false end
    local both=self._cell_both
    if repair then
        if not piece(self,rv,"_reveal_bg","reveal_background",1)
            or not piece(self,rv,"_reveal_cut","reveal_cut",1,RIGHT) then return false end
        if both then
            if not piece(self,rv,"_reveal_left","reveal_left",1,LEFT) then return false end
        elseif not retire(self,rv,"_reveal_left","reveal_left") then return false end
        rv:set_alpha(1);rv:set_layer(1)
    end
    local h=g.h*p
    local shown=p>0
    shape(self._reveal_bg,s.background[1],0,s.background[3],h)
    shape(self._reveal_cut,s.cut[1],0,s.cut[3],h)
    if both then shape(self._reveal_left,0,0,s.left[3],h) end
    if shown and self._cell_surface and (repair or self._reveal_crop~=p) then
        local height=80*p
        if not set_slice(self._reveal_cut,RIGHT[1],height)
            or (both and not set_slice(self._reveal_left,LEFT[1],height)) then return false end
        self._reveal_crop=p
    end
    if repair or self._reveal_shown~=shown then
        self._reveal_bg:set_visible(shown)
        self._reveal_cut:set_visible(shown)
        if both then self._reveal_left:set_visible(shown) end
        self._reveal_shown=shown
    end
    return true
end

local function draw_tile(self,g,s)
    local whole=whole_tile(self,g)
    if self._whole_tile~=nil and self._whole_tile~=whole and not discard_sides(self) then return false end
    self._whole_tile=whole
    if not piece(self,self._root,"_cell_bg",TILE_NAME,0,whole and TILE_CROP) then return false end
    if whole then
        shape(self._cell_bg,0,0,g.w,g.h)
    else
        if not piece(self,self._root,"_cell_cut","cell_cut",0,RIGHT) then return false end
        shape(self._cell_bg,unpack(s.background));shape(self._cell_cut,unpack(s.cut))
        if self._cell_both then
            if not piece(self,self._root,"_cell_left_cut","cell_left_cut",0,LEFT) then return false end
            shape(self._cell_left_cut,unpack(s.left))
        elseif not retire(self,self._root,"_cell_left_cut","cell_left_cut") then return false end
    end
    if self._progress~=nil then
        if not live(self._recharge_reveal) then
            if self._root:child(REVEAL_NAME) then return false end
            self._recharge_reveal=self._root:panel({name=REVEAL_NAME,layer=1})
        end
        shape(self._recharge_reveal,0,g.h*(1-self._progress),g.w,g.h*self._progress)
        if not self:_sync_reveal(s,self._progress,true) then return false end
        self._recharge_reveal:set_visible(true)
    elseif live(self._recharge_reveal) then
        self._recharge_reveal:set_visible(false)
    end
    return true
end

local function advance_recharge(self,text,progress)
    local g=self._geometry
    self._progress=progress
    local s=self:_cell_shapes(self._icon_descriptor)
    shape(self._recharge_reveal,0,g.h*(1-progress),g.w,g.h*progress)
    if not self:_sync_reveal(s,progress,false) then return false end
    if self._expected_value.source~=text then
        self._expected_value=self:_fit(self._value,"value",text,23*self._tile)
    end
    return true
end

function Row:_render_cell(label,value,progress,selected,icon)
    if not self:_live() or not self._geometry then return end
    -- As with a full repaint, verify the result here and again at handoff.
    -- Any drift falls through to the complete repair path on the same tick.
    progress=finite(progress) and math.min(1,math.max(0,progress)) or nil
    if self._verified and self._cell_layout_seen==self._geometry
        and self._selected==(selected==true) and self._icon_descriptor==icon
        and self._expected_label and self._expected_label.source==(label or "")
        and self._expected_value and self.verify==Row.verify and self._verify_cell==Row._verify_cell then
        local text=value or "--"
        if self._progress==progress and self._expected_value.source==text then
            if self:verify() then return end
        elseif self._progress~=nil and progress~=nil and live(self._recharge_reveal) then
            local ok,updated=pcall(advance_recharge,self,text,progress)
            if ok and updated and self:verify() then return end
        end
    end
    self._progress=progress
    self._selected=selected==true
    self._icon_descriptor=icon
    local ok,complete=pcall(function()
        local g=self._geometry
        shape(self._root,g.x,g.y,g.w,g.h)
        if icon and not live(self._icon) then
            self._icon=self._root:bitmap({name="icon",layer=2,texture=icon.texture,texture_rect=icon.rect})
        end
        local s=self:_cell_shapes(icon)
        local drawn,valid=pcall(draw_tile,self,g,s)
        if not drawn or not valid then
            -- Never mix a straight cell with an angled reveal, or vice versa.
            if not self._cell_surface or not discard_sides(self) then return false end
            self._cell_surface=nil
            if not draw_tile(self,g,s) then return false end
        end
        shape(self._label,unpack(s.label));shape(self._value,unpack(s.value))
        self._expected_label=self:_fit(self._label,"label",label or "",12*self._tile)
        self._expected_value=self:_fit(self._value,"value",value or "--",23*self._tile)
        self._label:set_visible(icon==nil)
        self._label:set_color(self._selected and ACCENT or DIM);self._label:set_alpha(1)
        if type(self._value.set_align)=="function" then self._value:set_align("center") end
        self._value:set_visible(true);self._value:set_color(WHITE);self._value:set_alpha(1)
        if live(self._icon) then
            if icon then
                self._icon:set_image(icon.texture,unpack(icon.rect))
                shape(self._icon,unpack(s.icon))
                self._icon:set_color(self._selected and ACCENT or WHITE);self._icon:set_alpha(1)
            end
            self._icon:set_visible(icon~=nil)
        end
        shape(self._track,unpack(s.track));shape(self._fill,unpack(s.fill))
        self._track:set_color(DIM);self._track:set_alpha(.38)
        self._fill:set_color(ACCENT);self._fill:set_alpha(1)
        self._track:set_visible(false);self._fill:set_visible(false)
        self._root:set_visible(true)
        self._cell_layout_seen=g
        return true
    end)
    self._verified=ok and complete and self:verify()
end

-- Owned pulse mirror. The source alpha/scale belong to the consumer; this pure
-- row only places a distinct bitmap over the equipped icon and certifies it.
function Row:render_grenade_flash(alpha, scale, event_mode)
    if not self:_live() or not self._geometry or not self._tile then return false end
    if not finite(alpha) or alpha < 0 or alpha > 1 then return false end
    local icon = self._icon_descriptor
    if type(icon) ~= "table" or type(icon.texture) ~= "string" or type(icon.rect) ~= "table" then
        return self:_hide_grenade_flash()
    end
    local s = self:_cell_shapes(icon)
    local base = s.icon
    if not base or base[3] <= 0 or base[4] <= 0 then return self:_hide_grenade_flash() end
    local mode = event_mode == true and "event" or "legacy"
    local x, y, w, h, color
    if mode == "event" then
        x, y, w, h = base[1], base[2], base[3], base[4]
        color = EVENT_COLOR
    else
        local k = finite(scale) and clamp(scale * .5, .5, 1) or 1
        w, h = base[3] * k, base[4] * k
        if w <= 0 or h <= 0 then return self:_hide_grenade_flash() end
        x = base[1] + (base[3] - w) * .5
        y = base[2] + (base[4] - h) * .5
        color = WHITE
    end
    local ok = pcall(function()
        if not live(self._grenade_flash) then
            self._grenade_flash = self._root:bitmap({name=FLASH_NAME, layer=FLASH_LAYER})
        end
        local flash = self._grenade_flash
        flash:set_shape(x, y, w, h)
        flash:set_image(icon.texture, unpack(icon.rect))
        flash:set_color(color)
        flash:set_alpha(alpha)
        flash:set_layer(FLASH_LAYER)
        flash:set_visible(true)
    end)
    if not ok then
        self._flash_active = false
        return false
    end
    self._flash_texture = icon.texture
    self._flash_rect = {icon.rect[1], icon.rect[2], icon.rect[3], icon.rect[4]}
    self._flash_shape = {x, y, w, h}
    self._flash_alpha = alpha
    self._flash_mode = mode
    self._flash_active = true
    self._flash_rejected = nil
    return true
end

local function hide_flash(flash)
    flash:set_visible(false)
end

function Row:_hide_grenade_flash(rejected)
    self._flash_active = false
    self._flash_rejected = rejected == true
    local flash = self._grenade_flash
    if live(flash) then pcall(hide_flash, flash) end
    return true
end

-- All lookups and calls are covered by the same protected read. A failure
-- anywhere invalidates the flash, including a hidden flash still on screen.
local function verify_flash(self, flash)
    if not self._flash_active then return flash:visible() == false end
    if not self._root or flash:parent() ~= self._root then return false end
    if self._root:child(FLASH_NAME) ~= flash then return false end
    local shape = self._flash_shape
    if type(shape) ~= "table" or #shape ~= 4 or not rect(flash,shape) then return false end
    if flash:visible() ~= true then return false end
    local alpha = flash:alpha()
    if not finite(alpha) or math.abs(alpha - self._flash_alpha) > .005 then return false end
    local color = flash:color()
    if not color then return false end
    local expected = self._flash_mode == "event" and EVENT_COLOR or WHITE
    if not finite(color.r) or math.abs(color.r - expected.r) > .001
        or not finite(color.g) or math.abs(color.g - expected.g) > .001
        or not finite(color.b) or math.abs(color.b - expected.b) > .001 then return false end
    if flash:layer() ~= FLASH_LAYER then return false end
    local texture = flash:texture_name()
    if texture ~= self._flash_texture then
        local desired = Idstring(self._flash_texture)
        if not desired or texture:key() ~= desired:key() then return false end
    end
    -- An absent atlas getter is native; the producer binds the crop via
    -- set_image. If a getter exists, require all four live coordinates.
    local crop = self._flash_rect
    if type(crop) ~= "table" or #crop ~= 4 then return false end
    local getter = flash.texture_rect
    if type(getter) == "function" then
        local x,y,w,h = getter(flash)
        return near(x,crop[1]) and near(y,crop[2]) and near(w,crop[3]) and near(h,crop[4])
    end
    return true
end

function Row:_verify_grenade_flash()
    if self._flash_rejected == true then return false end
    local flash = self._grenade_flash
    if not live(flash) then return not self._flash_active end
    local ok, result = pcall(verify_flash, self, flash)
    return ok and result == true
end

function Row:animate_recharge(value,progress)
    if not self._tile or not finite(progress) then return false end
    local g=self._geometry
    if not g or self._progress==nil or not self._expected_value then return false end
    local reveal=self._recharge_reveal
    if not live(reveal) or not live(self._value) then return false end
    if not self:_verify_cell() then return false end
    progress=math.min(1,math.max(0,progress))
    local text=value or "--"
    local ok,updated=pcall(advance_recharge,self,text,progress)
    return ok and updated and self:_verify_cell()
end

local function background(self,p,name,r,crop)
    local root=self._root
    if not live(p) or p:parent()~=root or root:child(name)~=p or not p:visible() or p:layer()~=0
        or not style(p,self._tile_tint,self._tile_alpha) then return false end
    if crop and self._cell_surface and not self._cell_surface:matches(p,crop) then return false end
    if r then return rect(p,r) end
    return geom(p,0,0,self._geometry.w,self._geometry.h)
end

local function reveal_piece(self,p,name,r,h,shown,crop)
    if not p or not alive(p) or p:parent()~=self._recharge_reveal or p:name()~=name then return false end
    if not geom(p,r[1],0,r[3],h) or not style(p,ORANGE,REVEAL_ALPHA) then return false end
    if crop and self._cell_surface then
        if not self._cell_surface:matches(p) then return false end
        if shown and (self._reveal_crop~=self._progress or not slice_matches(p,crop[1],80*self._progress)) then
            return false
        end
    end
    return p:visible()==shown and p:layer()==1
end

local function verify_cell_body(self)
    if not self:_live() or not self._geometry or not cell_attached(self) then return false end
    local g=self._geometry
    local s=self:_cell_shapes(self._icon_descriptor)
    if self._whole_tile~=whole_tile(self,g) then return false end
    if self._whole_tile then
        if not background(self,self._cell_bg,TILE_NAME,nil,TILE_CROP)
            or live(self._cell_left_cut) or live(self._cell_cut) then return false end
    else
        if not background(self,self._cell_bg,TILE_NAME,s.background)
            or not background(self,self._cell_cut,"cell_cut",s.cut,RIGHT) then return false end
        if self._cell_both then
            if not background(self,self._cell_left_cut,"cell_left_cut",s.left,LEFT) then return false end
        elseif live(self._cell_left_cut) then return false end
    end
    if not self._root:visible() or not geom(self._root,g.x,g.y,g.w,g.h) then return false end
    local label_ok,lw,lh=rect(self._label,s.label)
    if not label_ok then return false end
    local value_ok,vw,vh=rect(self._value,s.value)
    if not value_ok then return false end
    local lp,le=self._label,self._expected_label
    local vp,ve=self._value,self._expected_value
    if not verify_text(lp,le,true,lw,lh) then return false end
    if not verify_text(vp,ve,true,vw,vh) then return false end
    if not self._value:visible() or not style(self._value,WHITE,1) then return false end
    if type(self._value.align)~="function" or self._value:align()~="center" then return false end
    if self._track:visible() or self._fill:visible() then return false end
    if self._progress~=nil then
        local progress=self._progress
        local fill_h=g.h*progress
        local shown=progress>0
        local rv=self._recharge_reveal
        if not live(rv) or rv:parent()~=self._root then return false end
        if rv:layer()~=1 or not rv:visible() then return false end
        local ra=rv:alpha()
        if not finite(ra) or math.abs(ra-1)>.005 then return false end
        if not near(rv:x(),0) or not near(rv:y(),g.h*(1-progress))
            or not near(rv:w(),g.w) or not near(rv:h(),fill_h) then return false end
        local need_left=self._cell_both==true and s.left[3]>0 and s.left[4]>0
        local bg,cut,left=self._reveal_bg,self._reveal_cut,self._reveal_left
        if not reveal_piece(self,bg,"reveal_background",s.background,fill_h,shown)
            or not reveal_piece(self,cut,"reveal_cut",s.cut,fill_h,shown,RIGHT) then return false end
        if need_left then
            if not reveal_piece(self,left,"reveal_left",s.left,fill_h,shown,LEFT) then return false end
        elseif live(left) then return false end
        -- Reject foreign, missing and repeated handles without allocating
        -- a pair of dictionaries and three boxes on each pre/post check.
        local has_bg,has_cut,has_left=false,false,false
        for _,child in pairs(rv:children()) do
            if child==bg and not has_bg then has_bg=true
            elseif child==cut and not has_cut then has_cut=true
            elseif need_left and child==left and not has_left then has_left=true
            else return false end
        end
        if not has_bg or not has_cut or has_left~=need_left then return false end
    elseif live(self._recharge_reveal) and self._recharge_reveal:visible() then
        return false
    end
    if self._icon_descriptor then
        local p=self._icon
        if not live(p) or not p:visible() or self._label:visible() or not rect(p,s.icon)
            or not style(p,self._selected and ACCENT or WHITE,1) then return false end
        local texture=p:texture_name()
        if texture~=self._icon_descriptor.texture and texture:key()~=Idstring(self._icon_descriptor.texture):key() then return false end
    elseif self._label:visible()~=true or not style(self._label,self._selected and ACCENT or DIM,1)
        or (live(self._icon) and self._icon:visible()) then return false end
    if not self:_verify_grenade_flash() then return false end
    return true
end

function Row:_verify_cell()
    local ok,result=pcall(verify_cell_body,self)
    return ok and result==true
end

-- A measured quantity can stay in its tile only with the same ink budget.
-- cell_width sets the new text for measurement; the caller checks all rows
-- after fitting, and performs a full presentation on any refused write.
function Row:sync_stock_value(value)
    if not self._verified or self._cell_layout_seen ~= self._geometry or not self._tile
        or not self._cell_both or self._progress ~= nil or not self._expected_value
        or self.verify ~= Row.verify or self._verify_cell ~= Row._verify_cell then return false end
    local ink = self._cell_value_w
    local width = self:cell_width(value, self._tile, true)
    if width ~= self._geometry.w or self._cell_value_w ~= ink then return false end
    self._expected_value = self:_fit(self._value, "value", value, 23 * self._tile)
    return true
end

function Row:destroy()
    remove(self._parent,self._root)
    self._root=nil;self._parent=nil
    self._label=nil;self._value=nil;self._track=nil;self._fill=nil
    self._cell_bg=nil;self._cell_cut=nil
    self._cell_surface=nil;self._cell_layout_seen=nil
    self._cell_left_cut=nil
    self._recharge_reveal=nil
    self._reveal_bg=nil;self._reveal_left=nil;self._reveal_cut=nil
    self._whole_tile=nil;self._reveal_crop=nil
    self._reveal_shown=nil
    self._cell_shapes_cache=nil
    self._grenade_flash=nil
    self._flash_texture=nil;self._flash_rect=nil
    self._flash_shape=nil;self._flash_alpha=nil;self._flash_active=nil
    self._flash_mode=nil
    self._flash_rejected=nil
end

kyohud.hud.equipment_component=C
