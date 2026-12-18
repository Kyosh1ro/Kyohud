"""Bounded provider timings include throttled HUD ticks and native publications."""
import unittest

from test_buff_order_aggregates import make_runtime


class ProviderProbeTests(unittest.TestCase):
    def test_real_hud_callback_counts_stable_and_expiring_frames_only_while_active(self):
        lua = make_runtime()
        from test_hud_residual_probe import INSTALL_REPORT_LOG
        lua.execute('''
            local real_open = io.open
            io.open = function(path, mode)
                if path == ModPath .. 'KYO_RESIDUAL_PERF' then return {close=function() end} end
                if path:find('KYO_',1,true) then return nil end
                return real_open(path, mode)
            end
            dofile(ModPath .. 'lua/hud/runtime.lua')
            io.open = real_open
            local rt, provider = kyohud.hud.runtime, kyohud.hudlist
            local probe = assert(rt._residual_probe)
            kyohud.settings.enable_hud_foundation = true
            managers.player = {player_unit=function() return {} end}
            assert(kyohud:TryRegisterGameInfoBridge())
        ''' + INSTALL_REPORT_LOG + '''
            local tick, reads, reports = Hooks.callbacks.KH_UpdateHUD, 0, log_texts
            os.clock = function() reads = reads + 1; return reads * .001 end
            local t = 100
            TimerManager.game = function() return {time=function() return t end} end
            assert(provider:add_timed_stack('grinder',{t=t,expire_t=107}))
            rt:_residual_tick(t); tick({}, t, .001)
            assert(not probe.active and reads == 0 and #reports == 0)
            t = 105; rt:_residual_tick(t); assert(probe.active)
            tick({}, t, .001)
            assert(provider:add_timed_stack('grinder',{t=t,expire_t=108}))
            t = 107; tick({}, t, .001); assert(provider:get_buff('grinder').stack_count == 1)
            t = 108; tick({}, t, .001); assert(not provider:get_buff('grinder'))
            assert(probe.phases.buff_provider_update and probe.phases.buff_provider_update.count == 3,
                'provider timing missing on throttled HUD ticks')
            assert(probe.phases.buff_notify.count == 3, 'expected addition, partial expiry, final deactivation')
            assert(probe.phases.combat_draw.count == 0 and reads > 0 and #reports == 0)
            t = 125; rt:_residual_tick(t); assert(probe.done and not probe.active)
            assert(#reports == 1 and reports[1]:find('buff_provider_update 3 ',1,true)
                and reports[1]:find('buff_notify 3 ',1,true), 'aggregate timing not reported')
            local stopped = reads
            assert(provider:add_timed_stack('grinder',{t=t,expire_t=126}))
            t = 126; tick({}, t, .001); assert(not provider:get_buff('grinder'))
            assert(stopped == reads and #reports == 1, 'diagnostics did not stop')
        ''')
