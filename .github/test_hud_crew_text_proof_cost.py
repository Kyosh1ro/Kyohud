"""Text layout proof reads live label dimensions once, without caching proofs."""
import unittest

from test_hud_crew_dropin_h5 import dropin_runtime
from test_hud_crew_perkdeck_cost import _active


COUNT = r'''
    local names = {'_name_text', '_rank_text', '_health_text', '_armor_text',
        '_weapon_text', '_reserve_text', '_inactive_ammo_text', '_equipment_text',
        '_cables_text', '_projectile_text', '_interaction_text', '_status_text',
        '_downs_text', '_downs_label'}
    local live_verify = card.verify
    local verifying, widths, heights, ink, checks = false, 0, 0, 0, 0
    card.verify = function(self, ...)
        checks = checks + 1
        verifying = true
        local ok = live_verify(self, ...)
        verifying = false
        return ok
    end
    for _, field in ipairs(names) do
        local p = assert(card[field])
        local w, h, rect = p.w, p.h, p.text_rect
        p.w = function(self, ...) if verifying then widths = widths + 1 end; return w(self, ...) end
        p.h = function(self, ...) if verifying then heights = heights + 1 end; return h(self, ...) end
        p.text_rect = function(self, ...) if verifying then ink = ink + 1 end; return rect(self, ...) end
    end
    local phases = {present={0,0,0,0,0}, throttled={0,0,0,0,0}}
    for i = 1, 30 do
        widths, heights, ink, checks = 0, 0, 0, 0
        R:update(managers.hud, 1.4 + i / 60, 1 / 60)
        local v = phases[C._update_ran_now and 'present' or 'throttled']
        v[1], v[2], v[3], v[4], v[5] = v[1]+1, v[2]+checks, v[3]+widths, v[4]+heights, v[5]+ink
        assert(C._root:visible() and shown:visible(), 'real rendered card throughout')
    end
    assert(R._h5_groups.crew_deck_2 and deck_radial:child('radial_absorb_shield_active'):alpha() == 0)
    stats = phases
'''


class CrewTextProofCostTests(unittest.TestCase):
    def test_fixed_palette_snapshots_are_local_to_each_presentation(self):
        lua = _active()
        lua.execute('''
            local fields = {'weapon_text', 'downs_icon', 'downs_text', 'deployable_icon',
                'cables_icon', 'projectile_icon', 'interaction_text', 'downs_label',
                'reserve_text', 'inactive_ammo_text', 'equipment_text', 'cables_text', 'projectile_text'}
            local old = card._exp
            R:update(managers.hud, 1.5, .1)
            assert(old ~= card._exp and C:_verify_render())
            local distinct, n = {}, 0
            for _, field in ipairs(fields) do
                local k = field .. '_color'
                local rgb = assert(card._exp[k])
                assert(rgb ~= old[k], 'snapshots must not escape their presentation')
                if not distinct[rgb] then distinct[rgb], n = true, n + 1 end
            end
            assert(n == 2, 'distinct fixed RGB snapshots: ' .. n)
            for _, field in ipairs({'_weapon_text', '_reserve_text'}) do
                local label = card[field]
                local original = label:color()
                label:set_color(Color(0, 0, 0))
                assert(not C:_verify_render(), 'each live color must still be checked')
                label:set_color(original)
                assert(C:_verify_render())
            end
        ''')

    def test_idle_labels_clear_drift_without_rewriting_empty_text(self):
        lua = _active()
        lua.execute(r'''
            local writes = 0
            local labels = {card._interaction_text, card._status_text}
            for _, p in ipairs(labels) do
                assert(not p:visible() and p:text() == '')
                local setter = p.set_text
                setter(p, 'stale')
                p.set_text = function(self, value)
                    writes = writes + 1
                    return setter(self, value)
                end
            end
            for i = 1, 30 do
                R:update(managers.hud, 1.4 + i / 60, 1 / 60)
            end
            assert(C:_verify_render() and C._cards[2] == card)
            for _, p in ipairs(labels) do assert(not p:visible() and p:text() == '') end
            assert(writes == 2, 'expected one repair per stale label, got ' .. writes)
        ''')

    def test_presentations_read_each_label_dimension_once(self):
        lua = _active()
        lua.execute(COUNT)
        stats = lua.globals().stats
        actual = {k: [stats[k][i] for i in range(1, 6)] for k in ('present', 'throttled')}
        self.assertEqual(actual, {
            'present': [9, 9, 126, 126, 126], 'throttled': [21, 0, 0, 0, 0],
        })

    def test_bad_text_proof_releases_and_recovers_native_leases(self):
        injections = {
            'overflow': "ink_w = self:w() + 2",
            'geometry changed during measurement': "self:set_shape(self:x(), self:y(), self:w() + 8, self:h())",
            'unreadable': "ink_w = 0 / 0",
        }
        for name, inject in injections.items():
            with self.subTest(name=name):
                lua = dropin_runtime()
                lua.execute(r'''
                    status(); frame(1.57)
                    assert(native_ring_hidden() and native_badge_hidden() and C:_verify_render())
                    local label = card._name_text
                    local raw_verify, raw_rect = card.verify, label.text_rect
                    local verifying = false
                    card.verify = function(self, ...)
                        verifying = true
                        local ok = raw_verify(self, ...)
                        verifying = false
                        return ok
                    end
                    label.text_rect = function(self)
                        local x, y, ink_w, ink_h = raw_rect(self)
                        if verifying then
                            ''' + inject + r'''
                        end
                        return x, y, ink_w, ink_h
                    end
                    frame(1.63)
                    assert(not C._root:visible() and not C._render_verified,
                        'a bad live read must not certify the owned card')
                    assert(bg:alpha() == .7 and hp:alpha() == 1 and ap:alpha() == 1 and rev_bg:alpha() == .8,
                        'the exact native ring and badge must be restored')
                    label.text_rect, card.verify = raw_rect, raw_verify
                    frame(1.69)
                    assert(C._root:visible() and C._cards[2] == card and card._name_text == label)
                    assert(C:_verify_render() and native_ring_hidden() and native_badge_hidden())
                ''')
