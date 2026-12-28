"""Local player and loadout geometry return detached results, not cascades of tables."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime


class LocalLayout(unittest.TestCase):
    def test_only_the_requested_descriptor_is_allocated(self):
        player, loadout = _local_runtime().execute('''
            local L = kyohud.hud.layout
            local function run(fn, n)
                local last
                for i = 1, n do
                    local box = assert(fn(1920, 1080, 1, true))
                    assert(box ~= last and box.w == 380)
                    last = box
                end
            end
            local function measure(fn)
                run(fn, 32)
                collectgarbage('stop')
                local start = collectgarbage('count')
                run(fn, 128)
                local bytes = (collectgarbage('count') - start) * 1024 / 128
                collectgarbage('restart')
                return bytes
            end
            local on = jit.status()
            jit.off(); jit.flush()
            local a, b = measure(L.local_player), measure(L.local_loadout)
            if on then jit.on() end
            return a, b
        ''')
        self.assertLess(player, 400)
        self.assertLess(loadout, 600)

    def test_scale_and_canvas_changes_never_reuse_a_callers_mutations(self):
        _local_runtime().execute('''
            local L = kyohud.hud.layout
            for _, case in ipairs({{1920,1080,1}, {1600,900,'1.05'}, {1280,720,.5},
                    {1440,1080,0/0}, {2048,1024,2}, {1920,1080,1}}) do
                local w, h, scale = unpack(case)
                local base = L.resolve(w, h, scale)
                local e = base.uniform_scale * base.scale
                local p = assert(L.local_player(w, h, scale))
                assert(p.x == w - 40*e - 380*e and p.y == h - 241*e and p.e == e)
                assert(p.w == 380*e and p.h == 241*e and p.downs_column == 44*e)
                for _, joined in ipairs({true, false, true}) do
                    local row = assert(L.local_loadout(w, h, scale, joined))
                    assert(row.joined == joined and row.e == e and row.w == p.w)
                    assert(row.x == p.x - (joined and p.downs_column or 0))
                    assert(row.y == p.y + (joined and 106 or 84)*e and row.h == (joined and 80 or 102)*e)
                    row.x, row.e = -1, 0
                end
                p.x, p.e = -1, 0
                assert(L.local_player(w, h, scale).e == e)
            end
            for _, bad in ipairs({0/0, math.huge, 0, -1, '1920', 200}) do
                assert(not L.local_player(bad, 1080, 1) and not L.local_loadout(1920, bad, 1))
            end
        ''')
