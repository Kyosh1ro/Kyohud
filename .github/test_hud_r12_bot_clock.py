"""The revive interaction owns a clock even on a Husk without a damage deadline."""
import os
import unittest

from test_hud_r12_bots import scene
from test_hud_r12_side_effects import methods


def bot_clock(host, freeing):
    vm = scene(before=f'server={str(host).lower()}\n' + '''
        team=panel_double:panel({name='teammates_panel',w=1920,h=90})
        stock._panel=team:panel({name='1',w=268,h=84})
        stock._condition_icon=stock._panel:bitmap({name='condition_icon'})
        stock._condition_icon:set_visible(false)
    ''')
    vm.globals().freeing = freeing
    vm.execute('''
        HUDTeammate={}; TeamAIDamage={}; HuskTeamAIDamage={}; HuskTeamAIMovement={}
        ReviveInteractionExt={super={set_active=function(self,on) self._active=on end}}
        is_win32=true
    ''')
    for path, cls, names in (
        ('units/interactions/interactionext', 'ReviveInteractionExt', 'set_active set_waypoint_paused'),
        ('units/player_team/teamaidamage', 'TeamAIDamage', 'down_time _check_bleed_out on_arrested'),
        ('units/player_team/huskteamaidamage', 'HuskTeamAIDamage', '_on_bleedout'),
        ('units/player_team/huskteamaimovement', 'HuskTeamAIMovement', 'sync_arrested'),
        ('managers/hudmanager', 'HUDManager', '_get_mugshot_data _set_mugshot_state '
         'set_mugshot_downed set_mugshot_cuffed set_mugshot_normal'),
        ('managers/hudmanagerpd2', 'HUDManager', 'start_teammate_timer pause_teammate_timer '
         'stop_teammate_timer is_teammate_timer_running'),
        ('managers/hud/hudteammate', 'HUDTeammate', 'start_timer stop_timer set_pause_timer '
         'is_timer_running _animate_timer _animate_timer_flash'),
    ):
        vm.execute(methods(path + '.lua', *(cls + ':' + name for name in names.split())))
    vm.execute('''
        local color=Color
        Color=setmetatable({white=color(1,1,1,1)}, {__call=function(_,...)return color(...)end})
        math.lerp=function(a,b,t) return a+(b-a)*t end
        local sin=math.sin;math.sin=function(degrees) return sin(math.rad(degrees)) end
        tweak_data.hud_players={timer_size=30,timer_flash_size=50}
        tweak_data.character={bot={damage={DOWNED_TIME=12,ARRESTED_TIME=15}}}
        local b={_tweak_table='bot',nick_name=function()return 'AI' end,set_slot=function()end}
        function bot:base() return b end
        function bot:key() return 7 end
        function bot:unit_data() return {mugshot_id=91} end
        function bot:sound() return {say=function()end} end
        function bot:interaction() return interaction end
        function mv:get_location_id() return nil end
        function mv:carrying_bag() return false end
        function cd:_do_crew_ai_flashbang() end
        function cd:stop_bleedout() end
        cd._health=0;cd._char_dmg_tweak=tweak_data.character.bot.damage
        setmetatable(cd,{__index=server and TeamAIDamage or HuskTeamAIDamage})
        setmetatable(stock,{__index=HUDTeammate})
        interaction=setmetatable({_unit=bot,_wp_id='wp',set_tweak_data=function(self,k)self.tweak_data=k end},
                                 {__index=ReviveInteractionExt})
        local noop=function() end
        managers.hint={show_hint=noop};managers.achievment={set_script_data=noop}
        managers.enemy={add_delayed_clbk=noop}
        managers.groupai={state=function() return {on_criminal_disabled=noop,report_criminal_downed=noop} end}
        local chars=managers.criminals
        function chars:has_character_by_unit(u) return u==bot end
        function chars:character_data_by_unit(u) assert(u==bot);return self:characters()[3].data end
        function chars:character_data_by_name(n) assert(n=='bot');return self:character_data_by_unit(bot) end
        mgr._hud={mugshots={{id=91,character_name_id='bot'}}}
        function mgr:exists(k) return k=='guis/player_hud' end
        function mgr:add_waypoint(k,wp) assert(k=='wp' and wp.unit==bot);duration=wp.timer end
        function mgr:remove_waypoint(k) assert(k=='wp');duration=nil end
        function mgr:set_waypoint_timer_pause(k,pause) assert(k=='wp') end
        function callback(owner,receiver,key) return function(...) return receiver[key](receiver,...) end end
        timer=stock._panel:text({name='condition_timer',text='000',w=52,h=52,font_size=30})
        timer:set_visible(false);timer:set_alpha(.76)
        function timer:stop() running=nil;flash=nil end
        function timer:animate(fn)
            local co=coroutine.wrap(fn);co(self)
            if running then flash=co else running=co end
        end
        function advance(dt)
            clock=clock+dt
            if server and freeing then cd._arrested_timer=cd._arrested_timer-dt end
            running(dt);step(.06)
        end
        function check(text)
            assert(mgr:is_teammate_timer_running(1) and timer:visible() and timer:alpha()==.76)
            assert(timer:parent()==stock._panel and stock._panel:visible() and stock._panel:alpha()>0)
            assert(stock._panel:parent()==team and team:parent()==panel_double and team:visible() and team:alpha()>0)
            assert(timer:text()==text and timer:w()>0 and timer:h()>0,timer:text())
            assert(not (R._h5_groups and R._h5_groups.crew_clock_1),'AI timer is not an authorized lease')
        end
        function begin()
            expect('AI')
            if freeing then
                if server then
                    cd:on_arrested();interaction:set_tweak_data('free');interaction:set_active(true,false)
                else HuskTeamAIMovement.sync_arrested(mv) end
            elseif server then cd:_check_bleed_out() else cd:_on_bleedout() end
            assert(duration==(freeing and 15 or 12) and running and stock_writes==1)
            assert((cd._to_dead_t~=nil)==(server and not freeing))
        end
        function finish()
            interaction:set_active(false,false);cd._bleed_out=nil;cd._to_dead_t=nil;cd._arrested_timer=nil
            mgr:set_mugshot_normal(91);step(.06);expect('AI')
            assert(not duration and not running and not mgr:is_teammate_timer_running(1))
            assert(timer:alpha()==.76 and stock_writes==2)
        end
    ''')
    return vm


@unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA'), 'PAYDAY 2 sources')
class NativeBotClock(unittest.TestCase):
    def test_single_visible_countdown_on_both_roles_including_pause_flash_and_release(self):
        for host in (False, True):
            for freeing in (False, True):
                with self.subTest(host=host, freeing=freeing):
                    bot_clock(host, freeing).execute('''
                        begin();local function one(text)
                            check(text);expect(freeing and 'CUFFED' or 'DOWN',freeing and 288 or 240)
                        end
                        assert(timer:text()=='000')
                        if server then expect(freeing and 'CUFFED 15' or 'DOWN 12',freeing and 288 or 240) end
                        running(.01);step(.01);one(freeing and '15' or '12')
                        advance(.1);one(freeing and '15' or '12')
                        interaction:set_waypoint_paused(true);running(1);step(.01);one(freeing and '15' or '12')
                        interaction:set_waypoint_paused(false);advance(freeing and 5.6 or 2.6);one('09')
                        assert(flash);flash(.1);step(.01);one('09');assert(timer:font_size()>30)
                        flash(.4);step(.06);one('09');assert(timer:font_size()==30)
                        finish()
                    ''')

    def test_unreadable_or_unrelated_clock_does_not_replace_a_known_deadline(self):
        bot_clock(True, False).execute('''
            begin();advance(.1);check('12');expect('DOWN',240)
            local function lose() step(.01);expect('DOWN 12',240) end
            local function regain() step(.01);check('12');expect('DOWN',240) end
            team:set_alpha(0);lose();team:set_alpha(1);regain()
            stock._panel:set_visible(false);lose();stock._panel:set_visible(true);regain()
            timer:set_shape(0,0,1,52);lose();timer:set_shape(0,0,52,52);regain()
            local measure=timer.text_rect
            function timer:text_rect() error('unreadable') end
            lose();timer.text_rect=measure;regain()
            local id=stock._id;stock._id=2;lose();stock._id=id;regain()
            local t=stock._timer;stock._timer=45;timer:set_text('45');lose()
            stock._timer=t;timer:set_text('12');regain()
            finish()
        ''')

    def test_host_deadline_returns_when_stock_ink_disappears_or_stops(self):
        bot_clock(True, False).execute('''
            begin();advance(.1);check('12');expect('DOWN',240)
            timer:set_alpha(0);step(.06);expect('DOWN 12',240)
            timer:set_alpha(.76);step(.06);check('12');expect('DOWN',240)
            timer:set_text('99');step(.06);expect('DOWN 12',240)
            advance(.8);check('11');expect('DOWN',240)
            mgr:stop_teammate_timer(1);step(.06);expect('DOWN 12',240)
            finish()
        ''')
