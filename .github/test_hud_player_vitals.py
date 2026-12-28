"""Local split footer, with real player layout and gauge certification."""
import unittest

from test_hud_revised_e_composition import mounted
from test_hud_local_stoic import combat


class PlayerVitalsTests(unittest.TestCase):
    def test_no_skin_uses_straight_verified_rails_without_any_mesh(self):
        mounted().execute(r'''
            local mt=getmetatable(P._gauge.root).__index
            local polygon=mt.polygon
            local attempted=false
            function mt:polygon(cfg)
                if cfg.name and cfg.name:match('_segment_fill_poly2$') then attempted=true; error('unsupported') end
                return polygon(self,cfg)
            end
            kyohud.settings.enable_player=false;RT:refresh_settings(managers.hud)
            kyohud.settings.enable_player=true;RT:refresh_settings(managers.hud)
            RT:update(managers.hud,2,.1)
            assert(not attempted and P:verify() and P:verify_perk('vitals'))
            local g=P._gauge
            assert(g._armor_bg:visible() and g.health_segments[1].fill:visible())
            assert(not g._armor_track_poly and not g.health_segments[2].background_poly)
        ''')

    def test_footer_bounds_and_repair(self):
        for w, h in ((1280, 720), (1920, 1080), (3440, 1440)):
            for scale in (.95, 1, 1.05):
                with self.subTest(w=w, h=h, scale=scale):
                    lua = mounted()
                    lua.globals().w, lua.globals().h, lua.globals().s = w, h, scale
                    lua.execute(r'''
                        RT._parent_panel:set_shape(0,0,w,h)
                        kyohud.settings.hud_scale=s
                        RT:refresh_settings(managers.hud)
                        RT:update(managers.hud,2,.1)
                        local e=math.min(w/1920,h/1080)*s
                        local function eq(a,b) assert(math.abs(a-b)<.05,a..' expected '..b) end
                        local g=P._gauge
                        local a,b=g._armor_bg,g.health_fill
                        assert(P:verify() and RT:_verify_local_backdrop())
                        eq(g.root:w(),426*e); eq(g.root:h(),54*e)
                        eq(P._root:x()+g.root:x(),W._root:x())
                        eq(P._root:y()+g.root:y()+g.root:h(),h)
                        eq(RT._local_bg_body:h(),54*e)
                        -- Both rails reserve the four-digit capacity / 100% in this font.
                        local digits=math.ceil(4*.45*27.6*e)+2*e
                        local side=digits+(33+2*(8+15*math.tan(math.rad(17))))*e
                        eq(a:x(),side);eq(a:w(),426*e-2*side);eq(b:w(),a:w());eq(b:x(),a:x())
                        eq(a:h(),7.5*e); eq(b:h(),19.5*e); eq(b:y()-a:y()-a:h(),3*e)
                        eq(a:y(),g.root:h()-b:y()-b:h())
                        for _,v in ipairs({g.health_text,g.armor_text}) do
                            eq(v:font_size(),27.6*e);eq(v:y()+v:h()/2,g.root:h()/2)
                            local _,_,tw,th=v:text_rect();assert(tw<=v:w() and th<=v:h())
                        end
                        local cut=g._armor_cut[1]
                        eq(cut:x()+cut:w()/2,a:x()+a:w()/2)
                        cut:set_visible(false)
                        assert(not P:verify() and not P:verify_perk('vitals'))
                        RT:update(managers.hud,3,.1)
                        assert(cut==g._armor_cut[1] and cut:visible() and P:verify())
                        for _,key in ipairs({'enable_weapons','enable_equipment'}) do
                            kyohud.settings[key]=false
                            RT:refresh_settings(managers.hud)
                            assert(P:verify() and P._downs_text:x()+P._downs_text:w()<P._gauge.root:x())
                            eq(P._gauge.root:w(),300*e); eq(P._gauge._armor_bg:h(),7.5*e)
                            eq(P._gauge.health_fill:h(),19.5*e);eq(P._gauge.armor_text:font_size(),27.6*e)
                            kyohud.settings[key]=true
                            RT:refresh_settings(managers.hud)
                            eq(P._gauge.root:w(),426*e)
                        end
                    ''')

    def test_segment_edges_and_unknown(self):
        mounted().execute(r'''
            local g=P._gauge
            local e=P._layout_cache.e
            local function near(x,y) assert(math.abs(x-y)<.001,x..' expected '..y) end
            for _,r in ipairs({0,.2999,.30,.3001,.4999,.50,.5001,.7499,.75,.7501,1}) do
                local v={valid=true,provenance='local',current=r*100,total=100,ratio=r}
                g:render(v,v,'percentage',10)
                assert(g:verify() and g.health_text:text()==math.round(r*100)..'%')
                near(g.armor_fill:w(),g._armor_bg:w()*r)
                local last=0
                for i=1,4 do
                    local f=g.health_segments[i].fill
                    if f:w()>.00001 then last=f:x()+f:w() end
                end
                local gaps=r>.75 and 3 or r>.50 and 2 or r>.30 and 1 or 0
                near(last,(g.health_fill:w()-9*e)*r+3*gaps*e)
            end
            g:render(nil,nil,'percentage',10)
            assert(g:verify() and g.health_text:text()=='--' and g.armor_text:text()=='--')
            for i=1,4 do near(g.health_segments[i].fill:w(),0) end
        ''')

    def test_converted_is_not_broken_armor(self):
        combat().execute(r'''
            assert(not G._armor_bg:visible() and not G.armor_fill:visible())
            assert(not G._armor_cut[1]:visible() and not G._shield[1]:visible())
            local width=G.health_fill:w()
            debt(12); check_debt(12)
            pm.conversion=nil; cd.cap=25; entry._armor_data.total=25
            RT:update(mgr,2,.1)
            assert(G._armor_bg:visible() and G.armor_fill:w()==0 and not G.armor_fill:visible() and G._shield[1]:visible())
            assert(G.health_fill:w()<width and G._armor_cut[1]:visible())
            armor(25); assert(G.armor_fill:w()==G._armor_bg:w() and P:verify())
        ''')

    def test_numeric_rails_and_tint(self):
        mounted().execute(r'''
            local g=P._gauge
            local width, origin
            for _,label in ipairs({g.health_text,g.armor_text}) do
                local measure=label.text_rect
                function label:text_rect()
                    local x,y,w,h=measure(self)
                    return x,y,w,1.05*h
                end
            end
            for _,value in ipairs({12345, 50, 0, 10000}) do
                local v={valid=true,provenance='local',current=value,total=20000,ratio=value/20000}
                g:render(v,v,'real',10,Color(.4,.8,1))
                assert(g:verify() and g.health_text:text()==tostring(value*10))
                local track=g.health_segments[1].background:color()
                assert(track.r<track.g and track.g<track.b and track.b<.5)
                local b=g.health_fill
                width,origin=width or b:w(),origin or b:x()
                assert(width==b:w() and origin==b:x())
                assert(g.health_text:x()+g.health_text:w()<origin)
                assert(g._shield[1]:x()>origin+width and g._shield[2]:visible())
            end
        ''')

    def test_effects_share_their_resource_coordinates(self):
        mounted().execute(r'''
            local g=P._gauge
            local h={valid=true,provenance='local',current=60,total=100,ratio=.6}
            local a={valid=true,provenance='local',current=10,total=50,ratio=.2}
            g:render(h,a,'percentage',10,nil,{
                delayed_damage={known=true,amount=30}, absorption={known=true,amount=50},
                stored_health={known=true,ratio=.2,max_ratio=.4},
                custom_radial={known=true,current=4,total=10,ratio=.4},
                copr={known=true,active=true,static_damage_ratio=.25}})
            assert(g:apply_dodge(.4,true))
            assert(g:verify())
            local function near(x,y) assert(math.abs(x-y)<.01,x..' expected '..y) end
            for _,p in ipairs({g._delayed_armor,g._dodge_indicator,g.armor_fill}) do
                assert(p:visible()); near(p:h(),g._armor_bg:h()); near(p:y(),g._armor_bg:y())
            end
            local s=g.health_segments[2].background
            near(g._delayed_health[2]:x(),s:x()+s:w()/2)
            near(g._absorb_health[2]:w(),s:w()/2); near(g._custom_health[2]:w(),s:w()/2)
            near(g._delayed_health[3]:w(),g.health_segments[3].fill:w())
            near(g._stored_health_fill:w(),g.health_fill:w()/2)
            assert(g._stored_health_fill:y()>g.health_fill:y()+g.health_fill:h())
            assert(g._stored_health_fill:y()+g._stored_health_fill:h()<=g.root:h())
            assert(g._copr_markers[3]:visible()); near(g._copr_markers[3]:h(),g.health_fill:h())
        ''')
