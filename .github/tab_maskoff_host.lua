-- Test boundary: the two buttons and the engine-side effects of putting on a mask.
-- PlayerMaskOff, PlayerStandard:_get_input, the HUD relays and the timer run unchanged.
local t, s, hud = tab, scene, scene.hud
local function noop() end
local current = 'mask_off'
function managers.player:current_state() return current end
function managers.player:set_player_state(name) assert(name == 'standard'); current = name end
function PlayerStandard:say_line() end
function managers.achievment:award(id) assert(id == 'no_one_cared_who_i_was'); t.mask_awards = t.mask_awards + 1 end
t.mask_awards, t.mask_sync, t.tab_edges = 0, {}, {}
local set_stats = t.base.set_stats_screen_visible
function t.base:set_stats_screen_visible(v)
    t.tab_edges[#t.tab_edges + 1] = v
    return set_stats(self, v)
end
function s.session:send_to_peers_synched(event, action, enabled, id, duration, complete)
    assert(event == 'sync_teammate_progress' and action == 3 and id == 'mask_on_action')
    t.mask_sync[#t.mask_sync + 1] = {active = enabled, complete = complete}
end
tweak_data.player.put_on_mask_time = 1
hud._progress_timer = {show_interact = noop, remove_interact = noop, show_interaction_bar = noop,
    hide_interaction_bar = noop, set_interaction_bar_width = function(_, w) t.mask_progress = w end}
t.workspace_visible = true
function hud._workspace:visible() return t.workspace_visible end
HUDManager.HIDEABLE_HUDS = {[PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2:key()] = true,
    [PlayerBase.PLAYER_INFO_HUD_PD2:key()] = true}

local down, old = {}, {}
local ctrl = {enabled = function() return true end, get_input_axis = function() return 0 end}
function ctrl:get_input_pressed(k) return down[k] and not old[k] end
function ctrl:get_input_released(k) return old[k] and not down[k] end
function ctrl:get_input_bool(k) return down[k] end
function ctrl:get_any_input_pressed() return self:get_input_pressed('stats_screen') or self:get_input_pressed('use_item') end
function ctrl:get_any_input_released() return self:get_input_released('stats_screen') or self:get_input_released('use_item') end
function ctrl:get_any_input() return down.stats_screen or down.use_item end
mvector3 = mvector3 or {}
function mvector3.length() return 0 end
local st = setmetatable({_controller = ctrl, _state_data = {controller_enabled = true}, _unit = t.standard._unit,
    _ext_movement = {current_state_name = function() return current end}, _update_foley = noop,
    _update_interaction_timers = noop, _check_action_jump = noop, _check_action_duck = noop,
    _check_action_run = noop, _check_action_change_equipment = noop}, {__index = PlayerMaskOff})
function t.mask_buttons(stats, use, dt)
    old, down = down, {stats_screen = stats, use_item = use}
    st:_update_check_actions(s.time, dt)
    t.frame(dt)
end
