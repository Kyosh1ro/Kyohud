import unittest

from test_hud_crew_remote_maniac import remote_maniac_runtime
from test_hud_crew_remote_deck_writers import REMOTE_WRITERS, SCAN
from test_hud_crew_header_buff_lag import NATIVE_PROGRESS

LUA = r'''
    local mgr = managers.hud
    mgr:set_info_meter(2, {current=.5, total=.8, max=1})
    assert(_deck_group(), "meter lease must exist")
    _start_absorb(3)
    _scan(1, 120)
    assert(_KY_ANIM_ERROR == nil, tostring(_KY_ANIM_ERROR))
    R:update(mgr, 3.3, 0.09)
    assert(C:_verify_render() and C._root:visible() and C._cards[2].root:visible())
    local card = C._cards[2]
    local function near(a, b) return math.abs(a-b) < .02 end
    local hp, armor = card._hp_bg, card._ar_bg
    local fill = card._health_fill:color()
    local bg = hp:color()
    assert(bg.r < fill.r or bg.g < fill.g or bg.b < fill.b)
    assert(near(bg.r, fill.r*.25) and near(bg.g, fill.g*.25) and near(bg.b, fill.b*.25),
        "empty health track must use the peer's own darker shade")
    local top, bottom = card._deck_absorb_top, card._deck_absorb_bottom
    local left, right = card._deck_absorb_left, card._deck_absorb_right
    local current, total = card._deck_maniac, card._deck_maniac_bg
    local armor_fill = card._armor_fill:color()
    local function geo(phase)
        local wy = function(y) return C._root:y() + card.root:y() + y end
        assert(_crew_meter:alpha()==0 and _crew_meter_bg:alpha()==0, phase..": native meter lease")
        assert(_crew_abs_shield:alpha()==0 and _crew_abs_health:alpha()==0, phase..": native absorb lease")
        assert(top and bottom and left and right, "absorption must frame all four sides of armor")
        local x, y, w, h = armor:x(), armor:y(), armor:w(), armor:h()
        local thickness = top:h()
        for _, p in ipairs({top, bottom, left, right}) do
            local color = p:color()
            assert(p:visible() and p:w()>0 and p:h()>0 and color.b>color.g and color.g>color.r,
                phase..": absorption uses only blue")
        end
        assert(near(top:x(), x) and near(top:y(), y) and near(top:w(), w)
            and near(top:y()+thickness, hp:y()), phase..": absorb starts on the gray armor track")
        assert(near(bottom:x(), x) and near(bottom:y(), hp:y()+hp:h()) and near(bottom:w(), w)
            and near(bottom:y()+bottom:h(), y+h))
        assert(near(left:x(), x) and near(left:x()+left:w(), hp:x())
            and near(right:x(), hp:x()+hp:w()) and near(right:x()+right:w(), x+w)
            and near(left:y(), hp:y()) and near(right:y(), hp:y())
            and near(left:h(), hp:h()) and near(right:h(), hp:h()))
        local color = card._armor_fill:color()
        assert(near(color.r, armor_fill.r) and near(color.g, armor_fill.g) and near(color.b, armor_fill.b))
        for _, p in ipairs({current, total}) do
            local color = p:color()
            assert(p:visible() and p:h()>0 and near(p:x(), armor:x()) and near(p:y(), armor:y())
                and near(p:y()+p:h(), hp:y()), phase..": meter stays in top armor border")
            assert(color.b>color.g and color.g>color.r and p:alpha()>0 and p:alpha()<1)
        end
        assert(current:color().b>total:color().b)
        assert(near(current:w(), armor:w()*.5) and near(total:w(), armor:w()*.8),
            phase..": native animated current and immediate total are distinct")
        _G["hwy_"..phase] = wy(hp:y())
        _G["gwy_"..phase] = wy(bottom:y())
        _G["mwy_"..phase] = wy(current:y())
    end
    geo("idle")
    _G._now = 3.3
    TimerManager = {game = function() return {time = function() return _G._now end} end}
    mgr:teammate_progress(2, 1, true, "revive", 6, false)
    R:update(mgr, 3.42, 0.12)
    _hon = card._state_bg:visible()
    _fon = card._interaction_fill:visible() and card._interaction_fill:alpha()>0
    _ton = card._interaction_text:visible() and card._interaction_text:text()~=""
    geo("mid")
    mgr:teammate_progress(2, 1, false, "revive", 6, false)
    R:update(mgr, 3.55, 0.13)
    _hoff = not card._state_bg:visible()
    geo("off")
    assert(card._deck_absorb_top == top and card._deck_absorb_bottom == bottom
        and card._deck_absorb_left == left and card._deck_absorb_right == right,
        "absorb outline must be reused")
    assert(card._deck_maniac == current and card._deck_maniac_bg == total, "meter indicators must be reused")
    _sh = card._hp_bg == hp
    _cert = C:_verify_render() and C._root:visible()
'''


def _build():
    return remote_maniac_runtime(active=False, extra=REMOTE_WRITERS + NATIVE_PROGRESS + SCAN)


class CrewDeckAlignmentTests(unittest.TestCase):

    def test_stock_brown_is_readable_as_red_without_inventing_health(self):
        remote_maniac_runtime(active=False).execute(r'''
            local card = C._cards[2]
            local actor = A:get_crew_snapshot()[2]
            local source = {r=178/255, g=104/255, b=89/255}
            actor.color, actor.health = source, nil
            assert(card:update(actor, 1.3) and card:verify())
            local name, track = card._name_text:color(), card._hp_bg:color()
            assert(name.r > .95 and name.g < .5 and name.b < .5, 'stock brown name is too dim')
            assert(track.r > .35 and track.r < .5 and track.g < track.r/2 and track.b < track.r/2)
            assert(card._health_fill:w() == 0 and source.r == 178/255)
            actor.health = {valid=true, ratio=.4}
            assert(card:update(actor, 1.4) and card:verify())
            local hp = card._health_fill:color()
            assert(hp.r == name.r and hp.g == name.g and hp.b == name.b)
            assert(math.abs(card._health_fill:w()/card._hp_bg:w() - .4) < .001)
            actor.color = {r=.71, g=.38, b=.32}
            assert(card:update(actor, 1.5) and card:verify())
            assert(card._name_text:color().r == .71 and card._hp_bg:color().r == .71*.25)
        ''')

    def test_health_track_follows_peer_palette_and_preserves_armor_and_bot_style(self):
        remote_maniac_runtime(active=False).execute(r'''
            local card = C._cards[2]
            local actor
            for _, entry in ipairs(A:get_crew_snapshot()) do
                if entry.position == 2 then actor = entry; break end
            end
            assert(actor and actor.ai == false)
            local function near(a, b) return math.abs(a-b) < .02 end
            local function rgb(c, r, g, b) return near(c.r, r) and near(c.g, g) and near(c.b, b) end
            local armor = card._armor_fill:color()
            for _, c in ipairs({{.35,.72,.95}, {.9,.2,.17}, {1,.62,.18}, {.47,.88,.25}}) do
                actor.color = {r=c[1], g=c[2], b=c[3]}
                assert(card:update(actor, 1.3) and card:verify())
                assert(rgb(card._health_fill:color(), c[1], c[2], c[3]))
                assert(rgb(card._hp_bg:color(), c[1]*.25, c[2]*.25, c[3]*.25),
                    "the empty bar must stay in the same color family")
                assert(card._hp_bg:alpha() == 1)
                assert(rgb(card._armor_fill:color(), armor.r, armor.g, armor.b))
            end
            actor.ai = true
            assert(card:update(actor, 1.4) and card:verify())
            assert(rgb(card._health_fill:color(), .35, .70, .95))
            assert(rgb(card._hp_bg:color(), .15, .15, .15))
            assert(not card._armor_fill:visible())
        ''')

    def test_absorb_and_maniac_stay_out_of_hp_through_header_cycle(self):
        g = _build()
        g.execute(LUA)
        o = g.globals()
        for k in ("hwy", "gwy", "mwy"):
            self.assertAlmostEqual(float(o[f"{k}_idle"]), float(o[f"{k}_mid"]), places=2)
            self.assertAlmostEqual(float(o[f"{k}_off"]), float(o[f"{k}_idle"]), places=2)
        self.assertIs(bool(o._hon), True, "header shown")
        self.assertIs(bool(o._fon), True, "fill shown")
        self.assertIs(bool(o._ton), True, "text shown")
        self.assertIs(bool(o._hoff), True, "header gone")
        self.assertIs(bool(o._sh), True, "hp stable")
        self.assertIs(bool(o._cert), True, "certified")

    def test_absorption_does_not_authorize_maniac(self):
        _build().execute(r'''
            _start_absorb(3)
            _scan(1, 120)
            assert(_KY_ANIM_ERROR == nil, tostring(_KY_ANIM_ERROR))
            R:update(managers.hud, 3.3, .09)
            local card = C._cards[2]
            assert(C._root:visible() and C:_verify_render())
            assert(card._deck_absorb_top:visible() and card._deck_absorb_bottom:visible()
                and card._deck_absorb_left:visible() and card._deck_absorb_right:visible())
            assert(math.abs(card._deck_absorb_bottom:y() - (card._hp_bg:y() + card._hp_bg:h())) < .02,
                "absorption follows the armor track without tinting HP")
            assert(not card._deck_maniac:visible() and not card._deck_maniac_bg:visible())
            assert(_crew_meter:alpha() == 1 and _crew_meter_bg:alpha() == 1)
        ''')

    def test_maniac_meter_with_unreadable_value_yields_and_recovers(self):
        remote_maniac_runtime().execute(r'''
            local card = C._cards[2]
            local get = _crew_meter.color
            _crew_meter.color = function() error("unreadable meter progress") end
            R:update(managers.hud, 1.3, .1)
            assert(not _deck_group() and _crew_meter:alpha() == 1 and _crew_meter_bg:alpha() == 1,
                "unknown progress must release both native meter leaves")
            assert(not card._deck_maniac:visible() and not card._deck_maniac_bg:visible())
            _crew_meter.color = get
            R:update(managers.hud, 1.4, .1)
            assert(C._root:visible() and C:_verify_render())
            assert(_deck_group() and _crew_meter:alpha() == 0 and _crew_meter_bg:alpha() == 0)
            assert(card._deck_maniac:visible() and card._deck_maniac_bg:visible())
        ''')


if __name__ == "__main__":
    unittest.main()
