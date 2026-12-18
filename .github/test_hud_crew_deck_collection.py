"""Remote deck collection pays only for the native data it uses."""
import unittest

from test_hud_crew_perkdeck import _runtime


SETUP = r'''
    local function leaf(parent, name, alpha, red)
        local l = parent:bitmap({name = name})
        l:set_shape(0, 0, 40, 40)
        l:set_visible(true)
        l:set_color(Color(alpha, red, 1, 1))
        l:set_alpha(alpha)
        return l
    end
    local delayed = deck_radial:panel({name = 'radial_delayed_damage'})
    published = {
        leaf(deck_radial, 'radial_absorb_shield_active', .8, .3),
        leaf(deck_radial, 'radial_absorb_health_active', .6, .2),
        leaf(deck_radial, 'radial_custom', .75, .4),
        leaf(deck_radial, 'radial_rip_bg', .55, .4),
        leaf(delayed, 'radial_delayed_damage_armor', .45, .2),
        leaf(delayed, 'radial_delayed_damage_health', .3, .7),
        leaf(deck_radial, 'damage_indicator', .7, .2),
    }
    rip = leaf(deck_radial, 'radial_rip', .8, .4)
    info = leaf(deck_radial, 'radial_info_meter', .8, .35)
    info_bg = leaf(deck_radial, 'radial_info_meter_bg', .8, .7)
    local copr = deck_radial:panel({name = 'copr_overlay_panel'})
    notch = leaf(copr, '0', .8, .5)
    local ability = deck_radial:panel({name = 'radial_ability'})
    ability:set_visible(true); ability:set_alpha(1)
    ability_meter = leaf(ability, 'ability_meter', 1, .6)

    function update(t) R:update(managers.hud, t, 1 / 60) end
    update(1.3); update(1.4)
    card = C._cards[2]
    for _, l in ipairs(published) do assert(l:alpha() == 0, 'each fixture leaf must be leased') end
    assert(C._root:visible() and card:verify_deck() and C:_verify_render())
    assert(card._deck_stoic_text:text() == '40%' and card._deck_hacker_text:text() == '60%')
    assert(card._deck_copr_text:text() == '1/1' and card._deck_maniac:visible())
'''

COUNT = r'''
    local unused, ratios = 0, 0
    for _, l in ipairs({notch, published[7]}) do
        local read = l.color
        l.color = function(self) unused = unused + 1; return read(self) end
    end
    for _, l in ipairs({rip, info, info_bg, published[4], ability_meter, published[1], published[2],
            published[3], published[5], published[6]}) do
        local read = l.color
        l.color = function(self) ratios = ratios + 1; return read(self) end
    end
    local buckets = {present={0,0,0}, throttled={0,0,0}, event={0,0,0}}
    local function count(phase)
        local b = buckets[phase]
        b[1], b[2], b[3] = b[1]+1, b[2]+unused, b[3]+ratios
        unused, ratios = 0, 0
    end
    for i = 1, 30 do
        update(1.4 + i / 60)
        count(C._update_ran_now and 'present' or 'throttled')
    end
    R:_sync_crew_perkdeck(managers.hud, nil)
    count('event')
    assert(C._root:visible() and C:_verify_render() and card:verify_deck())
    for _, l in ipairs(published) do assert(l:alpha() == 0, 'stable lease') end
    assert(card._deck_stoic_text:text() == '40%' and card._deck_hacker_text:text() == '60%')
    assert(card._deck_copr_text:text() == '1/1' and card._deck_maniac:visible())
    stats = buckets
'''


class CrewDeckCollectionTests(unittest.TestCase):
    def test_only_progress_leaves_read_color_in_each_phase(self):
        lua = _runtime()
        lua.execute(SETUP + COUNT)
        stats = lua.globals().stats
        actual = {k: [stats[k][i] for i in range(1, 4)] for k in ('present', 'throttled', 'event')}
        self.assertEqual(actual, {
            'present': [9, 0, 90], 'throttled': [21, 0, 210], 'event': [1, 0, 10],
        })

    def test_live_visibility_and_unreadable_alpha_are_not_cached(self):
        lua = _runtime()
        lua.execute(SETUP + r'''
            local shield, hp, dodge, bg = unpack(published)
            shield:set_visible(false); hp:set_visible(false); dodge:set_visible(false)
            local bg_alpha = bg.alpha
            bg.alpha = function() error('temporarily unreadable') end
            R:_sync_crew_perkdeck(managers.hud, nil)
            assert(not card._deck_absorb_top:visible() and not card._deck_dodge:visible())
            assert(shield:alpha() == .8 and hp:alpha() == .6 and dodge:alpha() == .75)
            assert(card._deck_stoic_text:text() == '40%', 'foreground still supplies reserve ratio')
            bg.alpha = bg_alpha
            R:_sync_crew_perkdeck(managers.hud, nil)
            rip:set_visible(false)
            R:_sync_crew_perkdeck(managers.hud, nil)
            assert(rip:alpha() == .8 and bg:alpha() == 0, 'independent reserve background')
            assert(not card._deck_stoic_text:visible(), 'a hidden foreground is not live health')
        ''')
