"""Measure projected straight-alpha coverage at the owned, common-world axis."""
import math
import unittest
from statistics import mean

from generate_hud_skin import make_skin
from test_hud_shared_skin import DDS, textured


SLOPE = math.tan(math.radians(17))


def samples(data, region, left, top, width, height, mid_x, mid_y):
    x, y, w, h = (region[i] for i in range(1, 5))
    assert min(x, y) >= 0 and x + w <= 64 and y + h <= 128
    centers, spans = [], []
    for j in range(1, h - 1):
        start = 131 + 4*((j+y)*64+x)
        ink = [a/255 for a in data[start:start+4*w:4]]
        assert 0 < sum(ink) < w
        centers.append(left + sum(a*(i+.5) for i,a in enumerate(ink))/sum(ink)*width/w
                       - mid_x + SLOPE * (top+(j+.5)*height/h-mid_y))
        spans.append(sum(ink)*width/w / math.hypot(1, SLOPE))
    return mean(map(abs, centers)), mean(spans)


class Cuts(unittest.TestCase):
    def test_same_line_in_screen_space_and_matching_perpendicular_coverage(self):
        data = DDS.read_bytes()
        self.assertEqual(data, make_skin())
        lua = textured(False, True)
        for w,h in ((1280,720),(1920,1080),(2560,1440),(3440,1440)):
            for scale in (.95,1,1.05):
                lua.globals().width, lua.globals().height, lua.globals().s = w,h,scale
                with self.subTest(w=w,h=h,scale=scale):
                    result = lua.execute("""
                        RT._parent_panel:set_shape(0,0,width,height)
                        kyohud.settings.hud_scale=s;RT:refresh_settings(managers.hud)
                        now=(now or 2)+.1;RT:update(managers.hud,now,.1)
                        local g=P._gauge
                        assert(P:verify() and g:verify_perk('vitals') and g.root:visible())
                        local function position(p)
                            local x,y=0,0
                            while p~=panel_double do
                                assert(p and p:visible() and p:alpha()>0)
                                x,y=x+p:x(),y+p:y();p=p:parent()
                            end
                            return x,y
                        end
                        local function cut(p)
                            local x,y=position(p)
                            assert(p._kind=='bitmap' and p:alpha()==1)
                            local c=p:color()
                            return {p._texture_rect,x,y,p:w(),p:h(),c.r,c.g,c.b}
                        end
                        local x,y=position(g.root)
                        local a,b=cut(g._armor_cut[1]),cut(g._marker_polys[2])
                        assert(a[3]+a[5]<b[3])
                        return a,b,x+g.health_fill:x()+g.health_fill:w()/2,y+g.root:h()/2
                    """)
                    a,b,x,y=result
                    dx1,th1=samples(data,*(a[i] for i in range(1,6)),x,y)
                    dx2,th2=samples(data,*(b[i] for i in range(1,6)),x,y)
                    self.assertLess(max(dx1,dx2),.5)
                    self.assertLess(abs(th1-th2),.5)
                    self.assertAlmostEqual(th2, 1.5*2.5228*min(w/1920,h/1080)*scale / math.hypot(1,SLOPE),delta=.04)
                    self.assertEqual([a[i] for i in (6,7,8)], [b[i] for i in (6,7,8)])

    def test_independent_thresholds_including_narrow_tips_and_fallback(self):
        for fault in (False,True):
            with self.subTest(fault=fault):
                textured(fault,True).execute("""
                    local g=P._gauge
                    local function metric(n) return {current=n,total=100,ratio=n/100,valid=true,provenance='local'} end
                    local function clean(o)
                        assert(o._kind~='polygon' or not o:visible(),'procedural rail')
                        for _,q in pairs(o:children()) do clean(q) end
                    end
                    clean(g.root)
                    local mid=g._armor_cut[1];local mx=mid:x()
                    local progress={0,.01,1,29,29.99,30,30.01,31,49,49.99,50,50.01,51,74,74.99,75,75.01,76,99,100}
                    for _,a in ipairs(progress) do for _,h in ipairs(progress) do
                        g:render(metric(h),metric(a),'percentage',10)
                        assert(g:verify() and g:verify_perk('vitals'))
                        assert(mid:x()==mx and mid:visible() and g._armor_cut[1]==mid)
                        assert(math.abs(g.armor_fill:w()-a*g._armor_bg:w()/100)<.01)
                        local sum=0
                        for i,v in ipairs(g.health_segments) do
                            sum=sum+v.fill:w()
                            if v.fill_poly then
                                local l,r=unpack(g._caps[v.fill_poly])
                                local total=(l:visible() and l:w()/2 or 0)+(r:visible() and r:w()/2 or 0)
                                    +(v.fill_poly:visible() and v.fill_poly:w() or 0)
                                assert(math.abs(total-v.fill:w())<.01 and (v.fill:w()<1e-8 or total>0))
                            else assert(v.fill:w()<1e-8 or v.fill:visible()) end
                        end
                        assert(math.abs(sum-(g.health_fill:w()-9*g._unit)*h/100)<.01)
                    end end
                    clean(g.root)
                    mid:set_alpha(0);assert(not g:verify_perk('vitals'));RT:update(managers.hud,30,.1)
                    assert(P:verify() and mid:alpha()==1 and P._gauge._armor_cut[1]==mid)
                """)
