-- ky_options.lua — BLT Menu + settings save/load
-- Declarative JSON structure for the main menu and buff submenus.

if not kyohud then kyohud = Kyosh1roHUD or {} end
Kyosh1roHUD = kyohud
local KH = kyohud
local MY_MOD_PATH = ModPath
local KILLFEED_OFFSET_MIN = 128
local KILLFEED_OFFSET_MAX = 291
local menu_controls, menu_parents = {}, {}

-- Follow enabled_by through nested settings without changing saved choices.
-- A malformed cycle must not hang the menu.
local function menu_enabled(item)
    local remaining = #menu_controls + 1
    while item and item.enabled_by do
        local key = item.enabled_by
        if remaining == 0 or KH.settings[key] == false then return false end
        if item.enabled_value ~= nil and KH.settings[key] ~= item.enabled_value then return false end
        item, remaining = menu_parents[key], remaining - 1
    end
    return true
end

local function menu_value(item)
    local value = item.default_value
    if item.value and KH.settings[item.value] ~= nil then value = KH.settings[item.value] end
    if item.type == "slider" and item.display_multiplier then value = value * item.display_multiplier end
    return value
end

local function refresh_menu(reset)
    for _, binding in ipairs(menu_controls) do
        local item, control = binding.item, binding.control
        if reset and item.value and control.set_value then
            local value = menu_value(item)
            if item.type == "toggle" then value = value and "on" or "off" end
            control:set_value(value)
        end
        if item.enabled_by and control.set_enabled then
            local enabled = menu_enabled(item)
            if binding.enabled ~= enabled then
                control:set_enabled(enabled)
                binding.enabled = enabled
            end
        end
    end
end

-- ═══════════════════════════════════════════════════
-- 1) Default settings & persistence
-- ═══════════════════════════════════════════════════
KH._settings_path = SavePath .. "kyohud_settings.json"
KH._legacy_settings_path = SavePath .. "kyosh1ro_hud_settings.json"

KH._defaults = {
    language        = 1,
    enable_killfeed = true,
    killfeed_mode   = 2, -- 1: horizontal cards, 2: dynamic summary
    killfeed_size   = 3,
    combat_style    = 2, -- 1: Classic, 2: Facets
    enable_buffs    = true,
    circle_radius   = 250,
    buff_position_x = 50,
    buff_position_y = 83,
    score_position_x = 100,
    score_position_y = 75,
    show_total_score = true,
    show_best_streak = true,
    opacity         = 0.9,
    icon_size       = 32,
    -- Individual buff toggles (Cerveau/Mastermind)
    forced_friendship = true,
    aggressive_reload_aced = true,
    hostage_taker = false,
    inspire = true,
    painkiller = false,
    partner_in_crime = false,
    quick_fix = false,
    uppers = true,
    inspire_debuff = true,
    inspire_revive_debuff = true,
    -- Individual buff toggles (Exécuteur/Enforcer)
    bulletproof = true,
    bullet_storm = true,
    die_hard = false,
    overkill = false,
    underdog = false,
    bullseye_debuff = true,
    -- Individual buff toggles (Technicien/Technician)
    lock_n_load = true,
    -- Individual buff toggles (Fantôme/Ghost)
    dire_need = true,
    second_wind = true,
    sixth_sense = true,
    unseen_strike = true,
    -- Individual buff toggles (Fugitif/Fugitive)
    berserker = true,
    bloodthirst_basic = false,
    bloodthirst_aced = true,
    desperado = true,
    frenzy = false,
    messiah = true,
    running_from_death = true,
    swan_song = false,
    trigger_happy = false,
    up_you_go = false,
    -- Composite buff toggles
    damage_increase = true,
    damage_reduction = true,
    total_dodge_chance = true,
    melee_damage_increase = true,
    passive_health_regen = true,
    enable_hud_foundation = false,
    enable_interaction_bar = true,
    enable_wide_chat = false,
    enable_subtitles = true,
    subtitle_size = 20,
    subtitle_offset = 0,
    subtitle_opacity = 80,
    subtitle_shadow = true,
    enable_suspicion = true,
    suspicion_percent = true,
    enable_player = false,
    enable_weapons = false,
    enable_equipment = false,
    enable_crew = false,
    enable_team_tab = false,
    player_value_mode = 1,
    hud_scale = 1,
    enable_mission = false,
    enable_objectives = false,
    objectives_visible_limit = 1,
    enable_assault = false,
    enable_alerts = false,
}

local HUD_DEFAULT_LAYOUTS = {
    {
        id = "void_ui",
        mod_name = "Void UI",
        values = {
            circle_radius   = 280,
            buff_position_x = 50,
            buff_position_y = 98,
        },
    },
    {
        id = "vanillahud_plus",
        mod_name = "VanillaHUDPlus",
        values = {
            -- VanillaHUD+ centers its list at H - 125 px on its 1280 x 720 panel.
            buff_position_x = 50,
            buff_position_y = 83,
        },
    },
}

local function is_blt_mod_enabled(name)
    if not (BLT and BLT.Mods and BLT.Mods.GetModByName) then
        return false
    end

    local found_ok, mod = pcall(function()
        return BLT.Mods:GetModByName(name)
    end)
    if not found_ok or not mod or not mod.IsEnabled then
        return false
    end

    local enabled_ok, enabled = pcall(function()
        return mod:IsEnabled()
    end)
    return enabled_ok and enabled == true
end

KH._default_layout_profile = "standard"
for _, profile in ipairs(HUD_DEFAULT_LAYOUTS) do
    if is_blt_mod_enabled(profile.mod_name) then
        for key, value in pairs(profile.values) do
            KH._defaults[key] = value
        end
        KH._default_layout_profile = profile.id
        break
    end
end

if not KH.settings then
    KH.settings = {}
    for k, v in pairs(KH._defaults) do KH.settings[k] = v end
end
KH.settings.buff_categories = nil
KH.settings.buff_toggles = nil

function KH.Save()
    local encoded_ok, encoded = pcall(json.encode, KH.settings)
    if not encoded_ok or type(encoded) ~= "string" then return false end

    local temp_path = KH._settings_path .. ".tmp"
    local f = io.open(temp_path, "w")
    if not f then return false end

    local write_ok, write_result = pcall(f.write, f, encoded)
    local close_ok, close_result = pcall(f.close, f)
    if not write_ok or not write_result or not close_ok or not close_result then
        os.remove(temp_path)
        return false
    end

    -- os.rename replaces atomically where supported. On Windows, preserve the
    -- current save through a backup while replacing an existing destination.
    if os.rename(temp_path, KH._settings_path) then return true end

    local backup_path = KH._settings_path .. ".bak"
    os.remove(backup_path)
    if not os.rename(KH._settings_path, backup_path) then
        os.remove(temp_path)
        return false
    end
    if not os.rename(temp_path, KH._settings_path) then
        os.rename(backup_path, KH._settings_path)
        os.remove(temp_path)
        return false
    end

    os.remove(backup_path)
    return true
end

local function combat_choice(key, value)
    if value == 1 or value == 2 then return value end
    return KH._defaults[key]
end

local overlay_limits = {
    subtitle_size = {18, 30}, subtitle_offset = {-40, 80}, subtitle_opacity = {0, 100}
}

local function overlay_number(key, value)
    local bounds = overlay_limits[key]
    if type(value) ~= "number" or value ~= value or math.abs(value) == math.huge then
        return KH._defaults[key]
    end
    return math.max(bounds[1], math.min(bounds[2], math.floor(value + 0.5)))
end

-- Choice 1 is automatic. Keep legacy EN/FR indices and reject invalid saves
-- rather than silently selecting the last language in the menu.
local function language_choice(value)
    local n = tonumber(value)
    if n and n >= 1 and n <= 14 and n == math.floor(n) then return n end
    return KH._defaults.language
end

function KH.Load()
    local f = io.open(KH._settings_path, "r")
    local loaded_legacy_settings = false
    if not f then
        local backup_path = KH._settings_path .. ".bak"
        os.rename(backup_path, KH._settings_path)
        f = io.open(KH._settings_path, "r") or io.open(backup_path, "r")
    end
    if not f then
        f = io.open(KH._legacy_settings_path, "r")
        loaded_legacy_settings = f ~= nil
    end
    if f then
        local raw = f:read("*all"); f:close()
        local ok, data = pcall(json.decode, raw)
        if ok and type(data) == "table" then
            -- NO `x and y or z` here: it returns the default when the saved value is `false`
            for k, dv in pairs(KH._defaults) do
                if data[k] ~= nil then
                    KH.settings[k] = data[k]
                else
                    KH.settings[k] = dv
                end
            end

            local saved_language = KH.settings.language
            KH.settings.language = language_choice(saved_language)
            for key in pairs(overlay_limits) do
                KH.settings[key] = overlay_number(key, KH.settings[key])
            end
            for _, key in ipairs({"enable_wide_chat", "enable_subtitles", "subtitle_shadow", "enable_suspicion", "suspicion_percent"}) do
                if type(KH.settings[key]) ~= "boolean" then KH.settings[key] = KH._defaults[key] end
            end

            -- Older saves keep their look and horizontal cards independently.
            -- Only a missing key implies Classic; malformed choices use the default.
            -- Include backup/legacy imports without rewriting a healthy save on load.
            for _, key in ipairs({"combat_style", "killfeed_mode"}) do
                if data[key] == nil then
                    KH.settings[key] = 1
                else
                    KH.settings[key] = combat_choice(key, data[key])
                end
            end

            -- The old range 100-500 was visually bounded to 70-160 px.
            -- 128-291 covers the same useful area without retaining an inert portion.
            local saved_radius = KH.settings.circle_radius
            local normalized_radius = math.max(
                KILLFEED_OFFSET_MIN,
                math.min(
                    KILLFEED_OFFSET_MAX,
                    math.floor(tonumber(saved_radius) or KH._defaults.circle_radius)
                )
            )
            KH.settings.circle_radius = normalized_radius

            local saved_scale = KH.settings.hud_scale
            local normalized_scale = saved_scale
            if type(saved_scale) ~= "number" or saved_scale ~= saved_scale
                    or saved_scale == math.huge or saved_scale == -math.huge then
                normalized_scale = KH._defaults.hud_scale
            else
                normalized_scale = math.max(0.95, math.min(1.05, saved_scale))
            end
            KH.settings.hud_scale = normalized_scale

            local saved_limit = KH.settings.objectives_visible_limit
            local normalized_limit = saved_limit
            if type(saved_limit) ~= "number" or saved_limit ~= saved_limit
                    or saved_limit == math.huge or saved_limit == -math.huge then
                normalized_limit = KH._defaults.objectives_visible_limit
            else
                normalized_limit = math.max(1, math.min(3, math.floor(saved_limit)))
            end
            KH.settings.objectives_visible_limit = normalized_limit

            local saved_mode = KH.settings.player_value_mode
            local normalized_mode = 1
            if type(saved_mode) == "number" and saved_mode == saved_mode
                    and saved_mode ~= math.huge and saved_mode ~= -math.huge
                    and (saved_mode == 1 or saved_mode == 2) then
                normalized_mode = saved_mode
            end
            KH.settings.player_value_mode = normalized_mode

            if loaded_legacy_settings or data.buff_duration ~= nil
                    or data.buff_categories ~= nil or data.buff_toggles ~= nil
                    or saved_language ~= KH.settings.language
                    or saved_radius ~= normalized_radius
                    or saved_scale ~= normalized_scale
                    or saved_limit ~= normalized_limit
                    or saved_mode ~= normalized_mode then
                KH.Save()
            end
        end
    end
end
KH.Load()

function KH.ResetDefaults()
    for k, v in pairs(KH._defaults) do KH.settings[k] = v end
    KH.settings.buff_categories = nil
    KH.settings.buff_toggles = nil
    KH.Save()
    refresh_menu(true)
    if KH.RefreshHUD then KH:RefreshHUD() end
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
    if managers and managers.hud and kyohud.hud and kyohud.hud.mission and kyohud.hud.mission.refresh_settings then
        kyohud.hud.mission:refresh_settings(managers.hud)
    end
end

-- ═══════════════════════════════════════════════════
-- 2) Callbacks BLT
-- ═══════════════════════════════════════════════════
local function make_toggle_cb(key)
    return function(self, item)
        KH.settings[key] = (item:value() == "on")
        KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
    end
end
local function make_slider_cb(key, is_int)
    return function(self, item)
        local v = tonumber(item:value()) or KH._defaults[key]
        KH.settings[key] = is_int and math.floor(v) or v
        KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
    end
end

MenuCallbackHandler.KY_ToggleKillfeed = function(self, item)
    KH.settings.enable_killfeed = (item:value() == "on")
    refresh_menu()
    KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_SetKillfeedMode = function(self, item)
    KH.settings.killfeed_mode = combat_choice("killfeed_mode", tonumber(item:value()))
    refresh_menu()
    KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_ToggleTeamTab = function(self, item)
    KH.settings.enable_team_tab = (item:value() == "on")
    KH.Save()
end
MenuCallbackHandler.KY_ToggleTotalScore = function(self, item)
    KH.settings.show_total_score = (item:value() == "on")
    refresh_menu()
    KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_ToggleBestStreak = make_toggle_cb("show_best_streak")
MenuCallbackHandler.KY_SetCombatStyle = function(self, item)
    KH.settings.combat_style = combat_choice("combat_style", tonumber(item:value()))
    KH.Save()
    if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_SetLanguage = function(self, item)
    KH.settings.language = language_choice(item:value())
    KH.Save()
end
MenuCallbackHandler.KY_SetKillfeedSize = function(self, item)
    local value = math.floor(tonumber(item:value()) or KH._defaults.killfeed_size)
    KH.settings.killfeed_size = math.max(1, math.min(5, value))

    if type(KH._kills) == "table" then
        while #KH._kills > KH.settings.killfeed_size do
            table.remove(KH._kills, 1)
        end
    end

    KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_ToggleBuffs = function(self, item)
    KH.settings.enable_buffs = (item:value() == "on")
    refresh_menu()
    KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_SetRadius      = make_slider_cb("circle_radius", true)
MenuCallbackHandler.KY_SetBuffPositionX = make_slider_cb("buff_position_x", true)
MenuCallbackHandler.KY_SetBuffPositionY = make_slider_cb("buff_position_y", true)
MenuCallbackHandler.KY_SetScorePositionX = make_slider_cb("score_position_x", true)
MenuCallbackHandler.KY_SetScorePositionY = make_slider_cb("score_position_y", true)
MenuCallbackHandler.KY_SetOpacity     = function(self, item)
    local percent = math.floor(tonumber(item:value()) or (KH._defaults.opacity * 100))
    KH.settings.opacity = math.max(10, math.min(100, percent)) / 100
    KH.Save(); if KH.RefreshHUD then KH:RefreshHUD() end
end
MenuCallbackHandler.KY_SetIconSize    = make_slider_cb("icon_size", true)
MenuCallbackHandler.KY_ResetDefaults  = function() KH.ResetDefaults() end
MenuCallbackHandler.KY_BackCallback   = function() end

MenuCallbackHandler.KY_ToggleHudFoundation = function(self, item)
    KH.settings.enable_hud_foundation = (item:value() == "on")
    refresh_menu()
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleInteractionBar = function(self, item)
    KH.settings.enable_interaction_bar = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and KH.hud and KH.hud.runtime then
        KH.hud.runtime:refresh_settings(managers.hud)
    end
end

local function overlay_callback(key)
    return function(self, item)
        if overlay_limits[key] then
            KH.settings[key] = overlay_number(key, tonumber(item:value()))
        else
            KH.settings[key] = item:value() == "on"
            if key == "enable_subtitles" or key == "enable_suspicion" then refresh_menu() end
        end
        KH.Save()
        local runtime = KH.hud and KH.hud.runtime
        if managers and managers.hud and runtime and runtime.refresh_settings then
            runtime:refresh_settings(managers.hud)
        end
    end
end

MenuCallbackHandler.KY_ToggleWideChat = overlay_callback("enable_wide_chat")
MenuCallbackHandler.KY_ToggleSubtitles = overlay_callback("enable_subtitles")
MenuCallbackHandler.KY_SetSubtitleSize = overlay_callback("subtitle_size")
MenuCallbackHandler.KY_SetSubtitleOffset = overlay_callback("subtitle_offset")
MenuCallbackHandler.KY_SetSubtitleOpacity = overlay_callback("subtitle_opacity")
MenuCallbackHandler.KY_ToggleSubtitleShadow = overlay_callback("subtitle_shadow")
MenuCallbackHandler.KY_ToggleSuspicion = overlay_callback("enable_suspicion")
MenuCallbackHandler.KY_ToggleSuspicionPercent = overlay_callback("suspicion_percent")

MenuCallbackHandler.KY_TogglePlayer = function(self, item)
    KH.settings.enable_player = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleWeapons = function(self, item)
    KH.settings.enable_weapons = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleEquipment = function(self, item)
    KH.settings.enable_equipment = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleCrew = function(self, item)
    KH.settings.enable_crew = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_SetPlayerValueMode = function(self, item)
    local v = tonumber(item:value())
    if v ~= 1 and v ~= 2 then
        v = KH._defaults.player_value_mode
    end
    KH.settings.player_value_mode = v
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleMission = function(self, item)
    KH.settings.enable_mission = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
    if managers and managers.hud and kyohud.hud and kyohud.hud.mission and kyohud.hud.mission.refresh_settings then
        kyohud.hud.mission:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleObjectives = function(self, item)
    KH.settings.enable_objectives = (item:value() == "on")
    refresh_menu()
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleAssault = function(self, item)
    KH.settings.enable_assault = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_ToggleAlerts = function(self, item)
    KH.settings.enable_alerts = (item:value() == "on")
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_SetHudScale = function(self, item)
    local v = tonumber(item:value()) or KH._defaults.hud_scale
    if type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge then
        v = math.max(0.95, math.min(1.05, v))
    else
        v = KH._defaults.hud_scale
    end
    KH.settings.hud_scale = v
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

MenuCallbackHandler.KY_SetObjectivesVisibleLimit = function(self, item)
    local v = tonumber(item:value())
    if type(v) ~= "number" or v ~= v or v == math.huge or v == -math.huge then
        v = KH._defaults.objectives_visible_limit
    else
        v = math.max(1, math.min(3, math.floor(v)))
    end
    KH.settings.objectives_visible_limit = v
    KH.Save()
    if managers and managers.hud and kyohud.hud and kyohud.hud.runtime and kyohud.hud.runtime.refresh_settings then
        kyohud.hud.runtime:refresh_settings(managers.hud)
    end
end

-- Buff toggle callbacks. Each one sets KH.settings[buff_id] explicitly,
-- preserving false, then saves and optionally refreshes the HUD.
local BUFF_TOGGLE_IDS = {
    -- Cerveau (Mastermind)
    "forced_friendship", "aggressive_reload_aced",
    "hostage_taker", "inspire", "painkiller",
    "partner_in_crime", "quick_fix", "uppers", "inspire_debuff",
    "inspire_revive_debuff",
    -- Exécuteur (Enforcer)
    "bulletproof", "bullet_storm", "die_hard", "overkill", "underdog",
    "bullseye_debuff",
    -- Technicien (Technician)
    "lock_n_load",
    -- Fantôme (Ghost)
    "dire_need", "second_wind", "sixth_sense",
    "unseen_strike",
    -- Fugitif (Fugitive)
    "berserker", "bloodthirst_basic", "bloodthirst_aced", "desperado",
    "frenzy", "messiah", "running_from_death", "swan_song",
    "trigger_happy", "up_you_go",
    -- Composites
    "damage_increase", "damage_reduction", "total_dodge_chance",
    "melee_damage_increase", "passive_health_regen",
}
KH._BUFF_TOGGLE_IDS = BUFF_TOGGLE_IDS
KH._BUFF_TOGGLE_SET = {}

for _, buff_id in ipairs(BUFF_TOGGLE_IDS) do
    KH._BUFF_TOGGLE_SET[buff_id] = true
    local callback_name = "KY_ToggleBuff_" .. buff_id
    MenuCallbackHandler[callback_name] = make_toggle_cb(buff_id)
end

local function load_menu_definition(filename)
    local path = MY_MOD_PATH .. "menu/" .. filename
    local file = io.open(path, "r")
    if not file then
        log("[KyoHUD] Unable to open menu definition: " .. tostring(path))
        return nil
    end

    local raw = file:read("*all")
    file:close()

    local ok, content = pcall(json.decode, raw)
    if not ok or type(content) ~= "table" then
        log("[KyoHUD] Invalid menu JSON " .. tostring(path) .. ": " .. tostring(content))
        return nil
    end
    if type(content.menu_id) ~= "string" or type(content.items) ~= "table" then
        log("[KyoHUD] Incomplete menu definition: " .. tostring(path))
        return nil
    end
    return content
end

local MAIN_MENU_DEFINITION = load_menu_definition("menu.json")
local MENU_ID = MAIN_MENU_DEFINITION and MAIN_MENU_DEFINITION.menu_id or "kyohud_options"

-- ═══════════════════════════════════════════════════
-- Sub-menus: Configure Buffs and its category submenus
-- ═══════════════════════════════════════════════════
local BUFFS_MENU_DEFINITION = load_menu_definition("buffs.json")
local BUFFS_MENU_ID = BUFFS_MENU_DEFINITION and BUFFS_MENU_DEFINITION.menu_id or "kyohud_buffs_menu"

local BUFF_CATEGORY_MENU_DEFINITIONS = {
    load_menu_definition("buffs_mastermind.json"),
    load_menu_definition("buffs_enforcer.json"),
    load_menu_definition("buffs_technician.json"),
    load_menu_definition("buffs_ghost.json"),
    load_menu_definition("buffs_fugitive.json"),
}

local BUFF_CATEGORY_MENU_IDS = {}
for _, def in ipairs(BUFF_CATEGORY_MENU_DEFINITIONS) do
    if def then
        table.insert(BUFF_CATEGORY_MENU_IDS, def.menu_id)
    end
end

-- ═══════════════════════════════════════════════════
-- 3) Menu construction
-- ═══════════════════════════════════════════════════
local function populate_json_menu(definition)
    if not definition then return end

    local items = definition.items
    for index, item in ipairs(items) do
        if item.value then menu_parents[item.value] = item end
        local enabled = menu_enabled(item)
        local params = {
            id = item.id, title = item.title, desc = item.description,
            callback = item.callback, value = menu_value(item), disabled = not enabled,
            menu_id = definition.menu_id, priority = item.priority or (#items - index + 1),
        }
        local control
        if item.type == "multiple_choice" then
            params.items, params.item_values = item.items, item.item_values
            params.localized_items = item.localized_items
            control = MenuHelper:AddMultipleChoice(params)
        elseif item.type == "toggle" then
            control = MenuHelper:AddToggle(params)
        elseif item.type == "slider" then
            params.min, params.max, params.step = item.min or 0, item.max or 1, item.step or 1
            params.show_value = item.show_value ~= false
            params.display_precision = item.display_precision or 0
            control = MenuHelper:AddSlider(params)
        elseif item.type == "button" then
            params.next_node = item.next_menu
            control = MenuHelper:AddButton(params)
        elseif item.type == "divider" then
            params.id, params.size = "ky_divider_" .. tostring(index), item.size
            MenuHelper:AddDivider(params)
        else
            log("[KyoHUD] Unknown JSON menu element type: " .. tostring(item.type))
        end
        if control and (item.value or item.enabled_by) then
            menu_controls[#menu_controls + 1] = {item = item, control = control, enabled = enabled}
        end
    end
end

-- ── HOOK 1 : Setup ──
Hooks:Add("MenuManagerSetupCustomMenus", "KY_SetupMenu", function(menu_manager, nodes)
    if not MAIN_MENU_DEFINITION then return end
    MenuHelper:NewMenu(MENU_ID)

    if BUFFS_MENU_DEFINITION then
        MenuHelper:NewMenu(BUFFS_MENU_ID)
    end

    for _, menu_id in ipairs(BUFF_CATEGORY_MENU_IDS) do
        MenuHelper:NewMenu(menu_id)
    end
end)

-- ── HOOK 2: Populate (all menu items) ──
Hooks:Add("MenuManagerPopulateCustomMenus", "KY_PopulateMenu", function()
    menu_controls, menu_parents = {}, {}
    populate_json_menu(MAIN_MENU_DEFINITION)
    populate_json_menu(BUFFS_MENU_DEFINITION)

    for _, definition in ipairs(BUFF_CATEGORY_MENU_DEFINITIONS) do
        populate_json_menu(definition)
    end
    refresh_menu()
end)

-- ── HOOK 3 : Build ──
Hooks:Add("MenuManagerBuildCustomMenus", "KY_BuildMenu", function(menu_manager, nodes)
    if not MAIN_MENU_DEFINITION then return end

    local main_ok, main_err = pcall(function()
        nodes[MENU_ID] = MenuHelper:BuildMenu(MENU_ID, {
            back_callback = MAIN_MENU_DEFINITION.back_callback or "KY_BackCallback",
        })
    end)

    if not main_ok then
        log("[KyoHUD] Main menu error: " .. tostring(main_err))
        return
    end

    local parent_id = MAIN_MENU_DEFINITION.parent_menu_id or "blt_options"
    if nodes[parent_id] then
        MenuHelper:AddMenuItem(
            nodes[parent_id],
            MENU_ID,
            MAIN_MENU_DEFINITION.title,
            MAIN_MENU_DEFINITION.description
        )
    else
        log("[KyoHUD] Parent menu not found: " .. tostring(parent_id))
    end

    -- Build the Configure Buffs submenu
    if BUFFS_MENU_DEFINITION then
        local buffs_ok, buffs_err = pcall(function()
            nodes[BUFFS_MENU_ID] = MenuHelper:BuildMenu(BUFFS_MENU_ID, {
                back_callback = "KY_BackCallback",
            })
        end)

        if not buffs_ok then
            log("[KyoHUD] Buffs menu error: " .. tostring(buffs_err))
        end
    end

    -- Build each category submenu
    for _, definition in ipairs(BUFF_CATEGORY_MENU_DEFINITIONS) do
        if definition then
            local menu_id = definition.menu_id
            local cat_ok, cat_err = pcall(function()
                nodes[menu_id] = MenuHelper:BuildMenu(menu_id, {
                    back_callback = "KY_BackCallback",
                })
            end)

            if not cat_ok then
                log("[KyoHUD] Category menu error: " .. tostring(cat_err))
            end
        end
    end

    log("[KyoHUD] JSON menu built.")
end)
