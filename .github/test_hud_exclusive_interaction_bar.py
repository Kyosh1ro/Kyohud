"""Timed local interactions: exercise the manifest relays, not the offline factory switch."""
import json
import os
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime

import test_hud_exclusive_interaction_drill as spike
from test_hud_alerts_integration import _lua_with_options
from test_hud_exclusive_interaction_prototype import FIXTURE
from test_hud_gauge import STUBS

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = 'lib/managers/hudmanagerpd2'
MODULE = 'lua/hud/interaction.lua'


def contents(path):
    return (ROOT / path).read_text(encoding='utf-8-sig')


HOST = '''
HUDManager = manager
function manager:init_finalize() end
function manager:destroy() end
function manager:resolution_changed() end
Hooks = {routes={}}
function Hooks:GetFunction(c, k) return c[k] end
function Hooks:OverrideFunction(c, k, f)
    assert(c == manager and not self.routes[k])
    self.routes[k] = true
    c[k] = f
end
function Hooks:PostHook(c, k, id, f)
    local orig = c[k]
    c[k] = function(...) orig(...); f(...) end
end
function Hooks:PreHook(c, k, id, f)
    local orig = c[k]
    c[k] = function(...) f(...); return orig(...) end
end
local Panel = getmetatable(panel_double)
function Panel:center_y() return self:y() + self:h()/2 end
local text = Panel.text
function Panel:text(cfg)
    local p = text(self, cfg)
    if type(cfg) == 'table' then
        if not cfg.w then p._w = self:w() end
        -- valign anchors the widget; vertical aligns the glyphs inside it.
        p._vertical = cfg.vertical or 'top'
    end
    return p
end
function Panel:vertical() return self._vertical end
local natural = Panel.text_rect
function Panel:text_rect()
    local x,y,w,h = natural(self)
    if self:vertical()=='center' then y=(self:h()-h)/2 end
    if self:align()=='center' then x=(self:w()-w)/2 end
    return x,y,w,h
end
tweak_data.hud_present.text_size = 28
kyohud.settings = {enable_hud_foundation=true, enable_interaction_bar=true}
'''

# Only the presentation contract: no gameplay or KyoHUD logic in these doubles.
STOCK = '''
HUDInteraction = {}
function HUDInteraction:init(h)
    self._hud_panel = h.panel
    self._child_name_text, self._child_ivalid_name_text = 'interact_text', 'interact_invalid_text'
    prompt = h.panel:text({name='interact_text', visible=false, y=h.panel:h()/2 + 80, h=64, font_size=28})
    h.panel:text({name='interact_invalid_text', visible=false})
end
function HUDInteraction:show_interact(data) prompt:set_text(utf8.to_upper(data.text)); prompt:set_visible(true) end
function HUDInteraction:remove_interact() prompt:set_visible(false) end
function HUDInteraction:show_interaction_bar()
    assert(not showing(), 'overlap at stock entry')
    assert(not self._interact_circle, 'duplicate circle')
    starts = starts + 1
    self._interact_circle = self._hud_panel:bitmap({name='native_circle'})
end
function HUDInteraction:set_interaction_bar_width(c,t)
    if self._interact_circle then self._interact_circle:set_color(Color(1,c/t,1,1)) end
end
function HUDInteraction:set_bar_valid(valid)
    self._interact_circle:set_image(valid and 'active' or 'invalid')
    self._hud_panel:child(self._child_name_text):set_visible(valid)
    self._hud_panel:child(self._child_ivalid_name_text):set_visible(not valid)
end
function HUDInteraction:hide_interaction_bar(done)
    if done then flashes = flashes + 1 end
    if self._interact_circle then self._hud_panel:remove(self._interact_circle); self._interact_circle=nil end
end
'''

READY = '''
local movement = {current_state=function() return state end}
function player:movement() return movement end
local loc = managers.localization
local orig_text = loc.text
function loc:text(key, ...)
    if key == 'ky_interaction_decimal' then return decimal end
    return orig_text(self, key, ...)
end
manager:init_finalize()
rt = kyohud.hud.runtime
foundation = assert(rt._root_panel)
function bar() return foundation:child('kyohud_interaction_bar') end
function showing() return bar() and alive(bar()) and bar():visible() and foundation:visible() end
'''


def load_modules(lua):
    for hook in json.loads(contents('mod.txt'))['hooks']:
        if hook['hook_id'] == CONTEXT and hook['script_path'] in (
                'lua/ky_pager.lua', 'lua/hud/layout.lua', 'lua/hud/runtime.lua', MODULE):
            lua.globals().RequiredScript = CONTEXT
            lua.execute(contents(hook['script_path']), name='@' + hook['script_path'])


def boot(lang='french', width=1920, height=1080, before=''):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUBS)
    lua.execute(FIXTURE, name='@' + CONTEXT + '.lua')
    lua.execute(HOST)
    lua.execute(STOCK, name='@lib/managers/hud/hudinteraction.lua')
    lua.execute('''
        starts, flashes = 0, 0
        function manager:_create_interaction(h)
            self._hud_interaction = setmetatable({}, {__index=HUDInteraction})
            self._hud_interaction:init(h)
        end
        progress=setmetatable({_hud_panel=panel_double, _child_name_text='progress_timer_text',
            _child_ivalid_name_text='progress_timer_invalid_text'}, {__index=HUDInteraction})
        manager._progress_timer=progress
        function manager:show_progress_timer_bar(c,t) self._progress_timer:show_interaction_bar(c,t) end
        function manager:set_progress_timer_bar_width(c,t) self._progress_timer:set_interaction_bar_width(c,t) end
        function manager:set_progress_timer_bar_valid(...) self._progress_timer:set_bar_valid(...) end
        function manager:hide_progress_timer_bar(done) self._progress_timer:hide_interaction_bar(done) end
        player, ext = {}, {tweak_data='drill_jammed'}
        drill = {interaction=function() return ext end}
        managers.player = {player_unit=function() return player end}
        managers.interaction = {active_unit=function() return drill end}
        managers.localization = {text=function(_,k) return k end}
        params = {object=drill, tweak_data=ext.tweak_data, timer=8}
        state = {_unit=player, _interaction=managers.interaction, _interact_params=params, _interact_expire_t=8}
    ''', name='@' + CONTEXT + '.lua')
    lua.execute(before)
    load_modules(lua)
    if lua.globals().IS_VR:
        return lua  # The desktop foundation must not mount in VR.
    lua.globals().decimal = json.loads(contents(f'loc/{lang}.json')).get('ky_interaction_decimal')
    lua.execute(f'panel_double:set_shape(0,0,{width},{height})')
    lua.execute(READY)
    lua.execute('manager:_create_interaction(hud); native=manager._hud_interaction')
    lua.globals().label = 'Réparer [V]' if lang == 'french' else 'Repair [J]'
    lua.execute('manager:show_interact({text=label}); assert(prompt:visible() and not showing())')
    return lua


MASK_READY = '''
    manager:remove_interact()
    mask_prompt=panel_double:text({name='progress_timer_text', visible=false, y=prompt:y(), h=64, font_size=28})
    local movement=player:movement()
    mode='mask_off'
    function movement:current_state_name() return mode end
    state._interact_expire_t=nil; state._interact_params=nil
    state._start_standard_expire_t=31.5
    tweak_data.player={put_on_mask_time=1.5}
'''


class InteractionBar(unittest.TestCase):
    def test_any_timed_local_action_uses_its_own_binding_and_duration(self):
        lua = boot()
        lua.execute('''
            for _, item in ipairs({
                {'lance_jammed', 'MAINTENIR [F] : RALLUMER LA PERCEUSE THERMIQUE', 8, '4,0 s'},
                {'drill_jammed', 'MAINTENIR [F] : REDEMARRER LA PERCEUSE', 8, '4,0 s'},
                {'security_station', 'HOLD [J] TO HACK', 3, '1,5 s'},
                {'pick_lock_hard', 'HOLD [J] TO PICK THE LOCK', 45, '22,5 s'},
                {'revive', 'HOLD [V] TO REVIVE', 6, '3,0 s'},
                {'corpse_alarm_pager', 'HOLD [J] TO ANSWER THE PAGER', 10, '5,0 s'},
                {'unlisted_test_action', '[E]', .4, '0,2 s'}
            }) do
                local id, label, total, expected = unpack(item)
                ext.tweak_data = id
                state._interact_params = {object=drill, tweak_data=id, timer=total}
                state._interact_expire_t = total
                manager:show_interact({text=label})
                assert(not showing() and prompt:text()==label)
                manager:show_interaction_bar(0,total)
                assert(showing() and starts==0, id..' opened a native circle')
                manager:set_interaction_bar_width(total/2,total)
                assert(showing() and bar():child('seconds'):text()==expected and starts==0, id)
                assert(bar():child('fill'):w()==bar():child('track'):w()/2 and prompt:text()==label)
                manager:hide_interaction_bar(false)
                assert(not showing() and prompt:visible() and starts==0)
            end
        ''')

    def test_only_local_bar_relays_once_in_their_own_context(self):
        lua = boot()
        for context in ('lib/managers/playermanager', CONTEXT):
            lua.globals().RequiredScript = context
            lua.execute(contents(MODULE))
        actions = {'show_interaction_bar', 'hide_interaction_bar', 'set_interaction_bar_width'}
        timer = {'show_progress_timer_bar', 'hide_progress_timer_bar', 'set_progress_timer_bar_width'}
        self.assertEqual(set(lua.globals().Hooks.routes.keys()), actions | timer | {'set_progress_timer_bar_valid'})
        for change in ('HUDManager.set_progress_timer_bar_valid=nil', 'HUDInteraction.set_bar_valid=function() end'):
            self.assertEqual(set(boot(before=change).globals().Hooks.routes.keys()), actions | timer)
        for change in ('HUDManager.hide_progress_timer_bar=nil', 'HUDManager.set_progress_timer_bar_width=function() end'):
            self.assertEqual(set(boot(before=change).globals().Hooks.routes.keys()), actions)
        self.assertEqual([h['hook_id'] for h in json.loads(contents('mod.txt'))['hooks']
                          if h['script_path'] == MODULE], [CONTEXT])
        for before in ('IS_VR=true', 'HUDInteraction.show_interaction_bar=function() end',
                       'HUDManager.set_interaction_bar_width=function() end'):
            self.assertFalse(list(boot(before=before).globals().Hooks.routes.keys()))

    def test_mask_requires_local_casing_and_its_own_timer_not_just_duration(self):
        for change in ("mode='standard'", "mode='driving'", "state._unit={}", "state._start_standard_expire_t=nil",
                       "state._use_item_expire_t=31.5", "state._exit_vehicle_expire_t=31.5",
                       "state._interact_expire_t=1.5", "tweak_data.player.put_on_mask_time=2",
                       "kyohud.settings.enable_interaction_bar=false", "progress._child_name_text='other'"):
            with self.subTest(change=change):
                lua = boot()
                lua.execute(MASK_READY + change)
                lua.execute('''
                    manager:show_progress_timer_bar(0,1.5); manager:set_progress_timer_bar_width(.75,1.5)
                    assert(starts==1 and not bar() and not native._interact_circle)
                    assert(progress._interact_circle:color().r==.5)
                    manager:hide_progress_timer_bar(false); assert(not progress._interact_circle)
                ''')

    def test_timer_rejects_foreign_or_inconsistent_deploy_and_vehicle_sources(self):
        for change in ("mode='standard';state._exit_vehicle_expire_t=31.5",
                       "mode='driving';state._exit_vehicle_expire_t=31.5;PlayerDriving.EXIT_VEHICLE_TIMER=2",
                       "mode='standard';state._use_item_expire_t=31.5;duration=3",
                       "mode='standard';state._use_item_expire_t=31.5;progress.set_bar_valid=function() end",
                       "mode='standard';state._use_item_expire_t=31.5;state._exit_vehicle_expire_t=31.5"):
            with self.subTest(change=change):
                lua = boot()
                lua.execute(MASK_READY + '''
                    state._start_standard_expire_t=nil
                    PlayerDriving={EXIT_VEHICLE_TIMER=1.5};duration=1.5
                    function managers.player:selected_equipment_deploy_timer() return duration end
                ''' + change + '''
                    manager:show_progress_timer_bar(0,1.5)
                    assert(starts==1 and not bar() and progress._interact_circle)
                ''')

    def test_deploy_fill_only_recolors_on_transitions_and_resets_on_reuse(self):
        lua = boot()
        lua.execute(MASK_READY + '''
            mode='standard'; state._start_standard_expire_t=nil; state._use_item_expire_t=32
            function managers.player:selected_equipment_deploy_timer() return 2 end
            panel_double:text({name='progress_timer_invalid_text',text='INVALID',y=prompt:y(),h=64,font_size=28,visible=false})
            manager:show_progress_timer_bar(0,2)
            mask_prompt:set_text('DEPLOY'); mask_prompt:set_visible(true)
            local fill=bar():child('fill')
            local paint,writes,allocated=fill.set_color,0,_alloc_count()
            function fill:set_color(c) writes=writes+1; paint(self,c) end
            for _,valid in ipairs({true,false,true,false}) do
                for i=1,10 do
                    manager:set_progress_timer_bar_valid(valid)
                    manager:set_progress_timer_bar_width(1,2)
                    local c=fill:color()
                    assert(showing() and fill:visible() and fill:w()==bar():child('track'):w()/2)
                    if valid then assert(c.r==.35 and c.g==.7 and c.b==.95)
                    else assert(c.r==1 and c.g==.3 and c.b==.3) end
                end
            end
            assert(writes==3 and _alloc_count()==allocated and starts==0)
            manager:hide_progress_timer_bar(false)
            state._use_item_expire_t=35
            manager:show_progress_timer_bar(0,2)
            assert(showing() and bar():child('fill')==fill and writes==4 and fill:color().r==.35)
        ''')

    def test_validity_and_deploy_handoff_while_placement_is_invalid(self):
        lua = boot()
        lua.execute(MASK_READY + '''
            mode='standard'; state._start_standard_expire_t=nil; state._use_item_expire_t=32
            function managers.player:selected_equipment_deploy_timer() return 2 end
            local bad=panel_double:text({name='progress_timer_invalid_text',text='INVALID',y=prompt:y(),h=64,font_size=28,visible=false})
            manager:show_progress_timer_bar(0,2)
            mask_prompt:set_text('DEPLOY');mask_prompt:set_visible(true)
            assert(showing() and starts==0)
            manager:set_progress_timer_bar_valid(false);manager:set_progress_timer_bar_width(.5,2)
            assert(bad:visible() and not mask_prompt:visible() and showing() and starts==0)
            kyohud.settings.enable_interaction_bar=false; rt:refresh_settings(manager)
            assert(not showing() and bad:visible() and starts==1)
            assert(progress._interact_circle:texture_name()=='invalid' and progress._interact_circle:color().r==.25)
            manager:set_progress_timer_bar_valid(true); manager:set_progress_timer_bar_width(1,2)
            assert(starts==1 and mask_prompt:visible() and not bad:visible() and progress._interact_circle:color().r==.5)
            manager:hide_progress_timer_bar(false)
        ''')

    def test_stale_placement_updates_never_write_to_a_missing_circle_or_steal_a_new_timer(self):
        lua = boot()
        lua.execute(MASK_READY + '''
            mode='standard';state._start_standard_expire_t=nil; state._use_item_expire_t=31.5
            function managers.player:selected_equipment_deploy_timer() return 1.5 end
            local bad=panel_double:text({name='progress_timer_invalid_text',text='INVALID',y=prompt:y(),h=64,font_size=28,visible=false})
            manager:show_progress_timer_bar(0,1.5); mask_prompt:set_text('DEPLOY');mask_prompt:set_visible(true)
            assert(showing());manager:set_progress_timer_bar_valid(true);manager:set_progress_timer_bar_width(.5,1.5)
            state._use_item_expire_t=32
            manager:set_progress_timer_bar_valid(false);manager:set_progress_timer_bar_width(.6,1.5)
            manager:set_progress_timer_bar_valid(false)
            assert(not showing() and starts==0 and not bad:visible() and mask_prompt:visible())
            manager:show_progress_timer_bar(0,1.5);manager:set_progress_timer_bar_valid(false)
            assert(showing() and bad:visible() and not progress._interact_circle)
            panel_double:remove(bad); manager:set_progress_timer_bar_width(.75,1.5)
            assert(not showing() and starts==1 and progress._interact_circle:color().r==.5)
            manager:set_progress_timer_bar_valid(true);manager:hide_progress_timer_bar(false)
            assert(not progress._interact_circle)
        ''')

    def test_mask_uses_only_its_own_relays(self):
        lua = boot()
        lua.execute(MASK_READY + '''
            manager:show_progress_timer_bar(0,1.5)
            mask_prompt:set_text('MASK');mask_prompt:set_visible(true)
            manager:set_progress_timer_bar_width(.75,1.5)
            assert(showing() and starts==0 and bar():child('seconds'):text()=='0,8 s')
            manager:set_interaction_bar_width(1,8);manager:hide_interaction_bar(false)
            assert(showing() and bar():child('fill'):w()==bar():child('track'):w()/2)
            kyohud.settings.enable_interaction_bar=false; rt:refresh_settings(manager)
            assert(not showing() and starts==1 and progress._interact_circle:color().r==.5)
            assert(not native._interact_circle)
            manager:hide_progress_timer_bar(false)
        ''')

    def test_mask_prompt_required_by_first_width_and_no_replay_into_a_new_deadline(self):
        lua = boot()
        lua.execute(MASK_READY + '''
            manager:show_progress_timer_bar(0,1.5)
            assert(showing() and not mask_prompt:visible() and starts==0)
            manager:set_progress_timer_bar_width(.75,1.5)
            assert(not showing() and starts==1 and progress._interact_circle:color().r==.5)
            manager:hide_progress_timer_bar(false)
            manager:show_progress_timer_bar(0,1.5)
            assert(showing()); mask_prompt:set_text('MASK');mask_prompt:set_visible(true)
            state._start_standard_expire_t=43
            manager:set_progress_timer_bar_width(.5,1.5)
            assert(not showing() and starts==1 and not progress._interact_circle)
        ''')

    def test_identical_prompt_without_live_local_action_stays_native(self):
        for change in ("kyohud.settings.enable_interaction_bar=false", "kyohud.settings.enable_hud_foundation=false",
                       "state._interact_params=nil", "state._unit={}", "state._interact_expire_t=nil",
                       "params.tweak_data='corpse_alarm_pager'",
                       "params.tweak_data=nil; ext.tweak_data=nil", "params.tweak_data=''; ext.tweak_data=''",
                       "params.timer=7", "ext.tweak_data='drill_upgrade'", "params.object={}",
                       "function managers.interaction:active_unit() return {} end", "prompt:set_visible(false)",
                       "function native:hide_interaction_bar() end", "native._child_name_text='other'"):
            with self.subTest(change=change):
                lua = boot()
                lua.execute(change)
                lua.execute('''
                    manager:show_interaction_bar(0,8); manager:set_interaction_bar_width(3,8)
                    assert(starts==1 and not bar() and native._interact_circle:color().r==.375)
                ''')

    def test_initial_render_failure_and_foreign_name_never_claim(self):
        lua = boot()
        lua.execute('''
            local make=foundation.panel
            function foundation:panel(cfg)
                local b=make(self,cfg)
                function b:rect() error('missing renderer') end
                return b
            end
            manager:show_interaction_bar(0,8)
            assert(starts==1 and not bar() and prompt:visible())
            manager:hide_interaction_bar(false)
            local foreign=make(foundation,{name='kyohud_interaction_bar',visible=false})
            manager:show_interaction_bar(0,8)
            assert(starts==2 and alive(foreign) and bar()==foreign and not foreign:visible())
        ''')

    def test_resize_controller_prompt_overshoot_and_next_pager(self):
        lua = boot()
        lua.execute('''
            local text=string.char(238,128,128)..' REPAIR'
            manager:show_interact({text=text})
            params.timer=6.5
            manager:show_interaction_bar(1,6.5)
            local b, seconds=bar(),bar():child('seconds')
            assert(seconds:text()=='5,5 s' and prompt:text()==text and b:visible())
            local n=_alloc_count()
            panel_double:set_shape(0,0,1024,768); prompt:set_shape(0,464,1024,64)
            manager:resolution_changed()
            manager:set_interaction_bar_width(6.4999,6.5)
            assert(bar()==b and _alloc_count()==n and b:x()*2+b:w()==1024 and b:y()>prompt:center_y())
            assert(seconds:text()=='0,1 s')
            manager:set_interaction_bar_width(6.7,6.5)
            assert(seconds:text()=='0,0 s' and b:child('fill'):w()==b:child('track'):w())
            manager:hide_interaction_bar(true)
            assert(not showing() and starts==0 and flashes==0)
            manager:remove_interact(); assert(not prompt:visible())
            manager:show_interact({text='PAGER [G]'})
            params.tweak_data='corpse_alarm_pager'; ext.tweak_data=params.tweak_data
            manager:show_interaction_bar(0,6.5); manager:set_interaction_bar_width(3.25,6.5)
            assert(showing() and bar()==b and prompt:text()=='PAGER [G]' and not native._interact_circle)
            assert(seconds:text()=='3,3 s' and b:child('fill'):w()==b:child('track'):w()/2)
            manager:hide_interaction_bar(false)
            assert(not showing() and starts==0 and flashes==0 and not native._interact_circle)
        ''')

    def test_destroy_retires_without_touching_widgets_or_opening_a_circle(self):
        lua = boot()
        lua.execute('''
            manager:show_interaction_bar(0,8); manager:set_interaction_bar_width(3,8)
            assert(showing())
            local attempts=0
            bar().set_visible=function() attempts=attempts+1 end
            manager:destroy()
            assert(not alive(foundation) and starts==0 and attempts==0)
            manager:set_interaction_bar_width(4,8)
            assert(starts==0 and not native._interact_circle, 'stale repair revived after destroy')
        ''')

    def test_no_replay_into_a_replaced_or_unrelated_interaction(self):
        for replacement in ("state._interact_params=nil", "params.tweak_data='corpse_alarm_pager'",
                            "params.tweak_data='security_station'; ext.tweak_data=params.tweak_data",
                            "manager._hud_interaction={_hud_panel=panel_double,show_interaction_bar=function() starts=starts+1 end,set_interaction_bar_width=function() end}"):
            with self.subTest(replacement=replacement):
                lua = boot()
                lua.execute('manager:show_interaction_bar(0,8); assert(showing())')
                lua.execute(replacement)
                lua.execute('manager:set_interaction_bar_width(2,8); assert(not showing() and starts==0)')

    def test_foundation_enables_bar_for_missing_key_but_respects_saved_off(self):
        lua, loaded = _lua_with_options()
        self.assertTrue(loaded)
        self.assertIs(lua.eval('kyohud._defaults.enable_interaction_bar'), True)
        self.assertIs(lua.eval('kyohud.settings.enable_interaction_bar'), True)
        lua.execute('''
            local kh=kyohud
            local toggle=assert(MenuCallbackHandler.KY_ToggleInteractionBar)
            kh.settings.enable_hud_foundation=true
            for _, value in ipairs({'on','off'}) do
                toggle(nil,{value=function() return value end})
                kh.settings.enable_interaction_bar=(value=='off')
                kh.Load()
                assert(kh.settings.enable_interaction_bar==(value=='on'))
            end
            _ky_mem_files[kh._settings_path]='{"enable_hud_foundation":true}'
            kh.settings.enable_interaction_bar=false
            kh.Load()
            assert(kh.settings.enable_interaction_bar==true)
        ''')
        # Feed the loaded settings into the HUD, not the explicitly enabled fixture.
        hud = boot()
        hud.globals().kyohud.settings = hud.table_from(dict(lua.globals().kyohud.settings.items()))
        hud.execute('''
            manager:show_interaction_bar(0,8); manager:set_interaction_bar_width(4.5,8)
            assert(showing() and starts==0 and bar():child('seconds'):text()=='3,5 s')
        ''')
        entry, = [v for v in json.loads(contents('menu/menu.json'))['items']
                  if v.get('value') == 'enable_interaction_bar']
        self.assertEqual(entry['callback'], 'KY_ToggleInteractionBar')
        self.assertEqual(entry['enabled_by'], 'enable_hud_foundation')
        self.assertIs(entry['default_value'], True)
        for key in (entry['title'], entry['description'], 'ky_interaction_decimal'):
            self.assertIn(key, contents('lua/ky_localization.lua'))
            for language in ('english', 'french'):
                self.assertTrue(json.loads(contents(f'loc/{language}.json'))[key])

    def test_disable_restores_last_tuple_without_waiting_for_a_frame(self):
        for key in ('enable_hud_foundation', 'enable_interaction_bar'):
            with self.subTest(key=key):
                lua = boot()
                lua.globals().key = key
                lua.execute('''
                    manager:show_interaction_bar(0,8); manager:set_interaction_bar_width(3,8)
                    assert(showing() and starts==0)
                    kyohud.settings[key]=false; rt:refresh_settings(manager)
                    assert(not showing() and starts==1 and native._interact_circle:color().r==.375)
                    kyohud.settings[key]=true; rt:refresh_settings(manager)
                    foundation=rt._root_panel
                    manager:set_interaction_bar_width(4,8)
                    assert(starts==1 and not showing() and native._interact_circle:color().r==.5)
                ''')

    def test_balanced_insets_and_optical_center_with_short_and_long_timers(self):
        lua = boot('english', 1280, 720)
        lua.execute('''
            for _, total in ipairs({3,45,300}) do
                params.timer=total
                manager:show_interaction_bar(0,total)
                assert(showing() and starts==0)
                local b=bar()
                local t,s=b:child('track'),b:child('seconds')
                local edge=t:x()+t:w()
                assert(t:x()==32 and b:child('fill'):x()==t:x())
                local bg=b:child('bg')
                assert(not b:child('tile') and bg:x()==0 and bg:w()==b:w())
                assert(bg:y()==0 and bg:h()==22 and bg:h()==b:h())
                assert(bg:center_y()==t:center_y())
                local left=b:child('left')
                assert(left:visible() and left:x()==0 and left:w()==1 and left:h()==bg:h()-2)
                for _,name in ipairs({'top','bottom','right'}) do
                    local edge=b:child(name)
                    assert(edge:visible() and edge:alpha()>0 and edge:color().a>0 and edge:layer()>bg:layer())
                    assert(edge:x()+edge:w()==b:w() and edge:y()>=bg:y())
                    if name=='right' then assert(edge:w()==1 and edge:h()==bg:h()-2)
                    else assert(edge:x()==bg:x() and edge:h()==1) end
                end
                assert(b:child('top'):y()==bg:y() and b:child('bottom'):y()==bg:y()+bg:h()-1)
                assert(s:x()-edge==8 and b:w()-s:x()-s:w()==8)
                for _, current in ipairs({0,total-1.05,total}) do
                    manager:set_interaction_bar_width(current,total)
                    assert(showing() and t:x()+t:w()==edge)
                    local tx,ty,tw,th=s:text_rect()
                    assert(s:x()+tx+tw/2==(edge+b:w())/2 and tw<=s:w())
                    assert(s:y()>=0 and s:y()+s:h()<=b:h() and th<=s:h())
                    -- On the 1080p capture the visible digits sit 1 pixel above the track.
                    assert(math.abs((s:y()+ty+th/2-t:center_y())*1.5-1)<=.5)
                    if current==total-1.05 then assert(s:text()=='1.1 s') end
                end
                manager:hide_interaction_bar(false)
            end
        ''')

    def test_one_prompt_blue_progress_and_fixed_seconds(self):
        for lang in ('french', 'english'):
            for width, height in ((1920, 1080), (1024, 768)):
                with self.subTest(lang=lang, size=(width, height)):
                    lua = boot(lang, width, height)
                    lua.globals().expected = '3,5 s' if lang == 'french' else '3.5 s'
                    lua.execute('''
                        manager:show_interaction_bar(0,8)
                        assert(showing() and starts==0, 'expected only the owned bar on local start')
                        local b = bar()
                        local track, fill, seconds = b:child('track'), b:child('fill'), b:child('seconds')
                        assert(track:visible() and (not fill:visible() or fill:w()==0))
                        assert(seconds:visible() and seconds:text()=='8'..decimal..'0 s')
                        local x, w = seconds:x(), seconds:w()
                        manager:set_interaction_bar_width(4.5,8)
                        assert(showing() and starts==0 and not native._interact_circle)
                        assert(prompt==panel_double:child('interact_text') and prompt:visible() and prompt:text()==utf8.to_upper(label))
                        assert(b:y() >= prompt:center_y()+prompt:font_size()/2 and b:y()+b:h()<=panel_double:h())
                        assert(b:x()>=0 and b:x()*2+b:w()==panel_double:w())
                        assert(track:x()==fill:x() and track:y()==fill:y() and track:w()>0 and fill:h()==track:h())
                        assert(fill:visible() and fill:w()/track:w()==0.5625)
                        local c = fill:color()
                        assert(c.a==1 and c.r==0.35 and c.g==0.70 and c.b==0.95, 'expected KyoHUD blue')
                        assert(b:w()==320 and b:h()==22 and track:h()==4, 'slim track and inset icon')
                        assert(track:center_y()==b:h()/2 and fill:center_y()==track:center_y())
                        assert(seconds:visible() and seconds:text()==expected and seconds:align()=='center')
                        local tx,ty,tw,th = seconds:text_rect()
                        assert(seconds:y()+ty+th/2==track:center_y()+.5 and tx+tw/2==w/2)
                        assert(tw<=w and th<=seconds:h() and seconds:x()==x and seconds:w()==w)
                        assert(track:x()+track:w()<x and x+w<=b:w())
                        local n = _alloc_count()
                        local write = seconds.set_text
                        local calls = 0
                        function seconds:set_text(t) calls=calls+1; write(self,t) end
                        manager:set_interaction_bar_width(4.51,8)
                        assert(calls==0 and fill:w()>track:w()*0.5625 and _alloc_count()==n)
                        manager:set_interaction_bar_width(4.7,8)
                        assert(calls==1 and seconds:text()=='3'..decimal..'3 s')
                        manager:hide_interaction_bar(false)
                        assert(not showing() and prompt:visible() and starts==0 and flashes==0)
                    ''')

    def test_diesel_geometry_is_read_once_per_primitive_even_at_unchanged_progress(self):
        lua = boot()
        lua.execute('''
            manager:show_interaction_bar(0,8)
            assert(showing() and starts==0)
            local b=bar()
            local shapes, sizes, scalars = 0, 0, 0
            for _,p in ipairs({b,b:child('bg'),b:child('track'),b:child('fill'),b:child('seconds')}) do
                function p:shape()
                    shapes=shapes+1
                    return self._x,self._y,self._w,self._h
                end
                for _,key in ipairs({'x','y','w','h'}) do
                    local read=p[key]
                    p[key]=function(self) scalars=scalars+1; return read(self) end
                end
            end
            function foundation:size() sizes=sizes+1; return self._w,self._h end
            function prompt:size() sizes=sizes+1; return self._w,self._h end
            for i=1,20 do manager:set_interaction_bar_width(0,8) end
            assert(showing() and shapes==100 and sizes==40 and scalars==0, shapes..'/'..sizes..'/'..scalars)
            b:child('track').shape=function() return 40,16,nil,4 end
            manager:set_interaction_bar_width(4,8)
            assert(not showing() and starts==1 and native._interact_circle:color().r==.5)
        ''')

    def test_loss_yields_once_without_recreating_the_prompt_or_reclaiming(self):
        for fault in ("foundation:remove(b)", "b:remove(s)", "s:set_visible(false)",
                      "b:child('fill'):set_color(Color(1,1,1))", "s:set_align('left')", "s._vertical='top'",
                      "s:set_alpha(0); b.set_visible=function() end", "panel_double:remove(foundation)",
                      "s:set_text('99,0 s')", "b:set_visible(false)", "foundation:set_alpha(0)",
                      "b:child('fill').set_shape=function() end", "s.set_text=function() end",
                      "b:child('track'):set_shape(0,0,0,0)", "kyohud.settings.enable_interaction_bar=false",
                      "params.timer=nil"):
            with self.subTest(fault=fault):
                lua = boot()
                lua.execute('''
                    manager:show_interaction_bar(0,8)
                    manager:set_interaction_bar_width(4,8)
                    assert(showing() and starts==0)
                    b=bar(); s=b:child('seconds')
                ''')
                lua.execute(fault)
                if fault == 'panel_double:remove(foundation)':
                    lua.execute('rt:mount(manager); foundation=assert(rt._root_panel)')
                lua.globals().incoming = 4.01 if '99,0' in fault else 4.5
                lua.execute('''
                    manager:set_interaction_bar_width(incoming,8)
                    assert(starts==1 and not showing(), 'single handoff in the same dispatch')
                    local circle=assert(native._interact_circle)
                    assert(circle:visible() and circle:color().r==incoming/8 and prompt:visible())
                    foundation:set_alpha(1); kyohud.settings.enable_interaction_bar=true
                    manager:set_interaction_bar_width(6,8)
                    assert(starts==1 and circle==native._interact_circle and circle:color().r==.75 and not showing())
                    manager:hide_interaction_bar(false)
                    assert(not native._interact_circle and not showing() and not alive(circle))
                    params.timer=8; manager:show_interaction_bar(0,8)
                    assert(showing() and not native._interact_circle and bar():child('seconds'):text()=='8,0 s')
                ''')


class GameRelayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spike.DrillGameSourceTests.setUpClass()
        cls.lib = Path(os.environ['KYOHUD_PD2_LUA']) / 'lib'
        cls.catalog = (cls.lib / 'tweak_data/interactiontweakdata.lua').read_text(encoding='utf-8-sig')
        hud = (cls.lib / 'managers/hudmanagerpd2.lua').read_text(encoding='utf-8-sig')
        cls.timer_relays = [cls.method(hud, 'HUDManager', name) for name in (
            'hide_progress_timer_bar', 'remove_progress_timer', 'set_progress_timer_bar_valid')]

    @staticmethod
    def method(source, cls, name):
        match = re.search(rf'^function {cls}:{name}\(.*?^end$', source, re.M | re.S)
        if not match:
            raise AssertionError(f'missing native {cls}:{name}')
        return match[0]

    def load_catalog(self):
        self.lua.execute('''
            function clone(t) local r={}; for k,v in pairs(t) do r[k]=v end; return r end
            function deep_clone(t)
                if type(t)~='table' then return t end
                local r={}; for k,v in pairs(t) do r[k]=deep_clone(v) end; return r
            end
            tweak_data.safehouse = {heisters={}}
        ''')
        self.lua.execute(self.catalog, name='@lib/tweak_data/interactiontweakdata.lua')
        self.lua.execute('catalog=InteractionTweakData:new(tweak_data)')

    def test_catalog_duration_replay_through_real_hud_relays(self):
        # Exercise the presentation boundary, not the eligibility/gameplay of each mission.
        self.load_catalog()
        self.lua.globals().ModPath = ROOT.as_posix() + '/'
        for path in ('lua/core.lua', 'lua/hud/equipment.lua', 'lua/hud/components/crew_card.lua'):
            self.lua.execute(contents(path), name='@' + path)
        self.lua.execute('TweakData={}; DB={has=function() return true end}')
        for name in ('texturecorrectiontweakdata', 'hudiconstweakdata', 'equipmentstweakdata', 'tweakdatapd2'):
            path = 'lib/tweak_data/' + name + '.lua'
            source = (self.lib.parent / path).read_text(encoding='utf-8-sig')
            self.lua.execute('local function print() end; local function require(k) '
                             'assert(k=="lib/tweak_data/TextureCorrectionTweakData") end\n' + source, name='@' + path)
        self.lua.execute('''
            -- _init_pd2 overwrites the original cable ties and adds the deployable crops.
            local icons=HudIconsTweakData:new()
            tweak_data.hud_icons=icons; tweak_data.equipments=EquipmentsTweakData:new()
            tweak_data.interaction=catalog
            local function unused() end
            TweakData._init_pd2({hud_icons=icons,_setup_point_of_no_returns=unused,
                _setup_scene_poses=unused,_setup_scene_pose_items=unused})
            local nimble={texture='guis/textures/pd2/skilltree_2/icons_atlas_2',texture_rect={800,320,80,80}}
            local expected={intimidate='equipment_cable_ties',intimidate_and_search='equipment_cable_ties',
                drill_jammed='equipment_drill',security_station='equipment_hack_ipad',revive='interaction_help',
                free='interaction_free',first_aid_kit='equipment_first_aid_kit',pick_lock_easy=nimble,
                open_door_with_keys='equipment_bank_manager_key',man_trunk_picklock=nimble,
                trai_hold_picklock_toolsafe=nimble,pick_lock_hard_no_skill=nimble,lockpick_locker=nimble,
                take_ticket='equipment_ticket',take_tape='equipment_tape',corpse_dispose='equipment_body_bag',
                bodybags_bag='equipment_bodybags_bag',grenade_crate='equipment_grenade_crate',sentry_gun='equipment_sentry',
                sentry_gun_revive='equipment_sentry',spy_camera_pickup='equipment_spy_camera',
                hold_circle_cutter='equipment_glasscutter',pickup_harddrive='equipment_harddrive',
                apply_thermite_paste='equipment_thermite',methlab_caustic_cooler='equipment_caustic_soda',
                answer_call='pd2_phone',cut_fence='pd2_wirecutter',chca_start_hacking='pd2_computer',
                cas_start_drill='equipment_drill',driving_drive='pd2_car',carry_drop='pd2_loot',
                hold_open_vault='pd2_door',disarm_bomb='pd2_c4',gage_assignment='pd2_loot',
                hold_open_door='pd2_door',reboot_computer='pd2_computer',huge_lance='equipment_drill',
                pent_pick_lock=nimble,pent_glass_cutting='equipment_glasscutter',
                hold_born_untie='interaction_free',cash_register='interaction_money_wrap',
                hold_cut_cable='pd2_wirecutter',trai_fix_cable='pd2_fix',sand_help_vlad='interaction_help',
                hold_open_bomb_case='pd2_c4',hold_search_c4='pd2_generic_look',
                sc_tape_loop='equipment_spy_camera',hostage_convert='minions_converted',
                sand_open_first_aid_kit='equipment_first_aid_kit',sand_release_vlad='interaction_free',
                atm_interaction='interaction_money_wrap',hold_disable_alarm='wp_detected',
                enter_code='interaction_keyboard',trai_hold_refuel_locomotive='equipment_gasoline',
                chca_place_bug='equipment_audio_device',hold_pull_switch='wp_powerbutton',
                hold_open_window='pd2_door',hold_open_the_safe='equipment_generic_key',
                deep_hold_turn_off_valve='pd2_water_tap',hold_place_strap='equipment_cargo_strap',
                zipline_mount='wp_winch',cas_take_hook='equipment_winch_hook',
                hold_fire_missile='wp_target',bex_activate_flare='pd2_fire',
                fex_take_alarm_clock='equipment_timer',fex_take_wire='interaction_powercord',
                fex_take_alarm_clock_axis='equipment_timer',hold_release_hatch='pd2_door',
                glc_hold_take_handcuffs='pd2_loot',sand_open_handcuffs='interaction_free',
                pku_safe='pd2_loot',safe_carry_drop='pd2_loot',
                fex_pickup_harddrive='equipment_harddrive',hold_take_blueprints='equipment_blueprint',
                hold_take_diamond_briefcase='interaction_diamond',uno_hold_pku_gold='interaction_gold',
                gen_pku_body='equipment_body_bag',ranc_turret_part_carry='equipment_sentry',
                trai_printing_plates_carry='equipment_plates',pent_gnome_carry='pd2_loot',
                invisible_interaction_open={texture='guis/dlcs/deep/textures/pd2/pre_planning/preplan_icon_types',
                    texture_rect={0,192,48,48}},
                corpse_alarm_pager={texture='guis/textures/pd2/specialization/icons_atlas',
                    texture_rect={64,256,64,64}}}
            local retained
            covered={}
            for id, data in pairs(catalog) do
                if type(data)=='table' and type(data.timer)=='number' and data.timer>0 then
                    local total=data.timer
                    ext.tweak_data=id; ext._tweak_data=data
                    state._interact_params={object=drill, timer=total, tweak_data=id}
                    state._interact_expire_t=total
                    manager:show_interact({text='[J] '..id})
                    manager:show_interaction_bar(0,total)
                    assert(showing() and not native._interact_circle, id..' at start')
                    local symbol=assert(bar():child('icon'),id..' has no icon')
                    retained=retained or symbol
                    assert(symbol==retained and symbol:visible() and symbol:alpha()==1 and symbol:parent()==bar())
                    assert(math.max(symbol:w(),symbol:h())==16 and symbol:layer()>bar():child('bg'):layer())
                    local tint=symbol:color()
                    assert(tint.b==1 and tint.r<tint.g and tint.g<tint.b and tint.a==1)
                    assert(symbol:x()>0 and symbol:x()+symbol:w()<bar():child('track'):x())
                    assert(symbol:y()>0 and symbol:y()*2+symbol:h()==bar():h())
                    local art=data.action_text_id=='hud_action_picking_lock' and nimble or icons[expected[id]] or expected[id]
                    if art then
                        assert(symbol:texture_name()==art.texture,id..' wrong atlas')
                        for i=1,4 do assert(symbol._texture_rect[i]==art.texture_rect[i],id..' wrong crop') end
                    end
                    manager:set_interaction_bar_width(total/2,total)
                    assert(showing() and not native._interact_circle, id..' at midpoint')
                    assert(symbol==bar():child('icon') and symbol:visible())
                    assert(bar():child('fill'):w()==bar():child('track'):w()/2, id)
                    covered[id]=true
                    manager:hide_interaction_bar(false)
                    assert(not showing() and not native._interact_circle and prompt:visible())
                end
            end
            assert(circles==0 and covered.corpse_alarm_pager and covered.security_station and covered.lance_jammed and covered.chas_breach_shutter)
            for id in pairs(expected) do assert(covered[id],id..' not exercised') end
            check_neighbors()
        ''')

    def test_pager_game_timer_binding_cancel_and_handoff_host_and_client(self):
        self.load_catalog()
        path = 'units/interactions/interactionext.lua'
        source = (self.lib / path).read_text(encoding='utf-8-sig')
        self.lua.execute('IntimitateInteractionExt=class(BaseInteractionExt)')
        for name in ('_at_interact_start', '_at_interact_interupt', '_interact_blocked', '_is_in_required_state', 'interact'):
            self.lua.execute(self.method(source, 'IntimitateInteractionExt', name), name='@lib/'+path)
        self.lua.execute('''
            local id='corpse_alarm_pager'
            ext.tweak_data=id; ext._tweak_data=catalog[id]; tweak_data.interaction[id]=catalog[id]
            ext.interact=nil; ext._nbr_interactions=0; setmetatable(ext,{__index=IntimitateInteractionExt})
            function managers.player:upgrade_value(cat,k) assert(k=='alarm_pager_speed_multiplier'); return .8 end
            function managers.player:has_special_equipment() return false end
            function managers.player:crew_ability_upgrade_value() error('pager uses its own duration') end
            tweak_data.achievement={}
            local loc=managers.localization; local old=loc.text
            function loc:text(k,m)
                if k==catalog[id].text_id then return 'PAGER '..m.BTN_INTERACT end
                if k=='hud_int_release_cancel_alarm' then return 'CANCEL ALARM '..m.BTN_INTERACT end
                return old(self,k,m)
            end
            local host, sent, decisions, bluffs=true,{}, {},0
            Network={is_server=function() return host end}
            local brain={_get_radio_id=function(_,k) return k end,
                on_alarm_pager_interaction=function(_,status) table.insert(decisions,status) end}
            function drill:brain() return brain end
            function drill:contour() return {add=function() return 1 end,remove_by_id=function() end} end
            function drill:key() return 7 end
            function drill:character_damage() return {dead=function() return true end} end
            function drill:sound() return {stop=function() end} end
            drill:base().set_material_state=function() end
            player:sound().say=function(_,event) table.insert(events.sounds,event) end
            managers.enemy={get_corpse_unit_data_from_key=function() return {u_id=17} end}
            managers.groupai={state=function() return {sync_alarm_pager_bluff=function() bluffs=bluffs+1 end} end}
            local session=managers.network:session()
            function session:send_to_peers_synched(name,a,b,c,d,e)
                if name=='sync_teammate_progress' then
                    assert(a==1 and c==id); table.insert(events.peers,{b,d,e})
                else
                    assert(name=='alarm_pager_interaction' and a==17 and b==id); table.insert(sent,c)
                end
            end
            session.send_to_host=session.send_to_peers_synched
            for i=1,3 do
                host=i==1; binding='j'; state._setting_tap_to_interact_show_text=i==2
                local n=#sent
                local params=start(); tick(4)
                assert(params.timer==8 and showing() and bar():child('seconds'):text()=='4,0 s')
                assert(prompt:text()==(i==2 and 'CANCEL ALARM [J]' or 'PAGER [J]'))
                assert(#sent==n+1 and sent[n+1]==1 and events.starts==i and #events.peers==2*i-1)
                if i==1 then
                    foundation:remove(bar()); tick(1)
                    assert(not showing() and circles==1 and native._interact_circle._circle:color().red==.625)
                end
                if i<3 then release() else tick(4.1) end
                assert(not showing() and not native._interact_circle and circles==1 and #events.peers==2*i)
                assert(events.peers[2*i][3]==(i==3) and events.flashes==0)
                local cue=foundation:child('kyohud_hold_end')
                assert((cue and cue:visible() or false)==(i==3), 'pager hold handoff')
                check_neighbors()
            end
            assert(table.concat(sent,',')=='1,1,2,1,3' and bluffs==1)
            assert(table.concat(decisions,',')=='started,interrupted')
        ''')

    def test_thermal_drill_modified_timer_release_and_native_handoff(self):
        self.load_catalog()
        self.lua.execute('''
            binding='f'
            ext.tweak_data='lance_jammed'; ext._tweak_data=catalog.lance_jammed
            local loc=managers.localization
            local old=loc.text
            function loc:text(id, macros)
                if id=='hud_int_equipment_lance_jammed' then
                    return 'MAINTENIR '..macros.BTN_INTERACT..' : RALLUMER LA PERCEUSE THERMIQUE'
                end
                return old(self,id,macros)
            end
            local session=managers.network:session()
            function session:send_to_peers_synched(name,kind,on,id,total,done)
                assert(name=='sync_teammate_progress' and kind==1 and id=='lance_jammed')
                table.insert(events.peers,{on,total,done})
            end
            local params=start(); tick(4.5)
            assert(params.timer==8 and device._current_timer==97 and circles==0)
            assert(prompt:text()=='MAINTENIR [F] : RALLUMER LA PERCEUSE THERMIQUE')
            assert(showing() and bar():child('seconds'):text()=='3,5 s')
            foundation:remove(bar()); tick(.5)
            assert(native._interact_circle._circle:color().red==.625 and circles==1 and not showing())
            assert(events.starts==1 and #events.peers==1 and #events.sounds==1 and events.sounds[1]=='bar_thermal_lance_fix')
            release()
            assert(not native._interact_circle and not showing() and #events.peers==2 and #events.sounds==2)
            check_neighbors()
        ''')

    def test_mask_off_and_civilian_start_progress_and_release(self):
        self.load_catalog()
        for cls in ('PlayerMaskOff', 'PlayerCivilian'):
            source = (self.lib / 'units/beings/player/states' / (cls.lower()+'.lua')).read_text(encoding='utf-8-sig')
            self.lua.execute(f'{cls}=class(PlayerStandard)')
            methods = ['_start_action_interact', '_interupt_action_interact']
            if cls == 'PlayerCivilian':
                methods.append('_update_interaction_timers')
            for name in methods:
                self.lua.execute(self.method(source, cls, name), name='@lib/units/beings/player/states/'+cls.lower()+'.lua')
            self.lua.globals().mode = self.lua.globals()[cls]
            self.lua.execute('''
                setmetatable(state, {__index=mode})
                ext.tweak_data='security_station'; ext._tweak_data=catalog.security_station
                local session=managers.network:session()
                local count=0
                function session:send_to_peers_synched(name,kind,on,id,total,done)
                    assert(name=='sync_teammate_progress' and id==ext.tweak_data)
                    count=count+1
                end
                manager:show_interact({text='HACK [J]'})
                state:_start_action_interact(1,{},ext._tweak_data.timer,drill)
                assert(showing() and count==1 and bar():child('seconds'):text()=='3,0 s')
                tick(1.25)
                assert(showing() and prompt:text()=='HACK [J]' and bar():child('seconds'):text()=='1,8 s')
                state:_interupt_action_interact()
                assert(not showing() and not native._interact_circle and circles==0 and count==2)
                check_neighbors()
            ''')

    def test_instant_action_never_starts_either_progress_view(self):
        self.load_catalog()
        self.lua.execute('''
            ext.tweak_data='paper_pickup'; ext._tweak_data=catalog.paper_pickup
            assert(ext._tweak_data.timer==nil and ext:selected(player))
            local redirects=0
            function state:_play_interact_redirect() redirects=redirects+1 end
            assert(state:_check_action_interact(0, {btn_interact_press=true, btn_interact_state=true}))
            assert(redirects==1 and events.requests==1 and events.starts==0 and not bar() and circles==0)
            check_neighbors()
        ''')

    def setUp(self):
        lua = self.lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(STUBS)
        lua.execute(FIXTURE)
        lua.execute(HOST)
        lua.execute(contents('.github/interaction_exclusive_spike/drill_host_fixture.lua'))
        for name, source in spike.DrillGameSourceTests.chunks:
            if name.startswith('HUDManager:'):
                name = 'managers/hudmanagerpd2.lua'
            lua.execute(source, name='@lib/' + name)
        for relay in self.timer_relays:
            lua.execute(relay, name='@lib/managers/hudmanagerpd2.lua')
        load_modules(lua)
        lua.globals().decimal = json.loads(contents('loc/french.json'))['ky_interaction_decimal']
        lua.execute('''
            -- Restore the unwrapped game writer after fixture setup. Count actual
            -- circle constructions instead, including any transient duplicates.
            local writer = HUDInteraction.show_interaction_bar
            setup_game()
            function ext:set_text_dirty(dirty) self._text_dirty=dirty end
            HUDInteraction.show_interaction_bar = writer
            local new = CircleBitmapGuiObject.new
            circles = 0
            function CircleBitmapGuiObject:new(...)
                assert(not showing(), 'two visual writers')
                circles = circles + 1
                return new(self, ...)
            end
        ''')
        lua.execute(READY)
        lua.execute('''
            manager:_create_interaction(hud)
            native = manager._hud_interaction
            prompt = panel_double:child('interact_text')
            function start()
                assert(ext:selected(player))
                assert(prompt:visible() and not showing() and not native._interact_circle)
                assert(state:_check_action_interact(0, {btn_interact_press=true, btn_interact_state=true}))
                assert(showing() and not native._interact_circle and bar():child('seconds'):text()=='8,0 s')
                return state._interact_params
            end
            function release() state:_check_action_interact(5, {btn_interact_release=true}) end
        ''')

    def prepare_mask(self):
        # Stop the fixture's independent progress timer before using that channel for the mask.
        self.lua.execute('''
            manager:hide_progress_timer_bar(false); manager:remove_progress_timer()
            timer=manager._progress_timer; hint=panel_double:child('progress_timer_text')
            assert(not hint:visible() and not timer._interact_circle and not prompt:visible())
            PlayerMaskOff=class(PlayerStandard); setmetatable(state,{__index=PlayerMaskOff})
            function state:_changing_weapon() return false end
            local movement=player:movement()
            function movement:current_state_name() return 'mask_off' end
            local settings=managers.controller:get_settings('pc')
            function settings:get_connection(id)
                assert(id=='use_item'); return {get_input_name_list=function() return {'h'} end}
            end
            local session=managers.network:session()
            function session:send_to_peers_synched(name,kind,on,id,total,done)
                assert(name=='sync_teammate_progress' and kind==3 and id=='mask_on_action')
                table.insert(events.peers,{on,total,done})
            end
            finished=0
            function PlayerStandard:say_line() finished=finished+1 end
            function managers.player:set_player_state(name) assert(name=='standard');finished=finished+1 end
            managers.achievment={award=function(_,id) assert(id=='no_one_cared_who_i_was');finished=finished+1 end}
            function start_mask(t) assert(state:_check_use_item(t,{btn_use_item_press=true,btn_use_item_state=true})) end
            function release_mask(t) state:_check_use_item(t,{btn_use_item_release=true}) end
        ''')
        data = (self.lib / 'tweak_data/playertweakdata.lua').read_text(encoding='utf-8-sig')
        self.lua.execute('tweak_data.player={};local self=tweak_data.player;'+re.search(
            r'self\.put_on_mask_time = [\d.]+', data)[0])
        for cls, methods in (('PlayerStandard', ['_interacting']), ('PlayerMaskOff', [
                '_check_use_item', '_start_action_state_standard', '_update_start_standard_timers',
                '_interupt_action_start_standard', '_end_action_start_standard'])):
            path = 'units/beings/player/states/'+cls.lower()+'.lua'
            source = (self.lib / path).read_text(encoding='utf-8-sig')
            for name in methods:
                self.lua.execute(self.method(source, cls, name), name='@lib/'+path)

    def test_mask_real_order_cancel_then_complete_with_use_item_binding(self):
        self.prepare_mask()
        self.lua.execute('''
            local duration=tweak_data.player.put_on_mask_time
            start_mask(30)
            assert(hint:visible() and hint:text()=='HUD_STARTING_HEIST' and #events.peers==1)
            assert(showing() and circles==0 and not timer._interact_circle, 'mask created stock circle')
            assert(not prompt:visible() and not native._interact_circle and events.peers[1][2]==duration)
            local b=bar()
            state:_update_start_standard_timers(30+duration/2)
            assert(b:child('fill'):w()==b:child('track'):w()/2 and b:child('seconds'):text()=='1,0 s')
            release_mask(30+duration/2)
            assert(not showing() and not hint:visible() and circles==0 and finished==0)
            assert(#events.peers==2 and not events.peers[2][1] and not events.peers[2][3])
            state._setting_tap_to_interact_show_text=true
            start_mask(45)
            assert(showing() and bar()==b and hint:text()==utf8.to_upper('Relâcher [H]'))
            assert(state:_update_start_standard_timers(45+duration))
            assert(not showing() and not hint:visible() and circles==0 and events.flashes==0)
            assert(finished==3 and #events.peers==4 and events.peers[4][3])
        ''')

    def test_mask_loss_returns_to_progress_timer_without_restarting_or_replaying_on_release(self):
        self.prepare_mask()
        self.lua.execute('''
            tweak_data.player.put_on_mask_time=4
            start_mask(10); state:_update_start_standard_timers(12)
            assert(showing() and circles==0 and bar():child('seconds'):text()=='2,0 s')
            foundation:remove(bar()); state:_update_start_standard_timers(12.5)
            local c=assert(timer._interact_circle)
            assert(not showing() and circles==1 and c._circle:color().red==.625 and not native._interact_circle)
            state:_update_start_standard_timers(13)
            assert(timer._interact_circle==c and c._circle:color().red==.75 and hint:visible() and #events.peers==1)
            release_mask(13); assert(not timer._interact_circle and not hint:visible() and #events.peers==2)
            start_mask(15); assert(showing()); foundation:remove(bar()); release_mask(16)
            assert(not showing() and circles==1 and not timer._interact_circle and #events.peers==4 and finished==0)
        ''')

    def test_vehicle_exit_native_deadline_cancel_finish_and_loss(self):
        path='units/beings/player/states/playerdriving.lua'
        src=(self.lib / path).read_text(encoding='utf-8-sig')
        self.lua.execute('PlayerDriving=class(PlayerStandard);'+re.search(r'PlayerDriving\.EXIT_VEHICLE_TIMER = [\d.]+',src)[0])
        std=(self.lib / 'units/beings/player/states/playerstandard.lua').read_text(encoding='utf-8-sig')
        self.lua.execute(self.method(std,'PlayerStandard','is_deploying'))
        for name in ('_start_action_exit_vehicle','_interupt_action_exit_vehicle','_update_action_timers','_end_action_exit_vehicle'):
            self.lua.execute(self.method(src,'PlayerDriving',name),name='@lib/'+path)
        self.lua.execute('''
            manager:hide_progress_timer_bar(false);manager:remove_progress_timer()
            local hint=panel_double:child('progress_timer_text')
            local timer=manager._progress_timer
            setmetatable(state,{__index=PlayerDriving})
            local left=0
            function state:cb_leave() left=left+1 end
            local movement=player:movement(); function movement:current_state_name() return 'driving' end
            state._vehicle_ext={allow_exit=function() return true end}
            local d=PlayerDriving.EXIT_VEHICLE_TIMER
            assert(state:_start_action_exit_vehicle(1))
            assert(showing() and circles==0 and hint:text()=='HUD_ACTION_EXIT_VEHICLE')
            state:_update_action_timers(1+d/2)
            assert(math.abs(bar():child('fill'):w()/bar():child('track'):w()-.5)<.0001)
            assert(bar():child('seconds'):text()=='0,2 s')
            state:_interupt_action_exit_vehicle(); assert(not showing() and not hint:visible() and left==0)
            assert(state:_start_action_exit_vehicle(2)); state:_update_action_timers(2+d)
            assert(not showing() and left==1 and not hint:visible() and circles==0)
            assert(state:_start_action_exit_vehicle(3)); foundation:remove(bar());state:_update_action_timers(3+d*.75)
            assert(not showing() and circles==1 and math.abs(timer._interact_circle._circle:color().red-.75)<.0001)
            state:_interupt_action_exit_vehicle(); assert(left==1 and not timer._interact_circle)
        ''')

    def test_equipment_native_validity_cancel_complete_and_invalid_handoff(self):
        path='units/beings/player/states/playerstandard.lua'
        src=(self.lib / path).read_text(encoding='utf-8-sig')
        for name in ('_start_action_use_item','_update_use_item_timers','_interupt_action_use_item','_end_action_use_item'):
            self.lua.execute(self.method(src,'PlayerStandard',name),name='@lib/'+path)
        self.lua.execute('''
            manager:hide_progress_timer_bar(false); manager:remove_progress_timer()
            local timer=manager._progress_timer
            local hint,bad=panel_double:child('progress_timer_text'),panel_double:child('progress_timer_invalid_text')
            local mode,valid,uses,stops='standard',true,0,0
            local movement=player:movement();function movement:current_state_name() return mode end
            local pm=managers.player
            function pm:selected_equipment_deploy_timer() return 2 end
            function pm:selected_equipment_deploying_text() return 'deploy' end
            function pm:selected_equipment_id() return 'doctor_bag' end
            function pm:selected_equipment_sound_start() end
            function pm:selected_equipment_sound_interupt() end
            function pm:selected_equipment_sound_done() end
            function pm:selected_equipment() return {} end
            function pm:check_selected_equipment_placement_valid() return valid end
            function pm:use_selected_equipment() uses=uses+1 end
            function managers.localization:to_upper_text(id, macros)
                return utf8.to_upper(self:text(id,macros))
            end
            local settings=managers.controller:get_settings('pc')
            function settings:get_connection(id) assert(id=='use_item'); return {get_input_name_list=function() return {'h'} end} end
            pm:player_timer().time=function() return 1 end
            state._equipped_unit={base=function() return {weapon_tweak_data=function() return {timers={}} end} end}
            function player:equipment() return {on_deploy_interupted=function() stops=stops+1 end} end
            local session=managers.network:session()
            function session:send_to_peers_synched(name,kind,on,id,total,done)
                assert(name=='sync_teammate_progress' and kind==2 and id==(on and 'doctor_bag' or ''))
                table.insert(events.peers,{on,total,done})
            end
            state:_start_action_use_item(10)
            assert(showing() and circles==0 and hint:visible() and hint:text()=='DEPLOY')
            state:_update_use_item_timers(10.5); assert(showing() and not bad:visible())
            valid=false;state:_update_use_item_timers(11)
            assert(showing() and not timer._interact_circle and not hint:visible() and bad:visible())
            assert(bad:text()=='HUD_DEPLOY_VALID_HELP' and bar():child('seconds'):text()=='1,0 s')
            valid=true;state:_update_use_item_timers(11.5)
            assert(hint:visible() and not bad:visible() and showing() and not timer._interact_circle)
            state:_interupt_action_use_item();assert(not showing() and not hint:visible() and stops==1 and uses==0)
            mode='carry';state:_start_action_use_item(20);state:_update_use_item_timers(22)
            assert(not showing() and not hint:visible() and uses==1 and stops==2 and circles==0 and events.peers[4][3])
            assert(assert(foundation:child('kyohud_hold_end'),'deploy finish'):visible())
            state._setting_tap_to_interact_show_text=true;state:_start_action_use_item(30)
            valid=false;state:_update_use_item_timers(31)
            assert(showing() and bad:visible() and bad:text()==utf8.to_upper('Relâcher [H]'))
            foundation:remove(bar());state:_update_use_item_timers(31.25)
            local c=assert(timer._interact_circle); assert(circles==1 and not showing() and c._circle:color().red==.625)
            assert(c._circle:texture_name()=='guis/textures/pd2/hud_progress_invalid' and bad:visible() and not hint:visible())
            valid=true;state:_update_use_item_timers(31.5)
            assert(timer._interact_circle==c and hint:visible() and not bad:visible() and c._circle:color().red==.75)
            state:_interupt_action_use_item();assert(stops==3 and uses==1 and #events.peers==6 and not timer._interact_circle)
        ''')

    def test_other_progress_timer_keeps_native_validity_after_mask_cancel(self):
        self.prepare_mask()
        self.lua.execute('''
            start_mask(30); assert(showing()); release_mask(31)
            state._use_item_expire_t=42
            manager:show_progress_timer_bar(0,2); manager:show_progress_timer({text='EQUIPMENT'})
            manager:set_progress_timer_bar_valid(false)
            manager:set_progress_timer_bar_width(1,2)
            local invalid=panel_double:child('progress_timer_invalid_text')
            assert(not showing() and circles==1 and not hint:visible() and invalid:visible())
            assert(timer._interact_circle._circle:color().red==.5 and not native._interact_circle)
            manager:set_progress_timer_bar_valid(true)
            assert(hint:visible() and not invalid:visible() and hint:text()=='EQUIPMENT')
            manager:hide_progress_timer_bar(false);manager:remove_progress_timer()
            assert(not hint:visible() and not timer._interact_circle and #events.peers==2)
        ''')

    def test_real_loss_at_half_uses_next_tuple_not_the_drill_or_a_second_start(self):
        self.lua.execute('''
            binding='j'; state._setting_tap_to_interact_show_text=true
            local params = start()
            local text = utf8.to_upper('Relâcher [J]')
            tick(4)
            check_running(params,4)
            assert(prompt:text()==text and bar():child('seconds'):text()=='4,0 s' and circles==0)
            foundation:remove(bar())
            tick(.5)
            check_running(params,3.5)
            assert(circles==1 and not showing() and manager._native_calls==1)
            local c = assert(native._interact_circle)
            assert(c._circle:visible() and c._circle:color().red==.5625)
            assert(prompt==panel_double:child('interact_text') and prompt:visible() and prompt:text()==text)
            tick(.5)
            assert(native._interact_circle==c and c._circle:color().red==.625 and circles==1)
            check_running(params,3)
            release()
            assert(not native._interact_circle and not alive(c._circle) and not alive(c._bg_circle))
            assert(events.starts==1 and events.requests==0 and #events.sounds==2 and #events.peers==2)
            check_neighbors()
        ''')

    def test_actual_release_then_next_action_and_refused_finish(self):
        self.lua.execute('''
            local params = start()
            tick(4.5)
            check_running(params,3.5)
            local b = bar()
            assert(prompt:text()=='RÉPARER [V]' and b:child('fill'):w()==b:child('track'):w()*.5625)
            assert(b:child('seconds'):text()=='3,5 s' and b:child('seconds'):visible())
            release()
            assert(not showing() and prompt:visible() and not native._interact_circle and circles==0)
            assert(not state._interact_params and events.requests==0 and events.flashes==0 and device._jammed)
            binding='k'
            assert(start()~=params and bar()==b and prompt:text()=='RÉPARER [K]')
            ext._disabled=true
            assert(tick(8.1))
            assert(not showing() and circles==0 and events.flashes==0 and events.requests==1)
            assert(events.sequences==0 and events.unjams==0 and device._jammed and device._current_timer==97)
            assert(assert(foundation:child('kyohud_hold_end'),'hold ended despite refusal'):visible())
            check_neighbors()
        ''')

    def test_release_is_first_relay_after_loss(self):
        self.lua.execute('''
            local params=start(); tick(4); check_running(params,4)
            bar():remove(bar():child('seconds')); release()
            assert(not showing() and circles==0 and not native._interact_circle)
            assert(prompt:visible() and events.requests==0 and events.flashes==0 and device._jammed)
            check_neighbors()
        ''')

    def test_finish_leaves_actual_repair_and_device_countdown_to_game(self):
        self.lua.execute('''
            local params=start(); tick(4); check_running(params,4)
            assert(tick(4))
            assert(not showing() and not prompt:visible() and events.requests==1 and events.sequences==1)
            assert(circles==0 and events.flashes==0 and device._jammed and events.unjams==0)
            assert(events.sequence_target==drill and events.starts==1 and #events.peers==2)
            assert(assert(foundation:child('kyohud_hold_end'),'hold before actual unjam'):visible())
            events.sequence_target:timer_gui():start()
            device:update(drill,10,1)
            assert(not device._jammed and events.unjams==1 and device._current_timer==96)
            check_neighbors()
        ''')
