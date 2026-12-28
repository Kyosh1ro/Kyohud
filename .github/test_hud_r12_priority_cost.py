"""Priority inspection reuses storage, never the result of a previous read."""
import unittest

from test_hud_e_native_replacement import _radial_runtime


class PriorityReadTests(unittest.TestCase):
    def test_active_priority_recycles_storage_not_observations(self):
        lua = _radial_runtime()
        observed = lua.execute('''
            local h = kyohud.hud
            local w, crew = assert(h.weapons._root), assert(h.crew._root)
            local leaf = rad:bitmap({name='radial_rip'})
            leaf:set_shape(5, 5, 5, 5); leaf:set_visible(true)
            local reads, mode, alpha = 0, 'normal', leaf.alpha
            function leaf:alpha()
                reads = reads + 1
                if mode == 'error' then error('unreadable') end
                if mode == 'inner' then return 0 end
                if mode == 'outer' then
                    mode = 'inner'
                    R:_apply_native_priority(3)
                    assert(w:visible() and crew:visible())
                end
                return alpha(self)
            end
            local function run(n)
                for i=1,n do R:_apply_native_priority(2) end
            end
            local enabled = jit.status()
            jit.off(); jit.flush(); run(32)
            collectgarbage('stop')
            local start = collectgarbage('count')
            run(128)
            local bytes = (collectgarbage('count') - start) * 1024 / 128
            collectgarbage('restart')
            if enabled then jit.on() end
            assert(reads == 160 and w:visible() and crew:visible())
            leaf:set_shape(w:x()+1, w:y()+1, 5, 5)
            mode = 'outer'; R:_apply_native_priority(3)
            assert(reads == 162 and not w:visible() and crew:visible())
            mode = 'inner'; R:update(m, 3.2, .2)
            assert(w:visible() and crew:visible())
            mode = 'error'; R:_apply_native_priority(3.21)
            assert(not w:visible() and not crew:visible())
            mode = 'normal'; leaf:set_shape(5, 5, 5, 5); R:update(m, 3.4, .2)
            assert(w == h.weapons._root and crew == h.crew._root and w:visible() and crew:visible())
            assert(leaf:visible() and leaf:alpha() == 1 and leaf:parent() == rad)
            return bytes
        ''')
        self.assertLess(observed, 2400, 'bytes per active priority pass')
