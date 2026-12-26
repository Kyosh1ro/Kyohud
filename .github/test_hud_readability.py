import unittest
from test_hud_crew_transient import mounted


class ReadabilityTests(unittest.TestCase):
    def test_local_tase_icon_needs_live_replacement(self):
        from test_hud_revised_e_composition import mounted as local_hud
        local_hud().execute("""
            local m=managers.hud
            local i=HUDManager.PLAYER_PANEL
            local e=m._teammate_panels[i]
            e._main_player=true;e._id=i
            e._panel=panel_double:panel({name='stock_local'})
            local icon=e._panel:bitmap({name='condition_icon',texture='atlas',texture_rect={8,4,32,32}})
            icon:set_alpha(.72);icon:set_visible(true);e._condition_icon=icon
            local sibling=e._panel:rect({name='foreign'})
            tweak_data.hud_icons={get_icon_data=function() return 'atlas',{8,4,32,32} end}
            DB={has=function() return true end};Idstring=function(x) return x end
            RT:update(m,1.8,.1)
            m:set_teammate_condition(i,'mugshot_electrified','Électrocuté')
            local handled=false
            for _,hook in ipairs(Hooks._all) do
                if hook.method=='set_teammate_condition' then
                    hook.fn(m,i,'mugshot_electrified','Électrocuté');handled=true
                end
            end
            assert(handled)
            RT:update(m,2,.1)
            assert(P:verify() and P._condition_text:text()=='' and not P._root:child('kyohud_down_plate'))
            local tint=P._downs_icon:color()
            assert(tint.r==1 and math.abs(tint.g-.88)<.01 and math.abs(tint.b-.25)<.01,'yellow lightning')
            assert(P._downs_icon:visible() and P._downs_icon:texture_name()=='atlas')
            assert(icon:alpha()==0 and sibling:alpha()==1 and e._panel:alpha()==1,'duplicate')
            icon:set_image('foreign',8,4,32,32);RT:update(m,2.1,.1)
            assert(icon:alpha()==.72,'restore')
        """)

    def test_local_numbers(self):
        from test_hud_revised_e_composition import mounted as local_hud
        local_hud().execute("""
            local e=P._layout_cache.e
            assert(W:verify() and E:verify())
            assert(W._cards[1]._reserve_text:font_size()>15*e,'small reserve')
            assert(E._rows[1]._value:font_size()>20*e,'small equipment')
        """)

    def test_unknown_health_is_not_a_zero(self):
        from test_hud_crew_card import _lua, CREW_CARD_PATH
        lua,ok=_lua();self.assertTrue(ok)
        lua.execute(CREW_CARD_PATH.read_text(encoding='utf-8-sig'))
        lua.execute("""
            local c=kyohud.hud.crew_card.new(panel_double,'waiting')
            c:set_geometry(0,0,328,120)
            local a={ai=false,name='Alpha',armor={valid=true,ratio=1}}
            assert(c:update(a,1) and c:verify())
            assert(c._health_text:visible() and c._health_text:text()=='--','unknown')
            a.condition_text='À terre'
            assert(c:update(a,1.1) and not c._state_bg:visible() and c._status_text:visible(),'text only banner')
            a.condition_text=nil
            for _,r in ipairs({0,.1,1}) do
                a.health={valid=true,ratio=r}
                assert(c:update(a,2) and c:verify() and not c._health_text:visible())
                assert(math.abs(c._health_fill:w()-r*c._hp_bg:w())<.01)
            end
        """)

    def test_slants_and_live_caps(self):
        from test_hud_shared_skin import textured, DDS
        alpha = DDS.read_bytes()[131::4]
        for x,y,w,h in [(40,114,12,12),(54,92,10,20)]:
            def center(j):
                row = alpha[j*64+x:j*64+x+w]
                return sum(i*a for i,a in enumerate(row))/sum(row)
            self.assertGreater(center(y),center(y+h-1))
        for j in range(40,109):
            self.assertTrue(any(0<a<255 for a in alpha[j*64:j*64+20]))
        textured().execute("""
            local g=P._gauge
            local cap=g._caps[g.health_segments[1].background_poly][1]
            assert(cap:visible() and P:verify())
            cap:set_alpha(.3);assert(not P:verify() and not P:verify_perk('vitals'))
        """)

    def test_exact_native_icons_only_and_no_banner(self):
        mounted().execute("""
            local y=card.root:y()
            for i,k in ipairs({'swansong','electrified','cuffed','downed','in_custody'}) do
                condition('mugshot_'..k,'À terre');update(2+i*.2)
                assert(card:verify() and not card._state_bg:visible() and card.root:y()==y,'banner')
                assert(icon:alpha()==0 and card._condition_icon:visible(),k)
                assert(card._status_text:y()>=card._tile:y() and card._status_text:y()+card._status_text:h()<=card._tile:y()+card._tile:h()+.01)
                if i==1 then assert(card._status_text:text()=='SWAN') end
                icon:set_image('foreign',0,0,32,32);update(2+i*.2+.01);assert(icon:alpha()==.83)
            end
        """)

    def test_swan_yields_to_actual_bleedout_clock(self):
        mounted().execute("""
            condition('mugshot_swansong','À terre');update(2.2)
            clock:set_visible(true); clock:set_text('27');entry._timer=27;update(2.4)
            assert(card._exp.condition=='mugshot_downed' and card._status_text:text():find('27'),'stale swan')
            assert(icon:alpha()==0 and clock:alpha()==0 and card:verify())
            clock:set_visible(false);update(2.5)
            assert(card._exp.condition=='mugshot_downed' and card._status_text:text()=='À terre','swan returned')
            condition('mugshot_normal','');update(2.6)
            assert(not card._status_text:visible() and not card._condition_icon:visible())
        """)
