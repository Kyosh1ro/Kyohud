"""A new live value between player presentations is not a layout failure."""
import unittest

from test_hud_player import _lua
from test_hud_player_delayed_replacement import PRELIM
from test_hud_r12_radial_cost import LEECH, RESERVE, SETUP


WATCH = r'''
local g, root = P._gauge, P._root
local writes, checks, widths = 0, 0, 0
for _, d in ipairs(g._expected) do
    local p = assert(d.p)
    for _, key in ipairs({'set_shape', 'set_alpha', 'set_color', 'set_font_size',
                          'set_layer', 'set_visible', 'set_text'}) do
        local setter = p[key]
        if setter then
            p[key] = function(self, ...)
                writes = writes + 1
                if self == g._stored_health_fill and key == 'set_shape' then widths = widths + 1 end
                return setter(self, ...)
            end
        end
    end
end
local text = g.health_text.text
function g.health_text:text(...)
    checks = checks + 1
    return text(self, ...)
end
'''


class ShortFrameRefresh(unittest.TestCase):
    def run_scene(self, script):
        vm, loaded = _lua(setup=SETUP)
        self.assertTrue(loaded)
        return vm.execute(script)

    def test_only_the_new_reserve_width_is_written(self):
        result = self.run_scene(RESERVE + WATCH + r'''
            local fill, rail = g._stored_health_fill, g._stored_health_bg
            local binding = RT._reserve_binding
            assert(fill:w() == rail:w()/2 and fill:visible())
            for i, stock in ipairs({40, 0, 20}) do
                cd._stored_health_amount = stock
                RT:update(mgr, 1 + i*.01, .01)
                assert(not P._update_ran_now and checks >= 2)
                assert(reserve_is_exact(rip, bg) and RT._reserve_binding == binding)
                assert(fill:w() == rail:w()*stock/40 and rail:visible() and fill:visible())
                assert(P._root == root and P._gauge == g and root:visible() and P:verify())
                checks = 0
            end
            return writes, widths
        ''')
        self.assertEqual(result, (3, 3))

    def test_debt_only_repaints_its_intervals(self):
        writes = self.run_scene(PRELIM + r'''
            local chain = mount_positive()
            RT:update(mgr, 1, .1)
            assert(P:verify() and two_zero_leaves(chain))
        ''' + WATCH + r'''
            cd._remaining_delayed = 20
            RT:update(mgr, 1.01, .01)
            assert(not P._update_ran_now and checks >= 2)
            assert(two_zero_leaves(chain) and g._delayed_armor:visible())
            assert(math.abs(g._delayed_armor:w()/g.armor_fill:w() - .8) < .001)
            assert(P._root == root and P._gauge == g and root:visible() and P:verify())
            return writes
        ''')
        self.assertLess(writes, 32)

    def test_leech_refresh_preserves_the_native_notch_clock(self):
        writes = self.run_scene(LEECH + WATCH + r'''
            cd._health = 40
            sync_native(chain)
            RT:update(mgr, 1.01, .01)
            assert(not P._update_ran_now and checks >= 2)
            assert(leases_exact(notches) and alphas_are(notches, 0))
            for i, notch in ipairs(notches) do
                assert(g._copr_markers[i]:visible() == notch:visible())
            end
            assert(g.health_text:text() == '40%' and g == P._gauge)
            assert(root == P._root and root:visible() and P:verify())
            return writes
        ''')
        self.assertLess(writes, 32)

    def test_stale_stock_with_drift_or_interposed_verifier_still_repairs(self):
        for change in ('', 'P.verify = function() return true end', 'g.verify = function() return true end'):
            with self.subTest(change=change):
                self.run_scene(RESERVE + WATCH + change + r'''
                    local pv = P._builtin_verify
                    local part = g.armor_text
                    part:set_text('stale')
                    cd._stored_health_amount = 40
                    RT:update(mgr, 1.01, .01)
                    assert(not P._update_ran_now and g == P._gauge and part == g.armor_text)
                    assert(part:text() == '100%' and root:visible() and reserve_is_exact(rip, bg))
                    assert(g._stored_health_fill:w() == g._stored_health_bg:w() and pv(P))
                ''')

    def test_failed_write_restores_native_and_recovers_on_the_same_gauge(self):
        self.run_scene(RESERVE + WATCH + r'''
            local fill = g._stored_health_fill
            local set = fill.set_shape
            fill.set_shape = function() end
            cd._stored_health_amount = 40
            RT:update(mgr, 1.01, .01)
            assert(not P._update_ran_now and not root:visible() and not P:verify())
            assert(reserve_count() == 0 and rip:alpha() == .63 and bg:alpha() == .81)
            fill.set_shape = set
            RT:update(mgr, 1.08, .07)
            assert(P._root == root and root:visible() and P._gauge == g and g._stored_health_fill == fill)
            assert(fill:w() == g._stored_health_bg:w() and reserve_is_exact(rip, bg) and P:verify())
        ''')
