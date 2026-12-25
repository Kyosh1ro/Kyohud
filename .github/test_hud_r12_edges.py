"""Cases that cannot be inferred from the same panel on another owner."""
import os
import unittest

from lupa.luajit21 import LuaRuntime

from test_hud_crew_transient import mounted
from test_hud_r12_ammo import peer
from test_hud_r12_bots import BAG, scene
from test_hud_r12_side_effects import methods
from test_hud_r12_stock import STOCK, remote


class PublishedValues(unittest.TestCase):
    def test_client_joins_with_both_stay_and_link_already_published(self):
        vm = scene('french', BAG + 'server=false;world=nil;order(true);receive(bot,bag,current)')
        vm.execute('''
            local hand,slot=card._stop_icon,card._carry_badge
            function both()
                expect('IA');readable(hand);badge(1,'Porte : Or');badge(3,nil)
                assert(card._stop_icon==hand and card._carry_badge==slot)
                assert(orders==1 and sends==1 and hand:texture_name()=='hand')
            end
            both();step(.005);both();step(.06);both()
            bag:carry_data():unlink();step(.06);badge(1,nil);readable(hand)
            order(false);step(.01);assert(not hand:visible());expect('IA')
            step(.65);badge(1,nil);assert(not hand:visible() and sends==2)
        ''')

    def test_ai_custody_is_not_a_human_armor_or_clock_publication(self):
        for host in (False, True):
            with self.subTest(host=host):
                vm = scene(before=f'server={str(host).lower()}')
                vm.execute('''
                    local function compact()
                        expect('AI')
                        assert(not card._ar_bg:visible() and not card._armor_text:visible())
                        assert(not card._armor_fill:visible() and not card._status_text:visible())
                    end
                    compact();publish('mugshot_in_custody');step(.01);compact()
                    assert(stock._condition_icon:visible() and stock._condition_icon:alpha()==1)
                    step(.6);compact();publish('mugshot_normal');step(.06);compact()
                    assert(not stock._condition_icon:visible() and stock_writes==2)
                ''')

    def test_same_remote_reserve_empty_half_and_one_above(self):
        peer().execute('''
            local item,active=c._inactive_ammo_text,c._reserve_text
            local function stage(total,level)
                send(1,17,6,total);send(2,17,6,total);tick()
                assert(C:_verify_render() and active==c._reserve_text and item==c._inactive_ammo_text)
                local reserve=string.format('%03d',total-6)
                ink(c._weapon_text,'normal','006');ink(active,level,'/'..reserve)
                ink(item,'normal','006/'..reserve,3);ink(item,level,'006/'..reserve,7)
            end
            e._alt_ammo=true;stage(15,'normal')
            e[1]:set_visible(true);e[2]:set_visible(true)
            stage(15,'low');stage(16,'normal');stage(15,'low');stage(6,'empty')
            e._alt_ammo=false;stage(6,'low');stage(15,'normal')
        ''')


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA'), 'PAYDAY 2 sources')
class ProducerBoundaries(unittest.TestCase):
    def test_server_nested_pause_restores_one_deadline_not_two(self):
        vm = scene()
        vm.execute('PlayerDamage={};TeamAIDamage={}')
        vm.execute(methods('units/beings/player/playerdamage.lua', 'PlayerDamage:set_peer_paused_counter'))
        vm.execute(methods('units/player_team/teamaidamage.lua', 'TeamAIDamage:pause_bleed_out',
                           'TeamAIDamage:unpause_bleed_out'))
        vm.execute('''
            local removes,adds=0,0
            function bot:key() return 7 end
            function callback(owner,receiver,key)
                assert(owner==cd and receiver==cd and key=='clbk_exit_to_dead')
                return function() error('deadline ran during pause') end
            end
            managers.enemy={remove_delayed_clbk=function(_,id)
                assert(id=='active');removes=removes+1 end,
                add_delayed_clbk=function(_,id,cb,deadline)
                    assert(type(cb)=='function' and deadline==65.75);adds=adds+1 end}
            cd._bleed_out_paused_count=0;cd._bleed_out=true;cd._to_dead_clbk_id='active'
            cd._to_dead_t=51.75;publish('mugshot_downed');expect('DOWN 12',240)
            clock=42;TeamAIDamage.pause_bleed_out(cd,2);step(.06);expect('DOWN 10',240)
            clock=44;TeamAIDamage.pause_bleed_out(cd,3);step(.01);expect('DOWN 10',240)
            clock=55;TeamAIDamage.unpause_bleed_out(cd,2);step(.6);expect('DOWN 10',240)
            assert(removes==1 and adds==0 and not cd._to_dead_t)
            clock=56;TeamAIDamage.unpause_bleed_out(cd,3);step(.06);expect('DOWN 10',240)
            assert(removes==1 and adds==1 and not cd._paused_counter_name_by_peer_map)
            clock=58;step(.06);expect('DOWN 8',240)
            cd._bleed_out=nil;cd._to_dead_t=nil;publish('mugshot_normal');expect('AI')
        ''')

    def test_husk_pause_is_a_request_not_locally_available_seconds(self):
        vm = scene(before='server=false')
        vm.execute('HuskTeamAIDamage={}')
        vm.execute(methods('units/player_team/huskteamaidamage.lua', 'HuskTeamAIDamage:pause_bleed_out',
                           'HuskTeamAIDamage:unpause_bleed_out'))
        vm.execute('''
            local messages={}
            function bot:network() return self end
            function bot:id() return 7 end
            function bot:send_to_host(msg) table.insert(messages,msg) end
            cd._bleed_out=true;publish('mugshot_downed');expect('DOWN',240)
            for i=1,2 do HuskTeamAIDamage.pause_bleed_out(cd);step(.01);expect('DOWN',240) end
            for i=1,2 do HuskTeamAIDamage.unpause_bleed_out(cd);step(.6);expect('DOWN',240) end
            assert(table.concat(messages,',')=='pause_bleed_out,pause_bleed_out,unpause_bleed_out,unpause_bleed_out')
            assert(not A:get_crew_snapshot()[1].bot_seconds and not cd._to_dead_t)
            cd._bleed_out=nil;publish('mugshot_normal');expect('AI')
        ''')

    def test_remote_nested_pause_freezes_actual_stock_coroutine(self):
        vm = mounted()
        vm.execute(methods('managers/hud/hudteammate.lua', 'HUDTeammate:set_pause_timer',
                           'HUDTeammate:_animate_timer'))
        vm.execute('''
            math.round=math.round or function(n) return math.floor(n+.5) end
            start();condition('mugshot_downed','Down','24');entry._timer_paused=0
            local resume=coroutine.wrap(HUDTeammate._animate_timer);resume(entry)
            local function check(t,value)
                update(t);assert(C:_verify_render() and clock:visible() and clock:alpha()==0)
                assert(clock:text()==value and card._status_text:visible())
                assert(card._status_text:text():find(value,1,true))
            end
            check(2.3,'24');local pause=HUDTeammate.set_pause_timer
            pause(entry,true);pause(entry,true);resume(1);check(3.3,'24')
            pause(entry,false);resume(1);check(4.3,'24')
            pause(entry,false);resume(1);check(5.3,'23')
            condition('mugshot_normal','');update(5.4)
            assert(not clock:visible() and clock:alpha()==.76 and not card._condition_icon:visible())
        ''')

    def test_legacy_location_and_mugshot_relays_have_no_output(self):
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.execute('HUDManager={}')
        vm.execute(methods('managers/hudmanager.lua', 'HUDManager:set_mugshot_damage_taken',
                           'HUDManager:set_mugshot_talk', 'HUDManager:set_mugshot_voice'))
        vm.execute(methods('managers/hudmanagerpd2.lua', 'HUDManager:set_player_location'))
        vm.execute('''
            local receiver=setmetatable({},{__index=error,__newindex=error})
            local count=0
            for _,method in pairs(HUDManager) do
                assert(select('#',method(receiver,nil,false))==0)
                assert(select('#',method(receiver,4,true))==0)
                count=count+1
            end
            assert(count==4 and not next(receiver))
        ''')

    @unittest.skipUnless(STOCK, 'SuperBLT and PAYDAY 2 sources')
    def test_remote_grenade_flash_stays_native_next_to_the_live_stock(self):
        vm = remote()
        vm.execute('''
            local p=stocks[3].panel
            local mirror=p:bitmap({name='grenades_icon_ghost'})
            local icon=stocks[3].icon
            local launches,stops=0,0
            local animate
            for _,leaf in ipairs({icon,radial,ghost,mirror}) do
                function leaf:size() return self:w(),self:h() end
                function leaf:center() return self:x()+self:w()/2,self:y()+self:h()/2 end
                function leaf:set_size(w,h) self:set_shape(self:x(),self:y(),w,h) end
                function leaf:set_center(x,y) self:set_shape(x-self:w()/2,y-self:h()/2,self:size()) end
            end
            ghost:set_visible(false);mirror:set_visible(false)
            function p:stop() stops=stops+1 end
            function p:animate(fn) launches=launches+1;animate=coroutine.wrap(fn);animate() end
            function over(duration,cb)
                assert(duration==.6);cb(0);cb(coroutine.yield());cb(coroutine.yield())
            end
            local function same_center(a,b)
                local x,y=a:center();local u,v=b:center();return x==u and y==v
            end
            local spec=tweak_data.blackmarket.projectiles.smoke_screen_grenade
            spec.base_cooldown=nil;send(3,0);send(3,1);assert(launches==0)
            spec.base_cooldown=10;send(3,1);send(3,0);assert(launches==0)
            send(3,1,'invalid');assert(launches==0);check_stock(3,'0','invalid')
            send(3,1);assert(launches==1 and stops==1)
            assert(exposed(ghost) and exposed(mirror));check_stock(3,'1','begin')
            animate(.5);tick(.005);check_stock(3,'1','middle')
            assert(ghost:color().a==.5 and mirror:color().a==.5)
            assert(ghost:w()==radial:w()*1.5 and mirror:w()==icon:w()*1.5)
            assert(same_center(ghost,radial) and same_center(mirror,icon))
            animate(1);tick(.065);check_stock(3,'1','end')
            assert(not ghost:visible() and not mirror:visible() and C:_verify_render())
            assert(ghost:w()==radial:w() and mirror:w()==icon:w())
            assert(same_center(ghost,radial) and same_center(mirror,icon))
            send(3,1);tick(.7);assert(launches==1 and stops==1)
        ''')
