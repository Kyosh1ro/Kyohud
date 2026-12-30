"""Combat A: replay the real producer, presentation and throttled HUD callbacks."""
import unittest

from test_classic_placement import GEOMETRY, NATIVE
from test_classic_render import combat


SCENE = r'''
    kh.settings.combat_style=2
    kh.settings.killfeed_size=1
    native.width,native.height=1920,1080
    init()
    local mt=getmetatable(native)
    function mt:set_font_size(v) self.font_size=v;setters=setters+1 end
    function mt:set_shape(x,y,w,h)
        assert(alive(self));self.x,self.y,self.width,self.height=x,y,w,h;setters=setters+1
    end
    function mt:set_w(w) assert(alive(self));self.width=w;setters=setters+1 end
    function mt:text_rect()
        local count=#self.label-select(2,self.label:gsub('[\128-\191]',''))
        return 0,0,count*self.font_size*.51,self.font_size*1.12
    end
    function rgb(p)
        local c=assert(p.color);return string.format('%02X%02X%02X',math.floor(c.r*255+.5),
            math.floor(c.g*255+.5),math.floor(c.b*255+.5))
    end
    function series(n)
        for i=1,n do kh:add_kill('Guard',4,true) end
    end
'''


def scene():
    vm = combat()
    vm.execute(GEOMETRY + NATIVE + SCENE)
    return vm


class CombatSeries(unittest.TestCase):
    def test_numeric_palette_and_live_chevrons_across_three_translations_and_reset(self):
        scene().execute(r'''
            local colors={[2]='8795A3',[3]='BCCDDD',[4]='70C8FF',[5]='35E7FF',
                [6]='B38BFF',[7]='DB74FF',[8]='FF5870',[9]='FF873F'}
            managers.localization={text=function(_,id)
                if id=='ky_hud_combo_chain' then return 'Chaîne' end
                if id:match('^ky_hud_combo_') then return 'Translation '..id:sub(14) end
                return 'ERROR:'..id
            end}
            local seen={}
            for round=1,3 do
                series(1);assert(kh._kill_combo.count==1)
                for n=2,27 do
                    series(1);tick(clock+.42)
                    local view=assert(kh._feed_banner_view)
                    local primary=colors[n] or (n<15 and 'FFD34A' or n<20 and 'FF991B'
                        or n<25 and 'FF2546' or 'F4F9FF')
                    local trim=n>=25 and 'FFD34A' or primary
                    assert(kh._kill_combo.count==n and view.title.color==Color.white)
                    local text=n<=10 and ('Translation '..n..(round==1 and '' or '_'..round))
                        or 'Chaîne ×'..n
                    assert(view.title.label==text:upper(),view.title.label..' vs '..text)
                    local tips,active,rims=0,0,0
                    for _,p in ipairs(marks(view.panel)) do
                        if p.rect[2]==114 or p.rect[2]==170 then
                            if p.alpha>.7 and p.color~=Color.black then
                                assert(rgb(p)==trim,n..' arrow '..rgb(p));active=active+1
                            end
                        elseif p.alpha>.95 then
                            if rgb(p)==primary then tips=tips+1;seen[n]=seen[n] or p.color;assert(seen[n]==p.color)
                            elseif rgb(p)==trim then rims=rims+1 end
                        end
                    end
                    assert(tips==2 and active==2*math.min(3,n-1),n..' tips/arrows '..tips..'/'..active)
                    assert(rims==(n>=25 and 2 or 0))
                    reset_counts();tick(clock+.08);assert(builds==0 and kh._feed_banner_view==view)
                end
                tick(clock+3.01);assert(not kh._feed_banner_view)
            end
            series(2);tick(clock+.3);assert(rgb(marks(kh._feed_banner_view.panel)[2])=='8795A3')
            assert(violations==0)
        ''')

    def test_preview_visits_every_tier_without_replacing_existing_awards(self):
        scene().execute(r'''
            local seen={}
            for i,case in ipairs(kh.DEBUG_BANNER_PREVIEWS) do
                kh:DebugSimulate(0)
                assert(kh._debug_banner_preview_index==i)
                if case.combo>=2 then
                    tick(clock+6);local v=assert(kh._feed_banner_view)
                    assert(v.title.label==kh.combo_label(case.combo,1):upper())
                    seen[case.combo]=rgb(marks(v.panel)[2])
                end
            end
            for i=2,11 do assert(seen[i],'missing preview '..i) end
            assert(seen[2]=='8795A3' and seen[3]=='BCCDDD' and seen[11]=='FFD34A')
            assert(seen[15]=='FF991B' and seen[20]=='FF2546' and seen[25]=='F4F9FF')
            kh:DebugClear();assert(not kh._feed_banner_view and not kh._debug_preview_active)
        ''')

    def test_hybrid_medal_keeps_its_own_slot_clock_and_icon(self):
        scene().execute(r'''
            local award={label='Long shot',color=Color.red,icon={texture='mark',rect={1,2,20,20},rotation=135}}
            kh:_show_medal_card(clock,award,false);tick(100.03)
            local m=assert(kh._feed_medal_view,'no retained medal on entry')
            local icon=assert(bitmap('mark'));local x,y,a=world(m.title)
            assert(a>0 and a<.9 and m.title.color==Color.white)
            reset_counts();tick(100.045,.015)
            local x2,y2,a2=world(m.title);assert(x2>x and a2>a and draws==0 and builds==0);close(y2,y)
            tick(100.25);local mx,my=world(m.title)
            assert(mx>x2 and icon==bitmap('mark') and icon.rotation==135 and icon.rect[1]==1)
            local plates=marks(m.panel)
            assert(#plates==1 and plates[1].width<50 and plates[1].color==Color.red)
            assert(plates[1].x<icon.x and icon.x+icon.width<plates[1].x+plates[1].width)
            assert(plates[1].x+plates[1].width<=m.title.x and m.title.label=='LONG SHOT')
            close(mx+m.title.width,767);close(my,621)
            series(2);tick(100.45)
            local b=assert(kh._feed_banner_view);close(b.y,575);close(b.x+b.w,767)
            assert(b.w==248 and b.h==41 and b.y+b.h<my)
            assert(m==kh._feed_medal_view and award.t_end==101.75);close(top(m.title),my)
            caption.value='Two lines';kh.settings.buff_position_y=60
            for i=1,10 do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
            tick(100.7);close(world(m.title),mx);close(top(m.title),my);close(b.y,575)
            tick(101.6);local _,_,fade=world(m.title);local _,_,full=world(b.title)
            close(fade,.45);close(full,.9);tick(101.62,.02);assert(select(3,world(m.title))<fade)
            tick(101.76);assert(not alive(icon) and not alive(m.panel) and kh._feed_banner_view==b)
            assert(violations==0)
        ''')

    def test_lost_notice_leaves_recover_without_writing_to_dead_objects(self):
        for part in ('title', 'medal_title', 'medal_icon', 'flash', 'left_tip', 'arrow'):
            for advance in (False, True):
                with self.subTest(part=part, advance=advance):
                    vm = scene()
                    vm.globals().part, vm.globals().advance = part, advance
                    vm.execute(r'''
                        series(4)
                        local award={label='Award',icon={texture='mark',rect={0,0,20,20}}}
                        kh:_start_medal_card(clock,award,false);tick(100.3)
                        local b,m=assert(kh._feed_banner_view),assert(kh._feed_medal_view)
                        local medal=part=='medal_title' or part=='medal_icon'
                        local lost=assert(({title=b.title,flash=b.flash,left_tip=b.left_tip,
                            arrow=b.bank[1],medal_title=m.title,medal_icon=bitmap('mark')})[part])
                        assert(alive(lost) and lost.parent==(medal and m.panel or b.panel))
                        local writes=0
                        for _,key in ipairs({'set_color','set_alpha','set_text','set_position','set_shape'}) do
                            local original=lost[key]
                            lost[key]=function(p,...)
                                if not alive(p) then writes=writes+1 end
                                return original(p,...)
                            end
                        end
                        lost.parent:remove(lost)
                        if advance then series(1) end
                        tick(100.4)
                        assert(writes==0,'setter called on retired '..part)
                        local new,card=assert(kh._feed_banner_view),assert(kh._feed_medal_view)
                        assert((new==b)==medal and (card==m)~=medal,'wrong surface replaced')
                        assert(alive(new.title) and alive(new.flash) and alive(card.title) and bitmap('mark'))
                        assert(new.title.label==kh._kill_combo.label:upper() and card.title.label=='AWARD')
                        assert(award.t_end==101.75 and kh._medal_card==award and violations==0)
                        reset_counts();tick(100.7);assert(builds==0 and kh._feed_banner_view==new)
                    ''')

    def test_rect_fallback_replaces_only_the_broken_announcement(self):
        scene().execute(r'''
            kh.hud.runtime.mark_bitmap=nil
            series(4);tick(100.3)
            local b,m=assert(kh._feed_banner_view),assert(kh._feed_medal_view)
            local arrow=assert(b.bank[1]);assert(arrow.kind=='rect' and not b.marks)
            b.panel:remove(arrow);tick(100.4)
            assert(not alive(b.panel) and kh._feed_medal_view==m and alive(m.title))
            b=assert(kh._feed_banner_view);assert(alive(b.bank[1]))
            local tip=b.left_tip;local writes=0
            function tip:set_color() writes=writes+1 end
            b.panel:remove(tip);series(1);tick(100.5)
            assert(writes==0 and not alive(b.panel) and kh._feed_medal_view==m)
            assert(rgb(kh._feed_banner_view.left_tip)=='35E7FF' and violations==0)
        ''')

    def test_dead_title_cannot_verify_a_noop_clear(self):
        scene().execute(r'''
            series(4);tick(100.3)
            local b=assert(kh._feed_banner_view)
            local root=b.root;local remove=root.remove
            b.panel:remove(b.title)
            local n=#leaves(nil,b.panel);assert(n>0)
            function root:remove(q) if q~=b.panel then return remove(self,q) end end
            function b.panel:clear() end
            kh.settings.icon_size=40;tick(100.4)
            assert(b.retiring and not b.cleared and #leaves(nil,b.panel)==n)
            assert(#leaves(nil,kh._panel)==0,'duplicate after silent refusal')
            root.remove=remove;tick(100.5)
            assert(not alive(b.panel) and alive(kh._feed_banner_view.title) and violations==0)
        ''')

    def test_retiring_notices_never_collect_temporary_artwork(self):
        scene().execute(r'''
            series(4);tick(100.3)
            local b,m=assert(kh._feed_banner_view),assert(kh._feed_medal_view)
            local nb,nm=#b.marks,#m.marks
            local root=kh._combat_root;local remove=root.remove
            function root:remove(q)
                if q~=b.panel and q~=m.panel then return remove(self,q) end
            end
            kh.settings.enable_killfeed=false;tick(100.36)
            assert(b.retiring and b.cleared and m.retiring and m.cleared)
            kh.settings.enable_killfeed=true
            for i=1,10 do
                tick(100.36+i*.06)
                assert(label(b.label:upper()).parent==kh._panel and label(m.label:upper()).parent==kh._panel)
                assert(#b.marks==nb and #m.marks==nm,'fallback retained transient marks')
                assert(not alive(b.title) and not alive(m.title) and not kh._notice_motion)
            end
            root.remove=remove;tick(101.02)
            assert(not alive(b.panel) and not alive(m.panel) and #leaves(nil,kh._panel)==0)
            assert(alive(kh._feed_banner_view.title) and alive(kh._feed_medal_view.title) and violations==0)
        ''')

    def test_rejected_combo_write_does_not_commit_a_stale_tier(self):
        for setter in ('set_text', 'set_color', 'set_alpha'):
            with self.subTest(setter=setter):
                vm = scene()
                vm.globals().refuse = setter
                vm.execute(r'''
                    series(4);tick(100.3)
                    local b,m=assert(kh._feed_banner_view),assert(kh._feed_medal_view)
                    local leaf=({set_text=b.title,set_color=b.left_tip,set_alpha=b.bank[1]})[refuse]
                    local attempts=0
                    leaf[refuse]=function() attempts=attempts+1;return false end
                    series(1);tick(100.36)
                    local next=assert(kh._feed_banner_view)
                    assert(attempts==1 and not alive(b.panel) and kh._feed_medal_view==m)
                    assert(next.title.label==kh._kill_combo.label:upper() and rgb(next.left_tip)=='35E7FF')
                    assert(rgb(next.bank[1])=='35E7FF' and next.bank[1].alpha>0)
                    tick(100.7);assert(kh._feed_banner_view==next and kh._killfeed_kills==5 and violations==0)
                ''')

    def test_rejected_motion_is_retried_without_replaying_a_kill(self):
        scene().execute(r'''
            series(5);tick(100.3)
            local b=assert(kh._feed_banner_view)
            local move=b.panel.set_position;local attempts=0
            function b.panel:set_position(...)
                attempts=attempts+1
                if attempts==1 then return false end
                return move(self,...)
            end
            series(1);tick(100.36)
            assert(attempts==1);close(b.panel.x,b.motion_x)
            tick(100.37,.01);assert(attempts==2 and b.panel.x~=0);close(b.panel.x,b.motion_x)
            tick(100.7);assert(kh._feed_banner_view==b and kh._kill_combo.count==6 and violations==0)
            close(b.panel.x,0);assert(not kh._notice_motion)
        ''')

    def test_motion_changes_by_tier_reuses_the_filled_bank_and_stops(self):
        scene().execute(r'''
            kh._first_blood_done=true
            local filled,title
            for n=2,27 do
                series(n==2 and 2 or 1)
                local start=clock;tick(start+.02)
                local v=assert(kh._feed_banner_view,'missing retained entry')
                local x,y,a=world(v.title)
                assert(a>0 and a<.9 and y==575)
                if n==4 then filled,title=v.panel,v.title end
                if n>4 then assert(v.panel==filled and v.title==title,'rebuilt bank '..n) end
                reset_counts();tick(start+.04,.02)
                local x2,_,a2=world(v.title);assert(x2>x and a2>a and draws==0 and builds==0)
                local stripe
                for _,q in ipairs(leaves('rect',v.panel)) do if q.alpha>0 then stripe=q end end
                if n<4 then assert(not stripe) else assert(stripe and stripe.alpha>0) end
                if n>=10 then assert(rgb(stripe)==(n>=25 and 'FFD34A' or rgb(marks(v.panel)[2]))) end
                local sweep=stripe and stripe.x
                tick(start+.10);local x3=world(v.title)
                if n==6 or n==7 then assert(stripe.x>sweep) end
                if n==8 or n==9 then assert(stripe.alpha==0,'flash not brief') end
                tick(start+.33);local x4=world(v.title)
                if n<=3 then assert(x3<=x4) elseif n==6 or n==7 then assert(x3>x4) end
                assert(not stripe or stripe.alpha==0)
                reset_counts();tick(start+.35,.02);assert(setters==0 and builds==0 and draws==0)
                assert(not kh._notice_motion)
            end
            local t=clock;local combo=kh._kill_combo
            kh:_start_special_banner(clock,{label='Dozer',color=Color.red,multikill_style=true},false)
            tick(t+.06);local special=kh._feed_banner_view
            assert(special.title.label=='DOZER' and marks(special.panel)[2].color==Color.red)
            tick(t+1.3);assert(kh._kill_combo==combo and kh._feed_banner_view.title.label==combo.label:upper())
            assert(not kh._notice_motion and not alive(special.panel))
            tick(combo.last_t+2.85);local v=kh._feed_banner_view;local _,_,a=world(v.title)
            tick(clock+.02,.02);assert(select(3,world(v.title))<a)
            tick(combo.last_t+3.01);assert(not alive(v.panel) and not kh._notice_motion)
            tick(clock+5);reset_counts();tick(clock+.01,.01);assert(builds==0 and setters==0)
        ''')
