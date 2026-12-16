"""Remote Maniac publications must not expose the native meter over a crew card.

Scope: a remote human teammate's hysteria meter. The native
``HUDManager:set_info_meter(slot, data)`` relay rewrites ``radial_info_meter_bg``
with ``set_color`` (which resets alpha to 1) and schedules a 0.2 s tween that
does the same to ``radial_info_meter`` on every resume. While the owned crew
card holds both leaves through its ``crew_deck_<slot>`` alpha lease, neither
write may make the native meter visible, break the lease or yield the card.

Fixture model:
- ``test_hud_crew_online_native.online_runtime`` builds the real crew stack with
  a remote human at native slot 2 / card position 2.
- ``test_hud_local_maniac_dodge.NATIVE_CLASS_FIXTURE`` supplies the scheduler and
  the portable native ``HUDTeammate:set_info_meter`` body; no test logic is
  inserted into it.
- ``lua/hud/actors.lua`` and ``lua/hud/perk_native_writes.lua`` are loaded in
  their real RequiredScript contexts so the genuine wrappers are installed.

Every assertion on native alpha/visibility is made *before* an update that
could repair it. A simulated transition is not an in-engine validation.
"""
from pathlib import Path
import unittest

from test_hud_crew_native_colors import ACTORS, NATIVE_WRITERS, SCHEDULER, SEAM
from test_hud_crew_online_native import online_runtime
from test_hud_local_maniac_dodge import NATIVE_CLASS_FIXTURE

INFO_METER_BODY = NATIVE_CLASS_FIXTURE[
    NATIVE_CLASS_FIXTURE.index("function HUDTeammate:set_info_meter(data)"):]

REMOTE_METER = r'''
function HUDManager:set_info_meter(i, data)
    self._teammate_panels[i or HUDManager.PLAYER_PANEL]:set_info_meter(data)
end
''' + INFO_METER_BODY + r'''
-- The native ally block sits where the owned crew band is drawn, so the
-- native-priority guard sees every exposed deck leaf as a real overlap.
A = kyohud.hud.actors; R = kyohud.hud.runtime; C = kyohud.hud.crew
local cr = C._root
local ep = _crew_entry._panel
ep:set_shape(cr:x(), cr:y(), cr:w(), cr:h())
local player = ep:child("player")
player:set_shape(0, 0, cr:w(), cr:h())
local radial = _crew_entry._radial_health_panel
radial:set_shape(0, 0, cr:w(), cr:h())
_crew_radial = radial
_crew_meter = radial:bitmap({name = "radial_info_meter"})
_crew_meter_bg = radial:bitmap({name = "radial_info_meter_bg"})
_meter_alpha_writes, _meter_native_colors, _meter_masks = 0, 0, 0
for _, leaf in ipairs({_crew_meter, _crew_meter_bg}) do
    leaf:set_shape(0, 0, 60, 60)
    leaf:set_color(Color(1, 0, 1, 1))
    leaf:set_alpha(1)
    leaf:set_visible(false)
    local raw_color, raw_alpha = leaf.set_color, leaf.set_alpha
    leaf.set_color = function(self, c)
        raw_color(self, c)
        self._alpha = c.a  -- Diesel's Color alpha also resets alpha().
        _meter_native_colors = _meter_native_colors + 1
    end
    leaf.set_alpha = function(self, a)
        _meter_alpha_writes = _meter_alpha_writes + 1
        if a == 0 then _meter_masks = _meter_masks + 1 end
        return raw_alpha(self, a)
    end
end
kyohud.hud._installed_hooks.KyohHUD_Actors_InfoMeter = nil
'''

READY = r'''
    local mgr = managers.hud
    mgr:set_teammate_health(2, {current = .7, total = 1})
    mgr:set_teammate_armor(2, {current = .8, total = 1})
    R:update(mgr, 1.1, .1)
    assert(C:_verify_render() and C._cards[2].root:visible(), "owned ally card")
    assert(R._h5_groups.crew_2, "genuine held crew lease")
    _meter_alpha_writes, _meter_native_colors = 0, 0
    function _deck_group() return R._h5_groups and R._h5_groups.crew_deck_2 end
    function _exposed(leaf) return leaf:visible() == true and leaf:alpha() > 0 end
'''

# A remote Maniac whose meter was already published before the card owned it.
ACTIVE = r'''
    local mgr = managers.hud
    _crew_meter_bg:set_color(Color(1, .8, 1, 1)); _crew_meter_bg:set_visible(true)
    _crew_meter:set_color(Color(1, .5, 1, 1)); _crew_meter:set_visible(true)
    R:update(mgr, 1.2, .1)
    assert(_deck_group() and _crew_meter:alpha() == 0 and _crew_meter_bg:alpha() == 0,
        "ordinary sync leases the already published meter")
    assert(C._cards[2]._deck_maniac:visible() and C._root:visible() and C:_verify_render())
    _meter_alpha_writes, _meter_native_colors = 0, 0
'''


def remote_maniac_runtime(active=True, extra=""):
    lua = online_runtime()
    lua.execute(SCHEDULER + NATIVE_WRITERS + REMOTE_METER + extra)
    lua.globals().RequiredScript = "lib/managers/hudmanagerpd2"
    lua.execute(ACTORS.read_text(encoding="utf-8-sig"))
    seam = SEAM.read_text(encoding="utf-8-sig")
    for context in ("lib/managers/hud/hudteammate", "lib/managers/hudmanagerpd2"):
        lua.globals().RequiredScript = context
        lua.execute(seam)
    lua.execute(READY)
    if active:
        lua.execute(ACTIVE)
    return lua


class CrewRemoteManiacTests(unittest.TestCase):
    def test_modified_publication_and_deferred_resumes_keep_the_held_lease(self):
        lua = remote_maniac_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local group = _deck_group()
            local nv = kyohud.hud.native_visibility
            local raw_release, releases = nv.release, 0
            nv.release = function(self, owner, gen)
                if owner == group.owner then releases = releases + 1 end
                return raw_release(self, owner, gen)
            end
            mgr:set_info_meter(2, {current = .9, total = 1, max = 1})
            assert(_crew_meter_bg:color().r == 1 and _crew_meter_bg:visible(),
                "native background payload must be written unchanged")
            assert(_crew_meter_bg:alpha() == 0,
                "remote publication exposed the native background before any update")
            assert(_crew_meter:alpha() == 0, "foreground lease must survive the publication")
            for step = 1, 3 do
                _KY_step_animations(.05)
                assert(_KY_ANIM_ERROR == nil, tostring(_KY_ANIM_ERROR))
                assert(_crew_meter:color().r > .5 and _crew_meter:visible())
                assert(_crew_meter:alpha() == 0,
                    "deferred resume " .. step .. " exposed the native foreground before any update")
            end
            _KY_step_animations(.1)
            assert(_KY_ANIM_ERROR == nil and _crew_meter:color().r == .9 and _crew_meter:alpha() == 0,
                "final tween write")
            assert(_deck_group() == group and releases == 0, "the held lease is never released")
            assert(C._root:visible() and C._cards[2].root:visible())
            -- Throttled frame first, then a presented frame: nothing to repair.
            R:update(mgr, 1.21, .01)
            assert(C._update_ran_now == false and _deck_group() == group and C._root:visible())
            R:update(mgr, 1.3, .09)
            assert(C._update_ran_now == true and C:_verify_render() and C._root:visible())
            assert(_deck_group() == group and releases == 0)
            assert(C._cards[2]._deck_maniac:visible())
            assert(_crew_entry._radial_health_panel == _crew_radial, "native panel field restored")
        ''')

    def test_initial_publication_is_owned_before_any_update(self):
        lua = remote_maniac_runtime(active=False)
        lua.execute(r'''
            local mgr = managers.hud
            assert(_deck_group() == nil and not C._cards[2]._deck_maniac:visible())
            mgr:set_info_meter(2, {current = .4, total = .6, max = 1})
            assert(_crew_meter_bg:visible() and _crew_meter_bg:color().r == .6)
            assert(not _exposed(_crew_meter_bg),
                "first remote publication exposed the native background before any update")
            local card = C._cards[2]
            assert(_deck_group() and card._deck_maniac_bg:visible(),
                "the owned total replaces the native background in the same call")
            assert(math.abs(card._deck_maniac_bg:w() - .6 * card._ar_bg:w()) < .02)
            assert(not card._deck_maniac:visible(), "the current starts at its native zero before the tween")
            for step = 1, 4 do
                _KY_step_animations(.05)
                assert(_KY_ANIM_ERROR == nil, tostring(_KY_ANIM_ERROR))
                assert(not _exposed(_crew_meter),
                    "first tween resume " .. step .. " exposed the native foreground")
                assert(not _exposed(_crew_meter_bg))
            end
            assert(_crew_meter:visible() and _crew_meter:color().r == .4)
            R:update(mgr, 1.21, .01)
            assert(C._root:visible() and C._cards[2].root:visible(), "the guard never yields the card")
            R:update(mgr, 1.3, .09)
            assert(C:_verify_render() and C._root:visible() and C._cards[2]._deck_maniac:visible())
            assert(_crew_meter:alpha() == 0 and _crew_meter_bg:alpha() == 0)
        ''')

    def test_sustained_publications_never_show_both_huds_at_a_frame_end(self):
        lua = remote_maniac_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local dt = 1 / 60
            local stacks = {.9, .3, .7, .1, .6}
            local hidden, leaked = 0, 0
            for frame = 1, 150 do
                local t = 1.3 + frame * dt
                if frame % 30 == 1 then
                    local current = stacks[(frame - 1) / 30 + 1]
                    mgr:set_info_meter(2, {current = current, total = 1, max = 1})
                end
                _KY_step_animations(dt)
                assert(_KY_ANIM_ERROR == nil, tostring(_KY_ANIM_ERROR))
                R:update(mgr, t, dt)
                if not (C._root:visible() and C._cards[2].root:visible()) then hidden = hidden + 1 end
                if _exposed(_crew_meter) or _exposed(_crew_meter_bg)
                    or _crew_health:alpha() ~= 0 or _crew_shield:alpha() ~= 0 then
                    leaked = leaked + 1
                end
            end
            _hidden, _leaked = hidden, leaked
        ''')
        g = lua.globals()
        self.assertEqual(int(g._hidden), 0,
            "the owned ally card must stay visible through every remote publication")
        self.assertEqual(int(g._leaked), 0,
            "no native ally leaf may be visible at a frame end while the card is shown")

    def test_deferred_resume_does_not_remask_after_owner_loss(self):
        for loss in ("external_alpha", "peer_replaced", "disabled"):
            with self.subTest(loss=loss):
                lua = remote_maniac_runtime()
                lua.globals().loss = loss
                lua.execute(r'''
                    local mgr = managers.hud
                    mgr:set_info_meter(2, {current = .9, total = 1, max = 1})
                    local session = managers.network:session()
                    if loss == "external_alpha" then
                        _crew_meter:set_alpha(.00001)
                    elseif loss == "peer_replaced" then
                        local old = session:peer(2)
                        session:_register_peer(getmetatable(old):new(2, "other", 1, 0, nil))
                        assert(session:peer(2) ~= old)
                    else
                        kyohud.settings.enable_crew = false
                    end
                    local writes, masks = _meter_alpha_writes, _meter_masks
                    _KY_step_animations(.05)
                    assert(_KY_ANIM_ERROR == nil and _crew_meter:color().r > .5)
                    assert(_crew_meter:alpha() == 1 and _meter_masks == masks,
                        "a stale or externally changed lease cannot authorize a remask")
                    if loss == "external_alpha" then
                        -- The broken lease is returned whole in the same batch.
                        assert(_deck_group() == nil and _crew_meter_bg:alpha() == 1)
                    else
                        assert(_meter_alpha_writes == writes, "no write at all once the owner is gone")
                    end
                    assert(_crew_entry._radial_health_panel == _crew_radial)
                ''')

    def test_refused_alpha_write_restores_the_native_meter(self):
        lua = remote_maniac_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local raw_alpha = _crew_meter_bg.set_alpha
            _crew_meter_bg.set_alpha = function(self, a)
                if a == 0 then return false end
                return raw_alpha(self, a)
            end
            mgr:set_info_meter(2, {current = .9, total = 1, max = 1})
            assert(_crew_meter_bg:alpha() == 1, "the refused write leaves the native payload")
            assert(_deck_group() == nil and _crew_meter:alpha() > 0,
                "the whole deck lease is returned to the native meter")
            _crew_meter_bg.set_alpha = raw_alpha
            _KY_step_animations(.3)
            R:update(mgr, 1.3, .1)
            R:update(mgr, 1.4, .1)
            assert(_deck_group() and _crew_meter:alpha() == 0 and _crew_meter_bg:alpha() == 0)
            assert(C:_verify_render() and C._root:visible() and C._cards[2]._deck_maniac:visible())
        ''')

    def test_emptied_meter_returns_the_leaves_without_error(self):
        lua = remote_maniac_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            mgr:set_info_meter(2, {current = 0, total = 0, max = 1})
            assert(not _crew_meter_bg:visible() and not _exposed(_crew_meter_bg))
            _KY_step_animations(.3)
            assert(_KY_ANIM_ERROR == nil and not _crew_meter:visible())
            R:update(mgr, 1.3, .1)
            R:update(mgr, 1.4, .1)
            assert(_deck_group() == nil and not C._cards[2]._deck_maniac:visible())
            assert(C:_verify_render() and C._root:visible())
            assert(_crew_meter:alpha() > 0 and _crew_meter_bg:alpha() > 0, "alpha handed back")
        ''')

    def test_local_player_panel_publication_is_not_treated_as_remote(self):
        lua = remote_maniac_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local slot = HUDManager.PLAYER_PANEL
            local ep = panel_double:panel({name = "native_local"})
            local radial = ep:panel({name = "player"}):panel({name = "radial_health_panel"})
            local fg = radial:bitmap({name = "radial_info_meter"})
            local bg = radial:bitmap({name = "radial_info_meter_bg"})
            fg:set_color(Color(1, 0, 1, 1)); bg:set_color(Color(1, 0, 1, 1))
            local entry = setmetatable({_panel = ep, _id = slot,
                _radial_health_panel = radial}, {__index = HUDTeammate})
            mgr._teammate_panels[slot] = entry
            local before = _meter_alpha_writes
            mgr:set_info_meter(nil, {current = .5, total = .5, max = 1})
            _KY_step_animations(.3)
            assert(_KY_ANIM_ERROR == nil and bg:color().r == .5 and fg:color().r == .5)
            assert(_meter_alpha_writes == before and _crew_meter:alpha() == 0)
            assert(entry._radial_health_panel == radial)
        ''')

    def test_native_slot_can_differ_from_the_owned_card_position(self):
        lua = remote_maniac_runtime(active=False)
        lua.execute(r'''
            local mgr = managers.hud
            local panels = mgr._teammate_panels
            panels[2], panels[3] = panels[3], panels[2]
            _crew_entry._id = 3
            for _, actor in ipairs(managers.criminals:characters()) do
                if actor.data.panel_id == 2 then actor.data.panel_id = 3
                elseif actor.data.panel_id == 3 then actor.data.panel_id = 2 end
            end
            A:refresh_crew(mgr, 2)
            mgr:set_teammate_health(3, {current = .7, total = 1})
            mgr:set_teammate_armor(3, {current = .8, total = 1})
            R:update(mgr, 2, .1)
            local shown = C._native_coverage[2]
            assert(shown and shown.valid and shown.slot == 3 and shown.peer_id == 2)
            mgr:set_info_meter(3, {current = .4, total = .6, max = 1})
            _KY_step_animations(.3)
            R:update(mgr, 2.1, .1)
            assert(C._cards[2]._deck_maniac:visible(),
                "the indicator belongs to the card presenting that peer, not to card[slot]")
            assert(not C._cards[3]._deck_maniac:visible())
            local group = R._h5_groups.crew_deck_3
            assert(group and group.entry_panel == _crew_entry._panel,
                "the lease is keyed by the native slot that owns the leaves")
            assert(_crew_meter:alpha() == 0 and _crew_meter_bg:alpha() == 0)
            mgr:set_info_meter(3, {current = .9, total = 1, max = 1})
            assert(_crew_meter_bg:alpha() == 0 and R._h5_groups.crew_deck_3 == group)
            assert(C._root:visible() and C._cards[2].root:visible())
        ''')


if __name__ == "__main__":
    unittest.main()
