"""Phalanx/wave truth table with and without the real dispatcher and producers."""
import os
from pathlib import Path
import re
import unittest

from test_hud_assault_r28 import scene, stock_dispatch, STOCK_SURFACE


OBSERVE = r"""
    function team()
        return G._teams.law1
    end
    G._teams={law1={}}
    function see(percent, qualitative)
        assert(visible() and A:_verify_render() and A._glyph_prim==nil)
        local base=A._title_panel
        local front=A._title_a
        assert(front:text():find('ÉLIMINEZ LE VIP',1,true) and front:visible() and base:visible())
        assert(front:alpha()==1 and base:alpha()==1 and front:parent()==base)
        assert(A._title_b:x()>=0 and A._title_b:x()<=front:w()+.1)
        local line=base:child('kyohud_vip_protection')
        if percent or qualitative then
            assert(line and line:visible() and line:alpha()==1 and line:parent()==base,'no readable protection')
            check_vip_cover()
            assert(line:x()>=0 and line:y()>=front:y()+front:h()-.01 and line:y()+line:h()<=base:h()+.01)
            local _,_,w,h=line:text_rect()
            assert(w>0 and w<=line:w()+.01 and h>0 and h<=line:h()+.01 and line:x()+line:w()<=base:w()+.01)
            if percent then
                assert(line:text()=='POLICE DAMAGE REDUCTION: '..percent..'%',line:text())
            else assert(line:text()=='POLICE PROTECTED',line:text()) end
            assert(not front:text():find('%',1,true))
        else
            assert(not line or not line:visible(),'stale protection')
            assert(not B:visible() and A._root_panel:y()==36*A._layout_cache.es,'unnecessary clearance')
            assert(#NV._entries==14 and shield:visible() and not NV._whitelist[shield])
        end
        assert(A._hostages_prim:text()=='4' and A._converted_prim:text()=='2')
        return line
    end
"""


class Captain(unittest.TestCase):
    def test_known_bad_and_vanished_value_without_a_new_mode_or_title(self):
        for host in (True, False):
            for scale in (.95, 1, 1.05):
                with self.subTest(host=host, scale=scale):
                    vm=scene('besiege',host,None)
                    vm.globals().scale=scale
                    vm.execute(OBSERVE+r"""
                        function G:_get_law1_team() return team() end
                        kyohud.settings.hud_scale=scale
                        RT:mount(H);start(2);vip(true,false);tick(.51);see()
                        H:set_buff_enabled('vip',true);tick();local line=see(nil,true)
                        local a,b=A._title_a,A._title_b
                        team().damage_reduction=.20;tick(.51);assert(see(20)==line)
                        for _,value in ipairs({0/0,math.huge,-.1,1.1,false}) do
                            team().damage_reduction=value;H:set_buff_enabled('vip',true);tick()
                            assert(see(nil,true)==line)
                        end
                        team().damage_reduction=.35;H:set_buff_enabled('vip',true);tick();see(35)
                        local old=line.set_text
                        line:set_text('wrong');line.set_text=function() end
                        tick(.001);assert(not visible() and shield:visible() and #NV._entries==0)
                        line.set_text=old;tick(.7);assert(see(35)==line)
                        assert(a==A._title_a and b==A._title_b)
                        team().damage_reduction=nil;H:set_buff_enabled('vip',false);tick();see()
                        vip(false,false);tick();assert(visible() and not line:visible())
                    """)

    def test_unavailable_translation_does_not_become_a_qualitative_or_numeric_label(self):
        for missing in ('ERROR: missing key', '  ', 'LOC:ID'):
            with self.subTest(missing=missing):
                vm = scene('besiege', False, None)
                vm.globals().missing = missing
                vm.execute(OBSERVE + r"""
                    local old = managers.localization.text
                    function managers.localization:text(k)
                        if k=='ky_hud_assault_protected' or k=='ky_hud_assault_reduction' then return missing end
                        return old(self,k)
                    end
                    function G:_get_law1_team() return team() end
                    RT:mount(H);start(2);vip(true,true);tick(.6);local line=see(nil,true)
                    team().damage_reduction=.15;H:set_buff_enabled('vip',true);assert(see(15)==line)
                """)

    def test_new_shield_and_foreign_caption_do_not_inherit_coverage(self):
        vm = scene('besiege', False, None)
        vm.execute(OBSERVE + r"""
            function G:_get_law1_team() return team() end
            team().damage_reduction=.15
            RT:mount(H);start(2);vip(true,true);tick(.6);local line=see(15)
            local p, label = A._title_panel, 'kyohud_vip_protection'
            local other=p:text({name=label,text='owner'})
            tick(.002);assert(not visible() and shield:visible() and #NV._entries==0)
            tick(.6);assert(other:text()=='owner' and other:visible() and not visible())
            p._children[label]=line;tick(.6);assert(see(15)==line)
            local backing=V:bitmap({name='vip_icon',texture='unrelated',w=38,h=38})
            tick(.002);assert(not visible() and B:visible() and backing:visible())
            V._children.vip_icon=shield;tick(.6);assert(see(15)==line)
            for _,key in ipairs({'_x','_y','_layer','_alpha','_visible','_font_size','_w','_h'}) do
                local before=line[key];assert(before~=nil)
                if key=='_visible' then line[key]=false else line[key]=0/0 end
                assert(not A:_verify_render(),key);line[key]=before;assert(A:_verify_render() and see(15)==line)
            end
            line._color.a=0;assert(not A:_verify_render(),'transparent ink');line._color.a=1
            tick(.6);assert(see(15)==line)
            kyohud.settings.enable_assault=false;tick();assert(#NV._entries==0 and shield:visible())
            assert(not A._vip_line and not A._title_measure_owner)
        """)

    def test_missing_signature_does_not_invent_protection(self):
        vm=scene('besiege',False,None)
        vm.execute(OBSERVE+r"""
            RT:mount(H);start(2);tick()
            G._hunt_mode=true;H:set_buff_enabled('vip',true);tick(.6)
            assert(not visible() and B:visible() and shield:visible() and not A._vip)
            H:sync_set_assault_mode('phalanx');tick();see(nil,true)
            H:sync_set_assault_mode('normal');tick();assert(not visible() and not A._vip)
            H:set_buff_enabled('vip',false);tick();assert(visible() and not A._vip)
        """)

    def test_only_the_six_original_children_and_only_visible(self):
        for name in ('vip_icon', 'bg', 'left_top', 'left_bottom', 'right_top', 'right_bottom'):
            with self.subTest(name=name):
                vm = scene('besiege', True, None)
                vm.globals().leaf_name = name
                vm.execute(OBSERVE + r"""
                    local own=V:child(leaf_name)
                    local foreign=V:rect({name='extra',alpha=.3})
                    local writes=0
                    local function trap() writes=writes+1;error('not a leased property') end
                    for _,p in ipairs({V,foreign,C._hud_panel}) do
                        p.set_visible=trap;p.set_alpha=trap;p.remove=trap;p.clear=trap
                    end
                    B.set_alpha=trap;B.clear=trap;B.remove=trap
                    own.set_alpha=trap
                    RT:mount(H);start(2);vip(true,true);tick(.51)
                    assert(not own:visible(),'uncovered '..leaf_name)
                    local line=see(nil,true)
                    local other=V:bitmap({name=leaf_name,w=38,h=38,texture=own._texture})
                    other.set_visible=trap;other.set_alpha=trap
                    tick(.001);tick(.6)
                    assert(not visible() and #NV._entries==0 and own:visible() and other:visible())
                    assert(not NV._whitelist[other] and not NV._whitelist[own] and writes==0)
                    V._children[leaf_name]=own;tick(.51);assert(see(nil,true)==line)
                    local old=own._parent;own._parent=B;tick(.002)
                    assert(not visible() and own:visible() and #NV._entries==0)
                    own._parent=old;tick(.6);assert(see(nil,true)==line)
                    own:set_visible(true);tick(.005);tick(.51)
                    assert(not visible() and #NV._entries==0 and own:visible() and shield:visible())
                    assert(writes==0 and foreign:visible() and foreign:alpha()==.3)
                """)

    def test_refused_acquisition_and_pending_restore_across_disable(self):
        for throws in (False, True):
            with self.subTest(throws=throws):
                vm = scene('besiege', False, None)
                vm.globals().throws = throws
                vm.execute(OBSERVE + r"""
                    RT:mount(H);start(2);vip(true,false);tick(.6);see()
                    local leaf=V:child('right_bottom')
                    local setter=leaf.set_visible
                    function leaf:set_visible(v)
                        if v then return setter(self,v) end
                        if throws then setter(self,v);error('write then throw') end
                    end
                    H:set_buff_enabled('vip',true);tick(.001)
                    assert(not visible() and B:visible() and shield:visible() and leaf:visible())
                    assert(#NV._entries==0 and not NV._whitelist[leaf])
                    leaf.set_visible=setter;tick(.6);see(nil,true)
                    local gen=RT._generation
                    leaf.set_visible=function() end
                    kyohud.settings.enable_assault=false;tick(.01)
                    assert(#NV._entries==1 and NV:_holds_hidden_visible('assault',gen,leaf))
                    assert(not leaf:visible() and shield:visible() and NV._whitelist[leaf].visible)
                    leaf.set_visible=setter;tick(.01)
                    assert(leaf:visible() and #NV._entries==0 and not NV._whitelist[leaf])
                    kyohud.settings.enable_assault=true;tick(.6);see(nil,true)
                    RT:destroy(H); RT:destroy(H)
                    assert(leaf:visible() and shield:visible() and #NV._entries==0)
                """)

    def test_lost_ancestry_texture_and_proof_before_first_acquisition(self):
        for fault in ("V:child('left_top'):set_image('other')", "shield:set_visible(false)",
                      "B._parent=V", "V._alpha=.7", "B._w=201", "shield._w=39",
                      "V._x=0", "V:child('bg')._layer=1", "RT._root_panel._alpha=0",
                      "C._hud_panel._children.kyohud_root_panel=nil", "RT._root_panel._visible=false",
                      "V:bitmap({name='vip_icon',texture=shield._texture,w=38,h=38})"):
            with self.subTest(fault=fault):
                vm = scene('besiege', True, None)
                vm.execute("RT:mount(H);start(2);tick(.6);assert(visible());"+fault+r"""
                    local writes=0
                    for _,p in pairs(V._children) do p.set_visible=function() writes=writes+1 end end
                    vip(true,true)
                    tick(.001);assert(writes==0 and not visible() and #NV._entries==0 and B:visible())
                """)

    def test_mode_and_buff_boundaries_do_not_wait_for_a_tick(self):
        for host in (True, False):
            for first in ('mode', 'buff'):
                with self.subTest(host=host, first=first):
                    vm = scene('besiege', host, None)
                    vm.globals().first = first
                    vm.execute(OBSERVE + r"""
                        function G:_get_law1_team() return team() end
                        RT:mount(H);start(2);tick(.6);assert(visible())
                        local clock=A._banner_clock
                        team().damage_reduction=.2
                        if first=='buff' then
                            H:set_buff_enabled('vip',true)
                            assert(not visible() and shield:visible() and #NV._entries==0,'unidentified buff')
                        end
                        G._hunt_mode=true;H:sync_set_assault_mode('phalanx')
                        if first=='mode' then see();H:set_buff_enabled('vip',true) end
                        local line=see(20)
                        assert(A._banner_clock==clock and team().damage_reduction==.2)
                        local x=A._title_x
                        team().damage_reduction=.3;H:set_buff_enabled('vip',true)
                        assert(see(30)==line and A._title_x==x)
                        G._hunt_mode=false;H:sync_set_assault_mode('normal')
                        assert(not visible() and shield:visible() and #NV._entries==0 and B:visible())
                        team().damage_reduction=nil;H:set_buff_enabled('vip',false)
                        assert(visible() and not line:visible() and not B:visible() and #NV._entries==14)
                        assert(A._title_a:text():find('POLICE ASSAULT IN PROGRESS',1,true))
                        assert(A._banner_clock==clock)
                        tick(.001);assert(visible() and not line:visible())
                    """)

    def test_live_without_relay_and_foreign_buff(self):
        vm = scene('besiege', False, None)
        vm.execute(OBSERVE + r"""
            function G:_get_law1_team() return team() end
            team().damage_reduction=.15
            RT:mount(H);start(2);vip(true,true);tick(.51);local line=see(15)
            team().damage_reduction=.25;tick(.002);assert(see(25)==line)
            team().damage_reduction=nil;tick(.002);assert(see(nil,true)==line)
            team().damage_reduction=.15;tick(.002);assert(see(15)==line)
            H:set_buff_enabled('other',true)
            assert(not visible() and #NV._entries==0 and shield:visible() and B:visible())
            tick(.6);assert(not visible() and #NV._entries==0 and shield:visible())
            H:set_buff_enabled('vip',true);assert(see(15)==line)
        """)

    def test_preceding_constructor_posthook_cannot_donate_a_lookalike(self):
        # GetFunction still reports the stock chunk when a previous PostHook
        # replaces an object BEFORE KyoHUD can see its identity.
        for site in ('corner', 'factory'):
            with self.subTest(site=site):
                setup = r"""
                    local function replace(box)
                        original_edge=box:child('right_top')
                        alien_edge=box:bitmap({name='right_top',w=8,h=8,
                            texture='guis/textures/pd2/hud_corner'})
                        attempted=0
                        function alien_edge:set_visible(value) attempted=attempted+1;self._visible=value end
                    end
                """
                if site == 'corner':
                    setup += "Hooks:PostHook(HUDAssaultCorner,'init','third_party',function(c) replace(c._vip_bg_box) end)"
                else:
                    setup += r"""
                        local factory=HUDBGBox_create
                        function HUDBGBox_create(...)
                            local box=factory(...);replace(box);return box
                        end
                        local get=Hooks.GetFunction
                        function Hooks:GetFunction(obj, key)
                            if obj==_G and key=='HUDBGBox_create' then return factory end
                            return get(self, obj, key)
                        end
                    """
                vm = scene('besiege', True, None, before_load=setup)
                vm.execute(r"""
                    assert(original_edge and alien_edge~=original_edge and V:child('right_top')==alien_edge)
                    RT:mount(H);start(2);tick(.51);assert(visible())
                    vip(true,true);tick(.001);tick(.6)
                    assert(attempted==0 and alien_edge:visible(), 'foreign corner written')
                    assert(not visible() and shield:visible() and B:visible() and #NV._entries==0)
                    assert(not NV._whitelist[alien_edge])
                """)

    def test_foreign_constructor_and_alien_box_factory_remain_native(self):
        for replace in ('HUDAssaultCorner.init', 'HUDBGBox_create'):
            with self.subTest(replace=replace):
                replacement = f'local old={replace}; {replace}=function(...) return old(...) end\n'
                vm = scene('besiege', True, None, before_load=replacement)
                vm.execute('''
                    RT:mount(H);start(2);tick(.51);assert(visible())
                    vip(true,true);tick(.01);tick(.6)
                    assert(B:visible() and shield:visible() and not visible() and #NV._entries==0)
                ''')

    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
    def test_stock_roles_orders_dropin_coroutines_and_independent_health(self):
        src=Path(os.environ['KYOHUD_PD2_LUA'])
        stock=stock_dispatch(Path(os.environ['BLT28']),src)
        def extract(path, fn):
            return re.search(r'^function '+re.escape(fn)+r'\(.*?^end\b',
                (src/'lib'/path).read_text('utf-8-sig'),re.M|re.S)[0]
        corner = (src/'lib/managers/hud/hudassaultcorner.lua').read_text('utf-8-sig')
        tail = corner[corner.index('\tif self._hud_panel:child("buffs_panel")'):]
        tail = tail[:tail.index('\nend')+4]
        factory = extract('managers/hud/hudobjectives.lua', 'HUDBGBox_create')
        stock += r"""
            local make, color = _make_panel_extended, Color
            Color=setmetatable({white=color(1,1,1,1)},{__call=function(_,...)return color(...) end})
            function _make_panel_extended(...)
                local p=make(...)
                function p:left() return self:x() end
                function p:set_right(x) self:set_x(x-self:w()) end
                function p:set_bottom(y) self:set_y(y-self:h()) end
                function p:set_center(x,y) self:set_x(x-self:w()/2);self:set_y(y-self:h()/2) end
                local rect=p.rect
                function p:rect(opts)
                    local r=rect(self,opts)
                    r.child=nil
                    if not opts.w then r._w=self:w() end
                    if not opts.h then r._h=self:h() end
                    return r
                end
                return p
            end
            assert(loadstring([["""+factory+r""" ]], '@lib/managers/hud/hudobjectives.lua'))()
            assert(loadstring([[
            function HUDAssaultCorner:init(hud)
                self._hud_panel=hud.panel
                local assault_panel=hud.panel:child('assault_panel')
            """+tail+r""" ]], '@lib/managers/hud/hudassaultcorner.lua'))()
        """
        replay=extract('managers/hud/hudobjectives.lua','HUDBGBox_animate_bg_attention')
        replay+='\nCopLogicPhalanxVip={}\n'+extract('units/enemies/cop/logics/coplogicphalanxvip.lua',
                                                  'CopLogicPhalanxVip._chk_should_breakup')
        for host in (False,True):
            for order in ('mode','buff','dropin'):
                with self.subTest(host=host, order=order):
                    vm=scene('besiege',host,None,before_load=stock)
                    vm.globals().order=order
                    vm.execute(STOCK_SURFACE+'\n'+replay+'\n'+OBSERVE+r"""
                        local bg=V:child('bg')
                        C._vip_bg_box_bg_color={red=0,green=.66,blue=1}
                        callback=function(_,_,k) assert(k=='HUDBGBox_animate_bg_attention');return _G[k] end
                        function bg:stop() self.thread=nil end
                        function bg:animate(f,cfg)
                            self.thread=coroutine.create(f);assert(coroutine.resume(self.thread,self,cfg))
                        end
                        local function buff(n)
                            if host then G:set_phalanx_damage_reduction_buff(n)
                            else UnitNetworkHandler:sync_damage_reduction_buff(n) end
                        end
                        local function set(v)
                            if host then G:set_assault_endless(v) else UnitNetworkHandler:sync_assault_endless(v) end
                        end
                        if order~='dropin' then RT:mount(H);start(2);tick() end
                        if order=='buff' then
                            buff(.10);tick();assert(not visible() and not A._vip and B:visible())
                        end
                        if order=='dropin' then start(2);buff(.10) end
                        set(true)
                        if order=='dropin' then RT:mount(H) end
                        tick(.6)
                        if order=='mode' then see();buff(.10);tick() end
                        local line=see(10)
                        local writes,restarts=0,0
                        local write=line.set_text
                        function line:set_text(x) writes=writes+1;return write(self,x) end
                        local rewrite=A._title_a.set_text
                        function A._title_a:set_text(x) restarts=restarts+1;return rewrite(self,x) end
                        local previous=10
                        for _,v in ipairs({10,15,20,20,25,30,35,40,45,50}) do
                            local n,x=writes,A._title_x
                            buff(v/100)
                            assert(line:text():find(v..'%',1,true),'late between two updates')
                            check_vip_cover()
                            assert(team().damage_reduction==v/100)
                            tick(.003);assert(see(v)==line)
                            assert(math.abs(A._title_x-(x-.003*60))<.001)
                            assert(writes==n+(previous==v and 0 or 1) and restarts==0)
                            previous=v
                            for j=1,3 do
                                assert(coroutine.resume(bg.thread,.01));assert(not bg:visible() and B:visible())
                                tick(.004);assert(see(v)==line)
                            end
                        end
                        local hp,flee=1,0
                        tweak_data.group_ai={phalanx={vip={health_ratio_flee=.2}}}
                        function CopLogicPhalanxVip.breakup() flee=flee+1 end
                        local damage={health_ratio=function() return hp end}
                        local data={unit={character_damage=function() return damage end}}
                        for _,n in ipairs({.201,.200,.199}) do
                            hp=n;CopLogicPhalanxVip._chk_should_breakup(data);tick();see(50)
                        end
                        assert(flee==2)
                        C._point_of_no_return=true;tick();assert(not visible() and B:visible() and shield:visible())
                        C._point_of_no_return=false;tick();see(50)
                        buff(-1);see();assert(not team().damage_reduction and not bg.thread)
                        tick();see()
                        set(false);assert(not A._vip and visible() and not line:visible())
                        tick();assert(visible() and not A._vip)
                    """)
