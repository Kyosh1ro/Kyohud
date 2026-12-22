"""Active H4, crew collision and mission recovery: live readback and reuse."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_mission_phase_probe import INSTALL_DISPATCH, MOUNT_CERTIFY, _lua


class RecoveryPass(unittest.TestCase):
    def test_stable_crew_scratch_and_fresh_presentation(self):
        _local_runtime().execute("""
            local c=kyohud.hud.crew
            local old=assert(c._expected_positions)
            c:_present_cards({},3)
            assert(c._expected_positions==old and not next(old))
        """)

    def test_live_objective_readers_are_reusable(self):
        from test_hud_objectives_visibility import _lua_native_ready
        vm, ok = _lua_native_ready()
        self.assertTrue(ok)
        vm.execute("""
            local o=kyohud.hud.objectives
            local raw,seen,again=pcall,{},false
            pcall=function(f,...)
                if again then assert(seen[f],'new objective reader') end
                seen[f]=true;return raw(f,...)
            end
            for i=1,2 do
                assert(o:snapshot(managers.objectives));assert(o:select_visible());again=true
            end
            pcall=raw
        """)

    def test_priority_keeps_live_read_without_duplicate_guard(self):
        _local_runtime().execute('''
            local leaf=_LOCAL_RADIAL:child('radial_rip')
            local live,visible=alive,leaf.visible
            local reads,checks=0,0
            leaf.visible=function(p) reads=reads+1;return visible(p) end
            R:_apply_native_priority(1)
            alive=function(p) if p==leaf then checks=checks+1 end;return live(p) end
            R:_apply_native_priority(2)
            assert(reads==2 and checks>0 and checks<=3,'live checks: '..checks)
            alive=function(p) if p==leaf then return false end;return live(p) end
            R:_apply_native_priority(3);assert(reads==2)
        ''')

    def test_crew_reuses_protected_readers_not_visibility(self):
        _local_runtime().execute('''
            local c=kyohud.hud.crew
            local p=panel_double:panel({name='obstacle'});kyohud._combat_root=p
            local raw,seen,again=pcall,{},false
            pcall=function(f,...)
                if again then assert(seen[f],'new protected reader') end
                seen[f]=true;return raw(f,...)
            end
            for i=1,2 do
                assert(not c:_combat_conflict());c:get_buff_exclusions(p);again=true
            end
            pcall=raw;assert(next(seen))
            p.visible=function() error('unreadable') end;assert(c:_combat_conflict())
        ''')

    def test_mission_title_refit_reads_live_text_without_new_closures(self):
        lua, ok = _lua()
        self.assertTrue(ok)
        lua.execute(INSTALL_DISPATCH + MOUNT_CERTIFY + '''
            local m=kyohud.hud.mission
            local raw,seen,again=pcall,{},false
            pcall=function(f,...)
                if again then assert(seen[f],'fresh title reader') end
                seen[f]=true;return raw(f,...)
            end
            for i=1,2 do
                m._title_fit=nil;m:_sync_title_prim();assert(m._title_fit);again=true
            end
            pcall=raw;assert(next(seen))
            m._title_prim.text_rect=function() error('layout lost') end
            m._title_fit=nil;m:_sync_title_prim();assert(not m._title_fit)
        ''')
