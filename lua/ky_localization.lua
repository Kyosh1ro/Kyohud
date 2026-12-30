-- ky_localization.lua — Translation loading + fallbacks
local MOD_NAME = "KyoHUD"

-- IMPORTANT: capture ModPath immediately upon file execution, as the global ModPath will be overwritten by BLT when other mods load.
local MY_MOD_PATH = ModPath

local function logi(msg)
    pcall(function() log("[" .. MOD_NAME .. "][Loc] " .. tostring(msg)) end)
end

-- Built-in fallbacks to ensure no "ERROR:" appears in menus
local function add_fallbacks(loc)
    loc:add_localized_strings({
        -- Main menu
        ky_menu_title = "KyoHUD - Killfeed & Combat Score",
        ky_menu_desc  = "Customizable buffs, killfeed, kill streaks and combat score",

        -- Options de base
        ky_opt_language           = "Language",
        ky_opt_language_desc      = "Choose the mod language. Reload the level to apply the change.",
        ky_opt_language_auto      = "Detection AUTO",
        ky_opt_language_english   = "English",
        ky_opt_language_french    = "Français",
        ky_opt_language_german    = "Deutsch",
        ky_opt_language_italian   = "Italiano",
        ky_opt_language_spanish   = "Español (España)",
        ky_opt_language_dutch     = "Nederlands",
        ky_opt_language_russian   = "Русский",
        ky_opt_language_japanese  = "日本語",
        ky_opt_language_schinese  = "简体中文",
        ky_opt_language_latam     = "Español (Latinoamérica)",
        ky_opt_language_korean    = "한국어",
        ky_opt_language_polish    = "Polski",
        ky_opt_language_portuguese= "Português (Brasil)",
        ky_opt_enable_killfeed      = "Enable KillFeed",
        ky_opt_enable_killfeed_desc = "Show the killfeed. Scores and counters keep updating while it is hidden.",
        ky_opt_killfeed_mode        = "Killfeed Mode",
        ky_opt_killfeed_mode_desc   = "Classic shows a row of cards. Dynamic shows the latest target, running score and kill count to the right of the crosshair.",
        ky_opt_killfeed_mode_classic= "Classic",
        ky_opt_killfeed_mode_dynamic= "Dynamic",
        ky_opt_killfeed_size        = "Killfeed Size",
        ky_opt_killfeed_size_desc   = "Number of cards in Classic mode (1–5). Default: 3. This does not limit the dynamic counter.",
        ky_opt_enable_buffs         = "Enable Buffs Display",
        ky_opt_enable_buffs_desc    = "Show KyoHUD's autonomous buffs in a horizontal row; configure individual visibility below",
        ky_opt_radius               = "Killfeed Vertical Offset",
        ky_opt_radius_desc          = "Vertical distance of the killfeed from the crosshair (128-291). Default: 250",
        ky_opt_buff_position_x      = "Buff Position X (%)",
        ky_opt_buff_position_x_desc = "Horizontal center of the buff row (0-100%). Default: 50%",
        ky_opt_buff_position_y      = "Buff Position Y (%)",
        ky_opt_buff_position_y_desc = "Vertical center of the buff row (0-100%). The default adapts to the active HUD.",
        ky_opt_combat_style            = "Combat HUD Style",
        ky_opt_combat_style_desc       = "Choose a style for the total score, best streak, medals, streak banners and killfeed cards.",
        ky_opt_combat_style_classic    = "Classic",
        ky_opt_combat_style_facets     = "Facets",
        ky_opt_show_total_score      = "Show Total Score",
        ky_opt_show_total_score_desc = "Show the heist total score widget. Disabling it also disables the Best Streak option.",
        ky_opt_show_best_streak      = "Show Best Streak",
        ky_opt_show_best_streak_desc = "Show the best continuous scoring streak alongside the total score.",
        ky_opt_score_position_x      = "Score Position X (%)",
        ky_opt_score_position_x_desc = "Horizontal center of the total score widget (0-100%). Default: 100%",
        ky_opt_score_position_y      = "Score Position Y (%)",
        ky_opt_score_position_y_desc = "Vertical center of the total score widget (0-100%). Default: 75%",
        ky_opt_opacity              = "Opacity",
        ky_opt_opacity_desc         = "HUD element opacity (10-100%). Default: 90%",
        ky_opt_icon_size            = "Icon Size (pixels)",
        ky_opt_icon_size_desc       = "Size of buff and kill icons (32-40 pixels). Default: 32",
        ky_opt_reset                = "Reset to Defaults",
        ky_opt_reset_desc           = "Reset all settings to their default values",

        ky_opt_enable_hud_foundation = "Enable HUD Foundation (Dev)",
        ky_opt_enable_hud_foundation_desc = "Prerequisite for optional HUD modules such as Mission. Default off.",
        ky_opt_hud_scale            = "HUD Scale",
        ky_opt_hud_scale_desc       = "Scale factor for HUD elements (0.95-1.05). Default: 1.0",

        ky_opt_enable_mission       = "Enable Mission HUD",
        ky_opt_enable_mission_desc  = "Show heist timer, current level title and secured bag count in a compact row. Requires HUD Foundation.",
        ky_opt_enable_objectives       = "Enable Objectives",
        ky_opt_enable_objectives_desc  = "Show the current objective and optional completed-objective history in their own area. Requires HUD Foundation. Default off.",
        ky_opt_objectives_visible_limit = "Objective History",
        ky_opt_objectives_visible_limit_desc = "Number of objective lines displayed (1-3). 1: current only; 2: current + last completed; 3: current + last 2 completed. Current objective is shown on top, then completed entries from newest to oldest. Not multiple active objectives at once. Default: 1",

        ky_opt_enable_assault       = "Enable Assault HUD (Dev)",
        ky_opt_enable_assault_desc  = "Show police assault status panel. Requires HUD Foundation. Experimental; no native alert coverage. Default off.",
        ky_opt_enable_alerts        = "Enable Alerts (Dev)",
        ky_opt_enable_alerts_desc   = "Show Point of No Return and casing alerts. Requires HUD Foundation. Covers normal and civilian casing and standard Point of No Return only. Independent of Assault. Default off; unsupported states remain native.",
        ky_opt_enable_wide_chat = "Wider chat",
        ky_opt_enable_wide_chat_desc = "Widen the message area during heists to reduce line breaks. The input field stays the same. Requires HUD Foundation.",
        ky_opt_enable_subtitles = "Subtitles — Fade",
        ky_opt_enable_subtitles_desc = "Frame dialogue with a soft gradient. Uses the game’s subtitle preference, pages and timing. Requires HUD Foundation.",
        ky_opt_subtitle_size = "Subtitle size",
        ky_opt_subtitle_size_desc = "Preferred text size. Long lines shrink only when needed to fit the safe area.",
        ky_opt_subtitle_offset = "Subtitle height offset",
        ky_opt_subtitle_offset_desc = "Move the dialogue up (positive) or down (negative) from the game’s default position.",
        ky_opt_subtitle_opacity = "Subtitle background opacity",
        ky_opt_subtitle_opacity_desc = "Opacity at the centre of the gradient, in percent.",
        ky_opt_subtitle_shadow = "Subtitle shadow",
        ky_opt_subtitle_shadow_desc = "Add a dark shadow behind the dialogue.",
        ky_opt_enable_suspicion = "Detection — Closing In",
        ky_opt_enable_suspicion_desc = "Two bars close in as suspicion rises. A red ! means detected. Requires HUD Foundation.",
        ky_opt_suspicion_percent = "Show suspicion percentage",
        ky_opt_suspicion_percent_desc = "Show the level reported by the game between the bars. The detection warning is always shown.",
        ky_opt_enable_interaction_bar = "Interaction bar",
        ky_opt_enable_interaction_bar_desc = "Show the time left on interactions and pagers in blue, and on revives you receive in orange. On by default with HUD Foundation.",
        ky_hud_rescuer = "%s is reviving you",
        ky_hud_being_revived = "Being revived",
        ky_interaction_decimal      = ".",
        ky_opt_enable_player        = "Enable Player HUD (Dev)",
        ky_opt_enable_player_desc   = "Show a local player status panel with health, armor and down counts. Requires HUD Foundation. Experimental; no native hiding. Local values only. Default off.",
        ky_opt_enable_weapons       = "Weapons and ammunition",
        ky_opt_enable_weapons_desc  = "Add a display of both weapons, their fire modes, magazine and reserve excluding the magazine. Requires HUD Foundation. Native HUD remains intact. Default off.",
        ky_opt_player_value_mode    = "Value Display Mode",
        ky_opt_enable_equipment = "Equipment and abilities",
        ky_opt_enable_crew = "Teammates",
        ky_opt_enable_crew_desc = "Add up to three horizontal teammate cards. Requires HUD Foundation. Remote values depend on network publications; bot health is unknown on clients. Native HUD and timers remain intact. Default off.",
        ky_hud_crew_ai = "AI",
        ky_hud_ai_stay = "HOLD",
        ky_hud_carry_peer = "Carrying : %s – %s",
        ky_hud_carry_peer_no_amount = "Carrying : %s",
        ky_hud_alert_down = "DOWN",
        ky_hud_alert_cuff = "CUFFED",
        ky_hud_alert_shock = "TASED",
        ky_hud_alert_jail = "CUSTODY",
        ky_hud_alert_swan = "SWAN",
        ky_opt_enable_team_tab = "Crew table (Tab)",
        ky_opt_enable_team_tab_desc = "Hold Tab to see your XP, loot and crew loadouts. The number on each armor icon is the detection risk of the whole loadout. Only combat counters need other players to enable this option. Turn it off to use the original screen.",
        ky_tab_team = "Crew",
        ky_tab_player = "Crew member",
        ky_tab_skills = "Skills",
        ky_tab_perk = "Perk deck",
        ky_tab_ping = "Ping",
        ky_tab_xp = "Experience",
        ky_tab_level = "Level",
        ky_tab_level_cap = "Maximum level",
        ky_tab_pool = "Infamy pool",
        ky_tab_estimate = "Estimated heist XP",
        ky_tab_kills = "Kills",
        ky_tab_specials = "Specials",
        ky_tab_weapons = "Weapons",
        ky_tab_pagers = "Pagers",
        ky_tab_converts = "Converts",
        ky_tab_wave = "Wave",

        ky_opt_enable_equipment_desc = "Add local deployables, cable ties, throwable or ability charges and observed timers. Requires HUD Foundation. Special equipment and carried bags remain native. Default off; no native hiding.",
        ky_hud_equipment_deployable = "EQUIPMENT",
        ky_hud_equipment_cables = "CABLE TIES",
        ky_hud_equipment_throwable = "THROWABLE",
        ky_hud_equipment_ability = "ABILITY",
        ky_hud_equipment_cooldown = "RECHARGE",
        ky_hud_equipment_active = "ACTIVE",
        ky_hud_equipment_unlimited = "UNLIMITED",
        ky_opt_player_value_mode_desc = "How health and armor values are shown: percentage of maximum or real numeric value. Experimental, local only.",
        ky_opt_player_value_percentage = "Percentage",
        ky_opt_player_value_real    = "Real Value",
        ky_hud_player_health        = "HEALTH",
        ky_hud_player_armor         = "ARMOR",
        ky_hud_player_downs         = "DOWNS",
        ky_hud_player_unknown_condition = "UNKNOWN",
        ky_hud_weapon_single        = "SINGLE",
        ky_hud_weapon_auto          = "AUTO",
        ky_hud_weapon_burst         = "BURST",
        ky_hud_weapon_volley        = "VOLLEY",
        ky_hud_weapon_alt           = "ALT",
        ky_hud_weapon_primary       = "PRIMARY",
        ky_hud_weapon_secondary     = "SECONDARY",
        ky_hud_pnr_title            = "POINT OF NO RETURN",
        ky_hud_pnr_inside           = "STAY IN THE ZONE",
        ky_hud_pnr_outside          = "ESCAPE NOW!",
        ky_hud_assault_status       = "ASSAULT",
        ky_hud_assault_title        = "POLICE ASSAULT",
        ky_hud_assault_active_title = "POLICE ASSAULT IN PROGRESS",
        ky_hud_assault_vip = "ELIMINATE THE VIP",
        ky_hud_assault_reduction = "POLICE DAMAGE REDUCTION:",
        ky_hud_assault_protected = "POLICE PROTECTED",
        ky_hud_assault_idle_title   = "ASSAULT ENDED",
        ky_hud_assault_lull         = "LULL",
        ky_hud_assault_endless      = "ENDLESS",
        ky_hud_assault_preparation  = "PREPARATION",
        ky_hud_assault_build        = "BUILD",
        ky_hud_assault_sustain      = "SUSTAIN",
        ky_hud_assault_fade         = "FADE",
        ky_hud_assault_after        = "AFTER ASSAULT",
        ky_hud_hostages_label       = "HOSTAGES",
        ky_hud_converted_label      = "CONVERTED",

        ky_hud_mission_title        = "HEIST IN PROGRESS",
        ky_hud_mission_bags         = "BAGS",

        ky_hud_score_total       = "TOTAL SCORE",
        ky_hud_score_best_streak = "BEST STREAK",
        ky_hud_score_best_short  = "BEST",

        -- Configure Buffs menu
        ky_opt_configure_buffs = "Configure Buffs",
        ky_opt_configure_buffs_desc = "Select which individual buffs to display",

        -- Buff category menus
        ky_opt_buff_cat_mastermind = "Mastermind Skills",
        ky_opt_buff_cat_mastermind_desc = "Buff settings for Mastermind tree skills",
        ky_opt_buff_cat_enforcer = "Enforcer Skills",
        ky_opt_buff_cat_enforcer_desc = "Buff settings for Enforcer tree skills",
        ky_opt_buff_cat_technician = "Technician Skills",
        ky_opt_buff_cat_technician_desc = "Buff settings for Technician tree skills",
        ky_opt_buff_cat_ghost = "Ghost Skills",
        ky_opt_buff_cat_ghost_desc = "Buff settings for Ghost tree skills",
        ky_opt_buff_cat_fugitive = "Fugitive Skills",
        ky_opt_buff_cat_fugitive_desc = "Buff settings for Fugitive tree skills",

        -- Individual buff toggles - Mastermind
        ky_opt_buff_forced_friendship = "Forced Friendship",
        ky_opt_buff_forced_friendship_desc = "Display Forced Friendship buff",
        ky_opt_buff_aggressive_reload_aced = "Aggressive Reload (Aced)",
        ky_opt_buff_aggressive_reload_aced_desc = "Display Aggressive Reload Aced buff",
        ky_opt_buff_hostage_taker = "Hostage Taker",
        ky_opt_buff_hostage_taker_desc = "Display Hostage Taker buff",
        ky_opt_buff_inspire = "Inspire",
        ky_opt_buff_inspire_desc = "Display Inspire buff",
        ky_opt_buff_painkiller = "Painkiller",
        ky_opt_buff_painkiller_desc = "Display Painkiller buff",
        ky_opt_buff_partner_in_crime = "Partner in Crime",
        ky_opt_buff_partner_in_crime_desc = "Display Partner in Crime buff",
        ky_opt_buff_quick_fix = "Quick Fix",
        ky_opt_buff_quick_fix_desc = "Display Quick Fix buff",
        ky_opt_buff_uppers = "Uppers",
        ky_opt_buff_uppers_desc = "Display Uppers buff",
        ky_opt_buff_inspire_debuff = "Inspire Cooldown",
        ky_opt_buff_inspire_debuff_desc = "Display Inspire cooldown debuff",
        ky_opt_buff_inspire_revive_debuff = "Inspire Revive Cooldown",
        ky_opt_buff_inspire_revive_debuff_desc = "Display Inspire revive cooldown debuff",

        -- Individual buff toggles - Enforcer
        ky_opt_buff_bulletproof = "Bulletproof",
        ky_opt_buff_bulletproof_desc = "Display Bulletproof buff",
        ky_opt_buff_bullet_storm = "Bullet Storm",
        ky_opt_buff_bullet_storm_desc = "Display Bullet Storm buff",
        ky_opt_buff_die_hard = "Die Hard",
        ky_opt_buff_die_hard_desc = "Display Die Hard buff",
        ky_opt_buff_overkill = "Overkill",
        ky_opt_buff_overkill_desc = "Display Overkill buff",
        ky_opt_buff_underdog = "Underdog",
        ky_opt_buff_underdog_desc = "Display Underdog buff",
        ky_opt_buff_bullseye_debuff = "Bullseye",
        ky_opt_buff_bullseye_debuff_desc = "Display Bullseye buff",

        -- Individual buff toggles - Technician
        ky_opt_buff_lock_n_load = "Lock 'n' Load",
        ky_opt_buff_lock_n_load_desc = "Display Lock 'n' Load buff",

        -- Individual buff toggles - Ghost
        ky_opt_buff_dire_need = "Dire Need",
        ky_opt_buff_dire_need_desc = "Display Dire Need buff",
        ky_opt_buff_second_wind = "Second Wind",
        ky_opt_buff_second_wind_desc = "Display Second Wind buff",
        ky_opt_buff_sixth_sense = "Sixth Sense",
        ky_opt_buff_sixth_sense_desc = "Display Sixth Sense buff with scanned person count",
        ky_opt_buff_unseen_strike = "Unseen Strike",
        ky_opt_buff_unseen_strike_desc = "Display Unseen Strike buff",

        -- Individual buff toggles - Fugitive
        ky_opt_buff_berserker = "Berserker",
        ky_opt_buff_berserker_desc = "Display Berserker buff",
        ky_opt_buff_bloodthirst_basic = "Bloodthirst (Basic)",
        ky_opt_buff_bloodthirst_basic_desc = "Display Bloodthirst basic buff",
        ky_opt_buff_bloodthirst_aced = "Bloodthirst (Aced)",
        ky_opt_buff_bloodthirst_aced_desc = "Display Bloodthirst aced buff",
        ky_opt_buff_desperado = "Desperado",
        ky_opt_buff_desperado_desc = "Display Desperado buff",
        ky_opt_buff_frenzy = "Frenzy",
        ky_opt_buff_frenzy_desc = "Display Frenzy buff",
        ky_opt_buff_messiah = "Messiah",
        ky_opt_buff_messiah_desc = "Display Messiah buff",
        ky_opt_buff_running_from_death = "Running from Death",
        ky_opt_buff_running_from_death_desc = "Display Running from Death buff",
        ky_opt_buff_swan_song = "Swan Song",
        ky_opt_buff_swan_song_desc = "Display Swan Song buff",
        ky_opt_buff_trigger_happy = "Trigger Happy",
        ky_opt_buff_trigger_happy_desc = "Display Trigger Happy buff",
        ky_opt_buff_up_you_go = "Up You Go",
        ky_opt_buff_up_you_go_desc = "Display Up You Go buff",

        -- Composite buff toggles
        ky_opt_buff_damage_increase = "Damage Increase",
        ky_opt_buff_damage_increase_desc = "Display damage increase composite buff",
        ky_opt_buff_damage_reduction = "Damage Reduction",
        ky_opt_buff_damage_reduction_desc = "Display damage reduction composite buff",
        ky_opt_buff_total_dodge_chance = "Total Dodge Chance",
        ky_opt_buff_total_dodge_chance_desc = "Display total dodge chance composite buff",
        ky_opt_buff_melee_damage_increase = "Melee Damage Increase",
        ky_opt_buff_melee_damage_increase_desc = "Display melee damage increase composite buff",
        ky_opt_buff_passive_health_regen = "Passive Health Regeneration",
        ky_opt_buff_passive_health_regen_desc = "Display passive health regeneration composite buff",

        -- Labels drawn above a buff icon
        ky_hud_buff_team_level = "Lv",
        ky_hud_buff_unit_health = "HP",
        ky_hud_buff_label_inspire_cooldown = "Boost+",
        ky_hud_buff_label_inspire_revive   = "Revive",
        ky_hud_buff_label_inspire_received = "[Ally]",
        ky_hud_buff_label_damage_increase  = "Dmg+",
        ky_hud_buff_label_damage_reduction = "Dmg-",
        ky_hud_buff_label_melee_damage     = "M.Dmg+",
        ky_hud_buff_label_health_regen     = "HP+",
        ky_hud_buff_label_dodge_chance     = "Dodge",

        -- Kill streak banner
        ky_hud_combo_2     = "DOUBLE KILL",
        ky_hud_combo_2_2   = "DOUBLE IMPACT",
        ky_hud_combo_2_3   = "DEADLY DUO",
        ky_hud_combo_3     = "TRIPLE KILL",
        ky_hud_combo_3_2   = "TRIPLE THREAT",
        ky_hud_combo_3_3   = "THREE OF A KIND",
        ky_hud_combo_4     = "OVERKILL",
        ky_hud_combo_4_2   = "FOUR DOWN",
        ky_hud_combo_4_3   = "QUAD STRIKE",
        ky_hud_combo_5     = "FRENZY",
        ky_hud_combo_5_2   = "HIGH FIVE",
        ky_hud_combo_5_3   = "FATAL HAND",
        ky_hud_combo_6     = "CARNAGE",
        ky_hud_combo_6_2   = "SIX FEET UNDER",
        ky_hud_combo_6_3   = "SLAUGHTER",
        ky_hud_combo_7     = "MASSACRE",
        ky_hud_combo_7_2   = "LUCKY SEVEN",
        ky_hud_combo_7_3   = "BLOODBATH",
        ky_hud_combo_8     = "EXTERMINATION",
        ky_hud_combo_8_2   = "EIGHT DOWN",
        ky_hud_combo_8_3   = "ONSLAUGHT",
        ky_hud_combo_9     = "APOCALYPSE",
        ky_hud_combo_9_2   = "UNTOUCHABLE",
        ky_hud_combo_9_3   = "NINE LIVES DENIED",
        ky_hud_combo_10    = "TOTAL ANNIHILATION",
        ky_hud_combo_10_2  = "TEN OUT OF TEN",
        ky_hud_combo_10_3  = "CLEAN SWEEP",
        ky_hud_combo_chain = "KILL CHAIN",
        ky_hud_killdozer   = "KILLDOZER",
        ky_hud_dozer_down  = "DOZER DOWN",
        ky_hud_bulldozed   = "BULLDOZED",
        ky_hud_boss_eliminated = "BOSS ELIMINATED",
        ky_hud_dozer_tank_buster          = "TANK BUSTER",
        ky_hud_dozer_armor_breaker        = "ARMOR BREAKER",
        ky_hud_dozer_heavy_down           = "HEAVY DOWN",
        ky_hud_dozer_ive_got_the_big_guy = "I'VE GOT THE BIG GUY",
        ky_hud_medic_code_blue       = "CODE BLUE",
        ky_hud_medic_bad_medicine    = "BAD MEDICINE",
        ky_hud_medic_doctor_down     = "DOCTOR DOWN",
        ky_hud_cloaker_shadow_hunter = "SHADOW HUNTER",
        ky_hud_cloaker_counter_kick  = "COUNTER-KICK",
        ky_hud_cloaker_ambush_broken = "AMBUSH BROKEN",
        ky_hud_taser_power_outage    = "POWER OUTAGE",
        ky_hud_taser_circuit_breaker = "CIRCUIT BREAKER",
        ky_hud_taser_blackout        = "BLACKOUT",
        ky_hud_shield_breaker        = "SHIELD BREAKER",
        ky_hud_shield_phalanx_fall   = "PHALANX FALL",
        ky_hud_shield_barrier_down   = "BARRIER DOWN",
        ky_hud_shield_defense_denied = "DEFENSE DENIED",
        ky_hud_sniper_counter_sniper = "COUNTER-SNIPER",
        ky_hud_sniper_scope_breaker  = "SCOPE BREAKER",
        ky_hud_sniper_longshot_denied = "LONGSHOT DENIED",

        -- Streak tiers by weapon family.
        ky_hud_streak_shotgun_5      = "SHOTGUN SPREE",
        ky_hud_streak_shotgun_10     = "OPEN SEASON",
        ky_hud_streak_shotgun_15     = "BUCK WILD",
        ky_hud_streak_sniper_5       = "SNIPER SPREE",
        ky_hud_streak_sniper_10      = "SHARPSHOOTER",
        ky_hud_streak_sniper_15      = "BE THE BULLET",
        ky_hud_streak_akimbo_5       = "DOUBLE TROUBLE",
        ky_hud_streak_akimbo_10      = "GUNS BLAZING",
        ky_hud_streak_akimbo_15      = "TWICE THE FIREPOWER",
        ky_hud_streak_incendiary_3   = "BURN NOTICE",
        ky_hud_streak_incendiary_6   = "INCINERATION",
        ky_hud_streak_incendiary_10  = "HELLFIRE",
        ky_hud_streak_poison_3       = "TOXIC",
        ky_hud_streak_poison_6       = "VENOMOUS",
        ky_hud_streak_poison_10      = "BIOHAZARD",
        ky_hud_streak_melee_2        = "ONE-TWO",
        ky_hud_streak_melee_3        = "BONE CRACKER",
        ky_hud_streak_melee_4        = "PUMMEL",
        ky_hud_streak_melee_5        = "WRECKING CREW",
        ky_hud_streak_explosive_3    = "BOOM",
        ky_hud_streak_explosive_5    = "DEMOLITION",
        ky_hud_streak_explosive_8    = "BLAST ZONE",

        -- Heist cumulative kill medal. A single key: the damage buff icon serves as the name, and the tier reached precedes it.
        ky_hud_kill_medal_kills      = "KILLS",

        -- Event medals, awarded based on the kill conditions themselves.
        ky_hud_event_medal_first_strike = "First Strike",
        ky_hud_event_medal_grave     = "Grave",
        ky_hud_event_medal_low_hp    = "Last Breath",
        ky_hud_event_medal_reload    = "Reload This",
        ky_hud_event_medal_through_shield = "Through the Shield",
        ky_hud_event_medal_one_shot_two_kills = "Collateral",
        ky_hud_event_medal_revenge   = "Revenge",
        ky_hud_event_medal_bulltrue  = "Bulltrue",
        ky_hud_event_medal_showstopper = "Showstopper",
        ky_hud_event_medal_rope      = "Pull!",
        ky_hud_event_medal_rope_3    = "Free Fall",
        ky_hud_event_medal_rope_5    = "Air Sweep",
        ky_hud_event_medal_blindfire = "BlindFire",
        ky_hud_event_medal_first_blood = "First Blood",
        ky_hud_event_medal_hotswap   = "Hot Swap",
        ky_hud_event_medal_overwatch = "Overwatch",
        ky_hud_event_medal_long_shot = "Long Shot",
        ky_hud_event_medal_spray_down = "Spray Down",
        ky_hud_event_medal_no_flashbang = "No Flashbang",
        ky_hud_event_medal_air_kill  = "Air Kill",
        ky_hud_event_medal_wall_bang = "Wallbang",
        ky_hud_event_medal_loot_carrier = "Hands Off",

        ky_hud_event_medal_stealth_melee = "In Contact",
        ky_hud_event_medal_silent_guard = "Silent",
        ky_hud_event_medal_backstab = "Backstab",
        ky_hud_event_medal_deadly_throw = "Deadly Throw",
        ky_hud_event_medal_tied_civilian = "Under Control",
        ky_hud_event_medal_tied_civilian_2 = "Hold Still",
        ky_hud_event_medal_tied_civilian_3 = "Nicely Tied",
        ky_unit_heavy_swat = "Heavy SWAT",
        ky_unit_shield = "Shield",
        ky_unit_sniper = "Sniper",
        ky_unit_taser = "Taser",
        ky_unit_cloaker = "Cloaker",
        ky_unit_medic = "Medic",
        ky_unit_tank = "Bulldozer",
        ky_unit_tank_hw = "Headless Dozer",
        ky_unit_city_swat = "GenSec Elite",
        ky_unit_fbi = "FBI",
        ky_unit_fbi_heavy_swat = "FBI Heavy",
        ky_unit_gangster = "Gangster",
        ky_unit_cop = "Cop",
        ky_unit_security = "Guard",
        ky_unit_swat = "SWAT",
        ky_unit_marshal = "Marshal",
        ky_unit_civilian = "Civilian",
        ky_unit_enemy = "Enemy",
        ky_hud_stealth_kill_label = "STEALTH",
        ky_hud_pager_answered = "Pager answered",
        ky_hud_pager_banner_1 = "PAGER ANSWERED",
        ky_hud_pager_banner_2 = "ALL CLEAR",
        ky_hud_pager_banner_3 = "NOTHING TO REPORT",

        ky_hud_throw_kill_1 = "DEADLY THROW",
        ky_hud_throw_kill_2 = "THROWN BLADE",
        ky_hud_throw_kill_3 = "PERFECT THROW",

        ky_hud_stealth_throw_1 = "SILENT THROW",
        ky_hud_stealth_throw_2 = "QUIET TAKEDOWN",
        ky_hud_stealth_throw_3 = "GHOST PRECISION",
    })
end

-- Persisted positions follow menu/menu.json. Auto is 1; keep EN/FR at 2/3.
local languages = {"english", "french", "german", "italian", "spanish", "dutch", "russian",
    "japanese", "schinese", "latam", "korean", "polish", "portuguese"}
local aliases = {
    fr="french", de="german", it="italian", es="spanish", nl="dutch", ru="russian",
    ja="japanese", chs="schinese", ["zh-cn"]="schinese", ["es-419"]="latam", ko="korean",
    pl="polish", ["pt-br"]="portuguese", brazilian="portuguese", latem="latam",
}

local function game_language()
    if not SystemInfo or not SystemInfo.language or not Idstring then return end
    local key = SystemInfo:language():key()
    for _, name in ipairs(languages) do
        if Idstring(name):key() == key then return name end
    end
    if Idstring("latem"):key() == key then return "latam" end
    if Idstring("brazilian"):key() == key then return "portuguese" end
end

local function automatic_language()
    -- SuperBLT defaults to en even in a localized game. A non-English game
    -- takes priority; retain BLT as an override for an English/default game.
    local ok, game = pcall(game_language)
    if ok and game and game ~= "english" then return game end
    local blt = BLT and BLT.Localization and BLT.Localization._current
    local code = tostring(blt or ""):lower():gsub("_", "-")
    for _, name in ipairs(languages) do
        if code == name then return name end
    end
    return aliases[code] or aliases[code:match("^(%a%a)%-")] or "english"
end

Hooks:Add("LocalizationManagerPostInit", "KH_Localization", function(loc)
    -- Use MY_MOD_PATH (captured at load) and NOT the global ModPath
    local base = MY_MOD_PATH .. "loc/"
    local loaded = false

    logi("Searching for files in: " .. tostring(base))

    -- SuperBLT overwrites by default: internal strings, English, preferred language.
    add_fallbacks(loc)

    -- Read this setting here because the localization hook precedes ky_options.lua.
    local language = 1
    local settings_paths = {
        SavePath .. "kyohud_settings.json",
        SavePath .. "kyohud_settings.json.bak",
        SavePath .. "kyosh1ro_hud_settings.json",
    }
    for _, settings_path in ipairs(settings_paths) do
        local settings_file = io.open(settings_path, "r")
        if settings_file then
            local raw = settings_file:read("*all")
            settings_file:close()
            local ok, data = pcall(json.decode, raw)
            if ok and type(data) == "table" then
                local saved_language = tonumber(data.language)
                if saved_language and languages[saved_language - 1] then
                    language = saved_language
                end
            end
            break
        end
    end

    local selected = languages[language - 1] or automatic_language()
    local try_files = {base .. "english.json"}
    if selected ~= "english" then try_files[2] = base .. selected .. ".json" end

    for _, path in ipairs(try_files) do
        local readable = false
        if io.file_is_readable then
            readable = io.file_is_readable(path)
        elseif file and file.FileExists then
            readable = file.FileExists(path)
        else
            -- Attempt to open to verify
            local test = io.open(path, "r")
            if test then
                test:close()
                readable = true
            end
        end

        if readable then
            local ok = pcall(loc.load_localization_file, loc, path)
            logi((ok and "Loaded: " or "Failed to load: ") .. path)
            loaded = loaded or ok
        else
            logi("Not found: " .. path)
        end
    end

    if not loaded then
        logi("No localization file found, using internal fallbacks.")
    end
end)
