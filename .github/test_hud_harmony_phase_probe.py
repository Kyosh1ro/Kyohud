"""Harmony coordination order and online combat panel recovery."""
import unittest

from test_hud_crew_online_disappearance import _online_disappearance_runtime
from test_hud_local_h5_lifecycle import _local_runtime


class HarmonyDispatchTests(unittest.TestCase):
    def test_harmony_scopes_run_through_ordinary_and_throttled_updates(self):
        _local_runtime().execute('''
            local sequence = {
                '_sync_delayed_replacement', '_apply_native_priority',
                '_delayed_replacement_post_priority', '_coordinate_h5_native_duplicates'
            }
            local methods = {}
            for i, name in ipairs(sequence) do methods[assert(R[name])] = name end
            local enabled = jit.status()
            jit.off(); jit.flush()
            local function step(t, dt, presented)
                local seen = {}
                debug.sethook(function()
                    local name = methods[debug.getinfo(2, 'f').func]
                    if name then seen[#seen+1] = name end
                end, 'c')
                R:update(mgr, t, dt)
                debug.sethook()
                assert(table.concat(seen, ',') == table.concat(sequence, ','), table.concat(seen, ','))
                assert(P._update_ran_now == presented and C._update_ran_now == presented)
                assert(P:verify() and C:_verify_render() and W:verify())
            end
            for i = 1, 6 do
                local t = 1.1 + i * .1
                step(t, .09, true)
                step(t + .01, .01, false)
            end
            if enabled then jit.on() end
        ''')

    def test_online_draw_retains_panel_and_propagates_panel_errors(self):
        _online_disappearance_runtime(1920, 1080).execute('''
            kyohud.settings.enable_buffs = true
            kyohud.settings.enable_killfeed = false
            kyohud._gameinfo_bridge_active = true
            kyohud.is_buff_visible = function(_, id) return id == 'test' end
            kyohud._buffs.test = {
                id = 'test', icon = {texture = 'guis/textures/pd2/hud_timer'},
                color = Color.white, start_t = 0, duration = 30, t_end = 30,
            }
            local panel = assert(kyohud._panel)
            assert(alive(panel))
            local function draw()
                kyohud:draw()
                assert(kyohud._panel == panel and next(panel._children) ~= nil)
            end
            draw()
            local original = rawget(panel, 'clear')
            panel.clear = function() error('kyohud_positive_draw_clear_failure') end
            local ok, err = pcall(kyohud.draw, kyohud)
            panel.clear = original
            assert(not ok and tostring(err):find('kyohud_positive_draw_clear_failure', 1, true))
            draw()
        ''')
