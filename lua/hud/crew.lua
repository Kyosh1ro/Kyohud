kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then Kyosh1roHUD = kyohud end

kyohud.hud = kyohud.hud or {}

local C = kyohud.hud.crew or {}
kyohud.hud.crew = C

C._root = C._root
C._cards = C._cards or {}
C._mounted = C._mounted or false
C._parent_panel = C._parent_panel
C._manager = C._manager
C._render_verified = C._render_verified or false
-- quality split approved 2026-11-10
C._update_ran_now = C._update_ran_now or false
C._verify_ok_now = C._verify_ok_now or false
C._layout_cache = nil
C._last_poll_time = nil
C._last_present_time = nil
C._clearance_y = nil

local ROOT_NAME = "kyohud_crew_panel"
local REF_CARD_W = 328
local REF_CARD_H = 120
local REF_GAP = 6
local MAX_CARDS = 3
local CREW_POLL_INTERVAL = 0.5
local PRESENT_INTERVAL = 0.05
local MIN_EFF_SCALE = 0.1

local CALL_OK = "ok"
local CALL_MISSING = "missing"
local CALL_ERROR = "error"

local function is_vr()
    return _G.IS_VR == true
end

local function panel_alive(p)
    if p == nil then return false end
    if type(alive) == "function" then
        local ok, a = pcall(alive, p)
        if ok then return a == true end
    end
    if type(p) == "table" and type(p.alive) == "function" then
        local ok, a = pcall(p.alive, p)
        if ok then return a == true end
    end
    return p ~= nil
end

local function lookup_method(obj, key)
    return obj[key]
end

local function safe_call(obj, method_name, ...)
    if obj == nil then return CALL_MISSING, nil end
    local ok_get, method_or_err = pcall(lookup_method, obj, method_name)
    if not ok_get then return CALL_ERROR, nil end
    if type(method_or_err) ~= "function" then return CALL_MISSING, nil end
    local ok_call, result = pcall(method_or_err, obj, ...)
    if not ok_call then return CALL_ERROR, nil end
    return CALL_OK, result
end

local function finite(v)
    if type(v) ~= "number" then return false end
    if v ~= v then return false end
    if v == math.huge or v == -math.huge then return false end
    return true
end

local function get_runtime_root()
    local rt = kyohud.hud.runtime
    if not rt or not rt._mounted then return nil end
    local root = rt._root_panel
    if not root or not panel_alive(root) then return nil end
    return root
end

local function enabled()
    return kyohud.settings.enable_crew == true
        and kyohud.settings.enable_hud_foundation == true
        and not is_vr()
end

function C:_compute_layout(parent_w, parent_h)
    if not finite(parent_w) or not finite(parent_h) then return nil end
    if parent_w <= 0 or parent_h <= 0 then return nil end
    local layout = kyohud.hud.layout
    if not layout or type(layout.resolve) ~= "function" then return nil end
    local scale = kyohud.settings.hud_scale or 1
    local geom = layout.resolve(parent_w, parent_h, scale)
    if not geom or not geom.valid then return nil end
    local us = geom.uniform_scale or 1
    local s = geom.scale or 1
    local e = us * s
    if e < MIN_EFF_SCALE then return nil end
    local lp = type(layout.local_player) == "function" and layout.local_player(parent_w, parent_h, scale) or nil
    if not lp then return nil end
    local boundary = lp.x - lp.downs_column - 12 * e
    local gap = REF_GAP * e
    local card_h = REF_CARD_H * e
    local state_h = 30 * e
    local x = 44 * e
    local y = parent_h - card_h -- same visible footer as the local player's backdrop
    local slack = 1e-6 * us
    local card_w = math.min(REF_CARD_W * e, (boundary - x - (MAX_CARDS - 1) * gap - slack) / MAX_CARDS)
    if card_w <= 0 or card_h <= 0 then return nil end
    local total_w = MAX_CARDS * card_w + (MAX_CARDS - 1) * gap
    if total_w <= 0 then return nil end
    if x + total_w > boundary then return nil end
    if y - state_h < 0 then return nil end
    if y + card_h > parent_h then return nil end
    return {
        x = x, y = y,
        state_h = state_h,
        card_w = card_w, card_h = card_h,
        gap = gap, total_w = total_w, offsets = {}, widths = {},
        player_left = lp.x - lp.downs_column,
        parent_w = parent_w, parent_h = parent_h,
    }
end

local function close(a, b) return finite(a) and math.abs(a - b) <= 0.5 end

function C:_create_cards()
    if not self._root or not panel_alive(self._root) then return end
    self:_refresh_pixel_mapping()
    local cc = kyohud.hud.crew_card
    if not cc or type(cc.new) ~= "function" then return end
    for i = 1, MAX_CARDS do
        local old = self._cards[i]
        -- Recreate dead primitives only. A parent read failure must yield
        -- to native stock until the same, live card can be verified again.
        if old and not old:_all_live(true) then
            old:destroy()
            self._cards[i] = nil
        end
        if not self._cards[i] then
            local name = ROOT_NAME .. "_c" .. tostring(i)
            local card = cc.new(self._root, name)
            if card then
                self._cards[i] = card
            end
        end
    end
end

function C:_refresh_pixel_mapping()
    self._pixel_mapping = nil
    -- Read only the native screen workspace that owns this script GUI.
    -- Foreign/linked workspaces retain the approved logical gauge geometry.
    local ok, mapping = pcall(function()
        local mgr = self._manager
        local ws = mgr:workspace("saferect")
        local key = ws:key()
        local gd = managers.gui_data
        local cfg = gd._workspace_configuration[key]
        local data = gd._ws_size_data[key]
        if not cfg or cfg.workspace_object ~= "screen" or not data then return nil end
        local script = mgr:script(PlayerBase.PLAYER_INFO_HUD_PD2)
        local ws_root = ws:panel()
        if not script or not panel_alive(script.panel) or not panel_alive(ws_root)
            or script.panel:parent() ~= ws_root then return nil end
        if not panel_alive(self._parent_panel) or self._parent_panel:parent() ~= script.panel then return nil end
        if not finite(data.w) or data.w <= 0 or not finite(data.h) or data.h <= 0
            or not finite(data.on_screen_width) or data.on_screen_width <= 0
            or not finite(data.x) or not finite(data.y) then return nil end
        if math.abs(ws_root:w() - data.w) > 0.5 or math.abs(ws_root:h() - data.h) > 0.5 then return nil end
        local scale = data.on_screen_width / data.w
        if not finite(scale) or scale <= 0 then return nil end
        return {scale = scale, x = data.x, y = data.y}
    end)
    if ok then self._pixel_mapping = mapping end
end

local function read_shape(p)
    local shape = p.shape
    if shape ~= nil then return shape(p) end
    return p:x(), p:y(), p:w(), p:h()
end

function C:_apply_layout()
    if not self._layout_cache then return end
    local lc = self._layout_cache
    local state_h = (lc.state_h or 0) + (lc.carry_h or 0) + (lc.pickup_h or 0)
    local y = self._clearance_y or lc.y
    if self._root and panel_alive(self._root) then
        local tx, ty, tw, th = lc.x, y - state_h, lc.total_w, lc.card_h + state_h
        local ok, rx, ry, rw, rh = pcall(read_shape, self._root)
        if not ok
            or rx ~= tx or ry ~= ty or rw ~= tw or rh ~= th then
            safe_call(self._root, "set_shape", tx, ty, tw, th)
        end
    end
    for i = 1, MAX_CARDS do
        local card = self._cards[i]
        if card then
            local cx = lc.offsets[i] or (i - 1) * (lc.card_w + lc.gap)
            card:set_geometry(cx, state_h + (card._bottom_offset or 0), lc.widths[i] or lc.card_w, lc.card_h, self._pixel_mapping)
        end
    end
end

-- HUDManager also animates the world name label. Route only the stock
-- HUDTeammate card writer, before it creates an animation or completion flash.
-- Never change visibility/alpha on the native panel or its circle bitmaps.
local function progress_target(r)
    local slot = r.slot
    if managers.hud ~= r.manager or r.manager._teammate_panels[r.index] ~= slot
        or slot._peer_id ~= r.id or slot._ai ~= false or slot._main_player ~= false
        or slot._panel ~= r.panel or slot._interact ~= r.circle or slot._custom_player_panel then return false end
    return panel_alive(r.panel) and panel_alive(r.native)
        and r.panel:child("player") == slot._player_panel and panel_alive(slot._player_panel)
        and slot._player_panel:child("interact_panel") == r.native and r.circle._panel == r.native
end

local function progress_owner(r)
    if not progress_target(r) then return false end
    if r.arrival then
        local source, unit = kyohud.hud.actors:crew_progress_source(r.manager, r.slot, r.arrival)
        return source == r.arrival and unit == r.unit
    end
    local pos, token, unit = kyohud.hud.actors:crew_native_occupant(r.index, r.id)
    return pos == r.pos and token == r.token and unit == r.unit
end

local function progress_layer_visible()
    local rt = kyohud.hud.runtime
    local root = get_runtime_root()
    return root and not rt._freeflight and not rt._disabled and root:visible() and root:alpha() > 0
        and panel_alive(C._root) and C._root:parent() == root and C._root:visible() and C._root:alpha() == 1
end

local function progress_card_visible(card)
    return progress_layer_visible() and card and panel_alive(card.root) and card.root:parent() == C._root
        and card.root:visible() and card.root:alpha() == 1
end

local function can_start(slot, id, duration)
    if not C._mounted or not C._render_verified or not enabled() or not C._manager
        or slot._main_player ~= false or slot._id == HUDManager.PLAYER_PANEL or not slot._interact
        or slot.teammate_progress ~= HUDTeammate.teammate_progress
        or Hooks:GetFunction(HUDTeammate, "teammate_progress") ~= C._progress_writer
        or type(id) ~= "string" or not finite(duration) or duration <= 0 then return end
    local actors = kyohud.hud.actors
    local pos, token, unit = actors:crew_native_occupant(slot._id, slot._peer_id)
    local arrival
    if not unit and actors._crew_human_add_manager == C._manager then
        -- No card index yet. The forced presentation below consumes the
        -- existing arrival refresh; never borrow the outgoing bot's proof.
        arrival, unit = actors:crew_progress_source(C._manager, slot)
        if not arrival or not progress_layer_visible() then return end
        pos, token = nil, nil
    else
        local shown = pos and C._native_coverage and C._native_coverage[pos]
        if not unit or not shown or not shown.valid or shown.occupant_token ~= token or shown.slot ~= slot._id
            or not progress_card_visible(C._cards[pos]) then return end
    end
    local r = {manager=C._manager, slot=slot, index=slot._id, panel=slot._panel,
        id=slot._peer_id, token=token, unit=unit, pos=pos, circle=slot._interact, native=slot._interact._panel,
        action=id, duration=duration, start=TimerManager:game():time(), arrival=arrival}
    if finite(r.start) and progress_owner(r) and not r.native:visible() then return r end
end

local function forget_progress(r)
    C._progress_routes[r.index] = nil
    if not next(C._progress_routes) then C._progress_routes = nil end
end

local function route_progress(slot, active, id, duration, success)
    local previous = C._progress_routes and C._progress_routes[slot._id]
    if previous and previous.slot == slot then
        forget_progress(previous)
        C._last_present_time = nil
        -- Deployables publish an empty id on completion. remove_panel instead
        -- sends false as the id and must keep its native cleanup.
        if active == false and previous.id == slot._peer_id and previous.panel == slot._panel
            and (id == previous.action or id == "") then
            if not previous.arrival then return true end
            local ok, current = pcall(progress_owner, previous)
            return ok and current
        end
    end
    if active ~= true or success then return false end
    local ok, r = pcall(can_start, slot, id, duration)
    if not ok or not r then return false end
    C._progress_routes = C._progress_routes or {}
    C._progress_routes[r.index] = r
    -- The manager PostHook publishes the timer after the slot call returns.
    C._last_present_time = nil
    return true
end

local function install_progress()
    if RequiredScript ~= "lib/managers/hudmanagerpd2" or is_vr() or C._stock_progress
        or not HUDTeammate or not Hooks or type(Hooks.GetFunction) ~= "function"
        or type(Hooks.OverrideFunction) ~= "function" or not debug or not debug.getinfo then return end
    local stock = Hooks:GetFunction(HUDTeammate, "teammate_progress")
    if type(stock) ~= "function" then return end
    local ok, info = pcall(debug.getinfo, stock, "S")
    if not ok or not info or type(info.source) ~= "string" or
        info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "") ~= "lib/managers/hud/hudteammate" then return end
    C._stock_progress = stock
    C._progress_writer = function(slot, ...)
        if not route_progress(slot, ...) then return stock(slot, ...) end
    end
    Hooks:OverrideFunction(HUDTeammate, "teammate_progress", C._progress_writer)
end
install_progress()

local function timer_visible(card)
    if not C._render_verified or not progress_card_visible(card) then return false end
    local exp, bg, label, fill = card._exp, card._hp_bg, card._interaction_text, card._interaction_fill
    if not exp or not exp.interaction_text_visible or not panel_alive(bg) or not bg:visible()
        or not panel_alive(label) or not label:visible() or label:alpha() <= 0 or label:w() <= 0
        or label:parent() ~= card.root or exp.interaction_text.text == "" or label:text() ~= exp.interaction_text.text then return false end
    -- At 0% the label is visible but the fill has no width yet.
    local rank = card._rank_text
    if bg:parent() ~= card.root or bg:alpha() <= 0 or not panel_alive(fill) or fill:parent() ~= card.root
        or not panel_alive(card._health_fill) or card._health_fill:visible()
        or not panel_alive(card._name_text) or card._name_text:visible()
        or not panel_alive(rank) or rank:parent() ~= card.root or not rank:visible() or rank:alpha() <= 0
        or rank:text() ~= exp.rank_text.text or rank:text() == "" then return false end
    if not exp.interaction_fill_visible then return not fill:visible() end
    if not fill:visible() or fill:alpha() <= 0 then return false end
    local width = fill:w()
    return finite(width) and width > 0 and math.abs(width - exp.interaction_fill_geo.w) < .51
end

local function retire_timer(card)
    local label, fill = card._interaction_text, card._interaction_fill
    if panel_alive(label) and label:parent() == card.root then label:set_visible(false) end
    if panel_alive(fill) and fill:parent() == card.root then fill:set_visible(false) end
    -- Restore the retained identity and actual health on a throttled handoff.
    if card._exp and card._exp.interaction_text_visible then
        local name, hp, rank = card._name_text, card._health_fill, card._rank_text
        if panel_alive(name) and name:parent() == card.root then name:set_visible(true) end
        if panel_alive(hp) and hp:parent() == card.root then hp:set_visible(true) end
        if panel_alive(rank) and rank:parent() == card.root then rank:set_visible(false) end
    end
end

local function check_progress(r, t, releasing)
    if not progress_owner(r) then return false end
    local card = C._cards[r.pos]
    local native = r.native:visible()
    if not releasing and not native and r.presented then
        local ok, visible = pcall(timer_visible, card)
        if ok and visible then return true end
    end
    if r.presented and card then
        pcall(retire_timer, card)
        C._last_present_time = nil
    end
    -- One-way handoff to the same owner. Do not replay the network message
    -- or the world label, and never restart an expired action at full duration.
    local remaining = r.duration - math.max(0, t - r.start)
    if not native and remaining > 0 then
        C._stock_progress(r.slot, true, r.action, remaining, false)
    end
    return false
end

function C:check_progress(t, releasing)
    for _, r in pairs(self._progress_routes) do
        local ok, keep = pcall(check_progress, r, t, releasing)
        if not ok or not keep then forget_progress(r) end
    end
end

-- Resolve exact children, not just aliases retained by HUDTeammate. Used
-- only during a remote event or while a transient replacement is active.
local function owned_child(parent, name)
    if not panel_alive(parent) then return end
    local child = parent:child(name)
    if panel_alive(child) and child:parent() == parent then return child end
end

local function recharge_leaf(entry)
    local player = owned_child(entry._panel, "player")
    if not player or player ~= entry._player_panel then return end
    local grenades = owned_child(player, "grenades_panel")
    if not grenades or grenades ~= entry._grenades_panel then return end
    return owned_child(grenades, "grenades_radial")
end

function C:on_recharge(entry, data)
    local mgr, actors = self._manager, kyohud.hud.actors
    local slot = entry._id
    if not enabled() or not mgr or mgr ~= managers.hud or not mgr._teammate_panels
        or not finite(slot) or mgr._teammate_panels[slot] ~= entry or entry._ai or entry._main_player
        or not actors or not actors.crew_native_occupant then return end
    local pos, token = actors:crew_native_occupant(slot, entry._peer_id)
    if not pos then return end
    local rt = kyohud.hud.runtime
    local routes = self._recharges
    if routes then routes[pos] = nil end
    local actor = actors._crew_entries[pos]
    local projectile = actor.equipment and actor.equipment.projectile
    if projectile and projectile.id and type(data) == "table" and finite(data.end_time)
        and finite(data.duration) and data.duration > 0 then
        local ok, leaf = pcall(recharge_leaf, entry)
        if ok and leaf then
            routes = routes or {}
            self._recharges = routes
            routes[pos] = {entry = entry, entry_panel = entry._panel, manager = mgr, root_gen = rt._generation,
                token = token, projectile = projectile.id, targets = {leaf}, key = "crew_recharge_" .. pos}
        end
    end
end

-- The native animation publishes progress in red. Zero is also the initial
-- sample, so only retire a completed run after observing positive progress.
function C:recharge_target(pos, card, entry, current, shown, held)
    local route = self._recharges[pos]
    local leaf = route.targets[1]
    if route.entry ~= entry or route.manager ~= self._manager or entry._panel ~= route.entry_panel
        or route.root_gen ~= kyohud.hud.runtime._generation or current.occupant_token ~= route.token
        or entry._id ~= current.slot or entry._main_player or current.ai
        or route.projectile ~= current.projectile_id or not current.projectile
        or leaf ~= recharge_leaf(entry) then
        self._recharges[pos] = nil
        return false
    end
    local color = leaf:color()
    local ratio = color and color.r
    if not finite(ratio) or ratio < 0 or ratio > 1 then return false end
    if ratio == 0 then
        if route.started then self._recharges[pos] = nil end
        return false
    end
    route.started = true
    if not shown.projectile or shown.projectile_id ~= route.projectile
        or current.projectile_amount ~= shown.projectile_amount
        or (not held and not leaf:visible()) or entry._grenades_panel:visible() ~= true then return false end
    return card:show_recharge(self._root, leaf, ratio)
end

local function condition_leaf(entry, actor, kind)
    local r = kyohud.hud.actors._store[actor.slot]
    if not r or r._condition_owner ~= entry or r.condition_icon ~= kind
        or r.peer_id ~= actor.peer_id or entry._peer_id ~= actor.peer_id or entry._id ~= actor.slot
        or entry._main_player or entry._ai or r._condition_leaf ~= entry._condition_icon then return end
    local icon = owned_child(entry._panel, "condition_icon")
    if icon and icon == r._condition_leaf and icon:visible() then return icon end
end

local function current_timer_text(entry, clock)
    if not finite(entry._timer) then return end
    local text = clock:text()
    if type(text) == "string" and text:match("^%d%d%d?$")
        and tonumber(text) == math.max(0, math.floor(entry._timer + 0.5)) then return text end
end

local function timer_text(entry, clock, s)
    -- The text may survive stop_timer(). Its visibility is also the game's
    -- is_timer_running() flag; never change it or run a second countdown.
    if not clock or not clock:visible() then s.clock_conflict = nil; return end
    if s.clock_conflict ~= clock then return current_timer_text(entry, clock) end
end

-- ReviveInteractionExt starts a separate, animated clock for AI too. It is
-- never leased. Yield only our numeric suffix, not the compact condition.
local function bot_clock_visible(self, actor)
    local hud = kyohud.hud
    local src = hud.actors._crew_entries[actor.position]
    local slot = actor.slot
    local panels = self._manager._teammate_panels
    local entry = panels and panels[slot]
    if not src or not src.ai or src.slot ~= slot or src.occupant_token ~= actor.occupant_token
        or src.unit_id ~= actor.unit_id or not src._character or src._character.unit ~= src._unit
        or not entry or entry._id ~= slot or not entry._ai or entry._main_player
        or not finite(entry._timer) then return false end
    local team = owned_child(hud.runtime._parent_panel, "teammates_panel")
    local panel = owned_child(team, tostring(slot))
    if not panel or panel ~= entry._panel or not team:visible() or not (team:alpha() > 0)
        or not panel:visible() or not (panel:alpha() > 0) then return false end
    local clock = owned_child(panel, "condition_timer")
    if not clock or not clock:visible() or not (clock:alpha() > 0) then return false end
    local text = current_timer_text(entry, clock)
    -- The damage deadline is rounded up; the native animation rounds to nearest.
    if not text or math.abs(tonumber(text) - actor.bot_seconds) > 1 then return false end
    local _, _, w, h = clock:text_rect()
    return finite(w) and w > 0 and w <= clock:w() and finite(h) and h > 0 and h <= clock:h()
end

function C:_use_bot_clock(actor)
    local ok, visible = pcall(bot_clock_visible, self, actor)
    return ok and visible == true
end

local function select_bot_clock(self, actor)
    if actor.bot_seconds then self._has_bot_clock = true end
    actor.bot_native_timer = actor.bot_seconds and self:_use_bot_clock(actor)
end

local function totals(player, actor, entry)
    local weapons = owned_child(player, "weapons_panel")
    local one = owned_child(owned_child(weapons, "secondary_weapon_panel"), "ammo_total")
    local two = owned_child(owned_child(weapons, "primary_weapon_panel"), "ammo_total")
    if not one or not two or one == two or not one:visible() or not two:visible() then return end
    local a, b = one:text(), two:text()
    if type(a) ~= "string" or type(b) ~= "string" or not a:match("^%d%d%d%d?$")
        or not b:match("^%d%d%d%d?$") then return end
    local actors = kyohud.hud.actors
    local ok, x, y, left, right = pcall(actors.crew_custody_totals, actors, actor, entry)
    if ok and tonumber(a) == x and tonumber(b) == y then return one, two, a, b, left, right end
end

local function revive(player)
    local leaf = owned_child(owned_child(player, "revive_panel"), "revive_amount")
    if not leaf or not leaf:visible() then return end
    local text = leaf:text()
    local value = type(text) == "string" and text:match("^(%d%d?)x$")
    if value then return leaf, tonumber(value) end
end

local function read_state(self, card, actor, rt)
    local panels = self._manager and self._manager._teammate_panels
    local entry = panels and panels[actor.slot]
    local icon = entry and condition_leaf(entry, actor, actor.condition_icon)
    if not icon then return end
    -- Private presentation data only. Do not copy native objects into the
    -- actor registry's detached snapshots or reuse a previous occupant's data.
    local s = card._transient or {clock_key = "crew_clock_" .. actor.position}
    local continuing = s.token == actor.occupant_token and s.icon == icon and s.entry_panel == entry._panel
        and s.manager == self._manager and s.root_gen == rt._generation
    local was_downed = continuing and s.kind == "mugshot_downed"
    if not continuing then s.clock_conflict = nil end
    s.icon, s.entry_panel, s.manager, s.root_gen = icon, entry._panel, self._manager, rt._generation
    s.token, s.kind = actor.occupant_token, actor.condition_icon
    s.native_kind = s.kind
    -- Late Swan Song events may arrive after the actual bleedout timer.
    if s.kind == "mugshot_swansong" then
        local clock = owned_child(entry._panel, "condition_timer")
        if was_downed or timer_text(entry, clock, s) then s.kind = "mugshot_downed" end
    end
    s.seconds, s.revive, s.downs = nil, nil, nil
    s.one, s.two, s.totals = nil, nil, nil
    if s.kind == "mugshot_downed" then
        local clock = owned_child(entry._panel, "condition_timer")
        s.seconds = timer_text(entry, clock, s)
        -- H5 retains its target list until restoration. Never mutate it to
        -- point to a new child, even if a panel is reused in place.
        if not s.clock_targets or s.clock_targets[1] ~= clock then
            s.clock_conflict = nil
            s.clock_targets = clock and {clock} or nil
        end
    else
        s.clock_targets, s.clock_conflict = nil, nil
    end
    local player = owned_child(entry._panel, "player")
    if player and player == entry._player_panel then
        if actor.downs == nil then s.revive, s.downs = revive(player) end
        if s.kind == "mugshot_in_custody" then
            local one, two, a, b, left, right = totals(player, actor, entry)
            if one then
                s.one, s.two, s.left_warning, s.right_warning = one, two, left, right
                if a ~= s.a or b ~= s.b then s.a, s.b, s.label = a, b, a .. " / " .. b end
                s.totals = s.label
            end
        end
    end
    return s
end

function C:state_targets(card, entry, current, shown)
    local s = card._transient
    if current.condition ~= s.native_kind or shown.condition ~= s.native_kind or s.token ~= current.occupant_token
        or s.manager ~= self._manager or s.root_gen ~= kyohud.hud.runtime._generation
        or s.entry_panel ~= entry._panel or condition_leaf(entry, current, s.native_kind) ~= s.icon
        or not card:state_displayed(self._root, s) then return end
    local clock = s.clock_targets and s.clock_targets[1]
    if clock then
        if owned_child(s.entry_panel, "condition_timer") ~= clock then clock = nil end
        local seconds = timer_text(entry, clock, s)
        if seconds ~= s.seconds and not card:sync_timer(s, seconds) then return end
        if not seconds then clock = nil end
    end
    local one, two, amount
    if s.one or s.revive then
        local player = owned_child(s.entry_panel, "player")
        if player and player == entry._player_panel then
            if s.one and card:totals_displayed(s) then
                local first, second, a, b, left, right = totals(player, current, entry)
                if first == s.one and second == s.two and a == s.a and b == s.b
                    and left == s.left_warning and right == s.right_warning then one, two = first, second end
            end
            if s.revive and not current.downs and not shown.downs and card:revive_displayed(s) then
                local leaf, count = revive(player)
                if leaf == s.revive and count == s.downs then amount = leaf end
            end
        end
    end
    if s.one and not one then card:yield_totals() end
    return s.icon, clock, one, two, amount
end

local function backdrop_height(card)
    return card._backdrop:h()
end

local function hide_card(card)
    if card.root and panel_alive(card.root) then card.root:set_visible(false) end
end

function C:_present_cards(snap, t)
    if not self._root or not panel_alive(self._root) then return end
    if not self._layout_cache then
        safe_call(self._root, "set_visible", false)
        return
    end
    local rt = kyohud.hud.runtime
    local by_pos = self._presentation_slots or {}
    self._presentation_slots = nil -- nested presentations must own their scratch
    local lc = self._layout_cache
    local carry = kyohud.hud.carry
    local carry_h, pickup_h = 0, 0
    if snap then
        for _, entry in ipairs(snap) do
            if entry and finite(entry.position) and entry.position >= 1 and entry.position <= MAX_CARDS
                and not (rt and rt._stock_blocks and not entry.ai
                    and kyohud.hud.equipment:_stock_blocked(rt, entry.slot)) then
                by_pos[entry.position] = entry
                if self._pickup_rows then
                    pickup_h = math.max(pickup_h, kyohud.hud.pickups:crew_height(self, entry, lc))
                end
                if carry and entry.carry_label and entry.condition_icon ~= "mugshot_in_custody" then
                    carry_h = carry.HEIGHT * lc.card_h / REF_CARD_H
                end
            end
        end
    end
    -- Keep native positions (including holes), but pack consecutive AI cards.
    -- Apply the same measured bounds to painting, pickup anchors and exclusions.
    local x, changed = 0, false
    for i = 1, MAX_CARDS do
        local actor = by_pos[i]
        local card = self._cards[i]
        local prev = self._cards[i-1]
        local cut = actor and by_pos[i-1] and prev and prev._skin and card and card._skin
        if card then
            card._cut_left = not not cut
            card._cut_right = false
        end
        if cut then
            prev._cut_right = true
            -- Align the two slopes at the common baseline, even beside an AI.
            x = x - (lc.gap + (by_pos[i-1].ai and 7 or 12)*lc.card_h/REF_CARD_H)
        end
        local width = actor and actor.ai and math.min(lc.card_w, 206 * lc.card_h / REF_CARD_H) or lc.card_w
        if lc.offsets[i] ~= x or lc.widths[i] ~= width then changed = true end
        lc.offsets[i], lc.widths[i] = x, width
        x = x + width + lc.gap
    end
    local any_visible = false
    if changed or carry_h ~= (lc.carry_h or 0) or pickup_h ~= (lc.pickup_h or 0) then
        lc.carry_h, lc.pickup_h = carry_h, pickup_h
        self:_apply_layout()
    end
    self._has_bot_clock = nil
    self._expected_positions = self._expected_positions or {}
    for i = 1, MAX_CARDS do self._expected_positions[i] = nil end
    for i = 1, MAX_CARDS do
        local card = self._cards[i]
        if card then
            local actor = by_pos[i]
            card._presented_actor = actor
            local row = actor and self._pickup_rows and self._pickup_rows[actor.slot]
            card._pickup_h = row and row.token == actor.occupant_token and row.reserve or 0
            if actor then
                self._expected_positions[i] = true
                local action = actor.interaction
                local route = self._progress_routes and self._progress_routes[actor.slot]
                if route then
                    if route.arrival and not actor.ai and route.id == actor.peer_id and route.unit == actor.unit_id then
                        local ok, current = pcall(progress_owner, route)
                        if ok and current then
                            route.pos, route.token, route.arrival = i, actor.occupant_token, nil
                        end
                    end
                    route.presented = route.token == actor.occupant_token and route.unit == actor.unit_id and route.pos == i
                        and action and action.enabled and not action.success and action.started_t ~= nil
                        and action.tweak_data_id == route.action and action.duration == route.duration
                    if not route.presented then actor.interaction = nil end
                elseif action and action.enabled then
                    -- Native fallback/third-party HUD: omit only our detached copy.
                    local panels = self._manager and self._manager._teammate_panels
                    local slot = panels and panels[actor.slot]
                    if slot and slot._interact then actor.interaction = nil end
                end
                local state
                if not actor.ai and (actor.condition_icon == "mugshot_downed" or actor.condition_icon == "mugshot_in_custody"
                    or actor.condition_icon == "mugshot_swansong" or actor.condition_icon == "mugshot_electrified"
                    or actor.condition_icon == "mugshot_cuffed") then
                    local read, value = pcall(read_state, self, card, actor, rt)
                    if read then state = value end
                    -- Keep the caption and border, but never re-create an icon
                    -- from the event alone after its native identity was lost.
                    actor.condition_unverified = not state
                end
                if actor.ai then select_bot_clock(self, actor) end
                card._transient = state
                local ok = card:update(actor, t)
                if ok then
                    local measured, height = pcall(backdrop_height, card)
                    if not measured or not finite(height) or height <= 0 or height > self._layout_cache.card_h then
                        ok = false
                    else
                        local lc = self._layout_cache
                        local offset = lc.card_h - height
                        if not finite(card._bottom_offset) or math.abs(card._bottom_offset - offset) > 0.01 then
                            card._bottom_offset = offset
                            card:set_geometry(lc.offsets[i],
                                (lc.state_h or 0) + carry_h + pickup_h + offset, lc.widths[i], lc.card_h, self._pixel_mapping)
                            ok = card:update(actor, t)
                        end
                    end
                end
                if ok then
                    any_visible = true
                else
                    pcall(hide_card, card)
                end
            else
                pcall(hide_card, card)
            end
        end
    end
    local actors = kyohud.hud.actors
    if actors and type(actors.write_crew_native_coverage) == "function" then
        self._native_coverage = self._native_coverage or {}
        actors:write_crew_native_coverage(self._native_coverage, by_pos)
    end
    for i = 1, MAX_CARDS do by_pos[i] = nil end
    self._presentation_slots = by_pos
    local vok, vis_now = safe_call(self._root, "visible")
    if vok ~= CALL_OK or vis_now ~= any_visible then
        safe_call(self._root, "set_visible", any_visible)
    end
end

local function verify_cards(self)
    local lc = self._layout_cache
    if not lc or not panel_alive(self._root) or not self._expected_positions then return false end
    if not self._root:visible() or self._root:alpha() ~= 1 then return false end
    local state_h = (lc.state_h or 0) + (lc.carry_h or 0) + (lc.pickup_h or 0)
    local y = self._clearance_y or lc.y
    local rx, ry, rw, rh = read_shape(self._root)
    if not close(rx, lc.x) or not close(ry, y - state_h)
        or not close(rw, lc.total_w) or not close(rh, lc.card_h + state_h) then return false end
    local any = false
    for i = 1, MAX_CARDS do
        local card = self._cards[i]
        if not card or not panel_alive(card.root) then return false end
        if self._expected_positions[i] then
            any = true
            if not card:verify() then
                return false
            end
        elseif card.root:visible() then return false end
    end
    return any
end

-- A condition can start and end between crew paints. Keep the compact
-- body fixed and update only the already verified occupant. Never show a
-- card hidden by priority, or take an additional native leaf here.
function C:on_bot_signal(manager, slot, unit, stopped)
    if not self._mounted or not self._render_verified or not enabled()
        or self._manager ~= manager or not panel_alive(self._root) then return end
    local actors = kyohud.hud.actors
    if manager ~= actors._crew_source_mgr or not self._root:visible() then return end
    for i = 1, MAX_CARDS do
        local src, card = actors._crew_entries[i], self._cards[i]
        local copy = card and card._presented_actor
        if src and src.slot == slot and src.ai and src._unit == unit and copy and copy.ai
            and copy.slot == slot and src.unit_id == copy.unit_id and src.occupant_token == copy.occupant_token
            and panel_alive(card.root) and card.root:visible() and actors:project_bot(src, copy) then
            select_bot_clock(self, copy)
            if stopped ~= nil then copy.stopped = stopped end
            local ok, updated = pcall(card.update, card, copy, self._last_present_time)
            if not ok or not updated or not card:verify() then
                self._render_verified, self._verify_ok_now = false, false
                pcall(hide_card, card)
                local rt = kyohud.hud.runtime
                if rt and rt._manager == manager then rt:_h5_release_group("crew_" .. i) end
            end
            return
        end
    end
    -- An order may arrive after a unit change but before the next roster poll.
    -- Never paint the outgoing card or queue the boolean: read the actual
    -- movement once the caller has committed it, on the next HUD update.
    if stopped ~= nil then
        actors._crew_order_manager = manager
        self._last_present_time = nil
    end
end

-- An accepted PM stock event changes one field of a detached actor. Do not
-- refresh the roster or borrow an old publication for either of its siblings.
local function sync_stock(self, rt, card, actor, entry, field, value)
    local parent, hud = rt._root_panel, rt._parent_panel
    if not panel_alive(parent) or not panel_alive(hud) or not panel_alive(self._root)
        or not panel_alive(card.root) or parent:parent() ~= hud or self._root:parent() ~= parent
        or card.root:parent() ~= self._root or not hud:visible() or not (hud:alpha() > 0)
        or not parent:visible() or parent:alpha() ~= 1 or not self._root:visible() or self._root:alpha() ~= 1
        or not card.root:visible() or card.root:alpha() ~= 1 then return false end
    if entry._stock_handoff then return false end
    return card:sync_stock(actor, field, value, self._last_present_time)
end

function C:on_stock(entry, field)
    if not self._mounted or not self._render_verified or not enabled() or is_vr() then return end
    local rt, mgr, pos = kyohud.hud.runtime, self._manager, entry.position
    if not rt or not mgr or mgr ~= rt._manager or mgr ~= managers.hud or rt._disabled or rt._freeflight then return end
    local shown = self._native_coverage and self._native_coverage[pos]
    local card = self._cards[pos]
    local actor = card and card._presented_actor
    if not actor or actor.ai or not shown or not shown.valid or not self._expected_positions[pos]
        or actor.occupant_token ~= entry.occupant_token or shown.occupant_token ~= entry.occupant_token
        or actor.unit_id ~= entry.unit_id or actor.slot ~= entry.slot or shown.slot ~= entry.slot
        or not card._exp or not card._exp.gear_visible then return end
    local native = mgr._teammate_panels and mgr._teammate_panels[entry.slot]
    local key = "crew_" .. pos
    local held = rt._h5_groups and rt._h5_groups[key]
    if not held or held._release_pending or held.manager ~= mgr or held.root_gen ~= rt._generation
        or not native or native._peer_id ~= entry.peer_id or native._ai ~= false
        or native._panel ~= held.entry_panel then return end
    local value = entry.equipment and entry.equipment[field]
    local ok, updated = pcall(sync_stock, self, rt, card, actor, entry, field, value)
    if not ok or not updated then
        if rt._h5_groups and rt._h5_groups[key] == held then
            shown.valid = false
            if panel_alive(card.root) then safe_call(card.root, "set_visible", false) end
            rt:_h5_release_group(key)
        end
        return
    end
    if field == "projectile" then
        shown.projectile_id, shown.projectile_amount = value.id, value.amount
    end
end


-- Only advance a previously painted card, never build a roster from a relay.
-- The stock color adapter has already preserved the exact held leaf alpha.
-- Carry, interactions and other fields keep their last detached presentation.
function C:on_vital(r, key)
    if not self._mounted or not self._render_verified or not enabled() then return end
    local hud = kyohud.hud
    local rt, actors = hud.runtime, hud.actors
    if not rt or self._manager ~= rt._manager or self._manager ~= managers.hud then return end
    local pos, token, unit = actors:crew_native_occupant(r.slot, r.peer_id)
    local shown = pos and self._native_coverage and self._native_coverage[pos]
    local card = pos and self._cards[pos]
    local actor = card and card._presented_actor
    if not actor or not shown or not shown.valid or actor.ai or not unit or unit ~= actor.unit_id
        or token ~= shown.occupant_token or token ~= actor.occupant_token or shown.slot ~= r.slot
        or actors._crew_entries[pos]._unit ~= r._vital_unit or not panel_alive(card.root)
        or not panel_alive(self._root) then return end
    local group = "crew_" .. pos
    local held = rt._h5_groups and rt._h5_groups[group]
    if not held or held._release_pending or held.entry_panel ~= r._vital_panel._panel
        or held.root_gen ~= rt._generation or held.manager ~= self._manager then return end
    local ok, shown_root = safe_call(self._root, "visible")
    if ok ~= CALL_OK or not shown_root then return end
    local good, updated = pcall(card.sync_vital, card, actor, r, key, self._last_present_time)
    if not good or not updated then
        shown.valid = false
        safe_call(card.root, "set_visible", false)
        rt:_h5_release_group(group)
        return
    end
    shown[key] = key == "downs" or (r[key] and r[key].valid == true) or false
    if key == "health" then shown.wait_hp = false
    elseif key == "armor" then shown.wait_armor = false
    else shown.wait_downs = false end
end

function C:_verify_render()
    local ok, valid = pcall(verify_cards, self)
    self._render_verified = ok and valid == true
    -- quality split approved 2026-11-10
    self._verify_ok_now = self._render_verified
    return self._render_verified
end

local function read_visible(prim)
    return prim:visible()
end

-- Keep the common footer for card bodies. Above it only the owning
-- column is occupied, or just the painted badge for an isolated bag.
local function header_bounds(card, lc, i, state, boxes, x, y)
    local body = y + (card._bottom_offset or 0)
    local carry, pickup = card._carry_h or 0, card._pickup_h or 0
    local top = body - carry - pickup - (state and lc.state_h or 0)
    if top < body then
        local box = boxes[boxes.count + 1] or {}
        boxes.count = boxes.count + 1
        boxes[boxes.count] = box
        local left, width = x + lc.offsets[i], lc.widths[i]
        local badge = card._carry_badge
        if not state and pickup == 0 and badge and badge.crew_w then
            left, width = left + badge.crew_x, badge.crew_w
        end
        box.x, box.y, box.w, box.h = left, top, width, body - top
    end
    return top, body
end

function C:_occupied_top_offset()
    local top, body_top
    local boxes = self._combat_headers or {}
    self._combat_headers = boxes
    boxes.count = 0
    for i = 1, MAX_CARDS do
        local card = self._cards[i]
        if card and panel_alive(card.root) then
            local ok, visible = pcall(read_visible, card.root)
            if not ok or type(visible) ~= "boolean" then return nil end
            if visible then
                if not panel_alive(card._state_bg) then return nil end
                local header_ok, header = pcall(read_visible, card._state_bg)
                if not header_ok or type(header) ~= "boolean" then return nil end
                local offset, body = header_bounds(card, self._layout_cache, i, header, boxes, 0, 0)
                body_top = body_top and math.min(body_top, body) or body
                top = top and math.min(top, offset) or offset
            end
        end
    end
    return top or 0, body_top or 0, boxes
end

-- Translation from the crew layout space to the combat panel. The shared
-- HUD script need not expose the coordinates of its own workspace parent.
local function sibling_delta(root, panel, rt)
    if not rt or root ~= rt._root_panel then return end
    local surface = kyohud._combat_root or kyohud._panel
    local ox, oy = 0, 0
    if panel ~= surface then
        if panel ~= kyohud._panel or not panel_alive(surface) then return end
        if panel:parent() ~= surface or surface:child("kyohud_transient") ~= panel then return nil, nil, true end
        ox, oy = panel:x(), panel:y()
        panel = surface
    end
    local parent = rt._parent_panel
    if panel_alive(parent) and root:parent() == parent and panel:parent() == parent then
        if parent:child("kyohud_root_panel") ~= root or parent:child(kyohud._combat_name or "kyohud_buff_panel") ~= panel then
            return nil, nil, true
        end
        return root:x() - panel:x() - ox, root:y() - panel:y() - oy
    end
end

local function combat_conflict(self, panel, lc)
    if not panel:visible() then return false end
    local panel_alpha = 1
    if type(panel.alpha) == "function" then
        panel_alpha = panel:alpha() or 1
    end
    if not finite(panel_alpha) then return true end
    if panel_alpha <= 0 then return false end
    local effective_y = self._clearance_y or lc.y
    local occupied_top, body_top, headers = self:_occupied_top_offset()
    if occupied_top == nil then return true end
    local root_top = effective_y + occupied_top
    local root_bottom = effective_y + lc.card_h
    local checked, dx, dy, world_x, world_y
    local function overlaps(p, ox, oy)
        if not panel_alive(p) or not p:visible() then return false end
        if type(p.alpha) == "function" and p:alpha() <= 0 then return false end
        if not checked then
            -- Empty panels do not obstruct anything. For an unrecognized
            -- panel, retain the original independent obstacle checks.
            dx, dy = sibling_delta(self._parent_panel, panel, kyohud.hud.runtime)
            checked = true
        end
        local x, y
        if dx then
            x, y = ox + p:x() - dx, oy + p:y() - dy
        elseif type(p.world_x) == "function" and type(self._parent_panel.world_x) == "function" then
            if not world_x then world_x, world_y = self._parent_panel:world_x(), self._parent_panel:world_y() end
            x, y = p:world_x() - world_x, p:world_y() - world_y
        else
            x, y = panel:x() + ox + p:x(), panel:y() + oy + p:y()
        end
        if not finite(x) or not finite(y) then return true end
        local pw, ph = p:w(), p:h()
        if not finite(pw) or not finite(ph) then return true end
        if pw <= 0 or ph <= 0 then return false end
        local hit = x < lc.x + lc.total_w and x + pw > lc.x
            and y < root_bottom and y + ph > root_top
        if not hit or y + ph > effective_y + body_top then return hit end
        for i = 1, headers.count do
            local box = headers[i]
            local left = lc.x + box.x
            if x < left + box.w and x + pw > left and y + ph > effective_y + box.y then return true end
        end
        return false
    end
    -- Retained surfaces span the screen. Only their painted children
    -- (or the individual card boxes) occupy space, never the canvas.
    local function occupied(surface)
        if not panel_alive(surface) or not surface:visible() or surface:alpha() <= 0 then return false end
        local ox, oy = surface:x(), surface:y()
        for _, child in pairs(surface:children()) do
            if overlaps(child, ox, oy) then return true end
        end
        return false
    end
    if not kyohud._combat_root then
        for _, child in pairs(panel:children()) do
            if overlaps(child, 0, 0) then return true end
        end
        return false
    end
    local function blocked(view)
        return view and view.root == panel and occupied(view.panel)
    end
    if occupied(kyohud._panel) or blocked(kyohud._killfeed_row)
        or blocked(kyohud._heist_score_view) or blocked(kyohud._feed_banner_view)
        or blocked(kyohud._feed_medal_view) then return true end
    local views = kyohud._buff_views
    if views then
        for i = 1, views.count do
            if blocked(views[i]) or blocked(views.timed[i]) then return true end
        end
    end
    return false
end

function C:_combat_conflict()
    local panel, lc = kyohud._combat_root or kyohud._panel, self._layout_cache
    if not lc or not panel_alive(panel) then return false end
    local ok, conflict = pcall(combat_conflict, self, panel, lc)
    return not ok or conflict == true
end

-- The combat panel lays its buff row out against the band these cards had at
-- its last draw. A state header or occupant presented in this very pass leaves
-- that layout one draw late. Let the panel yield once against the current band
-- before concluding; an obstacle that does not yield is still there afterwards.
function C:_settle_combat_layout()
    local KH = kyohud
    if type(KH.draw) ~= "function" or type(KH.ensure_panel) ~= "function" then return false end
    local ready_ok, ready = pcall(KH.ensure_panel, KH, false)
    if not ready_ok or not ready then return false end
    local drawn = pcall(KH.draw, KH)
    return drawn
end

local function origin(p)
    local x, y = 0, 0
    for _ = 1, 8 do
        if not panel_alive(p) then return nil end
        local px, py = p:x(), p:y()
        if not finite(px) or not finite(py) then return nil end
        x, y = x + px, y + py
        local parent = p:parent()
        if not parent then return x, y, p end
        p = parent
    end
end

local function buff_delta(root, panel, rt)
    local dx, dy, invalid = sibling_delta(root, panel, rt)
    if dx or invalid then return dx, dy end
    local px, py, pr = origin(root)
    local bx, by, br = origin(panel)
    if px and bx and pr == br then return px - bx, py - by end
end

local function buff_exclusions(self, panel, rt)
    local dx, dy = buff_delta(self._parent_panel, panel, rt)
    if not finite(dx) or not finite(dy) then return nil end
    local lc = self._layout_cache
    local rows = self._buff_exclusions or {}
    self._buff_exclusions = rows
    local band = rows.band or {}
    rows.band = band
    band.valid, band.count = false, 0
    local band_top, body_top
    for i = 1, MAX_CARDS do
        local row = rows[i] or {}
        rows[i] = row
        row.valid = false
        local card = self._cards[i]
        if self._expected_positions and self._expected_positions[i] and card and card._exp then
            local top, body = header_bounds(card, lc, i, card._exp.state_bg_visible, band, dx + lc.x, dy + lc.y)
            body_top = body_top and math.min(body_top, body) or body
            row.x = dx + lc.x + lc.offsets[i]
            row.y = top
            row.w, row.h = lc.widths[i], dy + lc.y + lc.card_h - top
            row.gap = 12 * lc.card_h / 120
            row.valid = finite(row.x) and finite(row.y) and finite(row.w)
                and finite(row.h) and row.w > 0 and row.h > 0
            if row.valid and (band_top == nil or row.y < band_top) then
                band_top = row.y
            end
        end
    end
    -- Keep the enclosing bounds for score placement and broad-phase checks.
    if band_top ~= nil then
        band.body_y = body_top
        band.x = dx + lc.x
        band.w = lc.total_w
        band.player_left = dx + lc.player_left
        band.y = band_top
        band.h = (dy + lc.y + lc.card_h) - band_top
        band.gap = 12 * lc.card_h / 120
        band.valid = band.w > 0 and band.h > 0
    end
    return rows
end

-- Nominal occupied rectangles, independent of buff-induced visibility fallback.
-- Only three owned cards are considered; never inspect a native subtree.
function C:get_buff_exclusions(panel)
    if not enabled() or not self._mounted or not self._layout_cache
        or not panel_alive(self._root) or not panel_alive(panel) then return nil end
    local rt = kyohud.hud.runtime
    local ok, result = pcall(buff_exclusions, self, panel, rt)
    return ok and result or nil
end

function C:mount(manager)
    if not enabled() then return end
    local mgr = manager or self._manager
    if not mgr then return end
    self._manager = mgr
    local parent = get_runtime_root()
    if not parent then return end
    if self._mounted and self._root and panel_alive(self._root) then
        if self._parent_panel == parent then return end
        self:unmount()
    end
    if self._root and not panel_alive(self._root) then
        self._root = nil
        for i = 1, MAX_CARDS do self._cards[i] = nil end
    end
    local status, existing = safe_call(parent, "child", ROOT_NAME)
    if status == CALL_OK and existing ~= nil and panel_alive(existing) then
        if self._root == existing then
            self._mounted = true
            self._parent_panel = parent
            return
        end
        return
    end
    if status ~= CALL_OK then return end
    local create_status, root = safe_call(parent, "panel", {name = ROOT_NAME})
    if create_status ~= CALL_OK or root == nil then return end
    self._root = root
    self._parent_panel = parent
    self._mounted = true
    self:_create_cards()
    local pw_s, pw = safe_call(parent, "w")
    local ph_s, ph = safe_call(parent, "h")
    if pw_s == CALL_OK and ph_s == CALL_OK and finite(pw) and finite(ph) and pw > 0 and ph > 0 then
        self._layout_cache = self:_compute_layout(pw, ph)
    end
    if self._layout_cache then
        self:_apply_layout()
    else
        safe_call(self._root, "set_visible", false)
    end
end

function C:unmount(manager, rebuilding)
    if self._progress_routes and not rebuilding then self:check_progress(self._last_time, true) end
    if self._pickup_rows then kyohud.hud.pickups:release_crew(self, rebuilding) end
    if not self._mounted and not self._root then return true end
    if self._cards then
        for i = 1, MAX_CARDS do
            local card = self._cards[i]
            if card and type(card.destroy) == "function" then
                pcall(function() card:destroy() end)
            end
            self._cards[i] = nil
        end
    end
    if self._root then
        if panel_alive(self._root) then
            local parent = self._parent_panel
            if parent and panel_alive(parent) then
                local status, child = safe_call(parent, "child", ROOT_NAME)
                if status == CALL_OK and child == self._root then
                    safe_call(parent, "remove", self._root)
                end
            end
        end
        self._root = nil
    end
    self._parent_panel = nil
    self._mounted = false
    self._layout_cache = nil
    self._pixel_mapping = nil
    self._native_coverage = nil
    self._has_bot_clock = nil
    self._recharges = nil
    self._buff_exclusions = nil
    self._presentation_slots = nil
    self._expected_positions = nil
    self._render_verified = false
    self._clearance_y = nil
    return true
end

function C:refresh_settings(manager)
    if enabled() then
        if not self._mounted or not self._root or not panel_alive(self._root) then
            self:mount(manager)
            return
        end
        self:_refresh_pixel_mapping()
        local parent = self._parent_panel
        if parent and panel_alive(parent) then
            local pw_s, pw = safe_call(parent, "w")
            local ph_s, ph = safe_call(parent, "h")
            if pw_s == CALL_OK and ph_s == CALL_OK and finite(pw) and finite(ph) and pw > 0 and ph > 0 then
                self._layout_cache = self:_compute_layout(pw, ph)
            else
                self._layout_cache = nil
            end
        end
        if self._layout_cache then
            self:_apply_layout()
            self._last_present_time = nil
            self._last_poll_time = nil
            self:update(manager or self._manager, self._last_time or 0, 0)
        else
            safe_call(self._root, "set_visible", false)
        end
    else
        if self._mounted or self._root then
            self:unmount()
        end
    end
end

function C:on_heist_start(manager)
    self._progress_routes = nil
    self._recharges = nil
    self._manager = manager or self._manager
    self._last_poll_time = nil
    self._last_present_time = nil
end

function C:update(manager, t, dt)
    -- quality split approved 2026-11-10
    self._update_ran_now = false
    self._verify_ok_now = false
    if not finite(t) then return end
    if manager and self._manager and manager ~= self._manager then return end
    self._last_time = t
    if not enabled() then
        if self._mounted or self._root then
            self:unmount()
        end
        return
    end
    if self._mounted and self._root and not panel_alive(self._root) then
        self._root = nil
        self._mounted = false
        self._layout_cache = nil
        self._render_verified = false
        for i = 1, MAX_CARDS do self._cards[i] = nil end
    end
    if not self._mounted then
        self:mount(manager or self._manager)
    end
    if not self._mounted or not self._root then return end
    local mgr = manager or self._manager
    local actors = kyohud.hud.actors
    local poll = self._last_poll_time == nil or t < self._last_poll_time or (t - self._last_poll_time) >= CREW_POLL_INTERVAL
    -- Poll frames must never be consumed by the presentation throttle, else conflict stays stale.
    if not poll and self._last_present_time ~= nil and t >= self._last_present_time and (t - self._last_present_time) < PRESENT_INTERVAL then
        -- The first native digits arrive on a coroutine resume, not at
        -- start_timer. Repaint only when the chosen display changes.
        if self._has_bot_clock and self._render_verified then
            for i = 1, MAX_CARDS do
                local card = self._cards[i]
                local actor = card and card._presented_actor
                if actor and actor.bot_seconds and actor.bot_native_timer ~= self:_use_bot_clock(actor) then
                    local src = actors._crew_entries[i]
                    if src then self:on_bot_signal(mgr, actor.slot, src._unit) end
                end
            end
        end
        return
    end
    local rt = kyohud.hud.runtime
    if actors and (poll or (mgr ~= nil and (actors._crew_human_add_manager == mgr
        or actors._crew_order_manager == mgr))) and type(actors.refresh_crew) == "function" then
        actors:refresh_crew(mgr, t, not poll)
        if poll then
            self._last_poll_time = t
        end
    end
    self._last_present_time = t
    -- quality split approved 2026-11-10: main block ran, not a throttle return.
    self._update_ran_now = true
    local snap = nil
    if actors and type(actors.get_crew_snapshot) == "function" then
        snap = actors:get_crew_snapshot()
    end
    if poll then
        self:_create_cards()
        self._clearance_y = nil
    end
    -- A poll can clear an existing conflict. Otherwise do not paint a hidden card.
    if poll or (not self._conflict and self._layout_cache) then
        self:_apply_layout()
        local aok, alpha_now = safe_call(self._root, "alpha")
        if aok ~= CALL_OK or alpha_now ~= 1 then
            safe_call(self._root, "set_alpha", 1)
        end
        if rt and type(rt._sync_crew_perkdeck) == "function" then
            rt:_sync_crew_perkdeck(mgr, t, snap)
        end
        self:_present_cards(snap, t)
    end
    if poll then
        self._conflict = self:_combat_conflict()
        if self._conflict and self:_settle_combat_layout() then
            self._conflict = self:_combat_conflict()
        end
    end
    if self._conflict then
        safe_call(self._root, "set_visible", false)
        self._render_verified = false
        if self._pickup_rows then kyohud.hud.pickups:release_crew(self) end
        return
    end
    if not self._layout_cache then
        safe_call(self._root, "set_visible", false)
        if self._pickup_rows then kyohud.hud.pickups:release_crew(self) end
        return
    end
    local verifier = self._verify_render
    if not verifier(self) then
        if self._root and panel_alive(self._root) then
            safe_call(self._root, "set_visible", false)
            self:_apply_layout()
            if snap then
                self:_present_cards(snap, t)
            end
            verifier = self._verify_render
            if not verifier(self) then
                safe_call(self._root, "set_visible", false)
                if self._pickup_rows then kyohud.hud.pickups:release_crew(self) end
                return
            end
        else
            if self._pickup_rows then kyohud.hud.pickups:release_crew(self) end
            return
        end
    end
    if self._pickup_rows then kyohud.hud.pickups:sync_crew(self) end
    return {
        module = self,
        root = self._root,
        manager = self._manager,
        verifier = verifier,
        ok = true,
    }
end

function C:destroy(manager)
    if manager and self._manager and manager ~= self._manager then
        return
    end
    self._pickup_rows = nil -- final teardown: no widget reads or replay
    self._progress_routes = nil
    self:unmount()
end
