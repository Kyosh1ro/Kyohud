"""Fondu through the actual mission markers, sequence player and overlay clock."""
import unittest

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


class SubtitleFade(unittest.TestCase):
    def test_idle_meter_clears_the_current_page_without_a_combat_draw(self):
        # The subtitle host already drives the game clock and HUD dispatcher.
        # Supply the stock dial and its manager writers before mod registration.
        import test_hud_suspicion_native as dial
        chunks = dict(dial.game_chunks())
        before = '\n'.join('assert(loadstring([==[' + chunks[key] + ']==],"@lib/' +
                           (dial.HUD if key == dial.HUD else 'managers/hudmanagerpd2') + '.lua"))()'
                           for key in (dial.HUD, 'HUDManager:_create_suspicion', 'HUDManager:set_suspicion'))
        for size, scale, radius in (((1920,1080),1,250), ((2560,1080),1.05,291), ((1280,720),.95,291)):
            for owned in (True, False):
                with self.subTest(size=size, owned=owned):
                    vm=scene(before=before, size=size, scale=scale, enabled=owned, client=not owned)
                    vm.globals().radius=radius
                    vm.execute("""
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
                        local sounds={}
                        hud._sound_source={post_event=function(_,event) sounds[#sounds+1]=event end}
                        hud:_create_suspicion()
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
                            assert(meter:bottom()+7.99<=bounds.t,'meter covers the current page')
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
                    assert(box:h()==math.ceil(h)+12 and box:w()>=w+24, 'compact padding')
                    assert(box:bottom()==u.box:h()+8)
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
            assert(math.abs(q:y()+q:h()-y+30)<.51)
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
