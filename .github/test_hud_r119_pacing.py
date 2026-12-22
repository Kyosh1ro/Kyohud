"""R11.9: quantized Diesel readback and fresh gauge certification."""
import unittest
from test_hud_native_damage_feedback import _SETUP, _local_runtime
from test_hud_perk_native_writes import fixture


class Pacing(unittest.TestCase):
    def test_rounding_is_not_drift_but_a_new_readback_is(self):
        vm = _local_runtime()
        vm.execute(_SETUP + r'''
        local writes, alphas=0, 0
        for _,p in ipairs({_FBROOT,unpack(_EDGES)}) do
            local old=p.set_shape
            local function q(n) return math.floor(n*65536+.5)/65536 end
            p.set_shape=function(self,x,y,w,h)
                writes=writes+1;return old(self,q(x),q(y),q(w),q(h))
            end
        end
        for _,p in ipairs(_EDGES) do
            local set=p.set_alpha
            p.set_alpha=function(...) alphas=alphas+1;return set(...) end
        end
        local e=_EDGES[1];e:set_shape(0,0,50,5);writes=0
        R:update(mgr,1.21,.01)
        assert(writes==5 and not _DMG:visible() and _FBROOT:visible())
        local rounded=e:w();writes=0;alphas=0
        for i=1,10 do
            _DMG:set_alpha(i*.06);R:update(mgr,1.21+i*.01,.01)
            assert(alphas==4*i and _FBROOT:visible() and not _DMG:visible())
            for _,p in ipairs(_EDGES) do assert(math.abs(p:alpha()-i*.06*.65)<.001) end
        end
        assert(writes==0,'rounded shape rewritten '..writes)
        -- Even a drift much smaller than the normal rendering tolerance
        -- must invalidate the stable readback and be repaired this frame.
        e:set_shape(e:x(),e:y(),rounded+.0001,e:h());writes=0
        R:update(mgr,1.32,.01);assert(e:w()==rounded and writes==5)
        e.shape=function() return 0,0,0/0,1 end
        R:update(mgr,1.33,.01);assert(_DMG:visible() and not _FBROOT:visible())
        ''')

    def test_gauge_rechecks_outline_after_failed_proof(self):
        fixture().execute(r'''
        local g=_P._gauge
        local p=g._absorb_armor_outline.top;local old=p.parent
        local reads=0
        p.parent=function(...)
            reads=reads+1
            if reads==2 then error('dead') end
            return old(...)
        end
        assert(g:verify_perk('maniac') and g:verify_perk('absorption') and reads==1)
        assert(not g:verify_perk('absorption') and reads==2)
        assert(g:verify_perk('absorption') and reads==3)
        ''')
