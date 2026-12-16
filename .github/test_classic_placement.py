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


def play():
    vm = runtime()
    vm.execute(GEOMETRY)
    return vm


class RetainedGeometryTests(unittest.TestCase):
    def test_move_without_repainting_either_announcement(self):
        play().execute(r"""
            announcements(); kh:add_kill('Guard',25,false);tick(100.2)
            local a,m,r=assert(label('Alert')),assert(label('Award')),assert(label('Guard'))
            local y,z,t=top(a),top(m),top(r);reset_counts()
            kh.settings.circle_radius=249;tick(100.3)
            close(top(label('Alert')),y-.55);close(top(label('Award')),z-.55)
            close(top(label('Guard')),t-.55)
            assert(builds==0 and a==label('Alert') and m==label('Award') and r==label('Guard'),
                'repainted '..builds..' primitives on translation')
            kh.settings.circle_radius=250;tick(100.4);close(top(a),y);close(top(m),z)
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
    def test_long_cards_keep_their_score_and_fit_during_entry(self):
        play().execute(r"""
            kh.settings.killfeed_size=5
            for i=1,5 do kh:add_kill('Éclaireur '..string.rep('W',30)..i,-1234567,false) end
            tick(100.05)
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
        play().execute(r"""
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
            caption.value='';settle(100.4);close(top(label('Card')),561.4775)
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
            announcements();feed();local a=popup(383);tick(100.2)
            local card=label('Card');local first=top(card);close(first,561.4775);reset_counts()
            a._box_bg.width=15;tick(100.25);tick(100.27,.02)
            assert(top(card)>first and top(card)<first+25 and builds==0)
            a._box_bg.width=356;a._box._panel.shown=true;settle(100.3)
            close(top(card)-first,495-470.4375);assert(builds==0)
            close_notice(a);local b=popup(393);b._box._panel.shown=true;close_notice(a)
            settle(100.7);close(top(card)-first,505-470.4375)
            b._panel.dead=true;settle(101.1);close(top(card),first)
            assert(a._box._panel.shown and a._box_bg.width==356 and b._panel.upper==416)
        """)

    def test_suspicion_uses_visible_leaves_not_status(self):
        mounted().execute(r"""
            kh.settings.circle_radius=128;announcements();feed()
            local ring=element(499,237,200,200,safe.root);local misc=element(499,237,200,200,ring)
            local eye=element(583,392,32,32,misc);misc.kids.hud_stealth_eye=eye
            hud._hud_suspicion={_suspicion_panel=ring,_misc_panel=misc,_suspicion_value=.5}
            eye.opacity=0;tick(100.2);local card=label('Card');local first=top(card)
            eye.opacity=.1;hud._hud_suspicion._suspicion_value=0;settle(100.3)
            close(top(card)-first,428-403.3375);misc.shown=false;settle(100.7);close(top(card),first)
            misc.shown=true;ring.shown=false;settle(101.1);close(top(card),first)
        """)

    def test_split_only_when_full_group_cannot_fit(self):
        mounted().execute(r"""
            caption.value='Two lines';announcements();feed();tick(100.25)
            local a,m,c=label('Alert'),label('Award'),label('Card')
            assert(top(a)>400 and top(m)+m.height<507 and top(c)>=559,'group covers dialogue')
            reset_counts();settle(100.3);assert(builds==0 and a==label('Alert') and m==label('Award'))
            caption.value='';settle(100.7);close(top(c),561.4775)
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
            close(top(c),561.4775);assert(top(p)>=top(c)+c.height+3.99,'buff over medal')
            kh.settings.enable_killfeed=false;settle(101.5);close(top(p),y)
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
            assert(intermediate>0 and violations==0);close(y,473.96)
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
            misc.kids.hud_stealth_eye=element(583,392,32,32,misc)
            hud._hud_suspicion={_suspicion_panel=ring,_misc_panel=misc};tick(100.2)
            local c=label('Card');close(top(c),519.04);assert(conversions==0)
            ring.opacity=0;settle(100.3);close(top(c),494.3775)
        """)

    def test_combined_obstacles_never_force_unrelated_empty_space_to_move(self):
        notifications().execute(r"""
            kh.settings.killfeed_size=5
            for i=1,5 do kh:add_kill(string.rep('W',22)..i,25,false) end
            announcements();tick(100.25);local c=label('Award');local y=top(c)
            local a=popup(395);a._box_bg.width=356;a._panel.left=80;a._panel.width=130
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
                assert(top(label('Alert'))>400 and top(c)>400,'crossing reticle')
            end
            close(top(c),first);assert(label('Award') and violations==0)
            close_notice(a);settle(100.8);assert(top(label('Award'))<500 and top(c)>=559)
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
            feed();announcements();tick(100.25);local a=popup(383);a._box_bg.width=356
            tick(100.3);tick(100.32,.02);local b=label('Alert');local y=top(b)
            kh:_show_medal_card(clock,{label='Second'},false);kh:add_kill('New',-5,false)
            tick(100.35);assert(top(b)>y and label('New') and label('Award'))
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
            announcements();tick(100.2);caption.value='Two lines';tick(100.3)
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
