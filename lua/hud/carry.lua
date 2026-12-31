-- Local pickup presentation and compact crew badges. Possession comes from PM;
-- only the stock local notification can be routed to our renderer.
if RequiredScript ~= "lib/managers/hudmanagerpd2" then return end
kyohud = kyohud or {}
Kyosh1roHUD = kyohud
kyohud.hud = kyohud.hud or {}
local B = kyohud.hud.carry or {}
kyohud.hud.carry = B
local BASE_HEIGHT, PEER_SCALE = 20, 1.4
B.HEIGHT = BASE_HEIGHT * PEER_SCALE -- one larger peer badge (crew reservation)
local LOCAL_SCALE, STACK_GAP = 2, 6 -- local badge keeps its own larger size
local LOCAL_HEIGHT = BASE_HEIGHT * LOCAL_SCALE
local HOLD, SLIDE = 1, .5 -- HUDTemp:_animate_show_bag_panel, in HUD game time

-- PlayerManager replaces the record on every sync. Neither the record nor its
-- session, manager, registry or unit should be kept alive for a badge.
local owners = B._owners or setmetatable({}, {__mode = "k"})
B._owners = owners
local WEAK_VALUES = {__mode = "v"}

local function finite(n)
    return type(n) == "number" and n == n and math.abs(n) ~= math.huge
end

local function invoke(obj, method, ...)
    return obj[method](obj, ...)
end

local function read(obj, method, ...)
    if not obj then return nil end
    local ok, value = pcall(invoke, obj, method, ...)
    if ok then return value end
end

local function localized(key, fallback)
    local text = read(managers.localization, "text", key)
    if type(text) ~= "string" or text == "" or text == key or text == "ERROR: " .. key then
        return fallback
    end
    return text
end

local function caption(id, value)
    local data = tweak_data and tweak_data.carry and tweak_data.carry[id]
    local key = type(data) == "table" and data.name_id
    if type(key) ~= "string" or key == "" then return nil end
    local name = read(managers.localization, "text", key)
    if type(name) ~= "string" or name == "" or name == key or name == "ERROR: " .. key then return nil end
    -- MoneyManager also prices mission tools using bag_values.default. Only
    -- show a price when the item itself declares loot, not merely a HUD amount.
    local small = tweak_data.carry.small_loot
    if not data.bag_value and not (type(small) == "table" and finite(small[id])) then return name end
    local price = finite(value) and value >= 0 and read(managers.experience, "cash_string", value)
    if type(price) == "string" and price ~= "" then return name .. " · " .. price end
    return name
end

-- Peer badge: localized "Carrying : NAME – amount". Unknown amount is omitted;
-- a real zero is a known amount and stays visible. Mission tools keep the same
-- bag_value/small_loot rule as the local caption and therefore omit a price.
local function peer_caption(id, value)
    local data = tweak_data and tweak_data.carry and tweak_data.carry[id]
    local key = type(data) == "table" and data.name_id
    if type(key) ~= "string" or key == "" then return nil end
    local name = read(managers.localization, "text", key)
    if type(name) ~= "string" or name == "" or name == key or name == "ERROR: " .. key then return nil end
    local amount
    local small = tweak_data.carry.small_loot
    if (data.bag_value or (type(small) == "table" and finite(small[id])))
        and finite(value) and value >= 0 then
        local price = read(managers.experience, "cash_string", value)
        if type(price) == "string" and price ~= "" then amount = price end
    end
    local template = localized(amount and "ky_hud_carry_peer" or "ky_hud_carry_peer_no_amount",
        amount and "Carrying : %s – %s" or "Carrying : %s")
    if not template:find("%s", 1, true) then
        template = amount and "Carrying : %s – %s" or "Carrying : %s"
    end
    local ok, formatted = pcall(string.format, template, name, amount)
    if not ok or type(formatted) ~= "string" or formatted == "" then
        formatted = amount and ("Carrying : " .. name .. " – " .. amount) or ("Carrying : " .. name)
    end
    return formatted
end

-- HUD relays provide the amount. Seed an already-held bag once from PM when
-- mounting/rebuilding; stable snapshots need no getter, translation or format.
local function project(manager, slot, session, peer, pid, unit, action, id, amount)
    local pm = managers.player
    local registry = pm and pm._global and pm._global.synced_carry
    if manager ~= managers.hud or not session or not peer or not finite(pid)
        or type(registry) ~= "table" then return nil end
    local r = registry[pid]
    if type(r) ~= "table" or type(r.carry_id) ~= "string" or r.carry_id == "" then return nil end
    if action == "show" and id ~= r.carry_id then return nil end
    local peer_mode = slot ~= HUDManager.PLAYER_PANEL
    local b = owners[r]
    if b and (b.session ~= session or b.peer ~= peer or b.pm ~= pm or b.registry ~= registry or b.unit ~= unit) then return nil end
    if not action and b and b.id == r.carry_id and b.multiplier == r.multiplier and b.peer_mode == peer_mode then return b.text, b end
    local source
    if slot == HUDManager.PLAYER_PANEL then source = read(pm, "get_my_carry_data")
    else source = read(pm, "get_synced_carry", pid) end
    if source ~= r then return nil end
    if not b then
        b = setmetatable({session=session, peer=peer, pm=pm, registry=registry, unit=unit, record=r, pid=pid}, WEAK_VALUES)
        owners[r] = b
    end
    if action == "hide" then
        -- Local hide precedes removal of the PM record, even on a bank/drop.
        b.hidden, b.text = true, nil
        return nil
    elseif action == "show" then
        b.hidden = false
    end
    if b.hidden then return nil end
    if not action then amount = read(managers.loot, "get_real_value", r.carry_id, r.multiplier) end
    if not b.text or b.id ~= r.carry_id or b.amount ~= amount or b.peer_mode ~= peer_mode then
        b.text = peer_mode and peer_caption(r.carry_id, amount) or caption(r.carry_id, amount)
    end
    b.id, b.multiplier, b.amount, b.peer_mode = r.carry_id, r.multiplier, amount, peer_mode
    return b.text, b
end

-- Never take over an already-open native notification. Read its localized,
-- device-specific throw instruction once per pickup/HUD, not during the slide.
local function bind_surface(o, manager)
    local rt, temp = kyohud.hud.runtime, manager._hud_temp
    if not temp or not rt or type(rt._present_local_carry) ~= "function" or not B._route_show then return false end
    if o.temp ~= temp then
        o.temp, o.claimed, o.started, o.progress, o.native = temp, nil, nil, nil, true
        if temp._custom_temp_panel or temp.show_carry_bag ~= HUDTemp.show_carry_bag
            or Hooks:GetFunction(HUDTemp, "show_carry_bag") ~= B._route_show then return false end
        local hud, field, box = temp._hud_panel, temp._temp_panel, temp._bg_box
        if hud ~= rt._parent_panel or not field or read(hud, "child", "temp_panel") ~= field then return false end
        local bag, hint = read(field, "child", "bag_panel"), read(field, "child", "throw_instruction")
        if not bag or read(box, "parent") ~= bag or not read(box, "child", "bag_text")
            or read(bag, "visible") ~= false or read(hint, "visible") ~= false then return false end
        o.hint = read(hint, "text")
        o.native = type(o.hint) ~= "string" or o.hint == ""
    end
    return not o.native
end

function B:local_label(manager, unit, session, peer, pid)
    local text, o = project(manager, HUDManager.PLAYER_PANEL, session, peer, pid, unit)
    if text and bind_surface(o, manager) then
        local prev = self._local
        -- A fresh PM tuple on the passive path is not a second pickup. Carry
        -- the flight over only for this same uninterrupted carrier and loot.
        if prev and prev ~= o and prev.claimed and prev.id == o.id and prev.pm == o.pm
            and prev.registry == o.registry and prev.session == session and prev.peer == peer
            and prev.unit == unit and prev.temp == o.temp then
            o.claimed, o.started, o.progress = true, prev.started, prev.progress
            prev.claimed, prev.started, prev.progress = nil, nil, nil
        end
        self._local = o
        return text
    end
end

-- TeamAI has no PlayerManager inventory. The movement may name the bag
-- before CarryData has accepted a link, or outlive it on transfer/death.
local function linked_bag(unit, movement)
    if not movement or movement._unit ~= unit or not movement:carrying_bag() then return end
    local bag = movement._carry_unit
    if not bag or not alive(bag) then return end
    local data = bag:carry_data()
    if not data or data._unit ~= bag or data:is_linked_to_unit() ~= unit then return end
    return movement:carry_id()
end

function B:bot_label(entry, movement)
    if type(movement) ~= "table" or not movement._carry_unit then return end
    local ok, id = pcall(linked_bag, entry._unit, movement)
    if not ok or type(id) ~= "string" or id == "" then return end
    if entry._bag_id ~= id or not entry._bag_label then
        entry._bag_id, entry._bag_label = id, peer_caption(id, nil)
    end
    return entry._bag_label
end

-- The roster has already qualified the live NetworkPeer, not just its number.
-- A replay inside add_teammate_panel cannot bind a card until its caller has
-- published panel_id and the occupied panel agrees with the fresh roster.
function B:crew_label(manager, session, entry)
    local panel = manager and manager._teammate_panels and manager._teammate_panels[entry.slot]
    local data = manager and manager._hud and manager._hud.teammate_panels_data
    if not data or not data[entry.slot] or not data[entry.slot].taken or not panel
        or panel._ai or panel._peer_id ~= entry.peer_id or entry.slot == HUDManager.PLAYER_PANEL then return nil end
    local text = project(manager, entry.slot, session, entry._identity_key, entry.peer_id)
    return text
end

-- No idle primitives. A badge can fail independently of vitals, equipment,
-- progress and the vanilla announcement. Only construct under an owned parent.
local BADGE = "kyohud_carry_badge"
local HINT = "kyohud_carry_throw_hint"
local ATLAS = "guis/textures/pd2/hud_tabs"
local BAG_RECT = {32, 33, 32, 31} -- HUDTeammate:_create_carry
local function matches_shape(p, x, y, w, h)
    return math.abs(p:x()-x) < .01 and math.abs(p:y()-y) < .01
        and math.abs(p:w()-w) < .01 and math.abs(p:h()-h) < .01
end
local function shape(p, x, y, w, h, verify)
    if matches_shape(p, x, y, w, h) then return true end
    p:set_shape(x, y, w, h)
    return not verify or matches_shape(p, x, y, w, h)
end

local function owned_child(parent, name, child)
    if child and parent and alive(parent) and alive(child) and read(parent, "child", name) == child
        and read(child, "parent") == parent then return child end
end

local function hide(b)
    if not b or b.hidden then return end
    local hint = owned_child(b.parent, HINT, b.hint)
    local root = owned_child(b.parent, BADGE, b.root)
    if hint and hint:visible() then hint:set_visible(false) end
    if root and root:visible() then root:set_visible(false) end
    b.hidden = not (hint and hint:visible() or root and root:visible())
end

-- Keep the amount and a readable prefix at the minimum font. Search byte
-- offsets but only cut on UTF-8 boundaries. Never repeat fitting on a stable row.
local function elide(label, text, budget, peer)
    local head, rest = "", text
    if peer then
        local h, r = text:match("^(.- : )(.*)$")
        if h then head, rest = h, r end
    end
    local name, suffix
    if peer then name, suffix = rest:match("^(.-)( – .+)$")
    else name, suffix = rest:match("^(.-)( · .+)$") end
    name, suffix = name or rest, "..." .. (suffix or "")
    local lo, hi, best = 1, #name - 1, nil
    while lo <= hi do
        local mid = math.floor((lo + hi) / 2)
        local last = mid
        while last > 0 do
            local next_byte = name:byte(last + 1)
            if not next_byte or next_byte < 128 or next_byte >= 192 then break end
            last = last - 1
        end
        local value = head .. name:sub(1, last) .. suffix
        label:set_text(value)
        local _, _, w = label:text_rect()
        if not finite(w) then return nil end
        if w <= budget then
            if last > 0 then best = value end
            lo = mid + 1
        else hi = mid - 1 end
    end
    if best then label:set_text(best) end
    return best
end

local function position(b, u)
    return b.cx + (b.dx-b.cx)*u, b.cy + (b.dy-b.cy)*u
end

local function show(holder, parent, text, x, y, width, e, right, progress, bot)
    local b = holder._carry_badge
    if b and b.parent ~= parent then
        if right then return false end
        b, holder._carry_badge = nil, nil -- fresh compact crew card
    end
    if not b or not alive(b.root) then
        if parent:child(BADGE) or not DB:has(Idstring("texture"), Idstring(ATLAS)) then return false end
        local root = parent:panel({name=BADGE, layer=3, visible=false})
        b = {parent=parent, root=root, hint=right and b and b.hint or nil}; holder._carry_badge = b
    end
    local root = b.root
    if root:parent() ~= parent or parent:child(BADGE) ~= root then return false end
    if not alive(b.bg) then b.bg = root:rect({name="backing", layer=0, color=Color(.86, .03, .035, .043)}) end
    if not alive(b.icon) then b.icon = root:bitmap({name="bag", layer=1, texture=ATLAS, texture_rect=BAG_RECT}) end
    if not alive(b.label) then
        b.label = root:text({name="label", layer=1, font="fonts/font_medium_mf", text="", vertical="center"})
        b.text = nil
    end
    local label = b.label
    -- Peer badges are one size larger than the old compact crew row; the local
    -- badge keeps its own scale and is unaffected by PEER_SCALE.
    local u = right and e or e * PEER_SCALE
    local pad, icon, gap, h = 4*u, 17*u, 4*u, BASE_HEIGHT*u
    local budget = width - 2*pad - icon - gap
    if budget <= 0 then return false end
    if b.text ~= text or b.e ~= e or b.width ~= width or b.right ~= right
        or label:text() ~= b.fitted or math.abs(label:font_size()-b.fs) > .01 then
        if label:text() ~= text then label:set_text(text) end
        local fitted = text
        local fs = 16*u
        label:set_font_size(fs)
        local _, _, tw, th = label:text_rect()
        if finite(tw) and finite(th) and (tw > budget or th > h) then
            fs = math.max(12*u, fs * math.min(budget / math.max(tw, 1), h / math.max(th, 1)))
            label:set_font_size(fs)
            _, _, tw, th = label:text_rect()
        end
        if finite(tw) and tw > budget+.01 then
            fitted = elide(label, text, budget, not right)
            _, _, tw, th = label:text_rect()
        end
        if not fitted or label:text() ~= fitted or math.abs(label:font_size()-fs) > .01 or not finite(tw) or not finite(th)
            or tw <= 0 or th <= 0 or tw > budget+.01 or th > h+.01 then return false end
        b.text, b.fitted, b.e, b.width, b.fs, b.ink, b.right = text, fitted, e, width, fs, tw, right
    end
    local w = math.min(width, 2*pad + icon + gap + math.ceil(b.ink))
    local left = right and (x + width - w) or x
    if right then
        local lc = holder._layout_cache
        b.dx, b.dy, b.cx, b.cy = left, y, (lc.parent_w-w)/2, (lc.parent_h-h)/2
        if progress then left, y = position(b, progress) end
    end
    if not shape(root, left, y, w, h, right) or not shape(b.bg, 0, 0, w, h, right)
        or not shape(b.icon, pad, (h-icon)/2, icon, icon, right)
        or not shape(label, pad+icon+gap, 0, w-2*pad-icon-gap, h, right) then return false end
    -- AI has no native peer badge to restore. For humans leave the fault
    -- observable until the coordinator has released the exact native leaves.
    if bot then
        if b.icon:alpha() ~= 1 then b.icon:set_alpha(1) end
        if label:alpha() ~= 1 then label:set_alpha(1) end
        if root:alpha() ~= 1 then root:set_alpha(1) end
        if not b.bg:visible() then b.bg:set_visible(true) end
    end
    if not b.icon:visible() then b.icon:set_visible(true) end
    if not label:visible() then label:set_visible(true) end
    if not right then b.crew_x, b.crew_w = left, w end
    b.hidden = false
    if not root:visible() then root:set_visible(true) end
    return root:visible() and label:visible() and b.icon:visible()
        and (not right or (root:alpha()>0 and label:alpha()>0 and b.icon:alpha()>0 and b.bg:visible()))
end

function B:present(holder, parent, text, x, y, width, e, right, progress, bot)
    if not text then
        local b = holder._carry_badge
        if b and not b.hidden then pcall(hide, b) end
        return false
    end
    local ok, shown = pcall(show, holder, parent, text, x, y, width, e, right, progress, bot)
    if not ok or not shown then pcall(hide, holder._carry_badge); return false end
    return true
end

-- Exact, live certification before native peer carry leaves may be suppressed.
function B:peer_badge_certified(card)
    if type(card) ~= "table" then return false end
    local parent, b = card.root, card._carry_badge
    if not parent or not b or b.hidden or b.right ~= false or type(b.fitted) ~= "string" then return false end
    local root, label, icon, bg = b.root, b.label, b.icon, b.bg
    if not root or not label or not icon or not bg or not b.text then return false end
    local ok, valid = pcall(function()
        if not alive(parent) or not alive(root) or not alive(label) or not alive(icon) or not alive(bg) then return false end
        if root:parent() ~= parent or parent:child(BADGE) ~= root then return false end
        if not root:visible() or root:alpha() <= 0 then return false end
        if label:parent() ~= root or root:child("label") ~= label or label:w() < b.ink-.01
            or label:h() <= 0 or math.abs(label:font_size()-b.fs) > .01 then return false end
        if not label:visible() or label:alpha() <= 0 or label:text() ~= b.fitted then return false end
        if icon:parent() ~= root or root:child("bag") ~= icon or not icon:visible() or icon:alpha() <= 0 then return false end
        if bg:parent() ~= root or not bg:visible() then return false end
        return true
    end)
    return ok and valid == true
end

local function retire(p, fallback)
    local o = B._local
    B._local = nil
    p._carry_text, p._carry_stack, p._carry_present_due = nil, nil, nil
    if p._carry_badge and not p._carry_badge.hidden then pcall(hide, p._carry_badge) end
    if not o then return end
    local claimed = o.claimed
    o.claimed, o.started, o.progress = nil, nil, nil
    if not fallback or not claimed or o.hidden or not managers then return end
    local mgr, pm, temp = managers.hud, managers.player, o.temp
    if not mgr or mgr ~= p._manager or not temp or mgr._hud_temp ~= temp or not pm or pm ~= o.pm
        or not pm._global or pm._global.synced_carry ~= o.registry or not o.record or o.registry[o.pid] ~= o.record
        or read(managers.network, "session") ~= o.session or read(o.session, "local_peer") ~= o.peer
        or not alive(o.unit) or read(pm, "player_unit") ~= o.unit then return end
    -- Restore only the visual writer, never PlayerManager:set_carry (which
    -- would publish possession, play pickup audio and notify mutators again).
    o.native = true
    local amount = o.amount
    if not finite(amount) then amount = read(managers.loot, "get_real_value", o.id, o.multiplier) end
    if finite(amount) then
        B._replay = temp
        read(temp, "show_carry_bag", o.id, amount)
        B._replay = nil
    end
end

local function remove_owned(parent, name, child)
    if owned_child(parent, name, child) then read(parent, "remove", child) end
end

-- HUDManager is shutting down. Both widgets belong to the runtime root, whose
-- teardown disposes of its children. Even a parent() read can AV at this point.
function B:forget_local(p)
    p._carry_badge = nil
    retire(p, false)
end

function B:discard_local(p, rebuilding)
    local b = p._carry_badge
    retire(p, not rebuilding)
    if b and b.parent == p._parent_panel then
        remove_owned(b.parent, HINT, b.hint)
        remove_owned(b.parent, BADGE, b.root)
    end
    p._carry_badge = nil
end

local function owned_top(module, layout, parent)
    if module and module._mounted and module._parent == parent and layout then return layout.y end
end

function B:stack_inputs(p, parent)
    local w, e = kyohud.hud.weapons, kyohud.hud.equipment
    local anchor = p._exp_condition_text ~= "" and p._condition_text or p._gauge.root
    return anchor, owned_top(w, w and w._layout_cache, parent), owned_top(e, e and e._layout, parent)
end

function B:stack_top(p, anchor, wy, ey)
    if not anchor or not alive(anchor) or anchor:parent() ~= p._root then anchor = p._gauge.root end
    local top = p._layout_cache.y + anchor:y()
    if wy then top = math.min(top, wy) end
    if ey then top = math.min(top, ey) end
    return top
end

local function local_layout(p, rt, bounds, anchor, wy, ey, slot)
    local lc = p._layout_cache
    local top = B:stack_top(p, anchor, wy, ey)
    local row = p._pickup_row
    if row and row.top then top = math.min(top, row.top) end
    local items = slot and slot._special_equipment
    local first, last = items and items[1], items and items[#items]
    if first then
        -- HUDTeammate lays out equal-height rows bottom to top. Compare in the
        -- script panel's coordinates, not the native slot's or the player's.
        if first:parent() ~= slot._panel or last:parent() ~= slot._panel then return false end
        local a = bounds(first, rt._parent_panel)
        local z = first == last and a or bounds(last, rt._parent_panel)
        if not a or not z or a.h <= 0 or z.h <= 0 or z.y > a.y then return false end
        top = math.min(z.y, top - (a.y+a.h-z.y))
    end
    local y = top - (STACK_GAP + LOCAL_HEIGHT) * lc.e
    if not finite(y) or y < 0 then return false end
    return y
end

local function present_hint(b, text, lc, dock_y, visible)
    if type(text) ~= "string" or text == "" then return false end
    local h, fs = 24*lc.e, 20*lc.e
    local y = dock_y - h - 2*lc.e
    if y < 0 then return false end
    local hint, parent = b.hint, b.parent
    if not alive(hint) then
        if parent:child(HINT) then return false end
        hint = parent:text({name=HINT, layer=3, font="fonts/font_medium_mf", text="", align="right",
            vertical="center", alpha=.85, visible=false})
        b.hint, b.hint_lc = hint, nil
    end
    if hint:parent() ~= parent or parent:child(HINT) ~= hint then return false end
    if not shape(hint, lc.x, y, lc.w, h, true) then return false end
    if b.hint_lc ~= lc or hint:text() ~= text or math.abs(hint:font_size()-b.hint_fs) > .01 then
        hint:set_text(text); hint:set_font_size(fs)
        local _, _, tw, th = hint:text_rect()
        if not finite(tw) or not finite(th) or tw<=0 or th<=0 then return false end
        if tw>lc.w or th>h then
            fs = math.max(12*lc.e, fs*math.min(lc.w/tw,h/th)); hint:set_font_size(fs)
            _, _, tw, th = hint:text_rect()
        end
        if not finite(tw) or not finite(th) or tw>lc.w+.01 or th>h+.01 or hint:text()~=text
            or math.abs(hint:font_size()-fs) > .01 then return false end
        b.hint_lc, b.hint_fs = lc, fs
    end
    if hint:visible() ~= visible then hint:set_visible(visible) end
    return hint:visible()==visible and hint:alpha()>0
end

local function slide(b, u)
    local x, y = position(b, u)
    b.root:set_position(x, y)
    return math.abs(b.root:x()-x)<.51 and math.abs(b.root:y()-y)<.51
end

function B:sync_local(p, rt, hidden, bounds, t, opening)
    local b, lc, parent = p._carry_badge, p._layout_cache, rt._root_panel
    local o = self._local
    if hidden or not o or o.native or not rt._manager or o.temp ~= rt._manager._hud_temp or not p._carry_text
        or not lc or not p._gauge or not p._mounted or not p._render_verified
        or p._manager ~= rt._manager or p._parent_panel ~= parent or read(p._root, "visible") ~= true
        or (read(p._root, "alpha") or 0) <= 0 or read(parent, "visible") ~= true or (read(parent,"alpha") or 0)<=0 then
        retire(p, not opening)
        return false
    end
    local anchor, wy, ey = self:stack_inputs(p, parent)
    local slots = p._manager._teammate_panels
    local slot = slots and slots[HUDManager.PLAYER_PANEL]
    local s = p._carry_stack
    local same = s and s.lc == lc and s.anchor == anchor and s.wy == wy and s.ey == ey
        and s.slot == slot
    local prev, u = o.progress, o.progress
    if u and finite(t) then
        o.started = o.started or t
        u = t < o.started and 1 or math.min(1, math.max(0, (t-o.started-HOLD)/SLIDE))
        if u >= 1-1e-8 then u = nil end -- docked: no more animation work
        o.progress = u
    end
    if same and not p._carry_present_due and u == prev then return true end
    if not same then
        local ok, y = pcall(local_layout, p, rt, bounds, anchor, wy, ey, slot)
        s = {lc=lc, anchor=anchor, wy=wy, ey=ey, slot=slot, y=ok and y}
        p._carry_stack = s
    end
    local ok, shown
    if same and not p._carry_present_due and u then
        ok, shown = pcall(slide, b, u) -- throttled presentation frame, moving badge only
    elseif s.y and self:present(p, parent, p._carry_text, lc.x, s.y, lc.w, lc.e * LOCAL_SCALE, true, u) then
        ok, shown = pcall(present_hint, p._carry_badge, o.hint, lc, s.y, not u)
    end
    p._carry_present_due = nil
    if ok and shown then
        o.claimed = true
    else
        retire(p, not opening)
    end
    return ok and shown
end

local function local_published(manager, action, id, value)
    local settings = kyohud.settings
    if not settings or settings.enable_hud_foundation ~= true or settings.enable_player ~= true
        or not managers or manager ~= managers.hud or _G.IS_VR then return end

    local unit = read(managers.player, "player_unit")
    if not unit or not alive(unit) then return end
    local session = read(managers.network, "session")
    local peer = read(session, "local_peer")
    return project(manager, HUDManager.PLAYER_PANEL, session, peer, read(peer, "id"), unit, action, id, value)
end

local function teammate_published(manager, slot, action, id, value)
    local settings = kyohud.settings
    if slot == HUDManager.PLAYER_PANEL or not settings or settings.enable_hud_foundation ~= true or settings.enable_crew ~= true
        or not managers or manager ~= managers.hud or _G.IS_VR then return end
    local panel = manager._teammate_panels and manager._teammate_panels[slot]
    local pid = panel and panel._peer_id
    if not finite(pid) or panel._ai then return end
    local session = read(managers.network, "session")
    local peer = read(session, "peer", pid)
    if peer and peer ~= read(session, "local_peer") then
        project(manager, slot, session, peer, pid, nil, action, id, value)
    end
end

local function hook(method, id, fn, class)
    local installed = kyohud.hud._installed_hooks or {}
    kyohud.hud._installed_hooks = installed
    class = class or HUDManager
    if not installed[id] and class and type(class[method]) == "function" then
        Hooks:PostHook(class, method, id, fn)
        installed[id] = true
    end
end
hook("temp_hide_carry_bag", "KyoHUD_Carry_LocalHide", function(m)
    local_published(m, "hide")
    local p = kyohud.hud.player
    if p and p._manager == m then retire(p, false) end
end)
hook("set_teammate_carry_info", "KyoHUD_Carry_PeerShow", function(m, slot, id, value) teammate_published(m, slot, "show", id, value) end)
hook("remove_teammate_carry_info", "KyoHUD_Carry_PeerHide", function(m, slot) teammate_published(m, slot, "hide") end)

-- Native pickup rows reflow even if a middle item is removed and the first
-- and last panel identities survive. Only invalidate; resolve once after layout.
local function pickups_changed(manager, slot)
    local p = kyohud.hud.player
    if slot == HUDManager.PLAYER_PANEL and p and p._manager == manager then p._carry_stack = nil end
end
hook("add_teammate_special_equipment", "KyoHUD_Carry_PickupAdded", pickups_changed)
hook("remove_teammate_special_equipment", "KyoHUD_Carry_PickupRemoved", pickups_changed)
hook("clear_player_special_equipments", "KyoHUD_Carry_PickupsCleared", function(m) pickups_changed(m, HUDManager.PLAYER_PANEL) end)

local function open_pickup(mgr, id, value)
    local rt, p = kyohud.hud.runtime, kyohud.hud.player
    if not p or not rt or rt._manager ~= mgr or p._manager ~= mgr then return false end
    local text, o = local_published(mgr, "show", id, value)
    if B._local and B._local ~= o then retire(p, false) end
    if not text or not bind_surface(o, mgr) then return false end
    if not o.claimed then o.progress, o.started = 0, nil end
    B._local, p._carry_text, p._carry_present_due = o, text, true
    local shown = rt:_present_local_carry(p, false, nil, true)
    if not shown then o.native = true end
    return shown
end

local function writer_source(method)
    local fn = Hooks:GetFunction(HUDTemp, method)
    if type(fn) ~= "function" or not debug or type(debug.getinfo) ~= "function" then return end
    local ok, info = pcall(debug.getinfo, fn, "S")
    return ok and info and info.source
end

-- A PostHook is too late: stock has already opened its box and scheduled its
-- coroutine. Route this one UI-only method *before* opening, keeping SuperBLT's
-- pre/post hooks, the original on fallback, and every gameplay relay untouched.
if HUDTemp and not _G.IS_VR and type(Hooks.GetFunction)=="function" and type(Hooks.OverrideFunction)=="function"
    and not B._route_show and type(HUDTemp.show_carry_bag)=="function" then
    -- Check once, not in RT:update. Do not short-circuit a different HUD's
    -- writer/animation even when it also constructs the stock children.
    local source = writer_source("show_carry_bag")
    if type(source) ~= "string" or source ~= writer_source("_animate_show_bag_panel")
        or ("/" .. source:lower():gsub("^@", ""):gsub("\\", "/")):find("/mods/", 1, true) then return end
    local original = Hooks:GetFunction(HUDTemp, "show_carry_bag")
    B._route_show = function(temp, id, value, ...)
        local mgr = managers and managers.hud
        if mgr and mgr._hud_temp == temp and B._replay ~= temp and open_pickup(mgr, id, value) then return end
        return original(temp, id, value, ...)
    end
    Hooks:OverrideFunction(HUDTemp, "show_carry_bag", B._route_show)
    hook("set_throw_bag_text", "KyoHUD_Carry_ThrowBinding", function(temp)
        local o, p = B._local, kyohud.hud.player
        if o and o.temp == temp and p then
            o.hint = read(read(temp._temp_panel, "child", "throw_instruction"), "text")
            p._carry_present_due = true
        end
    end, HUDTemp)
end
