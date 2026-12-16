"""Gauge setter allocation probe: one protected setter identity across renders.

Spies only g.armor_fill:set_shape (forwarding to the original primitive) and
tracks the closure identity the production place() path hands to global pcall
across 12 verified renders. RED 12: current production allocates a fresh pcall
closure per place() call, so 12 renders yield 12 distinct identities; the
green target is exactly 12 writes with 1 reused identity.
"""
import unittest

from test_hud_gauge import _lua


LUA_SCRIPT = r"""
kh_setter_alloc_pass = false

local gauge_mod = kyohud.hud.gauge
assert(type(gauge_mod) == "table" and type(gauge_mod.new) == "function",
    "kyohud.hud.gauge.new unavailable")

local g = gauge_mod.new(_G.panel_double, "allocation")
assert(g ~= nil, "gauge creation failed")
g:set_geometry(0, 0, 440, 42)
assert(type(g.armor_fill) == "table" and type(g.armor_fill.set_shape) == "function",
    "armor_fill:set_shape missing from the real fixture")

local metrics = {
    hp = { valid = true, current = 60, total = 100, ratio = 0.6, provenance = "local" },
    armor = { valid = true, current = 60, total = 100, ratio = 0.6, provenance = "local" },
}

local guard = { current = nil }
local observed = {}
local writes = 0
local orig_set = g.armor_fill.set_shape

g.armor_fill.set_shape = function(p, x, y, w, h)
    assert(guard.current ~= nil, "armor_fill:set_shape must run under a tracked pcall")
    observed[guard.current] = (observed[guard.current] or 0) + 1
    writes = writes + 1
    return orig_set(p, x, y, w, h)
end

local unpack = unpack or table.unpack
local raw_pcall = pcall
_G.pcall = function(fn, ...)
    local prev = guard.current
    guard.current = fn
    local results = { raw_pcall(fn, ...) }
    guard.current = prev
    return unpack(results)
end

for i = 1, 12 do
    g:render(metrics.hp, metrics.armor, "percentage", 10)
    assert(g:verify() == true, "render " .. i .. " must verify")
end

_G.pcall = raw_pcall
g.armor_fill.set_shape = orig_set

local saved_setter = g.armor_fill.set_shape
g.armor_fill.set_shape = function() error("kh_test_injected_armor_fill_failure") end
g:render(metrics.hp, metrics.armor, "percentage", 10)
assert(g:verify() == false, "verify must fail while armor_fill set_shape throws")
g.armor_fill.set_shape = saved_setter
g:render(metrics.hp, metrics.armor, "percentage", 10)
assert(g:verify() == true, "verify must recover after the saved setter is restored")

assert(writes == 12, "expected exactly 12 armor_fill writes, got " .. tostring(writes))
local identities = 0
for _ in pairs(observed) do
    identities = identities + 1
end
assert(identities == 1,
    "expected 1 reused setter identity across 12 renders (RED 12: per-render closure allocation), got "
    .. tostring(identities))

kh_setter_alloc_pass = true
"""


class TestHudPlayerGaugeSetterAllocations(unittest.TestCase):
    def test_single_protected_setter_identity_across_twelve_renders(self):
        lua, ok = _lua()
        self.assertTrue(ok, "RED: lua/hud/components/gauge.lua must exist")
        lua.execute(LUA_SCRIPT)
        self.assertTrue(bool(lua.eval("kh_setter_alloc_pass")),
            "Lua scenario did not complete")


if __name__ == "__main__":
    unittest.main()
