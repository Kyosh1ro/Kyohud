"""Mission-directed removal is distinct from an ordinary end of assault."""
import os
from pathlib import Path
import unittest

from test_hud_assault_r28 import scene, stock_dispatch, STOCK_SURFACE
from test_hud_r12_side_effects import methods


PORTABLE = '''
function HUDManager:hide_panels(a,b)
    if a=='assault_panel' and b=='hostages_panel' then requested=true end
end
'''

START = '''
    _na.num_hostages:set_text('4')
    RT:mount(H)
    if not idle then start(2);_na.assault_panel:set_visible(true) end
    tick(.05)
    function plate() return idle and A._idle_hostages._root_panel or A._root_panel end
    function check_at(factor)
        local root=assert(plate())
        if factor==0 then
            assert(not root:visible() and not A._native_acquired and #NV._entries==0,'assault outlived stock')
            assert(_na.num_hostages:visible() and _na.icon_assaultbox:visible())
            return
        end
        assert(root:visible() and root:parent()==RT._root_panel and RT._root_panel:visible())
        assert(A._native_acquired and #NV._entries==(idle and 7 or 14) and not _na.num_hostages:visible())
        assert(math.abs(root:alpha()-factor)<.0001,'wrong fade '..root:alpha()..' expected '..factor)
        if idle then
            local n=A._idle_hostages._hostages_prim
            assert(n:visible() and n:text()=='4')
        else
            assert(A._title_a:visible() and A._title_a:text()~='' and A._hostages_prim:visible())
            assert(A:_verify_render() and A:_verify_render_light())
        end
    end
    check_at(1)
'''


def termination(host=True, idle=False, native=False, mode='besiege', total=None):
    setup = PORTABLE
    if native:
        setup = stock_dispatch(Path(os.environ['BLT28']), Path(os.environ['KYOHUD_PD2_LUA']))
        setup += '\nElementTerminateAssault={super={on_executed=function() completed=(completed or 0)+1 end}}\n'
        setup += '\n'.join((
            methods('managers/mission/elementterminateassault.lua', 'ElementTerminateAssault:on_executed'),
            methods('managers/group_ai_states/groupaistatebesiege.lua', 'GroupAIStateBesiege:terminate_assaults'),
            methods('managers/hudmanagerpd2.lua', 'HUDManager:hide_panels'),
            methods('../core/lib/utils/coreevent.lua', 'seconds'),
        ))
    v = scene(mode, host, total, before_load=setup)
    v.globals().idle = idle
    if native:
        v.execute(STOCK_SURFACE)
    if not total:
        v.execute(START)
    return v


class Termination(unittest.TestCase):
    def test_only_the_stock_pair_retires_this_corner_across_rebuild(self):
        for idle in (False, True):
            with self.subTest(idle=idle):
                termination(idle=idle).execute('''
                    local ap,hp=_na.assault_panel,_na.hostages_panel
                    H:hide_panels('unrelated','hostages_panel');tick(.01);check_at(1)
                    H:hide_panels('assault_panel','hostages_panel');assert(requested)
                    ap:set_alpha(.47);hp:set_alpha(.47);tick(.005);check_at(.47)
                    RT:rebuild(H);tick(.1);check_at(.47)
                    ap:set_alpha(0);hp:set_alpha(0);tick(.01);check_at(0)
                    tick(.51);check_at(0)
                    local old=H._hud_assault_corner
                    H._hud_assault_corner=setmetatable({},getmetatable(old))
                    for k,v in pairs(old) do H._hud_assault_corner[k]=v end
                    ap:set_alpha(1);hp:set_alpha(1);tick(.55);check_at(1)
                ''')

    def test_independent_wave_and_vip_boxes_do_not_fade_with_the_assault(self):
        for wave in (False, True):
            with self.subTest(wave=wave):
                if wave:
                    v = termination(mode='skirmish', total=9)
                    v.execute('RT:mount(H);start(2);tick(.05);covered(2);independent=WT')
                else:
                    v = termination()
                    v.execute('vip(true,true);tick(.05);check_vip_cover();independent=shield')
                v.execute('''
                    H:hide_panels('assault_panel','hostages_panel')
                    for _,a in ipairs({.66,0}) do
                        _na.assault_panel:set_alpha(a);_na.hostages_panel:set_alpha(a);tick(.01)
                        assert(not A._root_panel:visible() and #NV._entries==0,'independent box lost')
                        assert(independent:visible() and independent:alpha()==1 and independent:parent():visible())
                    end
                ''')

    def test_mission_before_reenable_and_after_repeated_termination(self):
        termination().execute('''
            kyohud.settings.enable_assault=false;A:refresh_settings(H)
            assert(not A._mounted and #NV._entries==0)
            H:hide_panels('assault_panel','hostages_panel')
            _na.assault_panel:set_alpha(.6);_na.hostages_panel:set_alpha(.6)
            kyohud.settings.enable_assault=true;A:refresh_settings(H);tick(.01);check_at(.6)
            H:hide_panels('assault_panel','hostages_panel');tick(.01);check_at(.6)
            local p=_na.assault_panel;local read=p.alpha
            function p:alpha() error('temporarily unreadable') end
            tick(.01);check_at(0);p.alpha=read;tick(.01);check_at(.6)
            _na.hostages_panel:set_visible(false);tick(.01);check_at(0)
            _na.hostages_panel:set_visible(true);tick(.01);check_at(.6)
        ''')

    def test_transparent_or_invalid_full_frame_is_not_proof(self):
        termination().execute('''
            local p=plate()
            for _,a in ipairs({0,.45,0/0,math.huge}) do
                check_at(1);p:set_alpha(a)
                assert(not A:_verify_render(),'full accepted a transparent banner')
                assert(not A:_verify_render_light())
                p:set_alpha(1);check_at(1)
            end
        ''')

    def test_failed_fade_yields_without_writing_parents_then_recovers(self):
        termination().execute('''
            H:hide_panels('assault_panel','hostages_panel')
            local p=plate();local setter=p.set_alpha
            function p:set_alpha() end
            _na.assault_panel:set_alpha(.5);_na.hostages_panel:set_alpha(.5)
            tick(.01);check_at(0)
            assert(_na.assault_panel:alpha()==.5 and _na.hostages_panel:alpha()==.5)
            p.set_alpha=setter;tick(.01);assert(plate()==p);check_at(.5)
            _na.hostages_panel:set_alpha(.4);tick(.01);check_at(0)
            _na.assault_panel:set_alpha(.4);tick(.01);check_at(.4)
        ''')

    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
    def test_actual_mission_element_and_two_original_fades(self):
        for host in (False, True):
            for idle in (False, True):
                with self.subTest(host=host, idle=idle):
                    termination(host, idle, True).execute('''
                        local a,b=_na.assault_panel,_na.hostages_panel
                        local steps={};local writes=0
                        for _,p in ipairs({a,b}) do
                            function p:animate(fn)
                                local step=coroutine.wrap(fn);step(self);steps[#steps+1]=step
                            end
                            for _,key in ipairs({'set_visible','set_alpha'}) do
                                local f=p[key];p[key]=function(...) writes=writes+1;return f(...) end
                            end
                        end
                        ElementTerminateAssault:on_executed({})
                        assert(G._police_activity_blocked and completed==1 and #steps==2 and writes==0)
                        check_at(1)
                        local elapsed=0
                        for _,dt in ipairs({.125,.375,.25,.25}) do
                            for _,step in ipairs(steps) do step(dt) end
                            elapsed=elapsed+dt;local f=1-elapsed
                            assert(a:alpha()==f and b:alpha()==f and b:visible()==(f>0))
                            tick(.005);check_at(f);tick(dt-.005);check_at(f)
                        end
                        tick(.61);check_at(0)
                        assert(writes==10 and not a:visible() and not b:visible())
                        assert(_na.third_party:visible() and completed==1)
                    ''')
