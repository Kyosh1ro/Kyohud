"""Exercise the classic hot paths through the real HUDManager update hook."""
import unittest

from test_classic_placement import mounted, notifications


SETTERS = r"""
local node=getmetatable(native)
point_sets,grad_sets=0,0
function node:set_points(points)
    assert(alive(self) and self.kind=='polyline')
    point_sets=point_sets+1;self.updates=(self.updates or 0)+1
    self.points={unpack(points)}
end
function node:set_gradient_points(stops)
    assert(alive(self) and self.kind=='gradient')
    grad_sets=grad_sets+1
    self.gradient_points=stops
end
function countdown(n)
    for i=1,n do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
    tick(100.2)
    assert(#leaves('polyline')==2*n and #leaves('gradient')==4*n)
end
"""


def timers():
    vm = mounted()
    vm.execute(SETTERS)
    return vm


class TimerReuseTests(unittest.TestCase):
    def test_hot_countdowns_change_points_and_gradients_without_rebuilding(self):
        timers().execute(r"""
            countdown(5)
            local frame,stroke=leaves('gradient')[1],leaves('polyline')[2]
            local old,fill,alpha=stroke.points,frame.gradient_points,stroke.alpha
            local last=old[#old];local x,y=last[1],last[2]
            local face=assert(label('v3'))
            reset_counts()
            for i=1,120 do tick(100.2+i/60,1/60) end
            assert(draws==40 and label('v3')==face)
            assert(#leaves('gradient')==20 and #leaves('polyline')==10)
            assert(builds==0 and clears==0,'reconstructed: '..builds..', cleared: '..clears)
            assert(frame==leaves('gradient')[1] and stroke==leaves('polyline')[2])
            assert(stroke.alpha<alpha and frame.gradient_points~=fill and grad_sets>0)
            assert(point_sets==400 and stroke.points[#stroke.points]~=last)
            close(last[1],x);close(last[2],y)
            for _,p in ipairs(leaves('polyline')) do
                assert(p.parent~=kh._panel and p.updates==40)
            end
        """)

    def test_refused_text_update_cannot_leave_a_stale_countdown(self):
        timers().execute(r"""
            countdown(1);local timer=assert(kh._buff_views[1].timer)
            local old=timer.label;local attempts=0
            function timer:set_text() attempts=attempts+1;return false end
            tick(109.5)
            assert(attempts==1 and not label(old) and label('0.5'),'stale countdown')
            assert(#leaves('polyline')==2 and #leaves('gradient')==4 and violations==0)
        """)

    def test_partial_setter_failure_falls_back_without_duplicates(self):
        for failure in ('points', 'gradient', 'color', 'alpha'):
            with self.subTest(failure=failure):
                vm = timers()
                vm.globals().failure = failure
                vm.execute(r"""
                    countdown(1)
                    local stroke=leaves('polyline')[2];local old=stroke.parent
                    assert(old~=kh._panel);local icon=assert(bitmap('a1'))
                    if failure=='gradient' then
                        leaves('gradient')[3].set_gradient_points=function() return false end
                    elseif failure=='points' then function stroke:set_points() error('refused') end
                    elseif failure=='color' then function stroke:set_color() return false end
                    else function stroke:set_alpha() error('refused') end end
                    tick(109.5);assert(not alive(old))
                    assert(#leaves('polyline')==2 and #leaves('gradient')==4 and bitmap('a1')==icon)
                    local s=leaves('polyline')[2];assert(s.parent==kh._panel and s.color==label('0.5').color)
                    tick(109.6);assert(not alive(s) and #leaves('polyline')==2)
                    assert(leaves('polyline')[2].parent==kh._panel and #leaves('gradient')==4)
                    tick(110.2);assert(#leaves()==0 and violations==0)
                """)

    def test_deferred_loss_then_reset_releases_only_live_owned_slots(self):
        timers().execute(r"""
            countdown(2);local first=leaves('polyline')[1];local owner=first.parent
            local second=leaves('polyline')[3];assert(owner~=second.parent)
            owner:remove(first);reset_counts();tick(100.21,.01);assert(draws==0)
            tick(100.25,.04);assert(#leaves('polyline')==4 and builds==6 and alive(second))
            owner.parent:remove(owner);tick(100.26,.01);assert(#leaves('polyline')==2)
            tick(100.3,.04);assert(#leaves('polyline')==4 and alive(second))
            kh:ResetHeistCombatState();tick(100.31,.01)
            assert(#leaves()==0 and not alive(second) and violations==0)
        """)

    def test_retired_slot_can_change_between_static_timed_and_custom(self):
        timers().execute(r"""
            countdown(1);local b=kh._buffs.a1;local a=leaves('polyline')[1]
            b.t_end,b.duration=nil,nil;tick(100.3)
            assert(not alive(a) and #leaves('polyline')==0 and #leaves('gradient')==4)
            b.t_end,b.duration=110,10;tick(100.4);local s=leaves('polyline')[1]
            assert(s and s.parent~=kh._panel);b.frame_color=Color.white;tick(100.5)
            assert(not alive(s) and #leaves('rect')==4 and #leaves('polyline')==2)
            b.frame_color=nil;tick(100.6);assert(#leaves('rect')==0 and #leaves('polyline')==2)
            kh.settings.enable_buffs=false;tick(100.7);assert(#leaves()==0)
            kh.settings.enable_buffs=true;tick(100.8)
            assert(#leaves('polyline')==2 and #leaves('gradient')==4 and violations==0)
        """)

    def test_unsupported_host_does_not_double_construct_all_timer_slots(self):
        timers().execute(r"""
            getmetatable(native).set_gradient_points=nil
            local attempts=0
            reject=function(name) if name:find('kyohud_timer_',1,true) then attempts=attempts+1 end end
            countdown(5);reset_counts();tick(100.3);tick(100.4)
            assert(builds==60 and #leaves('bitmap')==5 and #leaves('polyline')==10)
            assert(attempts==1,'unsupported timer panels attempted: '..attempts)
        """)


EYE = r"""
feed()
ring=element(499,237,200,200,safe.root)
misc=element(499,237,200,200,ring)
eye=element(583,392,32,32,misc);misc.kids.hud_stealth_eye=eye
lower,projected=0,0
function eye:world_bottom() lower=lower+1;return self.upper+self.height end
function eye:world_position() projected=projected+1;return self.left,self.upper end
hud._hud_suspicion={_suspicion_panel=ring,_misc_panel=misc}
"""


class SuspicionTests(unittest.TestCase):
    def test_distant_eye_is_only_bounded_until_a_leaf_protrudes(self):
        mounted().execute(EYE + r"""
            tick(100.2);local c=label('Card');local first=top(c);close(first,519.9375)
            reset_counts();local first_bound=lower
            for i=1,30 do
                tick(100.2+i/60,1/60);assert(lower-first_bound==draws)
            end
            assert(draws==10 and projected==0,'unnecessary projections: '..projected)
            assert(lower==11 and lower-first_bound==10)
            eye.upper=524;tick(100.75);assert(projected>0 and kh._placement.feed.target~=0)
            settle(100.8);assert(math.abs(top(c)-first)>1)
            eye.upper=392;settle(101.15);close(top(c),first)
        """)

    def test_another_block_can_still_require_the_exact_eye(self):
        mounted().execute(EYE + r"""
            kh.settings.show_total_score=true;kh:_record_heist_score(50)
            kh.settings.score_position_x=50;kh.settings.score_position_y=61
            tick(100.2);local c=label('Card');close(top(c),519.9375)
            local score=assert(label('TOTAL SCORE'));local avoid=top(score)
            assert(projected>0 and kh._placement.score.target~=0)
            eye.opacity=0;settle(100.3);assert(math.abs(top(score)-avoid)>1);close(top(c),519.9375)
        """)

    def test_unknown_bound_falls_back_to_exact_geometry(self):
        for value in ('0/0', 'nil', 'math.huge', 'error("unsupported")'):
            with self.subTest(value=value):
                vm = mounted()
                vm.execute(EYE + 'function eye:world_bottom() return ' + value + ' end')
                vm.execute(r"""
                    eye.upper=524;tick(100.2);local c=assert(label('Card'))
                    assert(projected>0 and math.abs(top(c)-519.9375)>1)
                    misc.opacity=0;settle(100.3);close(top(c),519.9375)
                """)


class SharedReadsTests(unittest.TestCase):
    def test_teammate_siblings_share_only_the_current_parent_walk(self):
        mounted().execute(r"""
            feed();caption.value='Two lines'
            local parent=element(0,554,1198,120,safe.root)
            local team=element(420,580,268,84,parent);local player=element(420,580,268,84,team)
            team.kids.name=element(480,580,110,24,team)
            player.kids.radial_health_panel=element(566,598,52,52,player)
            player.kids.weapons_panel=element(622,598,80,52,player)
            hud._teammate_panels={{_panel=team,_player_panel=player}}
            local line=element(0,440,1198,64,safe.root);line.value='Interact';line.ink_w=140;line.ink_h=38
            hud._hud_interaction={_hud_panel=element(0,0,1198,674,safe.root)}
            hud._hud_interaction._hud_panel.kids.interact_text=line
            local n,spaces=0,0;function parent:alpha() n=n+1;return self.opacity end
            local workspace=hud.workspace
            function hud:workspace(key) spaces=spaces+1;return workspace(self,key) end
            tick(100.2);local c=assert(label('Card'));close(top(c)+c.height,449)
            assert(n==1 and spaces==1,'parent: '..n..', workspace: '..spaces)
            tick(100.21,.01);assert(n==1 and spaces==1)
            parent.opacity=0;settle(100.3);close(top(c),559)
            team.kids.name.owner=safe.root;settle(100.7);close(top(c)+c.height,449)
            team.kids.name.owner=parent;settle(101.1);close(top(c),559)
        """)

    def test_popup_surface_is_verified_once_per_draw(self):
        notifications().execute(r"""
            announcements();feed();local a=popup(383);a._box._panel.shown=true
            local reads=0;function a._panel:alpha() reads=reads+1;return self.opacity end
            tick(100.25);local c=assert(label('Card'));close(top(c)-561.4775,495-470.4375)
            assert(reads==1,'duplicate popup walk: '..reads)
            a._panel.opacity=0;settle(100.35);close(top(c),561.4775)
            a._panel.opacity=1;a._box._panel.owner=element(0,0,400,120,full.root)
            a._box._panel.owner.shown=false;settle(100.75);close(top(c),561.4775)
        """)

    def test_non_text_leaf_uses_native_size_when_available(self):
        mounted().execute(EYE + r"""
            eye.upper=524;local reads=0
            function eye:size() reads=reads+1;return self.width,self.height end
            tick(100.2);local c=label('Card');local first=top(c)
            assert(first~=519.9375 and reads==1,'size reads: '..reads)
            eye.size=12;settle(100.3);close(top(c),first)
            eye.size=function() return nil end;settle(100.7);close(top(c),first)
        """)


class CaptionTransitionTests(unittest.TestCase):
    def test_interrupted_caption_reuses_the_snapped_timer_frame(self):
        timers().execute(r"""
            countdown(1);local icon=assert(bitmap('a1'));local initial=top(icon)
            local frame=leaves('gradient')[1];local stroke=leaves('polyline')[2]
            local peak=initial;reset_counts()
            local target=kh._placement.buffs.target;local changes,moves=0,0
            local owner=frame.parent;local put=owner.set_position
            function owner:set_position(x,y) moves=moves+1;return put(self,x,y) end
            for i=1,36 do
                if i==1 or i==7 then caption.value='Two lines'
                elseif i==4 or i==16 then caption.value='' end
                tick(100.2+i/60,1/60)
                if target~=kh._placement.buffs.target then
                    changes=changes+1;target=kh._placement.buffs.target
                end
                local g=leaves('gradient')[1];local line=leaves('polyline')[2]
                local y=top(icon);peak=math.max(y,peak)
                close(top(g),math.floor(y-2.56+.5))
                close(top(line)+line.points[1][2],top(g))
                close(top(label('v1')),y-19.56)
                assert(#leaves('polyline')==2 and #leaves('gradient')==4)
            end
            close(top(icon),initial);assert(peak-initial>30 and changes==4)
            assert(builds==0 and clears==0,'vertical rebuilds: '..builds)
            assert(frame==leaves('gradient')[1] and stroke==leaves('polyline')[2])
            assert(moves>0 and draws==12 and point_sets==24 and stroke.updates==12)
        """)

    def test_changed_pixel_height_and_lost_slot_during_translation(self):
        timers().execute(r"""
            countdown(1);local icon=bitmap('a1');local y=top(icon);local heights={}
            caption.value='Two lines'
            for i=1,36 do
                if i==3 then local p=leaves('polyline')[1];p.parent:remove(p) end
                if i>=6 then caption.upper=1+(i%10)*.1 end
                tick(100.2+i*.05)
                local frame=leaves('gradient')[1];local line=leaves('polyline')[1]
                local t=top(icon);local upper=math.floor(t-2.56+.5)
                close(top(frame),upper);close(top(frame)+frame.height,math.floor(t+34.56+.5))
                close(top(line)+line.points[1][2],upper);heights[frame.height]=true
                assert(#leaves('polyline')==2 and #leaves('gradient')==4)
            end
            caption.value='';settle(102.1);close(top(icon),y)
            assert(heights[37] and heights[38] and violations==0)
        """)

    def test_hidden_workspace_and_blank_label_skip_geometry(self):
        mounted().execute(r"""
            feed();caption.value='Two lines';local n,positions=0,0
            function caption:alpha() n=n+1;return self.opacity end
            function caption:world_position() positions=positions+1;return self.left,self.upper end
            subspace.shown=false;tick(100.2);local c=label('Card');local first=top(c)
            assert(n==0 and positions==0,'hidden caption read: '..n)
            subspace.shown=true;caption.value='   ';tick(100.3)
            assert(positions==0 and measures==0,'empty caption projected: '..positions)
            caption.value='First';settle(100.4);close(top(c)+c.height,503)
            subspace.shown=false;settle(100.8);close(top(c),first)
            assert(measures==1 and positions>0)
        """)


class TimerFallbackTests(unittest.TestCase):
    def test_refused_removal_does_not_overlay_a_second_frame(self):
        for permanent in (True, False):
            with self.subTest(permanent=permanent):
                vm = timers()
                vm.globals().permanent = permanent
                vm.execute(r"""
                    countdown(1);local stroke=leaves('polyline')[2];local old=stroke.parent
                    local root=kh._combat_root;local remove=root.remove
                    function root:remove(p) if p~=old then return remove(self,p) end end
                    if permanent then kh._buffs.a1.duration=nil;kh._buffs.a1.t_end=nil
                    else function stroke:set_points() return false end end
                    tick(100.3)
                    assert(not alive(stroke),'stale timer after removal refused')
                    assert(#leaves('gradient')==4 and #leaves('polyline')==(permanent and 0 or 2))
                    root.remove=remove;tick(100.4);kh:ResetHeistCombatState();tick(100.5)
                    assert(not alive(old) and #leaves()==0 and violations==0)
                """)

    def test_displaced_timer_never_claims_an_identically_named_panel(self):
        timers().execute(r"""
            countdown(1);local stroke=leaves('polyline')[2];local old=stroke.parent
            local root=old.parent;local name=old.name;root:remove(old)
            local other=root:panel({name=name});other.foreign=true
            caption.value='Two lines';settle(100.3)
            assert(#leaves('polyline')==2 and leaves('polyline')[1].parent==kh._panel)
            assert(#other.kids==0 and point_sets==0 and bitmap('a1'))
            kh:ResetHeistCombatState();tick(100.7)
            assert(alive(other) and root:child(name)==other and #leaves()==0 and violations==0)
        """)

    def test_failed_translation_repaints_in_place_on_the_same_draw(self):
        timers().execute(r"""
            countdown(1);local frame=leaves('gradient')[1];local owner=frame.parent
            function owner:set_position() return false end
            caption.value='Two lines';tick(100.3);tick(100.35)
            assert(not alive(owner) and #leaves('gradient')==4 and #leaves('polyline')==2)
            local g=leaves('gradient')[1];assert(g.parent==kh._panel)
            close(top(g),math.floor(top(bitmap('a1'))-2.56+.5))
            assert(violations==0)
        """)

    def test_reusing_a_cleared_moving_panel_does_not_apply_the_shift_twice(self):
        timers().execute(r"""
            countdown(1);caption.value='Two lines';settle(100.3)
            local stroke=leaves('polyline')[2];local old=stroke.parent
            assert(math.abs(top(old))>30)
            local root=kh._combat_root;local remove=root.remove
            function root:remove(p) if p~=old then return remove(self,p) end end
            function stroke:set_points() return false end
            tick(100.7);assert(not alive(stroke) and #leaves('gradient')==4)
            root.remove=remove;tick(100.8)
            local y=top(bitmap('a1'));local frame=leaves('gradient')[1]
            close(top(frame),math.floor(y-2.56+.5))
            assert(#leaves('polyline')==2 and #leaves('gradient')==4 and violations==0)
        """)
