"""A state header must not hide the crew while the buff row is one draw behind.

The combat panel lays its buff row out against the band the crew cards had at
its last draw. When a state header appears (an ally starts an interaction or
goes down) during a crew poll, the row still sits where the taller band now
reaches. ``_combat_conflict`` then hid every card until the next poll, half a
second later, and the native teammate HUD came back for that long.

Session model: ``test_hud_crew_online_disappearance`` (real crew, actors, core
and buff chunks, remote human at slot 2, one visible buff at the default
position). Frames follow the real hook order: the combat panel's own 0.05 s
accumulator may draw first, then the runtime updates. Every frame end is
observed. A simulated transition is not an in-engine validation.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_crew import ROOT
from test_hud_crew_online_ammo import _crew_lua, RENDER_SETUP, ACTORS_PATH
from test_hud_crew_online_disappearance import (
    BUFF_SETUP, CORE_SETUP, EXTRA_SETUP, RESET_HOOKS, SESSION_SETUP)

NATIVE_PROGRESS = r'''
    function HUDManager:teammate_progress(peer_id, type_index, enabled, tweak_data_id, timer, success) end
    local CriminalsManager = getmetatable(managers.criminals)
    function CriminalsManager:character_data_by_peer_id(peer_id)
        for _, rec in ipairs(self:characters()) do
            if rec.peer_id == peer_id and rec.taken then return rec.data end
        end
    end
    kyohud.hud._installed_hooks.KyohHUD_Actors_Progress = nil
'''

FRAMES = r'''
    _G._now = 0
    TimerManager = {game = function() return {time = function() return _G._now end} end}
    local real_draw = kyohud.draw
    _draws = 0
    kyohud.draw = function(self, ...)
        _draws = _draws + 1
        return real_draw(self, ...)
    end
    function _run_frames(first, last, event_frame, event)
        local dt = 1 / 60
        local hidden, leaked, header_seen = 0, 0, false
        for frame = first, last do
            local t = frame * dt
            _G._now = t
            if frame == event_frame then event() end
            _draw_acc = (_draw_acc or 0) + dt
            if _draw_acc >= 0.05 then
                _draw_acc = 0
                kyohud:draw()
            end
            R:update(managers.hud, t, dt)
            if C._root:visible() ~= true or C._cards[2].root:visible() ~= true then
                hidden = hidden + 1
            end
            for _, leaf in ipairs(covered_targets) do
                if leaf:alpha() ~= 0 then leaked = leaked + 1; break end
            end
            if C._cards[2]._status_text:visible() or C._cards[2]._interaction_text:visible() then header_seen = true end
        end
        return hidden, leaked, header_seen
    end
'''


def _session(width=1920, height=1080):
    lua, ok = _crew_lua()
    assert ok, "lua/hud/crew.lua must exist"
    lua.execute(RENDER_SETUP)
    lua.execute(EXTRA_SETUP)
    lua.execute(NATIVE_PROGRESS)
    lua.execute(RESET_HOOKS)
    actors_src = ACTORS_PATH.read_text(encoding="utf-8-sig")
    for context in ("lib/managers/playermanager", "lib/managers/hudmanagerpd2"):
        lua.globals().RequiredScript = context
        lua.execute(actors_src)
    lua.execute(CORE_SETUP)
    for relative in (
        "lua/ky_buff_presentation.lua",
        "lua/core.lua",
        "lua/ky_buff_render.lua",
        "lua/ky_killfeed_render.lua",
    ):
        lua.execute((ROOT / relative).read_text(encoding="utf-8-sig"))
    lua.execute(SESSION_SETUP.replace("__W__", str(width)).replace("__H__", str(height)))
    lua.execute(BUFF_SETUP)
    lua.execute(FRAMES)
    # Stabilize: first polls, first yield of the buff row, first leases.
    lua.execute("_run_frames(0, 119)")
    g = lua.globals()
    assert g.C._root.visible(g.C._root), "fixture: the crew is visible once stabilized"
    return lua


EVENTS = {
    "interaction": 'managers.hud:teammate_progress(2, 1, true, "revive", 6, false)',
    "ally_down": 'managers.hud:set_teammate_condition(2, "mugshot_downed", "DOWNED")',
}


class CrewHeaderBuffLagTests(unittest.TestCase):
    def test_a_header_on_any_frame_never_hides_the_crew(self):
        for name, event in EVENTS.items():
            for offset in range(0, 36):
                with self.subTest(event=name, offset=offset):
                    lua = _session()
                    lua.execute(r'''
                        _hidden, _leaked, _header = _run_frames(120, 260, %d, function()
                            %s
                        end)
                        _yielded = _buff_frame_y ~= nil and _buff_frame_y < _default_y - 0.01
                    ''' % (150 + offset, event))
                    g = lua.globals()
                    self.assertIs(bool(g._header), True, "fixture: status or inline action shown")
                    self.assertEqual(int(g._hidden), 0,
                        "the crew must stay visible when a state header appears")
                    self.assertEqual(int(g._leaked), 0,
                        "the native teammate leaves must stay covered at every frame end")
                    self.assertIs(bool(g._yielded), True, "the buff row still yields above the band")

    def test_a_real_obstacle_still_hides_the_crew_and_costs_one_draw_per_poll(self):
        lua = _session()
        lua.execute(r'''
            local lc = C._layout_cache
            -- The combat panel clears and redraws its own children: keep one
            -- that sits on the cards themselves and never yields.
            _G._keep_obstacle = function()
                local kept = kyohud._panel:child("foreign_overlap")
                if not kept then
                    kept = kyohud._panel:rect({name = "foreign_overlap"})
                    kept:set_shape(lc.x + 10, lc.y + lc.card_h - 30, 40, 20)
                    kept:set_visible(true)
                end
            end
            _G._keep_obstacle()
            local real_draw = kyohud.draw
            kyohud.draw = function(self, ...)
                local result = real_draw(self, ...)
                _G._keep_obstacle()
                return result
            end
            _draws = 0
            _hidden = _run_frames(120, 239)
            _still_conflict = C._conflict == true and C._root:visible() == false
            -- 2 s: 40 ordinary draws, plus at most one settling draw per 0.5 s poll.
            _extra_draws = _draws - 40
        ''')
        g = lua.globals()
        self.assertIs(bool(g._still_conflict), True,
            "an obstacle that does not yield keeps the crew hidden")
        self.assertGreater(int(g._hidden), 60)
        self.assertLessEqual(int(g._extra_draws), 5,
            "settling the layout costs at most one extra draw per conflicting poll")

    def test_no_extra_draw_without_a_conflict(self):
        lua = _session()
        lua.execute(r'''
            _draws = 0
            _hidden = _run_frames(120, 239)
        ''')
        g = lua.globals()
        self.assertEqual(int(g._hidden), 0)
        self.assertEqual(int(g._draws), 40, "a calm session draws only on its own cadence")


if __name__ == "__main__":
    unittest.main()
