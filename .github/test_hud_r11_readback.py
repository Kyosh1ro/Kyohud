"""Budgets for fresh Diesel readbacks; never reuse an earlier proof."""
import unittest

from test_hud_perk_native_writes import fixture
import test_hud_crew_perkdeck as crew


CHECK = r'''
function check_live(p, verify)
    assert(p and verify(), 'invalid baseline')
    local shapes, scalar = 0, 0
    local x,y,w,h = p:x(),p:y(),p:w(),p:h()
    local old = p.x
    p.x = function(...) scalar=scalar+1; return old(...) end
    p.shape = function(self)
        assert(self == p)
        shapes=shapes+1
        return x,y,w,h
    end
    assert(verify())
    assert(shapes==1 and scalar==0, 'shape='..shapes..' scalar x='..scalar)
    x=x+3; assert(not verify(), 'stale proof'); x=x-3
    assert(verify(), 'recovery')
    p.shape=function() return x,y,w end; assert(not verify())
    p.shape=function() return x,y,w,0/0 end; assert(not verify())
    p.shape=function() error('refused') end; assert(not verify())
    p.shape=nil; scalar=0
    assert(verify() and scalar==1, 'scalar fallback')
    p.x=old
end
'''


class ReadbackTests(unittest.TestCase):
    def test_player_and_perk(self):
        fixture().execute(CHECK + r'''
        check_live(_P._root, function() return _P:verify() end)
        check_live(_P._downs_text, function() return _P:verify() end)
        check_live(_P._root, function() return _P:verify_perk('vitals') end)
        ''')

    def test_crew(self):
        crew._runtime().execute(CHECK + r'''
        R:update(managers.hud,1.3,.05); R:update(managers.hud,1.4,.05)
        check_live(C._root, function() return C:_verify_render() end)
        ''')

    def test_reserve_chain(self):
        import test_hud_player_reserve_replacement as reserve
        lua, ok = reserve._lua(setup=reserve.SETUP)
        self.assertTrue(ok)
        lua.execute(CHECK + reserve.RESERVE_PRELIM + r'''
        local chain, sent, rip, bg = mount_reserve()
        RT:update(mgr, 1, .1)
        assert(reserve_is_exact(rip, bg))
        local x,y,w,h = rip:x(),rip:y(),rip:w(),rip:h()
        local calls=0
        rip.shape=function() calls=calls+1; return x,y,w,h end
        assert(RT:_reserve_native_chain(mgr) and calls==1, 'reserve reads '..calls)
        rip.shape=function() return x,y,w end
        RT:update(mgr, 1.008, .008)
        assert(near(rip:alpha(), .63) and near(bg:alpha(), .81))
        rip.shape=nil
        RT:update(mgr, 1.1, .092)
        assert(reserve_is_exact(rip, bg))
        ''')

    def test_alerts(self):
        import test_hud_alerts as alerts
        lua, ok = alerts._lua_with_assault_and_alerts_slice()
        self.assertTrue(ok)
        lua.execute(CHECK + r'''
        kyohud.settings.enable_alerts=true
        local R,A=kyohud.hud.runtime,kyohud.hud.alerts
        local state=managers.groupai:state()
        R:mount(managers.hud)
        state._point_of_no_return_timer=65.9
        state._point_of_no_return_id=101
        state._point_of_no_return_tweak_id='noreturn'
        state._is_inside_point_of_no_return=false
        managers.hud:show_point_of_no_return_timer('noreturn')
        managers.hud:feed_point_of_no_return_timer(65.9,false)
        R:update(managers.hud,1,.05)
        check_live(A._root_panel, function() return A:_verify_render() end)
        ''')

    def test_mission(self):
        import test_hud_mission as mission
        lua, ok = mission._lua(context='lib/managers/hudmanagerpd2')
        self.assertTrue(ok)
        lua.execute(CHECK + r'''
        kyohud.settings.enable_hud_foundation=true
        kyohud.settings.enable_mission=true
        local mgr,M=managers.hud,kyohud.hud.mission
        mgr:_create_heist_timer({})
        kyohud.hud.runtime:mount(mgr)
        mgr:feed_heist_time(45)
        for _,e in ipairs(Hooks._all) do
            if e.method=='feed_heist_time' then e.fn(mgr,45) end
        end
        check_live(M._root_panel, function() return M:_verify_render() end)
        ''')

    def test_reserve_probe_distinguishes_checks(self):
        import test_hud_player_reserve_replacement as reserve
        lua, ok = reserve._lua(setup=reserve.SETUP)
        self.assertTrue(ok)
        lua.execute(reserve.RESERVE_PRELIM + r'''
        local chain, sent, rip, bg = mount_reserve()
        RT:update(mgr, 1, .1)
        assert(reserve_is_exact(rip,bg))
        local open = io.open
        ModPath='probe/'
        io.open=function(path)
            if path=='probe/KYO_RESIDUAL_PERF' then
                return {read=function() end,close=function() end}
            end
        end
        RT:_residual_load()
        io.open=open
        local probe=assert(RT._residual_probe)
        probe.active=true
        P._update_ran_now=false
        RT:_sync_reserve_replacement(mgr)
        assert(reserve_is_exact(rip,bg))
        local ph=probe.phases
        assert(ph.reserve_precheck and ph.reserve_precheck.count==1, 'precheck')
        assert(ph.reserve_final.count==1, 'final')
        probe.done=true
        RT:_sync_reserve_replacement(mgr)
        assert(ph.reserve_final.count==1 and ph.reserve_precheck.count==1)
        ''')

    def test_perk_color_reads_use_stable_reader(self):
        fixture().execute(r'''
        local old, seen, calls = pcall, {}, 0
        local color=_chain.rimbg:color()
        pcall=function(fn, ...)
            if select(1,...)==color then seen[fn]=true; calls=calls+1 end
            return old(fn,...)
        end
        _mgr:set_info_meter(_PP,{current=.6,total=.8,max=1})
        _KY_step_animations(.1)
        pcall=old
        local n=0
        for _ in pairs(seen) do n=n+1 end
        assert(calls>1 and n==1, 'color reads '..calls..' readers '..n)
        ''')
