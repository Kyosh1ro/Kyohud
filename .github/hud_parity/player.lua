-- Extend the local downed host. Diesel, camera, SO and contour transport stop
-- at their boundaries; the damage, state changes, RPCs and clocks are PD2's.
s = scene
hud, d, rpc, pm = s.hud, s.damage, s.rpc, s.pm
local function noop() end
local P = getmetatable(panel_double).__index
local text = P.text
function P:text(cfg)
    local t = text(self, cfg)
    if type(cfg) == 'table' then t._vertical = cfg.vertical end
    return t
end
function P:vertical() return self._vertical end
utf8.len = string.len
function s.helper:name() return 'Helper' end
tweak_data.chat_colors = {[2]=Color(.1,.7,.5)}
local localize = managers.localization.text
function managers.localization:text(k, ...)
    if k == 'ky_hud_being_revived' then return 'Being revived' end
    if k == 'ky_hud_rescuer' then return '%s is reviving you' end
    return localize(self, k, ...)
end
PlayerBase.PLAYER_HUD = Idstring('guis/player_hud')
local crosshair = panel_double:new('standard_hud')
crosshair:set_shape(0,0,1920,1080)
crosshair._script = {panel=crosshair}
hud._component_map[PlayerBase.PLAYER_HUD:key()] = {panel=crosshair, mutex_list={}, overlay_list={}}
pm._player_states.fatal = 'ingame_fatal'
function pm:player_timer() return Application end
function pm:modify_value(id, value) assert(id == 'damage_taken'); return value end
d._mission_damage_blockers, d._dmg_interval = {}, .1
function d:_send_damage_drama(attacker, diff) self.drama_amount = diff end
function d:_call_listeners(info) self.fatal_notice = info.result.type end

local unit = pm:player_unit()
local mv, cam, base = unit:movement(), unit:camera(), unit:base()
function unit:base() return base end
function unit:camera() return cam end
function cam:camera_unit() return unit end
base.set_target_tilt, base.set_slot = noop, noop
PlayerFatal._unit, PlayerFatal._ext_movement, PlayerBleedOut._unit = unit, mv, unit
PlayerBleedOut.super = {exit=noop}
PlayerBleedOut._end_action_bleedout, PlayerBleedOut._unregister_revive_SO = noop, noop
PlayerBleedOut._revive_SO_data = {unit=unit}
PlayerFatal.super = {enter=noop, exit=noop}
for _, k in ipairs({'_interupt_action_steelsight', '_interupt_action_melee', '_interupt_action_ladder',
        '_interupt_action_throw_grenade', '_interupt_action_charging_weapon', '_start_action_dead',
        '_start_action_unequip_weapon', '_end_action_dead'}) do PlayerFatal[k] = noop end
managers.blackmarket = managers.blackmarket or {}
function managers.blackmarket:equipped_projectile() return 'frag' end
tweak_data.blackmarket = {projectiles={frag={is_a_grenade=true}}}
local group = {on_criminal_neutralized=noop}
managers.groupai = {state=function() return group end}
ContourExt = {indexed_types={'teammate_downed'}}
function table.index_of(t, v) if t[1] == v then return 1 end end
local net = managers.network:session()
s.contours = {}
function net:send_to_peers_synched(event, who, id, index)
    assert(event == 'sync_contour_add' or event == 'sync_contour_remove')
    assert(who == unit and id == -1 and index == 1)
    s.contours[#s.contours+1] = event
end
function mv:change_state(state)
    if state == 'fatal' then
        local data = PlayerBleedOut:exit({}, state)
        PlayerFatal:enter({}, data)
        assert(not Network:is_server() or PlayerFatal._revive_SO_data.unit == unit)
    elseif state == 'standard' and d.fatal_notice then
        PlayerFatal:exit({}, state)
    end
end
function to_fatal()
    assert(pm:current_state() == 'bleed_out' and d._bleed_out_health > 0)
    local hp = d._bleed_out_health
    d:damage_simple({damage=hp})
    assert(s.queued == 'ingame_fatal' and d.fatal_notice == 'death' and d.drama_amount == hp)
    s.state:at_exit()
    s.active = s.queued
    IngameFatalState:at_enter()
end
function fatal_step(dt)
    s.advance(dt)
    IngameFatalState:update(s.time, dt)
    hud:update(s.time, dt)
end

-- Read through the panel chain, not the renderer's cached value or verifier.
local function ink(p, leaf)
    if not alive(leaf) or leaf:parent() ~= p._root or p._root:child(leaf:name()) ~= leaf
        or leaf:layer() <= p._downs_bg:layer() then return nil end
    local _, _, w, h = leaf:text_rect()
    if w <= 0 or h <= 0 or w > leaf:w()+.5 or h > leaf:h()+.5 then return nil end
    local node = leaf
    while node do
        if not alive(node) or not node:visible() or not (node:alpha() > 0) then return nil end
        if node == s.player.panel then return leaf:text() end
        local parent = node:parent()
        if not alive(parent) or node:x() < -.01 or node:y() < -.01
            or node:x()+node:w() > parent:w()+.01 or node:y()+node:h() > parent:h()+.01 then return nil end
        node = parent
    end
end
function s.tile()
    local p = kyohud.hud.player
    if p then return ink(p, p._downs_text), ink(p, p._downs_label) end
    return nil, nil
end
