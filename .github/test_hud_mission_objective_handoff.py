"""Mission and Objectives share the native objective box only while their replacements are readable."""
import unittest
from unittest.mock import patch

import test_hud_objectives as objectives
from test_hud_mission_acceptance import _ENH_HM, _ENH_TIMER
from test_hud_objectives_visibility import _lua_native_ready


SOURCES = '''
Global = {game_settings = {level_id = 'bank'}}
tweak_data.levels = {bank = {name_id = 'bank_title'}}
managers.job = {current_level_id = function() return 'bank' end}
managers.loot = {get_secured_bags_amount = function() return 2 end}
local translate = managers.localization.text
function managers.localization:text(id)
    if id == 'bank_title' then return 'Banque' end
    if id == 'ky_hud_mission_bags' then return 'SACS' end
    return translate(self, id)
end
function wait(t) while t > 0 do t = t - coroutine.yield() end end
'''

HANDOFF = '''
local r, hud, om = _test_refs, managers.hud, managers.objectives
local M, O = kyohud.hud.mission, r.O
kyohud.settings.enable_mission = true
kyohud.settings.objectives_visible_limit = 3
hud:_create_heist_timer(); hud:feed_heist_time(125); r.RT:refresh_settings(hud)
local timer = hud._hud_heist_timer._timer_text
local mr, oroot = M._root_panel, O._root_panel
local title, clock, label, bags = M._title_prim, M._timer_prim, M._bags_label_prim, M._bags_prim
local function shown(p)
    while p do if not p:visible() or p:alpha() <= 0 then return false end; p = p:parent() end
    return true
end
local function records(owner, target)
    local n = 0
    for _, e in ipairs(r.nv._entries) do
        if e.owner == owner and (not target or e.object == target) then n = n + 1 end
    end
    return n
end
local function check_mission(time)
    assert(mr == M._root_panel and mr:x() == 40 and mr:y() == 36 and shown(mr), 'Mission absent at callback return')
    assert(title == M._title_prim and clock == M._timer_prim and label == M._bags_label_prim and bags == M._bags_prim)
    assert(shown(title) and title:text() == 'Banque' and shown(clock) and clock:text() == time)
    assert(shown(label) and label:text() == 'SACS' and shown(bags) and bags:text() == '2')
    assert(records(M, timer) == 1 and timer:alpha() == 0)
end
local function check_owned()
    assert(O._root_panel == oroot and shown(oroot) and O:_verify_render() and records(O) == 8)
    for _, leaf in ipairs(r.leaves) do assert(records(O,leaf)==1 and not leaf:visible()) end
end
check_mission('02:05'); check_owned()
local left = O._slot_prims[1].text
local measure, set_title = left.text_rect, title.set_text
local outgoing = r.objective_text:text()
local function unreadable() return 0, 0, 99999, 99999 end
local open_fn = r.objective_text._scheduled_fn
local opened, midpoint, poll = false, false, false
local source_visible = r.objective_text.set_visible
function r.objective_text:set_visible(v)
    if v and r.native_obj._active_objective_id == 'next' and not opened then
        -- This is a fixture writer inside native open_right_done, after its pre-hook.
        if failure == 'mission' then title:set_text('BROKEN'); title.set_text = function() end
        elseif failure == 'incoming' then left.text_rect = unreadable end
    end
    return source_visible(self, v)
end
local animations = {}
local function step(p, dt)
    local fn = p._scheduled_fn
    if not fn then animations[p] = nil; return end
    local current = animations[p]
    local ok, err
    if not current or current.fn ~= fn then
        current = {fn = fn, co = coroutine.create(fn)}; animations[p] = current
        ok, err = coroutine.resume(current.co, p, unpack(p._scheduled_args or {}))
    else ok, err = coroutine.resume(current.co, dt) end
    assert(ok, tostring(err))
    if coroutine.status(current.co) == 'dead' and fn == p._scheduled_fn then p._scheduled_fn = nil end
end
hud:update(1.25,.016)
for i=1,3 do om:complete_objective('collect') end
om._objectives.next = {id='next', text='Open the vault', sub_objectives={}}
om:activate_objective('next', nil, {delay_presentation=true})
assert(not om._active_objectives.collect and om._active_objectives.next and om._delayed_presentation)
assert(r.native_obj._active_objective_id == 'collect' and O._slot_completion[1].active)
for i=1,175 do
    local dt,t = .016, 1.25+i*.016
    if failure == 'outgoing' and i == 8 then left.text_rect = unreadable
    elseif failure == 'outgoing' and i == 14 then left.text_rect = measure end
    hud:feed_heist_time(125+i*dt); om:update(t,dt)
    step(r.objectives_panel, dt); step(r.bg_box, dt)
    if not opened and r.native_obj._active_objective_id=='next' and r.objective_text._scheduled_fn ~= open_fn then
        opened = true
        assert(left:text()=='Open the vault' and O._slot_prims[2].text:text()=='Collect bags')
        if failure == 'incoming' then
            assert(r.objective_text:visible() and records(O) == 0 and not shown(oroot), 'uncertified successor shown with native title')
            assert(not shown(mr) and records(M) == 0 and timer:alpha()==.37)
            left.text_rect = measure
        else
            check_owned()
            if failure == 'mission' then
                assert(not shown(mr) and records(M) == 0 and timer:alpha()==.37, 'unreadable Mission hid native time')
                title.set_text = set_title
            else check_mission(timer:text()) end
        end
    end
    local previous_poll = r.RT._last_recovery_time
    hud:update(t,dt)
    if failure == 'outgoing' and i >= 8 and r.objectives_panel:visible() and r.native_obj._active_objective_id == 'collect' then
        assert(not shown(oroot), 'native completion and uncertified owned completion both drawn')
        if i == 8 then
            assert(not shown(mr) and timer:alpha()==.37 and records(M)==0 and records(O)==0)
            for _, leaf in ipairs(r.leaves) do assert(leaf:visible()) end
        end
        if i>14 and r.RT._last_recovery_time ~= previous_poll and r.objective_text:visible() then poll = true end
    end
    if not om._delayed_presentation and O._coordinated_slide_extra and shown(O._coordinated_slide_extra.text)
        and O._coordinated_slide_extra.text:text() == 'Open the vault' and shown(left) and left:text() == 'Collect bags' then midpoint = true end
end
assert(opened and midpoint and (failure ~= 'outgoing' or poll), 'missing native callback, slide or recovery interval')
assert(r.native_obj._hud_panel:child('objectives_panel') == r.objectives_panel and r.sentinel:visible() and r.sentinel:parent() == r.objectives_panel)
assert(r.bg_box:parent() == r.objectives_panel and r.sentinel:alpha() == 1)
check_mission(timer:text()); check_owned()
assert(left:text() == 'Open the vault' and O._slot_prims[2].text:text() == 'Collect bags')
'''


class MissionObjectiveHandoffTests(unittest.TestCase):
    def run_handoff(self, fault):
        with patch.object(objectives, 'STUBS', objectives.STUBS + _ENH_TIMER + _ENH_HM + SOURCES):
            lua, ok = _lua_native_ready()
        self.assertTrue(ok)
        lua.globals().failure = fault
        lua.execute(HANDOFF)

    def test_opener_restores_mission_before_another_feed(self):
        self.run_handoff('none')

    def test_mission_failure_keeps_native_clock(self):
        self.run_handoff('mission')

    def test_completion_failure_yields_until_native_close(self):
        self.run_handoff('outgoing')

    def test_failed_successor_is_native_at_opener(self):
        self.run_handoff('incoming')


if __name__ == '__main__':
    unittest.main()
