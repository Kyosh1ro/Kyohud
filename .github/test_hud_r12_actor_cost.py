"""Perk relays must reread the live channel, not clone the whole actor every frame."""
import unittest

from test_hud_local_stoic import combat
from test_hud_perk_native_writes import fixture


WATCH = '''
local actors = kyohud.hud.actors
local original = actors.get_actor
local function tables(row)
    if type(row) ~= 'table' then return 0 end
    local n = 1
    for _, v in pairs(row) do n = n + tables(v) end
    return n
end
reads, copies = 0, 0
function actors:get_actor(slot, ...)
    local row = original(self, slot, ...)
    reads, copies = reads + 1, copies + tables(row)
    return row
end
'''


class PerkReadCost(unittest.TestCase):
    def test_absent_effect_still_checked_on_each_short_frame_without_copying(self):
        vm = combat()
        vm.execute('''
            debt(0); RT:update(mgr, 1.1, .1); check_block('100%')
            local full = kyohud.hud.actors:get_actor(slot)
            assert(full.health and full.armor and not full.health_effects.custom_radial)
        ''')
        reads, copies = vm.execute(WATCH + '''
            for i = 1, 10 do
                RT:update(mgr, 1.1 + i * .002, .002)
                assert(not P._update_ran_now); check_block('100%')
            end
            return reads, copies
        ''')
        self.assertEqual(reads, 10)
        self.assertEqual(copies, 0)

    def test_changed_and_zero_dodge_use_only_fresh_detached_radials(self):
        vm = fixture(native_custom_source=True)
        reads, copies = vm.execute(WATCH + '''
            local g, native = _P._gauge, _chain.custom
            local bar = g._dodge_indicator
            assert(bar:visible() and g._rendered_dodge_ratio == .7 and native:alpha() == 0)
            _RT:update(_mgr, 1.001, .001); assert(not _P._update_ran_now)
            _mgr:set_teammate_custom_radial(_PP, {current=.4, total=1})
            assert(g._dodge_indicator == bar and bar:visible() and g._rendered_dodge_ratio == .4)
            assert(_P:verify() and native:alpha() == 0 and _RT._h5_groups.local_p_dodge)
            local before = original(actors, _PP, 'custom_radial').health_effects.custom_radial
            before.ratio = .9
            assert(original(actors, _PP).health_effects.custom_radial.ratio == .4)
            _mgr:set_teammate_custom_radial(_PP, {current=0, total=1})
            assert(not native:visible() and not bar:visible() and not _RT._h5_groups.local_p_dodge)
            assert(original(actors, _PP, 'custom_radial').health_effects.custom_radial.ratio == 0)
            assert(before.ratio == .9 and _P:verify())
            return reads, copies
        ''')
        self.assertEqual(reads, 3)
        self.assertLessEqual(copies, 3 * reads)

    def test_maniac_relay_keeps_one_full_refresh_and_one_meter_only_read(self):
        vm = fixture(native_info_source=True)
        reads, copies, full = vm.execute(WATCH + '''
            local g = _P._gauge
            local bar = g._info_meter_fill
            assert(not bar:visible() and not _RT._h5_groups.local_p_maniac)
            _KY_INFO_CURRENT, _KY_INFO_TOTAL = .4, .7
            _mgr:set_info_meter(_PP, {current=.4, total=.7, max=1})
            assert(_RT._h5_groups.local_p_maniac and _chain.rim:alpha() == 0 and _chain.rimbg:alpha() == 0)
            assert(g._info_meter_fill == bar and bar:visible() and bar:w() > 0 and _P:verify())
            local source = original(actors, _PP, 'info_meter').health_effects.info_meter
            assert(source.current == .4 and source.total == .7 and source.max == 1)
            source.total = 0
            local row = original(actors, _PP)
            assert(row.health.current == 60 and row.armor.current == 25 and row.health_effects.info_meter.total == .7)
            return reads, copies, tables(row)
        ''')
        self.assertEqual(reads, 2)
        self.assertLessEqual(copies, full + 3)
