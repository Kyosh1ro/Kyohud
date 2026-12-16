"""The pager reward is still shown, without covering the game's local suspicion eye."""
import json
import unittest

from test_hud_local_downed_native import ROOT, read
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel
from test_hud_suspicion_native import boot, game_chunks


SETUP = '''
local P=getmetatable(panel_double).__index
function P:gradient(opt) local p=self:rect(opt); p._kind='gradient'; return p end
local stock_text=managers.localization.text
function managers.localization:text(id,...) return translations[id] or stock_text(self,id,...) end
local opts=kyohud.settings
opts.enable_killfeed,opts.enable_buffs,opts.show_total_score=true,false,false
if not original then
    -- Portable input in the meter's local space, checked separately with the stock constructor.
    k.eye:set_shape(84,155.2,32,32)
end
local function bounds(p)
    local x,y=p:x(),p:y(); local q=p:parent()
    while q do x=x+q:x(); y=y+q:y(); q=q:parent() end
    return x,y,x+p:w(),y+p:h()
end
function activate()
    if original then k.m:clbk_attention_notice_sneak(k.a,.65); k.ticks(4)
    else k.panel:show(); k.eye:set_alpha(1); k.owner._eye_animation={} end
end
function deactivate()
    if original then k.owner:hide() else k.panel:hide(); k.owner._eye_animation=nil end
end
kyohud:RewardAnsweredPager({}); k.ticks(2)
local banner=assert(kyohud._special_kill_banner); local entry=assert(kyohud._kills[1]); local deadline=banner.t_end
function paint(radius)
    opts.circle_radius=radius; s.writer='combat draw'; kyohud:draw(); s.writer=nil
    assert(kyohud._special_kill_banner==banner and banner.t_end==deadline and kyohud._kills[1]==entry)
    assert(#kyohud._kills==1 and kyohud._heist_score_total==5 and (kyohud._combat_root or kyohud._panel):parent()==s.player.panel)
    local frame,row,label; local scores={}
    local function visit(p)
        if p._kind=='gradient' and p:layer()==103 then assert(not frame); frame=p end
        if p._kind=='text' and p:visible() and p:alpha()>0 then
            if p:text()==entry.name then row=p end
            if p:text()=='+5' then scores[#scores+1]=p end
            if p:text()==banner.label then label=p end
        end
        for _,child in pairs(p:children()) do visit(child) end
    end
    visit(kyohud._combat_root or kyohud._panel)
    assert(frame and row and #scores==2 and label,'pager banner, action, score and total must remain rendered')
    assert(row:text()==translations.ky_hud_pager_answered and label:text()==translations.ky_hud_pager_banner_1)
    local x,y,r,b=bounds(frame); local ex,ey,er,eb=bounds(k.eye)
    local _,row_y,_,row_bottom=bounds(row)
    k.overlaps_x=x<er and ex<r; assert(row_y>=b and select(2,bounds(scores[1]))==row_y and select(2,bounds(scores[2]))==row_y)
    return y,b,row_y,row_bottom,ey,eb
end
'''


def scene(*, chunks=(), size=(800, 600), locale='english'):
    lua = boot(True, chunks=chunks, size=size)
    lua.globals().original = bool(chunks)
    lua.globals().translations = lua.table_from(json.loads(read(ROOT/'loc'/(locale+'.json'))))
    lua.execute(SETUP)
    return lua


class SuspicionBannerLayoutTests(unittest.TestCase):
    def check_cycle(self, lua, height):
        paint = lua.globals().paint
        idle = paint(128)
        self.assertTrue(lua.globals().k.overlaps_x)
        default = paint(250)
        top, bottom, _, _, eye_top, eye_bottom = idle
        self.assertAlmostEqual(eye_bottom, height/2+87.2)
        self.assertLess(top, eye_bottom)  # compact user placement fits only while the eye is absent
        self.assertLess(eye_top, bottom)
        lua.execute('activate(); assert(k.panel:visible() and k.eye:alpha()>0)')
        active_top, _, _, active_bottom, _, eye_bottom = paint(128)
        self.assertGreaterEqual(active_top, eye_bottom, 'pager background covers the visible native eye')
        self.assertLessEqual(active_bottom, height)
        self.assertEqual(paint(250), default)
        lua.execute('deactivate()')
        self.assertEqual(paint(128), idle)
        self.assertEqual(list(lua.globals().k.writes.values()), [])
        self.assertEqual(list(lua.globals().s.mod_writes.values()), [])

    def test_compact_reward_clears_active_eye_and_returns(self):
        self.check_cycle(scene(), 600)

    def test_original_eye_and_reward_share_saferect_in_two_aspects(self):
        chunks = tuple(game_chunks())
        for size, locale in (((800, 600), 'english'), ((1280, 720), 'french')):
            with self.subTest(size=size, locale=locale):
                self.check_cycle(scene(chunks=chunks, size=size, locale=locale), size[1])

    def test_enough_room_above_when_below_would_clip(self):
        lua = scene()
        lua.execute('activate(); k.panel:set_y(330)')
        top, _, _, last, _, _ = lua.globals().paint(128)
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(last, 330, 'fit the entire reward above the meter, not off-screen below')

    def test_hidden_unrelated_or_off_axis_meter_does_not_move_reward(self):
        lua = scene()
        paint = lua.globals().paint
        original = paint(128)
        lua.execute('activate(); k.panel:set_visible(false)')
        self.assertEqual(paint(128), original)
        lua.execute('k.panel:show(); k.owner._hud_panel=s.full.panel')
        self.assertEqual(paint(128), original)
        lua.execute('k.owner._hud_panel=s.player.panel; k.panel:set_x(0)')
        self.assertEqual(paint(128)[:4], original[:4])
        self.assertFalse(lua.globals().k.overlaps_x)

    def test_bad_geometry_keeps_anchor_then_recovers_in_current_parent_space(self):
        lua = scene()
        lua.execute('(kyohud._combat_root or kyohud._panel):set_y(-24); k.panel:set_y(176)')
        paint = lua.globals().paint
        idle = paint(128)
        lua.execute('activate()')
        for getter in ("error('stale')", 'return 0/0', 'return math.huge', 'return 0'):
            with self.subTest(getter=getter):
                lua.execute('k.panel.h=function() '+getter+' end')
                self.assertEqual(paint(128), idle)
        lua.execute('k.panel.h=nil; IS_VR=true')
        self.assertEqual(paint(128), idle)
        lua.execute('IS_VR=false')
        top, _, _, _, _, eye_bottom = paint(128)
        self.assertGreaterEqual(top, eye_bottom)

    def test_partial_optional_probe_does_not_break_the_combat_draw_fallback(self):
        for missing in ('_residual_stamp', '_residual_record'):
            with self.subTest(missing=missing):
                lua = scene()
                lua.execute('activate()')
                normal = lua.globals().paint(128)
                lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
                lua.execute('rt=kyohud.hud.runtime; rt._residual_probe={active=true}')
                lua.globals().rt[missing] = None
                self.assertEqual(lua.globals().paint(128), normal)
                self.assertEqual(lua.execute('return clock_reads,#log_texts'), (0, 0))

    def test_layout_clock_only_runs_during_capture_with_both_presentations(self):
        lua = scene()
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        lua.execute('activate(); paint(128)')
        self.assertEqual(lua.execute('return clock_reads,#log_texts'), (0, 0))
        _rearm_with_sentinel(lua)
        lua.execute('rt=kyohud.hud.runtime; probe=rt._residual_probe; rt:_residual_tick(s.time); '
                    'paint(128); rt:_residual_tick(s.time+5.25); assert(probe.active)')
        phase = lua.globals().probe.phases.suspicion_banner_layout
        self.assertIsNotNone(phase, 'the real residual report must expose the suspicion layout phase')
        self.assertEqual(phase.count, 0)
        lua.execute('deactivate(); paint(128); activate(); kyohud.settings.enable_killfeed=false; kyohud:draw()')
        self.assertEqual(phase.count, 0)
        lua.execute('kyohud.settings.enable_killfeed=true; paint(128); paint(250)')
        self.assertEqual(phase.count, 2)
        lua.execute('rt:_residual_tick(s.time+26); assert(probe.done); reads_at_stop=clock_reads; paint(128)')
        self.assertEqual(phase.count, 2)
        self.assertEqual(lua.globals().reads_at_stop, lua.globals().clock_reads)
        reports = list(lua.globals().log_texts.values())
        self.assertEqual(len(reports), 1)
        self.assertIn('suspicion_banner_layout 2 ', reports[0])
