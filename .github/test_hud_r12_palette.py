"""Final surfaces, visible gaps and charge stock, with and without the HUD skin."""
import unittest
from test_hud_shared_skin import textured, roster


NIGHT = """
function night(node)
    local o=node
    while o and o~=panel_double do
        assert(o:visible() and o:alpha()>0 and o:w()>0 and o:h()>0,node:name()..' not visible')
        o=o:parent()
    end
    assert(o==panel_double)
    local c=node:color()
    assert(math.abs(c.r-18/255)<.001 and math.abs(c.g-26/255)<.001 and math.abs(c.b-34/255)<.001, node:name()..' tint')
    assert(math.abs(node:alpha()-.91)<.001,node:name()..' alpha')
end
"""


class Midnight(unittest.TestCase):
    def test_retained_surfaces_and_absence_of_static_line(self):
        for fault in (False, True):
            with self.subTest(fault=fault):
                textured(fault, True).execute(NIGHT + """
                    local body=RT._local_bg_body
                    local function check()
                        assert(RT:_verify_local_backdrop() and E:verify() and P:verify())
                        night(body);night(RT._local_bg_cut);night(RT._local_bg_gear)
                        if RT._local_footer_l then
                            night(RT._local_footer_l);night(RT._local_footer_r)
                            night(RT._local_upper_l);night(RT._local_upper_r)
                        end
                        for _,i in ipairs({1,3,4}) do
                            local r=E._rows[i]
                            assert(not r._root:child('cell_accent') and r._value:visible())
                        end
                    end
                    check();body:set_color(Color(0,0,0));assert(not RT:_verify_local_backdrop())
                    RT:update(managers.hud,2,.1);check();assert(RT._local_bg_body==body)
                """)

    def test_painted_gap_is_measured_to_the_closest_slanted_point(self):
        for fault in (False, True):
            with self.subTest(fault=fault):
                textured(fault, True).execute("""
                    local g=P._gauge
                    local u=g._unit
                    local function gap()
                        assert(g:verify())
                        local cross,shield=g._cross[1],g._shield[1]
                        local hp,ap=g._health_value_bg,g._armor_value_bg
                        local shear=g._skin and .3057306814586604*10.5*u or 0
                        local lo,hi=g.health_fill:x()-shear,g.health_fill:x()+g.health_fill:w()+shear
                        assert(lo-(hp:x()+hp:w())>=7.99*u,'left gap')
                        assert(shield:x()-hi>=7.99*u,'right gap')
                        assert(hp:x()-(cross:x()+cross:w())>=3.99*u and ap:x()-(shield:x()+shield:w())>=3.99*u)
                        return (hi+lo)/2,g.health_fill:w()
                    end
                    local ar={current=5,total=5,valid=true,ratio=1,provenance='local'}
                    for _,max in ipairs({181,9999,100000}) do
                        local x,w
                        for _,n in ipairs({0,1,9,10,99,100,181}) do
                            for _,mode in ipairs({'real','percentage'}) do
                                local hp={current=n/10,total=max/10,ratio=n/max,valid=true,provenance='local'}
                                g:render(hp,ar,mode,10)
                                local m,width=gap()
                                if x then assert(math.abs(m-x)<.01 and math.abs(width-w)<.01,'moving rail') end
                                x,w=m,width
                            end
                        end
                    end
                """)

    def test_mixed_crew_equipment_clearance_and_final_paint(self):
        roster().execute(NIGHT + """
            for i,s in ipairs({.95,1.05,1}) do
                kyohud.settings.hud_scale=s
                RT:refresh_settings(managers.hud); RT:update(managers.hud,2+i,.1)
                assert(C:_verify_render())
                for _,card in ipairs(C._cards) do night(card._backdrop) end
                local card=C._cards[2]
                local e=card._backdrop:h()/82
                local right=card._hp_bg:x()+card._hp_bg:w()
                assert(card._deployable_icon:x()-right>=7.99*e,'equipment column')
                assert(math.abs(card._ar_bg:x()+card._ar_bg:w()-right)<.01)
            end
        """)
