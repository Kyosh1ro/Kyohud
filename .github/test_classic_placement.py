"""Classic placement: exercise the manifest, not just desired coordinates."""
import unittest
from unittest.mock import patch

import test_classic_render as classic
from test_classic_render import runtime


GEOMETRY = r"""
function world(p)
    local x,y,a=0,0,1
    while p do
        assert(alive(p)); x=x+(p.x or 0); y=y+(p.y or 0); a=a*(p.alpha or 1)
        p=p~=native and p.parent or nil
    end
    return x,y,a
end
function top(p) local _,y=world(assert(p));return y end
function close(a,b) assert(math.abs(a-b)<.001, a..' vs '..b) end
function announcements()
    kh:_start_special_banner(clock,{label='Alert',multikill_style=true},false)
    kh:_start_medal_card(clock,{label='Award',icon={texture='mark',rect={0,0,20,20}}},false)
end
function bitmap(texture)
    for _,p in ipairs(leaves('bitmap')) do if p.texture==texture then return p end end
end
native.width,native.height=1198,673.875
kh.settings.circle_radius=250
kh.settings.buff_position_y=83
kh.settings.show_total_score=false
init()
"""


def play(marked=False):
    vm = classic.combat() if marked else runtime()
    vm.execute(GEOMETRY)
    return vm


class RetainedGeometryTests(unittest.TestCase):
    def test_move_without_repainting_either_announcement(self):
        play().execute(r"""
            announcements(); kh:add_kill('Guard',25,false);tick(100.2)
            local a,m,r=assert(label('Alert')),assert(label('Award')),assert(label('Guard'))
            local y,z,t=top(a),top(m),top(r);reset_counts()
            kh.settings.circle_radius=249;tick(100.3)
            close(top(label('Alert')),y-1);close(top(label('Award')),z-1)
            close(top(label('Guard')),t-.55)
            assert(builds==0 and a==label('Alert') and m==label('Award') and r==label('Guard'),
                'repainted '..builds..' primitives on translation')
            kh.settings.circle_radius=250;tick(100.4);close(top(a),y);close(top(m),z)
        """)

    def test_combat_style_switch_repaints_medal_and_banner_without_restarting(self):
        play(True).execute(r"""
            kh.settings.combat_style=1; announcements()
            kh._special_kill_banner.multikill_style=false
            local card=kh._medal_card; card.icon.rotation=135
            local deadline=card.t_end; tick(100.2)
            local old,banner=assert(label('Award')),assert(label('Alert'))
            local special=kh._special_kill_banner; local expires=special.t_end
            kh.settings.combat_style=2; tick(100.3)
            local new_banner=assert(label('ALERT'))
            assert(not alive(banner) and new_banner.color==Color.white)
            assert(#leaves('text',new_banner.parent)==1 and #leaves('gradient',new_banner.parent)==0)
            local arrows=0
            for _,p in ipairs(marks(new_banner.parent)) do
                if p.rect[2]==114 or p.rect[2]==170 then arrows=arrows+1 end
            end
            assert(arrows==6)
            local view=kh._feed_medal_view; local title=view.title
            assert(not alive(old) and title.label=='AWARD' and title.color==Color.white)
            local plates=marks(view.panel); local icon=assert(bitmap('mark'))
            assert(#plates==1 and plates[1].width<view.w*.4 and #leaves('text',view.panel)==1)
            assert(icon.rotation==135 and icon.rect[3]==20 and icon.x+icon.width<=title.x)
            assert(title.x+title.width<=view.x+view.w and plates[1].color==kh.HUD_ACCENT_COLOR)
            assert(card.label=='Award' and card==kh._medal_card and card.t_end==deadline)
            reset_counts(); tick(100.4); assert(builds==0 and title==label('AWARD'))
            kh.settings.combat_style=1; tick(100.5)
            assert(not alive(title) and label('Award') and not alive(new_banner) and label('Alert'))
            assert(kh._special_kill_banner==special and special.t_end==expires)
            assert(card==kh._medal_card and card.t_end==deadline and violations==0)
        """)

    def test_facets_multikill_progress_and_special_priority(self):
        play(True).execute(r"""
            kh.settings.combat_style=2
            for i=1,3 do kh:add_kill('Guard',5,true) end
            local combo=kh._kill_combo
            local function filled()
                local view=kh._feed_banner_view
                local count=0
                for _,p in ipairs(marks(view.panel)) do
                    if p.width==6*(5/6) and p.height==12*(5/6) and p.alpha>.7 and p.color~=Color.black then
                        count=count+1
                        assert(p.x+p.width<=view.title.x or p.x>=view.title.x+view.title.width)
                    end
                end
                return count
            end
            tick(100.2); assert(kh._feed_banner_view.title.label==combo.label:upper())
            assert(filled()==4 and combo.count==3)
            kh:_start_special_banner(clock,{label='Priority',multikill_style=true},false)
            tick(100.4); assert(label('PRIORITY') and filled()==6)
            assert(kh._kill_combo==combo and combo.count==3)
            kh.settings.combat_style=1; tick(100.5)
            assert(label('Priority') and not label('PRIORITY') and filled()==10 and violations==0)
        """)
    def test_multikill_facets_keep_three_slots_inside_each_bevel(self):
        play(True).execute(r"""
            kh.settings.combat_style=2
            for i=1,6 do
                kh:add_kill('Guard',5,true)
                if i>=2 then
                    tick(clock+.2)
                    local view=assert(kh._feed_banner_view)
                    local left,right,lit=0,0,0
                    for _,p in ipairs(marks(view.panel)) do
                        if p.height==12*(5/6) or p.height==14*(5/6) then
                            -- Include unlit outlines and the glow around filled slots.
                            assert(p.x>=view.x+12 and p.x+p.width<=view.x+view.w-12,'edge clearance')
                            if p.width==6*(5/6) and p.height==12*(5/6) and p.color~=Color.black then
                                if p.x+p.width<=view.title.x then left=left+1
                                elseif p.x>=view.title.x+view.title.width then right=right+1
                                else error('arrow over title') end
                                if p.alpha>.7 then lit=lit+1 end
                            end
                        end
                    end
                    assert(left==3 and right==3 and lit==2*math.min(i-1,3))
                    assert(kh._kill_combo.count==i and view.title.label==kh._kill_combo.label:upper())
                end
            end
        """)

    def test_medal_facets_fit_long_titles_and_keep_weapon_chevrons(self):
        play(True).execute(r"""
            kh.settings.combat_style=2
            local mt=getmetatable(native)
            function mt:text_rect() return 0,0,#self.label*self.font_size*.7,self.font_size end
            function mt:set_font_size(v) self.font_size=v end
            local card={label='Through the Shield x12',icon={texture='shield'},color=Color.red}
            kh:_start_medal_card(clock,card,false); tick(100.05)
            local title=assert(label('THROUGH THE SHIELD X12'))
            assert(title.parent==kh._feed_medal_view.panel and title.x>=bitmap('shield').x+bitmap('shield').width)
            tick(100.2); title=kh._feed_medal_view.title
            local _,_,width=title:text_rect(); assert(width<=title.width+.01)
            card.kind=kh.MEDAL_KIND_WEAPON_STREAK; card.icon=nil; card.label='Streak'
            tick(100.3); local view=kh._feed_medal_view
            assert(not bitmap('shield') and view.title.label=='STREAK')
            local arrows=0
            for _,p in ipairs(marks(view.panel)) do
                if p.rect[2]==114 or p.rect[2]==170 then
                    arrows=arrows+1
                    assert(p.x+p.width<=view.title.x or p.x>=view.title.x+view.title.width)
                end
            end
            assert(arrows==3 and #marks(view.panel)==4 and violations==0)
        """)

    def test_icon_data_are_value_keys(self):
        play().execute(r"""
            local mt=getmetatable(native);local make=mt.bitmap
            function mt:bitmap(o)
                local p=make(self,o);if o.texture_rect then p.rect={unpack(o.texture_rect)} end;return p
            end
            local icon={texture='radio',rect={0,1,16,16},rotation=25}
            kh:AddActionEntry('pager_answered','Radio',5,icon);announcements();tick(100.2)
            assert(bitmap('radio').rotation==25 and bitmap('mark').rect[1]==0)
            icon.texture='other';icon.rotation=90;kh._medal_card.icon.rect[1]=7;tick(100.3)
            assert(bitmap('other') and not bitmap('radio') and bitmap('other').rotation==90,'old card icon')
            assert(bitmap('mark').rect[1]==7,'old medal crop')
            icon.rect[2]=8;tick(100.4);assert(bitmap('other').rect[2]==8)
            reset_counts();tick(100.5);assert(builds==0)
        """)

    def test_existing_named_row_is_not_ours(self):
        play().execute(r"""
            local root=kh._combat_root
            local other=root:panel({name='kyohud_cards'});other.foreign=true
            kh:add_kill('Guard',25,false);tick(100.2)
            assert(label('Guard').parent==kh._panel and not kh._killfeed_row,'mounted over foreign row')
            assert(#other.kids==0 and root:child('kyohud_cards')==other and violations==0)
        """)

    def test_constructor_cannot_donate_a_foreign_surface(self):
        play().execute(r"""
            local root=kh._combat_root;local orig=root.panel
            local other=root:panel({name='foreign'});other.foreign=true;local attempts=0
            function other:set_alpha() attempts=attempts+1;error('foreign') end
            function other:panel() attempts=attempts+1;error('foreign') end
            function root:panel() return other end
            announcements();kh:add_kill('Guard',25,false);tick(100.25)
            assert(attempts==0 and violations==0 and #other.kids==0)
            assert(label('Guard') and label('Alert') and label('Award'))
            root.panel=orig;tick(100.35);assert(#leaves(nil,kh._panel)==0 and label('Guard'))
        """)


class SmallSurfaceTests(unittest.TestCase):
    def test_facets_row_switch_preserves_order_and_continuous_total(self):
        for limit in range(1, 6):
            with self.subTest(limit=limit):
                vm = play(True)
                vm.globals().limit = limit
                vm.execute(r"""
                    kh.settings.killfeed_size=limit; kh.settings.combat_style=1
                    for i=1,6 do kh:add_kill('Guard'..i,i,false) end
                    tick(100.2); local old=kh._killfeed_row
                    assert(#leaves('gradient',old.score)==2)
                    kh.settings.combat_style=2; tick(100.3)
                    local row=kh._killfeed_row
                    assert(not alive(old.panel) and row.count==limit and row.score_text=='+21')
                    local sum=marks(row.score)
                    assert(#sum==1 and sum[1].color==kh.KILLFEED_SCORE_COLOR)
                    assert(label('+21').color~=sum[1].color and #leaves('gradient',row.panel)==0)
                    local edge=row.score.x+row.score.width
                    for slot=1,limit do
                        local card=row[slot]; local i=6-limit+slot
                        assert(card.kill==kh._kills[slot] and card.label=='Guard'..i)
                        assert(card.panel.x>=edge and label('+'..i).parent==card.panel)
                        local plates=marks(card.panel)
                        assert(#plates==2 and plates[2].color==kh.HUD_ACCENT_COLOR)
                        assert(label(card.label).x>=plates[2].width)
                        edge=card.panel.x+card.panel.width
                    end
                    reset_counts(); tick(100.4); assert(builds==0 and row==kh._killfeed_row)
                    kh.settings.combat_style=1; tick(100.5)
                    assert(not alive(row.panel) and #leaves('gradient',kh._killfeed_row.score)==2)
                    assert(kh._killfeed_score_total==21 and kh._heist_score_total==21 and violations==0)
                """)

    def test_facets_action_sentry_and_penalty_on_transient_canvas(self):
        play(True).execute(r"""
            kh.settings.combat_style=2; kh.settings.killfeed_size=5
            reject=function(name) return name=='kyohud_cards' end
            kh:AddActionEntry('pager_answered','Radio',5,{texture='radio',rotation=25})
            kh:add_kill('Guard',6,false,nil,nil,nil,nil,'sentry')
            kh:add_kill('Civilian',-1000,false); tick(100.05)
            assert(not kh._killfeed_row and bitmap('radio').rotation==25)
            assert(label('+5').color==kh.STEALTH_KILLFEED_COLOR and label('+6').color==Color.white)
            assert(label('-1000').color==kh.RENDER_CACHES.killfeed_negative_score_color)
            local sum=assert(label('-989')); local plate=marks(kh._panel)[1]
            assert(plate.color==kh.KILLFEED_SCORE_PENALTY_COLOR and sum.color~=plate.color)
            reject=nil; tick(100.3)
            assert(kh._killfeed_row.count==3 and #marks(kh._panel)==0)
            assert(label('-989').parent==kh._killfeed_row.score and violations==0)
        """)

    def test_long_cards_keep_their_score_and_fit_during_entry(self):
        for style in (1, 2):
            with self.subTest(style=style):
                vm = play(True)
                vm.globals().style = style
                vm.execute(r"""
                    kh.settings.combat_style=style
                    kh.settings.killfeed_size=5
                    for i=1,5 do kh:add_kill('Éclaireur '..string.rep('W',30)..i,-1234567,false) end
                    tick(100.05)
                    if style==2 then
                        for slot=1,5 do
                            local card=kh._killfeed_row[slot].panel
                            local faces=marks(card)
                            assert(#faces==2, 'wide clipped card lost its bevel')
                            local name,score=unpack(leaves('text',card))
                            assert(name.x>=faces[2].width and score.x+score.width<=card.width-math.min(6, faces[2].width-2))
                        end
                    end
                    local names,scores=0,0
                    for _,p in ipairs(leaves()) do
                        local x=world(p);assert(x>=0 and x+p.width<=native.width+.001,'entry outside HUD')
                        if p.label=='-1234567' then scores=scores+1 end
                        if p.label and p.label:find('Éclaireur') then
                            names=names+1
                            local _,_,w=p:text_rect();assert(w<=p.width and p.label:sub(-3)=='...','name not fitted')
                        end
                    end
                    assert(names==5 and scores==5);reset_counts();tick(100.2);assert(builds==0)
                    native.width=2400;tick(100.3);assert(label('Éclaireur '..string.rep('W',30)..'5'))
                """)

    def test_tiny_viewport_never_submits_negative_geometry(self):
        for style in (1, 2):
            with self.subTest(style=style):
                vm = play()
                vm.globals().style = style
                vm.execute(r"""
                    kh.settings.combat_style=style
                    kh.settings.icon_size=40;kh.settings.killfeed_size=5;kh.settings.circle_radius=291
                    for i=1,5 do kh:add_kill('Guard'..i,-1234567,false) end
                    announcements()
                    for i,wh in ipairs({{90,72},{174,140},{320,180},{640,360}}) do
                        native.width,native.height=unpack(wh);tick(100+i*.08)
                        assert(#leaves()>10 and #kh._kills==5)
                        for _,p in ipairs(leaves()) do
                            local x,y=world(p)
                            assert(p.width>=0 and p.height>=0 and x>=-.001 and y>=-.001 and
                                x+p.width<=native.width+.001 and y+p.height<=native.height+.001,
                                p.kind..' '..x..','..y..' '..p.width..'x'..p.height)
                        end
                    end
                """)


NATIVE = r"""
local obj={};obj.__index=obj
function element(x,y,w,h,parent)
    return setmetatable({left=x,upper=y,width=w,height=h,shown=true,opacity=1,owner=parent,kids={}},obj)
end
function obj:parent() assert(alive(self));return self.owner end
function obj:visible() assert(alive(self));return self.shown end
function obj:tree_visible() return self:visible() and (not self.owner or self.owner:tree_visible()) end
function obj:alpha() assert(alive(self));return self.opacity end
function obj:w() return self.width end
function obj:h() return self.height end
function obj:child(k) assert(alive(self));return self.kids[k] end
function obj:world_position() assert(alive(self));return self.left,self.upper end
function obj:text() return self.value end
function obj:text_rect() measures=measures+1;return 0,0,self.ink_w,self.ink_h end
function obj:panel() return self.root end
function native:world_position() return 0,0 end
function native:visible() return true end
function native:tree_visible() return true end
local function space(scale,x,y)
    local s=element(0,0,1198,674);s.scale,s.dx,s.dy=scale,x,y;s.root=element(0,0,1198,674);return s
end
safe,full,subspace=space(1,0,0),space(1,-41,-23),space(1,0,0)
function hud:workspace(name) if name=='saferect' then return safe elseif name=='workspace' then return full end end
measures,conversions,reads=0,0,0
managers.gui_data={convert_pos_float=function(self,from,to,x,y)
    assert(alive(from) and alive(to));conversions=conversions+1
    if bad_transform then return nil end
    return (x*from.scale+from.dx-to.dx)/to.scale,(y*from.scale+from.dy-to.dy)/to.scale
end}
subpanel=element(0,0,1198,554,subspace.root)
caption=element(1,1,1198,554,subpanel);caption.value='';caption.ink_w=560;caption.ink_h=48
subpanel.kids.label=caption
presenter={__ws=subspace,__subtitle_panel=subpanel}
managers.subtitle={enabled=function() return true end,visible=function() return true end,
    presenter=function() reads=reads+1;return presenter end}
function feed() kh:add_kill('Card',25,false) end
function settle(t) for i=0,6 do tick(t+i*.05) end end
"""


def mounted():
    vm = play()
    vm.execute(NATIVE)
    return vm


class RetainedCleanupTests(unittest.TestCase):
    def test_refused_removal_clears_only_owned_surfaces_and_retries(self):
        mounted().execute(r"""
            feed();announcements();tick(100.2)
            local root=kh._combat_root;local remove=root.remove
            local cards=assert(root:child('kyohud_cards'))
            local medal=assert(root:child('_feed_medal_view'))
            local banner=assert(root:child('_feed_banner_view'))
            assert(label('Card') and label('Alert') and label('Award'))
            function root:remove(p)
                if p==cards then return false end
                if p==medal then error('busy') end
                if p~=banner then return remove(self,p) end
            end
            kh.settings.enable_killfeed=false;tick(100.3)
            assert(#leaves()==0,'stale graphics after disable')
            kh.settings.enable_killfeed=true;tick(100.4)
            assert(label('Card') and label('Alert') and label('Award'))
            assert(#leaves()==#leaves(nil,kh._panel),'duplicate fallback')
            root.remove=remove;tick(100.5)
            assert(not alive(cards) and not alive(medal) and not alive(banner))
            assert(label('Card') and label('Alert') and label('Award'))
            assert(#leaves(nil,kh._panel)==0 and violations==0)
        """)

    def test_blocked_clear_does_not_overlay_a_second_copy(self):
        mounted().execute(r"""
            feed();announcements();tick(100.2)
            local root=kh._combat_root;local remove=root.remove
            local cards=assert(root:child('kyohud_cards'))
            local medal=assert(root:child('_feed_medal_view'))
            local banner=assert(root:child('_feed_banner_view'))
            local n=#leaves();assert(n>0)
            function root:remove() return false end
            function cards:clear() return false end
            function medal:clear() error('busy') end
            function banner:clear() return false end
            kh.settings.icon_size=40;tick(100.3);tick(100.4)
            assert(#leaves()==n,'painted over blocked surfaces')
            root.remove=remove;tick(100.5)
            assert(not alive(cards) and not alive(medal) and not alive(banner))
            assert(label('Card') and label('Alert') and label('Award') and violations==0)
        """)

    def test_silent_clear_refusal_is_not_proof_of_an_empty_surface(self):
        mounted().execute(r"""
            feed();announcements();tick(100.2)
            local root=kh._combat_root;local remove=root.remove;local n=#leaves()
            assert(n>0);function root:remove() end
            for _,name in ipairs({'kyohud_cards','_feed_medal_view','_feed_banner_view'}) do
                local p=assert(root:child(name))
                if name~='_feed_banner_view' then
                    function p:num_children() return #self.kids end
                end
                function p:clear() end
            end
            kh.settings.icon_size=40;tick(100.3)
            assert(#leaves()==n and #leaves(nil,kh._panel)==0,'duplicate after silent refusal')
            root.remove=remove;tick(100.4)
            assert(label('Card') and label('Alert') and label('Award') and violations==0)
        """)

    def test_partial_mount_removal_error_keeps_a_single_immediate_row(self):
        mounted().execute(r"""
            local root=kh._combat_root;local remove=root.remove
            reject=function(name) return name=='card_1' end
            function root:remove() error('busy') end
            feed();tick(100.2);local old=assert(root:child('kyohud_cards'))
            assert(label('Card').parent==kh._panel and #leaves(nil,old)==0)
            root.remove=remove;reject=nil;tick(100.3)
            assert(not alive(old) and label('Card').parent~=kh._panel and violations==0)
        """)


class RefusedSetterTests(unittest.TestCase):
    def test_refused_move_uses_actual_position_not_a_cached_target(self):
        for kind in ('row', 'medal', 'banner', 'score', 'buff'):
            with self.subTest(kind=kind):
                def positions(fault):
                    vm = mounted()
                    vm.globals().kind, vm.globals().fault = kind, fault
                    return vm.execute(r"""
                        local name,title
                        if kind=='score' then
                            kh.settings.show_total_score=true
                            kh.settings.score_position_x,kh.settings.score_position_y=50,80
                            kh:_record_heist_score(125);name,title='kyohud_heist_score','TOTAL SCORE'
                        elseif kind=='buff' then
                            kh:add_buff('a1',{texture='a1'},10,nil,false,false,'v1')
                            name,title='kyohud_buff_1','v1'
                        elseif kind=='row' then feed();name,title='kyohud_cards','Card'
                        else
                            caption.height=476;caption.ink_w=850
                            feed();announcements();name='_feed_'..kind..'_view'
                            title=kind=='medal' and 'Award' or 'Alert'
                        end
                        tick(100.2);local target=assert(kh._combat_root:child(name))
                        local initial=top(label(title));local n=#leaves()
                        caption.value='dialogue';tick(100.3)
                        if fault then
                            function target:set_position()
                                if fault=='error' then error('refused') end
                                return false
                            end
                        end
                        tick(100.32,.02);tick(100.35,.03)
                        local moved=top(label(title));assert(moved~=initial,'move not applied')
                        assert(#leaves()==n,'duplicate or missing graphics')
                        tick(100.5);local final=top(label(title))
                        caption.value='';settle(100.6);close(top(label(title)),initial)
                        assert(violations==0);return moved,final
                    """)

                expected = positions(None)
                for fault in ('false', 'error'):
                    self.assertEqual(positions(fault), expected)

    def test_refused_slide_or_fade_does_not_stamp_the_row_cache(self):
        for kind in ('slide', 'alpha', 'score'):
            with self.subTest(kind=kind):
                vm = mounted()
                vm.globals().kind = kind
                vm.execute(r"""
                    feed();tick(100.04);local row=assert(kh._killfeed_row)
                    local x,_,a=world(label('Card'));local n=#leaves()
                    local function refuse() return false end
                    if kind=='slide' then row[1].panel.set_position=refuse
                    elseif kind=='alpha' then row[1].panel.set_alpha=refuse
                    else assert(row.score).set_alpha=refuse end
                    tick(100.08);local x2,_,a2=world(label('Card'))
                    assert(x2<x and a2>a and #leaves()==n,'stale slide or fade')
                    assert(label('Card').parent==kh._panel,'no immediate fallback')
                    tick(100.3);assert(label('Card').parent~=kh._panel and #leaves()==n)
                """)

    def test_refused_notice_fade_uses_transient_alpha(self):
        mounted().execute(r"""
            announcements();tick(100.2);local view=assert(kh._feed_medal_view)
            local n=#leaves();function view.panel:set_alpha() return false end
            kh.settings.opacity=.6;tick(100.3)
            local award=assert(label('Award'));assert(award.parent==kh._panel)
            local _,_,a=world(award);assert(#leaves()==n and not alive(view.panel))
            tick(100.4);local _,_,b=world(label('Award'));close(a,b)
        """)


class SubtitleTests(unittest.TestCase):
    def test_only_ink_in_a_visible_workspace_counts(self):
        mounted().execute(r"""
            feed();tick(100.2);local p=assert(label('Card'));local y=top(p);close(y,519.9375)
            caption.value='Two lines';subspace.shown=false;settle(100.3);close(top(p),y)
            subspace.shown=true;subpanel.opacity=0;settle(100.7);close(top(p),y)
            subpanel.opacity=1;caption.opacity=.2;settle(101.1);close(top(p)+p.height,503)
            local n=measures;settle(101.5);assert(n==measures and n>0 and label('Card')==p)
            caption.value='';settle(101.9);close(top(p),y);assert(kh.settings.circle_radius==250)
        """)

    def test_live_translation_keeps_entry_and_handles(self):
        mounted().execute(r"""
            feed();tick(100.05);local p=label('Card');local x,y,a=world(p);reset_counts()
            caption.value='A';caption.ink_h=24;tick(100.10);local n=reads
            tick(100.12,.02);local x2,y2,a2=world(p)
            assert(y2<y and y2>498 and x2<x and a2>a,'missing intermediate motion')
            assert(draws==1 and reads==n and builds==0)
            tick(100.13,0);assert(top(p)<=y2)
            settle(100.2);close(top(p)+p.height,527);assert(p==label('Card'))
            caption.value='A\nB';caption.ink_h=48;tick(100.55);tick(100.57,.02)
            local midway,h=top(p),p.height;kh:add_kill('Next',-30,false);tick(100.61)
            assert(top(label('Card'))<=midway and label('Next'))
            settle(100.7);close(top(label('Next'))+h,503)
            caption.dead=true;settle(101.1);close(top(label('Next')),y)
        """)

    def test_native_transform_and_unavailable_source(self):
        mounted().execute(r"""
            feed();caption.value='Caption';subspace.scale=.5;subspace.dx=299.5;subspace.dy=270
            tick(100.25);local p=assert(label('Card'));close(top(p)+p.height,519.5)
            assert(conversions>=2);bad_transform=true;settle(100.3);close(top(p),519.9375)
            bad_transform=false;subspace.dx=1500;settle(100.7);close(top(p),519.9375)
            subspace.dx=299.5;settle(101.1);close(top(p)+p.height,519.5)
            presenter={};settle(101.5);close(top(p),519.9375)
        """)

    def test_no_native_work_at_idle_or_in_preview(self):
        mounted().execute(r"""
            caption.value='Caption';settle(100);assert(reads==0 and conversions==0)
            kh:DebugSimulate();kh:RefreshHUD();assert(kh._debug_preview_active and reads==0)
            kh:DebugClear();assert(#leaves()==0);feed();tick(100.5);assert(reads>0)
            kh.settings.enable_killfeed=false;local n=reads;settle(100.6);assert(reads==n and #leaves()==0)
        """)

    def test_flat_canvas_and_retained_group_have_same_destination(self):
        mounted().execute(r"""
            feed();announcements();caption.value='Caption';caption.ink_h=24;reject=function() return true end
            tick(100.25);local p=label('Card');local y=top(p);close(y+p.height,527)
            local b,m=top(label('Alert')),top(label('Award'));assert(p.parent==kh._panel)
            reject=nil;tick(100.35);close(top(label('Card')),y);close(top(label('Alert')),b)
            close(top(label('Award')),m);assert(#leaves(nil,kh._panel)==0)
            caption.value='';settle(100.4);close(top(label('Card')),525.9375)
        """)


NOTIFICATIONS = r"""
HudChallengeNotification={init=function() end,close=function() end}
registered=0
for _,k in ipairs({'PostHook','PreHook'}) do
    local register=Hooks[k]
    Hooks[k]=function(self,class,method,id,fn)
        if class==HudChallengeNotification then
            registered=registered+1
            if k=='PostHook' and method=='init' then open_notice=fn end
            if k=='PreHook' and method=='close' then close_notice=fn end
        end
        return register(self,class,method,id,fn)
    end
end
"""


def notifications():
    with patch.object(classic, 'LUA_STUBS', classic.LUA_STUBS + NOTIFICATIONS):
        vm = mounted()
    vm.eval('dofile')((classic.ROOT / 'lua/ky_killfeed_render.lua').as_posix())
    vm.execute(r"""
        function popup(y)
            local surface=element(462,y+23,356,108,full.root)
            local box=element(462,y+23,356,108,surface)
            local bg=element(462,y+23,0,108,surface);box.shown=false
            local o={_ws=full,_panel=surface,_box_bg=bg,_box={_panel=box}}
            assert(registered==2 and open_notice and close_notice,'notification hooks');open_notice(o);return o
        end
    """)
    return vm


class NativeTests(unittest.TestCase):
    def test_notice_open_close_replacement_and_no_repaint(self):
        notifications().execute(r"""
            announcements();feed();local a=popup(425);tick(100.2)
            local card=label('Card');local first=top(card);close(first,525.9375);reset_counts()
            a._box_bg.width=15;tick(100.25);tick(100.27,.02)
            assert(top(card)>first and top(card)<first+25 and builds==0)
            a._box_bg.width=356;a._box._panel.shown=true;settle(100.3)
            close(top(card)-first,537-first);assert(builds==0)
            close_notice(a);local b=popup(435);b._box._panel.shown=true;close_notice(a)
            settle(100.7);close(top(card)-first,547-first)
            b._panel.dead=true;settle(101.1);close(top(card),first)
            assert(a._box._panel.shown and a._box_bg.width==356 and b._panel.upper==458)
        """)

    def test_suspicion_uses_visible_leaves_not_status(self):
        mounted().execute(r"""
            kh.settings.circle_radius=128;announcements();feed()
            local ring=element(499,237,200,200,safe.root);local misc=element(499,237,200,200,ring)
            local eye=element(583,450,32,32,misc);misc.kids.hud_stealth_eye=eye
            hud._hud_suspicion={_suspicion_panel=ring,_misc_panel=misc,_suspicion_value=.5}
            eye.opacity=0;tick(100.2);local card=label('Card');local first=top(card)
            eye.opacity=.1;hud._hud_suspicion._suspicion_value=0;settle(100.3)
            close(top(card)-first,486-first);misc.shown=false;settle(100.7);close(top(card),first)
            misc.shown=true;ring.shown=false;settle(101.1);close(top(card),first)
        """)

    def test_only_cards_move_when_stack_already_clears_two_lines(self):
        mounted().execute(r"""
            caption.value='Two lines';announcements();feed();tick(100.25)
            local a,m,c=label('Alert'),label('Award'),label('Card')
            assert(top(a)>400 and top(m)+m.height<507 and top(c)+c.height<=503,'group covers dialogue')
            close(kh._placement.notices.target,0);assert(kh._placement.feed.target<0)
            reset_counts();settle(100.3);assert(builds==0 and a==label('Alert') and m==label('Award'))
            caption.value='';settle(100.7);close(top(c),525.9375)
        """)

    def test_interaction_and_lower_hud_only_guard_destinations(self):
        mounted().execute(r"""
            feed();caption.value='Two lines'
            local line=element(0,440,1198,64,safe.root);line.value='Interact';line.ink_w=140;line.ink_h=38
            hud._hud_interaction={_hud_panel=element(0,0,1198,674,safe.root)}
            hud._hud_interaction._hud_panel.kids.interact_text=line
            tick(100.25);local c=label('Card');close(top(c),559)
            local team=element(420,580,268,84,safe.root);team.kids.name=element(480,580,110,24,team)
            hud._teammate_panels={{_panel=team}};settle(100.3)
            close(top(c)+c.height,449);line.shown=false;settle(100.7);close(top(c)+c.height,503)
            assert(team.shown and team.opacity==1 and not line.shown)
        """)


class IndependentBlocksTests(unittest.TestCase):
    def test_left_stack_keeps_common_edge_and_solo_anchor(self):
        for style in (1, 2):
            vm = mounted()
            vm.globals().style = style
            vm.execute(r"""
                kh.settings.combat_style=style;kh.settings.killfeed_size=5
                local left,right
                for _,n in ipairs({1,3,5,1}) do
                    while #kh._kills>n do table.remove(kh._kills,1) end
                    while #kh._kills<n do kh:add_kill('GenSec Elite',7,false) end
                    announcements();tick(clock+.25)
                    local b,m,row=kh._feed_banner_view,kh._feed_medal_view,kh._killfeed_row
                    for i=1,n do
                        assert(leaves('text',row[i].panel)[1].label=='GenSec Elite')
                    end
                    local x=world(row.score);local last=row[n].panel
                    local edge=world(last)+last.width
                    close(x+edge,native.width)
                    close(b.x+b.w,m.x+m.w)
                    assert(m.y>b.y+b.h and m.y+m.h<top(last))
                    assert(b.y<top(last) and b.x+b.w<599 and m.x+m.w<599)
                    assert(math.abs(b.x+b.w-599+(style==2 and 193 or 205)*1198/1920)<8)
                    assert(b.h==(style==2 and 26 or 27) and m.h==(style==2 and 22 or 24))
                    assert(last.height<29.04 and kh.settings.icon_size==32)
                    left,right=left or b.x,right or m.x
                    close(b.x,left);close(m.x,right)
                end
                kh._medal_card=nil;tick(clock+.2);close(kh._feed_banner_view.x,left)
                announcements();kh._special_kill_banner=nil;kh._kill_combo=nil
                tick(clock+.2);close(kh._feed_medal_view.x,right);assert(not kh._feed_banner_view)
                kh._medal_card=nil;tick(clock+.2);assert(not kh._feed_medal_view and kh._killfeed_row)
            """)

    def test_reservations_follow_visible_frames_during_return(self):
        mounted().execute(r"""
            feed();announcements();tick(100.2)
            kh._medal_card=nil
            for i=0,12 do
                tick(clock+(i==0 and .05 or 1/60),i==0 and .05 or 1/60)
                local row=kh._killfeed_row.panel
                local p=kh._placement;local box=p[p.count]
                assert(box.kind=='cards' and box.top<=top(row)+.001
                    and box.bottom>=top(row)+row.height-.001)
            end
        """)

    def test_left_stack_matches_mockup_with_and_without_buffs(self):
        mounted().execute(r"""
            kh.settings.combat_style=2
            feed();announcements();tick(100.2)
            local function check()
                local b,m=kh._feed_banner_view,kh._feed_medal_view
                local scale=native.height/1080
                local function snap(x) return math.floor(x+.5) end
                close(b.x+b.w,snap(native.width/2-193*scale));close(b.y,snap(native.height/2+35*scale))
                close(m.y-b.y-b.h,snap(5*scale));close(b.w,snap(248*scale))
                close(b.h,snap(41*scale));close(m.h,snap(36*scale))
                for _,v in ipairs({b,m}) do
                    assert(v.title.font_size%1==0 and v.x%1==0 and v.y%1==0)
                end
                assert(b.title.font_size>=17 and m.title.font_size>=15)
                close(m.x+m.w,b.x+b.w)
            end
            check()
            for i=1,8 do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
            tick(100.4);check()
            native.width,native.height=1920,1080;tick(100.6);check()
        """)

    def test_left_stack_above_timed_buffs(self):
        for count in (7, 8):
            vm = mounted()
            vm.globals().count = count
            vm.execute(r"""
                kh.settings.combat_style=2;kh.settings.killfeed_size=5
                for i=1,count do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
                for i=1,5 do kh:add_kill('GenSec Elite',7,false) end
                announcements()
                for _,words in ipairs({'','Two lines',''}) do
                    caption.value=words
                    for i=0,12 do
                        tick(clock+(i==0 and .05 or 1/60),i==0 and .05 or 1/60)
                        local b,m=assert(label('ALERT')),assert(label('AWARD'))
                        assert(top(b)+b.height<top(m))
                        assert(world(b)+b.width<599 and world(m)+m.width<599)
                        local p=kh._placement
                        for _,q in ipairs(leaves()) do
                            local x,y=world(q)
                            local parent=q.parent
                            while parent and parent.parent~=kh._combat_root do parent=parent.parent end
                            if parent and q.layer>=101 and (parent==kh._panel or parent.name=='kyohud_cards'
                                    or parent.name=='_feed_banner_view' or parent.name=='_feed_medal_view') then
                                for j=1,p.count do
                                    local o=p[j]
                                    if o.kind=='caption' or o.kind=='buffs' then
                                        assert(x+q.width<=o.left or x>=o.right or y+q.height<=o.top or y>=o.bottom)
                                    end
                                end
                            end
                        end
                    end
                end
            """)

    def test_bottom_score_owns_its_lane_when_caption_pushes_six_buffs(self):
        for style in (1, 2):
            with self.subTest(style=style):
                vm = mounted()
                vm.globals().style = style
                vm.execute(r"""
                    local s=kh.settings
                    s.enable_buffs,s.show_total_score,s.show_best_streak=true,true,false
                    s.combat_style,s.score_position_x,s.score_position_y=style,65,100
                    s.buff_position_y,s.circle_radius=85,219
                    for i=1,6 do kh:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
                    kh._buffs.a1.label_text,kh._buffs.a1.label_placement='HP+',kh.BUFF_LABEL_TIMER
                    kh:add_kill('Guard',26,false);tick(100.2)
                    local score=assert(label('TOTAL SCORE'));local x,y=world(score)
                    close(y+score.height,native.height-6-(style==1 and 2 or 3))
                    local buff=assert(label('v3'));local baseline=top(buff)
                    local function check()
                        assert(label('TOTAL SCORE')==score and label('v3')==buff)
                        close(top(score),y);close(world(score),x)
                        local last=assert(label('HP+'))
                        assert(top(last)+last.height<=y-2, 'buff over pinned score')
                        assert(s.score_position_y==100 and label('Guard'))
                    end
                    reset_counts();caption.value='short';caption.height=562;caption.ink_h=32
                    settle(100.3);check();assert(top(buff)~=baseline)
                    caption.value='two lines';caption.height=567;caption.ink_h=50
                    settle(100.7);check();assert(top(label('HP+'))+16<=518 or top(buff)>=568)
                    caption.value='';settle(101.1);check();close(top(buff),baseline)
                    assert(builds==0 and layouts==0 and violations==0)
                    s.score_position_y=80;caption.value='second';settle(101.5)
                    assert(top(label('TOTAL SCORE'))~=y)
                    s.score_position_y=100;tick(101.9);close(top(label('TOTAL SCORE')),y)
                """)

    def test_only_intersecting_score_moves_even_when_content_is_cached(self):
        mounted().execute(r"""
            kh.settings.show_total_score=true;kh:_record_heist_score(125);tick(100.2)
            local p=assert(label('+125'));local y=top(p);reset_counts()
            caption.value='Two lines';settle(100.3);close(top(p),y);assert(builds==0)
            kh.settings.score_position_x,kh.settings.score_position_y=50,80
            settle(100.7);p=label('+125');assert(top(p)>=559 or top(p)+p.height<=503)
            reset_counts();caption.value='';settle(101.1);close(top(p),673.875*.8-13)
            assert(builds==0 and kh.settings.score_position_y==80 and p==label('+125'))
        """)

    def test_buff_obstruction_is_local_and_reversible(self):
        mounted().execute(r"""
            for i=1,5 do kh:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
            tick(100.2);local p=assert(label('v3'));local y=top(p);reset_counts()
            caption.value='Words';settle(100.3)
            assert(top(p)>=559 or top(bitmap('a3'))+35<=503,'buff over caption')
            assert(builds==0 and layouts==0 and kh.settings.buff_position_y==83)
            caption.value='';settle(100.7);close(top(p),y);assert(p==label('v3'))
            feed();announcements();settle(101.1);local c=label('Card')
            close(top(p),y)
            assert(y>=top(c)+c.height+3.99 or top(c)>=top(bitmap('a3'))+38.55,'buff over cards')
            kh.settings.enable_killfeed=false;settle(101.5);close(top(p),y)
        """)

    def test_fixed_timed_buffs_during_burst_and_medal_exit(self):
        for style in (1, 2):
            for size in (32, 34):
                vm = mounted()
                vm.globals().style, vm.globals().size = style, size
                vm.execute(r"""
                    kh.settings.combat_style=style;kh.settings.icon_size=size
                    kh.settings.killfeed_size=5
                    for i=1,5 do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
                    tick(100.2);local y=top(label('v3'));local icon=top(bitmap('a3'))
                    for i=1,5 do kh:add_kill('Zeal heavy swat',1,false) end
                    announcements()
                    local before_exit
                    for i=0,30 do
                        if i==12 then
                            before_exit=top(label('Zeal heavy swat'));kh._medal_card=nil
                        end
                        tick(100.3+i/60,i==0 and .05 or 1/60)
                        close(top(label('v3')),y);close(top(bitmap('a3')),icon)
                        for _,name in ipairs({'Zeal heavy swat','+5','Alert','Award'}) do
                            local q=label(name)
                            if q then
                                assert(top(q)+q.height<=y-3.99 or top(q)>=icon+size+21.99,name..' over buffs')
                            end
                        end
                        assert(label('Zeal heavy swat') and label('+5'))
                        if before_exit then close(top(label('Zeal heavy swat')),before_exit) end
                    end
                """)

    def test_short_host_reticle_and_lower_edge_at_intro(self):
        for size in (34, 40):
            vm = mounted()
            vm.globals().size = size
            vm.execute(r"""
                native.width,native.height=800,450
                caption.width,caption.height,caption.ink_w,caption.value=800,369,520,'Two lines'
                kh.settings.icon_size=size;kh.settings.killfeed_size=5
                for i=1,8 do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
                for i=1,5 do kh:add_kill('GenSec Elite',7,false) end
                announcements();tick(100.05)
                local p=kh._placement
                for i=1,p.count do
                    local q=p[i]
                    if q.kind=='banner' or q.kind=='medal' or q.kind=='cards' then
                        assert(q.left>=0 and q.right<=800 and q.top>=4 and q.bottom<=446)
                        assert(q.top>=289 or q.left>=464 or q.right<=336)
                        for j=1,i-1 do
                            local o=p[j]
                            assert(q.right<=o.left or q.left>=o.right or q.top>=o.bottom or q.bottom<=o.top,
                                q.kind..' overlaps '..o.kind)
                        end
                    end
                end
            """)

    def test_tight_center_keeps_notices_off_buffs_and_caption(self):
        mounted().execute(r"""
            kh.settings.icon_size=38;kh.settings.buff_position_y=80
            for i=1,5 do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
            feed();announcements()
            for _,words in ipairs({'','Two lines',''}) do
                caption.value=words;tick(clock+.2)
                local p=kh._placement
                for i=1,p.count do
                    local q=p[i]
                    if q.kind=='banner' or q.kind=='medal' or q.kind=='cards' then
                        assert(q.left>=0 and q.right<=p.w and q.top>=4 and q.bottom<=p.h-4)
                        assert(q.top>=p.h/2+64 or (q.kind~='cards' and q.right<=p.w/2-64))
                        for j=1,p.count do
                            local r=p[j]
                            if r.kind=='buffs' or r.kind=='caption' then
                                assert(q.right<=r.left or q.left>=r.right or q.top>=r.bottom
                                    or q.bottom<=r.top,q.kind..' overlaps '..r.kind)
                            end
                        end
                    end
                end
            end
        """)

    def test_scaled_intro_with_two_lines_and_wide_feed(self):
        mounted().execute(r"""
            kh.settings.icon_size=40;kh.settings.killfeed_size=5;caption.value='Two lines'
            for i=1,5 do
                kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i)
                kh:add_kill('Zeal heavy swat',1,false)
            end
            announcements()
            for i=0,6 do
                tick(100.01+i*.05)
                local p=kh._placement
                for j=1,p.count do
                    local q=p[j]
                    if q.kind=='banner' or q.kind=='medal' or q.kind=='cards' then
                        assert(q.top>=p.h/2+64 or q.left>=p.w/2+64 or q.right<=p.w/2-64)
                        for _,r in ipairs({p[1],p.buff_box}) do
                            assert(q.right<=r.left or q.left>=r.right or q.top>=r.bottom
                                or q.bottom<=r.top,q.kind..' overlaps '..r.kind)
                        end
                    end
                end
            end
        """)

    def test_held_caption_moves_timer_strokes_faces_and_values_together(self):
        from test_classic_optimizations import timers
        for flat in (False, True):
            with self.subTest(flat=flat):
                vm = timers()
                vm.globals().flat = flat
                vm.execute(r"""
                    local s,rt=kh.settings,kh.hud.runtime
                    s.buff_position_y,s.buff_position_x=85,50
                    s.show_total_score,s.show_best_streak=true,false
                    s.score_position_x,s.score_position_y,s.icon_size,s.circle_radius=65,100,32,219
                    if flat then reject=function() return true end end
                    countdown(6);feed();tick(100.25)
                    local icon,stroke=assert(bitmap('a1')),assert(leaves('polyline')[2])
                    local x0,y0=world(icon)
                    rt._root_panel,rt._parent_panel=native,kh._combat_parent
                    kh.hud.interaction={active={parent=native,host_w=native:w(),host_h=native:h(),
                        x=419,prompt_top=417,width=360,bottom=488}}
                    caption.value='Two lines';caption.ink_w=1198;caption.height=562;caption.ink_h=53
                    local team=element(20,622,630,52,safe.root);team.kids.name=element(20,622,630,52,team)
                    hud._teammate_panels={{_panel=team}}
                    reset_counts()
                    for i=1,5 do
                        tick(100.25+.06*i)
                        local x,y=world(assert(bitmap('a1')))
                        local timer=assert(label(string.format('%.1f',110-clock)))
                        assert(top(timer)+timer.height<510 and top(label('Card'))>=563,'caption collision')
                        close(world(timer),x);close(top(timer),y+34)
                        close(world(label('v1')),x-5.12);close(top(label('v1')),y-19.56)
                        local a,b=math.floor(x-5.12+.5),math.floor(x+32+5.12+.5)
                        local line=assert(leaves('polyline')[2]);local left,top_y=world(line)
                        close(left+line.points[1][1],(a+b)/2);close(top_y+line.points[1][2],math.floor(y-2.56+.5))
                        local frames=0
                        for _,q in ipairs(leaves('gradient')) do
                            if world(q)==a and top(q)==math.floor(y-2.56+.5) then frames=frames+1 end
                        end
                        assert(frames>0 and #leaves('polyline')==12)
                    end
                    kh.hud.interaction.active=nil;caption.value='';tick(100.61)
                    close(world(bitmap('a1')),x0);close(top(bitmap('a1')),y0)
                    if not flat then
                        assert(stroke==leaves('polyline')[2] and icon==bitmap('a1') and builds==0 and clears==0)
                    end
                    assert(violations==0)
                """)

    def test_dynamic_frames_move_with_face_and_timer_on_both_paths(self):
        for flat in (False, True):
            vm = mounted()
            vm.globals().flat = flat
            vm.execute(r"""
                if flat then reject=function() return true end end
                kh:add_buff('timed',{texture='a'},10,nil,false,false,'bonus')
                tick(100.2);local y=top(label('bonus'));caption.value='Text'
                for i=1,6 do
                    tick(100.2+.05*i);local icon=bitmap('a');local t=top(icon)
                    close(top(label('bonus')),t-19.56)
                    local timer=label(string.format('%.1f',110-clock));close(top(timer),t+34)
                    for _,q in ipairs(leaves('gradient')) do assert(math.abs(top(q)-t)<38) end
                end
                assert(math.abs(top(label('bonus'))-y)>30,'timer did not move')
                caption.value='';settle(100.6);close(top(label('bonus')),y)
            """)

    def test_parent_resize_and_loss_during_motion(self):
        mounted().execute(r"""
            feed();tick(100.2);caption.value='Two';tick(100.3);tick(100.32,.02)
            local old=native;local previous=label('Card');local total=kh._heist_score_total
            native=host();native.width,native.height=1198,898.5
            function native:world_position() return 0,0 end
            tick(100.4);close(top(label('Card')),632.25);assert(not alive(previous))
            native.height=673.875;tick(100.5);close(top(label('Card'))+label('Card').height,503)
            kh._combat_root:remove(kh._panel);tick(100.6);close(top(label('Card'))+label('Card').height,503)
            assert(kh._heist_score_total==total and #kh._kills==1 and violations==0)
        """)


class PlacementCostTests(unittest.TestCase):
    def test_only_full_draws_read_caption_during_intermediate_movement(self):
        mounted().execute(r"""
            feed();tick(100.2);caption.value='Caption'
            local card=assert(label('Card'));local y=top(card);local intermediate=0
            reset_counts();reads,measures,conversions=0,0,0
            for i=1,120 do
                local before=draws;tick(100.2+i/60,1/60)
                local next_y=top(card)
                if draws==before and y~=next_y then intermediate=intermediate+1 end
                y=next_y
                assert(reads==draws and conversions==2*draws)
            end
            assert(draws==40 and reads==40 and measures==1)
            assert(intermediate>0 and violations==0);close(y,474.8675)
        """)

    def test_temporary_placement_instrumentation_is_not_exported(self):
        mounted().execute("assert(not kh.StartClassicPlacementProbe and not kh._placement_probe)")

    def test_nested_host_must_actually_belong_to_destination(self):
        mounted().execute(r"""
            local nested=element(0,0,1198,674,safe.root)
            function native:parent() return nested end
            function native:world_position() return 0,10 end
            feed();caption.value='Two';tick(100.25);local c=label('Card');close(top(c)+c.height,493)
            nested.owner=full.root;settle(100.3);close(top(c),519.9375)
            nested.owner=safe.root;settle(100.7);close(top(c)+c.height,493)
        """)

    def test_same_workspace_needs_no_transform_and_hidden_ancestors_win(self):
        mounted().execute(r"""
            kh.settings.circle_radius=128;announcements();feed()
            local ring=element(499,237,200,200,safe.root);local misc=element(499,237,200,200,ring)
            misc.kids.hud_stealth_eye=element(583,450,32,32,misc)
            hud._hud_suspicion={_suspicion_panel=ring,_misc_panel=misc};tick(100.2)
            local c=label('Card');close(top(c),486);assert(conversions==0)
            ring.opacity=0;settle(100.3);close(top(c),458.8375)
        """)

    def test_combined_obstacles_never_force_unrelated_empty_space_to_move(self):
        notifications().execute(r"""
            kh.settings.killfeed_size=5
            for i=1,5 do kh:add_kill(string.rep('W',22)..i,25,false) end
            announcements();tick(100.25);local c=label('Award');local y=top(c)
            local a=popup(395);a._box_bg.width=356;a._panel.left=180;a._panel.width=130
            settle(100.3);close(top(c),y)
        """)


class CongestedPlacementTests(unittest.TestCase):
    def test_infeasible_stack_cannot_travel_across_reticle(self):
        notifications().execute(r"""
            announcements();feed();tick(100.2);local c=label('Card');local first=top(c)
            local ring=element(499,237,200,200,safe.root)
            ring.kids.suspicion_left=element(524,262,150,150,ring)
            hud._hud_suspicion={_suspicion_panel=ring}
            local a=popup(383);a._box_bg.width=356;caption.value='Two lines'
            for i=1,30 do
                tick(100.2+i/60,1/60)
                local view=kh._feed_banner_view
                assert(view.x+view.w<=native.width/2-64 and top(c)>400,'crossing reticle')
            end
            close(top(c),559);assert(top(c)>first and label('Award') and violations==0)
            close_notice(a);settle(100.8);assert(top(label('Award'))<500 and top(c)+c.height<=503)
        """)

    def test_same_text_scale_change_and_new_workspace(self):
        mounted().execute(r"""
            feed();caption.value='Line';caption.scale=1;function caption:font_scale() return self.scale end
            tick(100.25);local c=label('Card');close(top(c)+c.height,503)
            caption.scale=.5;caption.ink_h=24;settle(100.3);close(top(c)+c.height,527)
            local old=native;native=host();native.width,native.height=1280,720
            function native:world_position() return 0,0 end
            function hud:script(id) if id==2 then return {panel=native} end end
            tick(100.7);c=label('Card');close(top(c)+c.height,550)
            assert(#old.kids==0 and kh._heist_score_total==25)
        """)

    def test_timer_and_entry_during_queue_replacement(self):
        notifications().execute(r"""
            feed();announcements();tick(100.25);local a=popup(425);a._box_bg.width=356
            tick(100.3);tick(100.32,.02);local b=label('Alert');local y=top(b)
            kh:_show_medal_card(clock,{label='Second'},false);kh:add_kill('New',-5,false)
            tick(100.35);assert(top(b)<y and label('New') and label('Award'))
            local expires=kh._medal_card.t_end;tick(expires+.01);assert(label('Second') and not label('Award'))
            close_notice(a);settle(expires+.1);assert(label('Second') and kh._heist_score_total==20)
        """)


class MixedWidthTests(unittest.TestCase):
    def test_one_outlier_cannot_collapse_neighboring_frames(self):
        mounted().execute(r"""
            native.width,native.height=320,180;kh.settings.killfeed_size=5
            kh:add_kill(string.rep('W',512),-1234567,false)
            for i=1,4 do kh:add_kill('A'..i,1,false) end
            tick(100.2)
            for _,p in ipairs(leaves()) do assert(p.width>=0,'negative '..p.kind) end
            for i=1,4 do assert(label('A'..i),'short name unnecessarily clipped') end
        """)

    def test_newest_card_in_a_tiny_hud_stays_inside_both_edges(self):
        mounted().execute(r"""
            native.width,native.height=90,72;kh.settings.killfeed_size=5
            for i=1,4 do kh:add_kill('A',1,true) end
            kh:add_kill(string.rep('W',400),-1234567,false)
            tick(100.05)
            for _,p in ipairs(leaves()) do
                local x=world(p)
                assert(p.width>=0 and x>=-.001 and x+p.width<=90.001,'frame '..x..' '..p.width)
            end
        """)


class IdlePlacementTests(unittest.TestCase):
    def test_isolated_buffs_need_no_second_label_pass(self):
        mounted().execute(r"""
            for i=1,5 do kh:add_buff('a'..i,{texture='a'..i},nil,nil,true,false,'v'..i) end
            tick(100.2);local f=kh.BuffLabel;local calls=0
            function kh.BuffLabel(...) calls=calls+1;return f(...) end
            tick(100.3);assert(calls==5,'label reads: '..calls)
            caption.value='Two lines';settle(100.4);assert(top(label('v3'))>=559)
        """)


class AnimationClockTests(unittest.TestCase):
    def test_slide_pauses_without_finite_game_time_then_resumes(self):
        for fault in ('missing', 'error', 'nan', 'infinite'):
            with self.subTest(fault=fault):
                vm = mounted()
                vm.globals().fault = fault
                vm.execute(r"""
                    feed();tick(100.04);local card=assert(label('Card'))
                    local x,y,a=world(card);assert(kh._killfeed_row.moving)
                    local game=TimerManager.game
                    function TimerManager:game()
                        if fault=='missing' then return nil end
                        if fault=='error' then error('unavailable') end
                        return {time=function() return fault=='nan' and 0/0 or math.huge end}
                    end
                    reset_counts();tick(100.06,.02)
                    local u,v,b=world(card);close(x,u);close(y,v);close(a,b)
                    assert(draws==0 and kh._killfeed_row.moving)
                    TimerManager.game=game;tick(100.08,.02)
                    local nx,_,na=world(card);assert(nx<x and na>a and draws==0)
                    tick(100.3);assert(card==label('Card') and not kh._killfeed_row.moving)
                """)

    def test_notice_tween_waits_for_game_clock_without_an_active_row(self):
        mounted().execute(r"""
            announcements();tick(100.2);caption.height=476;caption.ink_w=850;caption.value='Two lines';tick(100.3)
            local medal=assert(label('Award'));local y=top(medal)
            assert(not kh._killfeed_row and kh._placement.moving)
            local game=TimerManager.game;TimerManager.game=nil
            reset_counts();tick(100.32,.02);close(top(medal),y)
            assert(draws==0 and kh._placement.moving)
            TimerManager.game=game;tick(100.34,.02)
            assert(top(medal)~=y and draws==0 and violations==0)
        """)


class IndependentAnimationTests(unittest.TestCase):
    def test_vertical_only_motion_does_not_accelerate_latest_card_fade(self):
        mounted().execute(r"""
            feed();tick(100.3);caption.value='Two lines';tick(100.35)
            local c=label('Card');local x,y,a=world(c);reset_counts()
            tick(100.37,.02);local x2,y2,a2=world(c)
            assert(y2<y and draws==0);close(x2,x);close(a2,a);assert(setters==0)
        """)
