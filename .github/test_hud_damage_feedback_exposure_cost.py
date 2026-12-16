"""Bound the real damage-feedback exposure pass without relaxing native fallback."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_native_damage_feedback import _SETUP


class DamageFeedbackExposureCostTests(unittest.TestCase):
    def setUp(self):
        self.lua = _local_runtime()
        self.lua.execute(_SETUP + r'''
            for _, entry in pairs(mgr._teammate_panels) do
                if entry._panel and entry._panel:child("player") == _LOCAL_PLAYER then
                    _DF_ENTRY = entry
                end
            end
            assert(_DF_ENTRY and _DF_ENTRY._panel:parent() == panel_double)
            function _df_held()
                return _DMG:visible() == false and R._h5_groups.local_p_damage ~= nil
                    and P._damage_feedback.root == _FBROOT and _FBROOT:visible() == true
            end
            assert(_df_held())
        ''')

    def test_exposure_checks_each_live_node_once_on_normal_and_throttled_updates(self):
        self.lua.execute(r'''
            local sync = R._sync_damage_feedback
            local scopes = {}
            for n = 1, 200 do
                local name, func = debug.getupvalue(sync, n)
                if name == nil then break end
                if name == "_effective_visible" or name == "_effective_alpha"
                    or name == "df_native_exposed" then
                    scopes[func] = true
                end
            end
            assert(next(scopes))
            local nodes = {_LOCAL_RADIAL, _LOCAL_PLAYER, _DF_ENTRY._panel, panel_double}
            local function measure(t, dt, ordinary)
                local counts = {}
                for _, object in ipairs(nodes) do counts[object] = 0 end
                local function observe()
                    if debug.getinfo(2, "f").func ~= alive then return end
                    local _, object = debug.getlocal(2, 1)
                    if counts[object] == nil then return end
                    local in_exposure = false
                    for index = 3, 32 do
                        local frame = debug.getinfo(index, "f")
                        if not frame then return end
                        if scopes[frame.func] then in_exposure = true end
                        if frame.func == sync then
                            if in_exposure then counts[object] = counts[object] + 1 end
                            return
                        end
                    end
                end
                local was_on = jit.status()
                jit.off(); jit.flush(); debug.sethook(observe, "c")
                local ok, err = pcall(R.update, R, mgr, t, dt)
                debug.sethook()
                if was_on then jit.on() end
                assert(ok, err)
                assert(P._update_ran_now == ordinary and _df_held())
                local result = {}
                for i, object in ipairs(nodes) do result[i] = counts[object] end
                return result
            end
            ordinary = measure(1.26, .06, true)
            throttled = measure(1.27, .01, false)
        ''')
        for phase in ('ordinary', 'throttled'):
            with self.subTest(phase=phase):
                self.assertEqual(list(self.lua.globals()[phase].values()), [1, 1, 1, 1],
                                 'one live check for each node of the exposure chain')

    def test_deep_ancestor_guard_releases_and_recovers_the_same_feedback(self):
        self.lua.execute(r'''
            local nodes = {}
            for i = 2, 7 do
                nodes[i] = {
                    _alive = true, shown = true, opacity = 1,
                    visible = function(o) return o.shown end,
                    alpha = function(o) return o.opacity end,
                    parent = function() return nodes[i + 1] end,
                }
            end
            panel_double.parent = function() return nodes[2] end
            local function sync()
                local handled = {}
                R:_sync_damage_feedback(true, true, mgr, _DF_ENTRY, handled)
                assert(handled.local_p_damage == true)
            end
            local function reject_and_recover(mutate, restore)
                assert(_df_held())
                mutate(); sync()
                assert(_DMG:visible() and not _FBROOT:visible() and not R._h5_groups.local_p_damage)
                restore(); sync()
                assert(_df_held())
            end
            nodes[7].shown = false -- outside the original six-hop window from entry
            sync(); assert(_df_held())
            reject_and_recover(function() nodes[6].shown = false end, function() nodes[6].shown = true end)
            reject_and_recover(function() nodes[6]._alive = false end, function() nodes[6]._alive = true end)
            reject_and_recover(function() nodes[6].opacity = 0 / 0 end, function() nodes[6].opacity = 1 end)
            local original_parent = nodes[5].parent
            reject_and_recover(function() nodes[5].parent = function() error("unreadable parent") end end,
                function() nodes[5].parent = original_parent end)
            local original_alpha = _LOCAL_RADIAL.alpha
            _LOCAL_RADIAL.alpha = function() return 1e-250 end
            nodes[2].opacity = 1e-200 -- only the radial product underflows
            sync(); assert(_DMG:visible() and not _FBROOT:visible() and not R._h5_groups.local_p_damage)
            _LOCAL_RADIAL.alpha = original_alpha
            nodes[2].opacity = 1
            sync(); assert(_df_held())
        ''')


if __name__ == '__main__':
    unittest.main()
