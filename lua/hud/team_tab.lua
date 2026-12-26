-- The game still owns its Tab factory, input, showing flag and updater. Route only
-- the presentation on an ordinary desktop instance, before stock starts its slide.
local path, KH = ModPath, kyohud

-- SuperBLT executes these chunks but need not forward their return values.
local data, layout, View
local function load_parts()
    dofile(path .. "lua/hud/team_tab_layout.lua")
    layout = KH.team_tab_layout
    if type(layout) ~= "function" then return "team_tab_layout.lua: missing builder" end

    dofile(path .. "lua/hud/team_tab_view.lua")
    View = KH.team_tab_view
    if type(View) ~= "table" or type(View.create) ~= "function" then return "team_tab_view.lua: missing create" end

    -- The data provider registers a receiver, so load it only after the presentation is available.
    dofile(path .. "lua/hud/team_tab_data.lua")
    data = KH.team_tab_data
    if type(data) ~= "table" or type(data.open) ~= "function" or type(data.rows) ~= "function"
        or type(data.close) ~= "function" or type(data.reset) ~= "function" then
        return "team_tab_data.lua: incomplete provider"
    end
end
local loaded, failure = pcall(load_parts)
if not loaded or failure then
    log("[KyoHUD] Keeping native Tab: " .. tostring(failure))
    return -- Never arm a screen or install a teardown hook with incomplete modules.
end

local NAME = "kyohud_team_tab"
local active, opening, armed
local routes = {}

function KH:team_tab_hides_cards()
    return active and active.hud == managers.hud
end

-- Cards share their canvas with buffs and the heist total. Repaint on the two
-- visibility edges instead of hiding that canvas or changing a saved setting.
local function repaint_cards(hud)
    if hud ~= managers.hud or not (KH.settings and KH.settings.enable_killfeed and KH._panel
        and #KH._kills > 0) then return true end
    local ok, err = pcall(KH.draw, KH)
    if not ok then log("[KyoHUD] Team Tab card redraw failed: " .. tostring(err)) end
    return ok
end

local function supported(screen)
    if _G.IS_VR then return false end
    if not KH.settings or KH.settings.enable_team_tab ~= true then return false end
    if not managers.job:has_active_job() then return false end
    if managers.job:current_job_id() == "safehouse" then return false end
    local holdout = getmetatable(screen) == HUDStatsScreenSkirmish
    if holdout ~= (managers.skirmish:is_skirmish() == true) then return false end
    if managers.crime_spree:is_active() then return false end
    if managers.mutators:are_mutators_active() then return false end
    return true
end

local function remove_owned(a)
    if alive(a.parent) and alive(a.root) and a.parent:child(NAME) == a.root then
        a.root:hide()
        a.parent:remove(a.root)
    end
end

local function detach(a)
    for key, fn in pairs(routes) do
        if rawget(a.screen, key) == fn then a.screen[key] = nil end
    end
end

local function retire(destroying)
    local a = active
    if not a then return end
    active = nil
    detach(a)
    data:close(a.hud)
    if not destroying then
        pcall(remove_owned, a)
        repaint_cards(a.hud)
    end
end

local function visible_panel(p)
    if not alive(p) or not p:visible() then return false end
    return p:alpha() > 0
end

-- During mask-off the player-info fullscreen can be hidden although the stats
-- overlay still mounts; lock a workspace parent for the whole press instead.
local function workspace_ready(a)
    local ws = a.workspace
    if not ws or ws ~= a.hud._workspace then return false end
    if a.hud._disabled or (_G.Global and _G.Global.hud_disabled) then return false end
    if not alive(ws) then return false end
    if not ws:visible() then return false end
    return true
end

local function build(a)
    local screen, hud = a.screen, a.hud
    if not supported(screen) then return end
    if hud ~= managers.hud then return false end
    if hud._hud_statsscreen ~= screen then return false end
    local native = hud:script(hud.STATS_SCREEN_FULLSCREEN)
    if not native or native.panel ~= screen._panel then return false end
    -- Following a stock press, let its close animation finish before switching.
    if native.panel:visible() and (screen._left:right() > 0 and screen._left:alpha() > 0
        or screen._right:left() < native.panel:w() and screen._right:alpha() > 0) then return false end
    local parent
    local state = managers.player and managers.player.current_state and managers.player:current_state()
    if state == "mask_off" then
        a.workspace = hud._workspace
        if not workspace_ready(a) then return false end
        parent = a.workspace:panel()
        if native.panel:parent() ~= parent then return false end
    else
        parent = hud:script(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2).panel
    end
    if not visible_panel(parent) then return end
    if parent:child(NAME) then return false end
    a.parent = parent
    a.root = parent:panel({name = NAME, w = parent:w(), h = parent:h(), layer = 55, visible = false})
    if not alive(a.root) or parent:child(NAME) ~= a.root then return false end
    data:open(hud)
    a.view = View.create(a.root, hud, data, layout)
    if not a.view then return false end
    a.root:show()
    return visible_panel(a.root)
end

local function panel_size(p)
    local read = p.size
    if type(read) == "function" then return read(p) end
    return p:w(), p:h()
end

local function refresh(a, method, t, dt)
    if not KH.settings.enable_team_tab then return false end
    if a.workspace then
        if not workspace_ready(a) then return false end
        if a.workspace:panel() ~= a.parent then return false end
    end
    if not visible_panel(a.parent) then return false end
    if a.parent:child(NAME) ~= a.root then return false end
    if not visible_panel(a.root) then return false end
    local w, h = panel_size(a.root)
    local pw, ph = panel_size(a.parent)
    if not (w and h and w > 0 and h > 0 and w == pw and h == ph) then return false end
    if method == "loot_value_updated" then return a.view:refresh_loot(), true end
    if method == "on_ext_inventory_changed" then
        a.view.roster.force = true
        if not a.view:refresh_loot() then return false, true end
    end
    return a.view:update(t, dt)
end

-- A HUD overriding the stock presentation owns it. Do not bypass BLT hooks or
-- a foreign replacement, even if it happens to leave the same native children.
local function native_methods(screen)
    local class = getmetatable(screen)
    local holdout = HUDStatsScreenSkirmish and class == HUDStatsScreenSkirmish
    if not HUDStatsScreen or (class ~= HUDStatsScreen and not holdout) then return nil end
    if holdout and class.super ~= HUDStatsScreen then return nil end
    if not debug or not debug.getinfo then return nil end
    local original = {}
    for _, key in ipairs({"init", "show", "hide", "update", "loot_value_updated", "on_ext_inventory_changed", "recreate_left",
        "recreate_right", "_create_tracked_list", "_animate_show_stats_left_panel", "_animate_hide_stats_left_panel"}) do
        local fn = screen[key]
        if rawget(screen,key) then return nil end
        if type(fn) ~= "function" then return nil end
        local info = debug.getinfo(fn, "S")
        local src = info and info.source and info.source:lower():gsub("\\", "/"):gsub("%.lua$", "") or ""
        local source = holdout and key == "recreate_left" and "hudstatsscreenskirmish" or "newhudstatsscreen"
        if not src:match("lib/managers/hud/" .. source .. "$") or src:find("/mods/",1,true) then
            return nil
        end
        original[key] = fn
    end
    return original
end

local function disarm()
    if armed then detach(armed); armed = nil end
end

-- No instance methods survive the release. A later BLT hook or HUD class change
-- must be visible to the next press, including when the option has been disabled.
function routes:show(...)
    if active and active.screen == self then return end
    local a = armed
    if not a or a.screen ~= self then return getmetatable(self).show(self, ...) end
    disarm()
    local built, shown = pcall(build, a)
    if built and shown then
        active = a
        if repaint_cards(a.hud) then
            for key, fn in pairs(routes) do self[key] = fn end
        else
            active = nil
        end
    end
    if active ~= a then
        data:close(a.hud)
        pcall(remove_owned, a)
    end
    if active ~= a then return self:show(...) end
end

function routes:hide(...)
    if not active or active.screen ~= self then return getmetatable(self).hide(self, ...) end
    retire()
end

local function same_writers(a)
    if a.class ~= getmetatable(a.screen) or a.class ~= HUDStatsScreen and a.class ~= HUDStatsScreenSkirmish then return false end
    for key, fn in pairs(a.original) do
        if a.class[key] ~= fn then return false end
        if rawget(a.screen, key) ~= routes[key] then return false end
    end
    return true
end

for _, key in ipairs({"update", "loot_value_updated", "on_ext_inventory_changed"}) do
    routes[key] = function(self, ...)
        local a = active
        if not a or a.screen ~= self then return getmetatable(self)[key](self, ...) end
        local updated, kept, refreshed = pcall(refresh, a, key, ...)
        if updated and kept and (not refreshed or same_writers(a)) then return end
        -- Re-open from authoritative sources once, not by replaying input or loot.
        retire()
        return self:show()
    end
end

local function arm(hud)
    local screen = hud._hud_statsscreen
    if not screen or active or (armed and armed.screen == screen) then return end
    disarm()
    local ok, original = pcall(native_methods, screen)
    if ok and original then
        armed = {hud = hud, screen = screen, class = getmetatable(screen), original = original}
        screen.show = routes.show
    end
end

-- The screen routes are detached between presses. Invalidate even when
-- the next notification has the same bag count and cash value.
local function rewards_changed(hud)
    if hud == managers.hud then data.payout, data.estimate = nil, nil end
end
for _, key in ipairs({"loot_value_updated", "on_ext_inventory_changed"}) do
    if type(HUDManager[key]) == "function" then
        Hooks:PreHook(HUDManager, key, "KyoHUD_TabReward_" .. key, rewards_changed)
    end
end

Hooks:PreHook(HUDManager, "show_stats_screen", "KyoHUD_ArmTeamTab", function(hud)
    if KH.settings and KH.settings.enable_team_tab then
        opening = hud
        arm(hud)
    end
end)
Hooks:PostHook(HUDManager, "_setup_stats_screen", "KyoHUD_BindTeamTab", function(hud)
    if active and active.hud == hud and hud._hud_statsscreen ~= active.screen then
        -- Resolution changes reconstruct the native instance, but not the updater
        -- closure bound to its predecessor. Let this hold finish on the new one.
        retire()
        local current = hud._hud_statsscreen
        if current and hud:showing_stats_screen() then
            current:show()
            hud:add_updator("_hud_statsscreen", callback(current, current, "update"))
        end
    elseif opening == hud then arm(hud) end -- cold press: the GUI factory just ran
end)
Hooks:PostHook(HUDManager, "show_stats_screen", "KyoHUD_DisarmTeamTab", function(hud)
    if opening == hud then
        disarm(); opening = nil
    end
end)
Hooks:PostHook(HUDManager, "hide_stats_screen", "KyoHUD_CloseTeamTab", function(hud)
    if active and active.hud == hud then retire() end
end)
if HUDManager.destroy then
    Hooks:PreHook(HUDManager, "destroy", "KyoHUD_RetireTeamTab", function(hud)
        -- The HUD manager owns destruction of its entire tree. No Diesel calls here.
        if active and active.hud == hud then retire(true) end
        if opening == hud then disarm(); opening = nil end
        data:reset(hud)
    end)
end
