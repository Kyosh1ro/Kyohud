"""Modern dynamic buff producers executed against the real Lua provider chunk."""
from pathlib import Path
import json
import unittest

from lupa.luajit21 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]
HUDLIST = (ROOT / "lua" / "hudlist.lua").read_text(encoding="utf-8-sig")


class HUDListModernBuffTests(unittest.TestCase):
    def runtime(self, context="lib/managers/playermanager", class_setup="PlayerManager = {}"):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.globals().ModPath = ROOT.as_posix() + "/"
        lua.execute(f'''
            kyohud = {{}}; Kyosh1roHUD = kyohud
            RequiredScript = "{context}"
            app_time = 100
            Application = {{time = function() return app_time end}}
            TimerManager = {{game = function() return {{time = function() return app_time end}} end}}
            Hooks = {{installed = {{}}, pre = {{}}, post = {{}}}}
            function Hooks:PreHook(class, method, id, fn)
                self.installed[#self.installed + 1] = {{"pre", method, id}}
                self.pre[method] = fn
            end
            function Hooks:PostHook(class, method, id, fn)
                self.installed[#self.installed + 1] = {{"post", method, id}}
                self.post[method] = fn
            end
            alive = function(unit) return unit ~= nil and unit.alive ~= false end
            managers = {{
                network = {{session = function() return {{local_peer = function() return {{id = function() return 1 end}} end}} end}},
                blackmarket = {{equipped_grenade = function() return "chico_injector" end}},
                player = nil,
            }}
            tweak_data = {{upgrades = {{
                max_total_cocaine_stacks = 600,
                cocaine_stacks_decay_t = 8,
                values = {{player = {{dodge_shot_gain = {{{{0.2, 4}}}}}}}},
            }}}}
            {class_setup}
        ''')
        lua.execute(HUDLIST)
        return lua

    def test_maniac_uses_native_best_stack_progress_and_separate_decay(self):
        lua = self.runtime()
        lua.execute('''
            local manager = {
                _global = {synced_cocaine_stacks = {
                    [1] = {amount = 120, in_use = true, power_level = 1},
                    [2] = {amount = 300, in_use = true, power_level = 1},
                    [3] = {amount = 500, in_use = false, power_level = 1},
                }},
                _damage_dealt_to_cops_decay_t = 108,
            }
            function manager:get_best_cocaine_damage_absorption(peer_id)
                assert(peer_id == 1)
                return 3, 2
            end
            function manager:get_local_cocaine_damage_absorption_max() return 6 end
            Hooks.post.set_synced_cocaine_stacks(manager, 2, 300, true, 1, 1)
            local buff = kyohud.hudlist:get_buff("maniac")
            assert(buff and buff.value == 3 and buff.progress == 0.5)
            assert(buff.best_peer == 2 and buff.provenance == "synchronized")
            local decay = kyohud.hudlist:get_buff("maniac_debuff")
            assert(decay and decay.expire_t == 108 and decay ~= buff)
            local first = kyohud.hudlist:get_buffs().maniac

            manager.get_best_cocaine_damage_absorption = function() return 2, 1 end
            manager.get_local_cocaine_damage_absorption_max = function() return 4 end
            manager._damage_dealt_to_cops_decay_t = 110
            Hooks.post.set_synced_cocaine_stacks(manager, 1, 120, true, 1, 1)
            assert(kyohud.hudlist:get_buffs().maniac == first)
            assert(first.progress == 0.5 and first.best_peer == 1)
            assert(#kyohud.hudlist:get_arrival_order() == 2)

            manager.get_best_cocaine_damage_absorption = function() return 0, 0 end
            Hooks.post.set_synced_cocaine_stacks(manager, 2, 0, true, 1, 1)
            assert(kyohud.hudlist:get_buff("maniac") == nil)
            assert(kyohud.hudlist:get_buff("maniac_debuff") ~= nil)
        ''')

    def test_maniac_ignores_missing_network_data(self):
        lua = self.runtime()
        lua.execute('''
            managers.network = nil
            local manager = {_global = {synced_cocaine_stacks = {}}}
            Hooks.post.set_synced_cocaine_stacks(manager, 2, 10, true, 1, 1)
            assert(kyohud.hudlist:get_buff("maniac") == nil)
        ''')

    def test_sicario_uses_post_state_and_verified_cooldown(self):
        lua = self.runtime()
        lua.execute('''
            local manager = {_dodge_shot_gain_value = 0.2}
            function manager:upgrade_value(category, upgrade, default)
                if category == "player" and upgrade == "sicario_multiplier" then return 2 end
                return default
            end
            Hooks.post._dodge_shot_gain(manager, 0.2)
            local dodge = kyohud.hudlist:get_buff("sicario_dodge")
            local cooldown = kyohud.hudlist:get_buff("sicario_dodge_debuff")
            assert(dodge and dodge.value == 0.2, "no personal smoke is active")
            assert(cooldown and cooldown.duration == 4 and cooldown.expire_t == 104)
            local first = kyohud.hudlist:get_buffs().sicario_dodge_debuff
            app_time = 101
            manager._dodge_shot_gain_value = 0.4
            Hooks.post._dodge_shot_gain(manager, 0.4)
            assert(kyohud.hudlist:get_buffs().sicario_dodge_debuff == first)
            assert(first.expire_t == 105)
            manager._dodge_shot_gain_value = 0
            Hooks.post._dodge_shot_gain(manager, 0)
            assert(kyohud.hudlist:get_buff("sicario_dodge") == nil)
            assert(kyohud.hudlist:get_buff("sicario_dodge_debuff") ~= nil)
        ''')

    def test_reading_dodge_gain_cannot_rearm_or_republish_sicario(self):
        lua = self.runtime()
        lua.execute('''
            local p, published = kyohud.hudlist, 0
            local manager = {upgrade_value = function() return 1 end}
            -- PlayerManager:_dodge_shot_gain doubles as setter and getter.
            local function native(gain)
                if gain then manager._dodge_shot_gain_value = gain
                else return manager._dodge_shot_gain_value or 0 end
            end
            local function gain(value)
                local result = native(value)
                Hooks.post._dodge_shot_gain(manager, value)
                return result
            end
            p:register_listener('sicario-test', 'buff', function() published = published + 1 end)
            gain(.2)
            assert(p:get_buff('sicario_dodge_debuff').expire_t == 104 and published == 2)
            app_time = 103
            for i = 1, 60 do assert(gain() == .2) end
            assert(gain(false) == .2)
            assert(published == 2, 'publications caused by reads: ' .. (published - 2))
            p:update(104)
            assert(not p:get_buff('sicario_dodge_debuff') and p:get_buff('sicario_dodge'))
            app_time = 105; gain(gain() + .2)
            assert(p:get_buff('sicario_dodge_debuff').expire_t == 109)
            gain(0); assert(gain() == 0 and not p:get_buff('sicario_dodge'))
        ''')

    def test_sicario_ignores_invalid_duration(self):
        lua = self.runtime()
        lua.execute('''
            tweak_data.upgrades.values.player.dodge_shot_gain[1][2] = 0/0
            local manager = {_dodge_shot_gain_value = 0.2}
            function manager:upgrade_value() return 1 end
            Hooks.post._dodge_shot_gain(manager, 0.2)
            assert(kyohud.hudlist:get_buff("sicario_dodge") ~= nil)
            assert(kyohud.hudlist:get_buff("sicario_dodge_debuff") == nil)
        ''')

    def test_copycat_paths_are_distinct_and_headshots_refresh_once(self):
        lua = self.runtime()
        lua.execute('''
            local manager = {
                _temporary_upgrades = {temporary = {mrwi_health_invulnerable = {expire_time = 102}}},
                _properties = {_properties = {}},
                _on_headshot_dealt_t = 102,
            }
            function manager:upgrade_level(category, upgrade, default) return 1 end
            function manager:temporary_upgrade_value() return 0.5 end
            function manager:upgrade_value(category, upgrade, default)
                if category == "temporary" and upgrade == "mrwi_health_invulnerable" then
                    return {0.5, 2, 15}
                end
                if category == "player" and upgrade == "headshot_regen_health_bonus" then return 1 end
                return default
            end
            Hooks.post.activate_temporary_upgrade(manager, "temporary", "mrwi_health_invulnerable")
            local active = kyohud.hudlist:get_buff("copycat_health_invul")
            assert(active and active.expire_t == 102)
            -- The actual lockout is the following TemporaryPropertyManager write.
            assert(kyohud.hudlist:get_buff("copycat_health_invul_debuff") == nil)

            TemporaryPropertyManager = {}
            RequiredScript = "lib/utils/temporarypropertymanager"
            dofile(ModPath .. "lua/hudlist.lua")
            local temporary = {_properties = {mrwi_health_invulnerable = {true, 115}}}
            Hooks.post.activate_property(temporary, "mrwi_health_invulnerable", 15, true)
            local debuff = kyohud.hudlist:get_buff("copycat_health_invul_debuff")
            assert(debuff and debuff.expire_t == 115 and debuff ~= active and debuff.category == "property")
            assert(kyohud.hudlist:get_buff("copycat_health_invul_passive") == nil)

            local refreshes = 0
            kyohud.hudlist:register_listener("copycat-headshot", "buff", "activate", function(_, id)
                if id == "copycat_health_shot_debuff" then refreshes = refreshes + 1 end
            end)
            Hooks.post.on_headshot_dealt(manager)
            local shot = kyohud.hudlist:get_buff("copycat_health_shot_debuff")
            assert(shot and shot.expire_t == 102 and refreshes == 1)
            Hooks.post.on_headshot_dealt(manager)
            assert(refreshes == 1 and #kyohud.hudlist:get_arrival_order() == 3)
            app_time = 102
            manager._on_headshot_dealt_t = 104
            Hooks.post.on_headshot_dealt(manager)
            assert(refreshes == 2 and #kyohud.hudlist:get_arrival_order() == 3)
            assert(kyohud.hudlist:get_buff("copycat_health_shot_debuff").expire_t == 104)

            temporary._properties.mrwi_health_invulnerable = nil
            Hooks.post.remove_property(temporary, "mrwi_health_invulnerable")
            assert(kyohud.hudlist:get_buff("copycat_health_invul_debuff") == nil)
            assert(kyohud.hudlist:get_buff("copycat_health_invul").expire_t == 102)
            temporary._properties.mrwi_health_invulnerable = {true, 109}
            Hooks.post.activate_property(temporary, "mrwi_health_invulnerable", 9, true)
            Hooks.pre.deactivate_temporary_upgrade(manager, "temporary", "mrwi_health_invulnerable")
            assert(kyohud.hudlist:get_buff("copycat_health_invul") == nil)
            assert(kyohud.hudlist:get_buff("copycat_health_invul_debuff").expire_t == 109)
        ''')

    def test_dynamic_cooldowns_are_allowlisted_accelerated_and_switched(self):
        lua = self.runtime()
        lua.execute('''
            local equipped = "chico_injector"
            managers.blackmarket.equipped_grenade = function() return equipped end
            local manager = {_timers = {replenish_grenades = {t = 130}}}
            Hooks.post.replenish_grenades(manager, 30)
            local kingpin = kyohud.hudlist:get_buff("chico_injector_debuff")
            assert(kingpin and kingpin.expire_t == 130 and kingpin.duration == 30)
            local first = kyohud.hudlist:get_buffs().chico_injector_debuff

            app_time = 105
            manager._timers.replenish_grenades.t = 120
            Hooks.post.speed_up_grenade_cooldown(manager, 10)
            assert(kyohud.hudlist:get_buffs().chico_injector_debuff == first)
            assert(first.expire_t == 120 and first.duration == 15)

            equipped = "copr_ability"
            manager._timers.replenish_grenades.t = 140
            Hooks.post.replenish_grenades(manager, 35)
            assert(kyohud.hudlist:get_buff("chico_injector_debuff") == nil)
            assert(kyohud.hudlist:get_buff("copr_ability_debuff") ~= nil)
            manager._timers.replenish_grenades = nil  -- _update_timers removes before callback
            Hooks.post._on_grenade_cooldown_end(manager)
            assert(kyohud.hudlist:get_buff("copr_ability_debuff") == nil)

            equipped = "unknown_modded_ability"
            manager._timers.replenish_grenades = {t = 150}
            Hooks.post.replenish_grenades(manager, 45)
            assert(kyohud.hudlist:get_buff("unknown_modded_ability_debuff") == nil)
            assert(kyohud.hudlist_catalog:resolve_dynamic("grenade", equipped) == nil)
            assert(kyohud.hudlist_catalog.dynamic_ids == nil)
        ''')

    def test_custom_cooldown_domain_accepts_only_catalogued_native_upgrades(self):
        lua = self.runtime()
        lua.execute('''
            local manager = {_timers = {
                team_crew_inspire = {t = 160},
                team_unknown = {t = 170},
            }}
            Hooks.post.start_custom_cooldown(manager, "team", "crew_inspire", 60)
            local cooldown = kyohud.hudlist:get_buff("crew_inspire_debuff")
            assert(cooldown and cooldown.t == 100 and cooldown.expire_t == 160)
            Hooks.post.start_custom_cooldown(manager, "team", "unknown", 70)
            assert(kyohud.hudlist:get_buff("unknown_debuff") == nil)
        ''')

    def test_leech_and_kingpin_active_states_remain_separate_from_cooldowns(self):
        lua = self.runtime()
        lua.execute('''
            local manager = {_temporary_upgrades = {temporary = {
                copr_ability = {expire_time = 106},
                chico_injector = {expire_time = 110},
            }}}
            function manager:upgrade_level() return 1 end
            function manager:temporary_upgrade_value(category, upgrade)
                return upgrade == "copr_ability" and 1 or 0.75
            end
            Hooks.post.activate_temporary_upgrade(manager, "temporary", "copr_ability")
            Hooks.post.activate_temporary_upgrade(manager, "temporary", "chico_injector")
            assert(kyohud.hudlist:get_buff("copr_ability").expire_t == 106)
            assert(kyohud.hudlist:get_buff("chico_injector").expire_t == 110)
            Hooks.pre.deactivate_temporary_upgrade(manager, "temporary", "copr_ability")
            Hooks.pre.deactivate_temporary_upgrade(manager, "temporary", "copr_ability")
            assert(kyohud.hudlist:get_buff("copr_ability") == nil)
            assert(kyohud.hudlist:get_buff("chico_injector") ~= nil)
        ''')

    def test_pocket_ecm_tracks_jammer_and_feedback_sources_without_early_removal(self):
        lua = self.runtime(
            "lib/units/beings/player/playerinventory",
            "PlayerManager = {}; PlayerInventory = {}",
        )
        lua.execute('''
            local jammer = {_jammer_data = {effect = "jamming", t = 106}}
            local feedback = {_jammer_data = {effect = "feedback", t = 109}}
            Hooks.post._start_jammer_effect(jammer, 6)
            local buff = kyohud.hudlist:get_buff("pocket_ecm_jammer")
            assert(buff and buff.expire_t == 106 and buff.source_count == 1)
            assert(buff.mode == "jamming")

            Hooks.post._start_feedback_effect(feedback, 9)
            buff = kyohud.hudlist:get_buff("pocket_ecm_jammer")
            assert(buff.expire_t == 109 and buff.source_count == 2)
            assert(buff.mode == "mixed")

            Hooks.pre._stop_jammer_effect(jammer, false)
            jammer._jammer_data = nil
            buff = kyohud.hudlist:get_buff("pocket_ecm_jammer")
            assert(buff and buff.expire_t == 109 and buff.source_count == 1)
            assert(buff.mode == "feedback")
            Hooks.pre._stop_jammer_effect(jammer, false)
            assert(kyohud.hudlist:get_buff("pocket_ecm_jammer") ~= nil)

            Hooks.pre._stop_feedback_effect(feedback, false)
            feedback._jammer_data = nil
            assert(kyohud.hudlist:get_buff("pocket_ecm_jammer") == nil)
            assert(PlayerInventory.get_jammer_time == nil)
        ''')

    def test_pocket_ecm_ignores_failed_or_expired_starts_and_reset_clears_sources(self):
        lua = self.runtime(
            "lib/units/beings/player/playerinventory",
            "PlayerManager = {}; PlayerInventory = {}",
        )
        lua.execute('''
            local inventory = {_jammer_data = nil}
            Hooks.post._start_jammer_effect(inventory, 0)
            assert(kyohud.hudlist:get_buff("pocket_ecm_jammer") == nil)
            inventory._jammer_data = {effect = "jamming", t = 99}
            Hooks.post._start_jammer_effect(inventory, -1)
            assert(kyohud.hudlist:get_buff("pocket_ecm_jammer") == nil)
            inventory._jammer_data.t = 106
            Hooks.post._start_jammer_effect(inventory, 6)
            assert(kyohud.hudlist:get_buff("pocket_ecm_jammer") ~= nil)
            kyohud.hudlist:reset()
            assert(kyohud.hudlist:get_buff("pocket_ecm_jammer") == nil)
            assert(kyohud.hudlist:get_source_count("pocket_ecm_jammer") == 0)
        ''')

    def test_uppers_and_smoke_polling_is_bounded_and_multi_zone_safe(self):
        lua = self.runtime()
        lua.execute('''
            local scans = 0
            FirstAidKitBase = {GetFirstAidKit = function()
                scans = scans + 1
                return scans == 1 and {} or nil
            end}
            local pos, bad = {}, 0
            local unit = {position = function() return {} end,
                movement = function() return {m_pos = function() return pos end} end}
            local function inside(_, p)
                if p ~= pos then bad = bad + 1; error('not the movement position') end
                return true
            end
            local smoke1 = {
                _timer = 5,
                alive = function() return true end,
                is_in_smoke = inside,
                dodge_bonus = function() return 0.1 end,
                mine = function() return false end,
            }
            local smoke2 = {
                _timer = 8,
                alive = function() return true end,
                is_in_smoke = inside,
                dodge_bonus = function() return 0.2 end,
                mine = function() return false end,
            }
            local manager = {screens = {smoke1, smoke2}}
            function manager:player_unit() return unit end
            function manager:has_category_upgrade(category, upgrade)
                return category == "first_aid_kit" and upgrade == "first_aid_kit_auto_recovery"
            end
            function manager:smoke_screens() return self.screens end

            Hooks.post.update(manager, 100, 0.01)
            assert(scans == 1 and kyohud.hudlist:get_buff("uppers") ~= nil)
            local smoke = kyohud.hudlist:get_buff("smoke_screen_grenade")
            assert(smoke and smoke.source_count == 2 and math.abs(smoke.value - 0.3) < 0.000001)
            assert(smoke.expire_t == 108 and bad == 0)
            assert(kyohud.hudlist_catalog.definitions.smoke_screen_grenade.show_stack_count ~= true)
            Hooks.post.update(manager, 100.1, 0.1)
            assert(scans == 1)

            manager.screens = {smoke2}
            Hooks.post.update(manager, 100.3, 0.2)
            assert(kyohud.hudlist:get_buff("uppers") == nil)
            assert(kyohud.hudlist:get_buff("smoke_screen_grenade") ~= nil)
            manager.screens = {}
            Hooks.post.update(manager, 100.6, 0.3)
            assert(kyohud.hudlist:get_buff("smoke_screen_grenade") == nil)

            manager.has_category_upgrade = function() return false end
            Hooks.post.update(manager, 100.9, 0.3)
            assert(scans == 4)
        ''')

    def test_uppers_activates_for_allied_kit_without_local_skill(self):
        lua = self.runtime()
        lua.execute('''
            local scans = 0
            local last_position = nil
            local pos = {x = 0, y = 0, z = 0}
            local function valid_kit(p)
                scans = scans + 1
                last_position = p
                return {}
            end
            FirstAidKitBase = {GetFirstAidKit = valid_kit}
            local unit = {position = function() return pos end}
            local manager = {}
            function manager:player_unit() return unit end
            function manager:has_category_upgrade(category, upgrade)
                return false
            end
            function manager:smoke_screens() return {} end

            Hooks.post.update(manager, 100, 0.01)
            assert(scans == 1, "native query must run regardless of local skill")
            assert(last_position == pos, "player position must be forwarded to native query")
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must activate for allied eligible kit")

            FirstAidKitBase.GetFirstAidKit = valid_kit
            Hooks.post.update(manager, 100.25, 0.25)
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must be active before removal test")
            FirstAidKitBase.GetFirstAidKit = function(p) scans = scans + 1; last_position = p; return nil end
            Hooks.post.update(manager, 100.50, 0.25)
            assert(scans == 3)
            assert(kyohud.hudlist:get_buff("uppers") == nil, "no eligible kit must deactivate")

            FirstAidKitBase.GetFirstAidKit = valid_kit
            Hooks.post.update(manager, 100.75, 0.25)
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must be active before removal test")
            FirstAidKitBase.GetFirstAidKit = function(p) scans = scans + 1; last_position = p; error("native fail") end
            Hooks.post.update(manager, 101.0, 0.25)
            assert(scans == 5)
            assert(kyohud.hudlist:get_buff("uppers") == nil, "failing native query must deactivate safely")

            FirstAidKitBase.GetFirstAidKit = valid_kit
            Hooks.post.update(manager, 101.25, 0.25)
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must be active before removal test")
            FirstAidKitBase = nil
            Hooks.post.update(manager, 101.50, 0.25)
            assert(scans == 6, "missing FirstAidKitBase must not call native query")
            assert(kyohud.hudlist:get_buff("uppers") == nil, "missing class must deactivate")

            FirstAidKitBase = {GetFirstAidKit = valid_kit}
            Hooks.post.update(manager, 101.75, 0.25)
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must be active before removal test")
            FirstAidKitBase = {}
            Hooks.post.update(manager, 102.0, 0.25)
            assert(scans == 7, "missing GetFirstAidKit must not call native query")
            assert(kyohud.hudlist:get_buff("uppers") == nil, "missing method must deactivate")

            FirstAidKitBase = {GetFirstAidKit = valid_kit}
            Hooks.post.update(manager, 102.25, 0.25)
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must be active before removal test")
            local pre_scans = scans
            local dead_unit = {alive = false, position = function() return {} end}
            local dead_manager = {}
            function dead_manager:player_unit() return dead_unit end
            function dead_manager:smoke_screens() return {} end
            Hooks.post.update(dead_manager, 102.50, 0.25)
            assert(scans == pre_scans, "dead player must not trigger native scan")
            assert(kyohud.hudlist:get_buff("uppers") == nil, "dead player must deactivate")

            FirstAidKitBase = {GetFirstAidKit = valid_kit}
            Hooks.post.update(manager, 102.75, 0.25)
            assert(kyohud.hudlist:get_buff("uppers") ~= nil, "uppers must be active before removal test")
            pre_scans = scans
            local no_unit_manager = {}
            function no_unit_manager:player_unit() return nil end
            function no_unit_manager:smoke_screens() return {} end
            Hooks.post.update(no_unit_manager, 103.0, 0.25)
            assert(scans == pre_scans, "missing player unit must not trigger native scan")
            assert(kyohud.hudlist:get_buff("uppers") == nil, "missing player unit must deactivate")
        ''')

    def test_uppers_polling_does_not_query_local_upgrade(self):
        lua = self.runtime()
        lua.execute('''
            local upgrade_queries = 0
            local scans = 0
            FirstAidKitBase = {GetFirstAidKit = function()
                scans = scans + 1
                return {}
            end}
            local unit = {position = function() return {} end}
            local manager = {}
            function manager:player_unit() return unit end
            function manager:has_category_upgrade(category, upgrade)
                if category == "first_aid_kit" and upgrade == "first_aid_kit_auto_recovery" then
                    upgrade_queries = upgrade_queries + 1
                end
                return true
            end
            function manager:smoke_screens() return {} end

            Hooks.post.update(manager, 100, 0.01)
            Hooks.post.update(manager, 100.25, 0.25)
            Hooks.post.update(manager, 100.50, 0.25)
            assert(upgrade_queries == 0, "local first_aid_kit upgrade must not be queried")
            assert(scans == 3, "native proximity query must run each poll cycle")
        ''')

    def test_uppers_cooldown_requires_a_real_native_transition(self):
        lua = self.runtime(
            "lib/units/beings/player/playerdamage",
            "PlayerManager = {}; PlayerDamage = {}",
        )
        lua.execute('''
            local damage = {_uppers_elapsed = 20, _UPPERS_COOLDOWN = 20}
            damage._unit = {character_damage = function() return damage end}
            managers.player = {player_unit = function() return damage._unit end}
            Hooks.pre._check_bleed_out(damage)
            Hooks.post._check_bleed_out(damage)
            assert(kyohud.hudlist:get_buff("uppers_debuff") == nil)
            Hooks.pre._check_bleed_out(damage)
            damage._uppers_elapsed = 100
            Hooks.post._check_bleed_out(damage)
            local cooldown = kyohud.hudlist:get_buff("uppers_debuff")
            assert(cooldown and cooldown.expire_t == 120 and cooldown.duration == 20)
        ''')

    def test_contexts_install_exact_non_destructive_hooks_and_no_tag_team_listener(self):
        expected = {
            "lib/managers/playermanager": 25,
            "lib/units/beings/player/playerdamage": 7,
            "lib/units/beings/player/playerinventory": 4,
            "lib/utils/temporarypropertymanager": 2,
            "lib/player_actions/skills/playeractiontagteam": 0,
            "lib/unknown/context": 0,
        }
        setups = {
            "lib/managers/playermanager": "PlayerManager = {}",
            "lib/units/beings/player/playerdamage": "PlayerManager = {}; PlayerDamage = {}",
            "lib/units/beings/player/playerinventory": "PlayerManager = {}; PlayerInventory = {}",
            "lib/utils/temporarypropertymanager": "PlayerManager = {}; TemporaryPropertyManager = {}",
            "lib/player_actions/skills/playeractiontagteam": "PlayerManager = {}; PlayerAction = {TagTeam = {}, TagTeamTagged = {}}",
            "lib/unknown/context": "PlayerManager = {}",
        }
        for context, count in expected.items():
            with self.subTest(context=context):
                lua = self.runtime(context, setups[context])
                self.assertEqual(count, len(lua.globals().Hooks.installed))
                lua.execute(HUDLIST)
                self.assertEqual(count, len(lua.globals().Hooks.installed))

        source = HUDLIST
        self.assertNotIn("PlayerAction.TagTeam.Function =", source)
        self.assertNotIn("PlayerAction.TagTeamTagged.Function =", source)
        self.assertNotIn("CopDamage.register_listener", source)
        self.assertNotIn("get_jammer_time =", source)
        self.assertNotIn("managers.gameinfo", source)

    def test_mod_contexts_and_script_paths_are_exact(self):
        metadata = json.loads((ROOT / "mod.txt").read_text(encoding="utf-8-sig"))
        contexts = [
            hook["hook_id"] for hook in metadata["hooks"]
            if hook["script_path"] == "lua/hudlist.lua"
        ]
        self.assertEqual([
            "lib/managers/hudmanagerpd2",
            "lib/managers/playermanager",
            "lib/units/beings/player/playerdamage",
            "lib/units/beings/player/playerinventory",
            "lib/utils/temporarypropertymanager",
            "lib/units/beings/player/playermovement",
            "lib/units/beings/player/states/playerstandard",
        ], contexts)
        for hook in metadata["hooks"]:
            self.assertTrue((ROOT / hook["script_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
