-- Test inputs/sinks for the optional replay of the unmodified PAYDAY 2 methods.
-- Nothing here implements HUD handoff, advances the player's timer, or declares a repair successful.
local function noop() end
local function instance(class, fields) return setmetatable(fields or {}, { __index = class }) end
function class(base)
    local c = instance(base, { super = base })
    function c:new(...) local obj = instance(self); obj:init(...); return obj end
    return c
end
HUDManager, ObjectInteractionManager, LocalizationManager = manager, {}, {}
PlayerStandard, BaseInteractionExt = {}, {}
UseInteractionExt = class(BaseInteractionExt)
Idstring = function(s) return s end
function deep_clone(t) local copy = {}; for k, v in pairs(t) do copy[k] = v end; return copy end
math.clamp = function(v, lo, hi) return math.min(hi, math.max(lo, v)) end
math.mod = math.mod or math.fmod
function callback(o, base, name) return function(...) return base[name](o, ...) end end
local colors = {}
function colors:with_red(r) return Color(self.a, r, self.g, self.b) end
function colors:with_alpha(a) return Color(a, self.r, self.g, self.b) end
Color = setmetatable({}, { __call = function(_, a, r, g, b)
    if b == nil then a, r, g, b = 1, a, r, g end
    return instance(colors, { a=a, alpha=a, r=r, red=r, g=g, green=g, b=b, blue=b })
end })
Color.white = Color(1, 1, 1)
tweak_data.hud, tweak_data.screen_colors = { prime_color = Color.white }, { text = Color.white, item_stage_3 = Color.white }
tweak_data.team_ai, tweak_data.interaction = { stop_action = { delay = 0.5 } }, {}
local Panel = getmetatable(panel_double)
function Panel:set_color(c) self._color = c end
function Panel:set_render_template(t) self._template = t end
function Panel:set_w(w) self._w = w end
function Panel:set_y(y) self._y = y end
function Panel:center_y() return self:y() + self:h()/2 end
function Panel:set_center_y(y) self:set_y(y - self:h()/2) end
function Panel:animate(fn, ...) -- Only the completion effect is scheduled in this scene.
    events.flashes = events.flashes + 1
    assert(manager._hud_interaction._interact_circle._circle:color().red == 1, 'last width relay did not reach 100%')
    assert(device._jammed and events.requests == 0, 'visual completion must precede the game decision')
    self._animation = fn
end

function setup_game()
    events = { starts = 0, requests = 0, sequences = 0, flashes = 0, unjams = 0, stock_bars = 0,
        binding_reads = 0, sounds = {}, peers = {}, animation = {} }
    local input = { get_input_name_list = function() events.binding_reads = events.binding_reads + 1; return { binding } end }
    local settings = { get_connection = function(_, id) assert(id == 'interact'); return input end }
    managers.controller = { get_default_wrapper_type = function() return 'pc' end, get_settings = function() return settings end }
    managers.menu = { is_pc_controller = function() return true end }
    binding = 'v' -- deliberately not the stock PC key
    managers.localization = instance(LocalizationManager, { _input_translations = { pc = {} }, text = function(_, id, macros)
        if id == 'hud_int_equipment_drill_jammed' then return 'Réparer ' .. assert(macros.BTN_INTERACT) end
        if id == 'hud_int_release_cancel' then return 'Relâcher ' .. assert(macros.BTN_INTERACT) end
        return id
    end })
    local sound = { play = function(_, event) table.insert(events.sounds, event) end }
    local net = { send = function(_, name, enabled) assert(name == 'sync_interaction_anim'); table.insert(events.animation, enabled) end }
    player = { sound = function() return sound end, network = function() return net end, movement = function() return nil end }
    local clock = { delta_time = function() return frame_dt end }
    managers.player = { player_unit = function() return player end, player_timer = function() return clock end,
        crew_ability_upgrade_value = function(_, id) assert(id == 'crew_interact'); return 1 end,
        has_category_upgrade = function() return false end, toolset_value = function() return 1 end,
        upgrade_value = function(_, category, id) assert(category == 'player' and id == 'drill_fix_interaction_speed_multiplier'); return 0.8 end }
    managers.mutators = { is_mutator_active = function() return false end }
    managers.modifiers = { modify_value = function(_, id, timer, unit)
        assert(id == 'PlayerStandard:OnStartInteraction' and unit == drill)
        events.starts = events.starts + 1
        return timer
    end }
    local session = { send_to_peers_synched = function(_, name, a, b, tweak, timer, done)
        if name == 'sync_teammate_progress' then
            assert(a == 1 and tweak == 'drill_jammed'); table.insert(events.peers, { b, timer, done })
        else assert(name == 'sync_interacted' and a == drill) end
    end }
    managers.network = { session = function() return session end, send_to_peers_synched = function(_, name, unit, ext, event)
        assert(name == 'sync_unit_event_id_16' and unit == drill and ext == 'timer_gui' and event == TimerGui.EVENT_IDS.unjammed)
        events.unjams = events.unjams + 1
    end }
    local damage = { has_sequence = function() return false end, run_sequence_simple = function(self, name, params)
        assert(name == 'interact' and params.unit == player)
        events.sequences = events.sequences + 1 -- asset sequence boundary; no automatic unjam in this double
        events.sequence_target = self.owner
    end }
    local base = { set_jammed = function(self, value) self.jammed = value end, jammed = true }
    drill = { interaction = function() return ext end, damage = function() return damage end, id = function() return 9 end,
        base = function() return base end, mission_door_device = function() return nil end, timer_gui = function() return device end }
    damage.owner = drill
    ext = instance(UseInteractionExt, { _unit = drill, tweak_data = 'drill_jammed', _tweak_data = tweak_data.interaction.drill_jammed,
        _active = true, set_active = function(self, value) self._active = value end, set_contour = noop })
    function ext:interact(...) events.requests = events.requests + 1; return UseInteractionExt.interact(self, ...) end
    managers.interaction = instance(ObjectInteractionManager, { _active_unit = drill })
    local camera = { set_limits = noop, remove_limits = noop }
    state = instance(PlayerStandard, { _controller = { TYPE = 'pc' }, _unit = player, _interaction = managers.interaction,
        _ext_camera = { camera_unit = function() return { base = function() return camera end } end },
        _action_interact_forbidden = function() return false end, _play_unequip_animation = noop, _play_equip_animation = noop,
        _interupt_action_reload = noop, _interupt_action_running = noop, _interupt_action_charging_weapon = noop, _interupt_action_steelsight = noop })

    -- An already running, jammed device is distinct from the player's repair timer.
    local screen = panel_double:panel({ name = 'device_screen' })
    local gui, leaves, originals = { panel = screen }, {}, {}
    function screen:children() return leaves end
    for _, name in ipairs({ 'timer', 'time_text', 'working_text', 'bg_rect', 'drill_screen_background' }) do
        local child = screen:text({ name = name, color = Color(1, 0, 0) })
        child.children, child.key = false, child.name
        gui[name], leaves[#leaves + 1], originals[child:key()] = child, child, Color.white
    end
    device = instance(TimerGui, { _unit = drill, _is_server = true, _started = true, _powered = true, _jammed = true,
        _piggy_buff_mul = 1, _timer = 180, _current_timer = 97, _time_left = 97, _timer_lenght = 150,
        _gui_script = gui, _original_colors = originals, _show_seconds_text = '', _gui_working = 'prop_timer_gui_working' })

    manager:_create_progress_timer(hud)
    manager:show_progress_timer({ text = 'neighbor' })
    manager:show_progress_timer_bar(0, 4)
    manager:set_progress_timer_bar_width(1, 4)
    local timer = manager._progress_timer
    local circle, text = timer._interact_circle, panel_double:child('progress_timer_text')
    local wp = { bitmap = sibling:bitmap({ name = 'waypoint', texture = 'drill' }) }
    local label = { panel = sibling:panel({ name = 'peer_label' }) }
    local action = label.panel:text({ name = 'action', text = 'OTHER' })
    manager._hud = { waypoints = { drill = wp }, name_labels = { label } }
    local pager = kyohud._pager_state
    pager.variant = 2
    function check_neighbors()
        assert(timer == manager._progress_timer and circle == timer._interact_circle and alive(circle._circle))
        assert(circle._circle:visible() and circle._circle:color().red == 0.25)
        assert(text == panel_double:child('progress_timer_text') and text:visible() and text:text() == 'NEIGHBOR')
        assert(manager._hud.waypoints.drill == wp and sibling:child('waypoint') == wp.bitmap and wp.bitmap:visible())
        assert(manager._hud.name_labels[1] == label and label.panel:child('action') == action and action:text() == 'OTHER' and action:visible())
        assert(alive(sibling) and panel_double:child('foreign') == sibling and sibling:visible() and alive(wp.bitmap) and alive(action))
        assert(pager == kyohud._pager_state and pager.variant == 2 and not next(pager.pending) and not next(pager.awarded))
    end
    check_neighbors()
    local orig = manager._create_interaction
    function manager:_create_interaction(...)
        assert(not panel_double:child('kyohud_interaction_spike'), 'overlapping renderers at construction')
        self._native_calls = self._native_calls + 1
        return orig(self, ...)
    end
    local stock_bar = HUDInteraction.show_interaction_bar
    function HUDInteraction:show_interaction_bar(...)
        if self == manager._hud_interaction then events.stock_bars = events.stock_bars + 1 end
        return stock_bar(self, ...)
    end
end

function tick(dt)
    frame_dt = dt
    return state:_update_interaction_timers(0) -- consumes player_timer():delta_time(), not a HUD clock
end

function begin_repair(owned)
    local root, factory = create(owned, scene)
    assert(ext:selected(player)) -- source builds BTN_INTERACT via LocalizationManager and publishes the prompt
    assert(state:_check_action_interact(0, { btn_interact_press = true, btn_interact_state = true }))
    local params = state._interact_params
    assert(params.timer == 8 and params.object == drill and params.tweak_data == 'drill_jammed')
    tick(4)
    return root, factory, params
end

function check_running(params, remaining)
    assert(state._interact_params == params and state._interact_expire_t == remaining and managers.interaction._active_object_locked_data)
    assert(events.starts == 1 and #events.sounds == 1 and events.sounds[1] == 'bar_drill_fix')
    assert(#events.peers == 1 and events.peers[1][1] == true and events.peers[1][2] == 8)
    assert(#events.animation == 1 and events.animation[1] == true and events.requests == 0 and events.sequences == 0)
    assert(device._jammed and device._current_timer == 97 and events.unjams == 0 and events.flashes == 0)
    check_neighbors()
end

function lose_at_half()
    local root, factory, params = begin_repair(true)
    local prompt, fill, track = root:child('prompt'), root:child('fill'), root:child('track')
    assert(prompt:visible() and prompt:text() == 'RÉPARER [V]' and root:visible() and track:visible() and fill:visible())
    assert(fill:w() == track:w() / 2 and manager._native_calls == 0 and not panel_double:child('interact_text'))
    check_running(params, 4)
    panel_double:remove(root) -- actual owned tree loss; no fallback call from the fixture
    tick(0.5)
    local native = manager._hud_interaction
    local circle = assert(native._interact_circle, 'width alone cannot create a stock circle')
    assert(manager._native_calls == 1 and not alive(prompt) and not alive(fill) and not panel_double:child('kyohud_interaction_spike'))
    local stock_text = assert(panel_double:child('interact_text'))
    assert(stock_text:visible() and stock_text:text() == 'RÉPARER [V]' and not panel_double:child('interact_invalid_text'):visible())
    assert(circle._circle:visible() and circle._circle:color().red == 4.5 / 8)
    check_running(params, 3.5)
    factory(manager, hud)
    tick(0.5)
    assert(manager._hud_interaction == native and manager._native_calls == 1 and events.stock_bars == 1 and circle == native._interact_circle)
    assert(circle._circle:color().red == 5 / 8)
    check_running(params, 3)
    return circle, stock_text
end
