"""LOCAL player Maniac (radial_info_meter) and dodge (radial_custom) port.

RED-first contract for the two local decks still missing from the owned player
HUD. The native teammate chain of the LOCAL player slot is built at the owned
player rectangle with:

  entry -> player -> radial_health_panel
      -> radial_info_meter       (Maniac hysteria, alpha .7)
      -> radial_info_meter_bg    (Maniac capacity,  alpha .5)
      -> radial_custom           (dodge ring,       alpha .8)

The real runtime, player, actors, gauge, native_visibility and runtime chunks
are loaded through ``test_hud_player._lua`` with the live local damage source
from ``test_hud_player_delayed_replacement.SETUP``. The Maniac source is the
genuine ``cocaine_stacking`` PlayerManager path read by actors; the dodge source
is published through the real ``ACT:_on_custom_radial`` callback.

Expected contract after the ordinary runtime update:

* the owned gauge info meter (``P._gauge._info_meter_bg``/``_info_meter_fill``)
  is visible and the whole player render certifies, showing the Maniac ratio;
* the owned blue dodge indicator (``P._gauge._dodge_bg``/``_dodge_indicator``)
  is visible and certifies;
* the native radial_info_meter/radial_info_meter_bg/radial_custom leaves are
  leased to alpha 0 by the local H5 groups while their native visibility is
  untouched;
* the native-priority guard no longer yields the LOCAL player block.

Clearing both sources must hide the owned primitives, release the H5 groups and
restore the exact original native alphas, then the same primitives reacquire.
"""
import unittest

from test_hud_player import _lua
from test_hud_player_delayed_replacement import SETUP


PRELIM = r'''
local RT = kyohud.hud.runtime
local P = kyohud.hud.player
local ACT = kyohud.hud.actors
local mgr = managers.hud
local PP = HUDManager.PLAYER_PANEL
local cd = _KY_test_damage

local function near(a, b, eps)
    if type(a) ~= "number" or type(b) ~= "number" then return a == b end
    return math.abs(a - b) <= (eps or 0.01)
end

-- Genuine Maniac/cocaine source seed. actors._seed_health_effects reads these
-- getters on every refresh, so mutating the globals drives the owned meter.
_KY_INFO_CURRENT = 0.6
_KY_INFO_TOTAL = 0.8
managers.player.has_category_upgrade = function(self, category, name)
    return category == "player" and name == "cocaine_stacking"
end
managers.player.get_local_cocaine_damage_absorption_ratio = function(self)
    return _KY_INFO_CURRENT
end
managers.player.get_local_cocaine_damage_absorption_max_ratio = function(self)
    return _KY_INFO_TOTAL
end

local function build_local_chain()
    local px, py, pw, ph = P._root:x(), P._root:y(), P._root:w(), P._root:h()
    local entry = panel_double:panel({name = "local_maniac_dodge_entry"})
    entry:set_shape(px, py, pw, ph)
    entry:set_visible(true)
    entry:set_alpha(1)
    local player = entry:panel({name = "player"})
    player:set_shape(0, 0, pw, ph)
    player:set_visible(true)
    player:set_alpha(1)
    local radial = player:panel({name = "radial_health_panel"})
    radial:set_shape(0, 0, pw, ph)
    radial:set_visible(true)
    radial:set_alpha(1)

    local rim = radial:bitmap({name = "radial_info_meter"})
    rim:set_shape(0, 0, pw, ph)
    rim:set_visible(true)
    rim:set_color(Color(1, 0.6, 1, 1))
    rim:set_alpha(0.7)

    local rimbg = radial:bitmap({name = "radial_info_meter_bg"})
    rimbg:set_shape(0, 0, pw, ph)
    rimbg:set_visible(true)
    rimbg:set_color(Color(1, 0.8, 1, 1))
    rimbg:set_alpha(0.5)

    local custom = radial:bitmap({name = "radial_custom"})
    custom:set_shape(0, 0, pw, ph)
    custom:set_visible(true)
    custom:set_color(Color(1, 0.7, 1, 1))
    custom:set_alpha(0.8)

    local entry_state = mgr._teammate_panels[PP] or {}
    entry_state._peer_id = nil
    entry_state._ai = false
    entry_state._panel = entry
    entry_state._special_equipment = entry_state._special_equipment or {}
    mgr._teammate_panels[PP] = entry_state

    return {
        entry = entry, player = player, radial = radial,
        rim = rim, rimbg = rimbg, custom = custom, pw = pw, ph = ph,
    }
end

local function mount_positive()
    kyohud.settings.enable_hud_foundation = true
    kyohud.settings.enable_player = true
    kyohud.settings.player_value_mode = 1
    cd._health = 60
    cd._health_max = 100
    cd._armor = 25
    cd._armor_max = 50
    RT:refresh_settings(mgr)
    local chain = build_local_chain()
    -- Publish the dodge ring through the real actors callback.
    ACT:_on_custom_radial(PP, {current = 0.7, total = 1})
    return chain
end
'''

POSITIVE = r'''
local chain = mount_positive()

-- Pre-acquisition observations: the native leaves must still carry their exact
-- fixture alphas (set_alpha after set_color) before the owned H5 lease runs.
_pre_rim_alpha = chain.rim:alpha()
_pre_rimbg_alpha = chain.rimbg:alpha()
_pre_custom_alpha = chain.custom:alpha()
_pre_rim_ink_alpha = chain.rim:color().a
_pre_rimbg_ink_alpha = chain.rimbg:color().a
_pre_custom_ink_alpha = chain.custom:color().a

RT:update(mgr, 1.0, 0.1)

local gauge = P._gauge
_maniac_bg_exists = gauge ~= nil and gauge._info_meter_bg ~= nil
_maniac_fill_exists = gauge ~= nil and gauge._info_meter_fill ~= nil
_maniac_bg_visible = _maniac_bg_exists and gauge._info_meter_bg:visible() == true
_maniac_fill_visible = _maniac_fill_exists and gauge._info_meter_fill:visible() == true
_maniac_fill_w = _maniac_fill_exists and gauge._info_meter_fill:w() or -1

_dodge_bg_exists = gauge ~= nil and gauge._dodge_bg ~= nil
_dodge_fill_exists = gauge ~= nil and gauge._dodge_indicator ~= nil
_dodge_bg_visible = _dodge_bg_exists and gauge._dodge_bg:visible() == true
_dodge_fill_visible = _dodge_fill_exists and gauge._dodge_indicator:visible() == true
_dodge_ink = _dodge_fill_exists and gauge._dodge_indicator:color() or nil

_player_visible = P._root ~= nil and P._root:visible() == true
_player_verify = P:verify() == true

_maniac_group = RT._h5_groups and RT._h5_groups["local_p_maniac"] ~= nil
_dodge_group = RT._h5_groups and RT._h5_groups["local_p_dodge"] ~= nil
_maniac_binding = RT._maniac_binding ~= nil
    and RT._maniac_binding.certified == true
    and RT._maniac_binding.leased == true
_dodge_binding = RT._dodge_binding ~= nil
    and RT._dodge_binding.certified == true
    and RT._dodge_binding.leased == true

_rim_alpha = chain.rim:alpha()
_rimbg_alpha = chain.rimbg:alpha()
_custom_alpha = chain.custom:alpha()
_rim_visible = chain.rim:visible()
_rimbg_visible = chain.rimbg:visible()
_custom_visible = chain.custom:visible()
_leaf_identity = chain.rim == chain.radial:child("radial_info_meter")
    and chain.rimbg == chain.radial:child("radial_info_meter_bg")
    and chain.custom == chain.radial:child("radial_custom")

-- A second ordinary frame must keep both leases and the owned block.
RT:update(mgr, 1.1, 0.1)
_second_player_visible = P._root:visible() == true
_second_rim_alpha = chain.rim:alpha()
_second_rimbg_alpha = chain.rimbg:alpha()
_second_custom_alpha = chain.custom:alpha()
_second_maniac_group = RT._h5_groups and RT._h5_groups["local_p_maniac"] ~= nil
_second_dodge_group = RT._h5_groups and RT._h5_groups["local_p_dodge"] ~= nil
'''

RELEASE = r'''
local chain = mount_positive()

-- Pre-acquisition observations: the fixture must publish .7/.5/.8 (set_alpha
-- after set_color) before the first lease rewrites the native leaves.
_pre_rim_alpha = chain.rim:alpha()
_pre_rimbg_alpha = chain.rimbg:alpha()
_pre_custom_alpha = chain.custom:alpha()
_pre_rim_ink_alpha = chain.rim:color().a
_pre_rimbg_ink_alpha = chain.rimbg:color().a
_pre_custom_ink_alpha = chain.custom:color().a

RT:update(mgr, 1.0, 0.1)
_positive_rim_alpha = chain.rim:alpha()
_positive_rimbg_alpha = chain.rimbg:alpha()
_positive_custom_alpha = chain.custom:alpha()

-- End both deck sources the way the native HUD does: total/current zero hide
-- radial_info_meter(_bg), and a zero custom ratio hides radial_custom.
_KY_INFO_CURRENT = 0
_KY_INFO_TOTAL = 0
chain.rim:set_visible(false)
chain.rimbg:set_visible(false)
chain.custom:set_visible(false)
ACT:_on_custom_radial(PP, {current = 0, total = 1})
RT:update(mgr, 1.1, 0.1)

local gauge = P._gauge
_release_maniac_hidden = gauge ~= nil and gauge._info_meter_bg ~= nil
    and gauge._info_meter_bg:visible() == false
    and gauge._info_meter_fill:visible() == false
_release_dodge_hidden = gauge ~= nil and gauge._dodge_bg ~= nil
    and gauge._dodge_bg:visible() == false
    and gauge._dodge_indicator:visible() == false
_release_rim_alpha = chain.rim:alpha()
_release_rimbg_alpha = chain.rimbg:alpha()
_release_custom_alpha = chain.custom:alpha()
_release_maniac_group_gone = (RT._h5_groups == nil)
    or (RT._h5_groups["local_p_maniac"] == nil)
_release_dodge_group_gone = (RT._h5_groups == nil)
    or (RT._h5_groups["local_p_dodge"] == nil)
_release_player_visible = P._root:visible() == true
_release_leaf_identity = chain.rim == chain.radial:child("radial_info_meter")
    and chain.rimbg == chain.radial:child("radial_info_meter_bg")
    and chain.custom == chain.radial:child("radial_custom")

-- Recovery on the same primitives: the native leaves become visible again,
-- exactly as the native HUD republishes a positive Maniac/dodge state.
_KY_INFO_CURRENT = 0.6
_KY_INFO_TOTAL = 0.8
chain.rim:set_visible(true)
chain.rimbg:set_visible(true)
chain.custom:set_visible(true)
ACT:_on_custom_radial(PP, {current = 0.7, total = 1})
RT:update(mgr, 1.2, 0.1)

_recover_rim_alpha = chain.rim:alpha()
_recover_rimbg_alpha = chain.rimbg:alpha()
_recover_custom_alpha = chain.custom:alpha()
_recover_maniac_group = RT._h5_groups and RT._h5_groups["local_p_maniac"] ~= nil
_recover_dodge_group = RT._h5_groups and RT._h5_groups["local_p_dodge"] ~= nil
_recover_player_visible = P._root:visible() == true
_recover_maniac_visible = P._gauge._info_meter_fill:visible() == true
_recover_dodge_visible = P._gauge._dodge_indicator:visible() == true
'''


class LocalManiacDodgePortTests(unittest.TestCase):
    def test_local_maniac_and_dodge_render_lease_and_stop_the_guard(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(PRELIM + POSITIVE)
        g = lua.globals()

        self.assertAlmostEqual(float(g._pre_rim_alpha), 0.7, places=5,
                               msg="fixture must set radial_info_meter alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rimbg_alpha), 0.5, places=5,
                               msg="fixture must set radial_info_meter_bg alpha after set_color")
        self.assertAlmostEqual(float(g._pre_custom_alpha), 0.8, places=5,
                               msg="fixture must set radial_custom alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rim_ink_alpha), 0.7, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter")
        self.assertAlmostEqual(float(g._pre_rimbg_ink_alpha), 0.5, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter_bg")
        self.assertAlmostEqual(float(g._pre_custom_ink_alpha), 0.8, places=5,
                               msg="set_alpha must survive set_color for radial_custom")

        self.assertIs(bool(g._maniac_bg_exists), True,
                      "owned gauge info-meter background must exist")
        self.assertIs(bool(g._maniac_fill_exists), True,
                      "owned gauge info-meter fill must exist")
        self.assertIs(bool(g._maniac_bg_visible), True,
                      "owned Maniac background must render the hysteria ratio")
        self.assertIs(bool(g._maniac_fill_visible), True,
                      "owned Maniac fill must render the hysteria ratio")
        self.assertGreater(float(g._maniac_fill_w), 0.0,
                           "owned Maniac fill must have a positive width")

        self.assertIs(bool(g._dodge_bg_exists), True,
                      "owned blue dodge background must exist")
        self.assertIs(bool(g._dodge_fill_exists), True,
                      "owned blue dodge indicator must exist")
        self.assertIs(bool(g._dodge_bg_visible), True,
                      "owned dodge background must be visible for ratio .7")
        self.assertIs(bool(g._dodge_fill_visible), True,
                      "owned dodge indicator must be visible for ratio .7")
        ink = g._dodge_ink
        self.assertIsNotNone(ink, "owned dodge indicator must expose its ink")
        if ink is not None:
            self.assertGreaterEqual(float(ink.b), float(ink.r),
                                    "dodge indicator must be blue (b >= r)")

        self.assertIs(bool(g._player_visible), True,
                      "the guard must not yield the LOCAL player block for a leased Maniac meter")
        self.assertIs(bool(g._player_verify), True,
                      "owned player render including Maniac/dodge must certify")

        self.assertIs(bool(g._maniac_group), True,
                      "the local Maniac H5 group must lease radial_info_meter")
        self.assertIs(bool(g._dodge_group), True,
                      "the local dodge H5 group must lease radial_custom")
        self.assertIs(bool(g._maniac_binding), True,
                      "the Maniac binding must be leased and certified")
        self.assertIs(bool(g._dodge_binding), True,
                      "the dodge binding must be leased and certified")

        self.assertAlmostEqual(float(g._rim_alpha), 0.0, places=4,
                               msg="native radial_info_meter must be leased to alpha 0")
        self.assertAlmostEqual(float(g._rimbg_alpha), 0.0, places=4,
                               msg="native radial_info_meter_bg must be leased to alpha 0")
        self.assertAlmostEqual(float(g._custom_alpha), 0.0, places=4,
                               msg="native radial_custom must be leased to alpha 0")
        self.assertIs(bool(g._rim_visible), True,
                      "leasing must not rewrite native radial_info_meter visibility")
        self.assertIs(bool(g._rimbg_visible), True,
                      "leasing must not rewrite native radial_info_meter_bg visibility")
        self.assertIs(bool(g._custom_visible), True,
                      "leasing must not rewrite native radial_custom visibility")
        self.assertIs(bool(g._leaf_identity), True,
                      "the lease must keep the exact same native leaves")

        self.assertIs(bool(g._second_player_visible), True,
                      "stable frames must keep the LOCAL player block visible")
        self.assertAlmostEqual(float(g._second_rim_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._second_rimbg_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._second_custom_alpha), 0.0, places=4)
        self.assertIs(bool(g._second_maniac_group), True,
                      "stable frames must keep the Maniac lease")
        self.assertIs(bool(g._second_dodge_group), True,
                      "stable frames must keep the dodge lease")

    def test_release_restores_exact_alphas_and_recovery_reacquires(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(PRELIM + RELEASE)
        g = lua.globals()

        self.assertAlmostEqual(float(g._pre_rim_alpha), 0.7, places=5,
                               msg="fixture must set radial_info_meter alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rimbg_alpha), 0.5, places=5,
                               msg="fixture must set radial_info_meter_bg alpha after set_color")
        self.assertAlmostEqual(float(g._pre_custom_alpha), 0.8, places=5,
                               msg="fixture must set radial_custom alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rim_ink_alpha), 0.7, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter")
        self.assertAlmostEqual(float(g._pre_rimbg_ink_alpha), 0.5, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter_bg")
        self.assertAlmostEqual(float(g._pre_custom_ink_alpha), 0.8, places=5,
                               msg="set_alpha must survive set_color for radial_custom")

        self.assertAlmostEqual(float(g._positive_rim_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._positive_rimbg_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._positive_custom_alpha), 0.0, places=4)

        self.assertIs(bool(g._release_maniac_hidden), True,
                      "stopping the Maniac source must hide the owned info meter")
        self.assertIs(bool(g._release_dodge_hidden), True,
                      "a zero dodge ratio must hide the owned blue indicator")
        self.assertAlmostEqual(float(g._release_rim_alpha), 0.7, places=5,
                               msg="release must restore the exact radial_info_meter alpha")
        self.assertAlmostEqual(float(g._release_rimbg_alpha), 0.5, places=5,
                               msg="release must restore the exact radial_info_meter_bg alpha")
        self.assertAlmostEqual(float(g._release_custom_alpha), 0.8, places=5,
                               msg="release must restore the exact radial_custom alpha")
        self.assertIs(bool(g._release_maniac_group_gone), True,
                      "stopping Maniac must release the local Maniac H5 group")
        self.assertIs(bool(g._release_dodge_group_gone), True,
                      "stopping dodge must release the local dodge H5 group")
        self.assertIs(bool(g._release_player_visible), True,
                      "releasing the owned decks must keep the player visible")
        self.assertIs(bool(g._release_leaf_identity), True,
                      "release must keep the exact same native leaves")

        self.assertAlmostEqual(float(g._recover_rim_alpha), 0.0, places=4,
                               msg="recovery must reacquire radial_info_meter")
        self.assertAlmostEqual(float(g._recover_rimbg_alpha), 0.0, places=4,
                               msg="recovery must reacquire radial_info_meter_bg")
        self.assertAlmostEqual(float(g._recover_custom_alpha), 0.0, places=4,
                               msg="recovery must reacquire radial_custom")
        self.assertIs(bool(g._recover_maniac_group), True,
                      "recovery must reacquire the Maniac H5 group")
        self.assertIs(bool(g._recover_dodge_group), True,
                      "recovery must reacquire the dodge H5 group")
        self.assertIs(bool(g._recover_player_visible), True,
                      "recovery must keep the player visible")
        self.assertIs(bool(g._recover_maniac_visible), True,
                      "recovery must show the owned Maniac meter again")
        self.assertIs(bool(g._recover_dodge_visible), True,
                      "recovery must show the owned dodge indicator again")


if __name__ == "__main__":
    unittest.main()
