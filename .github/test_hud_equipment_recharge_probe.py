"""A qualifying cooldown moves the timer into the existing ability cell."""
import unittest

from test_hud_native_cooldown_replacement import _runtime


class EquipmentRechargeTests(unittest.TestCase):
    def test_source_qualified_cooldown_and_ordinary_updates(self):
        _runtime().execute('''
            local E, mgr = _E, _m
            local row, separate = E._rows[4], E._rows[5]
            local reads, logs = 0, 0
            os.clock = function() reads = reads + 1; return 0 end
            log = function() logs = logs + 1 end
            dispatch(HUDManager, 'set_teammate_grenade_cooldown', mgr,
                HUDManager.PLAYER_PANEL, {duration=20, end_time=1017})
            local c = E:get_snapshot().cooldown
            assert(c.known and c.active and c.duration == 20 and c.remaining == 17)
            assert(E:verify() and E._visible_rows[5] and separate._root:visible())
            assert(separate._label:text() == 'RECHARGE' and not _radial:visible())

            -- The event changes the source immediately, the next presentation
            -- integrates the fill. Positive stock is not a seconds label.
            local reveal
            for _, t in ipairs({2, 3, 4, 4.01}) do
                _game_clock:set_time(998 + t)
                _R:update(mgr, t, t == 4.01 and .01 or .05)
                c = E:get_snapshot().cooldown
                assert(c.known and c.active and c.integrated and c.duration == 20)
                assert(math.abs(c.remaining - (19 - t)) < 1e-6)
                assert(E:verify() and E._root:visible() and E._rows[4] == row)
                assert(not E._visible_rows[5] and not separate._root:visible())
                assert(row._root:visible() and row._value:text() == '1')
                reveal = reveal or assert(row._recharge_reveal)
                assert(reveal == row._recharge_reveal and reveal:visible())
                assert(math.abs(reveal:h() - row._root:h() * (1 - c.remaining / 20)) < 1e-6)
                assert(not _radial:visible() and _radial:alpha() == .5)
            end
            assert(not E._update_ran_now and reads == 0 and logs == 0)
        ''')
