"""Same-lookup H5 ancestry readback under the real LuaJIT runtime."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_native_damage_feedback import _SETUP


class H5VerifiedLookupCostTests(unittest.TestCase):
    def setUp(self):
        self.lua = _local_runtime()
        self.lua.execute(_SETUP)
        self.lua.execute(r'''
            assert(_FBROOT and _FBROOT:visible())
            assert(_DMG:visible() == false)
            assert(R._h5_groups.local_p_damage)
        ''')

    def test_damage_feedback_reads_each_live_parent_once(self):
        self.lua.execute(r'''
            local sync = R._sync_damage_feedback
            local verified_lookup
            for i = 1, 128 do
                local name, value = debug.getupvalue(sync, i)
                if not name then break end
                if name == "h5_child_verified" then verified_lookup = value; break end
            end
            assert(type(verified_lookup) == "function")
            local getter = getmetatable(_DMG).__index.parent
            assert(type(getter) == "function")
            local function measure(t, dt, expect_ordinary)
                local counts = {[_LOCAL_PLAYER] = 0, [_LOCAL_RADIAL] = 0, [_DMG] = 0}
                local function observe()
                    if debug.getinfo(2, "f").func ~= getter then return end
                    local _, obj = debug.getlocal(2, 1)
                    if counts[obj] == nil then return end
                    local lookup_seen = false
                    for i = 3, 32 do
                        local frame = debug.getinfo(i, "f")
                        if not frame then return end
                        if frame.func == verified_lookup then lookup_seen = true end
                        if frame.func == sync then
                            if lookup_seen then counts[obj] = counts[obj] + 1 end
                            return
                        end
                    end
                end
                local was_on = jit.status()
                jit.off(); jit.flush()
                debug.sethook(observe, "c")
                local ok, err = pcall(R.update, R, mgr, t, dt)
                debug.sethook()
                if was_on then jit.on() end
                assert(ok, err)
                assert(P._update_ran_now == expect_ordinary)
                assert(_DMG:visible() == false and R._h5_groups.local_p_damage)
                return {counts[_LOCAL_PLAYER], counts[_LOCAL_RADIAL], counts[_DMG]}
            end
            ordinary = measure(1.26, .06, true)
            throttled = measure(1.27, .01, false)
        ''')
        g = self.lua.globals()
        for phase in ('ordinary', 'throttled'):
            with self.subTest(phase=phase):
                self.assertEqual(list(g[phase].values()), [1, 1, 1],
                                 'player, radial and indicator each need one fresh parent read')

    def test_wrong_indicator_parent_releases_and_recovers_same_feedback(self):
        self.lua.execute(r'''
            local owner = R._h5_groups.local_p_damage.owner
            local function lease_count()
                local count = 0
                for _, e in ipairs(_NV._entries) do
                    if e.owner == owner and e.object == _DMG and e.property == "visible" then
                        count = count + 1
                    end
                end
                return count
            end
            local native_parent = _DMG:parent()
            assert(native_parent == _LOCAL_RADIAL and lease_count() == 1)
            _DMG._parent = _LOCAL_PLAYER
            assert(_DMG:parent() ~= native_parent and native_parent:child("damage_indicator") == _DMG)
            R:update(mgr, 1.21, .01)
            assert(P._update_ran_now == false)
            assert(lease_count() == 0 and R._h5_groups.local_p_damage == nil)
            assert(_DMG:visible() == true and _FBROOT:visible() == false)
            _DMG._parent = native_parent
            R:update(mgr, 1.22, .01)
            assert(P._update_ran_now == false)
            assert(lease_count() == 1 and _DMG:visible() == false)
            assert(P._damage_feedback.root == _FBROOT and _FBROOT:visible() == true)
        ''')


if __name__ == '__main__':
    unittest.main()
