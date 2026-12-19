"""Exercise the shared alert tile with a real card and a persistent occupant."""
import unittest
from test_hud_crew_card import _lua, CREW_CARD_PATH


class CrewAlertTests(unittest.TestCase):
    def test_player_padding_and_footer(self):
        from test_hud_revised_e_composition import mounted
        mounted().execute(r'''
            local e=P._layout_cache.e
            assert(P:verify() and W:verify() and E:verify())
            assert(math.abs(RT._local_bg_cut:h()-76*e)<.05,'compact weapon band')
            assert(math.abs(P._gauge.root:h()-54*e)<.05)
            assert(E._rows[1]._root:h()<RT._local_bg_cut:h())
        ''')

    def test_tile_transition_and_reuse(self):
        lua, ok = _lua()
        self.assertTrue(ok)
        lua.execute(CREW_CARD_PATH.read_text(encoding='utf-8-sig'))
        lua.execute('''
            local c=kyohud.hud.crew_card.new(panel_double,'alerts')
            c:set_geometry(0,0,320,120)
            local a={ai=false,name='Alpha',occupant_token=1,downs=0,health={valid=true,ratio=.4}}
            assert(c:update(a,0) and c:verify())
            assert(c._tile and c._tile:visible() and c._tile:w()==c._tile:h(),'square at rest')
            local x=c._downs_text:x()
            assert(x<c._hp_bg:x() and c._downs_text:color().g<.6)
            assert(c._deployable_icon:x()>c._hp_bg:x()+c._hp_bg:w())
            assert(c._deployable_icon:y()<c._projectile_icon:y() and c._projectile_icon:y()<c._cables_icon:y())
            for i,k in ipairs({'downed','electrified','cuffed','swansong','in_custody'}) do
                a.condition_icon='mugshot_'..k
                local t=i*5
                assert(c:update(a,t) and c:verify() and c._alert_text:visible())
                assert(c._downs_text:x()>=c._hp_bg:x() and c._downs_text:text()=='0')
                local v=c._tile:alpha()
                assert(c:update(a,t+.425) and c:verify())
                assert((v==c._tile:alpha())==(k=='in_custody'))
                if k~='in_custody' then
                    for pulse=1,2 do
                        assert(c:update(a,t+.85*pulse) and math.abs(c._tile:alpha()-v)<.001)
                        assert(c:update(a,t+.85*pulse+.425) and c._tile:alpha()>v+.35)
                    end
                end
                assert(c:update(a,t+3) and c:verify() and v==c._tile:alpha())
                c._tile:set_alpha(0); assert(not c:verify())
            end
            a.occupant_token=2; a.condition_icon='mugshot_normal'; a.downs=nil
            assert(c:update(a,31) and c:verify() and c._downs_text:text()=='--')
            assert(c._downs_text:color().r==.7 and c._downs_text:color().g==.7)
            assert(not c._alert_text:visible() and c._downs_text:x()<c._hp_bg:x())
        ''')
