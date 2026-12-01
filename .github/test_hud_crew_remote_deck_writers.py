"""Remote native deck writers must not break a held crew deck lease.

Besides the Maniac relay (``test_hud_crew_remote_maniac``), the native teammate
panel rewrites other leaves the owned crew card holds at alpha 0:

- ``_animate_update_absorb`` blinks both absorption leaves with ``set_alpha``
  on every frame. Every crew member publishes absorption as soon as one Maniac
  in the crew has stacks, so this runs on each ally panel.
- ``_animate_damage_taken`` rewrites ``damage_indicator`` for three seconds
  after each health loss.
- ``set_custom_radial`` and ``update_delayed_damage`` reset alpha through
  ``set_color``.

Each case scans frame ends: the owned ally card must stay visible and no held
native leaf may be exposed. The absorption excerpt comes from the shared
portable fixture; the damage flash and delayed damage bodies below follow the
native call sequence only. A simulated transition is not an in-engine
validation.
"""
import unittest

from test_hud_crew_remote_maniac import remote_maniac_runtime
from test_hud_local_maniac_dodge import NATIVE_CLASS_FIXTURE

ABSORB_BODY = NATIVE_CLASS_FIXTURE[
    NATIVE_CLASS_FIXTURE.index("function HUDTeammate:_animate_update_absorb("):
    NATIVE_CLASS_FIXTURE.index("function HUDTeammate:set_info_meter(data)")]

REMOTE_WRITERS = r'''
function callback(o, base_callback_class, base_callback_func_name)
    return function(...)
        return base_callback_class[base_callback_func_name](o, ...)
    end
end
function HUDManager:set_teammate_custom_radial(i, data)
    self._teammate_panels[i]:set_custom_radial(data)
end
''' + ABSORB_BODY + r'''
function HUDTeammate:_damage_taken()
    local damage_indicator = self._radial_health_panel:child("damage_indicator")
    damage_indicator:stop()
    damage_indicator:animate(callback(self, self, "_animate_damage_taken"))
end
function HUDTeammate:_animate_damage_taken(damage_indicator)
    _damage_receiver = damage_indicator
    damage_indicator:set_alpha(1)
    local st, st_red_t = 3, 0.5
    local t, red_t = st, st_red_t
    while t > 0 do
        local dt = coroutine.yield()
        t = t - dt
        red_t = math.clamp(red_t - dt, 0, 1)
        damage_indicator:set_color(Color(1, 1, red_t / st_red_t, red_t / st_red_t))
        damage_indicator:set_alpha(t / st)
    end
    damage_indicator:set_alpha(0)
end
function HUDTeammate:update_delayed_damage()
    local damage = self._delayed_damage or 0
    local health_panel = self._radial_health_panel
    local armor_ratio = health_panel:child("radial_shield"):color().r
    local health_ratio = health_panel:child("radial_health"):color().r
    local delayed_panel = health_panel:child("radial_delayed_damage")
    local delayed_armor = delayed_panel:child("radial_delayed_damage_armor")
    local delayed_health = delayed_panel:child("radial_delayed_damage_health")
    local armor_damage = damage < self._armor_data.current and damage or self._armor_data.current
    damage = damage - armor_damage
    local health_damage = self._health_data.current > damage and damage or self._health_data.current
    local armor_damage_ratio = armor_damage > 0 and armor_damage / self._armor_data.total or 0
    local health_damage_ratio = health_damage / self._health_data.total
    delayed_armor:set_visible(armor_damage_ratio > 0)
    delayed_health:set_visible(health_damage_ratio > 0)
    delayed_armor:set_color(Color(1, armor_damage_ratio, 1 - armor_ratio, 0))
    delayed_health:set_color(Color(1, health_damage_ratio, 1 - health_ratio, 0))
end
function HUDTeammate:set_delayed_damage(damage)
    self._delayed_damage = damage
    self:update_delayed_damage()
end
-- Native: every armor write also refreshes the delayed-damage leaves.
function HUDTeammate:set_armor(data)
    self._armor_data = data
    local radial = self._radial_health_panel:child("radial_shield")
    radial:set_color(Color(1, data.current / data.total, 1, 1))
    self:update_delayed_damage()
end

_crew_abs_shield = radial:bitmap({name = "radial_absorb_shield_active"})
_crew_abs_health = radial:bitmap({name = "radial_absorb_health_active"})
_crew_custom = radial:bitmap({name = "radial_custom"})
_crew_damage = radial:bitmap({name = "damage_indicator"})
local delayed = radial:panel({name = "radial_delayed_damage"})
delayed:set_shape(0, 0, 60, 60)
_crew_delayed = delayed
_crew_delayed_armor = delayed:bitmap({name = "radial_delayed_damage_armor"})
_crew_delayed_health = delayed:bitmap({name = "radial_delayed_damage_health"})
_deck_masks, _deck_alpha_writes = 0, 0
_deck_leaves = {_crew_abs_shield, _crew_abs_health, _crew_custom, _crew_damage,
    _crew_delayed_armor, _crew_delayed_health}
for _, leaf in ipairs(_deck_leaves) do
    leaf:set_shape(0, 0, 60, 60)
    leaf:set_color(Color(1, 0, 1, 1))
    leaf:set_alpha(1)
    leaf:set_visible(false)
    local raw_color, raw_alpha = leaf.set_color, leaf.set_alpha
    leaf.set_color = function(self, c)
        raw_color(self, c)
        self._alpha = c.a  -- Diesel's Color alpha also resets alpha().
    end
    leaf.set_alpha = function(self, a)
        _deck_alpha_writes = _deck_alpha_writes + 1
        if a == 0 then _deck_masks = _deck_masks + 1 end
        return raw_alpha(self, a)
    end
end
-- Native: the rim is always visible and driven by its alpha alone.
_crew_damage:set_visible(true)
_crew_damage:set_alpha(0)
'''

SCAN = r'''
    function _scan(first, last, each)
        local mgr = managers.hud
        local dt = 1 / 60
        local hidden, leaked = 0, 0
        for frame = first, last do
            if each then each(frame) end
            _KY_step_animations(dt)
            assert(_KY_ANIM_ERROR == nil, tostring(_KY_ANIM_ERROR))
            R:update(mgr, 1.3 + frame * dt, dt)
            if not (C._root:visible() and C._cards[2].root:visible()) then hidden = hidden + 1 end
            for _, leaf in ipairs(_deck_leaves) do
                if _exposed(leaf) then leaked = leaked + 1; break end
            end
        end
        return hidden, leaked
    end
    function _start_absorb(amount)
        _crew_abs_health:animate(callback(_crew_entry, _crew_entry, "animate_update_absorb_active"))
        _crew_entry:set_absorb_active(amount)
    end
'''


def remote_deck_runtime():
    lua = remote_maniac_runtime(active=False, extra=REMOTE_WRITERS)
    lua.execute(SCAN)
    return lua


class CrewRemoteDeckWriterTests(unittest.TestCase):
    def test_absorption_blink_never_yields_the_owned_card(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            _start_absorb(3)
            _hidden, _leaked = _scan(1, 20)
            local group = _deck_group()
            assert(group, "the blinking absorption leaves are held by the deck lease")
            local nv = kyohud.hud.native_visibility
            local raw_release, releases = nv.release, 0
            nv.release = function(self, owner, gen)
                if owner == group.owner then releases = releases + 1 end
                return raw_release(self, owner, gen)
            end
            local hidden, leaked = _scan(21, 140)
            _hidden, _leaked = _hidden + hidden, _leaked + leaked
            -- The absorption value has settled: only the blink still runs.
            local writes = _deck_alpha_writes
            hidden, leaked = _scan(141, 260)
            _hidden, _leaked = _hidden + hidden, _leaked + leaked
            _blink_writes = _deck_alpha_writes - writes
            _releases = releases
            _same_group = _deck_group() == group
            _owned = C._cards[2]._deck_kingpin_shield:visible() and C:_verify_render()
            _visible = _crew_abs_shield:visible() and _crew_abs_health:visible()
            kyohud.settings.enable_crew = false
            R:update(mgr, 4, .1)
            _restored = _crew_abs_shield:alpha() >= .75 and _crew_abs_health:alpha() >= .75
        ''')
        g = lua.globals()
        self.assertIs(bool(g._visible), True, "fixture: the native absorption leaves are active")
        self.assertEqual(int(g._hidden), 0,
            "an ally's absorption blink must never hide the owned ally card")
        self.assertEqual(int(g._leaked), 0,
            "the native absorption rim must never be visible at a frame end")
        self.assertEqual(int(g._releases), 0, "the held lease must not be released by the blink")
        self.assertEqual(int(g._blink_writes), 0,
            "a masked leaf's per-frame blink is kept as the restore value, not written")
        self.assertIs(bool(g._same_group), True, "the same lease is kept across frames")
        self.assertIs(bool(g._owned), True, "the owned absorption indicator stays certified")
        self.assertIs(bool(g._restored), True,
            "losing the card hands the native blink alpha back, not a stale value")

    def test_damage_flash_is_replaced_for_its_whole_duration(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            _crew_entry:_damage_taken()
            assert(_damage_receiver ~= nil and _crew_damage:alpha() == 0,
                "the first native write is owned before any update")
            _hidden, _leaked = _scan(1, 60)
            local edge = C._cards[2]._deck_damage_top
            _edge_visible = edge:visible()
            _edge_alpha = edge:alpha()
            local hidden, leaked = _scan(61, 240)
            _hidden, _leaked = _hidden + hidden, _leaked + leaked
            _ended = _deck_group() == nil and not edge:visible()
            _native_alpha_after = _crew_damage:alpha()
            _verified = C:_verify_render() and C._root:visible()
        ''')
        g = lua.globals()
        self.assertEqual(int(g._hidden), 0, "a damage flash must never hide the owned ally card")
        self.assertEqual(int(g._leaked), 0,
            "the native damage rim must never be visible at a frame end")
        self.assertIs(bool(g._edge_visible), True, "the owned damage edge replaces the rim")
        self.assertAlmostEqual(float(g._edge_alpha), 2 / 3, delta=0.05,
            msg="the owned edge follows the alpha the native animation asked for")
        self.assertIs(bool(g._ended), True, "the lease ends with the native animation")
        self.assertEqual(float(g._native_alpha_after), 0.0)
        self.assertIs(bool(g._verified), True)

    def test_absorption_and_damage_together_keep_one_stable_lease(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            _start_absorb(3)
            _hidden, _leaked = _scan(1, 30)
            local hidden, leaked = _scan(31, 150, function(frame)
                if frame == 31 or frame == 90 then _crew_entry:_damage_taken() end
            end)
            _hidden, _leaked = _hidden + hidden, _leaked + leaked
        ''')
        g = lua.globals()
        self.assertEqual(int(g._hidden), 0,
            "a hit on an ally with absorption must not start a native/owned fight")
        self.assertEqual(int(g._leaked), 0)

    def test_custom_radial_publications_keep_the_held_lease(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            mgr:set_teammate_custom_radial(2, {current = .8, total = 1})
            assert(_crew_custom:visible() and _crew_custom:color().r == .8)
            assert(not _exposed(_crew_custom), "first publication exposed the native radial")
            local group = _deck_group()
            assert(group and C._cards[2]._deck_dodge:visible())
            mgr:set_teammate_custom_radial(2, {current = .5, total = 1})
            assert(_crew_custom:color().r == .5 and _crew_custom:alpha() == 0,
                "a modified publication exposed the native radial before any update")
            assert(_deck_group() == group)
            _hidden, _leaked = _scan(1, 30, function(frame)
                mgr:set_teammate_custom_radial(2, {current = .5 - frame / 100, total = 1})
            end)
        ''')
        g = lua.globals()
        self.assertEqual(int(g._hidden), 0)
        self.assertEqual(int(g._leaked), 0)

    def test_delayed_damage_updates_keep_the_held_lease(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            _crew_entry:set_delayed_damage(1.2)
            assert(_crew_delayed_armor:visible() and _crew_delayed_health:visible())
            assert(not _exposed(_crew_delayed_armor) and not _exposed(_crew_delayed_health),
                "first delayed-damage write exposed the native leaves")
            local group = _deck_group()
            assert(group and C._cards[2]._deck_delayed_armor:visible())
            _hidden, _leaked = _scan(1, 30, function(frame)
                _crew_entry:set_delayed_damage(1.2 - frame / 100)
            end)
            assert(_deck_group() == group, "every later write keeps the same lease")
            assert(_crew_entry._radial_health_panel == _crew_radial)
            -- Nested inside the armor write, whose own proxy masks radial_shield.
            local crew_group = R._h5_groups.crew_2
            managers.hud:set_teammate_armor(2, {current = .5, total = 1})
            assert(_crew_shield:color().r == .5 and _crew_shield:alpha() == 0, "armor lease kept")
            assert(_crew_delayed_armor:alpha() == 0 and _crew_delayed_health:alpha() == 0,
                "the nested delayed-damage refresh exposed the native leaves")
            assert(_deck_group() == group and R._h5_groups.crew_2 == crew_group)
            assert(_crew_entry._radial_health_panel == _crew_radial)
        ''')
        g = lua.globals()
        self.assertEqual(int(g._hidden), 0)
        self.assertEqual(int(g._leaked), 0)

    def test_local_player_damage_flash_is_left_to_its_own_seam(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local slot = HUDManager.PLAYER_PANEL
            local ep = panel_double:panel({name = "native_local"})
            local player = ep:panel({name = "player"})
            local radial = player:panel({name = "radial_health_panel"})
            local rim = radial:bitmap({name = "damage_indicator"})
            rim:set_color(Color(1, 1, 1, 1)); rim:set_alpha(0)
            local entry = setmetatable({_panel = ep, _id = slot, _ai = false,
                _player_panel = player, _radial_health_panel = radial}, {__index = HUDTeammate})
            mgr._teammate_panels[slot] = entry
            local masks = _deck_masks
            entry:_damage_taken()
            assert(_damage_receiver == rim, "the local native callback keeps its real receiver")
            assert(rim:alpha() == 1)
            _KY_step_animations(.5)
            assert(_KY_ANIM_ERROR == nil and rim:alpha() > .8 and _deck_masks == masks)
        ''')

    def test_bot_and_unknown_panels_are_never_mediated(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
            _crew_entry._ai = true
            _crew_entry:_damage_taken()
            assert(_damage_receiver == _crew_damage and _crew_damage:alpha() == 1,
                "a bot panel keeps the untouched native animation")
        ''')


if __name__ == "__main__":
    unittest.main()
