"""Closing In: real HUD feeds (including the offset), network and native fallback."""
import unittest

from hud_notice_fixture import game_chunks, notice_colors
import test_hud_suspicion_native as native


API = """
function Hooks:GetFunction(c,name) return c[name] end
function Hooks:OverrideFunction(c,name,f) c[name]=f end
"""


def scene(*,host=True,enabled=True,size=(1198,674),before=''):
    def sources():
        for name,src in native.game_chunks():
            if name==native.HUD or name.startswith('HUDManager:') and name!='HUDManager:script':
                path='lib/'+native.HUD if name==native.HUD else 'lib/managers/hudmanagerpd2'
                src='assert(loadstring([==['+src+']==],"@'+path+'.lua"))()'
            yield name,src
        yield 'setup',API+before
    vm=native.boot(True,chunks=tuple(sources()),host=host,size=size)
    vm.globals().kyohud.settings.enable_suspicion=enabled
    vm.execute("""
        r=kyohud.hud.runtime; settings=kyohud.settings
        function meter() return r._root_panel:child('kyohud_suspicion') end
        function shown() local box=meter();return box and box:visible() and box:alpha()>0 end
        function events() return table.concat(k.sounds,',') end
        function close(x,y) return math.abs(x-y)<.01 end
        function check(text,ratio,band)
            local p=assert(meter(),'no KyoHUD meter')
            assert(shown() and not k.panel:visible() and not k.owner._eye_animation,'missing or duplicate')
            local a,b=p:child('left'),p:child('right'); local label=p:child('value')
            local l,h=p:child('left_track'),p:child('right_track')
            assert(a:visible() and b:visible() and a:alpha()>0 and b:alpha()>0)
            assert(l:visible() and h:visible() and l:w()==h:w() and l:layer()<a:layer() and h:layer()<b:layer())
            assert(close(p:center_x(),r._root_panel:w()/2) and p:y()>=r._root_panel:h()/2+35
                and p:bottom()<r._root_panel:h()-16,'meter must be below the reticle, above the feed')
            assert(p:x()>=0 and p:x()+p:w()<=r._root_panel:w())
            assert(close(a:x(),l:x()) and close(b:x()+b:w(),h:x()+h:w()))
            assert(close(a:w(),l:w()*ratio) and close(b:w(),h:w()*ratio))
            assert(close(a:x(),p:w()-b:w()-b:x()) and a:y()==b:y() and a:h()==b:h())
            assert(a:x()+a:w()<=p:w()/2 and b:x()>=p:w()/2)
            if text then
                assert(label:text()==text and label:visible() and label:alpha()>0,label:text())
                assert(close(label:center_x(),p:w()/2) and label:align()=='center')
                local _,_,w,th=label:text_rect();assert(w<=label:w() and th<=label:h())
                assert(label:x()>=l:x()+l:w() and label:x()+label:w()<=h:x())
            else assert(not label:visible()) end
            for _,part in ipairs({a,b,label}) do
                local c=part:color()
                if band=='blue' then assert(c.b>c.g and c.g>c.r)
                elseif band=='yellow' then assert(c.r>=c.g and c.g>.77 and c.b<.5)
                elseif band=='orange' then assert(c.r>c.g and c.g>.35 and c.g<.7 and c.b<.4)
                else assert(band=='red' and c.r>.85 and c.g<.35 and c.b<.4) end
            end
            return p
        end
    """)
    return vm


def held_scene(size=(1198,673.875), *, after_native=''):
    return bind_hold(scene(size=size,before=interaction_sources()+after_native))


def interaction_sources():
    # Load both original relays before the manifest qualifies their sources.
    source=game_chunks({'lib/managers/hudmanagerpd2': ' '.join('HUDManager:'+key for key in (
        '_create_interaction','show_interact','show_interaction_bar','set_interaction_bar_width',
        'hide_interaction_bar','remove_interact','_create_progress_timer','show_progress_timer',
        'show_progress_timer_bar','set_progress_timer_bar_width','hide_progress_timer_bar',
        'set_progress_timer_bar_valid','remove_progress_timer'))},('lib/managers/hud/hudinteraction',))
    before='HUDInteraction=nil\n'
    for key,src in source:
        name='lib/managers/hudmanagerpd2' if key.startswith('HUDManager:') else key
        before+='assert(loadstring([==['+src+']==],"@'+name+'.lua"))()\n'
    return before


def bind_hold(vm):
    vm.execute("""
        local P=getmetatable(panel_double).__index
        local text=P.text
        function P:text(cfg)
            local t=text(self,cfg)
            if type(cfg)=='table' then
                if not cfg.w then t._w=self:w() end
                t._valign_text=cfg.vertical
            end
            return t
        end
        function P:vertical() return self._valign_text end
        P.gradient=P.gradient or P.rect
        settings.enable_interaction_bar=true; settings.enable_killfeed=true
        settings.circle_radius=219; settings.icon_size=32; settings.killfeed_size=5
        hud:_create_interaction(s.player);hud:_create_progress_timer(s.player)
        local ext={tweak_data='intimidate'}
        local obj={interaction=function() return ext end}
        managers.interaction={active_unit=function() return obj end}
        local unit=managers.player:player_unit()
        local movement=unit:movement()
        local st=movement:current_state()
        function movement:current_state() return st end
        st._unit=unit;st._interaction=managers.interaction
        st._interact_expire_t=3;st._interact_params={tweak_data=ext.tweak_data,object=obj,timer=3}
        function hold()
            hud:show_interact({text='ATTACHER [J]'})
            hud:show_interaction_bar(0,3)
            return s.player.panel:child('interact_text')
        end
        function mask()
            st._interact_expire_t=nil;st._interact_params=nil;st._start_standard_expire_t=6
            function movement:current_state_name() return 'mask_off' end
            tweak_data.player=tweak_data.player or {};tweak_data.player.put_on_mask_time=1.5
            hud:show_progress_timer_bar(0,1.5)
            hud:show_progress_timer({text='MASQUE [K]'})
            return s.player.panel:child('progress_timer_text')
        end
        function bar() return r._root_panel:child('kyohud_interaction_bar') end
        assert(kyohud.hud.interaction)
    """)
    return vm


class SuspicionMeter(unittest.TestCase):
    def test_interaction_and_suspicion_share_space_without_overlapping(self):
        for size in ((1198,673.875),(800,600),(1920,1080)):
            for first in (True,False):
                with self.subTest(size=size,meter_first=first):
                    vm=held_scene(size);vm.globals().first=first
                    vm.execute("""
                        if first then hud:set_suspicion(.8);check('80%',.8,'orange') end
                        local prompt=hold();local b=assert(bar())
                        assert(b:visible() and prompt:visible() and prompt:text()=='ATTACHER [J]')
                        if not first then hud:set_suspicion(.8) end
                        local q=check('80%',.8,'orange')
                        local function clear()
                            assert(q:bottom()+4<=prompt:y(),'meter covers the prompt')
                            assert(q:bottom()+4<=b:y() and b:visible() and b==bar(),'meter covers the hold')
                            assert(not hud._hud_interaction._interact_circle and not k.panel:visible())
                        end
                        clear();hud:set_interaction_bar_width(1.5,3);s.frame(.001);clear()
                        assert(b:child('fill'):w()==b:child('track'):w()/2)
                        kyohud:add_kill('Patrouille',5,false)
                        for _,rad in ipairs({219,128,291,219}) do
                            settings.circle_radius=rad;settings.hud_scale=rad==128 and 1.05 or .95
                            s.frame(.08);clear();assert(check('80%',.8,'orange')==q)
                            local row=kyohud._killfeed_row.panel
                            assert(row:visible() and row:y()>=b:bottom()+3.99,'card covers the hold')
                        end
                        hud:hide_interaction_bar(true);hud:remove_interact();s.frame(.01)
                        local cue=r._root_panel:child('kyohud_hold_end')
                        assert(cue:visible() and not b:visible() and q:bottom()<cue:y())
                        s.frame(.61);s.frame(.001)
                        assert(not cue:visible() and check('80%',.8,'orange')==q and q:bottom()+4<=prompt:y())
                        assert(events()=='hud_suspicion_start')
                    """)

    def test_progress_timer_reserves_space_before_prompt_and_releases_on_cancel(self):
        vm=held_scene()
        vm.execute("""
            hud:set_suspicion(.6);local q=check('60%',.6,'yellow');local initial=q:y()
            local prompt=mask();local b=assert(bar())
            assert(b:visible() and prompt:visible() and q:bottom()+4<=prompt:y())
            hud:set_progress_timer_bar_width(.5,1.5);hud:set_suspicion(true);s.frame(.001)
            assert(check('!',1,'red')==q and q:bottom()+4<=prompt:y() and q:bottom()<b:y())
            assert(not hud._progress_timer._interact_circle)
            hud:hide_progress_timer_bar(false);hud:remove_progress_timer();s.frame(.001)
            assert(not b:visible() and q:y()==initial and check('!',1,'red')==q)
            assert(events()=='hud_suspicion_start,hud_suspicion_discovered')
        """)

    def test_real_host_and_client_feeds_match_stock_wire_and_sound(self):
        for host,steps in ((True,native.HOST),(False,native.CLIENT)):
            vm=scene(host=host)
            reference=native.boot(False,chunks=tuple(native.game_chunks()),host=host)
            for name,action in steps:
                with self.subTest(host=host,phase=name):
                    for lua in (vm,reference): lua.execute(action)
                    for key in ('wire','sounds','source','remote'):
                        self.assertEqual(vm.eval('k.snapshot().'+key),reference.eval('k.snapshot().'+key),key)
                    self.assertFalse(vm.eval('k.panel:visible()'))
                    if name in ('low','lower_remains'): vm.execute("check('40%',.4,'blue')")
                    if name in ('high','unchanged'): vm.execute("check('80%',.8,'orange')")
                    if name in ('partial','restarted'): vm.execute("check('60%',.6,'yellow')")
                    if name=='numeric_full': vm.execute("check('100%',1,'orange')")
                    if name in ('detected','clearing') and not host: vm.execute("check('!',1,'red')")
                    if name in ('idle','other','alarm','clear'): self.assertFalse(vm.eval('shown()'))
            vm.execute('assert(#k.writes==0 and #s.mod_writes==0)')

    def test_thresholds_percentage_toggle_resize_and_timeout(self):
        for scale in (.95,1,1.05):
            vm=scene(size=(800,600));vm.globals().settings.hud_scale=scale
            with self.subTest(scale=scale):
                vm.execute("""
                    hud:set_suspicion(0);k.ticks(1);assert(not shown())
                    hud:set_suspicion(.001);local panel=check('1%',.001,'blue')
                    hud:set_suspicion(.49);check('49%',.49,'blue')
                    hud:set_suspicion(.50);check('50%',.50,'yellow')
                    hud:set_suspicion(.79);check('79%',.79,'yellow')
                    hud:set_suspicion(.80);check('80%',.8,'orange')
                    settings.suspicion_percent=false;r:refresh_settings(hud)
                    check(nil,.80,'orange')
                    s.player.panel:set_shape(0,0,1600,900);r:refresh_settings(hud);k.ticks(1)
                    assert(check(nil,.8,'orange')==panel)
                    hud:set_suspicion(true);k.ticks(1);check('!',1,'red')
                    hud:set_suspicion(true);k.ticks(32);assert(not shown() and not k.panel:visible())
                    assert(events()=='hud_suspicion_start,hud_suspicion_discovered')
                    hud:set_suspicion(.55);k.ticks(39);check(nil,.55,'yellow')
                    k.ticks(19);assert(not shown() and not k.panel:visible())
                    assert(events()=='hud_suspicion_start,hud_suspicion_discovered,hud_suspicion_start')
                """)

    def test_disabled_native_cycle_not_stolen_then_fresh_acquisition(self):
        vm=scene(enabled=False)
        vm.execute("""
            hud:set_suspicion(.6);k.ticks(3);assert(k.panel:visible() and not shown())
            settings.enable_suspicion=true;r:refresh_settings(hud)
            hud:set_suspicion(.8);k.ticks(2);assert(k.panel:visible() and not shown())
            hud:set_suspicion(false);k.ticks(20);assert(not k.panel:visible())
            hud:set_suspicion(.4);check('40%',.4,'blue')
            settings.enable_suspicion=false;r:refresh_settings(hud)
            assert(k.panel:visible() and not shown() and k.owner._suspicion_value==.4)
            assert(events()=='hud_suspicion_start,hud_suspicion_start')
            hud:set_suspicion(true);k.ticks(4);assert(k.label:alpha()>0)
            assert(events()=='hud_suspicion_start,hud_suspicion_start,hud_suspicion_discovered')
        """)

    def test_render_loss_on_throttled_frame_returns_stock_without_repeating_sounds(self):
        for key in ('value','left','right','left_track','right_track'):
            with self.subTest(key=key):
                vm=scene();vm.globals().part=key
                vm.execute("""
                    hud:set_suspicion(true);k.ticks(3);local p=check('!',1,'red')
                    p:child(part):set_visible(false);s.frame(.001)
                    assert(not shown() and k.panel:visible() and k.owner._eye_animation)
                    k.ticks(4);assert(k.label:alpha()>0 and not shown())
                    assert(events()=='hud_suspicion_start,hud_suspicion_discovered')
                    hud:set_suspicion(false);k.ticks(40);assert(not k.panel:visible())
                    hud:set_suspicion(.52);check('52%',.52,'yellow')
                """)

    def test_lost_foundation_during_publication_hands_off_the_new_reading(self):
        vm=scene()
        vm.execute("""
            hud:set_suspicion(.25);check('25%',.25,'blue')
            r._root_panel:hide();hud:set_suspicion(.9)
            assert(not shown() and k.panel:visible() and k.owner._suspicion_value==.9,'stale target')
            assert(events()=='hud_suspicion_start')
        """)

    def test_changed_signal_does_not_write_detached_children_before_fallback(self):
        for part in ('left','right','value','left_track','right_track'):
            with self.subTest(part=part):
                vm=scene();vm.globals().part=part
                vm.execute("""
                    hud:set_suspicion(.52);local box=check('52%',.52,'yellow')
                    local node=box:child(part);local writes=0
                    assert(alive(node) and node:parent()==box)
                    node.parent=function() return k.panel end
                    for _,key in ipairs({'set_shape','set_color','set_visible','set_text','set_font_size'}) do
                        local fn=node[key]
                        node[key]=function(...) writes=writes+1;return fn(...) end
                    end
                    settings.hud_scale=.95;hud:set_suspicion(.83)
                    assert(not shown() and k.panel:visible() and k.owner._suspicion_value==.83)
                    assert(events()=='hud_suspicion_start')
                    assert(writes==0,'writes on detached '..part..': '..writes)
                    hud:set_suspicion(false);k.ticks(24);hud:set_suspicion(.4);check('40%',.4,'blue')
                """)

    def test_lost_label_during_resize_hands_back_the_new_signal_once(self):
        scene().execute("""
            hud:set_suspicion(.52);local box=check('52%',.52,'yellow');local p=box:child('value')
            local resize=p.set_shape;local n,foreign=0,0
            p.set_shape=function(self,...)
                resize(self,...);n=n+1;self.parent=function() return k.panel end
            end
            for _,key in ipairs({'set_text','set_color','set_visible','set_font_size','text_rect'}) do
                local fn=p[key]
                p[key]=function(...) foreign=foreign+1;return fn(...) end
            end
            settings.hud_scale=.95;hud:set_suspicion(.83)
            assert(n==1 and not shown() and k.panel:visible() and k.owner._suspicion_value==.83)
            assert(events()=='hud_suspicion_start')
            assert(foreign==0,'label accessed after detach: '..foreign)
            hud:set_suspicion(false);k.ticks(24);hud:set_suspicion(.4);check('40%',.4,'blue')
        """)

    def test_malformed_surface_during_active_publication_never_escapes(self):
        vm=scene()
        vm.execute("""
            hud:set_suspicion(.4);check('40%',.4,'blue')
            local original=k.panel.visible
            k.panel.visible=function() error('unreadable') end
            hud:set_suspicion(.65);k.panel.visible=original
            assert(k.panel:visible() and not shown() and k.owner._suspicion_value==.65)
        """)

    def test_foreign_manager_and_replaced_factory_keep_separate_episodes(self):
        vm=scene()
        vm.execute("""
            hud:set_suspicion(.4);local box=check('40%',.4,'blue')
            local other=setmetatable({_sound_source=hud._sound_source},{__index=HUDManager})
            other:_create_suspicion(s.full);other:set_suspicion(.84)
            assert(other._hud_suspicion._suspicion_panel:visible())
            assert(check('40%',.4,'blue')==box)
            hud:_create_suspicion(s.player);k.remember();s.frame(.001)
            assert(not shown() and not k.panel:visible())
            hud:set_suspicion(.52);check('52%',.52,'yellow')
        """)

    def test_meter_follows_the_real_card_lane_without_needing_a_kill(self):
        for style in (1,2):
            for w,h in ((1198,673.875),(800,600),(1920,1080)):
                with self.subTest(style=style,size=(w,h)):
                    vm=scene(size=(w,h));vm.globals().style=style
                    vm.execute("""
                        local ui=getmetatable(panel_double).__index
                        function ui:gradient(cfg) return self:rect(cfg) end
                        local kh=kyohud
                        settings.enable_killfeed=true;settings.icon_size=32;settings.killfeed_size=5
                        settings.combat_style=style;settings.circle_radius=219
                        hud:set_suspicion(.4);local q=check('40%',.4,'blue')
                        assert(not kh._killfeed_row);local idle=q:y()
                        local function anchored()
                            local row=assert(kh._killfeed_row).panel
                            assert(row:visible() and q==check('40%',.4,'blue'))
                            local gap=row:y()-q:bottom()
                            assert(gap>=7.99 and gap<9.01,'gap above cards: '..gap)
                        end
                        kh:add_kill('Patrouille',5,false);s.frame(.1);anchored()
                        assert(q:y()==idle,'first kill moved the meter')
                        local measured=0;local label=q:child('value');local read=label.text_rect
                        function label:text_rect() measured=measured+1;return read(self) end
                        settings.circle_radius=128;s.frame(.08)
                        assert(q:y()<idle and measured==0,'row motion should only move the container')
                        anchored();s.frame(.006);anchored()
                        settings.circle_radius=291;settings.icon_size=40;s.frame(.08);anchored()
                        settings.enable_killfeed=false;s.frame(.08)
                        assert(not kh._killfeed_row and q==check('40%',.4,'blue'))
                        assert(events()=='hud_suspicion_start')
                    """)

    def test_card_lane_moves_for_a_subtitle_and_returns_on_the_same_meter(self):
        scene(size=(1198,673.875)).execute("""
            local ui=getmetatable(panel_double).__index
            function ui:gradient(cfg) return self:rect(cfg) end
            local kh=kyohud
            settings.enable_killfeed=true;settings.circle_radius=219;settings.icon_size=32
            kh:add_kill('Guard',5,false);s.frame(.08);hud:set_suspicion(.7)
            local v=check('70%',.7,'yellow');local row=kh._killfeed_row.panel
            local y=row:y();local meter_y=v:y()
            assert(v:bottom()+7.99<=y)
            -- Retrace the placement after a two-line page forces the row up.
            local obstacle={parent=kh._combat_parent,l=100,t=y+6,r=1098,b=y+73}
            local p=kh._placement
            p.ready=true;p.count=1;p.t=p.t+.03;p.instant=true
            p[1]={left=obstacle.l,top=obstacle.t,right=obstacle.r,bottom=obstacle.b,kind='caption'}
            kh:render_killfeed(kh._panel,1198,673.875,32,.9,219);r:update(hud,1.01,.003)
            assert(row:y()+row:h()<=obstacle.t and row:y()<y and v:y()<meter_y)
            assert(v:bottom()+7.99<=row:y() and v==check('70%',.7,'yellow'))
            s.frame(.08);s.frame(.22)
            assert(close(row:y(),y) and close(v:y(),meter_y) and v==meter())
            assert(events()=='hud_suspicion_start')
        """)

    def test_notice_does_not_cover_meter_or_drive_it_into_reticle(self):
        for h in (899,673.875,511,456):
            with self.subTest(height=h):
                vm=scene(size=(1198,h))
                notice_colors(vm)
                vm.execute("""
                    local P=getmetatable(panel_double).__index
                    function P:gradient(opt) local p=self:rect(opt); p._kind='gradient';return p end
                    local parent=r._parent_panel
                    local surface=parent:panel({name='present_panel',visible=false});surface:hide()
                    local box=surface:panel({name='bg_box'})
                    box:text({name='title',text='NOUVEL OBJECTIF :'})
                    box:text({name='text',text='PRENEZ LA CARTE'})
                    local owner={_hud_panel=parent,_bg_box=box}
                    hud._hud_presenter=owner
                    local m=kyohud.hud.notifications
                    hud:set_suspicion(.8);local gauge=check('80%',.8,'orange')
                    local v,reason=m:open_announcement(owner,surface,true)
                    assert(v,reason);assert(m:advance_announcement(v,1))
                    assert(v.panel:visible() and v.panel:alpha()==1 and v.panel:parent()==gauge:parent())
                    assert(v.panel:bottom()+3<=gauge:y(),'announcement covers the meter')
                    hud:set_suspicion(true);s.frame(.001)
                    assert(check('!',1,'red')==gauge and v.panel:bottom()+3<=gauge:y())
                """)

    def test_failed_hide_does_not_leave_the_dial_with_the_meter(self):
        for failure in ("error('write failed')",'return'):
            with self.subTest(failure=failure):
                vm=scene()
                vm.execute("""
                    hud:set_suspicion(.64);q=check('64%',.64,'yellow')
                    q.set_visible=function() """+failure+""" end
                    settings.enable_suspicion=false;r:refresh_settings(hud)
                    assert(k.panel:visible() and not shown() and events()=='hud_suspicion_start')
                """)

    def test_stationary_measurement_and_paint_are_write_free(self):
        scene().execute("""
            hud:set_suspicion(.4);local box=check('40%',.4,'blue');local n=0
            for _,q in pairs({box,box:child('left'),box:child('right'),box:child('value'),
                        box:child('left_track'),box:child('right_track')}) do
                for _,name in ipairs({'text_rect','set_shape','set_visible','set_text','set_color','set_alpha'}) do
                    local orig=q[name];q[name]=function(...) n=n+1;return orig(...) end
                end
            end
            for i=1,20 do hud:set_suspicion(.4);s.frame(.004) end
            assert(n==0 and shown() and events()=='hud_suspicion_start')
            hud:set_suspicion(.64);assert(n>0);check('64%',.64,'yellow')
        """)

    def test_foreign_or_unavailable_surface_delegates_once(self):
        competing='local old=HUDSuspicion.show; function HUDSuspicion:show(...) other=true;return old(self,...) end'
        vm=scene(before=competing);vm.execute('hud:set_suspicion(.3);k.ticks(1)')
        self.assertTrue(vm.eval('other and k.panel:visible() and not meter()'))
        for fault in ('IS_VR=true','settings.enable_hud_foundation=false',
                      "r._root_panel:panel({name='kyohud_suspicion',visible=false});foreign=meter();foreign:hide()",
                      'local mt=getmetatable(panel_double).__index;local old=mt.rect;'
                      'mt.rect=function(p,cfg) if p~=meter() then return old(p,cfg) end end'):
            with self.subTest(fault=fault):
                scene().execute(fault+""";hud:set_suspicion(.5);k.ticks(1)
                    assert(k.panel:visible() and not shown() and (not foreign or meter()==foreign))
                    assert(events()=='hud_suspicion_start')
                """)
