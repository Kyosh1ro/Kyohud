"""T12.4: keep the owned announcement on fractional safe-area layouts."""
import os
import unittest

from test_hud_notifications import fixture, portable


def objective_vm(fault='', before=''):
    from test_hud_r12_side_effects import dispatcher
    import test_hud_challenge_popups_native as scene

    methods = dict(scene.METHODS)
    methods['lib/managers/hudmanagerpd2'] += ' HUDManager:_create_objectives HUDManager:activate_objective HUDManager:remind_objective'
    methods['lib/managers/objectivesmanager'] = ' '.join('ObjectivesManager:' + key for key in (
        'activate_objective', '_remind_objetive', 'update', 'get_active_objectives', 'get_stinger_id'))
    chunks = [('class', 'ObjectivesManager={}')] + fixture.game_chunks(methods, scene.FULL)
    chunks = [(name, 'assert(loadstring([==[' + source + ']==],"@' + name + '.lua"))()'
               if name == 'lib/managers/hud/hudpresenter' else source) for name, source in chunks]
    chunks.append(('blt', dispatcher() + """
        s.bind_hooks=function() end
        LogLevel={ERROR=1}; BLT={Log=function(_,level,msg)
            if msg:find('resent_information') or msg:find('reate_present_panel') then error(msg) end
        end}
        local proto=getmetatable(panel_double).__index
        function proto:gradient(cfg) return self:rect(cfg) end
        original_present=HUDPresenter._animate_present_information
    """ + before))
    vm=scene.boot(True, chunks, (1920,1080), 1)
    vm.globals().fault=fault
    vm.execute("""
        rt=kyohud.hud.runtime;root=rt._root_panel
        assert(root:w()==1198 and root:h()==673.875)
        hud:_create_objectives(s.player)
        local item={text='Volez les bijoux',sub_objectives={}}
        om=setmetatable({_remind_objectives={},_active_objectives={},_objectives={loot=item},
            REMINDER_INTERVAL=37},{__index=ObjectivesManager})
        managers.objectives=om
        managers.user={get_setting=function(_,key) return key=='objective_reminder' end}
        managers.platform={presence=function() return 'Playing' end}
        managers.job={current_real_job_id=function() return 'jewelry_store' end}
        tweak_data.narrative={jobs={jewelry_store={}}}
        Telemetry={send_on_player_tutorial=function() end,on_start_objective=function() end}
        local lookup=managers.localization.text
        function managers.localization:text(k,...)
            if k=='mission_objective_activated' then return 'Nouvel objectif :' end
            if k=='hud_objective_reminder' then return 'Rappel :' end
            return lookup(self,k,...)
        end
        local P=getmetatable(root).__index
        for _,k in ipairs({'x','y','w','h'}) do
            local old=P[k]
            P[k]=function(self)
                local v=old(self)
                if fault=='pixels' or fault=='text' and self._kind=='text' then return math.floor(v+.5) end
                return v
            end
        end
        function shown(title)
            local msg=assert(root:child('kyohud_announce'),'vanilla instead of '..title)
            assert(notice_gui.visible(msg) and not n.present:visible() and msg:child('notice_gradient'):visible())
            local t,b=msg:child('title'),msg:child('body')
            assert(t:text()==title and b:text()=='VOLEZ LES BIJOUX' and t:visible() and b:visible())
            assert(t:color().g<1 and t:color().r==1 and b:color().g==1 and b:alpha()==1)
            assert(t:x()==b:x() and t:y()<b:y() and b:bottom()<=msg:h()+.001)
            for _,label in ipairs({t,b}) do
                local _,_,w,h=label:text_rect()
                assert(w>0 and w<=label:w()+.5 and h>0 and h<=label:h()+.5)
            end
            return msg
        end
    """)
    return vm


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class ObjectiveRelay(unittest.TestCase):
    def test_inherited_ink_on_activation_and_queued_reminder(self):
        vm=objective_vm()
        vm.execute("""
            om:activate_objective('loot');om:_remind_objetive('loot')
            local function opening(title)
                local msg=shown(title)
                local t,b,mark=msg:child('title'),msg:child('body'),msg:child('notice_band_1')
                assert(mark:visible() and mark:x()<t:x() and t:font_size()<b:font_size())
                assert(msg:alpha()>0 and msg:alpha()<.02 and t:color().a==msg:alpha())
                a.step(.06,.06)
                assert(shown(title)==msg and msg:alpha()>.48 and msg:alpha()<.52)
                assert(t:alpha()==1 and b:alpha()==1 and b:color().a==msg:alpha())
                a.step(.07,.07);assert(shown(title)==msg and msg:alpha()==1)
                return msg
            end
            local first=opening('NOUVEL OBJECTIF :')
            assert(#n.msg_owner._present_queue==1 and #n.sound==1)
            for i=1,100 do
                a.step(.05,.05)
                if not alive(first) then break end
                assert(shown('NOUVEL OBJECTIF :')==first)
            end
            assert(not alive(first) and #n.msg_owner._present_queue==0)
            local reminder=opening('RAPPEL :')
            a.steps(40)
            assert(not alive(reminder) and not n.msg_owner._presenting and #n.sound==1)
        """)

    def test_existing_blt_observer_survives_factory_and_replay(self):
        vm=objective_vm(before="""
            observations=0
            Hooks:PreHook(HUDPresenter,'_animate_present_information','observe',function()
                observations=observations+1
            end)
        """)
        vm.execute("""
            local writer=HUDPresenter._animate_present_information
            hud:_create_present_panel(s.player)
            assert(HUDPresenter._animate_present_information==writer)
            n.box=hud._hud_presenter._bg_box;n.remember()
            om:activate_objective('loot');a.step(.13,.13);shown('NOUVEL OBJECTIF :')
            om:_remind_objetive('loot');a.steps(37);shown('RAPPEL :')
            assert(kyohud.hud.notifications.presenter_installed and observations==2 and #n.sound==1)
        """)

    def test_retained_geometry_drift_is_not_rounding(self):
        for fault in ('', 'text', 'pixels'):
            with self.subTest(fault=fault):
                vm=objective_vm(fault)
                vm.execute("""
                    om:activate_objective('loot');a.step(.13,.13)
                    local msg=shown('NOUVEL OBJECTIF :');local body=msg:child('body')
                    local m=kyohud.hud.notifications;local advance=m.advance_announcement
                    function m:advance_announcement(...)
                        local ok,reason=advance(self,...);failure=reason;return ok,reason
                    end
                    body:set_x(body:x()+1);a.step(.01,.01)
                    assert(failure=='body_geometry' and not alive(msg) and n.present:visible())
                    assert(#n.sound==1 and n.msg_owner._presenting)
                """)

    def test_presenter_factory_rebinds_only_the_native_writer(self):
        for foreign in (False,True):
            with self.subTest(foreign=foreign):
                vm=objective_vm();vm.globals().foreign=foreign
                vm.execute("""
                    local m=kyohud.hud.notifications
                    assert(m.presenter_installed and HUDPresenter._animate_present_information~=original_present)
                    local calls=0
                    local function other(...)
                        calls=calls+1;return original_present(...)
                    end
                    HUDPresenter._animate_present_information=foreign and other or original_present
                    hud:_create_present_panel(s.player)
                    local installed=HUDPresenter._animate_present_information
                    hud:_create_present_panel(s.player)
                    assert(installed==HUDPresenter._animate_present_information)
                    n.box=hud._hud_presenter._bg_box;n.remember()
                    om:activate_objective('loot');a.step(.13,.13)
                    if foreign then
                        assert(calls==1 and installed==other and n.present:visible())
                        assert(not root:child('kyohud_announce') and not m.presenter_installed)
                    else
                        shown('NOUVEL OBJECTIF :');assert(m.presenter_installed and calls==0)
                    end
                    assert(#n.sound==1)
                """, name='@mods/other/presenter.lua')

    def test_native_activation_and_reminder_keep_their_theme_and_fifo(self):
        for fault in ('', 'text', 'pixels'):
            for delayed in (False, True):
                with self.subTest(fault=fault, delayed=delayed):
                    vm=objective_vm(fault);vm.globals().delay=delayed
                    vm.execute("""
                        om:activate_objective('loot',nil,{delay_presentation=delay})
                        if delay then
                            assert(not root:child('kyohud_announce') and #n.sound==0)
                            om:update(1,1)
                        end
                        local first=shown('NOUVEL OBJECTIF :')
                        a.step(.13,.13);assert(shown('NOUVEL OBJECTIF :')==first and first:alpha()==1)
                        om:_remind_objetive('loot')
                        assert(#n.msg_owner._present_queue==1 and #n.sound==1)
                        a.steps(37);local next=shown('RAPPEL :')
                        assert(next~=first and not alive(first) and #n.sound==1)
                        a.steps(40)
                        assert(not n.msg_owner._presenting and not root:child('kyohud_announce'))
                        assert(#n.sound==1 and n.sound[1]=='stinger_objectivecomplete')
                    """)


class AnnouncementReadback(unittest.TestCase):
    def test_sides_stay_continuous_when_final_opacity_is_rounded_to_a_byte(self):
        vm=portable()
        fixture.notice_spaces(vm)
        vm.execute("""
            local P=getmetatable(root).__index
            local color=P.color
            function P:color()
                local c=color(self)
                if self:parent() and self:parent():name()==edge_name then
                    return Color(math.floor(c.a*255+.5)/255,c.r,c.g,c.b)
                end
                return c
            end
            n.title:set_text('RAPPEL :');n.body:set_text('Protégez les sacs')
            announce(1);local msg,e=continuous()
            for i=1,177 do
                notice_gui.advance(1/120)
                local m,r=continuous();assert(m==msg and r==e,'margin rebuilt during fade')
            end
            n.ticks(5);assert(finished==1 and not alive(e) and not alive(msg))
        """)

    def test_unavailable_side_uses_a_soft_edge_and_recovers_without_stepping_the_fifo(self):
        vm=portable()
        fixture.notice_spaces(vm)
        vm.execute("""
            local P=getmetatable(root).__index
            local writes=0
            function P:set_gradient_points(points) self._points=points;writes=writes+1 end
            announce(1);n.ticks(2);local msg,e=continuous()
            local t,g=msg:child('body'),msg:child('notice_gradient')
            local x,y=t:x(),t:y()
            target_panel=nil;n.tick();n.tick()
            assert(not alive(e) and g:x()==0 and g:right()==msg:w(),'clipped fallback')
            local q=g._points
            assert(q[1]==0 and q[2].a==0 and q[#q-1]==1 and q[#q].a==0)
            assert(q[3]*g:w()<msg:child('notice_band_1'):x() and q[4].a>.8)
            assert(q[#q-3]*g:w()>=t:right() and q[#q-2].a>.3)
            assert(t:x()==x and t:y()==y and writes==1 and not finished)
            target_panel=original_target;n.tick();n.tick()
            local restored,sides=continuous();assert(msg==restored and writes==2)
            assert(g==msg:child('notice_gradient') and t==msg:child('body'))
            local bad=sides:child('right');bad:set_alpha(.18);n.tick()
            assert(not alive(sides) and g._points[2].a==0)
            n.tick();assert(continuous()==msg)
            n.ticks(15);assert(finished==1 and not alive(msg) and not target_panel:child(edge_name))
        """)

    def test_wrong_effective_alpha_yields_even_with_opaque_local_text(self):
        vm=portable()
        fixture.notice_spaces(vm)
        vm.execute("""
            announce(4);notice_gui.advance(.03)
            local m,e=continuous();local b=m:child('body')
            assert(b:alpha()==1 and b:color().a==m:alpha() and m:alpha()<1)
            function b:color() return Color(1,1,1,1) end
            notice_gui.advance(.04)
            assert(not alive(m) and not alive(e) and not finished)
            local seconds=hud._hud_presenter.stock.seconds
            assert(seconds>0 and seconds<4)
        """)

    def test_fractional_metrics_do_not_abandon_an_announcement_during_fade(self):
        for fault in ('font', 'opacity', 'both'):
            for title, body in (('NOUVEL OBJECTIF :', 'DÉSACTIVEZ LE VERROUILLAGE'),
                                ('RAPPEL :', 'EMPRUNTEZ L’ASCENSEUR'),
                                ('ÉQUIPEMENT DE MISSION OBTENU :', 'PIED-DE-BICHE'),
                                ('', 'RANÇON : $1,200,000')):
                with self.subTest(fault=fault, body=body):
                    lua = portable()
                    lua.execute('root:set_shape(0,0,1198,673.875)')
                    fixture.notice_spaces(lua)
                    lua.globals().fault = fault
                    lua.globals().heading = title
                    lua.globals().message = body
                    lua.execute('''
                        local P=getmetatable(root).__index
                        local alpha,size=P.alpha,P.font_size
                        if fault~='font' then
                            function P:alpha() return math.floor(alpha(self)*255+.5)/255 end
                        end
                        if fault~='opacity' then
                            function P:font_size() return math.floor(size(self)) end
                        end
                        n.title:set_text(heading); n.body:set_text(message)
                        announce(1)
                        local first=assert(root:child('kyohud_announce'),'initial composition refused')
                        for i=1,178 do
                            notice_gui.advance(1/120)
                            local msg=continuous()
                            assert(msg==first and not hud._hud_presenter.stock and not finished)
                            assert(msg:child('body'):text()==message and msg:alpha()>0)
                            if i==40 then assert(msg:alpha()==1) end
                        end
                        n.ticks(5)
                        assert(finished==1 and not alive(first) and not hud._hud_presenter.stock)
                    ''')

    def test_mid_fade_loss_has_a_reason_and_preserves_remaining_time(self):
        vm = portable()
        vm.execute('''
            local m=kyohud.hud.notifications
            assert(m.presenter_installed and m.advance_announcement)
            local step=m.advance_announcement
            function m:advance_announcement(...)
                local ok,reason=step(self,...)
                if not ok then first=reason end
                return ok,reason
            end
            announce(4); n.tick(); assert(not first)
            root:child('kyohud_announce'):child('body'):set_alpha(0)
            n.tick(); assert(first=='body' and not finished)
            assert(hud._hud_presenter.stock.seconds>0 and hud._hud_presenter.stock.seconds<4)
        ''')

    def test_title_plate_and_margins_survive_native_precision(self):
        for rgb, font in ((True, False), (False, True), (True, True)):
            with self.subTest(rgb=rgb, font=font):
                lua = portable()
                lua.execute('root:set_shape(0,0,1198,673.875)')
                fixture.notice_spaces(lua)
                lua.globals().quantize = rgb
                lua.globals().whole_size = font
                lua.execute('''
                    local P=getmetatable(root).__index
                    local color, size=P.color, P.font_size
                    local function byte(x) return math.floor(x*255+.5)/255 end
                    function P:color()
                        local c=color(self)
                        if quantize and (self._kind=='text' or self._kind=='rect') then
                            return Color(c.a,byte(c.r),byte(c.g),byte(c.b))
                        end
                        return c
                    end
                    function P:font_size()
                        local f=size(self)
                        return whole_size and math.floor(f+.5) or f
                    end
                    announce(4)
                    assert(not hud._hud_presenter.stock,'valid notice handed back to stock')
                    local msg,edges=continuous()
                    n.ticks(2)
                    assert(continuous()==msg and msg:child('title'):text()==n.title:text())
                    assert(msg:child('body'):text()==n.body:text() and not n.present:visible())
                    msg:child('title'):set_color(Color(1,1,.75,.34)); n.tick()
                    assert(not alive(msg) and not alive(edges),'stale ink survived')
                    local stock=assert(hud._hud_presenter.stock)
                    assert(stock.seconds>0 and stock.seconds<4 and not finished)
                ''')

    def test_rejected_backdrop_is_a_normal_handoff_not_a_lua_error(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute('''
            local P=getmetatable(root).__index
            local gradient=P.gradient
            function P:gradient(cfg)
                local g=gradient(self,cfg)
                if cfg.name=='notice_gradient' then g:set_layer(6) end
                return g
            end
            local raw=pcall; local errors=0
            local function count(ok,...)
                if not ok then errors=errors+1 end
                return ok,...
            end
            pcall=function(...) return count(raw(...)) end
            announce(4); pcall=raw
            assert(hud._hud_presenter.stock.seconds==4 and not finished)
            assert(not root:child('kyohud_announce') and not target_panel:child(edge_name))
            assert(errors==0,'caught error on a supported fallback')
        ''')
