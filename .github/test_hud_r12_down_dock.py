"""The local state lives in one fixed end cell, even during a countdown."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_r12_player import boot


DOCK = """
local root,t,g=P._root,P._downs_text,P._gauge.root
local gy=root:y()+g:y()
local function check(text)
    tile('downed',text)
    local bg,c=P._downs_bg,P._downs_icon
    assert(not root:child('kyohud_down_plate') and P._condition_text:text()=='')
    assert(bg:parent()==root and bg:layer()<t:layer() and bg:layer()<c:layer())
    assert(bg:x()>=0 and bg:y()>=0 and bg:x()+bg:w()<=root:w()+.01 and bg:y()+bg:h()<=root:h()+.01)
    assert(bg:h()>bg:w() and c:y()+c:h()<t:y() and math.abs(c:x()+c:w()/2-t:x()-t:w()/2)<.01)
    assert(P._root==root and P._downs_text==t and root:y()+g:y()==gy)
    if W._mounted and E._mounted then
        assert(bg:y()+bg:h()<g:y() and root:x()+bg:x()>E._root:x()+E._root:w())
    else assert(bg:x()+bg:w()<g:x()) end
    return bg
end
"""


class DownDockTests(unittest.TestCase):
    def test_down_tracks_loadout_timers_and_releases_without_moving_gauge(self):
        boot('french').execute(DOCK + """
            p.state='bleed_out';damage._downed_timer=9.6;tick()
            local cell=check('10s');local base=cell:y()
            p:_native_set_grenades('pocket',1,2)
            _native_set_projectile_tweak('pocket',{ability=true,base_cooldown=30})
            _game_clock:set_time(1000);p:_native_set_replenish_timer(1017);now=now+.55;tick()
            assert(E._temporal_height>0 and cell==check('10s') and cell:y()==base)
            damage._downed_timer=8.2;_game_clock:set_time(1020);p:_native_set_replenish_timer(nil);tick()
            assert(E._temporal_height==0 and cell==check('9s') and cell:y()==base)
            p.state='standard';tick();tile('normal','3');assert(cell:visible() and cell:y()==base)
        """)

    def test_loadout_modes_fractional_scale_and_repair_of_retained_plate(self):
        for weapons, gear in ((True,True),(False,True),(True,False),(False,False)):
            with self.subTest(weapons=weapons,gear=gear):
                vm=boot()
                vm.globals().weapons, vm.globals().gear=weapons,gear
                vm.execute("""
                    panel_double:set_shape(0,0,1198,673.875)
                    k.settings.enable_weapons=weapons;k.settings.enable_equipment=gear
                    k.settings.hud_scale=.95;RT:refresh_settings(m);tick()
                """ + DOCK + """
                    publish('downed','Down');local cell=check('--');assert(native:alpha()==0)
                    local shape=cell.set_shape;cell:set_shape(1,1,1,1);cell.set_shape=function() end
                    assert(not P:verify());tick();assert(not root:visible() and native:alpha()==.72)
                    cell.set_shape=shape;tick();assert(check('--')==cell and native:alpha()==0)
                    p.state='bleed_out';damage._downed_timer=28.01;tick();check('29s')
                    p.state='standard';publish('normal','');assert(cell:visible() and t:text()=='3')
                """)

    def test_subtitle_change_moves_text_and_plate_together_and_restores_both(self):
        boot().execute(DOCK + """
            p.state='bleed_out';damage._downed_timer=12;tick();local cell=check('12s')
            local y,ty=cell:y(),t:y()
            k._subtitle_bounds={parent=P._parent_panel:parent(),place=function(_,x,top) return top+20 end}
            P:sync_subtitle_condition(true)
            assert(t:y()==ty and cell:y()==y and P:verify() and P._condition_text:text()=='')
            p.state='standard';publish('novel','Custom');assert(P._condition_text:y()==20)
            k._subtitle_bounds=nil;P:sync_subtitle_condition(true);assert(P._condition_text:y()==0)
            p.state='bleed_out';tick();assert(cell==check('12s') and cell:y()==y and t:y()==ty)
        """)

    def test_native_revive_count_is_not_covered_by_a_timer(self):
        _local_runtime().execute("""
            assert(P:verify() and P._downs_text:text()=='0' and _LOCAL_REVIVE_AMOUNT:alpha()==0)
            function managers.player:current_state() return self.phase end
            managers.player.phase='bleed_out';_local_damage._downed_timer=8.7
            R:update(mgr,1.3,.1)
            assert(P:verify() and P._downs_text:text()=='9s')
            assert(_LOCAL_REVIVE_AMOUNT:alpha()==.7 and _LOCAL_REVIVE_BG:alpha()==.7)
            managers.player.phase='standard';R:update(mgr,1.5,.1)
            assert(P:verify() and P._downs_text:text()=='0' and _LOCAL_REVIVE_AMOUNT:alpha()==0)
            assert(_parent_writes==0)
        """)
