"""Count live RGB reads and protected reader allocations, not engine frametimes."""
import unittest

from test_hud_crew_perkdeck_cost import _active
from test_hud_gauge import _lua


PLAYER = r'''
local g = kyohud.hud.gauge.new(panel_double, 'color_proof')
g:set_geometry(0, 0, 440, 42)
local metric = {current=60, total=100, valid=true, ratio=.6, provenance='local'}
g:render(metric, metric, 'percentage', 10)
local p = assert(g.armor_fill)
local original = p.color
local calls, reads = 0, {r=0, g=0, b=0}
p.color = function(self)
    local color = original(self)
    calls = calls + 1
    return setmetatable({}, {__index=function(_, k)
        if reads[k] ~= nil then reads[k] = reads[k] + 1 end
        return color[k]
    end})
end
assert(g:verify())
local full = {calls, reads.r, reads.g, reads.b}
calls, reads = 0, {r=0, g=0, b=0}
assert(g:verify_perk('maniac'))
local perk = {calls, reads.r, reads.g, reads.b}
for _, bad in ipairs({function() return nil end,
        function() return {r=1, g=0/0, b=1} end,
        function() error('unreadable color') end}) do
    p.color = bad
    assert(not g:verify() and not g:verify_perk('maniac'))
end
p.color = original
assert(g.armor_fill == p and g:verify() and g:verify_perk('maniac'))
return table.concat(full, ','), table.concat(perk, ',')
'''

ALLY = r'''
local real_pcall, current = pcall, nil
local function unwind(previous, ...) current = previous; return ... end
pcall = function(f, ...)
    local previous = current
    current = f
    return unwind(previous, real_pcall(f, ...))
end
local names = {'_name_text', '_health_fill', '_armor_fill'}
local original, calls, ids = {}, {}, {}
for _, k in ipairs(names) do
    local p = assert(card[k]); local get = p.color
    original[k], calls[k] = get, 0
    p.color = function(self, ...)
        calls[k] = calls[k] + 1
        ids[assert(current, 'color getter outside protection')] = true
        return get(self, ...)
    end
end
for i = 1, 3 do assert(card:verify()) end
local distinct = 0; for _ in pairs(ids) do distinct = distinct + 1 end
local counts = {calls._name_text, calls._health_fill, calls._armor_fill}
card._name_text.color = function() error('unreadable color') end
assert(not card:verify() and calls._health_fill == counts[2] + 1,
    'one failed color must not certify or discard the remaining checks')
for _, k in ipairs(names) do card[k].color = original[k] end
pcall = real_pcall
assert(C._cards[2] == card and card:verify())
return table.concat(counts, ','), distinct
'''


class ColorProofCostTests(unittest.TestCase):
    def test_player_reads_each_live_channel_once_in_full_and_perk_proof(self):
        lua, ok = _lua()
        self.assertTrue(ok)
        self.assertEqual(lua.execute(PLAYER), ('1,1,1,1', '1,1,1,1'))

    def test_ally_reuses_reader_without_reusing_color_or_swallowing_failure(self):
        self.assertEqual(_active().execute(ALLY), ('3,3,3', 1))


if __name__ == '__main__':
    unittest.main()
