"""Exercise the colors and geometry emitted by the actual owned notice paths."""
import unittest
from test_hud_notifications import portable
from test_hud_r12_marks import install as assets


MARKS = r"""
    local P=getmetatable(panel_double).__index
    local bitmap,poly=P.bitmap,P.polygon
    triangles,attempts=0,0
    function P:polygon(cfg) triangles=triangles+1;return poly(self,cfg) end
    function P:bitmap(cfg)
        if cfg.texture~=target then return bitmap(self,cfg) end
        attempts=attempts+1
        if fault=='factory' then error('refused') end
        local p=bitmap(self,cfg)
        function p:texture_width() return fault=='dimensions' and 128 or 512 end
        function p:texture_height() return 256 end
        function p:texture_rect() return unpack(self._texture_rect) end
        return p
    end
    function band(p,i)
        local stripe=assert(p:child('notice_band_'..i),'missing visible band '..i)
        assert(stripe:parent()==p and stripe:visible() and stripe:alpha()>0 and stripe:layer()==1)
        assert(stripe:x()>=0 and stripe:y()>=0 and stripe:right()<=p:w()+.001 and stripe:bottom()<=p:h()+.001)
        if fault=='' then
            assert(stripe:texture_name()==target and stripe:texture_width()==512 and stripe:texture_height()==256)
            local x,y,w,h=stripe:texture_rect()
            assert(w>0 and h>0 and x>=0 and y>=0 and x+w<=512 and y+h<=256)
        else assert(stripe._kind=='rect') end
        assert(triangles==0)
        return stripe
    end
"""
WAVES = r"""
    kyohud.settings.enable_assault=true
    corner=setmetatable({_hud_panel=s.player.panel,_wave_number=2,_max_waves=3,
        _assault_color=Color(1,.83,.43,.16),_assault_survived_color=Color(1,.125,.902,.125)},
        {__index=HUDAssaultCorner})
    hud._hud_assault_corner=corner
    mode='skirmish'; level='holdout'
    managers.job={current_level_data=function() return {group_ai_state=mode} end,
        current_level_id=function() return level end,current_level_wave_count=function() return 3 end}
    managers.skirmish={is_skirmish=function() return mode=='skirmish' end}
    function corner:wave_popup_string_start() return 'ÉTAPE' end
    function corner:wave_popup_string_end() return 'ÉTAPE' end
    function check_wave(tint)
        local p=assert(root:child('kyohud_wave'))
        assert(notice_gui.visible(p) and notice_gui.count_in(p,'ÉTAPE')==1 and notice_gui.count_in(p,'VAGUE 2/3')==1)
        for i=1,4 do band(p,i) end
        for _,id in ipairs({'wave_accent_top','wave_accent_bottom'}) do
            local accent=assert(p:child(id))
            local c=accent:color()
            assert(accent:visible() and accent:alpha()==1 and accent:h()>0 and accent:w()>100)
            assert(c.r==tint.r and c.g==tint.g and c.b==tint.b,'phase color not rendered')
        end
        return p
    end
"""


def prepared(fault=''):
    vm=portable()
    assets(vm, fault)
    vm.execute(MARKS+WAVES)
    return vm


class Strips(unittest.TestCase):
    def test_notice_and_same_word_wave_colors_actual_transitions_and_priority(self):
        for fault in ('', 'missing', 'db', 'factory', 'dimensions'):
            with self.subTest(fault=fault):
                prepared(fault).execute(r"""
                    announce(1);n.ticks(2)
                    local msg=assert(root:child('kyohud_announce'))
                    band(msg,1);assert(notice_gui.count_in(msg,n.body:text())==1)
                    n.ticks(15);assert(finished==1)
                    local last
                    for _,ink in ipairs({corner._assault_color,corner._assault_survived_color,corner._assault_color}) do
                        corner:_popup_wave('ÉTAPE',ink);n.ticks(3)
                        assert(not last or not alive(last))
                        last=check_wave(ink)
                    end
                    local before=attempts
                    kyohud.hud.notifications.challenge={}
                    n.ticks(27);assert(not last:visible())
                    kyohud.hud.notifications.challenge=nil
                    n.ticks(1);assert(check_wave(corner._assault_color)==last and attempts==before)
                    n.ticks(26);assert(not root:child('kyohud_wave') and not corner.original)
                    mode='safehouse';level='chill_combat'
                    corner:_start_assault();n.ticks(2);check_wave(corner._assault_color)
                    corner:_end_assault();n.ticks(2);check_wave(corner._assault_survived_color)
                    n.ticks(26);assert(not corner.original and triangles==0)
                """)

    def test_native_fallback_passes_exact_color_and_does_not_infer_from_text(self):
        prepared().execute(r"""
            kyohud.settings.enable_assault=false
            corner:_popup_wave('ÉTAPE',corner._assault_survived_color)
            assert(corner.original=='ÉTAPE' and corner.original_color==corner._assault_survived_color)
            assert(not root:child('kyohud_wave'))
            kyohud.settings.enable_assault=true
            local bad={r=0/0,g=0,b=1,a=1}
            corner:_popup_wave('ÉTAPE',bad)
            assert(corner.original_color==bad and not root:child('kyohud_wave'))
        """)

    def test_live_holdout_callers(self):
        from hud_notice_fixture import game_chunks
        vm=prepared()
        for path, chunk in game_chunks({'lib/managers/hud/hudassaultcorner':
                'HUDAssaultCorner:_popup_wave_started HUDAssaultCorner:_popup_wave_finished'}, ()):
            vm.execute(chunk,name='@'+path)
        vm.execute(r"""
            corner:_popup_wave_started();n.ticks(2);local first=check_wave(corner._assault_color)
            corner:_popup_wave_finished();n.ticks(2);assert(not alive(first));check_wave(corner._assault_survived_color)
            corner:_popup_wave_started();n.ticks(2);check_wave(corner._assault_color)
        """)
