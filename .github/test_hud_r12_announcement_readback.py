"""T12.4: keep the owned announcement on fractional safe-area layouts."""
import unittest

from test_hud_notifications import fixture, portable


class AnnouncementReadback(unittest.TestCase):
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
