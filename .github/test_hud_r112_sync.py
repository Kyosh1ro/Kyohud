"""R11.2: isolate recurring work without retaining a render proof."""
import unittest

import test_hud_player_reserve_replacement as reserve
from test_hud_perk_native_writes import fixture


class SyncTests(unittest.TestCase):
    def test_idle_reserve_and_capacity_return(self):
        lua, ok = reserve._lua(setup=reserve.SETUP)
        self.assertTrue(ok)
        lua.execute(reserve.RESERVE_PRELIM + r"""
        local chain, sent, rip, bg = mount_reserve()
        cd._stored_health_amount, cd._max_stored_health_amount = 0, 0
        rip:set_visible(false); bg:set_visible(false)
        RT:update(mgr, 1, .1)
        assert(P:verify() and reserve_count()==0)
        local verify, checks = P.verify, 0
        P.verify = function(...) checks=checks+1; return verify(...) end
        P._update_ran_now = false
        RT:_sync_reserve_replacement(mgr)
        assert(checks==0 and not RT._reserve_binding, 'idle checks '..checks)
        assert(near(rip:alpha(),.63) and near(bg:alpha(),.81))
        cd._max_stored_health_amount=40
        RT:_sync_reserve_replacement(mgr)
        assert(reserve_is_exact(rip,bg) and checks>0)
        local held=assert(RT._reserve_binding)
        assert(held.leased and held.lease_gen)
        cd._max_stored_health_amount=0
        RT:_sync_reserve_replacement(mgr)
        assert(reserve_count()==0 and near(rip:alpha(),.63) and near(bg:alpha(),.81))
        assert(not held.leased and not held.release_pending and not held.lease_gen)
        """)

    def test_one_live_exposure_walk_per_owned_verification(self):
        fixture().execute(r"""
        local root, parent = _P._root, _P._parent_panel
        local visible, calls = root.visible, 0
        local function check() return _RT:_perk_owned_verified('maniac') end
        assert(check())
        root.visible=function(...) calls=calls+1; return visible(...) end
        assert(check()); assert(calls==1, 'root reads '..calls)
        local alpha, pa = root.alpha, parent.alpha
        for _,value in ipairs({1e-200,1e200}) do
            root.alpha=function() return value end
            parent.alpha=root.alpha
            assert(not check(), 'bad cumulative alpha')
        end
        root.alpha, parent.alpha = alpha, pa
        assert(check())
        local original=_P.verify_perk
        _P.verify_perk=function() return true end
        parent.alpha=function() return 0 end
        assert(not check(), 'foreign verifier bypassed exposure')
        parent.alpha=pa; _P.verify_perk=original
        assert(check())
        root.visible=function() error('drift') end
        assert(not check()); root.visible=visible; assert(check())
        """)

    def test_native_reads_and_idle_dodge(self):
        fixture().execute(r"""
        local custom=_chain.radial:child('radial_custom')
        assert(custom and _chain.rimbg:alpha()==0)
        custom:set_visible(false)
        local color, reads=custom.color,0
        custom.color=function(...) reads=reads+1; return color(...) end
        _RT:_sync_local_dodge()
        assert(reads==0 and not _RT._dodge_binding,'inactive color reads '..reads)
        local alpha, checks = _chain.rimbg.alpha, 0
        _chain.rimbg.alpha=function(...) checks=checks+1; return alpha(...) end
        _RT:_sync_local_maniac()
        assert(checks>0 and _RT._h5_groups.local_p_maniac and _chain.rimbg:alpha()==0)
        _chain.rimbg:set_alpha(.37)
        _RT:_sync_local_maniac()
        assert(not _RT._h5_groups.local_p_maniac and math.abs(_chain.rimbg:alpha()-.37)<.00001)
        """)

    def test_crew_scratch_is_empty_and_never_escapes(self):
        import test_hud_crew_perkdeck as crew
        crew._runtime().execute(r"""
        local mgr=managers.hud
        local shield=deck_radial:bitmap({name='radial_shield'})
        shield:set_alpha(.82)
        R:update(mgr,1.3,.05); R:update(mgr,1.4,.05)
        assert(shield:alpha()==0 and R._h5_groups.crew_2, 'missing initial coverage')
        R:_sync_local_backdrop(1.405)
        local buf=assert(R._h5_crew_source_scratch)
        assert(not next(buf))
        R:_sync_local_backdrop(1.41)
        assert(R._h5_crew_source_scratch==buf and not next(buf))
        local acquire, captured=R._h5_acquire_group
        R._h5_acquire_group=function(self,key,targets,source,...)
            if key=='crew_2' then captured=source end
            return acquire(self,key,targets,source,...)
        end
        R:_sync_local_backdrop(1.42)
        assert(captured and captured~=buf and captured.entry_panel==deck_entry)
        R._h5_acquire_group=acquire
        mgr._teammate_panels[2]._peer_id=99
        R:_sync_local_backdrop(1.43)
        assert(math.abs(shield:alpha()-.82)<.001 and not R._h5_groups.crew_2)
        assert(captured.entry_panel==deck_entry and not next(buf))
        """)
