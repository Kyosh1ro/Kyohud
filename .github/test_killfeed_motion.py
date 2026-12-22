"""Classic killfeed: exercise the manifest, HUDManager throttle and owned Diesel panels."""
import unittest

from test_kyodebug_auto import perf
from test_kyodebug_classic import classic


PANELS = r"""
    local clock = {time=function() return game_t end}
    game_t = 100
    TimerManager.game = function() return clock end
    function alive(p) return p ~= nil and not p.dead end
    local node = {}
    node.__index = node
    function node:w() return self.width end
    function node:h() return self.height end
    function node:set_position(x,y) self.x,self.y=x,y end
    function node:set_alpha(a) self.alpha=a end
    function node:set_color(c) self.color=c end
    function node:set_rotation(r) self.rotation=r end
    function node:set_text(s) self.label=s end
    function node:text_rect() measures=measures+1;return 0,0,#self.label*7,16 end
    function node:child(name)
        for _,p in ipairs(self.kids) do if p.name==name then return p end end
    end
    function node:clear()
        assert(self~=native and self~=foreign and alive(self))
        if self==kh._panel then full=full+1 end
        for _,p in ipairs(self.kids) do p:clear();p.dead=true end
        self.kids={}
    end
    function node:remove(p)
        assert(p~=foreign and p.parent==self and alive(p))
        for i,k in ipairs(self.kids) do
            if k==p then table.remove(self.kids,i);p:clear();p.dead=true;return end
        end
        error('not owned')
    end
    full,measures,labels,created=0,0,0,0
    for _,kind in ipairs({'panel','text','rect','bitmap','gradient','polygon','polyline'}) do
        node[kind]=function(self,p)
            assert(alive(self))
            created=created+1
            local o=setmetatable({kind=kind,parent=self,kids={},name=p.name,label=p.text,
                color=p.color,alpha=p.alpha or 1,x=p.x or 0,y=p.y or 0,texture=p.texture,
                width=p.w or self.width,height=p.h or self.height},node)
            if kind=='text' and p.layer==102 then labels=labels+1 end
            self.kids[#self.kids+1]=o
            return o
        end
    end
    native=setmetatable({kids={},width=1280,height=720,x=0,y=0,alpha=1},node)
    foreign=native:panel({name='other'})
    function hud:script() return {panel=native} end
    function find_label(s,root)
        root=root or native
        for _,p in ipairs(root.kids) do
            if p.label==s then return p end
            local found=find_label(s,p)
            if found then return found end
        end
    end
    function location(s)
        local p=assert(find_label(s),s)
        local x,y,a=0,0,1
        while p do
            assert(alive(p));x=x+p.x;y=y+p.y;a=a*p.alpha;p=p.parent
        end
        return x,y,a
    end
    function step(t,dt)
        game_t=100+t;frame(game_t,dt)
        assert(native:child('other')==foreign and alive(foreign))
    end
    function guard()
        kh:add_kill('Guard',25,true,nil,nil,nil,{stealth=true},'player')
    end
    Hooks.callbacks.KH_InitHUD(hud)
    kh.settings.enable_buffs=false
    kh.settings.show_total_score=false
    kh.settings.opacity=.8
    kh.settings.killfeed_size=3
    kh._update_acc=0
    step(0)
"""


def play():
    vm = classic()
    vm.execute(PANELS)
    return vm


class KillfeedMotionTests(unittest.TestCase):
    def test_slide_and_opacity_follow_game_time_between_draws(self):
        vm = play()
        vm.execute(r"""
            guard();step(.05)
            local first=find_label('STEALTH Guard')
            assert(first and first.color==kh.STEALTH_KILLFEED_COLOR)
            local start=full
            local draws,draw=0,kh.draw
            function kh:draw() draws=draws+1;return draw(self) end
            local x,y,a=location('STEALTH Guard')
            step(.06,.01)
            local u,v,b=location('STEALTH Guard')
            assert(draws==0 and full==start and first==find_label('STEALTH Guard'))
            assert(math.abs(x-u-.9)<1e-6 and y==v and b>a, 'static during throttle')
            step(.06,.01)
            assert(location('STEALTH Guard')==u,'motion during pause')
            step(.2,.14);assert(draws==1)
            local final_x,_,final_a=location('STEALTH Guard')
            assert(math.abs(x-final_x-13.5)<1e-6)
            assert(math.abs(final_a-.8*(1-.75*.2/5))<1e-6)
            assert(first==find_label('STEALTH Guard') and labels==1, 'card reconstructed')
            step(.3);assert(location('STEALTH Guard')==final_x)
            step(5);assert(not find_label('STEALTH Guard') and not alive(first))
        """)

    def test_return_after_medal_is_continuous_even_with_a_draw_midway(self):
        vm = play()
        vm.execute(r"""
            guard();step(.05);assert(kh._medal_card)
            local stop=kh._medal_card.t_end-100
            local name='STEALTH Guard'
            step(stop-.05);local _,before=location(name)
            step(stop);assert(not kh._medal_card)
            local _,first=location(name)
            assert(first==before,'jump on medal exit')
            step(stop+.02,.02);local _,a=location(name)
            step(stop+.05,.031);local _,b=location(name)
            step(stop+.1,.05);local _,c=location(name)
            step(stop+.25,.15);local _,last=location(name)
            assert(first>a and a>b and b>c and c>last)
            step(stop+.4);local _,settled=location(name)
            assert(settled==last and not kh._killfeed_row.moving)
            assert(labels==1 and measures==2)
        """)

    def test_pager_burst_compaction_limits_and_new_heist(self):
        vm = play()
        vm.execute(r"""
            kh.settings.killfeed_size=5
            guard();step(.1)
            kh:AddActionEntry('pager_answered','Pager',30,{texture='radio'})
            step(.2);step(.4)
            local pager=find_label('Pager')
            assert(pager and not find_label('STEALTH Pager'))
            assert(location('STEALTH Guard')<location('Pager'))
            assert(kh._heist_kill_count==1 and kh._heist_score_total==55)
            local radio
            for _,p in ipairs(pager.parent.kids) do if p.texture=='radio' then radio=p end end
            assert(radio and radio.color==kh.STEALTH_KILLFEED_COLOR)
            step(5);assert(not find_label('STEALTH Guard') and find_label('Pager'))
            assert(find_label('+55') and kh._killfeed_score_total==55)
            for i=1,6 do kh:add_kill('Loud'..i,1,false) end
            step(5.05);assert(not find_label('Pager') and not find_label('Loud1'))
            for i=2,5 do assert(location('Loud'..i)<location('Loud'..(i+1))) end
            assert(#kh._kills==5 and find_label('+61'))
            kh.settings.killfeed_size=1;step(5.15)
            assert(not find_label('Loud5') and find_label('Loud6'))
            kh.settings.enable_killfeed=false;step(5.16,.01);assert(not find_label('Loud6'))
            kh.settings.enable_killfeed=true;step(5.25);assert(find_label('Loud6'))
            kh:DebugClear();assert(find_label('Loud6'))
            kh._debug_preview_active=true;kh:DebugClear();assert(not find_label('Loud6'))
            guard();step(5.3);assert(find_label('STEALTH Guard'))
            Hooks.callbacks.KH_InitHUD(hud)
            step(5.4);assert(#kh._kills==0 and not find_label('STEALTH Guard'))
        """)

    def test_steady_row_skips_layout_and_tracks_font_language_and_opacity(self):
        vm = play()
        vm.execute(r"""
            local calls=0
            managers.localization={text=function(self,id)
                if id=='ky_hud_stealth_kill_label' then
                    calls=calls+1;return kh.settings.language==3 and 'FURTIF' or 'STEALTH'
                end
                return 'ERROR:'
            end}
            kh:AddActionEntry('pager_answered','Pager',30);step(.05)
            assert(calls==0,'pager needs no stealth prefix')
            guard();step(.1);local p=assert(find_label('STEALTH Guard'))
            local n=measures
            for i=1,20 do step(.1+i*.05) end
            assert(calls==1 and measures==n and p==find_label('STEALTH Guard'))
            kh.settings.opacity=.4;step(1.2)
            local _,_,a=location('STEALTH Guard');assert(a<.4 and p==find_label('STEALTH Guard'))
            kh.settings.language=3;step(1.3);assert(not alive(p) and find_label('FURTIF Guard'))
            local old=measures
            tweak_data.menu.pd2_small_font='other';step(1.4);assert(measures>old)
            local old_x=location('FURTIF Guard')
            native.width=960;step(1.5)
            assert(math.abs(old_x-location('FURTIF Guard')-160)<.01)
            kh._kills[2].score_text='+1250';step(1.6);assert(find_label('+1250'))
        """)

    def test_partial_panel_failure_never_leaves_a_duplicate_or_missing_card(self):
        vm = play()
        vm.execute(r"""
            local root=assert(native:child('kyohud_buff_panel'))
            local create=root.panel
            function root:panel(params)
                local surface=create(self,params)
                function surface:panel(spec) error('native child failed') end
                return surface
            end
            guard();step(.1);assert(find_label('STEALTH Guard'))
            assert(not root:child('kyohud_cards') and not kh._killfeed_row)
            root.panel=create
            step(.2);assert(labels==2 and find_label('STEALTH Guard'))
            local first=find_label('STEALTH Guard')
            local parent=first.parent
            parent.parent:remove(parent)
            step(.3);assert(not alive(first) and find_label('STEALTH Guard'))
            assert(kh._heist_score_total==25 and kh._heist_kill_count==1)
        """)

    def test_feed_profile_splits_real_render_motion_and_late_pager(self):
        vm = play()
        vm.execute(r"""
            local mt=getmetatable(native)
            local move=mt.set_position
            function mt:set_position(x,y) cpu=cpu+.002;move(self,x,y) end
            guard();step(.05);step(.06,.01);step(.10,.04)
            kh:add_kill('Loud',1,false);step(.15)
            step(21);step(21.3)
            local before=clocks
            step(21.31,.01);assert(clocks==before)
            kh:AddActionEntry('pager_answered','Radio',30)
            step(21.32);step(21.33,.01);step(21.4);step(41.33)
            assert(not find_label('Radio'))
        """)
        text = perf(vm)
        self.assertIn('triggers=start+kill+stealth stop=elapsed', text)
        self.assertIn('trigger=pager ', text)
        self.assertIn('phase=feed_stealth n=2 ', text)
        self.assertIn('phase=feed_other n=1 ', text)
        self.assertIn('phase=feed_idle n=1 ', text)
        self.assertIn('phase=feed_pager n=2 ', text)
        self.assertIn('phase=feed_build n=2 ', text)
        self.assertIn('phase=feed_reuse n=1 ', text)
        self.assertEqual(text.count('phase=feed_motion n=1 valid=1 avg_ms=2.000 '), 2)
        self.assertEqual(text.count('PERF SUMMARY '), 2)

    def test_no_stealth_window_for_hidden_feed_or_preview(self):
        vm = play()
        vm.execute(r"""
            step(20);step(20.3);local before=clocks
            kh.settings.enable_killfeed=false
            kh:AddActionEntry('pager_answered','Radio',30);step(21)
            kh.settings.enable_killfeed=true;kh._debug_preview_active=true;step(22)
            assert(clocks==before)
        """)
        self.assertNotIn('trigger=pager', perf(vm))

    def test_graphical_rebind_preserves_burst_and_leaves_siblings_untouched(self):
        vm = play()
        vm.execute(r"""
            guard();step(.4)
            local old=native
            local old_sibling=foreign
            local original=assert(find_label('STEALTH Guard'))
            native=setmetatable({kids={},width=960,height=540,x=0,y=0,alpha=1},getmetatable(old))
            foreign=native:panel({name='other'})
            step(.5)
            assert(find_label('STEALTH Guard') and not alive(original),'stale HUD parent')
            assert(old:child('other')==old_sibling and alive(old_sibling))
            assert(#kh._kills==1 and kh._heist_score_total==25)
            local active=find_label('STEALTH Guard')
            step(.6);assert(active==find_label('STEALTH Guard'))
            step(5);assert(not find_label('STEALTH Guard'))
        """)

    def test_long_frame_does_not_replay_an_expired_medal_return(self):
        vm = play()
        vm.execute(r"""
            guard();step(.4)
            local stop=kh._medal_card.t_end-100
            local _,with_medal=location('STEALTH Guard')
            step(stop+.5,stop+.1)
            local _,settled=location('STEALTH Guard')
            assert(not kh._medal_card and settled<with_medal,'late return after a long frame')
            assert(not kh._killfeed_row.moving)
        """)

    def test_settled_announcements_keep_their_primitives_and_fade_independently(self):
        vm = play()
        vm.execute(r"""
            guard();kh:_start_special_banner(game_t,{label='Alert'},false)
            step(.05);local intro=assert(find_label('Alert'))
            local label=kh._medal_card.label
            step(.2);local banner=assert(find_label('Alert'))
            local medal=assert(find_label(label))
            assert(banner.width<intro.width and not alive(intro))
            local card=assert(find_label('STEALTH Guard'))
            local total=created
            for i=5,16 do step(i*.05) end
            assert(created==total,'recreated settled primitives: '..(created-total))
            kh.settings.opacity=.6;step(1.075)
            local _,_,a=location('Alert');local _,_,b=location(label)
            assert(math.abs(a-.27)<.001 and math.abs(b-.54)<.001)
            assert(banner==find_label('Alert') and medal==find_label(label))
            step(1.25);assert(not alive(banner) and not find_label('Alert'))
            assert(medal==find_label(label) and card==find_label('STEALTH Guard'))
            step(kh._medal_card.t_end-100-.15);local _,_,fade=location(label)
            assert(math.abs(fade-.27)<.001 and created==total)
            step(2);assert(not alive(medal) and not find_label(label))
        """)

    def test_announcement_only_handoffs_updates_disable_and_reset(self):
        vm = play()
        vm.execute(r"""
            local evt={kind=kh.MEDAL_KIND_EVENT,label='Counts',icon={texture='first'}}
            kh:_show_medal_card(game_t,evt,false)
            kh:_show_medal_card(game_t,{label='Queued'},false)
            kh:_show_special_banner(game_t,{label='Alert'},false)
            kh:_show_special_banner(game_t,{label='Next'},false)
            step(.2);local first=assert(find_label('Counts'))
            local alert=assert(find_label('Alert'))
            assert(not kh._killfeed_row)
            kh:UpdateEventMedalCount(evt,3);step(.3)
            local change=assert(find_label('Counts x3'))
            assert(not alive(first) and alert==find_label('Alert'))
            evt.icon.texture='second';step(.4)
            assert(not alive(change) and find_label('Counts x3'))
            local p=find_label('Counts x3').parent
            local texture
            for _,child in ipairs(p.kids) do if child.texture then texture=child.texture end end
            assert(texture=='second')
            tweak_data.menu.pd2_medium_font='new';step(.5)
            assert(not alive(p) and alert==find_label('Alert'))
            local old_x=location('Counts x3')
            native.width=960;step(.6)
            local medal=kh._feed_medal_view
            assert(not alive(alert) and math.abs(old_x-location('Counts x3')-160)<.01)
            assert(medal.x>=0 and medal.x+medal.w<480 and kh._feed_banner_view.x>=0)
            step(1.25);assert(not find_label('Alert') and find_label('Next'))
            step(1.5);local next_banner=assert(find_label('Next'))
            step(1.75);assert(not find_label('Counts x3') and find_label('Queued'))
            step(2);assert(next_banner==find_label('Next'))
            kh.settings.enable_killfeed=false;step(2.05)
            assert(not find_label('Next') and not find_label('Queued'))
            kh.settings.enable_killfeed=true;step(2.1)
            assert(find_label('Next') and find_label('Queued'))
            kh._debug_preview_active=true;kh:DebugClear()
            assert(not find_label('Next') and not find_label('Queued'))
            local root=native:child('kyohud_buff_panel')
            assert(#root.kids==1 and root.kids[1]==kh._panel)
        """)

    def test_stable_combo_resumes_after_override_and_restarts_on_next_kill(self):
        vm = play()
        vm.execute(r"""
            guard();guard();step(.2)
            local text=kh._kill_combo.label
            local original=assert(find_label(text))
            kh:_show_special_banner(game_t,{label='Override',multikill_style=true},false)
            step(.25);assert(not alive(original) and find_label('Override'))
            step(.5);local override=assert(find_label('Override'))
            step(.6);assert(override==find_label('Override'))
            step(1.5);local resumed=assert(find_label(text));assert(not alive(override))
            guard();step(1.55);assert(not alive(resumed))
            local third=assert(find_label(kh._kill_combo.label))
            step(1.8);assert(not alive(third) and find_label(kh._kill_combo.label))
            step(4.5);assert(not find_label(kh._kill_combo.label))
        """)

    def test_announcements_fallback_and_recover_without_dropping_live_row(self):
        vm = play()
        vm.execute(r"""
            guard();step(.2)
            local row=assert(find_label('STEALTH Guard'))
            local title=kh._medal_card.label
            local root=kh._combat_root
            root:remove(find_label(title).parent)
            local create=root.panel
            function root:panel(params) error('native child failed') end
            kh:_show_special_banner(game_t,{label='Alert'},false)
            step(.4)
            assert(find_label(title).parent==kh._panel and find_label('Alert').parent==kh._panel)
            root.panel=create;step(.5)
            assert(find_label('Alert').parent~=kh._panel and find_label(title).parent~=kh._panel)
            assert(row==find_label('STEALTH Guard'))
            Hooks.callbacks.KH_InitHUD(hud)
            assert(not find_label(title) and not find_label('Alert') and not alive(row))
        """)

    def test_profile_counts_live_announcements_separately_from_frame_builds(self):
        vm = play()
        vm.execute(r"""
            local mt=getmetatable(native)
            local text=mt.text
            function mt:text(spec)
                if spec.layer==105 then cpu=cpu+.002 end
                if spec.layer==107 then cpu=cpu+.005 end
                return text(self,spec)
            end
            guard();kh:_start_special_banner(game_t,{label='Alert'},false)
            step(.05);step(.2);step(.35);step(.5)
            step(21)
        """)
        text = perf(vm)
        self.assertIn('phase=feed_banner n=4 valid=4 avg_ms=2.500 max_ms=5.000', text)
        self.assertIn('phase=feed_medal n=4 valid=4 avg_ms=1.000 max_ms=2.000', text)
        self.assertIn('phase=banner_draw n=2 ', text)
        self.assertIn('phase=medal_draw n=2 ', text)
        self.assertEqual(text.count('PERF SUMMARY '), 1)

    def test_idle_feed_needs_no_clock_and_reused_score_is_not_formatted(self):
        vm = play()
        vm.execute(r"""
            local game=TimerManager.game
            local reads=0
            TimerManager.game=function(...) reads=reads+1;return game(...) end
            kh:render_killfeed(kh._panel,1280,720,32,.8,250)
            assert(reads==0,'idle feed read the game clock')
            kh:AddActionEntry('pager_answered','Radio',12.5)
            local format=string.format
            local calls=0
            string.format=function(fmt,...)
                if fmt=='%.1f' then calls=calls+1 end
                return format(fmt,...)
            end
            step(.2);assert(find_label('+12.5') and calls==1)
            for i=1,20 do step(.2+i*.05) end
            assert(calls==1,'reformatted stable score '..calls..' times')
            kh._killfeed_score_total=-7.5;step(1.3)
            assert(calls==2 and find_label('-7.5'))
            kh._killfeed_score_has_value=false;step(1.4)
            assert(not find_label('-7.5') and find_label('Radio'))
            kh._killfeed_score_has_value=true;step(1.5)
            assert(calls==3 and find_label('-7.5'))
        """)

    def test_rejected_surface_alpha_falls_back_and_never_touches_a_same_named_sibling(self):
        vm = play()
        vm.execute(r"""
            guard();step(.2)
            local title=kh._medal_card.label
            local target=assert(find_label(title)).parent
            local root=kh._combat_root
            local key=target.name
            function target:set_alpha(_) error('unsupported fade') end
            kh.settings.opacity=.6;step(.3)
            assert(not alive(target) and find_label(title).parent==kh._panel)
            local other=root:panel({name=key,alpha=.25})
            step(.4);assert(find_label(title).parent==kh._panel and other.alpha==.25)
            assert(alive(other) and #other.kids==0)
            root:remove(other);step(.5)
            assert(find_label(title).parent~=kh._panel)
        """)
