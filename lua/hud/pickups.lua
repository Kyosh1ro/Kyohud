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

-- Both stock bitmaps are called "bitmap". Some views keyed by name can
-- expose only the flash. Check the original four children by index in that
-- case, once at construction, on our own box only (never the native slot).
function M:_indexed_icon(box)
    if type(box.num_children) ~= "function" or box:num_children() ~= 4 then return end
    local found
    for i = 0, 3 do
        local child = box:child(i)
        if not alive(child) or child:parent() ~= box then return end
        if child:name() == "bitmap" and child:layer() == 0 then
            if found then return end
            found = child
        end
    end
    return found
end

local function solid_icon(box)
    local found
    for _, child in pairs(box:children()) do
        if alive(child) and child:name() == "bitmap" and child:layer() == 0 then
            if found then return end
            found = child
        end
    end
    return found or M:_indexed_icon(box)
end

local function surface(o, parent, x, y, w, h, visible)
    if not alive(o) or o:parent() ~= parent then return false end
    if visible then
        if not near(o:x(), x) or not near(o:y(), y) or not near(o:w(), w) or not near(o:h(), h) then
            o:set_shape(x, y, w, h)
            if not near(o:x(), x) or not near(o:y(), y) or not near(o:w(), w) or not near(o:h(), h) then return false end
        end
        if o:alpha() ~= 1 then o:set_alpha(1) end
        if o:alpha() ~= 1 then return false end
    end
    if o:visible() ~= visible then o:set_visible(visible) end
    return o:visible() == visible
end

local function quantity(box, parts, n)
    local label, bg = parts[1], parts[2]
    if box:child("amount") ~= label or box:child("amount_bg") ~= bg or not alive(label) or not alive(bg)
        or label:parent() ~= box or bg:parent() ~= box then return false end
    local text, show = tostring(n), n > 1
    if label:text() ~= text then label:set_text(text) end
    if label:text() ~= text then return false end
    -- Keep native centered text and its backing inside the owned cell. The
    -- stock 32-wide Text shifted by 7 would extend into the next column.
    if show and (parts.n ~= n or parts.fs ~= label:font_size()) then
        local _, _, w, h = label:text_rect()
        if not (w > 0 and h > 0 and w <= CELL and h <= CELL) then return false end
        parts.w, parts.h = math.min(CELL, math.max(18, math.ceil(w)+2)), math.min(CELL, math.max(18, math.ceil(h)+2))
        parts.n, parts.fs = n, label:font_size()
    end
    local w, h = parts.w or 18, parts.h or 18
    return surface(bg, box, CELL-w, CELL-h, w, h, show) and surface(label, box, CELL-w, CELL-h, w, h, show)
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
    if not surface(row, parent, x, y, w, h, true) then return false end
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
            r.counts[box] = {label, bg, solid_icon(box)}
        end
        if not box or row:child(d.id) ~= box or not alive(box) or box:parent() ~= row then return false end
        local bx = CELL * ((i-1)%cols)
        if not r.index then bx = w - CELL - bx end
        local by = h - CELL * (math.floor((i-1)/cols)+1)
        local parts = r.counts[box]
        if not surface(box, row, bx, by, CELL, CELL, true) or not parts or not parts[3]
            or not surface(parts[3], box, 0, 0, CELL, CELL, true)
            or not quantity(box, parts, d.amount or 1) then return false end
    end
    return true
end

local function place(p, r, lc, anchor, wy, ey)
    local parent = H.runtime._root_panel
    if not alive(parent) or not alive(p._root) or p._root:parent() ~= parent or not p._root:visible()
        or p._root:alpha() <= 0 or not parent:visible() or parent:alpha() <= 0 then return false end
    if not native_attached(r) or not r.native:visible() or not stock_slot(r.slot) then return false end
    local cols = math.floor(lc.w / CELL)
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
        local ok, off = pcall(hide_row, r)
        if ok and off then r.hidden, r.dirty = true, true; return true end
        return false
    end
    if not p._render_verified then return false end
    r.hidden = nil
    local anchor, wy, ey = H.carry:stack_inputs(p, rt._root_panel)
    local now = p._last_update_time
    if not r.dirty and r.lc == lc and r.anchor == anchor and r.wy == wy and r.ey == ey
        and (not now or (r.checked and now >= r.checked and now-r.checked < .5)) then return true end
    r.checked = now
    local ok, shown = pcall(place, p, r, lc, anchor, wy, ey)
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

function M:_place_peer(c, r)
    -- add_teammate_panel replays inventory before the criminal has a card.
    -- Give only a new, identified carrier one full crew poll to bind. Never
    -- borrow another card or delay recovery of a previously painted row.
    if not r.position and not r._panel and not r.token and same_carrier(r)
        and native_attached(r) and stock_slot(r.slot, true) then
        local poll = c._last_poll_time
        if poll and not r.first_poll then r.first_poll = poll end
        return poll ~= nil and poll == r.first_poll
    end
    local cover = c._native_coverage and c._native_coverage[r.position]
    if not cover or not cover.valid or cover.ai or cover.slot ~= r.index or cover.peer_id ~= r.peer_id
        or cover.occupant_token ~= r.token or not same_carrier(r) then return false end
    local card = c._cards[r.position]
    local g = card._exp.root -- verified this presentation, relative to the crew root
    if not card._pickup_h or card._pickup_h <= 0 then return false end
    local x, y = g.x + card._exp.tile_geo.x, g.y - card._pickup_h
    if not r.dirty and r.checked == c._last_poll_time and r.lc == c._layout_cache and r.parent == c._root and r.x == x and r.top == y then
        -- Card verification covers its own children, not this sibling row.
        return attached(r) and r._panel:visible() and r._panel:alpha() > 0
    end
    if not native_attached(r) or not stock_slot(r.slot, true) then return false end
    if not r.native:visible() then
        -- add_panel leaves a waiting teammate hidden. A replay now would
        -- permanently anchor the first pickup to that slot after reveal.
        -- Only defer an unpainted record; requalify its carrier next pass.
        local wait = r.slot._wait_panel
        return not r._panel and alive(wait) and wait:visible() == true
    end
    if not paint(r, c._root, x, y, r.cols, r.height) then return false end
    r.lc, r.x, r.top, r.dirty, r.checked = c._layout_cache, x, y, nil, c._last_poll_time
    return true
end

function M:sync_crew(c)
    for _, r in pairs(c._pickup_rows) do
        local ok, shown = pcall(self._place_peer, self, c, r)
        if not ok or not shown then release_row(c, r) end
    end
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
    local parts = r.counts[box]
    return parts and quantity(box, parts, n)
end
local function set_amount(p, r, i, n)
    local d = r.items[i]
    d.amount = n
    if not r._panel or ((r.hidden or r.dirty) and not r._special_equipment[i]) then return end
    local ok, applied = pcall(change_item, r, i, d.id, n or 1, false)
    if not ok or not applied then release_row(p, r) end
end
-- An enabled game can publish before init_finalize. Keep only the same
-- bounded records as for normal pickups: never adopt native children.
-- An unsuccessful first mount or opt-out hands the visual back exactly once.
function M:finish_pending(first_frame)
    local s, p, c = kyohud.settings, H.player, H.crew
    local waiting = false
    if p and p._pickup_row and p._pickup_row.early then
        local r = p._pickup_row
        if not same_carrier(r) then release_row(p, r, false, true)
        elseif not s.enable_hud_foundation or not s.enable_player or (first_frame and not p._mounted) then
            release_row(p, r)
        elseif p._mounted then r.early = nil
        else waiting = true end
    end
    if c and c._pickup_rows then
        for _, r in pairs(c._pickup_rows) do
            if r.early then
                if not same_carrier(r) then release_row(c, r, false, true)
                elseif not s.enable_hud_foundation or not s.enable_crew or (first_frame and not c._mounted) then
                    release_row(c, r)
                elseif c._mounted then r.early = nil
                else waiting = true end
            end
        end
    end
    self._pending = waiting
end

local function vacant(slot, id)
    local native = slot._panel
    return native and alive(native) and not native:child(id)
end

-- A pickup may wrap or unwrap between updates. Reuse the current progress;
-- no invented frame time and no second announcement or gameplay relay.
local function redock(p)
    if p == H.player and not p._carry_stack and p._carry_badge and not p._carry_badge.hidden and p._carry_text then
        H.runtime:_present_local_carry(p, false)
    end
end

local function add(p, slot, d, remote, manager)
    local r = p._pickup_row
    if remote then r = p._pickup_rows and p._pickup_rows[slot._id] end
    if r and not same_carrier(r) then release_row(p, r, false, true); r = nil end
    if not stock_slot(slot, remote) or type(d) ~= "table" or type(d.id) ~= "string" or type(d.icon) ~= "string" then
        if r then release_row(p, r) end
        return false
    end
    local ok, empty = pcall(vacant, slot, d.id)
    if not ok or not empty then
        if r then release_row(p, r) end
        return false
    end
    if remote then
        local ok, inv, session, peer = pcall(peer_inventory, slot, manager)
        if not ok or type(inv) ~= "table" or not inv[d.id] or not slot._panel then
            if r then release_row(p, r) end
            return false
        end
        if not r then
            r = {manager=manager, session=session, peer=peer, pm=managers.player, inventory=inv,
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
        r = {manager=manager, session=session, peer=peer, pm=managers.player, inventory=managers.player._equipment,
            slot=slot, native=slot._panel, items={},
            name=NAME, _main_player=true, layout_special_equipments=noop}
        p._pickup_row = r
    end
    if not p._mounted then
        local checked, attached_now = pcall(native_attached, r)
        if not checked or not attached_now then release_row(p, r); return false end
        r.early, M._pending = true, true
    end
    r.items[#r.items+1] = {id=d.id, icon=d.icon, amount=d.amount}
    r.dirty = true
    -- add_teammate_panel replays PM inventory before the caller sets panel_id.
    -- Wait for the next eligible crew presentation to resolve its real card.
    if remote or not p._mounted then return true end
    if layout(p, r, r.hidden) then redock(p); return true end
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
    if removing then redock(p) end
end

-- A PostHook on add would leave an existing stock icon underneath. Only that
-- UI factory needs interception. Quantity/removal/clear still run on the real
-- teammate first; unqualified and third-party instances keep their writers.
Hooks:OverrideFunction(HUDTeammate, ADD, function(slot, d, ...)
    local remote, s = slot._main_player == false, kyohud.settings
    local p = H.player
    if remote then p = H.crew end
    local manager = managers and managers.hud
    if M._replaying ~= slot and p and s and s.enable_hud_foundation == true
        and manager and manager._teammate_panels and (not p._mounted or p._manager == manager)
        and ((remote and s.enable_crew == true) or (not remote and s.enable_player == true and H.carry
            and manager._teammate_panels[HUDManager.PLAYER_PANEL] == slot)) then
        local shown = add(p, slot, d, remote, manager)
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
    if p then release_row(p, r, false, true); redock(p) end
end)
for _, method in ipairs(methods) do
    dispatch[method], installed[method] = HUDTeammate[method], Hooks:GetFunction(HUDTeammate, method)
end
