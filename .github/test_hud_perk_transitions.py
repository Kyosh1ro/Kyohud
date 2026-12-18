"""End-to-end perk publications: assert what the HUD draws, not just lease state."""
import unittest

from test_hud_crew_remote_deck_writers import remote_deck_runtime


class CrewProgress(unittest.TestCase):
    def test_debt_split_zero_and_reactivation(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
        local card = C._cards[2]
        local ar, hp = card._deck_delayed_armor, card._deck_delayed_health
        local t = 1.4
        local function check(damage, armor, health)
            _crew_entry:set_delayed_damage(damage)
            for i = 0, 5 do
                if i > 0 then
                    t = t + .016
                    _KY_step_animations(.016)
                    R:update(managers.hud, t, .016)
                end
                assert(C._root:visible() and card.root:visible() and card:verify_deck())
                local function strip(native, owned, ratio)
                    assert(math.abs(native:color().r - ratio) < 1e-6)
                    assert(owned:visible() == (ratio > 0), 'stale or absent debt')
                    if ratio > 0 then
                        assert(native:alpha() == 0 and owned:alpha() > 0)
                        assert(math.abs(owned:w() - card._exp.hp_bg_geo.w * ratio) < .001, 'debt width')
                    else
                        assert(native:alpha() == 1, 'lease not released')
                    end
                end
                strip(_crew_delayed_armor, ar, armor)
                strip(_crew_delayed_health, hp, health)
            end
        end
        check(1.2, .8, .4); check(.9, .8, .1); check(.35, .35, 0); check(0, 0, 0)
        _crew_entry._armor_data = {current=0, total=0}
        check(.35, 0, .35); check(.12, 0, .12); check(0, 0, 0); check(.2, 0, .2)
        ''')

    def test_custom_is_progress_not_dodge_and_missing_meter_yields(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
        local c = C._cards[2]
        for _, v in ipairs({.8,.5,.2,0}) do
            managers.hud:set_teammate_custom_radial(2,{current=v,total=1})
            assert(_crew_custom:color().r == v)
            assert(c._deck_dodge:visible() == (v > 0) and c:verify_deck())
            if v > 0 then
                assert(c._deck_dodge_text:text() == tostring(v * 100).."%", 'custom percentage')
                assert(math.abs(c._deck_dodge:w()-v*c._hp_bg:w()) < .001)
                assert(_crew_custom:alpha() == 0)
            else assert(_crew_custom:alpha() == 1) end
        end
        local panel = _crew_radial:panel({name='radial_ability'})
        panel:set_shape(0,0,60,60); panel:set_visible(true); panel:set_alpha(.7)
        local function check(expected)
            R:_sync_crew_perkdeck(managers.hud,nil)
            assert(c._deck_hacker_fill:visible() == (expected ~= nil))
            assert(panel:alpha() == (expected and 0 or .7) and c:verify_deck())
            if expected then assert(c._deck_hacker_text:text() == expected) end
        end
        check(nil)
        local meter = panel:bitmap({name='ability_meter'})
        meter:set_visible(true); meter:set_alpha(1); meter:set_color(Color(1,.4,1,1))
        check('40%'); local read = meter.color
        meter.color = function() return nil end; check(nil)
        meter.color = read; meter:set_color(Color(1,.2,1,1)); check('20%')
        meter:set_visible(false); check(nil)
        ''')

    def test_unchanged_debt_does_not_recollect_team(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
        local sync, calls = R._sync_crew_perkdeck, 0
        R._sync_crew_perkdeck = function(...) calls = calls+1; return sync(...) end
        _crew_entry:set_delayed_damage(.3)
        assert(calls == 1 and _crew_delayed_armor:alpha() == 0)
        for i=1,30 do _crew_entry:set_delayed_damage(.3) end
        assert(calls == 1, 'unchanged debt re-collected')
        _crew_entry:set_delayed_damage(0)
        assert(calls == 2 and not C._cards[2]._deck_delayed_armor:visible())
        ''')

    def test_absorption_shows_each_amount_without_inventing_a_deck(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
        local c = C._cards[2]
        for _, v in ipairs({.4,.15,0}) do
            for _, leaf in ipairs({_crew_abs_shield, _crew_abs_health}) do
                leaf:set_color(Color(leaf:alpha(), leaf == _crew_abs_shield and v or v/2, 1, 1))
                leaf:set_visible(v > 0)
            end
            R:_sync_crew_perkdeck(managers.hud,nil)
            assert(c._deck_absorb_armor and c._deck_absorb_hp, 'missing absorption amounts')
            assert(c._deck_absorb_armor:visible() == (v > 0))
            assert(c._deck_absorb_hp:visible() == (v > 0))
            if v > 0 then
                assert(math.abs(c._deck_absorb_armor:w() - v*c._ar_bg:w()) < .001)
                assert(math.abs(c._deck_absorb_hp:w() - v/2*c._hp_bg:w()) < .001)
            end
            assert(c:verify_deck())
        end
        ''')

    def test_missing_absorption_ratio_keeps_native_intent(self):
        lua = remote_deck_runtime()
        lua.execute(r'''
        local leaf = _crew_abs_shield
        leaf:set_color(Color(.7,.35,1,1)); leaf:set_visible(true)
        R:_sync_crew_perkdeck(managers.hud,nil)
        assert(leaf:alpha()==0 and C._cards[2]._deck_absorb_armor:visible())
        leaf.color=function() error('unreadable') end
        R:_sync_crew_perkdeck(managers.hud,nil)
        assert(leaf:alpha()==.7 and not C._cards[2]._deck_absorb_armor:visible())
        ''')

    def test_reserve_capacity_is_not_stored_health(self):
        import test_hud_crew_deck_collection as collection
        lua = collection._runtime()
        lua.execute(collection.SETUP + r'''
        local bg = published[4]
        bg:set_color(Color(0,.65,1,1))
        rip:set_visible(false)
        R:_sync_crew_perkdeck(managers.hud,nil)
        assert(not card._deck_stoic_fill:visible() and card._deck_stoic_bg:visible(), 'stale reserve')
        assert(math.abs(card._deck_stoic_bg:w() - .65*card._ar_bg:w())<.001)
        assert(not card._deck_stoic_text:visible())
        rip:set_visible(true); rip:set_color(Color(.8,.3,1,1))
        R:_sync_crew_perkdeck(managers.hud,nil)
        assert(card._deck_stoic_text:text()=='30%' and card:verify_deck())
        ''')

    def test_black_copr_notches_are_not_radial_colors(self):
        import test_hud_crew_perkdeck as deck
        lua = deck._runtime()
        lua.execute(r'''
        local overlay=deck_radial:panel({name='copr_overlay_panel'})
        overlay:set_visible(true)
        for i=0,4 do
            local n=overlay:bitmap({name=tostring(i)})
            n:set_color(Color(.6,0,0,0)); n:set_visible(true)
        end
        R:_sync_crew_perkdeck(managers.hud,nil)
        local c=C._cards[2]
        assert(c._deck_copr_text:text()=='5/5' and c._deck_copr_fill:visible(), 'incorrect segment count')
        overlay:child('0'):set_visible(false)
        R:_sync_crew_perkdeck(managers.hud,nil)
        assert(not c._deck_copr_fill:visible() and overlay:child('1'):alpha()>.5,'partial overlay must yield')
        ''')


class ProviderTransitions(unittest.TestCase):
    @staticmethod
    def runtime():
        import test_hudlist_modern_buffs as buffs
        return buffs.HUDListModernBuffTests().runtime()

    def test_native_armor_break_protection_is_not_the_cooldown(self):
        lua = self.runtime()
        lua.execute(r'''
        local pm, p = PlayerManager, kyohud.hudlist
        local damage, unit = {}, {}
        function unit:character_damage() return damage end
        function pm:player_unit() return unit end
        managers.player=pm; alive=function(o) return o~=nil end
        local id='armor_break_invulnerable'
        pm._temporary_upgrades={temporary={}}
        function pm:temporary_upgrade_value() return 2 end
        for level, delay in ipairs({15,45}) do
            function pm:upgrade_level() return level end
            pm._temporary_upgrades.temporary[id]={expire_time=app_time+delay}
            Hooks.post.activate_temporary_upgrade(pm,'temporary',id)
            -- PlayerDamage assigns its timer AFTER PlayerManager returns.
            assert(not p:get_buff(id))
            damage._can_take_dmg_timer=2; p:update(1,app_time,3)
            assert(p:get_buff(id) and not p:get_buff(id).expire_t, 'missing protection')
            assert(p:get_buff(id..'_debuff').expire_t==app_time+delay)
            damage._can_take_dmg_timer=.1; p:update(20,app_time+1,19)
            assert(p:get_buff(id))
            if level==1 then damage._can_take_dmg_timer=0 else damage={_can_take_dmg_timer=1} end
            p:update(21,app_time+2,20)
            assert(not p:get_buff(id) and p:get_buff(id..'_debuff'))
            p:update(22,app_time+delay,21);assert(not p:get_buff(id..'_debuff'))
        end
        ''')

    def test_native_team_values_not_unlock_tiers(self):
        lua = self.runtime()
        lua.execute(r'''
        local p, pm = kyohud.hudlist, PlayerManager
        pm.team_upgrade_value = function() return .92 end
        pm._global = {team_upgrades={}}
        local notices = 0
        p:register_listener('count','buff','activate',function() notices = notices+1 end)
        for _, u in ipairs({{'damage_dampener','team_damage_reduction',1},
            {'stamina','passive_multiplier',3}, {'health','passive_multiplier',5},
            {'armor','multiplier',7}, {'health','hostage_multiplier',9},
            {'stamina','hostage_multiplier',9}, {'damage_dampener','hostage_multiplier',9},
            {'armor','passive_regen_time_multiplier',9,'armorer'}}) do
            local id = u[4] or 'crew_chief'
            local upgrade = {category=u[1],upgrade=u[2],value=1}
            Hooks.post.aquire_team_upgrade(pm,upgrade)
            Hooks.post.add_synced_team_upgrade(pm,2,u[1],u[2],1)
            local n = notices
            Hooks.post.add_synced_team_upgrade(pm,2,u[1],u[2],1)
            assert(p:get_team_source_count(id)==2 and p:get_buff(id).team_level==u[3],u[2])
            assert(notices==n,'duplicate team notification')
            p:remove_team_sources_for_peer(2)
            assert(p:get_team_source_count(id)==1)
            Hooks.post.unaquire_team_upgrade(pm,upgrade)
            assert(not p:get_buff(id))
        end
        ''')

    def test_team_level_two_and_local_downgrade(self):
        lua = self.runtime()
        lua.execute(r'''
        local pm, p = PlayerManager, kyohud.hudlist
        local u = {category='stamina',upgrade='passive_multiplier',value=2}
        tweak_data.upgrades.values={team={stamina={passive_multiplier={1.5,1.3}}}}
        pm._global = {team_upgrades={stamina={passive_multiplier=2}}}
        local function check(n, value)
            local b=p:get_buff('crew_chief')
            assert(p:get_team_source_count('crew_chief')==n, 'wrong contributors')
            assert(b and b.team_level==3 and b.value==value, 'wrong stamina')
        end
        Hooks.post.aquire_team_upgrade(pm,u); check(1,1.3)
        for _, level in ipairs({2,2,99}) do
            Hooks.post.add_synced_team_upgrade(pm,7,u.category,u.upgrade,level)
            check(2,1.3)
        end
        pm._global.team_upgrades.stamina.passive_multiplier=1
        Hooks.post.unaquire_team_upgrade(pm,u); check(2,1.5)
        pm._global.team_upgrades.stamina.passive_multiplier=nil
        Hooks.post.unaquire_team_upgrade(pm,u); check(1,1.3)
        p:remove_team_sources_for_peer(7)
        assert(not p:get_buff('crew_chief'))
        ''')

    def test_republish_repairs_missing_team_buff(self):
        lua = self.runtime()
        lua.execute(r'''
        local p = kyohud.hudlist
        local function publish()
            Hooks.post.add_synced_team_upgrade(PlayerManager,2,'armor','passive_regen_time_multiplier',1)
        end
        publish(); assert(p:get_buff('armorer'))
        p:event('buff','deactivate','armorer')
        assert(not p:get_buff('armorer') and p:get_team_source_count('armorer')==1)
        publish(); assert(p:get_buff('armorer'), 'missing aggregate')
        ''')

    def test_grinder_native_purge_and_unit_replacement(self):
        import test_hudlist_stacks_team as stacks
        lua = stacks.HUDListStacksTeamTests().runtime('lib/units/beings/player/playerdamage')
        lua.execute(r'''
        local p = kyohud.hudlist
        local function start()
            local d = {_damage_to_hot_stack={},_doh_data={tick_time=1}}
            Hooks.pre.add_damage_to_hot(d)
            d._damage_to_hot_stack[1]={next_tick=101,ticks_left=5}
            Hooks.post.add_damage_to_hot(d)
            return d
        end
        local a = start()
        assert(p:get_buff('grinder').stack_count==1)
        Hooks.post._check_bleed_out(a)
        assert(p:get_buff('grinder'))
        a._damage_to_hot_stack={}; Hooks.post._check_bleed_out(a)
        assert(not p:get_buff('grinder') and p:get_buff('grinder_debuff'))
        local b = start(); local c = start()
        assert(p:get_buff('grinder').stack_count==1)
        b._damage_to_hot_stack={}; Hooks.post.on_downed(b)
        assert(p:get_buff('grinder'))
        c._damage_to_hot_stack={}; Hooks.post.on_downed(c)
        assert(not p:get_buff('grinder'))
        ''')

    def test_second_ecm_recharge_survives_nested_completion(self):
        lua = self.runtime()
        lua.execute(r'''
        local pm = {_timers={replenish_grenades={t=200}}}
        local p, id = kyohud.hudlist, 'pocket_ecm_jammer_debuff'
        managers.blackmarket.equipped_grenade=function() return 'pocket_ecm_jammer' end
        Hooks.post.replenish_grenades(pm,100)
        assert(p:get_buff(id).expire_t==200)
        app_time=200; pm._timers.replenish_grenades={t=300}
        Hooks.post.replenish_grenades(pm,100)
        Hooks.post._on_grenade_cooldown_end(pm)
        assert(p:get_buff(id) and p:get_buff(id).expire_t==300, 'second deadline lost')
        pm._timers.replenish_grenades.t=294; Hooks.post.speed_up_grenade_cooldown(pm,6)
        assert(p:get_buff(id).expire_t==294)
        app_time=294; pm._timers.replenish_grenades=nil; Hooks.post._on_grenade_cooldown_end(pm)
        assert(not p:get_buff(id))
        ''')

    def test_copycat_equipped_ecm_and_live_switch(self):
        from test_buff_order_aggregates import make_runtime
        for deck in (21, 23):
            lua = make_runtime()
            lua.execute(r'''
            local deck, equipped = ..., 'pocket_ecm_jammer'
            managers={skilltree={get_specialization_value=function() return deck end},
                blackmarket={equipped_grenade=function() return equipped end},
                network={session=function() return {local_peer=function() return {id=function() return 2 end} end} end},
                player={get_synced_grenades=function() return {amount=1,grenade=equipped} end,
                    get_grenade_amount=function() return 1 end,get_timer_remaining=function() return 17 end}}
            tweak_data=tweak_data or {}; tweak_data.skilltree={specializations={[deck]={}}}
            local h, id=kyohud,'pocket_ecm_jammer_debuff'
            h._gameinfo_bridge_active=true
            h:handle_buff_event('activate',id,{t=100,expire_t=117,duration=17},'buff')
            assert(h._buffs[id]); h:RefreshHackerPocketECMStatus()
            assert(h._buffs[id] and h:EquippedPerkDeckEntry().value_text=='x1','ECM presentation')
            equipped='tag_team'; h:RefreshHackerPocketECMStatus()
            assert(not h._buffs[id] and not h:EquippedPerkDeckEntry().value_text)
            ''', deck)


class LocalActivities(unittest.TestCase):
    @staticmethod
    def runtime(projectile):
        import test_hud_hacker_active as h
        lua = h._runtime()
        tag = projectile == 'tag_team'
        fixture = h.HACKER_FIXTURE.replace('guis/dlcs/joy/textures/pd2/hud_pocket_ecm_jammer',
                                           'tag_team' if tag else 'guis/dlcs/copr/textures/pd2/hud_copr_ability')
        fixture = fixture.replace('"pocket_ecm_jammer", 1, 2', '"pocket_ecm_jammer", 0, 1')
        fixture = fixture.replace('pocket_ecm_jammer', projectile).replace(
            'ability = true, base_cooldown = 100',
            'ability = "tag_team", base_cooldown = 60' if tag else 'ability = true, base_cooldown = 40')
        lua.execute(fixture)
        lua.globals().RequiredScript = 'lib/managers/hudmanagerpd2'
        lua.execute(h._read(h.EQUIPMENT_PATH))
        lua.execute(h.HACKER_PREPARE)
        lua.execute(r'''
        pm = managers.player
        pm._temporary_upgrades={temporary={}}
        function pm:has_activate_temporary_upgrade(cat, key)
            local effect = self._temporary_upgrades[cat][key]
            return effect and effect.expire_time > app_now or false
        end
        app_now = 75
        PlayerAction = {TagTeam={Priority=1}}
        actions = {}; pm._coroutine_mgr={_coroutines={actions}}
        function publish(left,total)
            assert(HUDManager.activate_teammate_ability_radial(_m,HUDManager.PLAYER_PANEL,left,total)
                == 'native_ability_radial_applied')
        end
        function covered(id, left, total)
            local source = _E:get_local_ability_activity_source()
            assert(source and source.projectile_id==id and source.remaining==left,'missing local proof')
            assert(_E._root:visible() and _E._visible_rows[6] and _E._rows[6]._value:text()==left..'s')
            assert(math.abs(_E._rows[6]._progress - left/total)<.001)
            assert(_ability_parent:visible() and _ability_parent:alpha()==.73)
            assert(not _ability_meter:visible() and not _ability_icon:visible() and _ability_sentinel:visible())
        end
        function fallback()
            assert(not _E:get_local_ability_activity_source())
            local snap = _E:get_snapshot()
            assert(not (snap.activity and snap.activity.active), "stale activity snapshot")
            assert(not _E._visible_rows[6] and not _E._rows[6]._root:visible(), "stale row")
            assert(_ability_meter:visible() and _ability_icon:visible() and _ability_sentinel:visible())
        end
        ''')
        return lua

    def test_activity_proof_stays_private_and_registry_replacement_yields(self):
        for projectile in ('tag_team', 'copr_ability'):
            self.runtime(projectile).execute(r'''
            actions.tag_team={arg={{},player_unit}}
            pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
            publish(6); covered(...,6,6)
            local source = _E:get_local_ability_activity_source()
            assert(not (source.registry or source.session or source.player_unit or source.equipment),
                'renderer received private provenance')
            pm._global.synced_grenades={}
            _R:update(_m,2.01,.01); fallback()
            ''', projectile)

    def test_owner_tag_extension_and_replaced_coroutine(self):
        self.runtime('tag_team').execute(r'''
        actions.tag_team={arg={player_unit,{}}}; publish(12,12); fallback()
        actions.tag_team={arg={{},player_unit}}; publish(12,12); covered('tag_team',12,12)
        _game_clock:set_time(1004); publish(9,12); covered('tag_team',9,12)
        _game_clock:set_time(1005); _R:update(_m,2.01,.01); covered('tag_team',8,12)
        actions.tag_team={arg={{},player_unit}}; _R:update(_m,2.02,.01); fallback()
        ''')

    def test_leech_expiry_and_early_end(self):
        for duration in (6,10):
            self.runtime('copr_ability').execute(r'''
            local duration = ...
            publish(duration); fallback()
            local temporary=pm._temporary_upgrades.temporary
            temporary.copr_ability={expire_time=app_now+duration}
            publish(duration); covered('copr_ability',duration,duration)
            app_now=app_now+duration; _R:update(_m,2.01,.01); fallback()
            temporary.copr_ability={expire_time=app_now+duration}
            publish(duration); covered('copr_ability',duration,duration)
            temporary.copr_ability=nil; publish(0); fallback()
            _R:update(_m,2.02,.01); fallback()
            ''',duration)

    def test_activity_probe_tracks_events_and_throttled_checks(self):
        import test_hud_residual_probe as probe
        for projectile in ('tag_team', 'copr_ability'):
            lua=self.runtime(projectile)
            lua.execute(probe.INSTALL_CLOCK_AND_LOG_COUNTERS)
            probe._rearm_with_sentinel(lua)
            lua.execute(r'''
            local id=...
            actions.tag_team={arg={{},player_unit}}
            pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
            _R:update(_m,10,.05); _R:update(_m,15,.05)
            local p=_R._residual_probe
            assert(p.active and p.phases.perk_event, 'missing phase')
            local previous=p.phases.perk_event.count
            publish(6); covered(id,6,6)
            assert(p.phases.perk_event.count==previous+1)
            local checks=p.phases.perk_throttled.count
            _R:update(_m,15.01,.01); covered(id,6,6)
            assert(p.phases.perk_throttled.count>checks)
            _R:update(_m,15.1,.09); assert(p.phases.perk_present.count>0)
            _R:update(_m,35.1,.05)
            assert(p.done and table.concat(log_texts):find('perk_event 1 ',1,true))
            local reads=clock_reads
            publish(6); assert(clock_reads==reads)
            ''', projectile)

    def test_leech_native_notch_counts(self):
        import test_hud_player_copr_replacement as c
        for n in (5,10):
            lua, ok = c._lua(setup=c.SETUP)
            self.assertTrue(ok)
            setup=c.COPR_PRELIM.replace('NOTCH_COUNT = 5', f'NOTCH_COUNT = {n}')
            active=c.COPR_ACTIVE.split('_copr_positive_markers =')[0]
            lua.execute(setup + active.replace('mount_copr(true, 0.2)', f'mount_copr(true, {1/n})') + r'''
            assert(_copr_positive_verify and _copr_positive_visible and _copr_positive_alphas)
            assert(_copr_positive_lease_count == NOTCH_COUNT)
            assert(#P._gauge._copr_markers == NOTCH_COUNT and marker_map(P._gauge, expected_notch_visibility()))
            ''')
