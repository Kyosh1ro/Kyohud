"""Finite assaults and VIP handoffs. Exercise the HUD relays, not a second renderer."""
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import test_hud_assault_render as render


SCENE = r'''
    H=managers.hud; C=H._hud_assault_corner; G=managers.groupai:state()
    A=kyohud.hud.assault; RT=kyohud.hud.runtime; NV=kyohud.hud.native_visibility
    Network={is_server=function() return host end}
    G._is_server=host
    G._task_data={assault={active=false}}
    managers.skirmish={is_skirmish=function() return mode=='skirmish' end,
        current_wave_number=function() return synced end}
    local level={group_ai_state=mode,wave_count=total}
    function managers.job:current_level_data() return level end
    function managers.job:current_level_wave_count() return level.wave_count or math.huge end
    function managers.job:current_level_id() return mode=='safehouse' and 'chill_combat' or 'skm_mus' end
    function managers.localization:to_upper_text(key,m)
        if key=='hud_assault_waves' then return 'VAGUE '..m.current..'/'..m.max end
        if key=='hud_assault_survived' then return 'SURVÉCU' end
        if key=='hud_assault_vip' then return 'ÉLIMINEZ LE VIP' end
        return 'LOC:'..key
    end
    C._max_waves=total or math.huge
    C._assault_color=Color(1,1,1,0); C._assault_survived_color=Color(1,.12,.9,.12)
    C._vip_assault_color=Color(1,1,.5,0)
    function C:should_display_waves() return self._max_waves < math.huge end
    if total then
        W=C._hud_panel:panel({name='wave_panel',w=145,h=38})
        WI=W:bitmap({name='waves_icon',texture='guis/textures/pd2/specialization/icons_atlas',w=38,h=38})
        WB=W:panel({w=100,h=38}); C._wave_bg_box=WB
        WT=WB:text({name='num_waves',text='VAGUE 0/'..total})
        for _,id in ipairs({'bg','left_top','right_top','left_bottom','right_bottom'}) do WB:rect({name=id}) end
        WB:child('right_bottom'):set_visible(false)
        foreign=W:rect({name='foreign'})
    end
    C:init({panel=C._hud_panel})
    B=C._hud_panel:child('buffs_panel'); _na.buffs_panel=B
    V=C._vip_bg_box; shield=V:child('vip_icon')
    function check_vip_cover()
        assert(visible() and A:_verify_render() and B:visible() and V:visible())
        assert(A._root_panel:y()==36*A._layout_cache.es and A._layout_cache.root_y==A._root_panel:y(),
               'reserved an empty strip above Winters')
        for _,id in ipairs({'vip_icon','bg','left_top','left_bottom','right_top','right_bottom'}) do
            local leaf=V:child(id)
            assert(leaf and not leaf:visible(),id..' still visible')
            assert(NV:_holds_hidden_visible('assault',RT._generation,leaf),id..' not leased')
            assert(NV._whitelist[leaf].visible and not NV._whitelist[leaf].alpha)
        end
        assert(not NV._whitelist[B] and not NV._whitelist[V] and #NV._entries==20)
    end
    function vip(enabled, buff)
        G._hunt_mode=enabled; H:sync_set_assault_mode(enabled and 'phalanx' or 'normal')
        H:set_buff_enabled('vip',buff)
    end
    t=0; synced=0
    function tick(dt)
        dt=dt or .01; t=t+dt; H:update(t,dt)
    end
    function start(n)
        if host then G._assault_number=n end
        H:sync_start_assault(n); G._assault_mode=true; synced=n
        G._task_data.assault={active=true,phase='build'}
    end
    function finish(n)
        G._task_data.assault.active=false; G._assault_mode=false
        if host then H:sync_assault_number(n) end
        H:sync_end_assault(0)
    end
    function visible()
        return A._root_panel:visible() and A._native_acquired and A._render_verified
    end
    function covered(n, count)
        assert(visible(),'KyoHUD yielded instead of covering wave '..n)
        assert(#NV._entries==(count or 21))
        assert(A._wave_text:visible() and A._wave_text:text()=='VAGUE '..n..'/'..total)
        assert(A._wave_icon:texture_name()==WI:texture_name() and A._wave_icon:visible())
        assert(A._wave_bg:x()>=0 and A._wave_bg:x()+A._wave_bg:w()<A._hostages_bg:x())
        assert(not WI:visible() and not WT:visible() and W:visible() and WB:visible() and foreign:visible())
        for _,p in pairs(WB._children) do assert(not p:visible()) end
        assert(A._hostages_prim:text()=='4' and A._converted_prim:text()=='2')
    end
    function released()
        assert(not A._native_acquired and #NV._entries==0)
        assert(WI:visible() and WT:visible() and WB:child('bg'):visible() and not WB:child('right_bottom'):visible())
        assert(foreign:visible() and W:visible() and WB:visible())
    end
'''


RELAYS = r'''
    -- Same constructor boundary as HUDAssaultCorner:init, including the
    -- frame factory. Test the original functions before installing hooks.
    if not Hooks.GetFunction then
        local install, originals=Hooks.PostHook,{}
        function Hooks:PostHook(obj,key,...)
            originals[obj]=originals[obj] or {}
            originals[obj][key]=originals[obj][key] or obj[key]
            return install(self,obj,key,...)
        end
        function Hooks:GetFunction(obj,key) return originals[obj] and originals[obj][key] or obj[key] end
    end
    assert(loadstring([[
        function HUDBGBox_create(parent,params)
            local box=parent:panel(params)
            local bg=box:rect({name='bg',w=box:w(),h=box:h(),layer=-1,alpha=.25})
            bg.child=nil
            for _,id in ipairs({'left_top','left_bottom','right_top','right_bottom'}) do
                box:bitmap({name=id,texture='guis/textures/pd2/hud_corner',w=8,h=8})
            end
            return box
        end
    ]], '@lib/managers/hud/hudobjectives.lua'))()
    assert(loadstring([[
        function HUDAssaultCorner:init(hud)
            self._hud_panel=hud.panel
            local buffs=hud.panel:panel({name='buffs_panel',x=1420,y=0,w=200,h=38,visible=false})
            local box=HUDBGBox_create(buffs,{x=162,y=0,w=38,h=38})
            self._vip_bg_box=box
            box:bitmap({name='vip_icon',texture='guis/textures/pd2/hud_buff_shield',w=38,h=38})
        end
    ]], '@lib/managers/hud/hudassaultcorner.lua'))()
    function HUDManager:sync_start_anticipation_music() end
    function HUDManager:set_buff_enabled(name, value)
        self._hud_assault_corner._hud_panel:child('buffs_panel'):set_visible(value)
    end
'''


def stock_dispatch(hooks, source):
    # Install actual manager and corner methods BEFORE the production hooks.
    def methods(path, *names):
        raw = (source / 'lib' / 'managers' / path).read_text('utf-8-sig')
        return '\n'.join(re.search(r'^function \w+:' + name + r'\(.*?^end\b', raw, re.M | re.S)[0]
                         for name in names)

    return '\nHooks={}\n' + hooks.read_text('utf-8-sig') + '\n' + methods(
        'hudmanagerpd2.lua', 'sync_start_assault', 'sync_assault_number', 'sync_end_assault',
        'sync_set_assault_mode', 'set_buff_enabled') + '\n' + methods(
        'hud/hudassaultcorner.lua', 'sync_start_assault', 'set_assault_wave_number',
        'sync_end_assault', 'sync_set_assault_mode', '_get_assault_strings',
        '_update_assault_hud_color', 'set_buff_enabled', 'get_completed_waves_string') + '\n' + methods(
        'hudmanager.lua', 'load', 'sync_start_anticipation_music') + '\nGroupAIStateBesiege=GroupAIState;UnitNetworkHandler={}\n' + methods(
        'group_ai_states/groupaistatebesiege.lua', 'team_data', '_get_law1_team',
        'set_phalanx_damage_reduction_buff', 'set_damage_reduction_buff_hud', 'set_assault_endless') + '\n' + methods(
        '../network/handlers/unitnetworkhandler.lua', 'sync_damage_reduction_buff', 'sync_assault_endless') + r'''
        print=function() end
        Idstring=Idstring or function(k) return k end
        managers.network={session=function() return {is_host=function() return host end} end}
        sent=0
        function managers.network:send_to_peers_synched() sent=sent+1 end
        UnitNetworkHandler._gamestate_filter={any_ingame=true}
        function UnitNetworkHandler._verify_gamestate(value) return value end
        managers.dialog={queue_narrator_dialog=function() end}
        managers.music={post_event=function(_,event) music=event end}
        tweak_data.levels={get_music_event=function(_,key) return key end}
        function tweak_data.levels:get_default_team_ID(kind) assert(kind=='combatant');return 'law1' end
        function HUDAssaultCorner:_set_hostage_offseted(value) self.offset=value end
        function HUDAssaultCorner:_end_assault() self._assault=false; self.offset=false end
        function HUDAssaultCorner:_set_text_list(ids) self.ids=ids end
        callback=function() return function() end end
    '''


STOCK_SURFACE = r'''
    local bg=V:child('bg'); function bg:stop() end; function bg:animate() self.playing=true end
    function _na.icon_assaultbox:set_image(path) self.image=path end
    for _,key in ipairs({'sync_start_assault','sync_end_assault','sync_set_assault_mode','update'}) do
        assert(#Hooks._function_hooks[HUDManager][key].overrides.post==1,key)
    end
'''


def scene(mode='safehouse', host=True, total=3, *, before_load=''):
    with patch.object(render, 'DIESEL', render.DIESEL + RELAYS + before_load):
        vm, ok = render._lua_with_assault_state(assault_mode=False, assault_number=0)
    assert ok
    vm.globals().mode, vm.globals().host, vm.globals().total = mode, host, total
    vm.execute(SCENE)
    return vm


class FiniteAssaultTests(unittest.TestCase):
    def test_wave_two_active_both_roles(self):
        for mode, total in [('safehouse', 3), ('skirmish', 9)]:
            for host in (True, False):
                with self.subTest(mode=mode, host=host):
                    scene(mode, host, total).execute('''
                        RT:mount(H); start(2); tick(); assert(C._wave_number==2 and A._state.active)
                        covered(2); tick(); covered(2)
                        kyohud.settings.enable_assault=false; tick(); released()
                    ''')

    def test_idle_anticipation_active_survived_and_final(self):
        for host in (True, False):
            for mode, total in [('safehouse', 3), ('skirmish', 9)]:
                with self.subTest(mode=mode, host=host):
                    scene(mode, host, total).execute('''
                        _na.bg_box._children.text_panel=nil
                        RT:mount(H); tick(); covered(0,20)
                        assert(A._title_run_base=='POLICE ASSAULT' and not A._state.active)
                        G._task_data.assault={active=true,phase='anticipation'}
                        H:sync_start_anticipation_music();tick(.51);covered(0,20)
                        assert(A._ticker_a:text()=='PREPARATION')
                        start(1); tick(); released() -- no active ticker yet
                        _na.bg_box._children.text_panel=_na.text_panel;tick();covered(1)
                        assert(A:_resolve_label_key()~='ky_hud_assault_preparation')
                        G._task_data.assault.phase='sustain'; tick(.51); covered(1)
                        assert((A._state.phase=='sustain')==host)
                        finish(1); tick(); covered(1); assert(A._title_run_base=='SURVÉCU')
                        tick(2);covered(1);assert(not A._state.active and A._title_run_base=='SURVÉCU')
                        start(total); tick(); covered(total);assert(A._title_run_base=='POLICE ASSAULT IN PROGRESS')
                        finish(total); tick(); covered(total);assert(A._title_run_base=='SURVÉCU')
                        RT:rebuild(H);tick(.51);covered(total);assert(A._title_run_base=='SURVÉCU')
                        RT:destroy(H); released()
                    ''')

    def test_dropin_reconciliation_and_dynamic_cap(self):
        for mode in ('skirmish', 'safehouse'):
            scene(mode, False, 7).execute('''
                if mode=='skirmish' then synced=4 else G._assault_number=4 end
                RT:mount(H); tick(); covered(4); assert(not A._state.active)
                start(5); tick(); covered(5)
                C._wave_number=0; RT:rebuild(H); tick(.51); covered(5)
                C._max_waves=6; tick(); released()
            ''')

    def test_fail_closed_and_retry(self):
        for fault in ('C._max_waves=math.huge', 'G._assault_number=2.5', 'G._assault_number=4',
                      'G._assault_number=0/0', 'G._assault_number=0', 'C._casing=true',
                      'C._point_of_no_return=true', 'B:set_visible(true)', 'WI._parent=WB',
                      'WB._parent=_init_fp', 'WT._parent=W', 'WB:child("left_top")._parent=W',
                      'managers.groupai._state=GroupAIState:new()', 'A._bai_advanced_active=true',
                      'A._wave_text:set_text("wrong")', 'A._wave_icon:set_image("unknown")',
                      'A._wave_bg:set_alpha(0)', 'function WT:parent() error("lost") end',
                      'C._wave_counter=2', 'function managers.job:current_level_wave_count() error("lost") end'):
            with self.subTest(fault=fault):
                scene().execute('RT:mount(H); start(2); tick(); covered(2); '+fault+'; tick(); released()')
        scene().execute('''
            RT:mount(H); start(2); tick(); covered(2)
            C._casing=true;tick();released();C._casing=false;tick();covered(2)
            local set=WT.set_visible; function WT:set_visible(v) if v then error('retry') end;set(self,v) end
            C._point_of_no_return=true; tick(); assert(#NV._entries>0 and not visible())
            WT.set_visible=set;tick();released()
            C._point_of_no_return=false; tick();covered(2)
            WT:set_visible(true);tick();released();tick();released()
        ''')

    def test_no_unqualified_wave_replacement(self):
        for bad in ('mode="other";managers.job:current_level_data().group_ai_state=mode',
                    'function managers.localization:to_upper_text(k) return k end',
                    'function managers.localization:to_upper_text() return string.rep("X",100) end',
                    'function C:should_display_waves() error("unknown") end'):
            scene().execute(bad+'; RT:mount(H); start(2); tick();released()')


class CaptainTests(unittest.TestCase):
    def test_entry_buff_exit_and_independent_hunt(self):
        for host in (True, False):
            scene('besiege', host, None).execute('''
                RT:mount(H);start(2);tick(.6);assert(visible())
                vip(true,false);tick(.6);assert(visible() and A._title_run_base=='ÉLIMINEZ LE VIP')
                assert(A._glyph_prim==nil, 'R7 V3 removes the owned status glyph')
                assert(A._bg_rect:color().g==.5 and not B:visible())
                H:set_buff_enabled('vip',true);tick();check_vip_cover()
                assert(A._hostages_prim:text()=='4' and A._converted_prim:text()=='2')
                tick(.51);check_vip_cover()
                vip(false,false);tick();assert(visible() and A._title_run_base=='POLICE ASSAULT IN PROGRESS')
                assert(A._root_panel:y()==36 and not A._state.endless and #NV._entries==14)
                assert(not B:visible() and shield:visible() and V:child('bg'):visible())
                G._hunt_mode=true;tick(.51);assert(visible() and A._state.endless)
                assert(A._title_run_base~='ÉLIMINEZ LE VIP')
                G._hunt_mode=false;tick(.51);assert(not A._state.endless)
            ''')

    def test_unknown_buff_and_conflicts(self):
        for bad in ('V._parent=_na.assault_panel', 'shield._parent=B', 'shield:set_image("other")',
                    'G._hunt_mode=false', 'C._casing=true', 'C._point_of_no_return=true',
                    '_init_fp:panel({name="captain_panel"})', 'B:set_y(100)',
                    'A._bai_advanced_active=true', 'A._ticker_b:set_text("wrong")'):
            with self.subTest(fault=bad):
                scene('besiege', True, None).execute('''
                    RT:mount(H);start(1);vip(true,true);tick();assert(visible())
                '''+bad+'''; tick();assert(not visible() and #NV._entries==0 and B:visible() and shield:visible())''')

    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'local SuperBLT and PD2 references')
    def test_stock_dispatch_and_load_order(self):
        stock = stock_dispatch(Path(os.environ['BLT28']), Path(os.environ['KYOHUD_PD2_LUA']))
        scene('skirmish', False, 9, before_load=stock).execute(STOCK_SURFACE+'''
            RT:mount(H); H:load({HUDManager={waypoints={},in_assault=true,assault_number=3,assault_mode='normal'}})
            assert(C.offset and C._wave_number==3 and music=='assault')
            G._assault_mode=true;G._assault_number=3;synced=3;tick();covered(3)
            assert(C:get_completed_waves_string()==A._wave_text:text())
            H:sync_end_assault(0);tick();assert(not C.offset and music=='control');covered(3)
            H:sync_assault_number(3);tick();assert(not A._state.active)
        ''')
        scene('besiege',False,None,before_load=stock).execute(STOCK_SURFACE+'''
            RT:mount(H); tick(); H:load({HUDManager={waypoints={},in_assault=true,assault_number=2,assault_mode='phalanx'}})
            assert(C.ids[1]=='hud_assault_vip' and not G._hunt_mode)
            G._hunt_mode=true; G._assault_mode=true; H:set_buff_enabled('vip',true);tick()
            assert(V:child('bg').playing and B:visible() and visible() and A._title_run_base=='ÉLIMINEZ LE VIP')
            assert(A._glyph_prim==nil,'R7 V3 removes the owned status glyph')
        ''')


    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'local SuperBLT and PD2 references')
    def test_synced_shield_value_is_not_a_timer(self):
        stock = stock_dispatch(Path(os.environ['BLT28']), Path(os.environ['KYOHUD_PD2_LUA']))
        for host in (False, True):
            scene('besiege',host,None,before_load=stock).execute(STOCK_SURFACE+"""
                G._teams={law1={}}; RT:mount(H); start(2);tick()
                if host then G:set_assault_endless(true) else UnitNetworkHandler:sync_assault_endless(true) end
                tick();assert(visible() and A._title_run_base=='ÉLIMINEZ LE VIP')
                local function damage(n)
                    if host then G:set_phalanx_damage_reduction_buff(n)
                    else UnitNetworkHandler:sync_damage_reduction_buff(n) end
                    tick();assert(visible())
                end
                damage(.1);assert(B:visible() and A._vip_line:text():find('10%',1,true))
                local writes,measures=0,0
                local write=A._vip_line.set_text
                function A._vip_line:set_text(value) writes=writes+1;return write(self,value) end
                local rect=A._hostages_prim.text_rect
                function A._hostages_prim:text_rect() measures=measures+1;return rect(self) end
                damage(.1);assert(writes==0,'same protection rewrote the fixed line')
                measures=0;damage(.35);assert(A._vip_line:text():find('35%',1,true))
                assert(writes==1 and measures==1,'update only the fixed value; still fully certify counters')
                tick(10);assert(A._vip_line:text():find('35%',1,true))
                damage(-1);assert(not B:visible() and A._title_run_base=='ÉLIMINEZ LE VIP')
                G:set_assault_endless(false);tick();assert(visible() and not A._vip)
                assert(sent==(host and 6 or 0))
            """)

    def test_wave_colors_localization_and_mode_changes(self):
        scene('skirmish',False,9).execute("""
            C._assault_color=Color(1,.8,.42,.9);RT:mount(H);start(2);tick(.6);covered(2)
            assert(A._bg_rect:color().b==.9);finish(2);tick(.6);covered(2)
            assert(A._bg_rect:color().g==C._assault_survived_color.g)
            local old=managers.localization.to_upper_text
            function managers.localization:to_upper_text(key,m)
                if key=='hud_assault_waves' then return 'WAVE' end
                return old(self,key,m)
            end
            start(3);tick();released()
        """)
        scene('besiege',True,None).execute("""
            RT:mount(H);start(1);tick();vip(true,true);tick();assert(visible())
            B:set_shape(1420,0,200,70);tick();assert(not visible() and B:visible())
            B:set_shape(1420,0,200,38);tick();assert(visible())
            G._hunt_mode=false; H:sync_set_assault_mode('normal'); tick();assert(not visible())
            H:set_buff_enabled('vip',false);tick();assert(visible())
        """)


class WorkAndRecoveryTests(unittest.TestCase):
    def test_retained_cell_and_live_repair(self):
        scene().execute("""
            RT:mount(H);start(2);tick();tick();covered(2)
            local writes,crops,reads=0,0,0
            for _,p in ipairs({A._wave_icon,A._wave_bg,A._wave_text}) do
                for _,method in ipairs({'set_visible','set_shape','set_text','set_font_size','set_image','set_color'}) do
                    local orig=p[method]
                    if orig then p[method]=function(...) writes=writes+1;return orig(...) end end
                end
            end
            local old=A._wave_icon.set_texture_rect
            function A._wave_icon:set_texture_rect(...) crops=crops+1;return old(self,...) end
            local read=A._wave_text.text
            function A._wave_text:text() reads=reads+1;return read(self) end
            tick(.51);tick();finish(2);tick();start(2);tick();covered(2)
            assert(writes==0,'unchanged wave cell writes: '..writes)
            assert(crops==1 and reads>=4)
            A._wave_icon:set_image('foreign'); A._wave_text:set_text('bad'); A._wave_bg:set_alpha(0)
            tick();released();tick(.51);covered(2);assert(math.abs(A._wave_bg:alpha()-237/255)<1e-6)
            start(3);tick();covered(3);assert(writes>0)
            local p=A._wave_text; p:set_text('bad');p.set_text=function() end
            tick(.51);released()
        """)

    def test_vip_transition_does_not_build_two_title_runs(self):
        scene('besiege',True,None).execute("""
            RT:mount(H);start(2);tick();tick();local writes=0
            local orig=A._title_a.set_text
            function A._title_a:set_text(value) writes=writes+1;return orig(self,value) end
            vip(true,true);tick();assert(visible() and A._title_run_base=='ÉLIMINEZ LE VIP')
            assert(writes<=2,'duplicate title publications: '..writes)
            local t=A._title_a;vip(false,false);tick();assert(visible() and t==A._title_a)
            assert(writes<=4)
        """)

    def test_rebuild_while_conflict_and_lease_failure(self):
        scene().execute("""
            RT:mount(H);start(1);tick();covered(1)
            WB:rect({name='left_top'});WI:set_visible(true);tick();released();tick();released()
        """)
        scene().execute("""
            local set=WT.set_visible
            function WT:set_visible(v) set(self,v);if not v then error('partial') end end
            RT:mount(H);start(2);tick();released();assert(not NV._whitelist[WT])
            WT.set_visible=set;tick(.51);covered(2)
            RT:destroy(H);released();assert(not NV._whitelist[WI] and not NV._whitelist[WT])
        """)

    def test_wave_style_reuses_readers_not_results(self):
        scene().execute("""
            RT:mount(H);start(2);tick();covered(2)
            local protected,active,readers,count=pcall,nil,{},0
            local function pack(...) return {n=select('#',...),...} end
            pcall=function(f,...)
                local prev=active;active=f;local result=pack(protected(f,...));active=prev
                return unpack(result,1,result.n)
            end
            local icon=A._wave_icon;local layer=icon.layer
            function icon:layer()
                readers[active]=true;count=count+1;return layer(self)
            end
            for i=1,3 do A:_sync_icon_states() end
            pcall=protected;icon.layer=layer
            local n=0;for _ in pairs(readers) do n=n+1 end
            assert(count==3 and n==1,'style reader identities: '..n..' for '..count..' reads')
            function icon:layer() error('drift') end
            tick(.51);released();icon.layer=layer;tick(.51);covered(2)
        """)
