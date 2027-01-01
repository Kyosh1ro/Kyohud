"""R13: handoffs through real producers, in addition to the paired VM replays."""
import os
import unittest


SOURCES = os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28')


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class PlayerSurface(unittest.TestCase):
    def test_berserker_thresholds_do_not_erase_yakuza_or_turn_zero_into_custody(self):
        from test_hud_r12_health import health
        for host in (True, False):
            for reverse in (True, False):
                with self.subTest(host=host, reverse=reverse):
                    vm = health(host, reverse)
                    vm.execute('''
                        start()
                        function at(hp)
                            dm:set_health(hp);frame(.06)
                            assert(last.current==hp and not dm:need_revive() and downs==0)
                            local result={}
                            for _,p in ipairs(leaves('text')) do
                                if p.layer==102 then
                                    visible(p)
                                    local _,_,w,h=p:text_rect()
                                    assert(w>0 and w<=p.width and h>0 and h<=p.height)
                                    local hits=0
                                    for _,icon in ipairs(leaves('bitmap')) do
                                        if math.abs(icon.x+icon.width/2-p.x-p.width/2)<.01 then
                                            visible(icon);hits=hits+1
                                            local crop=table.concat(icon.rect,',')
                                            assert(crop=='160,160,80,80' or crop=='128,448,64,64')
                                            result[#result+1]=(crop=='160,160,80,80' and 'B' or 'Y')..p.label
                                        end
                                    end
                                    assert(hits==1)
                                end
                            end
                            table.sort(result)
                            return pm:get_damage_health_ratio(dm:health_ratio(),'damage'),table.concat(result,',')
                        end
                    ''')
                    for hp, source, labels in (
                            (51, 0, 'Y+10%,Y-29%'), (50, 0, 'Y+10%,Y-30%'),
                            (49, .02, 'B+2%,B+5%,Y+10%,Y-31%'),
                            (30, .4, 'B+100%,B+40%,Y+14%,Y-42%'),
                            (1, .98, 'B+245%,B+98%,Y+20%,Y-59%'),
                            (0, 1, 'B+100%,B+250%,Y+20%,Y-60%'),
                            (25, .5, 'B+125%,B+50%,Y+15%,Y-45%'), (50, 0, 'Y+10%,Y-30%')):
                        ratio, ink = vm.globals().at(hp)
                        self.assertAlmostEqual(ratio, source)
                        self.assertEqual(ink, labels, hp)
                    vm.execute('dm:set_health(25);frame(.06);bonuses(25);hit(25);frame(.06);recovered()')


@unittest.skipUnless(SOURCES, 'PAYDAY 2 and SuperBLT required')
class CrewSurface(unittest.TestCase):
    def test_remote_debt_uses_red_per_channel_even_while_alpha_is_leased(self):
        from test_hud_crew_remote_deck_writers import remote_maniac_runtime, REMOTE_WRITERS, SCAN
        from test_hud_r12_side_effects import methods
        writer = methods('managers/hud/hudteammate.lua', 'HUDTeammate:set_delayed_damage',
                         'HUDTeammate:update_delayed_damage')
        vm = remote_maniac_runtime(active=False, extra=REMOTE_WRITERS + '\n' + writer)
        vm.execute(SCAN + r'''
            local c=C._cards[2]
            local function measure(native,strip,track,expected)
                assert(math.abs(native:color().r-expected)<1e-6)
                assert(not _exposed(native) and native:alpha()==(expected>0 and 0 or 1))
                assert(_exposed(strip)==(expected>0))
                if expected>0 then
                    assert(strip:h()>0 and track:w()>0 and math.abs(strip:w()/track:w()-expected)<1e-6)
                end
            end
            local function debt(value,a,h)
                _crew_entry:set_delayed_damage(value)
                assert(c==C._cards[2] and _exposed(c.root))
                measure(_crew_delayed_armor,c._deck_delayed_armor,c._ar_bg,a)
                measure(_crew_delayed_health,c._deck_delayed_health,c._hp_bg,h)
            end
            debt(1.2,.8,.4);debt(.82,.8,.02);debt(.3,.3,0);debt(0,0,0)
        ''')
