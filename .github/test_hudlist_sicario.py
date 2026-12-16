"""Sicario and smoke through the classic provider, bridge, HUD ticks and panel."""
import unittest

from test_buff_order_aggregates import make_runtime


class SicarioTests(unittest.TestCase):
    def setUp(self):
        self.lua = make_runtime()
        self.lua.execute('''
            game_t, app_t = 100, 1000
            TimerManager.game = function() return {time=function() return game_t end} end
            Application.time = function() return app_t end
            RequiredScript = 'lib/managers/playermanager'
            dofile(ModPath .. 'lua/hudlist.lua')
            RequiredScript = 'lib/managers/hudmanagerpd2'
            dofile(ModPath .. 'lua/ky_killfeed_render.lua')
            kh, provider, hook = kyohud, kyohud.hudlist, Hooks.callbacks
            gain, cd, smoke, total = 'sicario_dodge', 'sicario_dodge_debuff',
                'smoke_screen_grenade', 'total_dodge_chance'
            tweak_data.menu = {}
            tweak_data.upgrades = {values={player={dodge_shot_gain={{.2,4}}}}}
            tweak_data.player = {damage={DODGE_INIT=0}}
            pos, kit_pos, damage = {}, {}, {}
            movement = {running=function() return false end, crouching=function() return false end,
                zipline_unit=function() end, m_pos=function() return pos end}
            unit = {movement=function() return movement end, position=function() return kit_pos end,
                character_damage=function() return damage end}
            pm = {player_unit=function() return unit end, body_armor_value=function() return .05 end,
                _smoke_screen_effects={}, upgrade={.2,4}, multiplier=1}
            managers.player = pm
            function pm:smoke_screens() return self._smoke_screen_effects end
            function pm:upgrade_value(_, name, default)
                if name == 'dodge_shot_gain' then return self.upgrade end
                if name == 'sicario_multiplier' then return self.multiplier end
                return default
            end
            -- Preserve Lua's truthy zero and the original getter return across the real PostHook.
            function pm:_dodge_shot_gain(value)
                if value then self._dodge_shot_gain_value = value end
                local result = self._dodge_shot_gain_value or 0
                hook.KyoHUD_HUDList_UpdateSicario(self, value)
                if not value then return result end
            end
            function pm:skill_dodge_chance() return self:_dodge_shot_gain() end
            local noop = function() end
            frames = 0
            kh._panel = {w=function() return 1920 end, h=function() return 1080 end,
                clear=function() labels = {}; frames = frames + 1 end, gradient=noop, polyline=noop, rect=noop,
                text=function(_, p) labels[p.text] = true end,
                bitmap=function() return {set_color=noop, set_alpha=noop, set_rotation=noop} end}
            PlayerBase = {PLAYER_INFO_HUD_PD2=1}
            local script = {panel={w=kh._panel.w, h=kh._panel.h}}
            managers.hud = {script=function() return script end}
            assert(kh:ensure_panel(false) and kh:TryRegisterGameInfoBridge())
            function tick(dt) hook.KH_UpdateHUD(managers.hud, game_t, dt) end
        ''')

    def test_getters_and_nested_hud_reads_never_renew_or_rebuild(self):
        self.lua.execute('''
            pm:_dodge_shot_gain(.2)
            local start = assert(kh._buffs[gain])
            local timer = assert(kh._buffs[cd])
            local calls, event = 0, provider.event
            function provider:event(source, name, id, ...)
                if id == gain or id == cd then calls = calls + 1 end
                return event(self, source, name, id, ...)
            end
            app_t = 1500; provider:update(); assert(timer.t_end == 104)
            game_t = 103
            assert(pm:_dodge_shot_gain() == .2 and pm:_dodge_shot_gain(false) == .2)
            tick(.5)
            assert(calls == 0, 'getter published ' .. calls .. ' events')
            assert(labels['25%'] and labels['1.0'] and kh._buffs[gain] == start)
            assert(kh._buffs[cd] == timer and provider:get_buff(cd).expire_t == 104)
            game_t = 104; tick(.05)
            assert(not provider:get_buff(cd) and not kh._buffs[cd])
            game_t = 105; tick(.5)
            assert(not provider:get_buff(cd) and kh._buffs[gain] == start)
            pm:_dodge_shot_gain(.2); assert(provider:get_buff(cd).expire_t == 109)
            game_t = 106; pm:_dodge_shot_gain(.2)
            assert(provider:get_buff(cd).expire_t == 110)
            pm:_dodge_shot_gain(0); assert(not provider:get_buff(gain) and not kh._buffs[gain])
            calls = 0; assert(pm:_dodge_shot_gain() == 0 and calls == 0)
            assert(provider:get_buff(cd).expire_t == 110)
        ''')

    def test_native_duration_is_never_based_on_application_time(self):
        self.lua.execute('''
            local clock = TimerManager.game
            pm.upgrade = {.2,6}
            TimerManager.game = function() error('game timer unavailable') end
            pm:_dodge_shot_gain(.2)
            assert(provider:get_buff(gain) and not provider:get_buff(cd))
            TimerManager.game = clock; game_t = 105
            pm:_dodge_shot_gain(.2)
            local timer = assert(provider:get_buffs()[cd])
            assert(timer.clock == 'game' and timer.expire_t == 111)
            TimerManager.game = nil; app_t = 3000; provider:update()
            pm:_dodge_shot_gain(); assert(timer.expire_t == 111)
            TimerManager.game = clock; game_t = 111; provider:update(); assert(not provider:get_buff(cd))
        ''')

    def smoke_fixture(self):
        self.lua.execute('''
            bad, zones, positions, kits, smoke_events = 0, 0, 0, 0, 0
            function movement:m_pos() positions = positions + 1; return pos end
            FirstAidKitBase = {GetFirstAidKit=function(p)
                kits = kits + 1; if p ~= kit_pos then bad = bad + 1 end
            end}
            function zone(mine, remaining, value, duration, chance)
                local z = {_timer=remaining, inside=true, owner=mine, bonus=value,
                    data={duration=duration, dodge_chance=chance or .5}}
                function z:alive() return self._timer ~= nil end
                function z:mine() return self.owner end
                function z:dodge_bonus() return self.bonus end
                function z:is_in_smoke(p)
                    zones = zones + 1
                    if not pos or p ~= pos or not self:alive() then
                        bad = bad + 1; error('invalid smoke query')
                    end
                    return self.inside, 'test', self.data
                end
                table.insert(pm._smoke_screen_effects, z)
                return z
            end
            provider:register_listener('smoke_test','buff',nil,function(_, id)
                if id == smoke then smoke_events = smoke_events + 1 end
            end)
            function poll(t)
                game_t = t; hook.KyoHUD_HUDList_UpdatePositionBuffs(pm,t)
            end
            pm.multiplier = 2
        ''')

    def test_strict_smoke_positions_overlap_partial_expiry_and_live_perimeter(self):
        self.smoke_fixture()
        self.lua.execute('''
            pm:_dodge_shot_gain(.2)
            assert(provider:get_buff(gain).value == .2, 'multiplier outside local smoke')
            local mine = zone(true,10,.1,10)
            local ally = zone(false,3,.1,10)
            zone(false,nil,.1,10)
            poll(100); kh:draw()
            assert(bad == 0 and zones == 2 and positions == 1 and kits == 1)
            local first = assert(provider:get_buffs()[smoke])
            assert(first.provenance == 'mixed' and first.source_count == 2 and first.value == .1)
            assert(first.expire_t == 110 and first.duration == 10 and smoke_events == 1)
            local card = assert(kh._buffs[smoke])
            assert(not card.stack_text and labels['10.0'] and not labels.x2 and labels['0.4'])
            poll(100.24); assert(positions == 1 and zones == 2 and kits == 1)
            mine._timer, ally._timer = 9.75, 2.75; poll(100.25)
            assert(zones == 4 and positions == 2 and kits == 2 and smoke_events == 1)
            mine._timer, ally._timer = 8.00000001, 1; poll(102); kh:draw()
            assert(kh._buffs[smoke] == card and smoke_events == 1 and labels['8.0'])
            assert(math.abs(kh.ResolveBuffState(card, game_t).progress - .8) < .00001)
            mine._timer, ally._timer = 7, nil; poll(103)
            assert(first.source_count == 1 and first.provenance == 'local' and first.value == 0)
            assert(first.expire_t == 110 and first.duration == 10 and smoke_events == 2)
            mine.inside = false; poll(103.25); kh:draw()
            assert(not provider:get_buff(smoke) and not kh._buffs[smoke] and labels['0.2'])
            mine.inside = true; mine._timer = 6.5; poll(103.5)
            assert(provider:get_buff(smoke).duration == 10 and kh._buffs[smoke].t_end == 110)
            game_t = 110; provider:update(); assert(not kh._buffs[smoke] and not kh._buffs[cd])
            mine._timer = nil; poll(110); assert(provider:get_buff(gain).value == .2 and bad == 0)
        ''')

    def test_smoke_changes_reprice_only_a_real_gain_and_reset_clears_ownership(self):
        self.smoke_fixture()
        self.lua.execute('''
            local a = zone(true,5,.1,10)
            poll(100); assert(not provider:get_buff(gain))
            pm:_dodge_shot_gain(.2); assert(provider:get_buff(gain).value == .4)
            local b = zone(true,7,.1,10)
            poll(100.25); assert(provider:get_buff(gain).value == .8)
            assert(provider:get_buff(cd).expire_t == 104)
            b.owner = false; poll(100.5); assert(provider:get_buff(gain).value == .4)
            a.inside = false; poll(100.75); assert(provider:get_buff(gain).value == .2)
            assert(provider:get_buff(smoke).provenance == 'allied')
            local old = unit; unit = nil; poll(101)
            assert(not provider:get_buff(smoke) and not provider:get_buff(gain))
            unit = old; pos = nil; poll(101.25); assert(not provider:get_buff(smoke) and bad == 0)
            unit = setmetatable({}, {__index=old}); pos = {}; poll(101.5)
            assert(provider:get_buff(smoke) and provider:get_buff(gain).value == .2)
            pm:_dodge_shot_gain(0); a.inside = true; poll(101.75)
            assert(not provider:get_buff(gain) and provider:get_buff(cd).expire_t == 104)
            pm:_dodge_shot_gain(.2); kh:ResetHeistCombatState(true)
            pm._smoke_screen_effects = {}; poll(1); assert(not next(provider:get_buffs()))
            assert(not kh._buffs[gain] and not kh._buffs[smoke] and not kh._buffs[cd])
            assert(bad == 0)
        ''')

    def test_native_skill_and_first_matching_smoke_are_distinct_layers(self):
        self.smoke_fixture()
        self.lua.execute('''
            local skill, reads = .1, 0
            function pm:skill_dodge_chance()
                reads = reads + 1
                return skill + self:_dodge_shot_gain()
            end
            tweak_data.projectiles = {smoke_screen_grenade={dodge_chance=.5}}
            damage._temporary_dodge, damage._temporary_dodge_t = .05, 101
            pm:_dodge_shot_gain(.2)
            local function shown(t, label)
                game_t = t; local before = reads; tick(.5)
                assert(reads == before + 1 and bad == 0, 'wrong position or repeated native skill')
                assert(kh._buffs[total].value_text == label and labels[label] and labels.Dodge, label)
            end
            shown(100, '40%')
            local a = zone(true, 5, .1, 10, .3); a.inside = false
            shown(100.5, '40%')
            a.inside = true; skill = .45 -- native skill already includes the local multiplier
            shown(101, '79%')
            local b = zone(false, 5, .1, 10, .5)
            skill = .55; shown(101.5, '86%')
            a.inside = false; skill = .15; shown(102, '70%')
            b.inside = false; skill = .1; shown(102.5, '35%')
            assert(provider:get_buff(cd).expire_t == 104)
        ''')

    def test_incomplete_sources_never_display_init_as_a_total_and_recover(self):
        self.smoke_fixture()
        self.lua.execute('''
            tweak_data.player.damage.DODGE_INIT = .02
            local z = zone(false, 10, 0, 10, .5)
            z.inside = false
            local function check(expected)
                tick(.5)
                assert(not labels['2%'] and bad == 0)
                if expected then assert(labels[expected] and kh._buffs[total].value_text == expected)
                else assert(not labels.Dodge and not kh._buffs[total]) end
            end
            check('7%'); local p = pos; pos = nil; check(); pos = p; check('7%')
            local u = unit; unit = nil; check(); unit = setmetatable({}, {__index=u}); check('7%')
            z.inside = true; z.data = nil; check(); z.data = {dodge_chance=.5}
            local old = pm.skill_dodge_chance; pm.skill_dodge_chance = function() error('missing') end
            check(); pm.skill_dodge_chance = old; z.inside = false; check('7%')
            local read = z.is_in_smoke; z.is_in_smoke = function() error('lost effect') end
            check(); z.is_in_smoke = read; check('7%')
            kh._BUFF_TOGGLE_SET = {[total]=true}; kh.settings[total] = false
            local n = zones; check(); assert(zones == n)
            kh.settings[total] = true; check('7%')
            pm._smoke_screen_effects = {}; unit = nil; check()
        ''')

    def test_position_transition_refreshes_only_dodge_on_first_draw_not_on_throttle(self):
        self.smoke_fixture()
        self.lua.execute('''
            local reads, other = 0, 0
            local z = zone(true, 10, .1, 10)
            function pm:skill_dodge_chance()
                reads = reads + 1
                return self:_dodge_shot_gain() + (z.inside and .15 or .05)
            end
            function pm:damage_reduction_skill_multiplier() other = other + 1; return 1 end
            pm:_dodge_shot_gain(.2); poll(100); tick(.5)
            assert(labels['70%'] and reads == 1 and other > 0)
            local prev, draws = other, frames
            z.inside = false; poll(100.25); tick(.01)
            assert(reads == 1 and frames == draws)
            tick(.05)
            assert(labels['30%'] and reads == 2 and frames == draws + 1, 'stale after leaving smoke')
            assert(other == prev and not kh._buffs[smoke])
            tick(.05); assert(reads == 2 and other == prev)
            z.inside, z._timer = true, 9.5; poll(100.5)
            kh._bridge_delayed_sync_acc = 1.99; tick(.4)
            assert(labels['70%'] and kh._bridge_delayed_sync_done and reads == 3 and other > prev)
            tick(.05); assert(reads == 3, 'sync replayed a completed transition')
            pm:_dodge_shot_gain(0); tick(.05); assert(labels['60%'] and reads == 4)
        ''')


    def test_settings_sync_and_renewal_refresh_each_live_target_once_without_rebuilding(self):
        self.smoke_fixture()
        self.lua.execute('''
            local z = zone(true,10,.1,10)
            function pm:body_armor_value() return .1 end
            pm:_dodge_shot_gain(.2); poll(100); tick(.5)
            local a, b, c = assert(kh._buffs[gain]), assert(kh._buffs[cd]), assert(kh._buffs[smoke])
            local seen, built = 0, 0
            local refresh, add = kh._refresh_source_target, kh.add_buff
            local ids = {[gain]=true, [cd]=true, [smoke]=true}
            function kh:_refresh_source_target(id, ...)
                if ids[id] then seen = seen + 1 end
                return refresh(self, id, ...)
            end
            function kh:add_buff(id, ...)
                local old = self._buffs[id]
                add(self, id, ...)
                if ids[id] and self._buffs[id] ~= old then built = built + 1 end
            end
            kh._BUFF_TOGGLE_SET = {[total]=true}
            kh.settings[total] = false; kh:RefreshHUD()
            assert(not labels.Dodge and seen == 3, 'target refreshes: '..seen)
            kh.settings[total] = true; kh:RefreshHUD()
            assert(labels['65%'] and seen == 6 and built == 0)
            game_t = 101; pm:_dodge_shot_gain(.2)
            assert(seen == 7 and kh._buffs[cd] == b and b.t_end == 105 and b.duration == 4)
            z._timer = 8; poll(102); tick(.05)
            assert(labels['3.0'] and labels['8.0'] and seen == 7)
            z.owner, z._timer = false, 7.75; poll(102.25); tick(.05)
            assert(kh._buffs[gain] == a and kh._buffs[smoke] == c and labels['0.2'])
            assert(built == 0 and seen == 9 and c.duration == 10 and c.t_end == 110)
        ''')

    def test_rounding_tail_expires_once_then_tracks_native_removal_between_polls(self):
        self.smoke_fixture()
        self.lua.execute('''
            local z = zone(true, 1, .1, 10)
            function pm:skill_dodge_chance()
                return self:_dodge_shot_gain() * (z:alive() and 2 or 1) + .05
            end
            pm:_dodge_shot_gain(.2); poll(100); tick(.5)
            assert(labels['75%'] and labels['0.4'] and smoke_events == 1)
            -- Subtracting dt can leave a positive residual smaller than the ULP of game_t.
            z._timer = 1e-15; poll(101); tick(.05)
            assert(not kh._buffs[smoke] and labels['75%'])
            local before, checks = kits, positions
            z._timer = nil; pm._smoke_screen_effects = {}; poll(101.01); tick(.05)
            assert(labels['30%'] and labels['0.2'], 'expired effect left a stale gain or total')
            assert(kits == before and positions == checks and smoke_events == 2)
            assert(provider:get_buff(cd).expire_t == 104 and bad == 0)
        ''')

    def test_native_rounding_at_half_points_without_a_matching_zone(self):
        self.smoke_fixture()
        self.lua.execute('''
            -- LuaJIT reference labels from the final native roll with zero smoke dodge.
            local armor = .025
            function pm:body_armor_value() return armor end
            tick(.5); assert(labels['3%'] and labels.Dodge, 'empty collection')
            local z = zone(true, 5, 0, 10); z.inside = false
            armor = .075
            tick(.5); assert(labels['7%'] and bad == 0, 'outside smoke')
        ''')

    def test_equal_aggregates_do_not_hide_a_different_native_smoke_order(self):
        self.smoke_fixture()
        self.lua.execute('''
            local left = zone(false, 5, .1, 10)
            local middle = zone(true, 10, 0, 10)
            local right = zone(false, 5, .1, 10)
            right.inside = false
            local reads, skill = 0, .85
            function pm:skill_dodge_chance() reads = reads + 1; return skill end
            poll(100); tick(.5); assert(labels['95%'] and reads == 1)
            local card = assert(kh._buffs[smoke])
            -- Same winner, count, provenance and allied bonus; the native result changes.
            left.inside, right.inside, skill = false, true, .75
            middle._timer = 9.75; poll(100.25); tick(.05)
            assert(labels['90%'] and reads == 2, 'stale mixed order')
            middle._timer = 9.5; poll(100.5); tick(.05)
            assert(reads == 2, 'stable order refreshed')
            middle.data.dodge_chance = .3
            middle._timer = 9.25; poll(100.75); tick(.05)
            assert(labels['86%'] and reads == 3 and bad == 0)
            assert(smoke_events == 1 and kh._buffs[smoke] == card and card.t_end == 110)
        ''')
