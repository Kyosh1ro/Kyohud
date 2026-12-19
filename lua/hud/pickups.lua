-- Mission inventory (keys, saws, etc.), not deployables or carry bags.
-- Run the stock icon/count/flash writer against an owned view at pickup time.
-- Never move an existing native widget or replace the real teammate's fields.
if RequiredScript ~= "lib/managers/hudmanagerpd2" or _G.IS_VR then return end
kyohud = kyohud or {}
Kyosh1roHUD = kyohud
kyohud.hud = kyohud.hud or {}
local H = kyohud.hud
if H.pickups or not HUDTeammate or not Hooks or type(Hooks.GetFunction) ~= "function"
    or type(Hooks.OverrideFunction) ~= "function" or type(Hooks.PostHook) ~= "function" then return end

local ADD, REMOVE, AMOUNT = "add_special_equipment", "remove_special_equipment", "set_special_equipment_amount"
local methods = {ADD, REMOVE, AMOUNT, "layout_special_equipments", "remove_panel", "clear_special_equipment"}
local stock, installed, dispatch = {}, {}, {}
for _, method in ipairs(methods) do
    local fn = Hooks:GetFunction(HUDTeammate, method)
    if type(fn) ~= "function" or not debug or type(debug.getinfo) ~= "function" then return end
    local ok, info = pcall(debug.getinfo, fn, "S")
    local src = ok and info and info.source
    if type(src) ~= "string" then return end
    src = src:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "")
    if src ~= "lib/managers/hud/hudteammate" then return end
    stock[method] = fn
end

local M = {}
H.pickups = M
local NAME, CELL, GAP, LIMIT = "kyohud_mission_pickups", 32, 6, 64
local function noop() end -- our view lays out once after the writer has finished
-- PLAYER_PANEL can briefly belong to a bot or another peer during a slot move.
local function local_peer(slot, session)
    local peer = session and session._local_peer
    if peer and not slot._ai and (not slot._peer_id or slot._peer_id == peer._id) then return peer end
end
local function inventory_slot(r)
    local m = managers and managers.hud
    if m == r.manager and managers.player == r.pm and r.pm._equipment == r.inventory
        and managers.network and managers.network._session == r.session then
        local slot = m._teammate_panels and m._teammate_panels[HUDManager.PLAYER_PANEL]
        if slot and local_peer(slot, r.session) == r.peer then return slot end
    end
end
local function peer_inventory(slot, manager)
    local pm, session = managers.player, managers.network._session
    local id = slot._peer_id
    if not id or slot._ai ~= false or slot._main_player ~= false or slot._id == HUDManager.PLAYER_PANEL
        or manager ~= managers.hud or manager._teammate_panels[slot._id] ~= slot then return end
    local peer = session:peer(id)
    if not peer or peer == session:local_peer() then return end
    return pm:get_synced_equipment_possession(id), session, peer
end
local function same_carrier(r)
    if r.index then
        local ok, inv, session, peer = pcall(peer_inventory, r.slot, r.manager)
        return ok and inv == r.inventory and session == r.session and peer == r.peer
            and r.pm == managers.player and r.slot._panel == r.native and r.slot._id == r.index
            and r.slot._peer_id == r.peer_id
    end
    return inventory_slot(r) == r.slot and r.slot._panel == r.native
end
local function stock_slot(slot, remote)
    if slot._main_player ~= (not remote) or slot._custom_player_panel or type(slot._special_equipment) ~= "table"
        or #slot._special_equipment ~= 0 then return false end
    for _, method in ipairs(methods) do
        if slot[method] ~= dispatch[method] or Hooks:GetFunction(HUDTeammate, method) ~= installed[method] then return false end
    end
    return true
end
local function stamp(rt)
    local probe = rt and rt._residual_probe
    return probe and probe.active and not probe.done and rt:_residual_stamp()
end
local function near(a,b) return math.abs(a-b) < .51 end
local function attached(r)
    local rt = H.runtime
    local root = rt._root_panel
    if not r.parent or not alive(rt._parent_panel) or rt._parent_panel:child("kyohud_root_panel") ~= root
        or not alive(root) then return false end
    if r.index then
        if r.parent ~= H.crew._root or root:child("kyohud_crew_panel") ~= r.parent then return false end
    elseif r.parent ~= root then return false end
    return alive(r.parent) and r.parent:child(r.name) == r._panel and alive(r._panel)
end
local function native_attached(r)
    local hud = r.manager:script(PlayerBase.PLAYER_INFO_HUD_PD2)
    local team = hud and alive(hud.panel) and hud.panel:child("teammates_panel")
    return team and alive(team) and team:child(tostring(r.index or HUDManager.PLAYER_PANEL)) == r.native and alive(r.native)
end
local function drop_view(r)
    if r._panel and attached(r) then r.parent:remove(r._panel) end
end
local function replay(r)
    -- Visual relay only: no inventory, network, pickup sound or objective calls.
    if not same_carrier(r) or not native_attached(r) then return end
    for _, d in ipairs(r.items) do
        if (not r.index or r.inventory[d.id]) and not r.native:child(d.id) then r.slot:add_special_equipment(d) end
    end
end

-- _create_teammates_panel can recreate the slot while PM keeps the inventory.
-- Only rebind observed items that still belong to that same player's inventory.
local function rebind(r)
    if same_carrier(r) then return true end
    local slot = inventory_slot(r)
    local specials = r.inventory and r.inventory.specials
    if not slot or not stock_slot(slot) or type(specials) ~= "table" then return false end
    for i = #r.items, 1, -1 do
        if not specials[r.items[i].id] then table.remove(r.items, i) end
    end
    r.slot, r.native = slot, slot._panel
    return #r.items > 0
end

-- A graphical remount keeps the ordered records, never old widgets. A final
-- destroy forgets the row before player:unmount and never enters here.
local function release_row(p, r, rebuilding, cleared)
    if not r then return end
    if r.index then
        if not rebuilding then
            p._pickup_rows[r.index] = nil
            if not next(p._pickup_rows) then p._pickup_rows = nil end
        end
    else
        p._pickup_row, p._carry_stack = nil, nil
    end
    pcall(drop_view, r)
    r.parent, r._panel, r._special_equipment, r.counts = nil, nil, nil, nil
    r.top, r.lc, r.anchor, r.hidden = nil, nil, nil, nil
    if cleared then return end
    if rebuilding then
        if r.index then r.dirty = true
        elseif rebind(r) then p._pickup_row = r end
        return
    end
    M._replaying = r.slot
    pcall(replay, r)
    M._replaying = nil
end
function M:release(p, rebuilding, cleared)
    release_row(p, p._pickup_row, rebuilding, cleared)
end
function M:release_crew(c, rebuilding)
    for _, r in pairs(c._pickup_rows) do release_row(c, r, rebuilding) end
end

local function paint(r, parent, x, y, cols, h)
    local w = cols * CELL
    if not (x >= 0 and y >= 0 and x+w <= parent:w()+.5 and y+h <= parent:h()+.5) then return false end
    if not r._panel then
        if parent:child(r.name) then return false end
        r.parent, r._special_equipment, r.counts = parent, {}, {}
        r._panel = parent:panel({name=r.name, x=x, y=y, w=w, h=h, layer=3, visible=false})
    end
    if parent ~= r.parent or not attached(r) then return false end
    local row = r._panel
    row:set_shape(x, y, w, h)
    if not near(row:x(),x) or not near(row:y(),y) or not near(row:w(),w) or not near(row:h(),h) then return false end
    for i, d in ipairs(r.items) do
        local box = r._special_equipment[i]
        if not box then
            if row:child(d.id) then return false end
            -- One keeps the native count leaves hidden but ready for a later sync.
            stock[ADD](r, {id=d.id, icon=d.icon, amount=d.amount or 1})
            box = r._special_equipment[i]
            if not box or row:child(d.id) ~= box or not alive(box) then return false end
            local label, bg = box:child("amount"), box:child("amount_bg")
            if not alive(label) or not alive(bg) then return false end
            r.counts[box] = {label, bg}
        end
        if not box or row:child(d.id) ~= box or not alive(box) or box:parent() ~= row then return false end
        local bx = CELL * ((i-1)%cols)
        if not r.index then bx = w - CELL - bx end
        local by = h - CELL * (math.floor((i-1)/cols)+1)
        box:set_position(bx, by)
        local icon = box:child("bitmap")
        if not near(box:x(),bx) or not near(box:y(),by) or not near(box:w(),CELL) or not near(box:h(),CELL)
            or not box:visible() or not alive(icon) or not icon:visible() then return false end
    end
    row:set_visible(true)
    return row:visible() and row:alpha() > 0
end

local function place(p, r, lc, anchor, wy, ey)
    local parent = H.runtime._root_panel
    if not alive(parent) or not alive(p._root) or p._root:parent() ~= parent or not p._root:visible()
        or p._root:alpha() <= 0 or not parent:visible() or parent:alpha() <= 0 then return false end
    if not native_attached(r) or not r.native:visible() or not stock_slot(r.slot) then return false end
    local cols = math.floor(math.min(lc.w, r.native:w()) / CELL)
    if cols < 1 then return false end
    local h = math.ceil(#r.items / cols) * CELL
    local x = lc.x + lc.w - cols * CELL
    local y = H.carry:stack_top(p, anchor, wy, ey) - GAP * lc.e - h
    if not paint(r, parent, x, y, cols, h) then return false end
    if r.top ~= y then p._carry_stack = nil end
    r.lc, r.anchor, r.wy, r.ey, r.top, r.dirty = lc, anchor, wy, ey, y, nil
    return true
end

local function hide_row(r)
    if not attached(r) then return false end
    r._panel:set_visible(false)
    return not r._panel:visible()
end
local function layout(p, r, hidden)
    local rt, lc = H.runtime, p._layout_cache
    if not same_carrier(r) or not p._mounted or not lc or not p._gauge
        or p._manager ~= r.manager or p._parent_panel ~= rt._root_panel then return false end
    if hidden then
        if r.hidden then return true end
        local start = stamp(rt)
        local ok, off = pcall(hide_row, r)
        if start then rt:_residual_record("mission_pickup_layout", start) end
        if ok and off then r.hidden, r.dirty = true, true; return true end
        return false
    end
    if not p._render_verified then return false end
    r.hidden = nil
    local anchor, wy, ey = H.carry:stack_inputs(p, rt._root_panel)
    if not r.dirty and r.lc == lc and r.anchor == anchor and r.wy == wy and r.ey == ey then return true end
    local start = stamp(rt)
    local ok, shown = pcall(place, p, r, lc, anchor, wy, ey)
    if start then rt:_residual_record("mission_pickup_layout", start) end
    return ok and shown
end
function M:sync(p, hidden)
    if not layout(p, p._pickup_row, hidden) then self:release(p) end
end

-- Reserve space above the whole card (including condition and bag), not the
-- native mugshot. The slot used for inventory replay is NOT a card position.
function M:crew_height(c, entry, lc)
    local r = c._pickup_rows[entry.slot]
    if not r or entry.ai or entry.peer_id ~= r.peer_id then return 0 end
    -- Keep the full row within even a middle card's slanted ends.
    local cols = math.floor((lc.card_w - 48*lc.card_h/120) / CELL)
    if cols < 1 then return 0 end
    r.position, r.token = entry.position, entry.occupant_token
    r.cols, r.height = cols, math.ceil(#r.items / cols) * CELL
    r.reserve = r.height + GAP * lc.card_h / 120
    return r.reserve
end

local function place_peer(c, r)
    local cover = c._native_coverage and c._native_coverage[r.position]
    if not cover or not cover.valid or cover.ai or cover.slot ~= r.index or cover.peer_id ~= r.peer_id
        or cover.occupant_token ~= r.token or not same_carrier(r) then return false end
    local card = c._cards[r.position]
    local g = card._exp.root -- verified this presentation, relative to the crew root
    if not card._pickup_h or card._pickup_h <= 0 then return false end
    local x, y = g.x + card._exp.tile_geo.x, g.y - card._pickup_h
    if not r.dirty and r.lc == c._layout_cache and r.parent == c._root and r.x == x and r.top == y then
        -- Card verification covers its own children, not this sibling row.
        return attached(r) and r._panel:visible() and r._panel:alpha() > 0
    end
    if not native_attached(r) or not r.native:visible() or not stock_slot(r.slot, true) then return false end
    if not paint(r, c._root, x, y, r.cols, r.height) then return false end
    r.lc, r.x, r.top, r.dirty = c._layout_cache, x, y, nil
    return true
end

function M:sync_crew(c)
    local start = stamp(H.runtime)
    for _, r in pairs(c._pickup_rows) do
        local ok, shown = pcall(place_peer, c, r)
        if not ok or not shown then release_row(c, r) end
    end
    if start then H.runtime:_residual_record("crew_pickup_layout", start) end
end

local function index_of(r, id)
    for i, d in ipairs(r.items) do if d.id == id then return i end end
end
local function change_item(r, i, id, n, removing)
    local box = r._special_equipment[i]
    if not attached(r) or r._panel:child(id) ~= box or not alive(box) then return false end
    if removing then
        r.counts[box] = nil
        r._panel:remove(box)
        table.remove(r._special_equipment, i)
        return r._panel:child(id) ~= box
    end
    local label, bg = box:child("amount"), box:child("amount_bg")
    local counts = r.counts[box]
    if not counts or label ~= counts[1] or bg ~= counts[2] or not alive(label) or not alive(bg) then return false end
    label:set_text(tostring(n)); label:set_visible(n>1); bg:set_visible(n>1)
    return label:text() == tostring(n) and label:visible() == (n>1) and bg:visible() == (n>1)
end
local function set_amount(p, r, i, n)
    local d = r.items[i]
    d.amount = n
    if not r._panel or ((r.hidden or r.dirty) and not r._special_equipment[i]) then return end
    local ok, applied = pcall(change_item, r, i, d.id, n or 1, false)
    if not ok or not applied then release_row(p, r) end
end
local function add(p, slot, d, remote)
    local r = p._pickup_row
    if remote then r = p._pickup_rows and p._pickup_rows[slot._id] end
    if r and not same_carrier(r) then release_row(p, r, false, true); r = nil end
    if not stock_slot(slot, remote) or type(d) ~= "table" or type(d.id) ~= "string" or type(d.icon) ~= "string" then
        if r then release_row(p, r) end
        return false
    end
    if remote then
        local ok, inv, session, peer = pcall(peer_inventory, slot, p._manager)
        if not ok or type(inv) ~= "table" or not inv[d.id] or not slot._panel then
            if r then release_row(p, r) end
            return false
        end
        if not r then
            r = {manager=p._manager, session=session, peer=peer, pm=managers.player, inventory=inv,
                slot=slot, native=slot._panel, items={}, index=slot._id, peer_id=slot._peer_id,
                name=NAME.."_"..slot._id, _main_player=false, layout_special_equipments=noop}
            p._pickup_rows = p._pickup_rows or {}
            p._pickup_rows[slot._id] = r
        end
    end
    if r then
        local i = index_of(r, d.id)
        if i then
            -- PlayerManager may publish the pickup locally and again via synced
            -- possession. Do not replay the flash or invent a second row entry.
            if d.amount ~= nil then set_amount(p, r, i, d.amount) end
            return true
        end
        if #r.items >= LIMIT then release_row(p, r); return false end
    else
        local session = managers.network and managers.network._session
        local peer = local_peer(slot, session)
        if not peer or not slot._panel or not managers.player then return false end
        r = {manager=p._manager, session=session, peer=peer, pm=managers.player, inventory=managers.player._equipment,
            slot=slot, native=slot._panel, items={},
            name=NAME, _main_player=true, layout_special_equipments=noop}
        p._pickup_row = r
    end
    r.items[#r.items+1] = {id=d.id, icon=d.icon, amount=d.amount}
    r.dirty = true
    -- add_teammate_panel replays PM inventory before the caller sets panel_id.
    -- Wait for the next eligible crew presentation to resolve its real card.
    if remote then return true end
    if layout(p, r, r.hidden) then return true end
    -- Restore prior items only; the intercepted item has not been claimed.
    r.items[#r.items] = nil
    M:release(p)
    return false
end
local function slot_row(slot)
    local p = H.player
    local r = p and p._pickup_row
    if not slot._main_player then
        p = H.crew
        r = p and p._pickup_rows and p._pickup_rows[slot._id]
    end
    if r and r.slot == slot and r.native == slot._panel then return p, r end
end
local function update_item(slot, id, amount, removing)
    local p, r = slot_row(slot)
    local i = r and same_carrier(r) and index_of(r, id)
    if not i then return end
    local start = stamp(H.runtime)
    if removing then
        table.remove(r.items, i)
        if #r.items == 0 then release_row(p, r, false, true)
        elseif r._panel and r._special_equipment[i] then
            local ok, removed = pcall(change_item, r, i, id, nil, true)
            if not ok or not removed then release_row(p, r)
            else
                r.dirty = true
                if not r.index then M:sync(p, r.hidden) end
            end
        end
    else
        set_amount(p, r, i, amount)
    end
    if start then H.runtime:_residual_record(r.index and "crew_pickup_event" or "mission_pickup_event", start) end
end

-- A PostHook on add would leave an existing stock icon underneath. Only that
-- UI factory needs interception. Quantity/removal/clear still run on the real
-- teammate first; unqualified and third-party instances keep their writers.
Hooks:OverrideFunction(HUDTeammate, ADD, function(slot, d, ...)
    local remote, s = slot._main_player == false, kyohud.settings
    local p = H.player
    if remote then p = H.crew end
    if M._replaying ~= slot and p and p._mounted and s and s.enable_hud_foundation == true
        and managers and p._manager and p._manager == managers.hud and p._manager._teammate_panels
        and ((remote and s.enable_crew == true) or (not remote and s.enable_player == true and H.carry
            and p._manager._teammate_panels[HUDManager.PLAYER_PANEL] == slot)) then
        local start = stamp(H.runtime)
        local shown = add(p, slot, d, remote)
        if start then H.runtime:_residual_record(remote and "crew_pickup_event" or "mission_pickup_event", start) end
        if shown then return end
    end
    return stock[ADD](slot, d, ...)
end)
Hooks:PostHook(HUDTeammate, REMOVE, "KyoHUD_MissionPickupRemoved", function(slot, id) update_item(slot, id, nil, true) end)
Hooks:PostHook(HUDTeammate, AMOUNT, "KyoHUD_MissionPickupAmount", function(slot, id, n) update_item(slot, id, n, false) end)
Hooks:PostHook(HUDTeammate, "remove_panel", "KyoHUD_MissionPickupClear", function(slot)
    -- Vanilla has already cleared _peer_id and _ai. Retire this exact slot's
    -- view without replay, even when its peer left the session first.
    local p, r = slot_row(slot)
    if p then release_row(p, r, false, true) end
end)
for _, method in ipairs(methods) do
    dispatch[method], installed[method] = HUDTeammate[method], Hooks:GetFunction(HUDTeammate, method)
end
