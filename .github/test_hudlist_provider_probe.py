"""Provider ticks and notifications must run independently of HUD draws."""
import unittest

from test_buff_order_aggregates import make_runtime


class ProviderUpdateTests(unittest.TestCase):
    def test_real_hud_callback_keeps_expiry_live_between_draws(self):
        make_runtime().execute('''
            local provider = kyohud.hudlist
            kyohud.settings.enable_hud_foundation = true
            managers.player = {player_unit=function() return {} end}
            assert(kyohud:TryRegisterGameInfoBridge())
            local tick, t = Hooks.callbacks.KH_UpdateHUD, 100
            TimerManager.game = function() return {time=function() return t end} end
            assert(provider:add_timed_stack('grinder',{t=t,expire_t=107}))
            tick({},t,.001)
            local update, notify, draw = provider.update, provider._notify, kyohud.draw
            local updates, draws, events = 0, 0, {}
            provider.update = function(...)
                updates = updates + 1; return update(...)
            end
            provider._notify = function(self,source,event,id,...)
                if source=='buff' and id=='grinder' then events[#events+1]=event end
                return notify(self,source,event,id,...)
            end
            kyohud.draw = function(...)
                draws = draws + 1; return draw(...)
            end
            t=105; tick({},t,.001)
            assert(updates==1 and #events==0)
            assert(provider:add_timed_stack('grinder',{t=t,expire_t=108}))
            assert(provider:get_buff('grinder').stack_count==2)
            t=107; tick({},t,.001); assert(provider:get_buff('grinder').stack_count==1)
            t=108; tick({},t,.001); assert(not provider:get_buff('grinder'))
            assert(updates==3 and draws==0)
            assert(table.concat(events,',')=='set_stack_count,set_stack_count,deactivate')
            t=125; assert(provider:add_timed_stack('grinder',{t=t,expire_t=126}))
            t=126; tick({},t,.001); assert(not provider:get_buff('grinder'))
            assert(updates==4 and draws==0 and events[#events]=='deactivate')
        ''')
