"""Per-pass isolation and same-update attribution in the actual HUD runtime."""
import unittest

import test_hud_residual_probe as probe
from test_hud_local_h5_lifecycle import _local_runtime


class PriorityPass(unittest.TestCase):
    def test_priority_reuses_functions_but_not_lookups_between_calls(self):
        lua = _local_runtime()
        lua.execute(r'''
        local rt = kyohud.hud.runtime
        local root = kyohud.hud.crew._root
        local seen, distinct, hits = {}, 0, 0
        local function observe()
            local info = debug.getinfo(2, "nf")
            if info.name == "known_child" then
                hits = hits + 1
                if not seen[info.func] then seen[info.func]=true; distinct=distinct+1 end
            end
        end
        for i=1,5 do
            local before=hits
            debug.sethook(observe, "c")
            rt:_apply_native_priority(i)
            debug.sethook()
            assert(hits>before and root:visible())
        end
        assert(distinct==1, "child readers created: "..distinct)
        ''')

    def test_nested_priority_cannot_reuse_hidden_leaf_or_overwrite_outer_decision(self):
        lua = _local_runtime()
        lua.execute(r'''
        local rt, mgr = kyohud.hud.runtime, managers.hud
        local root = kyohud.hud.crew._root
        local p = panel_double:panel({name='priority_nested'})
        p:set_shape(0,0,200,80); p:set_visible(true)
        local leaf=p:text({name='prompt',text='X',font='f'})
        leaf:set_shape(root:x(),root:y(),120,60); leaf:set_visible(true)
        mgr._hud_interaction={_hud_panel=p,_child_name_text='prompt'}
        local visible, calls=leaf.visible,0
        leaf.visible=function(self)
            calls=calls+1
            if calls==1 then
                rt:_apply_native_priority(1,true)
                assert(root:visible(), 'inner pass must see hidden prompt')
                return true
            end
            return false
        end
        rt:_apply_native_priority(1)
        assert(calls==2 and not root:visible(), 'outer pass must yield')
        leaf.visible=visible; leaf:set_visible(false)
        rt:update(mgr,2,.1)
        assert(root:visible() and p:child('prompt')==leaf and not leaf:visible())
        ''')

    def test_peak_uses_only_the_slowest_update_not_phase_maxima(self):
        lua = _local_runtime()
        lua.execute(probe.INSTALL_CLOCK_AND_LOG_COUNTERS)
        probe._rearm_with_sentinel(lua)
        lua.execute(r'''
        local rt, mgr = kyohud.hud.runtime, managers.hud
        local now, player, crew = 0, .009, .001
        local heap_reads=0
        collectgarbage=function(op)
            assert(op=="count")
            heap_reads=heap_reads+1
            return 500-heap_reads*2
        end
        os.clock=function() clock_reads=clock_reads+1;return now end
        local p0, c0 = rt._coordinate_player, rt._coordinate_crew
        rt._coordinate_player=function(...) now=now+player;return p0(...) end
        rt._coordinate_crew=function(...) now=now+crew;return c0(...) end
        rt:update(mgr,10,.05); rt:update(mgr,15,.05)
        local p=rt._residual_probe
        assert(p.active and p.phases.runtime.count==1)
        -- An event outside the tick must not be charged to the next tick.
        rt:_residual_record("player",now-.050)
        player,crew=.001,.017
        rt:update(mgr,15.008,.008)
        assert(not kyohud.hud.crew._update_ran_now)
        player,crew=.002,.003
        rt:update(mgr,15.1,.092)
        rt:update(mgr,35.1,.05)
        local text=table.concat(log_texts)
        assert(p.done and text:find("peak_update_ms=18.000",1,true), "missing peak")
        assert(text:find("peak_player=1.000",1,true) and text:find("peak_crew=17.000",1,true))
        assert(text:find("peak_crew_full=false",1,true))
        assert(text:find("peak_harmony_priority=0.000",1,true))
        assert(text:find("peak_vm_delta_kib=-2.00",1,true))
        local n,reads=#log_texts,clock_reads
        local last_heap_reads=heap_reads
        rt:update(mgr,36,.05);assert(#log_texts==n and clock_reads==reads and heap_reads==last_heap_reads)
        ''')
