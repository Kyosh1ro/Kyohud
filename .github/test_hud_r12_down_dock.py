"""Local bleedout caption: dock to the painted loadout, not the player canvas."""
import unittest

from test_hud_r12_player import boot


DOCK = '''
local root, t, g = P._root, P._condition_text, P._gauge.root
local gy = root:y()+g:y()
local function check(text)
    tile('downed',text)
    local e = P._layout_cache.e
    local top = gy
    if W._mounted then top = math.min(top,W._root:y()) end
    if E._mounted then top = math.min(top,E._root:y()) end
    local gap = top-root:y()-t:y()-t:h()
    assert(gap>=0 and gap<=6*e+.01,'caption detached from current loadout')
    local plate = assert(root:child('kyohud_down_plate'))
    ink(plate)
    assert(plate:parent()==root and plate:layer()<t:layer() and plate:alpha()>.8)
    assert(plate:x()>=0 and plate:y()>=0 and math.abs(plate:x()+plate:w()-root:w())<.01)
    assert(t:x()>=plate:x() and t:y()>=plate:y() and t:x()+t:w()<=plate:x()+plate:w()+.01)
    assert(t:y()+t:h()<=plate:y()+plate:h()+.01 and root:y()+plate:y()+plate:h()<=top+.01)
    assert(P._root==root and P._condition_text==t and root:y()+g:y()==gy)
    return plate
end
'''


class DownDockTests(unittest.TestCase):
    def test_down_tracks_loadout_timers_and_releases_without_moving_gauge(self):
        boot('french').execute(DOCK + '''
            p.state='bleed_out';damage._downed_timer=9.6;tick()
            local plate=check('À TERRE 10s');local base=plate:y()
            p:_native_set_grenades('pocket',1,2)
            _native_set_projectile_tweak('pocket',{ability=true,base_cooldown=30})
            _game_clock:set_time(1000);p:_native_set_replenish_timer(1017);now=now+.55;tick()
            assert(E._temporal_height>0 and plate==check('À TERRE 10s') and plate:y()<base)
            damage._downed_timer=8.2;_game_clock:set_time(1020);p:_native_set_replenish_timer(nil);tick()
            assert(E._temporal_height==0 and plate==check('À TERRE 9s') and plate:y()==base)
            p.state='standard';tick();tile('normal','');assert(not plate:visible() and t:y()==0)
        ''')

    def test_loadout_modes_fractional_scale_and_repair_of_retained_plate(self):
        for weapons, gear in ((True,True),(False,True),(True,False),(False,False)):
            with self.subTest(weapons=weapons,gear=gear):
                vm=boot()
                vm.globals().weapons, vm.globals().gear=weapons,gear
                vm.execute('''
                    panel_double:set_shape(0,0,1198,673.875)
                    k.settings.enable_weapons=weapons;k.settings.enable_equipment=gear
                    k.settings.hud_scale=.95;RT:refresh_settings(m);tick()
                ''' + DOCK + '''
                    publish('downed','Down');local plate=check('DOWN');assert(native:alpha()==0)
                    local shape=plate.set_shape;plate:set_shape(1,1,1,1);plate.set_shape=function() end
                    assert(not P:verify());tick();assert(not root:visible() and native:alpha()==.72)
                    plate.set_shape=shape;tick();assert(check('DOWN')==plate and native:alpha()==0)
                    publish('normal','');assert(not plate:visible() and t:text()=='')
                ''')

    def test_subtitle_change_moves_text_and_plate_together_and_restores_both(self):
        boot().execute(DOCK + '''
            p.state='bleed_out';damage._downed_timer=12;tick();local plate=check('DOWN 12s')
            local y,ty=plate:y(),t:y()
            k._subtitle_bounds={parent=P._parent_panel:parent(),place=function(_,x,top,w,h,lo,hi)
                assert(top>=lo and top+h<=hi+.01 and top>lo+20)
                return top-20
            end}
            P:sync_subtitle_condition(true)
            assert(t:y()==ty-20 and plate:y()==y-20 and P:verify())
            k._subtitle_bounds=nil;P:sync_subtitle_condition(true)
            assert(plate==check('DOWN 12s') and plate:y()==y and t:y()==ty)
        ''')
