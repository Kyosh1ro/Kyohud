"""R5: shared skin under the real runtime, including the no-DDS path."""
from pathlib import Path
import unittest

from test_hud_crew_acceptance import mounted as roster
from test_hud_revised_e_composition import _crew_lua, SETUP


SKIN = 'guis/textures/kyohud/hud_skin'
DDS = Path(__file__).resolve().parents[1] / 'assets' / (SKIN + '.dds')


def textured(fault=False, joined=False):
    lua, *present = _crew_lua()
    assert all(present)
    lua.globals().skin = SKIN
    lua.globals().file = DDS.as_posix()
    lua.globals().bad = fault
    lua.globals().joint = "guis/textures/kyohud/player_join" if joined else ""
    before, after = SETUP.split('RT:refresh_settings(managers.hud)')
    lua.execute(before)
    lua.execute(r'''
        loads,builds=0,0
        local has=DB.has
        function DB:has(kind,path)
            if path==joint then return true end
            if path==skin then return loads>0 end
            return has(self,kind,path)
        end
        blt={ignoretweak=function() end}
        BLT={AssetManager={CreateEntry=function(self,path,kind,filename)
            if path==skin and kind=='texture' and filename==file then loads=loads+1 end
        end}}
        local mt=getmetatable(panel_double).__index
        local bitmap=mt.bitmap
        function mt:bitmap(cfg)
            local b=bitmap(self,cfg)
            if cfg.texture==skin or cfg.texture==joint then
                builds=builds+1
                function b:texture_width() return bad and 1 or 64 end
                function b:texture_height() return 128 end
            end
            return b
        end
    ''')
    lua.execute('RT:refresh_settings(managers.hud)' + after)
    return lua


class SharedSkinTests(unittest.TestCase):
    def test_rounded_player_ends_and_failure_recovery(self):
        textured(joined=True).execute(r'''
            assert(RT:_verify_local_backdrop() and RT._local_bg_dds)
            local cap=RT._local_footer_l
            assert(cap and cap:visible() and cap:x()==0 and cap:w()==RT._local_bg_body:x())
            assert(RT._local_upper_r:x()+RT._local_upper_r:w()==RT._local_bg_panel:w())
            function cap:texture_width() return 0 end
            assert(not RT:_verify_local_backdrop())
            RT:update(managers.hud,2,.1); RT:update(managers.hud,3,.1)
            assert(RT:_verify_local_backdrop() and RT._local_bg_body:x()==0)
        ''')

    def test_dds_masks_and_live_recovery(self):
        data = DDS.read_bytes()
        self.assertEqual(len(data), 128 + 64 * 128 * 4)
        alpha = data[131::4]
        for left in (0, 32):
            mask = [alpha[y*64+x] for y in range(32) for x in range(left,left+32)]
            self.assertIn(255, mask)
            self.assertIn(0, mask)
            self.assertTrue(any(0 < a < 255 for a in mask))
        textured().execute(r'''
            local g=P._gauge
            assert(P:verify() and loads==1 and g._cross[1]._kind=='bitmap')
            assert(g._shield[1]._texture==skin and g._armor_cut[1]._texture==skin)
            assert(g.armor_fill._texture==skin and g.health_segments[1].fill._texture==skin)
            local n=builds
            for i=2,5 do RT:update(managers.hud,i,.1) end
            assert(builds==n and loads==1 and P:verify())
            function g.armor_fill:texture_width() return 3 end
            assert(not P:verify() and not P:verify_perk('vitals'))
            RT:update(managers.hud,6,.1); RT:update(managers.hud,7,.1)
            assert(P:verify() and P._gauge.armor_fill._kind=='rect')
        ''')

    def test_invalid_asset_keeps_the_procedural_player(self):
        textured(True).execute(r'''
            assert(loads==1 and P:verify() and P._gauge._cross[2]:visible())
            assert(P._gauge._shield[9]:visible() and P._gauge.armor_fill._kind=='rect')
        ''')

    def test_only_occupied_neighbors_cut_their_own_edges(self):
        textured().execute(r'''
            kyohud.settings.enable_crew=true
            RT:refresh_settings(managers.hud)
            RT:update(managers.hud,2,.1)
            local crew=kyohud.hud.crew
            local a,b=unpack(crew._cards)
            local join=a.cut_r
            assert(crew:_verify_render() and loads==1 and join:visible())
            assert(b.cut_l:visible() and b.round_r:visible() and not b.cut_r:visible())
            assert(a._peer_dot._texture==skin and b._health_fill._texture==skin)
            assert(join:x()+join:w()==a.root:w() and join:parent()==a.root and b.cut_l:parent()==b.root)
            assert(join:h()==a._backdrop:h() and b.cut_l:h()==b._backdrop:h())
            join:set_visible(false)
            assert(not crew:_verify_render())
            RT:update(managers.hud,3,.1)
            assert(crew:_verify_render() and join:visible())
            function a._health_fill:texture_height() return 1 end
            assert(not crew:_verify_render())
            RT:update(managers.hud,4,.1); RT:update(managers.hud,5,.1)
            assert(crew:_verify_render() and crew._cards[1]._health_fill._kind=='rect')
        ''')

    def test_mixed_roster_stays_ordered_and_readable(self):
        roster().execute(r'''
            local a,b,c=unpack(C._cards)
            local function check()
                assert(C:_verify_render())
                assert(a.root:w()<b.root:w() and c.root:w()==a.root:w())
                assert(a.root:x()+a.root:w()<=b.root:x() and b.root:x()+b.root:w()<=c.root:x())
                for _,bot in ipairs({a,c}) do
                    assert(bot._rank_text:visible() and bot._rank_text:text()=='AI')
                    assert(bot._peer_dot:visible() and not bot._ar_bg:visible())
                    assert(not bot._weapon_text:visible() and not bot._downs_text:visible())
                    assert(bot._hp_bg:w()>bot.root:w()*.75)
                end
                assert(b._tile:visible() and b._hp_bg:w()>b.root:w()*.48 and b._hp_bg:w()<b.root:w()*.6)
                assert(b._ar_bg:h()<b._hp_bg:h() and b._ar_bg:y()+b._ar_bg:h()<b._hp_bg:y())
                assert(b._weapon_text:y()>b._hp_bg:y()+b._hp_bg:h())
                assert(b._deployable_icon:x()>b._weapon_text:x())
            end
            check()
            for i,s in ipairs({.95,1.05,1}) do
                kyohud.settings.hud_scale=s
                RT:refresh_settings(managers.hud); RT:update(managers.hud,2+i,.1); check()
            end
        ''')
