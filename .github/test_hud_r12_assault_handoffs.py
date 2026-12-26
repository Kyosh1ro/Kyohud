"""T12.4: exercise the native tint/alpha split and the end of the stock close."""
import unittest
from unittest.mock import patch

import test_hud_assault_first_preparation as prep
from test_hud_assault_alternation import start_assault
from test_hud_assault_split_presentation import make_banner
import test_hud_idle_hostages as quiet
from test_hud_r12_marks import install


# A primitive's opacity can change without rewriting its tint. In particular,
# set_alpha(1) cannot repair a translucent tint from an earlier animation frame.
CHANNELS = r'''
local factory = _make_panel_extended
function _make_panel_extended(name)
    local panel = factory(name)
    for _, kind in ipairs({'text','rect','bitmap'}) do
        local make = panel[kind]
        panel[kind] = function(self, cfg)
            local p = make(self, cfg)
            if p and cfg.name and cfg.name:find('kyohud_assault_',1,true) then
                p.tint = cfg.color or Color(1,1,1,1)
                p.opacity = cfg.alpha or 1
                function p:alpha() return self.opacity end
                function p:set_alpha(a) self.opacity = a end
                function p:color()
                    local c = self.tint
                    return Color(c.a * self.opacity, c.r, c.g, c.b)
                end
                function p:set_color(c) self.tint = c end
            end
            return p
        end
    end
    return panel
end
'''


def banner(atlas=False):
    attach = prep.attach_native

    def setup(lua):
        attach(lua)
        if atlas:
            install(lua)

    with patch.object(prep, 'attach_native', setup), patch.object(prep, 'DIESEL', prep.DIESEL + CHANNELS):
        return make_banner('english', 1198, 673.875)


class BannerHandoffs(unittest.TestCase):
    def test_title_and_status_survive_every_host_and_client_frame(self):
        for host in (True, False):
            with self.subTest(host=host):
                lua = banner()
                lua.globals().host = host
                lua.execute('''
                    s=managers.groupai:state(); Network._is_server=host; s._is_server=host
                    assert(A._native_acquired and A._root_panel:visible())
                    _na.assault_panel:set_visible(true)
                ''')
                start_assault(lua)
                lua.execute('''
                    local seen, ticker, title = {}, A._ticker_a, A._title_a
                    for i=1,2400 do
                        if i==70 then s._task_data.assault.phase='sustain' end
                        if i==1400 then s._task_data.assault.phase='fade' end
                        A:update(managers.hud,2+i/120,1/120)
                        assert(A._root_panel:visible() and A._native_acquired, 'stock handoff at '..i)
                        assert(_na.text_panel:alpha()==0 and not _na.num_hostages:visible())
                        assert(A._title_a==title and title:visible() and title:alpha()==1)
                        assert(A._ticker_a==ticker and ticker:visible())
                        if not A._transition_active then
                            assert(ticker:color().a==1, 'settled label lost ink')
                            seen[ticker:text()]=true
                        end
                    end
                    assert(seen.HARD)
                    if host then assert(seen.SUSTAIN and seen.FADE)
                    else assert(seen.ASSAULT and not seen.SUSTAIN and not seen.FADE) end
                ''')

    def test_opacity_applies_once_on_both_copies_and_dark_plates(self):
        for atlas in (False, True):
            with self.subTest(atlas=atlas):
                lua = banner(atlas)
                start_assault(lua)
                lua.execute('''
                    assert(A._native_acquired and A._transition_active)
                    assert((not not A._status_bg._is_bitmap)==(not not target))
                    for _,p in ipairs({A._status_bg,A._hostages_bg,A._converted_bg}) do
                        assert(math.abs(p:color().a - 237/255)<.001, 'doubled plate opacity')
                    end
                    for i=1,17 do
                        A:update(managers.hud,2+i/120,1/120)
                        for _,p in ipairs({A._ticker_a,A._ticker_b,A._outgoing_ticker_a,A._outgoing_ticker_b}) do
                            assert(p:visible() and p:alpha()>0 and p:alpha()<1)
                            assert(math.abs(p:alpha()-p:color().a)<.001, 'doubled ticker opacity')
                        end
                    end
                    A:update(managers.hud,2.2,.2-17/120)
                    assert(A._native_acquired and not A._transition_active)
                    local p=A._ticker_a; local tint=p.tint
                    p:set_color(Color(0,tint.r,tint.g,tint.b))
                    A:update(managers.hud,2.21,.01)
                    assert(not A._root_panel:visible() and _na.text_panel:alpha()==.37)
                    p:set_color(tint); A:update(managers.hud,2.22,.01)
                    assert(p==A._ticker_a and p:color().a==1 and A._native_acquired)
                ''')

    def test_closed_stock_box_is_not_an_active_assault(self):
        lua = quiet.IdleHostages().idle(3)
        lua.execute('''
            covered('3')
            local c=managers.hud._hud_assault_corner
            local ap,box,icon=_na.assault_panel,c._bg_box,_na.icon_assaultbox
            local row=a._idle_hostages._root_panel
            -- The native close_done hides the zero-width box, NOT assault_panel.
            ap:set_visible(true); c._assault=false; c._remove_hostage_offset=true
            box:set_shape(0,0,0,38); box:set_visible(false); icon:set_alpha(0)
            local t=10
            local function tick()
                t=t+.05; a:update(managers.hud,t,.05)
                assert(ap:visible() and icon:visible() and _na.text_panel:alpha()==.37)
            end
            local function yield_stock()
                tick(); assert(not row:visible() and _na.num_hostages:visible())
            end
            yield_stock() -- zero during the blink is not its terminal state
            c._remove_hostage_offset=nil; icon:set_alpha(1); yield_stock()
            icon:set_alpha(0); tick(); covered('3')
            assert(row==a._idle_hostages._root_panel and not a._root_panel:visible())
            box:set_visible(true); yield_stock(); box:set_visible(false)
            c._start_assault_after_hostage_offset=true; yield_stock()
            c._start_assault_after_hostage_offset=nil
            c._casing=true; yield_stock(); c._casing=false
            c._point_of_no_return=true; yield_stock(); c._point_of_no_return=false
            _na.num_hostages:set_text('0'); tick(); covered('0')
        ''')
