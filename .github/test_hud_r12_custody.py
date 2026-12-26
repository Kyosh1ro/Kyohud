"""Remote custody: the peer can outlive its unit, but not its publications."""
import unittest

from test_hud_crew_transient import mounted
from test_hud_r12_ammo import COMMON


SETUP = r'''
local a=kyohud.hud.actors
local src=a._crew_entries[2]
local rec,old=src._character,src._unit
local pm=managers.player
local weapons=entry._player_panel:child('weapons_panel')
local left=weapons:child('secondary_weapon_panel')
local right=weapons:child('primary_weapon_panel')
local one,two=left:child('ammo_total'),right:child('ammo_total')
local t=card._inactive_ammo_text
local session=managers.network:session()
assert(rec.taken and rec.unit==old and alive(old) and session:peer(2)==src._identity_key)
left:child('ammo_clip'):set_visible(false);right:child('ammo_clip'):set_visible(false)
pm:set_synced_ammo_info(2,1,30,1,3,120)
one:set_text('003');two:set_text('095')
assert(pm:get_synced_ammo_info(2)[1][3]==3 and pm:get_synced_ammo_info(2)[2][3]==95)
local function custody()
    condition('mugshot_in_custody','In custody')
    managers.hud:set_teammate_health(2,{current=0,total=100})
    managers.hud:set_teammate_armor(2,{current=0,total=100})
end
local function placed(label)
    assert(C._cards[2]==card and card.root:visible() and C:_verify_render())
    assert(card._status_text:visible() and card._status_text:text()=='In custody','lost custody with unit')
    assert(icon:alpha()==0 and card._condition_icon:visible())
    assert(t:visible() and t:text()==label,'missing peer totals: '..t:text())
    assert(one:alpha()==0 and two:alpha()==0,'stock totals over retained caption')
    assert(not card._weapon_text:visible() and not card._reserve_text:visible())
    for _,other in ipairs({card._status_text,card._downs_icon,card._downs_text}) do
        assert(other:visible() and other:x()+other:w()<=t:x()+.5,'status or downs under digits')
    end
end
local function released()
    assert(one:alpha()==.7 and two:alpha()==.7,'unqualified amount still covered')
    assert(not card.root:visible() or not t:visible(),'stale owned totals with native fallback')
end
'''


def run(script):
    lua = mounted()
    lua.execute(COMMON)
    lua.execute(SETUP + script)


class CrewCustodyTests(unittest.TestCase):
    def test_loss_before_or_after_custody_preserves_totals_not_weapon(self):
        for loss in ('rec.unit=nil', 'old._alive=false'):
            for first in (True, False):
                with self.subTest(loss=loss, custody_first=first):
                    event = 'custody();update(2.07);' + loss if first else loss + ';update(2.07);custody()'
                    run('local before=' + str(first).lower() + ';' + event + '''
                        update(2.14);placed('003 / 095')
                        update(2.68);placed('003 / 095')
                        update(2.69);placed('003 / 095')
                        local s=a:get_crew_snapshot()[2]
                        assert(s.occupant_token==src.occupant_token and not s.unit_id and not s.weapon)
                        assert(not s.ammo_slots and not s.interaction)
                        -- HUDManager:set_mugshot_custody publishes two real zeroes.
                        -- Those received after the unit was lost are not stale.
                        if before then
                            assert(not s.health and not s.armor and card._health_text:text()=='--')
                        else
                            assert(s.health.current==0 and s.health.total==100 and card._health_text:text()=='0%')
                            assert(s.armor.current==0 and s.armor.total==100)
                        end
                        assert(not R._h5_crew_coverage[2].ammo1 and not R._h5_crew_coverage[2].ammo2)
                        condition('mugshot_normal','');update(2.76)
                        assert(icon:alpha()==.83 and not card._condition_icon:visible())
                        assert(not card._status_text:visible() and t:text()~='003 / 095')
                    ''')

    def test_independent_native_warnings_and_visible_clip_alternative(self):
        run('''
            custody();update(2.07);placed('003 / 095')
            ink(t,'low','003 / 095',3);ink(t,'normal','003 / 095',7)
            pm:set_synced_ammo_info(2,2,18,0,0,120);two:set_text('000')
            entry._alt_ammo=true;update(2.14);placed('003 / 000')
            ink(t,'low','003 / 000',1);ink(t,'empty','003 / 000',9)
            ink(t,'normal','003 / 000',5)
            left:child('ammo_clip'):set_visible(true);one:set_text('002');update(2.21)
            placed('002 / 000');ink(t,'low','002 / 000',3)
            pm:set_synced_ammo_info(2,1,2,1,3,120);update(2.28)
            placed('002 / 000');ink(t,'normal','002 / 000',3);ink(t,'empty','002 / 000',9)
            local writes=t.paints;update(2.35);assert(t.paints==writes)
            entry._alt_ammo=false;one:set_text('003');update(2.42);placed('003 / 000')
            ink(t,'normal','003 / 000',3)
        ''')

    def test_rejects_stale_pairs_on_short_tick_then_recovers(self):
        for change in ("one:set_text('?')", "two:set_text('094')", 'data[1]=nil',
                       'data[1]={30,1,3,120}', 'data[2][3]=0/0', 'data[1][1]=-1',
                       'function pm:get_player_turret_for_peer() return old end',
                       'pm.get_player_turret_for_peer=false', 'rec.data.panel_id=3',
                       'rec.taken=false', 'one.parent=function() return panel_double end',
                       'entry._alt_ammo=true;left:child("ammo_clip").visible=false'):
            with self.subTest(change=change):
                run('''
                    custody();update(2.07);placed('003 / 095')
                    local data=pm:get_synced_ammo_info(2);local first=data[1]
                    local turret=pm.get_player_turret_for_peer
                ''' + change + '''
                    update(2.08);assert(C._update_ran_now==false);released()
                    update(2.14);released()
                    rec.taken=true;rec.data.panel_id=2;one.parent=nil
                    entry._alt_ammo=false;left:child('ammo_clip').visible=nil
                    data[1]=first;first[1]=30;data[2][3]=95
                    pm.get_player_turret_for_peer=turret;one:set_text('003');two:set_text('095')
                    update(2.21);placed('003 / 095')
                ''')

    def test_short_ticks_revalidate_the_record_without_a_roster_search(self):
        run('''
            custody();update(2.07);placed('003 / 095')
            local cm=managers.criminals
            local list,idx=cm:characters()
            for i,v in ipairs(list) do if v==rec then idx=i end end
            assert(idx)
            local scan=cm.character_data_by_peer_id;local searches=0
            function cm:character_data_by_peer_id(id) searches=searches+1;return scan(self,id) end
            for i=1,10 do update(2.07+i*.003);placed('003 / 095') end
            assert(searches==0,'roster searches during custody: '..searches)
            list[idx]={taken=true,peer_id=2,data=rec.data,unit=old,name=rec.name}
            update(2.11);released()
            list[idx]=rec;update(2.16);placed('003 / 095')
        ''')

    def test_failed_owned_hide_yields_card_without_reacquiring_on_short_frames(self):
        run('''
            custody();update(2.07);placed('003 / 095')
            local setter=t.set_visible
            function t:set_visible(v) if v then setter(self,v) end end
            one:set_text('?');update(2.08);released();assert(not card.root:visible())
            t.set_visible=setter;one:set_text('003');update(2.15);placed('003 / 095')
        ''')

    def test_replacement_does_not_inherit_the_condition_or_amounts(self):
        for change in ("session:_register_peer(getmetatable(src._identity_key):new(2,'New',9,0,nil))",
                       'rec.unit={_alive=true}', 'entry._peer_id=3'):
            with self.subTest(change=change):
                run('''
                    custody();update(2.07);placed('003 / 095')
                ''' + change + '''
                    update(2.08);released();update(2.66)
                    assert(one:alpha()==.7 and two:alpha()==.7)
                    assert(not card.root:visible() or t:text()~='003 / 095')
                ''')
