"""Exercise the identity and health slots during a remote action."""
import unittest
from test_hud_crew_card import _lua, CREW_CARD_PATH
from test_hud_shared_skin import textured


class InlineTests(unittest.TestCase):
    def test_action_and_recovery(self):
        lua, ok = _lua()
        self.assertTrue(ok)
        lua.execute(CREW_CARD_PATH.read_text(encoding='utf-8-sig'))
        lua.execute(r"""
            local c=kyohud.hud.crew_card.new(panel_double,'inline')
            c:set_geometry(0,0,328,120)
            local a={ai=false,name='Alpha',level=100,downs=2,health={valid=true,ratio=.4}}
            assert(c:update(a,0) and c:verify())
            local rank,y,hy=c._rank_text:text(),c.root:y(),c._hp_bg:y()
            a.weapon={selection_index=1,ammo={current_clip=15,reserve=22}}
            a.ammo_slots={[2]={current_clip=0,reserve=94}}
            a.interaction={enabled=true,tweak_data_id='heal',duration=10,started_t=0}
            assert(c:update(a,8.4) and c:verify())
            assert(not c._name_text:visible() and c._interaction_text:text()=='heal','replace name')
            assert(c._rank_text:text()=='84%' and c._interaction_text:y()==c._rank_text:y())
            assert(not c._state_bg:visible() and y==c.root:y() and hy==c._hp_bg:y())
            assert(not c._health_fill:visible() and c._interaction_fill:y()==hy)
            assert(math.abs(c._interaction_fill:w()-.84*c._hp_bg:w())<.01)
            local first,last=c._weapon_text,c._inactive_ammo_text
            assert(first:text()=='015' and last:text()=='000/094')
            assert(math.abs(first:x()+last:x()+last:w()-2*c._hp_bg:x()-c._hp_bg:w())<1)
            c._rank_text:set_text('99%'); assert(not c:verify())
            a.interaction.tweak_data_id='Déverrouille le coffre de la chambre forte du directeur'
            assert(c:update(a,8.9) and c:verify() and c._rank_text:text()=='89%')
            assert(c._interaction_text:x()+c._interaction_text:w()<c._rank_text:x())
            a.interaction.enabled=false; a.health.ratio=.72
            assert(c:update(a,9) and c:verify() and c._name_text:visible())
            assert(c._name_text:text()=='Alpha' and c._rank_text:text()==rank)
            assert(c._name_text:x()>=c._peer_dot:x()+c._peer_dot:w()+8,'name padding')
            assert(c._health_fill:visible() and math.abs(c._health_fill:w()-.72*c._hp_bg:w())<.01)
            assert(c._deployable_icon:w()==22 and c._downs_icon:w()==26,'larger symbols')
        """)

    def test_filtered_edges_retained(self):
        textured().execute(r"""
            kyohud.settings.enable_crew=true
            RT:refresh_settings(managers.hud); RT:update(managers.hud,2,.1)
            local c=kyohud.hud.crew._cards[1]
            local p=c.cut_r
            assert(p._kind=='bitmap' and p._texture==skin and p._texture_rect[4]>=80,'full height mask')
            RT:update(managers.hud,3,.1)
            assert(p==c.cut_r and c:verify())
            p:set_alpha(.4);assert(not c:verify())
            RT:update(managers.hud,4,.1);assert(c:verify() and p==c.cut_r)
        """)

    def test_partial_polygon_failure_uses_consistent_masks(self):
        textured().execute(r"""
            local mt=getmetatable(panel_double).__index
            local polygon=mt.polygon
            function mt:polygon(cfg)
                if cfg.name:match('cut_r$') then error('unavailable') end
                return polygon(self,cfg)
            end
            kyohud.settings.enable_crew=true
            RT:refresh_settings(managers.hud); RT:update(managers.hud,2,.1)
            local c=kyohud.hud.crew._cards[1]
            assert(c:verify() and c.cut_r._kind=='bitmap')
            assert(c.cut_l._kind=='bitmap' and c.round_l._kind=='bitmap','mixed mask types')
        """)
