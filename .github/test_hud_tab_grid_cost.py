"""TAB sizing cache is per context, not a substitute for live text checks."""
import unittest

from test_hud_team_tab import SIZES, edge
import test_hud_team_tab_armor as armor


class GridCostTests(unittest.TestCase):
    def test_reopen_checks_scale_and_translated_headers(self):
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        vm.execute("""
            local p=getmetatable(panel_double).__index
            local rect=p.text_rect
            function p:text_rect(...)
                local x,y,w,h=rect(self,...)
                if self:name()=='measure' then
                    if self:text()=='8888' then tab.grid=tab.grid+1 end
                    if tab.scale then w=w*tab.scale end
                elseif self:name()=='column_kills' then tab.live=tab.live+1 end
                return x,y,w,h
            end
        """)
        for change, expected in [('', 1), ('', 0), ("tab_strings.ky_tab_kills='KILLS!'", 1),
                                 ('tab.scale=1.01', 1), ('', 0)]:
            vm.execute('tab.grid,tab.live=0,0;' + change)
            edge(vm, 'press')
            self.assertTrue(vm.eval('observe().visible'))
            self.assertEqual(vm.eval('tab.grid'), expected, change)
            self.assertGreater(vm.eval('tab.live'), 0)
            edge(vm, 'release')

    def test_nominal_headers_and_grid_probe(self):
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        vm.execute("""
            local rt, original = kyohud.hud.runtime, io.open
            function io.open(path)
                if path == ModPath..'KYO_RESIDUAL_PERF' then return {close=function() end} end
            end
            rt:_residual_load();io.open=original;tab.frame(.1);tab.frame(6)
            assert(rt._residual_probe.active)
            local p=getmetatable(panel_double).__index
            local set=p.set_font_size
            tab.redundant=0
            function p:set_font_size(size)
                if self:name()=='column_kills' and self:font_size()==size then
                    tab.redundant=tab.redundant+1
                end
                return set(self,size)
            end
        """)
        for _ in range(2):
            edge(vm, 'press')
            self.assertTrue(vm.eval('observe().visible'))
            edge(vm, 'release')
        vm.execute("""
            local phases=kyohud.hud.runtime._residual_probe.phases
            assert(phases.team_tab_grid_hit.count==1 and phases.team_tab_grid_build.count==1)
        """)
        self.assertEqual(vm.eval('tab.redundant'), 0)
