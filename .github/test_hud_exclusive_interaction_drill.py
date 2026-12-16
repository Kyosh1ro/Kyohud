"""One offline scene: a local drill_jammed repair, never a game hook."""
import os
from pathlib import Path
import re
import unittest

from lupa.luajit21 import LuaRuntime

from test_hud_exclusive_interaction_prototype import FIXTURE, RENDERER
from test_hud_gauge import STUBS


SCENE = """
scene = { level_id = 'ukrainian_job', tweak_data = 'drill_jammed', whisper_mode = false, stock_desktop = true }
function create(eligible, qualification)
    local factory = spike.make_drill_factory(manager._create_interaction, eligible, qualification)
    factory(manager, hud)
    return panel_double:child('kyohud_interaction_spike'), factory
end
"""

# Portable stand-in for the stock writer. No state copying or recovery here:
# a width relay to a newly constructed HUDInteraction without a circle does nothing.
PORTABLE_NATIVE = """
local construct = manager._create_interaction
function manager:_create_interaction(h)
    assert(not panel_double:child('kyohud_interaction_spike'), 'two writers at native construction')
    construct(self, h)
    local stock = self._hud_interaction
    function stock:show_interact(data) self.prompt:set_text(utf8.to_upper(data.text)); self.prompt:set_visible(true) end
    function stock:remove_interact() self.prompt:set_visible(false) end
    function stock:show_interaction_bar()
        assert(not self.circle, 'circle started twice')
        self.circle = h.panel:bitmap({ name = 'stock_circle' })
    end
    function stock:set_interaction_bar_width(current, total)
        if self.circle then self.circle:set_color(Color(1, math.min(1, math.max(0, current / total)), 1, 1)) end
    end
    function stock:hide_interaction_bar()
        if self.circle then h.panel:remove(self.circle); self.circle = nil end
    end
end
"""


def boot():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUBS)
    lua.execute(FIXTURE)
    lua.globals().spike = lua.execute(RENDERER.read_text(encoding="utf-8"))
    lua.execute(SCENE)
    return lua


class DrillHandoffTests(unittest.TestCase):
    def test_unqualified_scene_starts_native_even_if_rehearsal_requested(self):
        for change in ("scene = nil", "scene = { tweak_data = 'drill_jammed' }",
                       "scene.whisper_mode = true", "scene.stock_desktop = false",
                       "scene.tweak_data = 'lance_jammed'", "scene.level_id = nil"):
            with self.subTest(change=change):
                lua = boot()
                lua.execute(change)
                lua.execute("""
                    local root = create(true, scene)
                    assert(not root and manager._native_calls == 1, 'unqualified setup must stay native')
                    manager:show_interact({ text = '[V] NATIVE' })
                    local prompt = assert(panel_double:child('interact_text'))
                    assert(prompt:visible() and prompt:text() == '[V] NATIVE')
                """)

    def test_loss_of_owned_fill_replays_prompt_and_current_publication_once(self):
        lua = boot()
        lua.execute(PORTABLE_NATIVE)
        lua.execute("""
            local root = assert(create(true, scene))
            local data = { text = '[V] Réparer', icon = 'equipment_drill' }
            manager:show_interact(data)
            manager:show_interaction_bar(0, 8)
            manager:set_interaction_bar_width(4, 8)
            assert(manager._native_calls == 0 and not panel_double:child('interact_text'))
            assert(root:child('prompt'):text() == '[V] RÉPARER' and root:child('prompt'):visible())
            assert(root:child('fill'):visible() and root:child('fill'):w() == root:child('track'):w() / 2)
            data.text = '[F] WRONG' -- the publisher can reuse its table
            root:remove(root:child('fill')) -- prompt and track are still visible
            manager:set_interaction_bar_width(4.5, 8)
            assert(manager._native_calls == 1, 'no vanilla handoff on the next width relay')
            local stock = manager._hud_interaction
            assert(not alive(root) and not panel_double:child('kyohud_interaction_spike'))
            assert(stock.prompt:visible() and stock.prompt:text() == '[V] RÉPARER')
            local circle = assert(stock.circle)
            assert(circle:visible() and circle:color().r == 4.5 / 8)
            manager:set_interaction_bar_width(6, 8)
            assert(stock.circle == circle and circle:color().r == 6 / 8 and manager._native_calls == 1)
        """)

    def test_removed_prompt_is_not_resurrected_by_a_failed_width_write(self):
        lua = boot()
        lua.execute(PORTABLE_NATIVE)
        lua.execute("""
            local root = assert(create(true, scene))
            manager:show_interact({ text = '[J] Réparer' })
            manager:show_interaction_bar(0, 7)
            manager:set_interaction_bar_width(3.5, 7)
            manager:remove_interact()
            assert(not root:child('prompt'):visible() and root:child('fill'):w() == root:child('track'):w() / 2)
            root:child('fill').set_shape = function() end -- still alive, but cannot draw the incoming value
            manager:set_interaction_bar_width(4, 7)
            local native = manager._hud_interaction
            assert(manager._native_calls == 1 and not alive(root) and not native.prompt:visible())
            assert(native.circle:color().r == 4 / 7)
        """)

    def test_collapsed_prompt_yields_even_while_ratio_is_unchanged(self):
        lua = boot()
        lua.execute(PORTABLE_NATIVE)
        lua.execute("""
            local root = assert(create(true, scene))
            manager:show_interact({ text = '[J] Réparer' })
            manager:show_interaction_bar(0, 7)
            manager:set_interaction_bar_width(3.5, 7)
            local prompt = root:child('prompt')
            assert(prompt:visible() and prompt:h() > 0 and root:child('fill'):w() == root:child('track'):w() / 2)
            prompt:set_shape(0, 0, prompt:w(), 0)
            manager:set_interaction_bar_width(3.5, 7)
            assert(manager._native_calls == 1 and not alive(root), 'an unreadable key cannot certify the repair')
            local native = manager._hud_interaction
            assert(native.prompt:text() == '[J] RÉPARER' and native.prompt:visible() and native.circle:color().r == 0.5)
        """)


# Use the developer's read-only decompile when requested. No game source is
# vendored/shipped. A missing method in a configured checkout is a failure, not a skip.
METHODS = {
    'managers/hudmanagerpd2.lua': {'HUDManager': '''_create_interaction show_interact remove_interact show_interaction_bar
        set_interaction_bar_width hide_interaction_bar _create_progress_timer show_progress_timer show_progress_timer_bar
        set_progress_timer_bar_width'''},
    'managers/localizationmanager.lua': {'LocalizationManager': 'btn_macro key_to_btn_text'},
    'managers/objectinteractionmanager.lua': {'ObjectInteractionManager': 'active_unit interact interupt_action_interact end_action_interact'},
    'units/interactions/interactionext.lua': {
        'BaseInteractionExt': '''selected can_select update_show_interact get_text_id _add_string_macros _btn_interact
            interact_start _interact_blocked _timer_value can_interact _has_required_upgrade _has_required_deployable
            _is_in_required_state _get_timer _get_modified_timer _post_event _at_interact_start check_interupt
            interact_interupt _at_interact_interupt interact _sequence_interact_params remove_interact''',
        'UseInteractionExt': 'interact_start interact _check_achievements'},
    'units/beings/player/states/playerstandard.lua': {'PlayerStandard': '''_check_action_interact _chk_tap_to_interact_enable
        _check_tap_to_interact_inputs _show_tap_to_interact_text _clear_tap_to_interact _start_action_interact
        _get_interaction_speed _update_interaction_timers _interupt_action_interact _end_action_interact'''},
}


class DrillGameSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        checkout = os.environ.get('KYOHUD_PD2_LUA')
        if not checkout:
            raise unittest.SkipTest('set KYOHUD_PD2_LUA to replay the original PAYDAY 2 methods')
        lib = Path(checkout) / 'lib'
        cls.chunks = []
        for file in ('managers/menu/circleguiobject.lua', 'managers/hud/hudinteraction.lua', 'units/props/timergui.lua'):
            cls.chunks.append((file, (lib / file).read_text(encoding='utf-8-sig')))
        for file, classes in METHODS.items():
            source = (lib / file).read_text(encoding='utf-8-sig')
            for kind, names in classes.items():
                for name in names.split():
                    symbol = f'{kind}:{name}'
                    match = re.search(rf'^function {re.escape(symbol)}\(.*?^end$', source, re.M | re.S)
                    if not match:
                        raise AssertionError(f'missing native {symbol} in {file}')
                    cls.chunks.append((symbol, match[0]))
        tweak = (lib / 'tweak_data/interactiontweakdata.lua').read_text(encoding='utf-8-sig')
        cls.chunks.append(('drill_jammed tweak', 'local self = tweak_data.interaction\n' +
                           tweak[tweak.index('\tself.drill_jammed = {}'):tweak.index('\tself.lance = {}')]))

    def setUp(self):
        self.lua = boot()
        fixture = RENDERER.with_name('drill_host_fixture.lua')
        self.lua.execute(fixture.read_text(encoding='utf-8'), name=fixture.name)
        for name, source in self.chunks:
            self.lua.execute(source, name=name)
        self.lua.globals().RequiredScript = 'lib/managers/hudmanagerpd2'
        self.lua.execute((RENDERER.parents[2] / 'lua/ky_pager.lua').read_text(encoding='utf-8-sig'))
        self.lua.execute('setup_game()')

    def test_vanilla_control_starts_once_with_same_key_and_native_radial(self):
        self.lua.execute("""
            local root, _, params = begin_repair(false)
            assert(not root and manager._native_calls == 1)
            local text = panel_double:child('interact_text')
            assert(text:visible() and text:text() == 'RÉPARER [V]')
            local radial = manager._hud_interaction._interact_circle._circle
            assert(radial:visible() and radial:color().red == 0.5)
            check_running(params, 4)
        """)

    def test_latest_game_prompt_and_remapped_key_survive_loss(self):
        self.lua.execute("""
            binding = 'j'
            state._setting_tap_to_interact_show_text = true -- native publishes a second, different prompt at start
            local root, _, params = begin_repair(true)
            local expected = utf8.to_upper('Relâcher [J]')
            assert(root:child('prompt'):text() == expected and root:child('prompt'):visible())
            local reads = events.binding_reads
            assert(reads == 2 and manager._native_calls == 0)
            panel_double:remove(root)
            tick(0.5)
            local prompt = panel_double:child('interact_text')
            assert(prompt:visible() and prompt:text() == expected and events.binding_reads == reads)
            assert(manager._hud_interaction._interact_circle._circle:color().red == 4.5 / 8)
            check_running(params, 3.5)
        """)

    def test_release_as_first_relay_after_loss_never_opens_a_stock_circle(self):
        self.lua.execute("""
            local root, _, params = begin_repair(true)
            check_running(params, 4)
            panel_double:remove(root)
            state:_check_action_interact(4, { btn_interact_release = true })
            local native = manager._hud_interaction
            assert(manager._native_calls == 1 and not native._interact_circle and events.stock_bars == 0)
            assert(panel_double:child('interact_text'):text() == 'RÉPARER [V]' and panel_double:child('interact_text'):visible())
            assert(events.flashes == 0 and events.sequences == 0 and events.requests == 0 and events.unjams == 0 and device._jammed)
            check_neighbors()
        """)

    def test_release_after_handoff_cancels_but_does_not_unjam(self):
        self.lua.execute("""
            local circle, prompt = lose_at_half()
            state:_check_action_interact(5, { btn_interact_release = true })
            assert(not alive(circle._circle) and not alive(circle._bg_circle) and not manager._hud_interaction._interact_circle)
            assert(prompt:visible() and prompt:text() == 'RÉPARER [V]' and ext._active) -- still looking at the drill
            assert(not state._interact_params and not state._interact_expire_t and not managers.interaction._active_object_locked_data)
            assert(events.starts == 1 and #events.sounds == 2 and events.sounds[2] == 'bar_drill_fix_cancel')
            assert(#events.peers == 2 and not events.peers[2][1] and not events.peers[2][3])
            assert(#events.animation == 2 and events.animation[2] == false)
            device:update(drill, 6, 1)
            assert(events.requests == 0 and events.sequences == 0 and events.unjams == 0 and events.flashes == 0)
            assert(device._jammed and drill:base().jammed and device._current_timer == 97)
            check_neighbors()
        """)

    def test_full_bar_and_finished_effect_do_not_confirm_a_refused_repair(self):
        self.lua.execute("""
            local circle = lose_at_half()
            ext._disabled = true -- can_interact refuses at the final object dispatch, not at the width relay
            assert(tick(3))
            assert(not alive(circle._circle) and events.flashes == 1 and events.requests == 1 and events.sequences == 0)
            device:update(drill, 9, 1)
            assert(device._jammed and device._current_timer == 97 and events.unjams == 0)
            assert(events.starts == 1 and #events.sounds == 2 and events.sounds[2] == 'bar_drill_fix_cancel')
            assert(#events.peers == 2 and events.peers[2][3] and #events.animation == 2)
            check_neighbors()
        """)

    def test_repair_confirmed_by_same_device_unjamming_and_counting_down(self):
        self.lua.execute("""
            local circle, prompt = lose_at_half()
            assert(tick(3))
            assert(not alive(circle._circle) and not prompt:visible() and not state._interact_expire_t)
            assert(events.flashes == 1 and events.requests == 1 and events.sequences == 1 and events.unjams == 0)
            assert(#events.sounds == 3 and events.sounds[2] == 'bar_drill_fix_cancel' and events.sounds[3] == 'bar_drill_fix_finished')
            device:update(drill, 9, 1)
            assert(device._jammed and device._current_timer == 97, 'neither sound_done nor a request confirms repair')
            -- Deliver the independent device input at the asset boundary; do not set a jam/success flag.
            -- On an already running device native TimerGui:start() resumes it, it does not call _start().
            assert(events.sequence_target == drill)
            events.sequence_target:timer_gui():start()
            assert(not device._jammed and not drill:base().jammed and events.unjams == 1)
            assert(device._started and device._timer == 180 and device._current_timer == 97)
            device:update(drill, 10, 1)
            assert(device._current_timer == 96 and device._gui_script.time_text:text() == '96')
            assert(events.starts == 1 and #events.peers == 2 and events.peers[2][3] and #events.animation == 2)
            assert(manager._native_calls == 1 and events.requests == 1 and events.flashes == 1)
            check_neighbors()
        """)
