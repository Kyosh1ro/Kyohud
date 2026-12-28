-- Local timed holds only. HUDInteraction owns the prompt, binding and cancel hints.
-- The bar never decides success, including for pager responses.
local CONTEXT = "lib/managers/hudmanagerpd2"
if RequiredScript ~= CONTEXT or _G.IS_VR then return end
local H = kyohud and kyohud.hud
if not H or not H.runtime or H.interaction or not HUDManager or not HUDInteraction
    or not Hooks or type(Hooks.GetFunction) ~= "function" or type(Hooks.OverrideFunction) ~= "function"
    or not debug or type(debug.getinfo) ~= "function" then return end

-- Both manager channels call the same three HUDInteraction writers.
local steps = {"show", "width", "hide"}
local ACTION = {
    show="show_interaction_bar", width="set_interaction_bar_width", hide="hide_interaction_bar",
    field="_hud_interaction", prompt="interact_text", invalid="interact_invalid_text"
}
local TIMER = {
    show="show_progress_timer_bar", width="set_progress_timer_bar_width", hide="hide_progress_timer_bar",
    valid="set_progress_timer_bar_valid",
    field="_progress_timer", prompt="progress_timer_text", invalid="progress_timer_invalid_text"
}
local MASK, EXIT, DEPLOY = "_start_standard_expire_t", "_exit_vehicle_expire_t", "_use_item_expire_t"
local stock, writers, routes = {}, {}, {}
local function original(class, method, source)
    local fn = Hooks:GetFunction(class, method)
    if type(fn) ~= "function" then return end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if ok and info and type(info.source) == "string"
        and info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "") == source then return fn end
end
for _, step in ipairs(steps) do
    local method = ACTION[step]
    stock[method] = original(HUDManager, method, CONTEXT)
    writers[method] = original(HUDInteraction, method, "lib/managers/hud/hudinteraction")
    if not stock[method] or not writers[method] then return end
end

local M = {}
H.interaction = M
local NAME = "kyohud_interaction_bar"
local MAX_WIDTH, HEIGHT, FONT_SIZE = 360, 22, 20
local TRACK_X, TRACK_H = 22, 4
local TRACK_Y = (HEIGHT - TRACK_H) / 2
local FILL_R, FILL_G, FILL_B = .35, .70, .95 -- KyoHUD crew blue
-- Equal gaps around the time column. Inset its top by one HUD unit to
-- lower the font's optical center by half a unit without clipping it.
local TIME_PAD, TIME_TOP = 4, 1
local TIME_H = HEIGHT - TIME_TOP
local function enabled()
    local s = kyohud.settings
    return s and s.enable_hud_foundation == true and s.enable_interaction_bar == true and not _G.IS_VR
end
local function finite(n) return type(n) == "number" and n == n and math.abs(n) < math.huge end
local function attached(parent, name, child)
    return alive(child) and parent:child(name) == child and child:parent() == parent
end
local function visible(p) return p:visible() and p:alpha() > 0 end
-- Diesel returns the entire local rectangle in one call. Keep scalar reads
-- for surfaces without the compound getter; never reuse an earlier width's proof.
local function size(p)
    local read = p.size
    if type(read) == "function" then return read(p) end
    return p:w(), p:h()
end
local function shape(p, x, y, w, h, reopen)
    local read = p.shape
    local ax, ay, aw, ah
    if type(read) == "function" then ax, ay, aw, ah = read(p)
    else ax, ay, aw, ah = p:x(), p:y(), p:w(), p:h() end
    if math.abs(ax-x) < .01 and math.abs(ay-y) < .01
        and math.abs(aw-w) < .01 and math.abs(ah-h) < .01 then return true end
    if not reopen then return false end
    -- An unchanged layout can still drift while hidden. Repair just that
    -- primitive on SHOW and check the actual result, never retry on WIDTH.
    p:set_shape(x, y, w, h)
    return shape(p, x, y, w, h)
end

local function stock_surface(manager, channel)
    local native = manager[channel.field]
    if not native or manager._hud_interaction == manager._progress_timer or native == manager._pd2_hud_interaction
        or native._child_name_text ~= channel.prompt or native._child_ivalid_name_text ~= channel.invalid
        or not alive(native._hud_panel) then return end
    for _, step in ipairs(steps) do
        local method, writer = channel[step], ACTION[step]
        if manager[method] ~= HUDManager[method] or Hooks:GetFunction(HUDManager, method) ~= routes[method]
            or native[writer] ~= HUDInteraction[writer] or Hooks:GetFunction(HUDInteraction, writer) ~= writers[writer] then return end
    end
    return native
end

-- The three local timer actions publish a deadline before SHOW. Its identity
-- guards the handoff; only the game's width relay advances the bar.
local function timer_source(manager, movement, state, total)
    if state._interact_params or state._interact_expire_t then return end
    local mode = movement:current_state_name()
    if state[MASK] then
        if mode == "mask_off" and finite(state[MASK]) and not state[EXIT] and not state[DEPLOY]
            and total == tweak_data.player.put_on_mask_time then return MASK end
    elseif state[EXIT] then
        if mode == "driving" and finite(state[EXIT]) and not state[DEPLOY]
            and PlayerDriving and total == PlayerDriving.EXIT_VEHICLE_TIMER then return EXIT end
    elseif finite(state[DEPLOY]) and (mode == "standard" or mode == "carry")
        and routes[TIMER.valid] and manager[TIMER.valid] == HUDManager[TIMER.valid]
        and Hooks:GetFunction(HUDManager, TIMER.valid) == routes[TIMER.valid]
        and manager._progress_timer.set_bar_valid == writers.set_bar_valid
        and total == managers.player:selected_equipment_deploy_timer() then
        return DEPLOY
    end
end

-- Standard, mask-off and civilian all publish the local object and final
-- duration before SHOW. Never infer the action from the localized prompt.
local function local_action(manager, channel, total)
    if manager ~= managers.hud then return end
    local unit = managers.player:player_unit()
    local movement = alive(unit) and unit:movement()
    local state = movement and movement:current_state()
    if not state or state._unit ~= unit then return end
    local params, deadline = state._interact_params
    if channel == TIMER then
        deadline = timer_source(manager, movement, state, total)
        if not deadline then return end
    else
        local id = params and params.tweak_data
        if type(id) ~= "string" or id == "" then return end
        if state._interaction ~= managers.interaction or not state._interact_expire_t or params.timer ~= total
            or not alive(params.object) or params.object ~= managers.interaction:active_unit()
            or params.object:interaction().tweak_data ~= id then return end
    end
    local native = stock_surface(manager, channel)
    if native and not native._interact_circle then return state, params, deadline end
end

local function same_action(v)
    if v.manager ~= managers.hud or v.manager ~= H.runtime._manager or v.manager[v.channel.field] ~= v.native then return false end
    if v.deadline then return v.state[v.deadline] == v.action_id end
    return v.state._interact_params == v.params and v.params.tweak_data == v.action_id
        and v.params.object == v.object and v.state._interact_expire_t ~= nil
end

local function build(view)
    local parent = view.parent
    if parent:child(NAME) then return false end
    local root = parent:panel({name=NAME, layer=2, visible=false})
    view.root = root
    if not attached(parent, NAME, root) then return false end
    view.bg = root:rect({name="bg", color=Color(.86, .03, .04, .055)})
    view.track = root:rect({name="track", layer=1, color=Color(1, .23, .25, .28)})
    view.fill = root:rect({name="fill", layer=2, color=Color(1, FILL_R, FILL_G, FILL_B)})
    view.seconds = root:text({name="seconds", text="", layer=2, font=tweak_data.hud_present.text_font,
        font_size=FONT_SIZE, align="center", vertical="center", color=Color(1, 1, 1, 1)})
    return true
end

-- SHOW is the only resource lookup. The equipment resolver already checks
-- the DB and caches atlas cells; never cache action IDs, units or prompts.
local function atlas(id)
    local icons = tweak_data.hud_icons
    if id and id ~= "develop" and icons[id] then
        local art = H.equipment:_icon(id)
        if art and art.rect[1] >= 0 and art.rect[2] >= 0 then return art end
    end
end

-- Some stock records clone an unrelated action (ammo bag, cash, revive).
-- Override only the artwork, never the object's eligibility or duration.
local devices = {sentry_gun_refill="sentry_gun", sentry_gun_revive="sentry_gun",
    spy_camera_access="spy_camera", spy_camera_pickup="spy_camera", sc_tape_loop="spy_camera",
    sand_open_first_aid_kit="first_aid_kit", ranc_turret_part_carry="sentry_gun"}
local replacements = {hostage_convert="minions_converted", hold_fire_missile="wp_target",
    pku_safe="pd2_loot", safe_carry_drop="pd2_loot", glc_hold_take_handcuffs="pd2_loot",
    pent_gnome_carry="pd2_loot", trai_printing_plates_carry="equipment_plates"}

-- Many records have no icon at all. Match whole tokens of the internal
-- action key, never translated text or the player's button label.
local families = {
    computer="pd2_computer", hack="pd2_computer", hacking="pd2_computer", firewall="pd2_computer",
    laptop="equipment_laptop", server="equipment_stash_server", camera="equipment_spy_camera",
    pc="pd2_computer", console="pd2_computer", database="pd2_computer", password="interaction_keyboard",
    lance="equipment_drill", winch="equipment_winch_hook", glass="equipment_glasscutter",
    breaching="pd2_c4", breacher="pd2_c4", cutting="pd2_wirecutter", cable="interaction_powercord",
    powerbox="interaction_powerbox", circuitbreaker="interaction_powerbox", rewire="interaction_powerbox",
    repair="pd2_fix", repairing="pd2_fix", fix="pd2_fix", screw="pd2_fix", assemble="pd2_fix",
    helping="interaction_help", untie="interaction_free", handcuffs="interaction_free", releasing="interaction_free",
    defibrillator="equipment_defibrillator", calling="pd2_phone", gate="pd2_door", lock="equipment_generic_key",
    cash="interaction_money_wrap", evidence="equipment_evidence", briefcase="equipment_briefcase",
    timer="equipment_timer", ammo="equipment_ammo_bag", sprinklers="pd2_water_tap",
    drill="equipment_drill", saw="equipment_saw", cutter="equipment_cutter", torch="equipment_blow_torch",
    fence="pd2_wirecutter", wires="pd2_wirecutter", c4="pd2_c4", bomb="pd2_c4", thermite="equipment_thermite",
    door="pd2_door", vault="pd2_door", hatch="pd2_door", unlocking="equipment_generic_key",
    phone="pd2_phone", call="pd2_phone", drive="pd2_car", truck="pd2_car", car="pd2_car",
    corpse="equipment_body_bag", mask="pd2_mask_1", sentry="equipment_sentry", turret="equipment_sentry",
    generator="pd2_power", hose="pd2_water_tap", ladder="pd2_ladder", fire="pd2_fire",
    switch="wp_powerbutton", lever="wp_powerbutton", button="wp_powerbutton", light="wp_powerbutton",
    valve="pd2_water_tap", tap="pd2_water_tap", pipe="pd2_water_tap", gas="equipment_gas_canister",
    zipline="wp_winch", crane="wp_winch", hook="equipment_winch_hook", winchhook="equipment_winch_hook",
    strap="equipment_cargo_strap", rope="equipment_cargo_strap", planks="equipment_planks", plank="equipment_planks",
    shutter="pd2_door", window="pd2_door", vent="pd2_door", manhole="pd2_door", safe="equipment_generic_key",
    code="interaction_keyboard", downloading="pd2_computer", printer="pd2_computer", scanning="pd2_generic_look",
    alarm="wp_detected", lasers="wp_detected", laser="wp_target", bug="equipment_audio_device",
    recorder="equipment_audio_device", audio="equipment_audio_device", gps="equipment_receiver", locke="pd2_talk",
    signaling="pd2_talk", rfid="equipment_rfid_tag_01", flare="pd2_fire", igniting="pd2_fire",
    diesel="equipment_gasoline", refuel="equipment_gasoline", engine="pd2_power", motor="pd2_power",
    crowbar="equipment_crowbar", nitrogen="equipment_liquid_nitrogen_canister", soda="equipment_soda",
    file="equipment_files", documents="equipment_documents", manifest="equipment_manifest", note="equipment_notepad",
    harddrive="equipment_harddrive", wire="interaction_powercord", clock="equipment_timer", blueprints="equipment_blueprint",
    diamond="interaction_diamond", gold="interaction_gold", atm="interaction_money_wrap", slots="interaction_money_wrap",
    armor="equipment_armor_kit", present="interaction_christmas_present", body="equipment_body_bag",
    bagging="pd2_loot", picking="pd2_loot", painting="pd2_loot", piggybank="interaction_money_wrap",
    meth="pd2_methlab", gasoline="equipment_gasoline", barcode="equipment_barcode", money="interaction_money_wrap",
    fertilizer="equipment_fertilizer", scythe="equipment_scythe", globe="equipment_globe", tape="equipment_tape",
    search="pd2_generic_look", searching="pd2_generic_look", clues="pd2_generic_look", inspect="pd2_generic_look",
    loot="pd2_loot", bag="pd2_loot", taking="pd2_loot", take="pd2_loot", grabbing="pd2_loot",
    grab="pd2_loot", pku="pd2_loot", pickup="pd2_loot"
}
local function family(key)
    if type(key) ~= "string" then return end
    local pos, fallback = 1
    while true do
        local _, last, word = key:find("(%w+)", pos)
        if not last then return fallback end
        local icon = families[word]
        if word == "cable" and fallback == "pd2_wirecutter" then return fallback end
        -- Wait for the object in e.g. cutting_glass, alarm_clock, releasing_hatch.
        if icon and icon ~= "pd2_loot" and word ~= "cutting" and word ~= "alarm" and word ~= "releasing" then return icon end
        fallback, pos = icon or fallback, last + 1
    end
end

local function action_art(v)
    if v.deadline == MASK then return atlas("pd2_mask_1") end
    if v.deadline == EXIT then return atlas("pd2_car") end
    local gear, id = tweak_data.equipments, v.action_id
    if v.deadline == DEPLOY then
        local player = managers.player
        local selected = player.selected_equipment_id and player:selected_equipment_id()
        local item = gear and gear[selected]
        return item and atlas(item.icon)
    end
    if id == "corpse_alarm_pager" then
        if v.pager then return v.pager end
        local art = kyohud.GetPagerIconDescriptor and kyohud:GetPagerIconDescriptor()
        if art and art.rect then v.pager = art; return art end
        return atlas("pd2_phone")
    end
    local data = tweak_data.interaction and tweak_data.interaction[id]
    if type(data) ~= "table" then return end
    local item = gear and gear[devices[id] or id]
    local specials = gear and gear.specials
    local pickup = specials and specials[data.special_equipment_block]
    local tool = specials and specials[data.special_equipment]
    local icon = replacements[id] or data.icon
    local art = item and atlas(item.icon) or pickup and atlas(pickup.icon)
        or icon ~= "equipment_ticket" and atlas(icon) or tool and atlas(tool.icon)
    if art then return art end
    -- Check the specific object before accepting a generic pickup verb.
    local kind = family(data.action_text_id or data.text_id)
    if not kind or kind == "pd2_loot" then kind = family(id) or kind end
    return atlas(kind)
end

-- A single optional bitmap fits in the existing left inset. Rebind it while
-- the bar is hidden, including switches between crops on the same texture.
function M._bind_icon(v)
    if not DB or not H.equipment or not H.crew_card or not tweak_data.hud_icons then return end
    local art = action_art(v) or atlas("pd2_generic_interact")
    if not art then return end
    local root, p, crop = v.root, v.icon, art.rect
    if not alive(p) then
        if root:child("icon") then return end
        p = root:bitmap({name="icon", texture=art.texture, texture_rect=crop, layer=2,
            x=2, y=2, w=18, h=18, color=Color(1,1,1,1), visible=false})
        if not attached(root, "icon", p) then return end
        v.icon = p
    elseif not attached(root, "icon", p) then return
    elseif v.art ~= art and p:set_image(art.texture, crop[1], crop[2], crop[3], crop[4]) == false then
        return
    end
    if not H.crew_card.condition_art_matches(p, art) or not shape(p,2,2,18,18,true) then return end
    if not p:visible() then p:set_visible(true) end
    v.art = art
    return visible(p)
end

local function lane_changed()
    if kyohud.RequestFeedLayout then kyohud.RequestFeedLayout() end
    -- SHOW may follow an already painted detection in the same frame.
    -- Relayout that episode without advancing its clock or replaying audio.
    if H.suspicion and H.suspicion.active then H.suspicion:step() end
end

function M._paint(v, current, total, opening)
    local rt, parent, native = H.runtime, v.parent, v.native
    local panel = native._hud_panel
    if not rt._mounted or rt._root_panel ~= parent or rt._parent_panel ~= panel or not alive(panel)
        or not attached(panel, "kyohud_root_panel", parent) or not visible(parent)
        or native._interact_circle or v.manager[v.channel.field] ~= native then return false end
    local prompt = panel:child(v.invalid and v.channel.invalid or v.channel.prompt)
    if not alive(prompt) then return false end
    local pw, ph = size(prompt)
    if not (pw > 0 and ph > 0) then return false end
    -- Timer actions publish the prompt immediately AFTER opening progress.
    -- Its existing text box gives the anchor; require the text from the first width.
    if not (opening and v.channel == TIMER) and (not visible(prompt) or prompt:text() == "") then return false end
    local w, h = size(parent)
    local width = math.min(math.floor(w * .6), MAX_WIDTH)
    local center = prompt:center_y()
    local x, y = math.floor((w-width)/2), math.ceil(center+prompt:font_size()/2+5)
    if width < 220 or y <= h/2 or y+HEIGHT > h then return false end
    if not v.root and not build(v) then return false end
    local root, seconds = v.root, v.seconds
    if not attached(parent, NAME, root) or not attached(root, "bg", v.bg)
        or not attached(root, "track", v.track) or not attached(root, "fill", v.fill)
        or not attached(root, "seconds", seconds) then return false end
    -- Reserve the whole field for this hold, including three-digit timers.
    local time_w = total > 99.9 and 76 or 64
    local time_x = width - TIME_PAD - time_w
    local track = time_x - TIME_PAD - TRACK_X
    local moved = x ~= v.x or y ~= v.y or width ~= v.width
        or w ~= v.host_w or h ~= v.host_h or center-ph/2 ~= v.prompt_top
    local refit = moved or time_w ~= v.time_w
    if refit then
        root:set_shape(x, y, width, HEIGHT)
        v.bg:set_shape(0, 0, width, HEIGHT)
        v.track:set_shape(TRACK_X, TRACK_Y, track, TRACK_H)
        seconds:set_shape(time_x, TIME_TOP, time_w, TIME_H)
        v.x, v.y, v.width, v.time_w = x, y, width, time_w
        v.host_w, v.host_h, v.prompt_top, v.bottom = w, h, center-ph/2, y+HEIGHT
    end
    local fill = track * math.min(1, math.max(0, current / total))
    if fill ~= v.filled then
        v.fill:set_shape(TRACK_X, TRACK_Y, fill, TRACK_H)
        v.filled = fill
    end
    -- Keep the last positive tenth visible until the game actually reaches zero.
    local remaining = math.max(0, total-current)
    local ticks = remaining > 0 and math.max(1, math.ceil(remaining*10-1e-8)) or 0
    if ticks ~= v.ticks then
        v.text = string.format("%d%s%d s", math.floor(ticks/10), v.decimal, ticks%10)
        seconds:set_text(v.text)
        local _, _, tw, th = seconds:text_rect()
        if tw <= 0 or tw > time_w or th <= 0 or th > TIME_H then return false end
        v.ticks = ticks
    end
    if opening then
        local ok, bound = pcall(M._bind_icon, v)
        if not ok or not bound then
            v.art = nil
            if attached(root, "icon", v.icon) then
                v.icon:set_visible(false)
                if v.icon:visible() then return false end
            end
        end
        root:set_visible(true)
    end
    if moved and not opening then lane_changed() end
    local c = v.fill:color()
    local reopen = opening and not refit
    return visible(root) and shape(root,x,y,width,HEIGHT,reopen) and visible(v.bg) and shape(v.bg,0,0,width,HEIGHT,reopen)
        and visible(v.track) and shape(v.track,TRACK_X,TRACK_Y,track,TRACK_H,reopen)
        and visible(v.fill) and shape(v.fill,TRACK_X,TRACK_Y,fill,TRACK_H)
        and math.abs(c.r-FILL_R) < .005 and math.abs(c.g-FILL_G) < .005 and math.abs(c.b-FILL_B) < .005
        and visible(seconds) and seconds:text() == v.text and seconds:font_size() == FONT_SIZE
        and seconds:align() == "center" and seconds:vertical() == "center" and shape(seconds,time_x,TIME_TOP,time_w,TIME_H,reopen)
end

local function close(v, discard)
    if not alive(v.parent) or not attached(v.parent, NAME, v.root) then return end
    local ok = pcall(v.root.set_visible, v.root, false)
    if discard or not ok or v.root:visible() then
        v.parent:remove(v.root)
        M.view = nil
    end
end
function M._retire(v, discard)
    local active = M.active
    M.active = nil
    pcall(close, v, discard)
    if active and not M.remaining and kyohud.RequestFeedLayout then kyohud.RequestFeedLayout() end
    v.manager, v.native, v.channel = nil, nil, nil
    v.state, v.params, v.object, v.action_id = nil, nil, nil, nil
    v.deadline, v.invalid, v.validity = nil, nil, nil
end

-- Unlike width, vanilla validity assumes a circle and both labels exist.
-- A late update after cancellation or HUD teardown must not dereference them.
local function native_validity(manager, valid, text_id, macros)
    local native = manager._progress_timer
    if not native then return end
    if native.set_bar_valid == writers.set_bar_valid then
        local panel = native._hud_panel
        if not native._interact_circle or not alive(panel) or not alive(panel:child(native._child_name_text))
            or not alive(panel:child(native._child_ivalid_name_text)) then return end
    end
    return stock[TIMER.valid](manager, valid, text_id, macros)
end

-- A width alone is ignored by HUDInteraction without a circle. Relinquish
-- ownership first, then restore the visual state only, never the action.
local function handoff(v)
    local manager, current, total, channel = v.manager, v.current, v.total, v.channel
    local invalid = v.invalid
    local live = same_action(v)
    M._retire(v, true)
    if not live then return end
    local ok, native = pcall(stock_surface, manager, channel)
    if not ok or not native then return end
    if not native._interact_circle then stock[channel.show](manager, current, total) end
    -- The localized warning already exists. Restore its circle texture without
    -- reformatting the message or asking the game to validate placement again.
    if invalid then native_validity(manager, false) end
    stock[channel.width](manager, current, total)
end

-- HUDInteraction:_animate_interaction_complete runs for .6 s. The hide
-- comes after PlayerStandard clears the action but *before* object acceptance.
-- Echo just the completed blue track, never a success marker or an extra RPC.
local END_LINE, FADE = "kyohud_hold_end", .6
local function end_alpha(a)
    local line, parent = M.line, M.line_parent
    if not alive(parent) or not attached(parent, END_LINE, line) then return false end
    if a <= 0 then
        line:set_visible(false)
        if line:visible() then parent:remove(line); M.line = nil end
        return true
    end
    if H.runtime._root_panel ~= parent or not visible(parent) or not enabled() then return false end
    line:set_alpha(a)
    if not line:visible() then line:set_visible(true) end
    return line:visible() and math.abs(line:alpha()-a) < .005
end
local function stop_end()
    if M.remaining and kyohud.RequestFeedLayout then kyohud.RequestFeedLayout() end
    M.remaining = nil
    pcall(end_alpha, 0)
end
local function finish(v)
    local parent = v.parent
    if not enabled() or H.runtime._manager ~= v.manager or v.manager[v.channel.field] ~= v.native
        or v.state._unit ~= managers.player:player_unit() or not alive(v.state._unit)
        or not alive(parent) or parent ~= H.runtime._root_panel or not attached(parent, NAME, v.root)
        or not visible(v.root) or not attached(v.root, "track", v.track) then return end
    local line = M.line
    if parent ~= M.line_parent or not alive(line) then
        if parent:child(END_LINE) then return end
        line = parent:rect({name=END_LINE, layer=2, color=Color(1, FILL_R, FILL_G, FILL_B), visible=false})
        M.line, M.line_parent = line, parent
    end
    if not attached(parent, END_LINE, line) then return end
    local x, y, w = v.x + TRACK_X, v.y + TRACK_Y, v.track:w()
    if not (w > 0) then return end
    line:set_shape(x, y, w, TRACK_H)
    if shape(line, x, y, w, TRACK_H) and end_alpha(1) then M.remaining = FADE end
end
function M:animate_end(dt)
    if not finite(dt) or dt < 0 or dt >= self.remaining then stop_end(); return end
    if dt == 0 then return end
    self.remaining = self.remaining - dt
    local ok, shown = pcall(end_alpha, self.remaining/FADE)
    if not ok or not shown then stop_end() end
end

function M:refresh_settings(manager)
    if self.remaining and not enabled() then stop_end() end
    if self.active and self.active.manager == manager and not enabled() then handoff(self.active) end
end

function M:destroy()
    -- The foundation owns the tree during teardown. Never revive a circle here.
    self.active, self.view, self.remaining, self.line, self.line_parent = nil, nil, nil, nil, nil
end

-- HUDInteraction:set_bar_valid unconditionally sets the circle image before
-- switching the two native prompts. Run that writer with a private receiver:
-- consume only the image change, never attach a fake circle to the native HUD.
local image_sink = {set_image=function() end}
local function open(manager, channel, current, total, state, params, deadline)
    local parent = H.runtime._root_panel
    local v = M.view
    if not v or v.parent ~= parent or not alive(v.root) then
        v = {parent=parent}
        M.view = v
    end
    v.manager, v.native, v.channel = manager, manager[channel.field], channel
    v.state, v.params, v.object = state, params, params and params.object
    v.deadline = deadline
    v.action_id = deadline and state[deadline] or params.tweak_data
    if deadline == DEPLOY then
        v.validity = setmetatable({_interact_circle=image_sink}, {__index=v.native})
    end
    local decimal = managers.localization:text("ky_interaction_decimal") == "," and "," or "."
    if v.decimal ~= decimal then v.decimal, v.ticks = decimal, nil end
    if not M._paint(v, current, total, true) then return false end
    v.current, v.total = current, total
    M.active = v
    lane_changed()
    return true
end

-- These manager methods only relay presentation. A PostHook on SHOW
-- would be too late: stock would already have constructed the circle.
local function show(channel, manager, current, total, ...)
    if M.remaining and manager == H.runtime._manager then stop_end() end
    if M.active then
        if M.active.manager ~= manager or M.active.channel ~= channel then
            return stock[channel.show](manager, current, total, ...)
        end
        M._retire(M.active)
    end
    if enabled() and manager == H.runtime._manager and finite(current) and finite(total) and total > 0 then
        local qualified, state, params, deadline = pcall(local_action, manager, channel, total)
        if qualified and state then
            local ok, shown = pcall(open, manager, channel, current, total, state, params, deadline)
            if ok and shown then return end
            if M.view and M.view.manager == manager then M._retire(M.view, true) end
        end
    end
    return stock[channel.show](manager, current, total, ...)
end
local function validity(manager, valid, text_id, macros)
    local v = M.active
    if not v or v.manager ~= manager or v.channel ~= TIMER then
        return native_validity(manager, valid, text_id, macros)
    end
    if v.validity and same_action(v) and not v.native._interact_circle
        and v.native.set_bar_valid == writers.set_bar_valid and alive(v.native._hud_panel) then
        local ok = pcall(writers.set_bar_valid, v.validity, valid, text_id, macros)
        if ok then
            v.invalid = not valid
            return
        end
    end
    v.invalid = nil -- the incoming validity supersedes the last one
    handoff(v)
    return native_validity(manager, valid, text_id, macros)
end
local function width(channel, manager, current, total, ...)
    local v = M.active
    if not v or v.manager ~= manager or v.channel ~= channel then return stock[channel.width](manager, current, total, ...) end
    if not finite(current) or not finite(total) or total <= 0 then return handoff(v) end
    local duration = v.total
    if channel == ACTION then duration = v.params.timer end
    v.current, v.total = current, total
    if enabled() and same_action(v) and total == duration then
        local ok, shown = pcall(M._paint, v, current, total, false)
        if ok and shown then return end
    end
    return handoff(v)
end
local function hide(channel, manager, ...)
    local v = M.active
    if v and v.manager == manager and v.channel == channel then
        local native = manager[channel.field]
        if native and not native._interact_circle and (...) == true then
            local ok = pcall(finish, v)
            if not ok or not M.remaining then stop_end() end
        end
        M._retire(v)
        if not native or not native._interact_circle then return end
    end
    return stock[channel.hide](manager, ...)
end

local function install(channel)
    routes[channel.show] = function(...) return show(channel, ...) end
    routes[channel.width] = function(...) return width(channel, ...) end
    routes[channel.hide] = function(...) return hide(channel, ...) end
    for _, step in ipairs(steps) do
        local method = channel[step]
        Hooks:OverrideFunction(HUDManager, method, routes[method])
    end
end
install(ACTION)
-- A missing or replaced timer relay must not disable normal object holds.
for _, step in ipairs(steps) do
    local method = TIMER[step]
    stock[method] = original(HUDManager, method, CONTEXT)
    if not stock[method] then return end
end
install(TIMER)
-- Only equipment needs validity. Leave it native if a third party owns either writer.
stock[TIMER.valid] = original(HUDManager, TIMER.valid, CONTEXT)
writers.set_bar_valid = original(HUDInteraction, "set_bar_valid", "lib/managers/hud/hudinteraction")
if stock[TIMER.valid] and writers.set_bar_valid then
    routes[TIMER.valid] = validity
    Hooks:OverrideFunction(HUDManager, TIMER.valid, validity)
end
