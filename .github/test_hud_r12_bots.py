"""AI: the native slot, damage extension, movement and owned card must agree."""
import json
import unittest

from test_hud_crew import _lua, ROOT
from test_hud_crew_online_ammo import RENDER_SETUP


SETUP = RENDER_SETUP + r'''
RequiredScript = 'lib/managers/hudmanagerpd2'
kyohud.settings.enable_hud_foundation=true
kyohud.settings.enable_crew=true
panel_double:set_shape(0,0,1920,1080)
local ui=getmetatable(panel_double).__index
function ui:set_image(path,x,y,w,h) self._tex=path; self._crop={x,y,w,h} end
function ui:texture_name() return self._tex end
function Idstring(path) return path end
DB={has=function(_,kind,path) return kind=='texture' and path~=nil end}
tweak_data=tweak_data or {}
tweak_data.hud_icons={get_icon_data=function(_,id)
    if id=='ai_stopped' then return 'hand',{0,0,16,32} end
    local x=({mugshot_downed=240,mugshot_cuffed=288,mugshot_electrified=336})[id]
    if x then return 'atlas',{x,464,48,48} end
end}
server=true; clock=40; frame=0
Network={is_server=function() return server end}
TimerManager={game=function() return {time=function() return clock end} end}
local old=managers.localization.text
function managers.localization:text(k,...)
    if k=='menu_russian' then return long_name or 'Dallas' end
    return language[k] or old(self,k,...)
end
mgr=managers.hud
function unit_for(idx)
    local rec=managers.criminals:characters()[idx]
    local u={_alive=true}
    local cd={_unit=u, dead=function(self) return self._dead end,
        fatal=function(self) return self._fatal end, bleed_out=function(self) return self._bleed_out end,
        arrested=function(self) return self._arrested_timer end, health_ratio=function() return .42 end}
    local mv={_unit=u,tased=function(self) return self.shock end}
    function u:character_damage() return cd end
    function u:movement() return mv end
    rec.unit=u
    local slot=rec.data.panel_id
    local tm=mgr._teammate_panels[slot]
    tm._id=slot; tm._main_player=false
    tm._panel=tm._panel or panel_double:panel({name='slot'..slot})
    tm._condition_icon=tm._condition_icon or tm._panel:bitmap({name='condition_icon'})
    tm._condition_icon:set_visible(false)
    return u,cd,mv,tm
end
bot,cd,mv,stock=unit_for(3)
other,cd2,mv2,stock2=unit_for(4)
orders=0; sends=0; world={}
function HUDManager:set_ai_stopped(slot, value)
    local tm=self._teammate_panels[slot]
    if not tm or not tm._ai then return end
    orders=orders+1; tm.ordered=value
    if world then world[slot]=value end
end
function order(value)
    if mv._should_stay~=value then
        local prior=mv._should_stay
        mgr:set_ai_stopped(1,value)
        assert(mv._should_stay==prior,'observer wrote to movement')
        mv._should_stay=value
        sends=sends+1
    end
end
stock_writes=0
function HUDManager:set_teammate_condition(slot,kind,text)
    stock_writes=stock_writes+1
    local icon=self._teammate_panels[slot]._condition_icon
    icon:set_visible(kind~='mugshot_normal')
    if icon:visible() then
        local path,rect=tweak_data.hud_icons:get_icon_data(kind)
        if rect then icon:set_image(path,unpack(rect)) end
    end
end
function publish(kind,slot)
    mgr:set_teammate_condition(slot or 1,kind,kind=='mugshot_normal' and '' or 'native caption')
end
'''

SCENE = r'''
A=kyohud.hud.actors; C=kyohud.hud.crew; R=kyohud.hud.runtime
function step(dt)
    frame=frame+dt; R:update(mgr,frame,dt)
end
function mount()
    R:mount(mgr); step(.1)
    card=C._cards[1]; root=card.root
    assert(C:_verify_render() and C._root:visible() and root:visible(),'initial crew')
    assert(card._presented_actor.ai and card._presented_actor.slot==1)
    bottom=C._root:y()+root:y()+card._backdrop:y()+card._backdrop:h()
end
function readable(p)
    assert(p:w()>0 and p:h()>0 and p:parent()==root)
    local bg=card._backdrop
    assert(p:x()>=0 and p:x()+p:w()<=root:w()+.01)
    assert(p:y()>=bg:y() and p:y()+p:h()<=bg:y()+bg:h()+.01,'outside compact body')
    while p and p~=panel_double do
        assert(p:visible() and p:alpha()>0,'hidden leaf or parent'); p=p:parent()
    end
end
function expect(text,crop)
    local name,rank,icon=card._name_text,card._rank_text,card._condition_icon
    assert(card.root==root and card:verify() and C:_verify_render(),'card proof')
    assert(rank:text()==text,'expected '..text..', got '..rank:text())
    readable(name); readable(rank)
    local _,_,w,h=rank:text_rect()
    assert(w<=rank:w()+.001 and h<=rank:h()+.001 and name:text()~='')
    assert(not card._armor_fill:visible() and not card._downs_text:visible())
    assert(not card._status_text:visible() and not card._state_bg:visible() and not card._tile:visible())
    assert(math.abs(bottom-C._root:y()-root:y()-card._backdrop:y()-card._backdrop:h())<.01)
    if crop then
        readable(icon); assert(icon:texture_name()=='atlas' and icon._crop[1]==crop)
        assert(icon:x()+icon:w()<=rank:x() and name:x()+name:w()<=icon:x()+.01)
        local color=rank:color(); assert(color.r>.99 and color.g<.95)
    else assert(not icon:visible()) end
end
'''


def scene(lang='english', before=''):
    vm, ok = _lua(setup=SETUP)
    assert ok
    vm.globals().language = vm.table_from(json.loads((ROOT/'loc'/f'{lang}.json').read_text('utf-8-sig')))
    vm.execute((ROOT/'lua/hud/carry.lua').read_text('utf-8-sig'))
    vm.execute(SCENE + before + '\nmount()')
    return vm


class Conditions(unittest.TestCase):
    def test_host_publication_to_visible_ink_pause_and_revive(self):
        vm = scene()
        vm.execute(r'''
            expect('AI'); cd._bleed_out=true; cd._to_dead_t=51.75
            publish('mugshot_downed')
            assert(A:get_actor(1).condition_icon=='mugshot_downed' and stock_writes==1)
            local s=A:get_crew_snapshot()[1]
            assert(s.condition_icon=='mugshot_downed' and s.condition_text=='native caption','filtered AI')
            expect('DOWN 12',240); step(.01); expect('DOWN 12',240)
            clock=41.4; step(.06); expect('DOWN 11',240)
            cd._to_dead_t=nil; cd._to_dead_remaining_t=10.35
            clock=50; step(.55); expect('DOWN 11',240)
            cd._to_dead_remaining_t=nil; cd._to_dead_t=60.35
            clock=52.5; step(.1); expect('DOWN 8',240)
            cd._bleed_out=nil; cd._to_dead_t=nil; publish('mugshot_normal')
            expect('AI'); step(.1); expect('AI')
            cd._arrested_timer=9.6; publish('mugshot_cuffed'); expect('CUFFED 10',288)
            cd._arrested_timer=6; step(.06); expect('CUFFED 6',288)
            cd._arrested_timer=nil; publish('mugshot_normal'); expect('AI')
            assert(stock_writes==4 and not stock._condition_icon:visible())
        ''')

    def test_husk_load_and_explicit_transitions_with_normal_damage_phase(self):
        vm = scene('french', "server=false; cd._fatal=true; publish('mugshot_downed')")
        vm.execute(r'''
            expect('À TERRE',240); assert(not A:get_crew_snapshot()[1].health)
            cd._fatal=nil; publish('mugshot_normal'); expect('IA')
            publish('mugshot_cuffed'); step(.06); expect('MENOTTÉ',288)
            assert(A:get_crew_snapshot()[1].phase=='normal')
            publish('mugshot_normal'); expect('IA')
            publish('mugshot_electrified'); expect('TASÉ',336)
            cd._bleed_out=true; publish('mugshot_downed'); expect('À TERRE',240)
            cd._bleed_out=nil; publish('mugshot_normal'); expect('IA')
            publish('unrelated'); step(.06); expect('IA')
            assert(stock._condition_icon:visible() and stock._condition_icon:alpha()==1)
        ''')

    def test_current_movement_without_a_new_message_and_retirement(self):
        vm = scene(before="mv.shock=true; long_name=string.rep('Bot',28)")
        vm.execute(r'''
            expect('TASED',336)
            mv.shock=false; step(.06); expect('AI')
            cd._bleed_out=true; step(.06); expect('DOWN',240)
            cd._fatal=true; cd._bleed_out=nil; step(.06); expect('DOWN',240)
            cd._fatal=nil; publish('mugshot_cuffed'); expect('CUFFED',288)
            bot,cd,mv,stock=unit_for(3); step(.55); expect('AI')
            assert(A:get_crew_snapshot()[1].condition_icon~='mugshot_cuffed')
            publish('mugshot_electrified'); expect('TASED',336)
            managers.criminals:characters()[3].taken=false; step(.55)
            assert(not root:visible() or not card._presented_actor or card._presented_actor.slot~=1)
        ''')


class Movement(unittest.TestCase):
    def test_explicit_stop_while_urgent_and_load_without_world_label(self):
        for host in (True, False):
            with self.subTest(host=host):
                vm = scene('french', f'server={str(host).lower()}')
                vm.execute(r'''
                    local function stopped()
                        local hand=card._stop_icon
                        assert(hand and hand:visible(),'missing stay order')
                        readable(hand); assert(hand:texture_name()=='hand' and hand._crop[3]==16)
                        assert(hand:x()+hand:w()<=card._name_text:x())
                        assert(not C._cards[3]._stop_icon:visible())
                    end
                    expect('IA'); order(true); assert(orders==1 and sends==1 and world[1])
                    stopped(); local hand=card._stop_icon
                    order(true); step(.01); stopped(); expect('IA'); assert(orders==1 and sends==1)
                    publish('mugshot_cuffed'); expect('MENOTTÉ',288); stopped()
                    order(false); assert(not hand:visible() and not world[1]); expect('MENOTTÉ',288)
                    assert(sends==2 and orders==2)
                    world=nil; order(true); stopped(); assert(card._stop_icon==hand)
                    publish('mugshot_normal'); expect('IA'); stopped()
                    hand:set_alpha(0); assert(not C:_verify_render()); step(.6); stopped()
                    assert(hand==card._stop_icon and hand:alpha()==1)
                    order(false); step(.06); assert(not hand:visible() and sends==4 and orders==4)
                ''')
        scene(before='world=nil; order(true)').execute(r'''
            assert(card._stop_icon and card._stop_icon:visible(),'missing initial stay order')
            assert(orders==1 and sends==1); step(.7); expect('AI')
            order(false); assert(not card._stop_icon:visible())
        ''')

    def test_missing_hand_keeps_localized_order_separate_from_distress(self):
        vm = scene('french', 'DB.has=function() return false end; order(true)')
        vm.execute(r"""
            assert(card._rank_text:text()=='FIXE IA','order needs a fallback')
            publish('mugshot_downed'); assert(card._rank_text:text()=='FIXE À TERRE')
            readable(card._rank_text); assert(not card._condition_icon:visible())
            order(false); assert(card._rank_text:text()=='À TERRE')
        """)


BAG = r"""
tweak_data.carry={gold={name_id='loot_gold',bag_value=200},tool={name_id='loot_tool'}}
language.loot_gold='Or'; language.loot_tool='Perceuse'
secure_calls,price_calls=0,0
managers.loot={secure=function() secure_calls=secure_calls+1 end,
    get_real_value=function() price_calls=price_calls+1; return 100 end}
function make_bag(id)
    local data={id=id,carry_id=function(self) return self.id end,
        is_linked_to_unit=function(self) return self._linked_to or false end}
    local u={_alive=true,carry_data=function(self)
        assert(self._alive); return data
    end}
    data._unit=u
    function data:link_to(next_owner)
        if self._linked_to then self._linked_to:movement():set_carrying_bag(nil) end
        self._linked_to=next_owner; next_owner:movement():set_carrying_bag(u)
    end
    function data:unlink()
        self._linked_to:movement():set_carrying_bag(nil); self._linked_to=nil
    end
    return u
end
for _,m in ipairs({mv,mv2}) do
    function m:carrying_bag() return self._carry_unit~=nil end
    function m:set_carrying_bag(u) self._carry_unit=u end
    function m:carry_id() return self._carry_unit:carry_data():carry_id() end
end
function receive(u,bag,sender)
    if sender~=current then return end
    if alive(u) and alive(bag) and u:movement() and bag:carry_data() then
        u:movement():set_carrying_bag(bag); bag:carry_data():link_to(u)
    end
end
current={}; bag=make_bag('gold')
function badge(which,text)
    local c=C._cards[which]; local b=c._carry_badge
    assert(secure_calls==0 and price_calls==0)
    if not text then assert(not b or not b.root:visible(),'stale bag'); return end
    assert(b and b.root:visible(),'missing AI carry')
    assert(b.root:parent()==c.root and c.root:visible() and C._root:visible() and c:verify())
    assert(b.label:text()==text,b.label:text())
    assert(b.label:visible() and b.label:alpha()>0 and b.icon:visible() and b.icon:alpha()>0)
    assert(b.root:y()+b.root:h()<=c._backdrop:y()+.01 and b.root:x()>=0 and b.root:x()+b.root:w()<=c.root:w()+.01)
    local _,_,w,h=b.label:text_rect(); assert(w<=b.label:w()+.01 and h<=b.label:h()+.01)
end
"""


class Transport(unittest.TestCase):
    def test_bag_tracks_both_ends_of_link_with_distress_and_order(self):
        for host in (False, True):
            with self.subTest(host=host):
                vm = scene('french', BAG + f'server={str(host).lower()}')
                vm.execute(r"""
                    local foot=bottom
                    receive(bot,bag,{}); step(.06); badge(1,nil); assert(not mv:carrying_bag())
                    receive(bot,bag,current); step(.06)
                    assert(mv:carrying_bag() and mv:carry_id()=='gold'); badge(1,'Porte : Or')
                    local saved=card._carry_badge.root
                    order(true); publish('mugshot_cuffed'); step(.1); expect('MENOTTÉ',288)
                    assert(card._stop_icon:visible() and card._carry_badge.root==saved)
                    assert(math.abs(foot-C._root:y()-root:y()-card._backdrop:y()-card._backdrop:h())<.01)
                    badge(1,'Porte : Or'); badge(3,nil)
                    bag:carry_data():link_to(other); step(.06); badge(3,'Porte : Or'); badge(1,nil)
                    mv._carry_unit=bag; step(.06); badge(1,nil); badge(3,'Porte : Or')
                    bag:carry_data():unlink(); step(.06); badge(3,nil); badge(1,nil)
                    local tool=make_bag('tool'); receive(bot,tool,current); step(.06); badge(1,'Porte : Perceuse')
                    tool._alive=false; step(.06); badge(1,nil)
                    receive(bot,bag,current); step(.06); badge(1,'Porte : Or')
                    bot._alive=false; step(.06); badge(1,nil)
                """)

    def test_already_carried_when_mounting_and_retained_primitives(self):
        vm = scene('french', BAG + 'receive(bot,bag,current)')
        vm.execute(r"""
            badge(1,'Porte : Or'); local b=card._carry_badge
            b.label:set_text('wrong'); assert(not card:verify(),'bag outside certificate')
            step(.06); badge(1,'Porte : Or'); assert(card._carry_badge==b)
            b.icon:set_alpha(0); assert(not card:verify()); step(.06); badge(1,'Porte : Or')
            bag:carry_data():unlink(); step(.06); badge(1,nil)
            assert(card._carry_h==0 and root:y()+card._backdrop:y()+card._backdrop:h()>0)
        """)
