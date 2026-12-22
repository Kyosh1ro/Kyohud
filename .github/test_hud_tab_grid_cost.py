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

    def test_nominal_headers_reopen_without_sizing_grid_twice(self):
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        vm = fixture.scene(SIZES[0])
        vm.execute("""
            local p=getmetatable(panel_double).__index
            local set,measure=p.set_font_size,p.text_rect
            tab.builds=0
            function p:text_rect(...)
                if self:name()=='measure' and self:text()=='8888' then
                    tab.builds=tab.builds+1
                end
                return measure(self,...)
            end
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
            self.assertEqual(vm.eval('tab.builds'), 1)
            edge(vm, 'release')
        self.assertEqual(vm.eval('tab.redundant'), 0)
