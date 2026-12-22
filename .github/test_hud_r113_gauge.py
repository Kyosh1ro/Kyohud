"""R11.3: count method resolutions separately from mandatory live reads."""
import unittest

from test_hud_perk_native_writes import fixture


OBSERVE = r"""
local g = _P._gauge
assert(g:verify() and g:verify_perk('maniac'))
local lookups, calls = 0, 0
local watched = {}
for _, d in ipairs(g._expected) do
    local p = d.p
    if not watched[p] then
        watched[p] = true
        local mt = getmetatable(p)
        local copy = {}
        for k,v in pairs(mt) do copy[k] = v end
        copy.__index = function(obj, k)
            local fn
            if type(mt.__index)=='function' then fn=mt.__index(obj,k) else fn=mt.__index[k] end
            if k~='alpha' and k~='layer' and k~='color' then return fn end
            lookups=lookups+1
            return function(...)
                calls=calls+1
                return fn(...)
            end
        end
        setmetatable(p,copy)
    end
end
"""


class GaugeReads(unittest.TestCase):
    def test_live_method_resolution(self):
        for mode in ('full', 'maniac', 'vitals'):
            with self.subTest(mode=mode):
                reads, calls = fixture().execute(OBSERVE + r"""
                if ...=='full' then assert(g:verify()) else assert(g:verify_perk(...)) end
                return lookups, calls
                """, mode)
                self.assertGreater(calls, 30)
                self.assertEqual(reads, calls)

    def test_freshness_after_getter_replacement(self):
        fixture().execute(r"""
        local g = _P._gauge
        local p = g._info_meter_fill
        local d = g._expected[g._perk_expected_index[p]]
        assert(d.color and d.layer)
        for _, name in ipairs({'alpha','color','layer'}) do
            assert(g:verify() and g:verify_perk('maniac'))
            local reads=0
            p[name] = function() reads=reads+1; error('unreadable') end
            assert(not g:verify() and not g:verify_perk('maniac'))
            assert(reads==2, name..' reads '..reads)
            p[name] = false
            assert(not g:verify() and not g:verify_perk('maniac'))
            p[name] = nil
            assert(g:verify() and g:verify_perk('maniac'))
        end
        """)
