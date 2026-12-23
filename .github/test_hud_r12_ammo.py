"""HUDTeammate warning thresholds on the actual local and remote counters."""
import unittest
from test_hud_local_stoic import combat
from test_hud_crew_online_ammo import _crew_lua, RENDER_SETUP, ACTORS_PATH


COMMON = """
local p=getmetatable(panel_double)
local ranges=p.set_range_color
function p:set_range_color(a,b,c)
    self.paints=(self.paints or 0)+1
    return ranges(self,a,b,c)
end
function ink(item, level, expected, pos)
    local o=item
    while o~=panel_double do
        assert(o and alive(o) and o:visible() and o:alpha()>0 and o:w()>0 and o:h()>0,'hidden '..expected)
        o=o:parent()
    end
    local _,_,w,h=item:text_rect()
    assert(item:text()==expected and w>0 and w<=item:w()+.5 and h>0 and h<=item:h()+.5,item:text()..' vs '..expected)
    local col=(item._ranges and item._ranges[pos or #expected]) or item:color()
    local actual=math.abs(col.r-.9)<.001 and math.abs(col.b-.3)<.001 and
        (math.abs(col.g-.9)<.001 and 'low' or math.abs(col.g-.3)<.001 and 'empty') or
        math.abs(col.r-col.g)<.05 and math.abs(col.g-col.b)<.05 and col.r>.6 and 'normal' or 'unexpected'
    assert(actual==level,expected..' expected '..level..' got '..tostring(actual))
end
function stock(e)
    if not e._player_panel then e._player_panel=panel_double:panel({name='player'}) end
    local wp=e._player_panel:panel({name='weapons_panel'})
    for i,name in ipairs({'secondary_weapon_panel','primary_weapon_panel'}) do
        local w=wp:panel({name=name})
        local clip=w:text({name='ammo_clip',text='005'})
        clip:set_visible(false);clip:set_alpha(0)
        e[i]=clip
    end
end
now=1
function tick() now=now+.06;RT:update(m,now,.06) end
"""


def peer():
    lua, ok = _crew_lua()
    assert ok
    lua.execute(RENDER_SETUP)
    for context in ('lib/managers/playermanager','lib/managers/hudmanagerpd2'):
        lua.globals().RequiredScript = context
        lua.execute(ACTORS_PATH.read_text(encoding='utf-8-sig'))
    lua.execute(COMMON + """
        kyohud.settings.enable_hud_foundation=true;kyohud.settings.enable_crew=true;kyohud.settings.hud_scale=1
        panel_double:set_shape(0,0,1920,1080);m=managers.hud;pm=managers.player
        ACT=kyohud.hud.actors;ACT:refresh_crew(m,0)
        function send(slot,cap,n,t) pm:set_synced_ammo_info(2,slot,cap,n,t,120) end
        send(1,16,5,12);send(2,16,5,12)
        RT=kyohud.hud.runtime;RT:mount(m);C=kyohud.hud.crew;C:mount(m);tick();c=C._cards[2]
        e=m._teammate_panels[c._presented_actor.slot];stock(e)
        function check(a,b,x,y)
            assert(C:_verify_render() and C._cards[2]==c)
            ink(c._weapon_text,a,'005');ink(c._reserve_text,b,'/007')
            ink(c._inactive_ammo_text,x,'005/007',3);ink(c._inactive_ammo_text,y,'005/007',7)
        end
    """)
    return lua


class AmmoWarnings(unittest.TestCase):
    def test_local_both_weapons_capacity_alone_and_alt_visibility(self):
        combat().execute(COMMON + """
            m=managers.hud;e=m._teammate_panels[HUDManager.PLAYER_PANEL];stock(e)
            local retained=W._cards[2]._ammo_text
            local function paint(cap,n,t,a,b)
                for _,base in ipairs({b1,b2}) do base:_native_set_ammo(cap,n,t,120) end
                W:refresh(m);tick()
                assert(W:verify() and W._cards[2]._ammo_text==retained)
                for i,card in ipairs(W._cards) do
                    ink(card._ammo_text,a,string.format('%03d',n))
                    ink(card._reserve_text,b,string.format('%03d',math.max(0,t-n)))
                end
            end
            paint(16,5,12,'normal','normal');paint(30,5,12,'low','low');paint(16,5,12,'normal','normal')
            paint(17,4,9,'low','low');paint(17,5,10,'normal','normal');paint(18,5,10,'low','normal')
            paint(16,0,0,'empty','empty');paint(16,9,9,'normal','normal')
            e._alt_ammo=true;paint(16,9,9,'normal','normal')
            e[1]:set_visible(true);e[2]:set_visible(true);paint(16,9,9,'normal','empty')
            paint(16,5,12,'normal','low');paint(16,5,14,'normal','normal')
            retained:set_color(Color(.9,.3,.3));assert(not W:verify());tick();assert(W:verify())
            ink(retained,'normal','005')
        """)

    def test_peer_independent_channels_and_real_selection_change(self):
        peer().execute("""
            check('normal','normal','normal','normal')
            send(2,30,5,12);tick();check('normal','normal','low','low')
            send(1,30,5,12);tick();check('low','low','low','low')
            send(2,16,5,12);tick();check('low','low','normal','normal')
            _inventory._equipped_selection=2;_inventory._equipped_unit=_gunB
            m:_set_teammate_weapon_selected(2,2,'icon');tick();check('normal','normal','low','low')
            e._alt_ammo=true;tick();check('normal','normal','low','low')
            e[2]:set_visible(true);tick();check('normal','low','low','low')
            send(1,16,5,12);tick();check('normal','low','normal','normal')
            e[1]:set_visible(true);tick();check('normal','low','normal','low')
            local item=c._inactive_ammo_text;local calls=item.paints
            tick();assert(item.paints==calls,'unchanged range repaint')
            item:set_text('999/999');assert(not c:verify());tick();check('normal','low','normal','low')
            e._alt_ammo=false;tick();check('normal','normal','normal','normal')
            send(2,19,0,0);send(1,18,0,12);tick()
            ink(c._weapon_text,'empty','000');ink(c._reserve_text,'empty','/000')
            ink(item,'empty','000/012',3);ink(item,'normal','000/012',7)
            send(2,19,5,11);send(1,19,6,11);tick()
            ink(c._weapon_text,'low','005');ink(c._reserve_text,'normal','/006')
            ink(item,'normal','006/005',3);ink(item,'normal','006/005',7)
            pm._turret_for_peer={};send(2,10,0,0);tick()
            ink(c._weapon_text,'normal','---');ink(item,'normal','---/---')
        """)
