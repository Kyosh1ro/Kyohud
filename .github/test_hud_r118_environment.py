"""R11.8: live HUD read/write budgets, repair and fresh TAB values."""
import unittest
from test_hud_crew_perkdeck import _runtime
from test_hud_crew_deck_collection import SETUP
from test_hud_native_damage_feedback import _SETUP, _local_runtime
from test_hud_perk_native_writes import fixture
import test_hud_crew_tab_cost as tab_cost


class Environment(unittest.TestCase):
    def test_damage_only_changes_alpha_and_repairs(self):
        vm = _local_runtime()
        vm.execute(_SETUP + r'''
        local writes=0
        for _,p in ipairs({_FBROOT,unpack(_EDGES)}) do
            local old=p.set_shape
            p.set_shape=function(...) writes=writes+1;return old(...) end
        end
        _DMG:set_alpha(.4);R:update(mgr,1.21,.01)
        assert(writes==0 and _FBROOT:visible() and not _DMG:visible())
        for _,p in ipairs(_EDGES) do assert(math.abs(p:alpha()-.4*.65)<.001) end
        local e=_EDGES[1];local w=e:w();e:set_shape(e:x(),e:y(),w+5,e:h());writes=0
        R:update(mgr,1.22,.01)
        assert(e:w()==w and writes==5 and not _DMG:visible())
        e:set_shape(e:x(),e:y(),w+5,e:h());e.set_shape=function() end;R:update(mgr,1.23,.01)
        assert(_DMG:visible() and not _FBROOT:visible())
        ''')

    def test_absorption_root_parent_once_and_foreign_guard(self):
        fixture().execute(r'''
        local g=_P._gauge;local p=g.root;local get=p.parent;local n=0
        p.parent=function(self) n=n+1;return get(self) end
        assert(_P:verify_perk('absorption') and n==1,'parent reads '..n)
        p.parent=function() return nil end
        assert(not _P:verify_perk('absorption'))
        g.verify_perk=function() return true end
        assert(not _P:verify_perk('absorption'))
        ''')

    def test_crew_fit_uses_measured_shape(self):
        _runtime().execute(SETUP + r'''
        local c=C._cards[2];local n,reads=0,0;local label
        for _,e in pairs(c._deck_exp) do if e.visible and e.kind=='text' then
            n=n+1;local p=e.prim;label=p;local w,h=p.w,p.h
            p.shape=function(self) return self:x(),self:y(),w(self),h(self) end
            p.w=function(self) reads=reads+1;return w(self) end
            p.h=function(self) reads=reads+1;return h(self) end
        end end
        assert(n>0 and c:verify_deck() and reads==0,'extra reads '..reads)
        label:set_shape(label:x(),label:y(),0,label:h());assert(not c:verify_deck())
        ''')

    def test_tab_refresh_reuses_storage_not_values(self):
        t=tab_cost.RewardWork();t.setUp()
        t.vm.execute('''local d=kyohud.team_tab_data;local old=assert(d.estimate)
            tab.frame(5.1);assert(projections==2 and d.estimate==old)
            managers.experience:mission_xp_award(1800);tab.frame(1.02)
            assert(projections==3 and d.estimate.mission==managers.experience:mission_xp())''')

    def test_late_reward_calls_and_changed_getter(self):
        t=tab_cost.RewardWork();t.setUp()
        t.vm.execute('''local xp=managers.experience
            local queries=0
            xp.get_xp_dissected=function(self)
                queries=queries+1
                self.get_xp_dissected=function() queries=queries+1;return 2345 end
                return 1234
            end
            hud:loot_value_updated();tab.frame(1.02)
            assert(pay==2 and queries==1 and kyohud.team_tab_data.estimate.gain==1234)
            tab.frame(1.02);assert(queries==2 and kyohud.team_tab_data.estimate.gain==2345)
        ''')
