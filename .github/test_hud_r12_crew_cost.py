"""Measure work performed on visible cards, not the number of refresh calls."""
import unittest

from test_hud_crew_online_native import online_runtime
from test_hud_crew_progress import progress_runtime


class CrewPaint(unittest.TestCase):
    def test_equal_ink_changes_keep_the_tight_box_and_live_measurement(self):
        readings = online_runtime().execute('''
            local c, pm = C._cards[2], managers.player
            local clip, reserve, other = c._weapon_text, c._reserve_text, c._inactive_ammo_text
            local shapes, texts, measures = 0, 0, 0
            for _, p in ipairs({clip, reserve, other}) do
                local shape, text, bounds = p.set_shape, p.set_text, p.text_rect
                function p:set_shape(...) shapes = shapes + 1; return shape(self, ...) end
                function p:set_text(...) texts = texts + 1; return text(self, ...) end
                function p:text_rect(...) measures = measures + 1; return bounds(self, ...) end
            end
            for i = 6, 2, -1 do
                pm:set_synced_ammo_info(2, 1, 30, i, 60 + 2*i, 120)
                pm:set_synced_ammo_info(2, 2, 40, i+3, 75 + 2*i, 160)
                R:update(managers.hud, 1.1 + (7-i)*.1, .1)
                assert(C._update_ran_now and C._verify_ok_now and c.root:visible() and C._root:visible())
                assert(clip:text() == string.format('%03d', i) and reserve:text() == string.format('/%03d', 60+i))
                assert(other:text() == string.format('%03d/%03d', i+3, 72+i))
                assert(clip:font_size() == reserve:font_size() and reserve:font_size() == other:font_size())
                assert(clip:visible() and reserve:visible() and other:visible())
                assert(targets[2]:alpha() == 0 and targets[6]:alpha() == 0 and _parent_writes == 0)
            end
            local count = measures
            assert(C:_verify_render() and measures == count + 3)
            return shapes, texts, count
        ''')
        # One fresh nominal measure and one live certification per changed label.
        self.assertEqual(readings, (0, 15, 30))

    def test_reflow_drift_and_refused_measurement_still_yield_and_recover(self):
        online_runtime().execute('''
            local card = C._cards[2]
            local p, r = card._weapon_text, card._reserve_text
            local old_x, old_w, natural = p:x(), p:w(), p.text_rect
            local function publish(t, clip, reserve)
                managers.player:set_synced_ammo_info(2, 1, 4000, clip, clip+reserve, 10000)
                R:update(managers.hud, t, .1)
                assert(C._cards[2] == card and p == card._weapon_text)
            end
            publish(1.1, 1111, 1234)
            assert(p:text() == '1111' and r:text() == '/1234' and p:w() > old_w and card:verify())
            publish(1.2, 0, 66)
            assert(p:text() == '000' and r:text() == '/066' and p:w() == old_w and p:x() == old_x)
            p:set_shape(0,0,2,2); p:set_font_size(5)
            publish(1.3, 6, 66)
            assert(p:x() == old_x and p:w() == old_w and p:font_size() == r:font_size() and card:verify())
            local calls = 0
            function p:text_rect(...)
                calls = calls + 1
                if calls > 1 then return 0, 0, 0/0, 1 end
                return natural(self, ...)
            end
            publish(1.4, 5, 66)
            assert(calls >= 2 and not card:verify() and targets[2]:alpha() == .7 and targets[6]:alpha() == .7)
            p.text_rect = natural
            publish(1.5, 4, 66)
            assert(p:text() == '004' and card.root:visible() and C:_verify_render())
            assert(targets[2]:alpha() == 0 and targets[6]:alpha() == 0 and _parent_writes == 0)
        ''')

    def test_only_the_current_non_alert_tile_shares_the_peer_palette(self):
        shared = progress_runtime().execute('''
            local a = card._exp
            local tile, dot = card._tile, card._peer_dot
            assert(tile:visible() and dot:visible() and C:_verify_render())
            mgr:set_teammate_condition(2,'mugshot_downed','DOWN'); frame(1.2)
            local b = card._exp
            assert(b.tile_color ~= b.peer_dot_color and tile:color().g ~= dot:color().g and card:verify())
            mgr:set_teammate_condition(2,'mugshot_normal',''); frame(1.3)
            local d = card._exp
            assert(d ~= a and d.tile_color ~= a.tile_color and card:verify())
            tile:set_color(Color(1,.125,.25,.375)); assert(not card:verify())
            frame(1.4); assert(C:_verify_render() and card._tile == tile and card._peer_dot == dot)
            return a.tile_color == a.peer_dot_color and d.tile_color == d.peer_dot_color
        ''')
        self.assertTrue(shared)
