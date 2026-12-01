"""The owned crew deck indicators are proved every pass, rewritten only on change.

``_sync_crew_perkdeck`` runs on every frame for every card. Rewriting about
forty primitives per card per frame, and re-reading the shape and colour of
primitives that draw nothing, was the largest steady cost and source of
garbage in the runtime update. The proof itself is unchanged: any drift on a
shown primitive, or a hidden one made visible, still fails ``verify_deck`` and
triggers the full render.

Fixture: ``test_hud_crew_perkdeck._runtime`` (real crew stack, remote human at
native slot 2) with an active remote absorption leaf.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_crew_perkdeck import _runtime

ACTIVE = r'''
    local leaf = deck_radial:bitmap({name = "radial_absorb_shield_active"})
    leaf:set_shape(0, 0, 40, 40); leaf:set_visible(true); leaf:set_alpha(1)
    C:update(managers.hud, 1.2, 0.05)
    R:update(managers.hud, 1.3, 0.05)
    R:update(managers.hud, 1.4, 0.05)
    card = C._cards[2]
    shown = card._deck_kingpin_shield
    hidden = card._deck_hacker_fill
    assert(shown:visible() and not hidden:visible() and card:verify_deck(), "fixture")
    writes, reads = 0, 0
    for _, key in ipairs({"_deck_kingpin_shield", "_deck_hacker_fill", "_deck_damage_top"}) do
        local prim = card[key]
        for _, setter in ipairs({"set_shape", "set_color", "set_alpha", "set_visible"}) do
            local raw = prim[setter]
            prim[setter] = function(...) writes = writes + 1; return raw(...) end
        end
    end
    for _, getter in ipairs({"x", "color"}) do
        local raw = hidden[getter]
        hidden[getter] = function(...) reads = reads + 1; return raw(...) end
    end
'''


def _active():
    lua = _runtime()
    lua.execute(ACTIVE)
    return lua


class CrewPerkdeckCostTests(unittest.TestCase):
    def test_unchanged_frames_prove_without_rewriting(self):
        lua = _active()
        lua.execute(r'''
            for frame = 1, 30 do
                R:update(managers.hud, 1.4 + frame / 60, 1 / 60)
            end
            assert(shown:visible() and card:verify_deck() and C:_verify_render())
            assert(R._h5_groups.crew_deck_2, "the native leaf stays leased")
            _writes, _reads = writes, reads
        ''')
        g = lua.globals()
        self.assertEqual(int(g._writes), 0,
            "unchanged deck inputs must not rewrite the owned primitives")
        self.assertEqual(int(g._reads), 0,
            "a hidden primitive is proved hidden without reading its shape or colour")

    def test_drift_on_a_shown_primitive_is_repaired_by_a_full_render(self):
        lua = _active()
        lua.execute(r'''
            local x = shown:x()
            shown:set_shape(x + 7, shown:y(), shown:w(), shown:h())
            assert(not card:verify_deck(), "drift on a shown primitive fails the proof")
            R:update(managers.hud, 1.5, 0.05)
            assert(shown:x() == x and card:verify_deck() and C:_verify_render())
        ''')

    def test_a_hidden_primitive_made_visible_fails_the_proof(self):
        lua = _active()
        lua.execute(r'''
            hidden:set_visible(true)
            assert(not card:verify_deck(), "a hidden primitive shown by someone else is drift")
            R:update(managers.hud, 1.5, 0.05)
            assert(not hidden:visible() and card:verify_deck() and C:_verify_render())
        ''')

    def test_changed_inputs_are_rendered(self):
        lua = _active()
        lua.execute(r'''
            local health = deck_radial:bitmap({name = "radial_absorb_health_active"})
            health:set_shape(0, 0, 40, 40); health:set_visible(true); health:set_alpha(1)
            assert(not card._deck_kingpin_health:visible())
            R:update(managers.hud, 1.5, 0.05)
            assert(card._deck_kingpin_health:visible() and card:verify_deck(),
                "a new deck input is rendered on the next pass")
            deck_radial:child("radial_absorb_shield_active"):set_visible(false)
            R:update(managers.hud, 1.6, 0.05)
            R:update(managers.hud, 1.7, 0.05)
            assert(not shown:visible() and card._deck_kingpin_health:visible()
                and card:verify_deck() and C:_verify_render())
        ''')

    def test_a_resized_card_is_rendered_again(self):
        lua = _active()
        lua.execute(r'''
            local before = shown:w()
            local g = card._geo
            card._geo = {x = g.x, y = g.y, w = g.w * 0.8, h = g.h * 0.8}
            assert(card:_render_perkdeck() and card:verify_deck())
            assert(shown:visible() and shown:w() < before, "the indicator follows the new card size")
            card._geo = g
            assert(card:_render_perkdeck() and shown:w() == before and card:verify_deck())
        ''')


if __name__ == "__main__":
    unittest.main()
