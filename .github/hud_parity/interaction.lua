-- Test host only. PlayerStandard and HUDInteraction run from the local game checkout.
local original = HUDInteraction.show_interaction_bar
setup_game()
HUDInteraction.show_interaction_bar = original
-- Retire the drill fixture's neighbouring timer before the actual experiment.
manager:hide_progress_timer_bar(false)
manager:remove_progress_timer()
local movement = {current_state=function() return state end, current_state_name=function() return 'standard' end}
function player:movement() return movement end
function ext:set_text_dirty(value) self._text_dirty = value end
local pm = managers.player
setmetatable(pm, {__index=PlayerManager})
pm._equipment = {selections={{equipment='doctor_bag',amount={1}}},selected_index=1}
Application = {digest_value=function(_, n) return n end}
local upgrade = pm.upgrade_value
function pm:upgrade_value(category, id, default)
    if id=='deploy_time_multiplier' or id=='deploy_interact_faster' then return default end
    return upgrade(self, category, id)
end
pm:player_timer().time = function() return 1 end
state._equipped_unit = {base=function() return {weapon_tweak_data=function() return {timers={}} end} end}
local equipment = {}
function player:equipment() return equipment end
function equipment:valid_shape_placement(id, data)
    assert(id=='doctor_bag' and data==tweak_data.equipments.doctor_bag)
    return placement
end
events.uses,events.stops = 0,0
function pm:use_selected_equipment(unit)
    assert(unit==player)
    events.uses=events.uses+1 -- request only, not a confirmed placement
end
function equipment:on_deploy_interupted() events.stops=events.stops+1 end
local settings = managers.controller:get_settings('pc')
local get = settings.get_connection
function settings:get_connection(id)
    if id=='use_item' then return {get_input_name_list=function() return {'h'} end} end
    return get(self,id)
end
events.ids,events.interacted = {},0
local session = managers.network:session()
local send = session.send_to_peers_synched
function session:send_to_peers_synched(name, kind, on, id, total, done)
    if name == 'sync_teammate_progress' then
        table.insert(events.ids, id)
    elseif name == 'sync_interacted' then
        events.interacted=events.interacted+1
    end
    if name == 'sync_teammate_progress' and kind == 2 then
        table.insert(events.peers, {on,total,done})
    else
        return send(self, name, kind, on, id, total, done)
    end
end
local upper = utf8.to_upper
function utf8.to_upper(text) return (upper(text):gsub('â','Â')) end
local loc = managers.localization
local translate = loc.text
function loc:text(key, args)
    if key=='ky_interaction_decimal' then return decimal end
    if key=='debug_doctor_bag' then return 'SOINS' end
    if key=='hud_deploying_equipment' then return 'POSER ' .. args.EQUIPMENT end
    if key=='hud_deploy_valid_help' then return 'POSE IMPOSSIBLE' end
    if key=='hud_int_press_cancel' then return 'APPUYER ' .. assert(args.BTN_INTERACT) end
    return translate(self, key, args)
end
function loc:to_upper_text(key, args) return utf8.to_upper(self:text(key, args)) end
DB = {has=function(_, kind, texture) return kind=='texture' and type(texture)=='string' end}
manager:init_finalize()
manager:_create_interaction(hud)
foundation = panel_double:child('kyohud_root_panel')
if modded then assert(foundation and kyohud.hud.interaction, 'interaction not mounted') end
function bar() return foundation and foundation:child('kyohud_interaction_bar') end

-- Drive the original completion coroutine, including its removal, alongside
-- the real SuperBLT HUD update callback. Only bitmap intrinsic size is simulated.
local Panel = getmetatable(panel_double)
function Panel:center() return self:x()+self:w()/2, self:center_y() end
function Panel:set_center(x,y) self:set_position(x-self:w()/2,y-self:h()/2) end
function Panel:set_size(w,h) self._w,self._h=w,h end
function Panel:set_alpha(a)
    local c = self:color() or Color.white
    self:set_color(Color(a,c.r,c.g,c.b))
end
local bitmap = Panel.bitmap
function Panel:bitmap(cfg)
    local p=bitmap(self,cfg)
    if not cfg.w and cfg.texture=='guis/textures/pd2/hud_progress_active' then p:set_size(128,128) end
    return p
end
-- Retain constructed progress bitmaps (including stale/orphaned instances),
-- not merely the last pointer on HUDInteraction. Exclude the completion ring.
local progress = {}
local new = CircleBitmapGuiObject.new
function CircleBitmapGuiObject:new(panel, config)
    local obj = new(self,panel,config)
    if config.use_bg then table.insert(progress,obj) end
    return obj
end
local animations = {}
function Panel:animate(fn, circle)
    local co = coroutine.create(fn)
    assert(coroutine.resume(co,self,circle))
    table.insert(animations, {thread=co,bitmap=self,ring=circle._circle})
end
local elapsed=0
function advance(dt)
    elapsed=elapsed+dt
    for _,a in ipairs(animations) do
        if coroutine.status(a.thread)~='dead' then assert(coroutine.resume(a.thread,dt)) end
    end
    manager:update(elapsed, dt)
end
function option(on)
    if not modded then return end
    kyohud.settings.enable_interaction_bar = on
    kyohud.hud.runtime:refresh_settings(manager)
end
function start_drill()
    assert(ext:selected(player))
    assert(state:_check_action_interact(0,{btn_interact_press=true,btn_interact_state=true}))
end

-- Run PlayerStandard's whole action ordering for the threshold case. Only the
-- unrelated actions (movement, weapons etc.) are idle; no pose or prompt stub.
local input, now = {}, 0
function tap_setup()
    local setting = PlayerMovementState._clbk_sett_var_changed
    setting(state, 'tap_to_interact', nil, 'tap')
    setting(state, 'tap_to_interact_time', nil, 1)
    setting(state, 'tap_to_interact_show_text', nil, true)
    state._ext_movement, state._state_data = movement, {}
    function state:_get_input() return input end
    pm:player_timer().time = function() return now end
    local function idle() end
    for name in string.gmatch([[
        _determine_move_direction _update_throw_projectile_timers _update_reload_timers
        _update_melee_timers _update_charging_weapon_timers _update_equip_weapon_timers
        _update_running_timers _update_zipline_timers _update_steelsight_timers _update_foley
        _check_action_weapon_gadget _check_action_weapon_firemode _check_action_melee
        _check_action_reload _check_change_weapon _check_action_primary_attack _check_stop_shooting
        _check_action_equip _check_action_throw_projectile _check_action_jump _check_action_run
        _check_action_ladder _check_action_zipline _check_action_cash_inspect _check_action_deploy_bipod
        _check_action_deploy_underbarrel _check_action_change_equipment _check_action_duck
        _check_action_steelsight _check_action_night_vision _find_pickups _is_throwing_projectile
    ]], '%S+') do state[name] = idle end
end
function input_step(t, press, release)
    frame_dt = now == 0 and 0 or t-now
    now = t
    input = {btn_use_item_press=press, btn_use_item_release=release, btn_use_item_state=not release}
    state:_update_check_actions(t,frame_dt)
    manager:update(t,frame_dt)
end

-- Follow actual parent links to the shared script panel, never above it. A leaf
-- can have valid local properties while detached, transparent or clipped.
local function read(p)
    if not alive(p) then return {visible=false,readable=false} end
    local c = p:color()
    local out = {w=p:w(), h=p:h(), alpha=1, visible=true, readable=false,
        rgb=c and {c.r,c.g,c.b}, texture=p:texture_name(), crop=p._texture_rect}
    local x,y,w,h = 0,0,out.w,out.h
    if p._kind=='text' then
        out.text = p:text()
        x,y,w,h = p:text_rect()
        out.ink = {x,y,w,h}
    end
    local fits = w>0 and h>0
    for i=1,8 do
        if not alive(p) then break end
        out.alpha = out.alpha * p:alpha()
        out.visible = out.visible and p:visible() and out.alpha>0
        fits = fits and x>=0 and y>=0 and x+w<=p:w()+.01 and y+h<=p:h()+.01
        if p==panel_double then
            out.x,out.y = x,y
            out.readable = out.visible and fits
            return out
        end
        x,y = x+p:x(), y+p:y()
        local parent = p:parent()
        if not alive(parent) or parent:child(p:name())~=p then break end
        p = parent
    end
    out.visible = false
    return out
end

-- Non-returning observers on both arms: the input is independent of the
-- production flags. In particular false is not an absent validity publication.
local received, published = {}, {}
Hooks:PostHook(HUDManager, 'show_progress_timer', 'audit.prompt', function()
    table.insert(published, 'prompt')
end)
Hooks:PostHook(HUDManager, 'set_progress_timer_bar_valid', 'audit.valid', function(_,valid,id)
    table.insert(published, 'validity')
    received.valid,received.text_id = valid,id
end)
for _,name in ipairs({'show_progress_timer_bar','show_interaction_bar',
        'set_interaction_bar_width','set_progress_timer_bar_width'}) do
    local opening = name:sub(1,5)=='show_'
    Hooks:PostHook(HUDManager,name,'audit.'..name,function(_,current,total)
        if opening then received={} end
        table.insert(published, opening and 'open' or 'width')
        received.current,received.total = current,total
    end)
end
function observe(drill_channel)
    local b = bar()
    local source = drill_channel and manager._hud_interaction or manager._progress_timer
    local other = drill_channel and manager._progress_timer or manager._hud_interaction
    local out = {prompt=read(panel_double:child(source._child_name_text)),
        warning=read(panel_double:child(source._child_ivalid_name_text)),
        other_prompt=read(panel_double:child(other._child_name_text)).visible,
        other_warning=read(panel_double:child(other._child_ivalid_name_text)).visible,
        bar=read(b), cue=read(foundation and foundation:child('kyohud_hold_end')),
        received=received, published=published, circles=#progress, radials=0,
        effects={uses=events.uses, stops=events.stops, ids=events.ids, interacted=events.interacted,
            starts=events.starts, requests=events.requests, sequences=events.sequences,
            unjams=events.unjams, sounds=events.sounds, peers=events.peers, animation=events.animation}}
    for _,obj in ipairs(progress) do
        if read(obj._circle).visible or read(obj._bg_circle).visible then out.radials=out.radials+1 end
    end
    out.cues = out.cue.visible and 1 or 0
    for _, a in ipairs(animations) do
        local flash, ring = read(a.bitmap),read(a.ring)
        if flash.visible or ring.visible then
            out.cues = out.cues+1
            out.cue = flash
            out.ring = ring
        end
    end
    for _, key in ipairs({'fill','track','seconds','icon'}) do out[key]=read(b and b:child(key)) end
    local circle = source._interact_circle
    if circle then
        out.circle=read(circle._circle)
        out.circle.ratio=circle._circle:color().red
    end
    published = {}
    return out
end
