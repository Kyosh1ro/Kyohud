"""Native-shaped tests for the standalone LuaJIT interaction spike."""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime
from test_hud_gauge import STUBS

RENDERER = Path(__file__).with_name("interaction_exclusive_spike") / "renderer.lua"

FIXTURE = """
PlayerBase = { PLAYER_INFO_HUD_PD2 = 'safe' }
tweak_data = { hud_present = { text_font = 'fonts/font_medium_mf', text_size = 24 } }
utf8 = { to_upper = function(t) return (string.upper(t):gsub('é', 'É')) end }
panel_double:set_shape(0, 0, 1280, 720)
hud = { panel = panel_double }
manager = { _script_calls = 0, _native_calls = 0 }
managers = { hud = manager }
function manager:script(id)
    assert(id == PlayerBase.PLAYER_INFO_HUD_PD2)
    self._script_calls = self._script_calls + 1
    return hud
end
manager._progress_timer = panel_double:panel({ name = 'progress_timer' })
manager._pd2_hud_interaction = { marker = true }
sibling = panel_double:panel({ name = 'foreign' })

-- hudmanagerpd2.lua:904–931: script table, no returned values from the relays.
function manager:_create_interaction(arg)
    arg = arg or managers.hud:script(PlayerBase.PLAYER_INFO_HUD_PD2)
    self._native_calls = self._native_calls + 1
    self._hud_interaction = { prompt = arg.panel:text({ name = 'interact_text', visible = false }) }
    function self._hud_interaction:show_interact(data)
        self.prompt:set_text(data.text)
        self.prompt:set_visible(true)
    end
end
function manager:show_interact(data) self._hud_interaction:show_interact(data) end
function manager:remove_interact()
    if self._hud_interaction then self._hud_interaction:remove_interact() end
end
function manager:show_interaction_bar(current, total) self._hud_interaction:show_interaction_bar(current, total) end
function manager:set_interaction_bar_width(current, total) self._hud_interaction:set_interaction_bar_width(current, total) end
function manager:hide_interaction_bar(complete) self._hud_interaction:hide_interaction_bar(complete) end

function mount()
    local factory = spike.make_factory(manager._create_interaction, true)
    assert(select('#', factory(manager, hud)) == 0)
    return assert(panel_double:child('kyohud_interaction_spike'), 'fresh qualifying call did not mount'), factory
end
"""


class ExclusiveInteractionPrototype(unittest.TestCase):
    def run_lua(self, scenario):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(STUBS)
        lua.execute(FIXTURE)
        self.assertTrue(RENDERER.is_file(), "The LuaJIT spike is missing")
        before = set(lua.globals().keys())
        result = lua.execute(RENDERER.read_text(encoding="utf-8"))
        self.assertEqual(set(lua.globals().keys()), before)
        lua.globals().spike = result
        lua.execute(scenario)

    def test_native_default_preserves_original_calls_and_returns(self):
        self.run_lua("""
            local original = manager._create_interaction
            spike.make_factory(original)(manager)
            manager:show_interact({ text = 'NATIVE' })
            assert(manager._native_calls == 1 and manager._script_calls == 1)
            assert(panel_double:child('interact_text'):text() == 'NATIVE')
            assert(panel_double:child('kyohud_interaction_spike') == nil)
            local count = 0
            local spy = function(receiver, ...)
                count = count + 1
                assert(receiver == manager and select('#', ...) == 2)
                local a, b = ...
                assert(a == nil and b == false)
                return 42, nil
            end
            local factory = spike.make_factory(spy, false)
            local function result(...) assert(select('#', ...) == 2 and (...) == 42) end
            result(factory(manager, nil, false))
            assert(count == 1 and manager._create_interaction == original)
        """)

    def test_one_presentation_and_no_change_to_native_neighbors(self):
        self.run_lua("""
            local timer, downed = manager._progress_timer, manager._pd2_hud_interaction
            local original = manager._create_interaction
            local root, factory = mount()
            local instance = manager._hud_interaction
            assert(root:parent() == panel_double)
            assert(panel_double:child('interact_text') == nil and manager._native_calls == 0)
            assert(manager._script_calls == 0 and manager._create_interaction == original)
            factory(manager, hud)
            assert(manager._hud_interaction == instance and panel_double:child(root:name()) == root)
            assert(manager._native_calls == 0 and manager._progress_timer == timer)
            assert(manager._pd2_hud_interaction == downed and panel_double:child('foreign') == sibling)
            assert(alive(timer) and alive(sibling) and timer:visible() and sibling:visible())
        """)

    def test_nil_hud_and_foreign_instance(self):
        self.run_lua("""
            local foreign = {}
            manager._hud_interaction = foreign
            local calls = 0
            local factory = spike.make_factory(function(receiver, ...)
                assert(receiver == manager and select('#', ...) == 1 and (...) == nil)
                calls = calls + 1
            end, true)
            factory(manager, nil)
            assert(calls == 1 and manager._hud_interaction == foreign and manager._script_calls == 0)
            assert(panel_double:child('kyohud_interaction_spike') == nil)
            manager._hud_interaction = nil
            spike.make_factory(manager._create_interaction, true)(manager, nil)
            assert(manager._script_calls == 1 and manager._native_calls == 0)
            assert(panel_double:child('kyohud_interaction_spike'):parent() == panel_double)
        """)

    def test_residual_native_leaf_prevents_exclusive_selection(self):
        self.run_lua("""
            local leaf = panel_double:text({ name = 'interact_text', text = 'EXISTING' })
            local calls = 0
            local factory = spike.make_factory(function(receiver, arg)
                assert(receiver == manager and arg == hud and receiver._hud_interaction == nil)
                calls = calls + 1
            end, true)
            factory(manager, hud)
            assert(calls == 1, 'an existing native leaf must keep the original path')
            assert(panel_double:child('kyohud_interaction_spike') == nil)
            assert(panel_double:child('interact_text') == leaf and leaf:visible() and leaf:text() == 'EXISTING')
        """)

    def test_child_failure_rolls_back_owned_root_before_fallback(self):
        self.run_lua("""
            local staged, failures = nil, 0
            local panel_ctor = panel_double.panel
            panel_double.panel = function(parent, cfg)
                local child = panel_ctor(parent, cfg)
                if cfg.name == 'kyohud_interaction_spike' then
                    staged = child
                    child.rect = function() failures = failures + 1; error('injected rect failure') end
                end
                return child
            end
            local original = manager._create_interaction
            local factory = spike.make_factory(function(receiver, ...)
                assert(failures == 1 and staged and not alive(staged), 'rollback must precede fallback')
                assert(receiver._hud_interaction == nil and panel_double:child(staged:name()) == nil)
                return original(receiver, ...)
            end, true)
            factory(manager, hud)
            assert(manager._native_calls == 1 and panel_double:child('interact_text'))
            assert(alive(sibling) and panel_double:child('foreign') == sibling)
        """)

    def test_prompt_progress_completion_and_resize_reuse_primitives(self):
        self.run_lua("""
            local root = mount()
            local adapter = manager._hud_interaction
            local prompt, track = root:child('prompt'), root:child('track')
            local fill, flash = root:child('fill'), root:child('flash')
            assert(alive(prompt) and alive(track) and alive(fill) and alive(flash))
            assert(not prompt:visible() and not track:visible() and not flash:visible())
            manager:show_interact({ text = '[E] Réparer' })
            assert(prompt:text() == '[E] RÉPARER' and prompt:visible())
            manager:show_interaction_bar(0, 4)
            manager:set_interaction_bar_width(1, 4)
            assert(fill:w() == track:w() / 4 and fill:visible())
            manager:remove_interact()
            assert(not prompt:visible() and track:visible())
            local glyph = string.char(238, 128, 128)
            manager:show_interact({ text = glyph .. ' OUVRIR' })
            assert(prompt:text() == glyph .. ' OUVRIR')
            local old_y = root:y()
            panel_double:set_shape(0, 0, 1024, 600)
            assert(adapter:resize() and root:y() ~= old_y)
            assert(root:child('prompt') == prompt and root:child('fill') == fill)
            assert(fill:w() == track:w() / 4 and prompt:visible())
            manager:hide_interaction_bar(false)
            assert(not track:visible() and not fill:visible() and not flash:visible())
            manager:show_interaction_bar(0, 4)
            manager:set_interaction_bar_width(5, 4)
            assert(fill:w() == track:w())
            manager:hide_interaction_bar(true)
            assert(flash:visible() and not track:visible())
            assert(adapter:advance_completion(0.3) and flash:alpha() > 0 and flash:alpha() < 1)
            assert(not adapter:advance_completion(0.3) and not flash:visible())
            manager:show_interaction_bar(0, 4)
            adapter:reset()
            assert(not prompt:visible() and not track:visible() and not flash:visible())
        """)
