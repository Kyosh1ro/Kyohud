import unittest

from test_hud_mission import _lua
from test_hud_mission_phase_probe import INSTALL_DISPATCH, MOUNT_CERTIFY

GEO_LUA = """
local M = kyohud.hud.mission
kyohud.settings.enable_objectives = false
local insts = { M._root_panel, M._timer_prim, M._title_prim, M._bags_prim, M._bags_label_prim }
local fault = nil
local counts = {}
for i = 1, 20 do counts[i] = 0 end
for ii = 1, 5 do
  local inst = insts[ii]
  local names = { "x", "y", "w", "h" }
  for gi = 1, 4 do
    local idx = (ii - 1) * 4 + gi
    local g = names[gi]
    local orig = inst[g]
    inst[g] = function(self)
      counts[idx] = counts[idx] + 1
      local base = orig
      if type(orig) == "function" then base = orig(self) end
      if fault == inst and g == "x" then return base + 3 end
      return base
    end
  end
end
geo_verify_ok = (M:_verify_render() and true or false)
geo_timer_alpha = managers.hud._hud_heist_timer._timer_text:alpha()
kyohud_geo_counts = {}
for i = 1, 20 do kyohud_geo_counts[i] = counts[i] end
geo_fault = {}
geo_recover = {}
for ii = 1, 5 do
  fault = insts[ii]
  geo_fault[ii] = (not M:_verify_render())
  fault = nil
  geo_recover[ii] = (M:_verify_render() and true or false)
end
"""


class TestHudMissionGeometryReads(unittest.TestCase):
    def test_verify_reads_each_geometry_getter_once(self):
        lua, ok = _lua()
        self.assertTrue(ok)
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)
        lua.execute(GEO_LUA)
        self.assertTrue(lua.eval("geo_verify_ok"))
        self.assertEqual(lua.eval("geo_timer_alpha"), 0)
        counts = lua.eval("kyohud_geo_counts")
        healthy = [counts[i] for i in range(1, 21)]
        self.assertEqual(healthy, [1] * 20)  # baseline double-reads would be [2] * 20
        faulted = lua.eval("geo_fault")
        recovered = lua.eval("geo_recover")
        for i in range(1, 6):
            self.assertTrue(faulted[i])
            self.assertTrue(recovered[i])


if __name__ == "__main__":
    unittest.main()
