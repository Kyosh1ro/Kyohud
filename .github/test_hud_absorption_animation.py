"""Native absorption blink: the owned contour must pulse with the native alpha.

RED-first contract for the local absorption replacement animation. The native
``HUDTeammate:_animate_update_absorb`` coroutine blinks the two native leaves
``radial_absorb_shield_active`` / ``radial_absorb_health_active`` through
``set_alpha(abs(sin(t * 180)) * 0.25 + 0.75)`` each resume, bracketed by the real
``perk_native_writes`` seam so the leaves are re-masked to alpha 0 before control
returns to the renderer.

KyoHUD already replaces those two native leaves with an owned cyan contour
(``gauge._absorb_armor`` + 4 outline edges, and the per-segment
``_absorb_health`` prefix contours). The contour is currently static (alpha 1),
so the blink is lost. The desired behaviour forwards the actual native alpha
intent (the value the native code wrote before masking, observable as the real
native_visibility entry ``old_value``) onto every *visible* owned contour edge,
without running a full ``gauge:render``/``gauge:_layout``. Geometry, RGB and
primitive identity stay frozen, the native leaves stay masked to alpha 0, and
``gauge:verify`` / ``gauge:verify_perk("absorption")`` keep certifying.

The test drives only the real chunks: the fixture boots the runtime/player/gauge
through ``test_hud_perk_native_writes.fixture``, the live PlayerManager source is
``damage_absorption = 30`` (armor 25/50, health 60/100, so both the armor prefix
and the first health prefix are visible), publication goes through the actual
``HUDManager:set_absorb_active``
relay and an ordinary ``RT:update``, and the animation is the real
``_chain.absorb_health:animate(function(o) _chain.teammate:animate_update_absorb_active(o) end)``
resumed with explicit dt frames. No production state is seeded, no synthetic
certificate is installed, no assertion is skipped.
"""
import unittest

from test_hud_perk_native_writes import fixture


SCRIPT = r'''
managers.player.damage_absorption = function() return 30 end
_mgr:set_absorb_active(_PP, 30)
_RT:update(_mgr, 1.1, 0.1)

local gauge = _P._gauge
local nv = kyohud.hud.native_visibility
local shield_leaf = _chain.absorb_shield
local health_leaf = _chain.absorb_health
local radial = _chain.radial

local function near(a, b, eps)
    if type(a) ~= "number" or type(b) ~= "number" then return a == b end
    return math.abs(a - b) <= (eps or 1e-4)
end

-- Positive state: the owned armor prefix contour and at least one owned health
-- prefix contour are visible, and the exact native absorption lease is held at
-- alpha 0.
_pos_armor_contour_visible = gauge._absorb_armor ~= nil
    and gauge._absorb_armor:visible() == true
_pos_armor_outline_ok = type(gauge._absorb_armor_outline) == "table"
    and gauge._absorb_armor_outline.top ~= nil
    and gauge._absorb_armor_outline.bottom ~= nil
    and gauge._absorb_armor_outline.left ~= nil
    and gauge._absorb_armor_outline.right ~= nil
_pos_health_contours_ok = type(gauge._absorb_health) == "table"
    and #gauge._absorb_health == 4
    and type(gauge._absorb_health_outline) == "table"
    and #gauge._absorb_health_outline == 4
_pos_health_contour_visible = false
for i = 1, 4 do
    local hc = gauge._absorb_health and gauge._absorb_health[i]
    if hc and hc:visible() == true then
        _pos_health_contour_visible = true
    end
end
_pos_lease = _RT._h5_groups ~= nil and _RT._h5_groups.local_p_absorption ~= nil
_pos_binding = _RT._absorption_binding ~= nil
    and _RT._absorption_binding.leased == true
    and _RT._absorption_binding.certified == true
_pos_native_alpha0 = near(shield_leaf:alpha(), 0) and near(health_leaf:alpha(), 0)
_pos_identity = shield_leaf == radial:child("radial_absorb_shield_active")
    and health_leaf == radial:child("radial_absorb_health_active")
_pos_player_visible = _P._root:visible() == true
_pos_player_verify = _P:verify() == true

-- Every visible owned contour edge: the armor prefix plus the per-segment health
-- prefixes (amount 30 = armor 25 + HP 5, so segment 1 only is visible).
local owned_edges = {gauge._absorb_armor}
for _, k in ipairs({"top", "bottom", "left", "right"}) do
    owned_edges[#owned_edges + 1] = gauge._absorb_armor_outline[k]
end
for i = 1, 4 do
    owned_edges[#owned_edges + 1] = gauge._absorb_health[i]
    local hout = gauge._absorb_health_outline[i]
    for _, k in ipairs({"top", "bottom", "left", "right"}) do
        owned_edges[#owned_edges + 1] = hout[k]
    end
end

local function edge_geom_rgb(e)
    local c = e:color()
    return {x = e:x(), y = e:y(), w = e:w(), h = e:h(),
        r = c.r, g = c.g, b = c.b}
end

local owned_edges_before = {}
for i, e in ipairs(owned_edges) do
    owned_edges_before[i] = edge_geom_rgb(e)
end

-- Save G.render / G._layout AFTER setup and count any full redraw, so the
-- animation must forward alpha through a targeted update, never a full render.
local G = getmetatable(gauge)
local raw_render = G.render
local raw_layout = G._layout
_render_calls = 0
_layout_calls = 0
G.render = function(self, ...)
    _render_calls = _render_calls + 1
    return raw_render(self, ...)
end
G._layout = function(self, ...)
    _layout_calls = _layout_calls + 1
    return raw_layout(self, ...)
end

local function nv_intent(leaf)
    for _, e in ipairs(nv._entries) do
        if e.property == "alpha" and e.object == leaf then
            return e.old_value
        end
    end
    return nil
end

local function all_visible_edges_match(intent)
    for _, e in ipairs(owned_edges) do
        if e and e:visible() and not near(e:alpha(), intent, 1e-4) then
            return false
        end
    end
    return true
end

local function geom_rgb_unchanged()
    for i, e in ipairs(owned_edges) do
        local b = owned_edges_before[i]
        local c = e:color()
        if not near(e:x(), b.x) or not near(e:y(), b.y)
            or not near(e:w(), b.w) or not near(e:h(), b.h)
            or not near(c.r, b.r) or not near(c.g, b.g) or not near(c.b, b.b) then
            return false
        end
    end
    return true
end

-- The actual native animation on the real teammate self.
_chain.absorb_health:animate(function(o)
    _chain.teammate:animate_update_absorb_active(o)
end)

_KY_step_animations(1.0)
_step1_shield_intent = nv_intent(shield_leaf)

-- A second settling frame drives current_absorb to the published amount so the
-- following frames stop running the native set_color (which resets alpha to 1)
-- and forward the genuine blink intent instead.
_KY_step_animations(1.0)

_KY_step_animations(0.17)
_step2_shield_intent = nv_intent(shield_leaf)
_step2_health_intent = nv_intent(health_leaf)
_step2_visible_match = all_visible_edges_match(_step2_shield_intent)
_step2_verify = gauge:verify() == true
_step2_verify_perk = gauge:verify_perk("absorption") == true
_step2_native_alpha0 = near(shield_leaf:alpha(), 0) and near(health_leaf:alpha(), 0)
_step2_geom_rgb_unchanged = geom_rgb_unchanged()

_KY_step_animations(0.13)
_step3_shield_intent = nv_intent(shield_leaf)
_step3_health_intent = nv_intent(health_leaf)
_step3_visible_match = all_visible_edges_match(_step3_shield_intent)
_step3_verify = gauge:verify() == true
_step3_verify_perk = gauge:verify_perk("absorption") == true
_step3_native_alpha0 = near(shield_leaf:alpha(), 0) and near(health_leaf:alpha(), 0)
_step3_geom_rgb_unchanged = geom_rgb_unchanged()

-- The blink must actually move between settled frames (never hardcode sine).
_intents_changed = type(_step2_shield_intent) == "number"
    and type(_step3_shield_intent) == "number"
    and not near(_step2_shield_intent, _step3_shield_intent, 1e-4)
_shield_health_agree = near(_step2_shield_intent, _step2_health_intent, 1e-4)
    and near(_step3_shield_intent, _step3_health_intent, 1e-4)
_intents_in_range = type(_step2_shield_intent) == "number"
    and _step2_shield_intent > 0 and _step2_shield_intent <= 1
    and type(_step3_shield_intent) == "number"
    and _step3_shield_intent > 0 and _step3_shield_intent <= 1
_anim_only_no_full_redraw = (_render_calls == 0 and _layout_calls == 0)

-- A following ordinary runtime update must preserve the last pulse, not reset
-- the contour back to a stale static alpha.
_RT:update(_mgr, 1.2, 0.1)
_preserve_last_pulse = all_visible_edges_match(_step3_shield_intent)

-- Corrupt a visible contour edge between resumes: the targeted verifier must
-- fail closed, restore the native leaves and never auto-repair the geometry.
local corrupt = gauge._absorb_armor
corrupt:set_shape(0, 0, 0, 0)
_corrupt_w_now = corrupt:w()

local render_before = _render_calls
local layout_before = _layout_calls
_KY_step_animations(0.1)
_corrupt_targeted_false = _P:verify_perk("absorption") == false
_corrupt_binding_dropped = (not _RT._absorption_binding)
    or (_RT._absorption_binding.leased ~= true
        or _RT._absorption_binding.certified ~= true)
_corrupt_group_released = _RT._h5_groups == nil
    or _RT._h5_groups.local_p_absorption == nil
_corrupt_native_restored = (not near(shield_leaf:alpha(), 0, 1e-4))
    and shield_leaf:visible() == true
_corrupt_no_autorepair = (corrupt:w() == 0) and (gauge._absorb_armor == corrupt)
_corrupt_no_full_redraw = (_render_calls == render_before
    and _layout_calls == layout_before)
_anim_error = _KY_ANIM_ERROR
'''


class AbsorptionAnimationPulseTests(unittest.TestCase):
    def test_native_blink_forwards_alpha_to_owned_contour_without_redraw(self):
        lua = fixture()
        lua.execute(SCRIPT)
        g = lua.globals()

        # Positive setup: owned armor+HP contours and the exact native lease.
        self.assertTrue(bool(g._pos_armor_contour_visible),
                        "amount 30 must render the owned armor prefix")
        self.assertTrue(bool(g._pos_armor_outline_ok),
                        "the owned armor contour must expose all four outline edges")
        self.assertTrue(bool(g._pos_health_contours_ok),
                        "the owned health contour primitives must exist")
        self.assertTrue(bool(g._pos_health_contour_visible),
                        "amount 30 (armor 25 + HP 5) must render at least one owned "
                        "health segment contour")
        self.assertTrue(bool(g._pos_lease),
                        "the local absorption H5 group must be leased")
        self.assertTrue(bool(g._pos_binding),
                        "the absorption binding must be leased and certified")
        self.assertTrue(bool(g._pos_native_alpha0),
                        "the native absorb leaves must be leased to alpha 0")
        self.assertTrue(bool(g._pos_identity),
                        "the exact native absorb leaf identities must be retained")
        self.assertTrue(bool(g._pos_player_visible),
                        "the owned player must stay visible")
        self.assertTrue(bool(g._pos_player_verify),
                        "the owned player render must certify")

        # The native blink must be meaningful and shared by both leaves.
        self.assertTrue(bool(g._intents_changed),
                        "the native blink intent must change across settled frames")
        self.assertTrue(bool(g._shield_health_agree),
                        "shield and health leaves must publish the same blink intent")
        self.assertTrue(bool(g._intents_in_range),
                        "the blink intent must stay a finite ratio in (0, 1]")

        # Core RED: the visible owned contour must pulse with the native intent.
        self.assertTrue(bool(g._step2_visible_match),
                        "owned visible contour edges must match the .17-frame "
                        "native blink intent instead of staying static alpha 1")
        self.assertTrue(bool(g._step3_visible_match),
                        "owned visible contour edges must match the .13-frame "
                        "native blink intent instead of staying static alpha 1")

        # Invariants that must keep holding through every blink resume.
        for step in ("2", "3"):
            with self.subTest(blink_frame=step):
                self.assertTrue(bool(g["_step%s_native_alpha0" % step]),
                                "native absorb leaves must stay masked to alpha 0")
                self.assertTrue(bool(g["_step%s_geom_rgb_unchanged" % step]),
                                "contour geometry and RGB must not change while pulsing")
                self.assertTrue(bool(g["_step%s_verify" % step]),
                                "gauge:verify() must keep certifying the pulse")
                self.assertTrue(bool(g["_step%s_verify_perk" % step]),
                                "gauge:verify_perk('absorption') must keep certifying")

        self.assertTrue(bool(g._anim_only_no_full_redraw),
                        "the native animation must not run a full gauge render/_layout")

        # A following ordinary update keeps the last pulse.
        self.assertTrue(bool(g._preserve_last_pulse),
                        "an ordinary RT:update must preserve the last pulse, not "
                        "reset the owned contour to a stale static alpha")

        # Corruption between resumes fails the targeted verifier, restores the
        # native leaves and never auto-repairs.
        self.assertEqual(float(g._corrupt_w_now), 0.0,
                         "the visible contour edge must actually be corrupted")
        self.assertTrue(bool(g._corrupt_targeted_false),
                        "a corrupted visible edge must fail the targeted verifier")
        self.assertTrue(bool(g._corrupt_binding_dropped),
                        "the failed certification must drop the absorption binding")
        self.assertTrue(bool(g._corrupt_group_released),
                        "the failed certification must release the absorption group")
        self.assertTrue(bool(g._corrupt_native_restored),
                        "the failed certification must restore the native leaves")
        self.assertTrue(bool(g._corrupt_no_autorepair),
                        "the resume must not auto-repair the corrupted geometry")
        self.assertTrue(bool(g._corrupt_no_full_redraw),
                        "the corruption resume must not trigger a full render/_layout")
        self.assertIsNone(g._anim_error,
                          "the native absorption coroutine must not raise Lua errors")


    def test_releasing_absorption_clears_saved_pulse(self):
        lua = fixture()
        lua.execute(r"""
        managers.player.damage_absorption = function() return 30 end
        _mgr:set_absorb_active(_PP, 30)
        _RT:update(_mgr, 1.1, .1)
        _chain.absorb_health:animate(function(o)
            _chain.teammate:animate_update_absorb_active(o)
        end)
        _KY_step_animations(1)
        _KY_step_animations(1)
        _KY_step_animations(.17)
        local gauge = _P._gauge
        assert(type(gauge._absorb_pulse_armor) == 'number')
        assert(type(gauge._absorb_pulse_health) == 'number')
        _RT:_release_local_absorption()
        assert(gauge._absorb_pulse_armor == nil)
        assert(gauge._absorb_pulse_health == nil)
        assert(_RT._absorption_binding == nil)
        """)

    def test_pulse_probe_records_real_work_only_during_capture(self):
        lua = fixture()
        lua.execute(r"""
        managers.player.damage_absorption = function() return 30 end
        _mgr:set_absorb_active(_PP, 30)
        _RT:update(_mgr, 1.1, .1)
        local original_open = io.open
        io.open = function(path)
            if path == ModPath .. 'KYO_RESIDUAL_PERF' then
                return {close = function() end}
            end
        end
        _RT:_residual_load()
        io.open = original_open
        local probe = _RT._residual_probe
        assert(probe and not probe.active)
        _chain.absorb_health:animate(function(o)
            _chain.teammate:animate_update_absorb_active(o)
        end)
        _KY_step_animations(1)
        _KY_step_animations(1)
        assert(probe.phases.perk_owned_apply.count == 0)
        probe.active = true
        _KY_step_animations(.17)
        assert(probe.phases.perk_owned_apply.count > 0)
        assert(probe.phases.perk_owned_verify.count > 0)
        local reports = {}
        log = function(s) reports[#reports + 1] = s end
        _RT:_residual_finish()
        assert(probe.done)
        assert(table.concat(reports, ' '):find('perk_owned_apply', 1, true))
        local count = probe.phases.perk_owned_apply.count
        _KY_step_animations(.13)
        assert(probe.phases.perk_owned_apply.count == count)
        """)


if __name__ == "__main__":
    unittest.main()
