"""Fondu through the actual mission markers, sequence player and overlay clock."""
import unittest
from itertools import product

import test_hud_subtitles_native as native


# The real BLT dispatcher wraps after registration. The stock host collects
# pre/post observers until bind_hooks; install only the two missing primitives.
ROUTE = """
-- Keep the callable stable after OverrideFunction, just as Hooks.lua does
-- when the placement observer is already registered on show_text.
local target,bridge=CoreSubtitlePresenter.OverlayPresenter,{}
function Hooks:GetFunction(c,k) return c[k] end
function Hooks:OverrideFunction(c,k,f)
    if c~=target or k~='show_text' then c[k]=f;return end
    bridge[k]=f
    for _,entry in ipairs(Hooks._all) do
        if entry.class==c and entry.method==k then entry.class=bridge end
    end
    c[k]=function(...) return bridge[k](...) end
    local get=self.GetFunction
    function self:GetFunction(cls,name)
        if cls==c and name==k then return f end
        return get(self,cls,name)
    end
end
local P=getmetatable(panel_double).__index
local gradient=P.gradient
function P:gradient(cfg)
    local p=gradient(self,cfg);p._points=cfg.gradient_points;return p
end
"""


def scene(*, client=False, enabled=True, size=(1920,1080), scale=1, before=''):
    chunks=native.fixture.game_chunks(native.METHODS,native.FULL)
    # Match the real chunk source, not the fixture's @pd2/ prefix.
    chunks=[(k, 'assert(loadstring([==['+v+']==],"@'+k+'.lua"))()')
            if k==native.SUB+'presenter' else (k,v) for k,v in chunks]
    chunks.append(('test/route',ROUTE+before))
    vm=native.boot(True,chunks,size,scale,client,None)
    vm.globals().kyohud.settings.enable_subtitles=enabled
    vm.execute("""
        sm=managers.subtitle; p=sm:presenter();r=kyohud.hud.runtime
        function fade() return u.ws:panel():child('kyohud_subtitles') end
        function native_text()
            local q=u.box:child('label');return q and q:text() or ''
        end
        function shown()
            local box=fade(); if not notice_gui.visible(box) or not u.ws:visible() then return '' end
            local t=box:child('caption');return notice_gui.visible(t) and t:text() or ''
        end
        function check(expected)
            local box=assert(fade(),'no owned caption');local t=assert(box:child('caption'))
            local s=assert(box:child('shadow'));local b=assert(box:child('shade'))
            assert(native_text()=='' and shown()==expected and s:text()==expected,'missing/duplicate')
            assert(notice_gui.visible(s) and notice_gui.visible(b) and t:layer()>s:layer() and s:layer()>b:layer())
            assert(s:x()>t:x() and s:y()>t:y() and t:align()=='center')
            local _,_,w,h=t:text_rect();assert(w>0 and w<=t:w()+.5 and h<=t:h()+.5)
            assert(box:x()>=0 and box:y()>=0 and box:y()+box:h()<=u.ws:panel():h()+.5)
            assert(math.abs(box:x()+box:w()/2-u.box:w()/2)<.6 and box:w()<=u.box:w()+.5)
            assert(b:w()==box:w() and b:h()==box:h() and b._points[2].a==0 and b._points[#b._points].a==0)
            assert(b._points[4].a>.6 and b._points[#b._points-2].a==b._points[4].a)
            for _,key in ipairs({'top','bottom'}) do
                local line=box:child(key);assert(notice_gui.visible(line) and line:h()<=2 and line._points)
            end
            return box
        end
    """)
    return vm


def dial_scene(size, scale, *, owned=True, client=False, extra=''):
    # The subtitle host already drives the game clock and HUD dispatcher.
    # Supply the stock dial and its manager writers before mod registration.
    import test_hud_suspicion_native as dial
    chunks = dict(dial.game_chunks())
    before = '\n'.join('assert(loadstring([==[' + chunks[key] + ']==],"@lib/' +
                       (dial.HUD if key == dial.HUD else 'managers/hudmanagerpd2') + '.lua"))()'
                       for key in (dial.HUD, 'HUDManager:_create_suspicion', 'HUDManager:set_suspicion'))
    vm=scene(before=before+'\n'+extra, size=size, scale=scale, enabled=owned, client=client)
    vm.execute("""
        settings=kyohud.settings
        settings.enable_suspicion=true
        local P=getmetatable(panel_double).__index
        local rect=P.rect
        function P:rect(cfg)
            local q=rect(self,cfg);if cfg.alpha~=nil then q:set_alpha(cfg.alpha) end;return q
        end
        function P:center() return self:center_x(),self:center_y() end
        function P:set_center(x,y) self:set_center_x(x);self:set_center_y(y) end
        function P:top() return self:y() end
        function P:set_texture_rect(...) self._crop={...} end
        function managers.localization:to_upper_text(id) return string.upper(self:text(id)) end
        sounds={}
        hud._sound_source={post_event=function(_,event) sounds[#sounds+1]=event end}
        hud:_create_suspicion()
    """)
    return vm


class SubtitleFade(unittest.TestCase):
    def test_idle_lane_tracks_settings_without_waiting_for_a_page(self):
        scene().execute("""
            u.frame(.06,0)
            local kh=kyohud
            local lane=assert(kh._subtitle_lane);local h=lane.b-lane.t
            assert(not kh._subtitle_bounds)
            kh.settings.enable_subtitles=false;r:refresh_settings(hud);u.frame(.06,0)
            assert(not kh._subtitle_lane and not kh._subtitle_bounds)
            kh.settings.enable_subtitles=true;kh.settings.subtitle_size=30
            r:refresh_settings(hud);u.frame(.06,0)
            assert(kh._subtitle_lane==lane and lane.b-lane.t>h and not kh._subtitle_bounds)
        """)

    def test_dialogue_does_not_move_existing_buffs_cards_or_score(self):
        vm=dial_scene((1920,1080),1,client=False)
        vm.execute("""
            local kh,g=kyohud,notice_gui
            settings.enable_buffs=true;settings.buff_position_x=50;settings.buff_position_y=85
            settings.killfeed_mode=1;settings.show_total_score=true;settings.score_position_y=100
            for i=1,6 do kh:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
            kh:add_kill('Patrouille',25,false);u.frame(.06,0)
            for i=1,10 do u.frame(.06,0) end -- settle the card entrance
            local positions={}
            local function snapshot(first)
                local seen={}
                g.walk_combat(function(n)
                    if n._kind~='text' or not g.visible(n) then return end
                    local text=n:text()
                    if text=='Patrouille' or text=='SCORE TOTAL' or text:match('^v%d$') then
                        local x,y=g.origin(n)
                        local key=n
                        if first then positions[key]={x,y} end
                        local pos=assert(positions[key])
                        assert(pos[1]==x and pos[2]==y,text..' moved '..pos[1]..','..pos[2]..' -> '..x..','..y)
                        seen[text]=true
                    end
                end)
                assert(seen.Patrouille and seen['SCORE TOTAL'])
                for i=1,6 do assert(seen['v'..i]) end
            end
            snapshot(true)
            u.drama:play_subtitle('long',5);u.frame(.06,.16);check(sm.__player.__previous_subtitle:string());snapshot()
            u.toggle(false);u.frame(.06,0);assert(not kh._subtitle_bounds);snapshot()
            u.toggle(true);u.frame(.06,0);assert(kh._subtitle_bounds);snapshot()
        """)

    def test_crowded_hold_preserves_the_page_cards_and_every_buff(self):
        from test_hud_r12_detection import bind_hold, interaction_sources
        for size,scale,style,icon,count,labels in (
                ((1920,1080),1,2,32,6,True), ((1280,720),.95,1,32,6,False),
                ((2560,1080),1.05,2,40,6,True), ((1920,1080),1,1,40,10,True),
                ((1920,1080),1,2,40,13,True), ((1600,900),1.05,1,32,24,True),
                ((1920,1080),1,2,40,50,True)):
            with self.subTest(size=size,style=style,icon=icon,count=count):
                vm=bind_hold(dial_scene(size,scale,client=style==1,extra=interaction_sources()))
                vm.globals().style,vm.globals().icon=style,icon
                vm.globals().count,vm.globals().labels=count,labels
                vm.execute("""
                    local kh,g=kyohud,notice_gui
                    settings.show_total_score=true;settings.show_best_streak=false
                    settings.killfeed_mode=1;settings.combat_style=style;settings.icon_size=icon
                    settings.score_position_x=65;settings.score_position_y=100
                    settings.buff_position_x=50;settings.buff_position_y=85;settings.enable_buffs=true
                    -- Arrivals on the same tick use their id as tie breaker (a10 precedes a2).
                    for i=1,count do kh:add_buff('a'..(10+i),{texture='a'..i},nil,nil,true,false,'v'..i) end
                    if labels then kh._buffs.a11.label_text,kh._buffs.a11.label_placement='HP+',kh.BUFF_LABEL_TIMER end
                    kh:add_kill('Patrouille',25,false);u.frame(.06,0)
                    local score,row=kh._heist_score_view,kh._killfeed_row
                    local function bounds(n)
                        local x,y=g.origin(n);return x,y,x+n:w(),y+n:h()
                    end
                    local function label(text)
                        local leaf
                        g.walk_combat(function(n)
                            if n._kind=='text' and n:text()==text and g.visible(n) and
                                (not leaf or n:layer()>leaf:layer()) then leaf=n end
                        end)
                        return assert(leaf,text)
                    end
                    local first,score_text=label('v1'),label('SCORE TOTAL')
                    -- Keep exactly the pre-hold inventory, including the existing
                    -- row's +N cell when space was already exhausted.
                    local total=count==50 and 44 or count
                    local more=total<count and label('+'..(count-total))
                    for i=1,total do label('v'..i) end
                    local x0,y0=g.origin(first);local sx,sy=g.origin(score_text)
                    local card_y=row.panel:world_y()
                    local function check_score()
                        local x,y=g.origin(score_text)
                        assert(score==kh._heist_score_view and g.visible(score_text) and x==sx and y==sy)
                        assert(row==kh._killfeed_row and g.visible(row.panel) and kh._heist_score_total==30)
                    end
                    local function page() u.drama:play_subtitle('long',5);u.frame(.003,.16) end
                    if labels then page() end
                    hud:set_suspicion(.8);local prompt=hold();hud:set_interaction_bar_width(1,3)
                    if not labels then page() end
                    local b=bar();local q=r._root_panel:child('kyohud_suspicion')
                    local function crowded(ending)
                        check(sm.__player.__previous_subtitle:string());check_score()
                        local rect=assert(kh._subtitle_bounds)
                        assert(g.visible(q) and q:bottom()+4<=prompt:y())
                        assert(g.visible(b)~=ending and not hud._hud_interaction._interact_circle)
                        local x,y=g.origin(first)
                        assert(x==x0 and y==y0 and row.panel:world_y()==card_y,'hold shifted combat')
                        local _,cy,_,cb=bounds(label('Patrouille'))
                        assert(cb<=rect.t or cy>=rect.b,'killfeed over caption')
                        local cards
                        for j=1,kh._placement.count do
                            local a=kh._placement[j]
                            if a.kind=='cards' then cards=a end
                        end
                        assert(cards and cards.top<=cy+.01 and cards.bottom>=cb-.01)
                        local previous,last_y,last_bottom=0,0,0
                        for i=1,total+(more and 1 or 0) do
                            local n=i>total and more or label('v'..i)
                            assert(g.visible(n))
                            local x,y,right,bot=bounds(n)
                            if y>=last_bottom then previous,last_bottom=0,0 end
                            assert(y+.001>=last_y and x+.001>=previous and right<=r._root_panel:w(),'buff order/edge')
                            previous,last_y=right,y
                            if labels and i==1 then bot=select(4,bounds(label('HP+'))) end
                            last_bottom=math.max(last_bottom,bot)
                            assert(y>rect.t+28*(kh._subtitle_lane.b-kh._subtitle_lane.t)/52,'buff over first line')
                            assert(right<=b:x() or x>=b:right() or bot<=prompt:y() or y>=b:bottom(),'buff over hold')
                            assert(right<=q:x() or x>=q:right() or bot<=q:y() or y>=q:bottom(),'buff over suspicion')
                            assert(bot<=cards.top or y>=cards.bottom,'buff over cards')
                        end
                    end
                    u.frame(.001,.001);crowded(false)
                    local allocations=_alloc_count()
                    for i=1,12 do u.frame(1/60,0);crowded(false) end
                    assert(_alloc_count()==allocations and label('v1')==first,'rebuilt stable display')
                    local hold_x,hold_y=g.origin(first)
                    local row_x,row_y=g.origin(row.panel)
                    u.toggle(false);u.frame(.001,0);check_score()
                    assert(not kh._subtitle_bounds and first:world_x()==hold_x and first:world_y()==hold_y)
                    assert(row.panel:world_x()==row_x and row.panel:world_y()==row_y)
                    if icon==40 and count<=13 then
                        local band=assert(kh.hud.crew:get_buff_exclusions(kh._combat_root or kh._panel)).band
                        local _,_,_,last=bounds(label('HP+'))
                        assert(band.valid and last<=band.y)
                        local _,cy,_,cb=bounds(label('Patrouille'))
                        assert(first:world_y()>=cb or last<=cy)
                        assert(row.panel:world_y()>=b:bottom()+3.99 or row.panel:bottom()<=prompt:y())
                    end
                    u.toggle(true);u.frame(.001,0);crowded(false)
                    hud:hide_interaction_bar(labels);hud:remove_interact();u.frame(.01,0)
                    if labels then
                        assert(g.visible(kh.hud.interaction.line));crowded(true)
                        u.frame(.61,0);u.frame(.001,0);assert(not kh.hud.interaction.line:visible())
                    end
                    assert(first:world_x()==x0 and g.visible(first),'stale side offset')
                    u.toggle(false);u.frame(.06,0);check_score()
                    local x,y=g.origin(label('v1'));assert(x==x0 and y==y0 and label('v1')==first)
                    assert(table.concat(sounds,',')=='hud_suspicion_start')
                """)

    def test_remote_bag_does_not_displace_buffs_during_or_after_hold(self):
        from test_hud_r12_detection import bind_hold, interaction_sources
        vm = bind_hold(dial_scene((1920,1080),1,client=True,extra=interaction_sources()))
        vm.execute("""
            local k,c,g=kyohud,kyohud.hud.crew,notice_gui
            settings.enable_buffs=true;settings.icon_size=32
            settings.buff_position_x=50;settings.buff_position_y=85
            DB={has=function() return true end}
            local bag
            k.hud.carry.crew_label=function() return bag end
            for i=1,3 do k:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
            k._buffs.a1.label_text,k._buffs.a1.label_placement='M.Dmg+',k.BUFF_LABEL_TIMER
            local function step()
                u.frame(.61,0);u.frame(.06,0)
                assert(c._render_verified and g.visible(c._root) and not c:_combat_conflict())
                for _,leaf in ipairs(k._buff_views[1]) do
                    if leaf._kind=='bitmap' and g.visible(leaf) then return leaf end
                end
                error('missing buff')
            end
            local icon=step()
            local x,y=g.origin(icon)
            local function stable()
                assert(step()==icon and icon:world_x()==x and icon:world_y()==y,'buff moved')
            end
            bag='Artefact';stable()
            local badge=c._cards[2]._carry_badge.root
            assert(g.visible(badge) and badge:world_x()+badge:w()<x)
            local ox,oy=icon:x(),icon:y()
            icon:set_shape(ox+badge:world_x()-x,oy+badge:world_y()-y,icon:w(),icon:h())
            assert(c:_combat_conflict(),'actual overlap with bag ignored')
            icon:set_shape(ox,oy,icon:w(),icon:h())
            local prompt=hold();u.drama:play_subtitle('long',5);u.frame(.06,.16)
            stable();assert(g.visible(prompt) and g.visible(bar()) and k._subtitle_bounds)
            hud:hide_interaction_bar(false);hud:remove_interact();u.toggle(false)
            stable();assert(g.visible(badge) and not k._subtitle_bounds)
            bag=nil;stable();assert(not g.visible(badge))
        """)

    def test_fixed_lanes_with_and_without_dialogue(self):
        from test_hud_r12_detection import bind_hold, interaction_sources
        for timer,mode,n,size in product((False,True),(1,2),(1,3,6),(32,40)):
            with self.subTest(timer=timer,mode=mode,n=n,size=size):
                vm=bind_hold(dial_scene((1920,1080),1,client=timer,extra=interaction_sources()))
                vm.globals().timer,vm.globals().n,vm.globals().size=timer,n,size
                vm.globals().settings.killfeed_mode=mode
                vm.execute("""
                    local k,g=kyohud,notice_gui
                    settings.enable_buffs=true;settings.icon_size=size;settings.buff_position_y=83
                    for i=1,n do k:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
                    k._buffs.a1.label_text,k._buffs.a1.label_placement='Dodge',k.BUFF_LABEL_TIMER
                    u.frame(.06,0)
                    local function icon(i)
                        for _,leaf in ipairs(k._buff_views[i]) do
                            if leaf._kind=='bitmap' and g.visible(leaf) then return leaf end
                        end
                        error('missing icon '..i)
                    end
                    local xs,ys={},{}
                    for i=1,n do xs[i],ys[i]=g.origin(icon(i)) end
                    local x,y=xs[1],ys[1]
                    hud:set_suspicion(.6);u.frame(.001,0)
                    local q=r._root_panel:child('kyohud_suspicion');local meter=q:y()
                    local prompt=timer and mask() or hold()
                    local b=bar()
                    local line=b:y()
                    for step,dt in ipairs({.001,.06,.003,.06}) do
                        if step==3 then u.drama:play_subtitle('long',5) end
                        u.frame(dt,step==3 and .16 or 0)
                        assert(g.visible(b) and g.visible(prompt) and b:y()==line)
                        assert(g.visible(q) and q:y()==meter and q:bottom()+4<=prompt:y(),'detection moved')
                        if step>=3 then assert(k._subtitle_bounds) else assert(not k._subtitle_bounds) end
                        local last=0
                        for i=1,n do
                            local item=icon(i);local ix,iy=g.origin(item)
                            assert(ix==xs[i] and iy==ys[i],'buff moved')
                            assert(item:w()>=math.min(size,34) and item:w()==item:h(),'small icon')
                            for _,leaf in ipairs(k._buff_views[i]) do
                                if g.visible(leaf) then
                                    if leaf._kind=='text' and leaf:text()=='v'..i then
                                        assert(leaf:font_size()>=math.min(15,size*.38)-.01,'small value')
                                    end
                                    local _,top=g.origin(leaf)
                                    local lane=assert(k._subtitle_lane)
                                    assert(lane.t>=b:bottom()+3.98,'dialogue overlaps hold')
                                    assert(top>lane.t+28*(lane.b-lane.t)/52 and top+leaf:h()<=r._root_panel:h()-55,'buff outside lower lane')
                                end
                            end
                            assert(ix>=last and ix+item:w()<=r._root_panel:w())
                            last=ix+item:w()
                        end
                    end
                    if timer then hud:hide_progress_timer_bar(false);hud:remove_progress_timer()
                    else hud:hide_interaction_bar(false);hud:remove_interact() end
                    u.frame(.06,0)
                    local rx,ry=g.origin(icon(1))
                    assert(not g.visible(b) and x==rx and y==ry and q:y()==meter)
                """)

    def test_wide_native_prompts_leave_the_caption_and_buff_flanks_clear(self):
        from test_hud_r12_detection import bind_hold, interaction_sources
        for timer,late,mode in product((False,True),(False,True),(1,2)):
            with self.subTest(timer=timer,late=late,mode=mode):
                vm=bind_hold(dial_scene((1920,1080),1,extra=interaction_sources()))
                vm.globals().timer,vm.globals().late=timer,late
                vm.globals().settings.killfeed_mode=mode
                vm.execute("""
                    local kh,g=kyohud,notice_gui
                    settings.enable_buffs,settings.buff_position_x,settings.buff_position_y=true,50,85
                    settings.show_total_score,settings.score_position_y=true,100
                    settings.combat_style,settings.icon_size=2,40
                    for i=1,6 do kh:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
                    kh._buffs.a1.label_text,kh._buffs.a1.label_placement='HP+',kh.BUFF_LABEL_TIMER
                    u.frame(.06,0);u.drama:play_subtitle('long',5);u.frame(.003,.16)
                    local meter=kh.hud.suspicion
                    assert(kh:suspicion_top(r._parent_panel,r._root_panel:w(),r._root_panel:h(),
                        meter.max_width,meter.max_height),'no room for detection before hold')
                    hud:set_suspicion(.8)
                    local prompt=timer and mask() or hold()
                    kh:_start_special_banner(s.time,{label='Alert',multikill_style=true},false)
                    kh:_start_medal_card(s.time,{label='Award',icon={texture='mark',rect={0,0,20,20}}},false)
                    -- Native tap/cancel wording can change between combat draws.
                    if late then u.frame(.06,0) end
                    local draws=g.draws
                    if timer then
                        hud:show_progress_timer({text='Maintenez [J] pour mettre votre masque'})
                        hud:set_progress_timer_bar_width(.5,1.5)
                    else
                        hud:show_interact({text='Maintenez [J] pour attacher le civil'})
                        hud:set_interaction_bar_width(1,3)
                    end
                    local _,_,w,h=prompt:text_rect()
                    local x,y=prompt:center_x()-w/2,prompt:center_y()-h/2
                    assert(w>bar():w() and g.visible(prompt) and g.visible(bar()))
                    for _,dt in ipairs({.001,.06}) do
                        u.frame(dt,0)
                        if late and dt==.001 then assert(g.draws==draws,'unexpected extra draw') end
                        local p,rect=kh._placement,assert(kh._subtitle_bounds)
                        local kind=settings.killfeed_mode==2 and 'impact' or 'cards'
                        local buffs,cards=0,0
                        for i=1,p.count do
                            local a=p[i]
                            if a.kind=='buffs' or a.kind==kind or a.kind=='banner' or a.kind=='medal' then
                                local edge=a.kind=='buffs' and rect.t+28*(kh._subtitle_lane.b-kh._subtitle_lane.t)/52 or rect.b
                                assert(a.bottom<=rect.t or a.top>=edge,'over caption: '..a.kind)
                                assert(a.right<=x or a.left>=x+w or a.bottom<=y or a.top>=y+h,'over prompt: '..a.kind)
                                if a.kind=='buffs' then buffs=buffs+1 elseif a.kind==kind then cards=cards+1 end
                            end
                        end
                        assert(buffs>0 and cards==1 and g.visible((kh._killfeed_row or kh._dynamic_feed).panel))
                        local root=g.combat()
                        for i=1,6 do assert(g.count_in(root,'v'..i)>0) end
                        assert(g.count_in(root,'ALERT')>0 and g.count_in(root,'AWARD')>0)
                        assert(g.visible(r._root_panel:child('kyohud_suspicion')) and g.visible(bar()))
                    end
                """)

    def test_banner_medal_and_five_kills_keep_the_live_meter_during_a_hold(self):
        from test_hud_r12_detection import bind_hold, interaction_sources
        for late,mode in product((False,True),(1,2)):
            vm=bind_hold(dial_scene((2560,1080),1.05,extra=interaction_sources()))
            vm.globals().late=late
            vm.globals().settings.killfeed_mode=mode
            vm.execute("""
                local kh,g=kyohud,notice_gui
                settings.combat_style,settings.icon_size=2,40
                settings.score_position_x,settings.score_position_y=65,100
                settings.show_total_score,settings.show_best_streak=true,false
                settings.enable_buffs,settings.buff_position_x,settings.buff_position_y=true,50,85
                for i=1,6 do kh:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
                kh._buffs.a1.label_text,kh._buffs.a1.label_placement='HP+',kh.BUFF_LABEL_TIMER
                for i=1,5 do kh:add_kill('Patrouille',25,false) end
                u.frame(.06,0);u.drama:play_subtitle('long',5);u.frame(.003,.16)
                local function detect()
                    local m=kh.hud.suspicion
                    assert(kh:suspicion_top(r._parent_panel,r._root_panel:w(),r._root_panel:h(),
                        m.max_width,m.max_height),'no room for detection')
                    hud:set_suspicion(.8)
                end
                if not late then detect() end
                local prompt=hold();hud:set_interaction_bar_width(1,3)
                kh:_start_special_banner(s.time,{label='Alert',multikill_style=true},false)
                kh:_start_medal_card(s.time,{label='Award',icon={texture='mark',rect={0,0,20,20}}},false)
                if late then u.frame(.06,.06);detect() end
                local meter=assert(r._root_panel:child('kyohud_suspicion'))
                assert(g.visible(meter) and meter:bottom()<prompt:y())
                for i=1,6 do
                    u.frame(.06,.06)
                    assert(g.visible(meter) and meter:bottom()<prompt:y(),'lost detection on announcement')
                    local seen={}
                    g.walk_combat(function(n)
                        if n._kind=='text' and g.visible(n) then seen[n:text()]=(seen[n:text()] or 0)+1 end
                    end)
                    assert(seen.ALERT and seen.AWARD and seen['HP+'])
                    if settings.killfeed_mode==2 then
                        assert(seen.Patrouille==1 and seen['×6']==1 and not kh._killfeed_row)
                        -- The cumulative score and the heist total happen to match here.
                        assert(seen['+130']==2 and g.count_in(kh._dynamic_feed.panel,'+130')==1)
                    else
                        assert(seen.Patrouille==5 and not kh._dynamic_feed)
                    end
                    local p=kh._placement
                    for j=1,p.count do
                        local a=p[j]
                        if a.kind=='medal' or a.kind=='banner' or a.kind=='cards' or a.kind=='impact' then
                            assert(a.right<=meter:x() or a.left>=meter:right() or a.bottom<=meter:y() or a.top>=meter:bottom())
                            for k=1,p.count do
                                local b=p[k]
                                if b.kind=='buffs' or b.kind=='hold' or b.kind=='caption' then
                                    assert(a.right<=b.left or a.left>=b.right or a.bottom<=b.top or a.top>=b.bottom)
                                end
                            end
                        end
                    end
                end
                assert(table.concat(sounds,',')=='hud_suspicion_start')
            """)

    def test_idle_meter_clears_the_current_page_without_a_combat_draw(self):
        for size, scale, radius in (((1920,1080),1,250), ((2560,1080),1.05,291), ((1280,720),.95,291)):
            for owned in (True, False):
                with self.subTest(size=size, owned=owned):
                    vm=dial_scene(size,scale,owned=owned,client=not owned)
                    vm.globals().radius=radius
                    vm.execute("""
                        local kh=kyohud;local settings=kh.settings
                        settings.enable_killfeed=false;settings.enable_buffs=false;settings.circle_radius=radius
                        u.frame(6);hud:set_suspicion(.6)
                        local meter=assert(r._root_panel:child('kyohud_suspicion'))
                        local y=meter:y()
                        for _,feed in ipairs({false,true}) do
                            settings.enable_killfeed=feed;settings.show_total_score=false
                            u.frame(.06);assert(not kh._killfeed_row and meter:y()==y)
                            u.drama:play_subtitle('long',4);u.frame(.003,.16)
                            local text=sm.__player.__previous_subtitle:string()
                            if settings.enable_subtitles then check(text) else assert(native_text()==text) end
                            local bounds=assert(kh._subtitle_bounds)
                            assert(bounds.parent==r._parent_panel and kh._update_acc>0)
                            if settings.enable_subtitles then
                                assert(meter:bottom()+7.99<=bounds.t and meter:y()==y,'unstable meter')
                            else
                                assert(meter:bottom()+7.99<=bounds.t,'meter covers the native page')
                            end
                            local moved=meter:y();u.frame(.06,0)
                            assert(meter:y()==moved and moved>=r._root_panel:h()*.5+35)
                            u.toggle(false);u.frame(.003,0)
                            assert(not kh._subtitle_bounds and meter:y()==y,'stale page')
                            assert(meter==r._root_panel:child('kyohud_suspicion') and notice_gui.visible(meter))
                            assert(meter:child('value'):text()=='60%' and not hud._hud_suspicion._suspicion_panel:visible())
                            u.toggle(true);u.frame(.003,0)
                            assert(kh._subtitle_bounds and meter:y()==moved)
                            u.frame(.08,4.2)
                            assert(not kh._subtitle_bounds and meter:y()==y,'expired page')
                            assert(table.concat(sounds,',')=='hud_suspicion_start')
                        end
                    """)

    def test_compact_default_keeps_the_native_page_and_user_size(self):
        for long in (False, True):
            with self.subTest(two_lines=long):
                vm=scene();vm.globals().two=long
                vm.execute(r"""
                    if two then u.drama:play_subtitle('long',4) else u.mission() end
                    u.frame(.16)
                    local page=sm.__player.__previous_subtitle
                    local text=page:string();local box=check(text)
                    assert((text:find('\n',1,true)~=nil)==two)
                    local label=box:child('caption');local _,_,w,h=label:text_rect()
                    assert(label:font_size()==20 and box:child('shadow'):font_size()==20, 'default font')
                    assert(box:h()==math.ceil(h)+8 and box:w()>=w+24, 'compact padding')
                    local lane=assert(kyohud._subtitle_lane)
                    assert(lane.t>=r._parent_panel:h()*.5+64 and lane.b<r._parent_panel:h())
                    local bounds=kyohud._subtitle_bounds
                    assert(bounds.b<=lane.b and bounds.t>=lane.t)
                    if kyohud.settings.enable_buffs then assert(math.abs(bounds.t-lane.t)<.02) end
                    local t=sm.__player.__time
                    kyohud.settings.subtitle_size=24; r:refresh_settings(hud)
                    assert(check(text)==box and label:font_size()==24 and box:child('shadow'):font_size()==24)
                    assert(sm.__player.__time==t and sm.__player.__previous_subtitle==page)
                """)

    def test_marker_time_freeze_fade_replacement_and_clear(self):
        for client in (False,True):
            with self.subTest(client=client):
                scene(client=client).execute("""
                    u.mission();u.frame(.016,.016);local panel=check(short);local a=panel:alpha()
                    assert(a>0 and a<1 and kyohud._subtitle_bounds)
                    u.frame(.4,0);assert(panel:alpha()==a,'advanced on the HUD clock')
                    u.frame(.08,.15);assert(check(short):alpha()==1)
                    local w=panel:w();u.marker('next');u.frame(.008,.04)
                    assert(check(second)==panel and panel:w()>w,'new page did not reuse the panel')
                    u.frame(.125,1.9);assert(check(second):alpha()<1 and panel:alpha()>0)
                    u.frame(.008,.08);assert(shown()=='' and native_text()=='' and not kyohud._subtitle_bounds)
                    u.marker('short');u.frame(.016);check(short)
                    u.finish();u.frame(.016);assert(shown()=='' and u.done==1 and not sm:enabled())
                """)

    def test_long_pages_match_the_native_text_end_to_end_and_resize(self):
        for start,end,scale in (((1024,768),(1920,1080),.95),((1920,1080),(1024,768),1.05)):
            with self.subTest(start=start):
                a=scene(enabled=False,size=start,scale=scale)
                b=scene(size=start,scale=scale)
                pages=[]
                for action in ["u.drama:play_subtitle('long',4);u.frame(.016,.125)",
                               f'u.resize{end};u.frame(.016,0)']+['u.frame(.016,.25)']*17:
                    for vm in a,b: vm.execute(action)
                    expected=a.eval('native_text()')
                    self.assertEqual(expected,b.eval('shown()'))
                    if expected:
                        b.globals().page=expected
                        b.execute('check(page);assert(kyohud._subtitle_bounds)')
                        if not pages or pages[-1]!=expected: pages.append(expected)
                self.assertGreaterEqual(len(pages),2)
                self.assertEqual(' '.join(' '.join(pages).split()),native.LONG)
                self.assertEqual(b.eval('shown()'),'')

    def test_failed_hide_does_not_leave_a_copy_over_the_native_page(self):
        vm=scene();vm.execute("""
            u.mission();u.frame(.16);local q=check(short)
            q.set_visible=function() error('write failed') end
            kyohud.settings.enable_subtitles=false;r:refresh_settings(hud)
            assert(native_text()==short and shown()=='')
        """)

    def test_preference_and_native_handoff_preserve_player_and_time(self):
        scene().execute("""
            u.mission();u.frame(.1);check(short);u.toggle(false);u.frame(.01)
            assert(shown()=='' and not kyohud._subtitle_bounds)
            u.marker('next');u.frame(.04,.5);u.toggle(true);u.frame(.016,0);check(second)
            local player=sm.__player;local time=player.__time
            kyohud.settings.enable_subtitles=false;r:refresh_settings(hud)
            assert(shown()=='' and native_text()==second and player==sm.__player and player.__time==time)
            kyohud.settings.enable_subtitles=true;u.frame(.008,0)
            assert(shown()=='' and native_text()==second,'stole a live native page')
            u.frame(.016,1.6);assert(native_text()=='')
            u.marker('short');u.frame(.016);check(short)
            local old=u.ws;sm:set_presenter(CoreSubtitlePresenter.DebugPresenter:new());u.frame(.016)
            assert(old.dead and not kyohud._subtitle_bounds and not sm:is_showing_subtitles())
            u.mount();p=sm:presenter();u.marker('next');u.frame(.016);check(second)
        """)

    def test_competing_writer_and_failed_construction_keep_stock(self):
        foreign='local cls=CoreSubtitlePresenter.OverlayPresenter;local prior=cls.show_text;' \
                'function cls:show_text(...) other=(other or 0)+1;return prior(self,...) end'
        vm=scene(before=foreign);vm.execute('u.mission();u.frame(.1)')
        self.assertTrue(vm.eval('other==1 and native_text()==short and not fade()'))
        for fault in ("u.ws:panel():panel({name='kyohud_subtitles'});sentinel=fade()",
                      'local P=getmetatable(panel_double).__index;P.gradient=nil',
                      'kyohud.settings.enable_hud_foundation=false', 'IS_VR=true'):
            with self.subTest(fault=fault):
                scene().execute(fault+""";u.mission();u.frame(.016)
                    assert(native_text()==short and (not sentinel or fade()==sentinel))
                    assert(not fade() or fade()==sentinel or not notice_gui.visible(fade()))
                """)

    def test_user_style_live_layout_and_unchanged_ink(self):
        vm=scene();vm.execute("""
            u.mission();u.frame(.16);local q=check(short);local y=q:y()+q:h()
            local s=kyohud.settings
            s.subtitle_shadow=false;s.subtitle_size=29;s.subtitle_opacity=35;s.subtitle_offset=30
            r:refresh_settings(hud);u.frame(.01,0)
            assert(shown()==short and fade()==q and not q:child('shadow'):visible())
            assert(q:child('caption'):font_size()==29 and math.abs(q:child('shade'):alpha()-.35)<.005)
            assert(math.abs(q:y()+q:h()-(u.box:h()+8-30))<.51)
            local bounds=kyohud._subtitle_bounds;assert(bounds and not bounds.advance)
            local n=0
            for _,item in ipairs({q,q:child('caption'),q:child('shadow'),q:child('shade')}) do
                for _,key in ipairs({'text_rect','set_text','set_shape','set_color','set_alpha','set_visible','font','set_font'}) do
                    local orig=item[key];item[key]=function(...) n=n+1;return orig(...) end
                end
            end
            for i=1,30 do u.frame(.004) end
            assert(n==0 and shown()==short and kyohud._subtitle_bounds==bounds)
            s.subtitle_opacity=0;r:refresh_settings(hud)
            assert(q:child('shade'):alpha()==0 and shown()==short and native_text()=='')
        """)

    def test_foreign_takeover_between_frames_and_direct_text_are_not_mixed(self):
        vm=scene();vm.execute("""
            u.mission();u.frame(.16);check(short)
            local c=CoreSubtitlePresenter.OverlayPresenter;local prior=c.show_text
            c.show_text=function(...) return prior(...) end
            u.frame(.001);assert(shown()=='' and native_text()==short,'lost writer')
            p:show_text('Direct',2);u.frame(.001);assert(native_text()=='Direct' and shown()=='')
        """)

    def test_recover_after_failed_child_creation_and_reject_dead_nodes_before_writes(self):
        vm=scene();vm.execute("""
            local P=getmetatable(panel_double).__index;local grad=P.gradient
            P.gradient=function(self,cfg) if cfg.name=='bottom' then return nil end; return grad(self,cfg) end
            u.mission();u.frame(.016);assert(native_text()==short and shown()=='')
            P.gradient=grad;u.finish();u.frame(.016);u.mission();u.frame(.016);check(short)
            local q=fade():child('caption');local attempts=0
            local raw=alive;alive=function(p) if p==q then return false end;return raw(p) end
            q.set_text=function() attempts=attempts+1;error('dead child') end
            u.marker('next');u.frame(.016);assert(attempts==0 and native_text()==second and shown()=='')
        """)

    def test_new_page_does_not_write_detached_children_before_fallback(self):
        for part in ('caption','shadow','shade','top','bottom'):
            with self.subTest(part=part):
                vm=scene();vm.globals().part=part
                vm.execute("""
                    u.mission();u.frame(.16);local box=check(short)
                    local node=box:child(part);local writes=0
                    assert(alive(node) and node:parent()==box)
                    node.parent=function() return u.box end
                    for _,key in ipairs({'set_text','set_visible','set_font_size','set_shape','set_alpha'}) do
                        local fn=node[key]
                        node[key]=function(...) writes=writes+1;return fn(...) end
                    end
                    u.marker('next');u.frame(.016)
                    assert(native_text()==second and shown()=='' and u.done==0)
                    assert(writes==0,'writes on detached '..part..': '..writes)
                    u.marker('short');u.frame(.016);check(short)
                """)

    def test_mid_layout_detachment_returns_the_page_without_touching_the_lost_label(self):
        scene().execute("""
            u.mission();u.frame(.16);local q=check(short);local t=q:child('caption')
            local write=t.set_text;local n,foreign=0,0
            t.set_text=function(self,...)
                write(self,...);n=n+1;self.parent=function() return u.box end
            end
            for _,key in ipairs({'set_shape','set_font_size','set_visible','text_rect'}) do
                local fn=t[key]
                t[key]=function(...) foreign=foreign+1;return fn(...) end
            end
            u.marker('next');u.frame(.016)
            assert(n==1 and shown()=='' and native_text()==second and u.done==0)
            assert(foreign==0,'caption accessed after detach: '..foreign)
            u.marker('short');u.frame(.016);check(short)
        """)

    def test_next_page_after_handoff_only_replaces_known_native_ink(self):
        for conflict in (False,True):
            with self.subTest(conflict=conflict):
                vm=scene();vm.globals().conflict=conflict
                vm.execute("""
                    u.mission();u.frame(.16);local q=check(short)
                    q:child('top'):hide();u.frame(.001);assert(native_text()==short and shown()=='')
                    local label=u.box:child('label');local previous=label.set_text;local blanks=0
                    label.set_text=function(self,x) if x=='' then blanks=blanks+1 end;return previous(self,x) end
                    if conflict then label:set_text('third party') end
                    u.marker('next');u.frame(.04)
                    if conflict then assert(blanks==0 and native_text()==second and shown()=='')
                    else check(second) end
                    assert(u.done==0);u.finish();u.frame(.125);assert(u.done==1)
                """)

    def test_corrupt_ink_returns_the_current_page_once_no_audio_restart(self):
        for part in ('caption','shadow','shade','top','bottom'):
            with self.subTest(part=part):
                vm=scene();vm.globals().part=part
                vm.execute("""
                    u.mission();u.frame(.1);local box=check(short);local player=sm.__player
                    box:child(part):set_visible(false);u.frame(.005)
                    assert(shown()=='' and native_text()==short and player==sm.__player)
                    assert(u.done==0);u.finish();u.frame(.125);assert(u.done==1)
                """)
