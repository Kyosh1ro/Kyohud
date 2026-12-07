"""Independent game/application clocks through native hooks, bridge and actual HUD draw."""
import unittest

from test_buff_order_aggregates import make_runtime


class BuffClockDomainTests(unittest.TestCase):
    def setUp(self):
        self.lua = make_runtime()
        self.lua.execute('''
            game_t, app_t = 100, 1000
            TimerManager.game = function() return {time=function() return game_t end} end
            Application.time = function() return app_t end
            tweak_data.menu = {}; tweak_data.upgrades = {morale_boost_time=10}
            TemporaryPropertyManager = {}; PlayerMovement = {}; PlayerDamage = {}
            for _, ctx in ipairs({'lib/units/beings/player/playermovement',
                    'lib/utils/temporarypropertymanager', 'lib/managers/playermanager',
                    'lib/units/beings/player/playerdamage'}) do
                RequiredScript = ctx; dofile(ModPath .. 'lua/hudlist.lua')
            end
            RequiredScript = 'lib/managers/hudmanagerpd2'
            dofile(ModPath .. 'lua/ky_killfeed_render.lua')
            local noop = function() end
            kyohud._panel = {w=function() return 1920 end, h=function() return 1080 end,
                clear=function() labels = {} end, gradient=noop, polyline=noop, rect=noop,
                text=function(_, p) labels[p.text] = true end,
                bitmap=function() return {set_color=noop, set_alpha=noop, set_rotation=noop} end}
            provider, hook = kyohud.hudlist, Hooks.callbacks
        ''')

    def test_game_deadline_survives_late_bridge_and_application_jump(self):
        self.lua.execute('''
            hook.KyoHUD_HUDList_InspireMoraleBoost({})
            assert(provider:get_buff('inspire').expire_t == 110)
            game_t, app_t = 103, 1400
            assert(kyohud:TryRegisterGameInfoBridge())
            local card = kyohud._buffs.inspire
            assert(card and card.t_end == 110, 'game-time Inspire missing on bridge replay')
            kyohud:draw(); assert(labels['7.0'])
            app_t = 2000; provider:update(); kyohud:draw()
            assert(kyohud._buffs.inspire == card and labels['7.0'])
            game_t = 110; provider:update(); kyohud:draw()
            assert(not provider:get_buff('inspire') and not kyohud._buffs.inspire and not labels['7.0'])
        ''')

    def test_application_property_tracks_native_deadline_even_while_game_clock_stops(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local manager = {_properties={bloodthirst_reload_speed={1.5, 1008}}}
            hook.KyoHUD_HUDList_ActivateTemporaryProperty(manager, 'bloodthirst_reload_speed')
            local source = assert(provider:get_buff('bloodthirst_aced'))
            assert(source.duration == 8, 'application property duration: ' .. tostring(source.duration))
            local card = assert(kyohud._buffs.bloodthirst_aced)
            -- Game and application can advance at different rates in either direction.
            game_t, app_t = 120, 1003; provider:update(); kyohud:draw()
            assert(kyohud._buffs.bloodthirst_aced == card and labels['5.0'])
            app_t = 1007; provider:update(); kyohud:draw(); assert(labels['1.0'])
            app_t = 1008; provider:update(); kyohud:draw()
            assert(not provider:get_buff('bloodthirst_aced') and not kyohud._buffs.bloodthirst_aced)
        ''')

    def test_biker_and_grinder_expire_on_different_clocks(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            tweak_data.upgrades.damage_to_hot_data = {stacking_cooldown=1.5}
            local pm = {_wild_kill_triggers={999}}; local damage = {_damage_to_hot_stack={}, _doh_data={tick_time=2}}
            hook.KyoHUD_HUDList_BikerSnapshot(pm); pm._wild_kill_triggers={1002,1004}; hook.KyoHUD_HUDList_BikerEmit(pm)
            hook.KyoHUD_HUDList_GrinderSnapshot(damage); damage._damage_to_hot_stack={{next_tick=102,ticks_left=2}}
            hook.KyoHUD_HUDList_GrinderEmit(damage)
            assert(provider:get_buff('biker').stack_count == 2 and provider:get_buff('grinder').stack_count == 1)
            assert(provider:get_buff('grinder_debuff').expire_t == 1001.5)
            app_t = 1002; provider:update()
            assert(not provider:get_buff('grinder_debuff') and provider:get_buff('grinder'))
            assert(provider:get_buff('biker').stack_count == 1, 'Biker stack ignored application expiry')
            assert(kyohud._buffs.biker and kyohud._buffs.grinder)
            game_t = 104; provider:update()
            assert(not kyohud._buffs.grinder and not provider:get_buff('grinder') and kyohud._buffs.biker)
            app_t = 1004; provider:update(); assert(not kyohud._buffs.biker and not provider:get_buff('biker'))
        ''')

    def test_application_clock_loss_keeps_last_readout_then_recovers(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            hook.KyoHUD_HUDList_ActivateTemporaryProperty(
                {_properties={bloodthirst_reload_speed={1.5, 1008}}}, 'bloodthirst_reload_speed')
            app_t = 1003; kyohud:draw(); assert(labels['5.0'])
            local read_app = Application.time
            Application.time = function() error('temporarily unavailable') end
            game_t = 200; provider:update(); kyohud:draw()
            assert(provider:get_buff('bloodthirst_aced') and labels['5.0'], 'lost application clock aged a live buff')
            provider:event('buff','activate','missing_clock',{clock='application',duration=5})
            assert(not provider:get_buff('missing_clock'), 'invalid timing leaked a provider entry')
            Application.time = read_app; app_t = 1007; kyohud:draw(); assert(labels['1.0'])
            app_t = 1008; provider:update(); assert(not kyohud._buffs.bloodthirst_aced)
        ''')

    def test_missing_game_clock_does_not_expire_game_stacks_or_block_application(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            hook.KyoHUD_HUDList_InspireMoraleBoost({})
            local native_game = TimerManager.game
            assert(provider:add_timed_stack('grinder',{t=100,expire_t=104}))
            assert(provider:set_source('pocket_ecm_jammer','mine',{expire_t=110}))
            hook.KyoHUD_HUDList_ActivateTemporaryProperty(
                {_properties={bloodthirst_reload_speed={1.5, 1008}}}, 'bloodthirst_reload_speed')
            TimerManager.game = function() error('temporarily unavailable') end
            app_t = 1008; provider:update()
            assert(not provider:get_buff('bloodthirst_aced'))
            assert(provider:get_buff('inspire') and provider:get_buff('grinder')
                and provider:get_source_count('pocket_ecm_jammer') == 1, 'application time purged game deadlines')
            TimerManager.game = native_game; game_t = 110; provider:update()
            assert(not provider:get_buff('inspire') and not provider:get_buff('grinder')
                and provider:get_source_count('pocket_ecm_jammer') == 0)
        ''')

    def test_reactivation_as_persistent_discards_prior_deadline(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            provider:event('buff','activate','inspire',{clock='application',duration=5})
            assert(kyohud._buffs.inspire.t_end)
            provider:event('buff','activate','inspire',{})
            game_t, app_t = 300, 1800; provider:update(); kyohud:draw()
            local card = assert(kyohud._buffs.inspire)
            assert(card.persistent and not card.t_end and not card.application_expiry)
        ''')

    def test_expiry_callbacks_cannot_remove_a_buff_renewed_in_the_same_batch(self):
        self.lua.execute('''
            provider:event('buff','activate','first',{duration=1})
            provider:event('buff','activate','second',{clock='application',duration=1})
            local notices = 0
            provider:register_listener('renew','buff','deactivate',function(_, id, data)
                notices = notices + 1
                local expected = notices == 1 and id == 'second' and app_t or game_t
                assert(data.t == expected, 'wrong notification clock')
                if notices == 1 then
                    renewed = id == 'first' and 'second' or 'first'
                    provider:event('buff','activate',renewed,{duration=8})
                end
            end)
            game_t, app_t = 101, 1001; provider:update()
            assert(notices == 1 and provider:get_buff(renewed), 'pending expiry discarded synchronous renewal')
            game_t = 109; provider:update(); assert(notices == 2 and not provider:get_buff(renewed))
        ''')

    def test_explicit_game_deadline_cannot_originate_on_application_time(self):
        self.lua.execute('''
            local native_game = TimerManager.game
            TimerManager.game = function() error('temporarily unavailable') end
            provider:event('buff','activate','known_game',{clock='game',duration=5})
            assert(not provider:get_buff('known_game'), 'explicit game timer borrowed application time')
            assert(not provider:add_timed_stack('grinder',{clock='game',duration=5}))
            hook.KyoHUD_HUDList_InspireMoraleBoost({}); assert(not provider:get_buff('inspire'))
            assert(not provider:set_source('pocket_ecm_jammer','mine',{expire_t=1200}))
            TimerManager.game = native_game
            hook.KyoHUD_HUDList_InspireMoraleBoost({}); assert(provider:get_buff('inspire').expire_t == 110)
        ''')

    def test_untagged_reactivation_converts_once_and_drops_previous_clock(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            kyohud:handle_buff_event('activate','inspire',{clock='game',t=100,expire_t=110})
            kyohud:handle_buff_event('activate','inspire',{t=1000,expire_t=1005,duration=5})
            local card = assert(kyohud._buffs.inspire)
            assert(card.t_end == 105 and not card.application_expiry, 'legacy deadline retained game provenance')
            app_t = 2000; kyohud:draw(); assert(labels['5.0'])
        ''')

    def test_longest_source_can_change_clock_without_a_new_publication(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            kyohud:handle_buff_event('activate','inspire',{clock='game',expire_t=110}, 'first')
            kyohud:handle_buff_event('activate','inspire',{clock='application',expire_t=1012}, 'other')
            local card = assert(kyohud._buffs.inspire)
            app_t = 1005; kyohud:draw()
            assert(kyohud._buffs.inspire == card and card.t_end == 110, 'longest remaining game source lost')
            game_t = 109; kyohud:draw(); assert(card.t_end == 116 and labels['7.0'])
            app_t = 1013; kyohud:draw(); assert(card.t_end == 110 and labels['1.0'])
            game_t = 110; kyohud:draw(); assert(not kyohud._buffs.inspire)
        ''')

    def test_partial_expiry_listeners_run_after_all_stacks_are_compacted(self):
        self.lua.execute('''
            for _,id in ipairs({'biker','grinder'}) do
                for _,t in ipairs({101,103}) do assert(provider:add_timed_stack(id,{expire_t=t})) end
            end
            local notices = 0
            provider:register_listener('insert','buff','set_stack_count',function(_,id)
                assert(provider:get_buff('biker').stack_count == 1 and provider:get_buff('grinder').stack_count == 1,
                    'synchronous publication interrupted the buff traversal')
                provider:event('buff','activate','fresh_'..id,{duration=10}); notices = notices + 1
            end)
            game_t = 101; provider:update()
            assert(notices == 2 and provider:get_buff('fresh_biker') and provider:get_buff('fresh_grinder'))
        ''')

    def test_value_refresh_during_clock_outage_keeps_last_observed_remaining(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            provider:event('buff','activate','inspire',{clock='application',duration=8})
            app_t = 1003; kyohud:draw(); assert(labels['5.0'])
            local read_app = Application.time
            Application.time = nil
            for i = 1, 2 do
                provider:event('buff','set_value','inspire',{value=i})
                game_t = game_t + 10; kyohud:draw()
                assert(labels['5.0'], 'value-only refresh restarted unavailable application timer')
            end
            Application.time = read_app; app_t = 1007; kyohud:draw(); assert(labels['1.0'])
        ''')

    def test_persistent_state_and_deadline_clearing_need_no_native_clock(self):
        self.lua.execute('''
            provider:event('buff','activate','inspire',{clock='game', duration=3})
            local native_game, native_app, reads = TimerManager.game, Application.time, 0
            local function missing() reads=reads+1; error('unavailable') end
            TimerManager.game, Application.time = missing, missing
            provider:event('buff','set_duration','inspire',{})
            assert(not provider:get_buff('inspire').expire_t, 'timer clearing retained obsolete deadline')
            managers.player={has_category_upgrade=function(_,_,k) return k=='passive_health_regen' end,
                upgrade_value=function() return .1 end}
            local d={get_real_health=function() return 5 end, _max_health=function() return 10 end}
            hook.KyoHUD_HUDList_UpdatePassiveRegen(d)
            assert(provider:get_buff('muscle_regen').interval == 5 and reads == 0)
            provider:event('buff','deactivate','muscle_regen')
            provider:register_listener('remove','buff','activate',function(_,id)
                if id=='muscle_regen' then provider:event('buff','deactivate',id) end
            end)
            hook.KyoHUD_HUDList_UpdatePassiveRegen(d); assert(not provider:get_buff('muscle_regen'))
            TimerManager.game, Application.time = native_game, native_app
            game_t=110; provider:update(); assert(provider:get_buff('inspire'))
        ''')

    def test_legacy_duration_replaces_its_old_absolute_deadline(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            kyohud:handle_buff_event('activate','inspire',{t=1000,expire_t=1010})
            app_t = 1002
            kyohud:handle_buff_event('set_duration','inspire',{t=1002,duration=3})
            kyohud:draw(); assert(labels['3.0'], 'legacy absolute deadline survived duration replacement')
        ''')

    def test_game_clock_recovery_presents_only_still_live_sources(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local native_game = TimerManager.game
            TimerManager.game = nil
            for _,id in ipairs({'inspire','overkill'}) do
                provider:event('buff','activate',id,{clock='application',duration=8})
            end
            assert(not kyohud._buffs.inspire, 'no invented game origin during outage')
            provider:event('buff','deactivate','overkill'); kyohud:draw()
            TimerManager.game = native_game; app_t=1003; game_t=132
            kyohud:draw()
            local card=assert(kyohud._buffs.inspire); assert(labels['5.0'] and not kyohud._buffs.overkill)
            kyohud:draw(); assert(kyohud._buffs.inspire == card, 'replayed a recovered buff twice')
            app_t=1008; provider:update(); assert(not kyohud._buffs.inspire)
        ''')

    def test_sicario_native_cooldown_expires_only_on_game_time(self):
        self.lua.execute('''
            tweak_data.upgrades.values={player={dodge_shot_gain={{.2,4}}}}
            local pm={_dodge_shot_gain_value=.2,upgrade_value=function() return 1 end}
            hook.KyoHUD_HUDList_UpdateSicario(pm,.2)
            app_t=1200; game_t=103; hook.KyoHUD_HUDList_UpdateSicario(pm); provider:update()
            assert(provider:get_buff('sicario_dodge_debuff').expire_t == 104)
            game_t=104; provider:update(); assert(not provider:get_buff('sicario_dodge_debuff'))
        ''')

    def test_stack_deadlines_survive_an_aggregate_duration_message(self):
        for id_, clock, explicit in (('grinder', 'game', False), ('biker', 'application', False),
                                      ('grinder', 'game', True), ('biker', 'application', True)):
            with self.subTest(id=id_, explicit=explicit):
                self.lua.globals().id, self.lua.globals().clock = id_, clock
                self.lua.globals().explicit = explicit
                self.lua.execute('''
                    provider:reset(); game_t, app_t = 100, 1000
                    local end_t = clock == 'game' and 104 or 1004
                    assert(provider:add_timed_stack(id, {clock=clock,expire_t=end_t}))
                    provider:event('buff','set_duration',id,{})
                    local function tick() if explicit then provider:update(game_t,app_t) else provider:update() end end
                    if clock == 'game' then app_t=2000 else game_t=2000 end
                    tick(); assert(provider:get_buff(id).stack_count == 1, 'other clock expired the charge')
                    if clock == 'game' then game_t=end_t else app_t=end_t end
                    tick(); assert(not provider:get_buff(id), 'orphaned stack after its own deadline')
                ''')

    def test_reentrant_first_stack_activation_cannot_publish_stale_state(self):
        self.lua.execute('''
            local counts, activations = {}, 0
            provider:register_listener('replace','buff','activate',function(_,id)
                activations = activations + 1
                if activations == 1 then
                    provider:event('buff','deactivate',id)
                    assert(provider:add_timed_stack(id,{expire_t=110}))
                end
            end)
            provider:register_listener('observe','buff','set_stack_count',function(_,id,data)
                counts[#counts+1] = data.expire_t
            end)
            assert(provider:add_timed_stack('grinder',{expire_t=104}))
            assert(provider:get_buff('grinder').expire_t == 110)
            assert(#counts == 1 and counts[1] == 110, 'superseded stack insertion still published')
        ''')

    def test_unanchored_tagged_duration_is_rejected_without_replacing_live_timer(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local function event(ev,id,data) kyohud:handle_buff_event(ev,id,data) end
            event('activate','inspire',{clock='game',expire_t=112})
            local card = assert(kyohud._buffs.inspire)
            local native_app, native_game = Application.time, TimerManager.game
            Application.time = nil
            event('set_duration','inspire',{clock='application',duration=5})
            event('activate','overkill',{clock='application',duration=5})
            game_t=104; kyohud:draw()
            assert(kyohud._buffs.inspire == card and labels['8.0'] and not kyohud._buffs.overkill,
                'untimestamped application duration used the game clock')
            Application.time=native_app; TimerManager.game=nil
            event('activate','overkill',{clock='game',duration=5})
            TimerManager.game=native_game; game_t=107; kyohud:draw()
            assert(not kyohud._buffs.overkill and labels['5.0'], 'unanchored game timer returned after outage')
            event('set_duration','inspire',{clock='application',duration=4})
            game_t=150; app_t=1001; kyohud:draw(); assert(labels['3.0'])
        ''')

    def test_unknown_application_deadlines_retry_only_on_recovery(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local refresh = kyohud._refresh_source_target
            local calls, clock_reads = 0, 0
            kyohud._refresh_source_target=function(self,...) calls=calls+1; return refresh(self,...) end
            Application.time=function() clock_reads=clock_reads+1; error('application clock unavailable') end
            local function add(id,e) kyohud:handle_buff_event('activate',id,{clock='application',expire_t=e}) end
            add('inspire',1008); add('overkill',1003); add('bloodthirst_aced',1009)
            kyohud:handle_buff_event('deactivate','bloodthirst_aced')
            assert(not kyohud._buffs.inspire and not kyohud._buffs.overkill)
            calls,clock_reads=0,0
            for i=1,5 do game_t=game_t+1; kyohud:draw() end
            assert(calls==0 and clock_reads<=5, 'repeated per-source work while awaiting one clock')
            Application.time=function() clock_reads=clock_reads+1; return app_t end
            app_t=1003; clock_reads=0; kyohud:draw()
            assert(kyohud._buffs.inspire and labels['5.0'], 'live absolute deadline never recovered')
            assert(not kyohud._buffs.overkill and not kyohud._buffs.bloodthirst_aced)
            assert(calls==2 and clock_reads==1, 'recovery should process just live source IDs, once')
            app_t=1008; kyohud:draw(); assert(not kyohud._buffs.inspire and calls==2)
            clock_reads=0; kyohud:draw(); assert(clock_reads==0, 'clock still polled after pending work ended')
        ''')

    def test_legacy_value_updates_do_not_move_the_projected_game_deadline(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local function event(ev,data) kyohud:handle_buff_event(ev,'inspire',data) end
            event('activate',{t=1000,expire_t=1010})
            assert(kyohud._buffs.inspire.t_end==110)
            app_t=1005; game_t=101; event('set_value',{value=2}); kyohud:draw()
            assert(labels['9.0'], 'value-only legacy update reprojected an unchanged deadline')
            -- A differently timed source on the same card cannot overwrite the first conversion.
            kyohud:handle_buff_event('activate','inspire',{clock='game',expire_t=120},'second')
            app_t=1100; game_t=103; kyohud:handle_buff_event('deactivate','inspire',nil,'second')
            kyohud:draw(); assert(labels['7.0'])
            event('set_duration',{duration=4}); app_t=1200; game_t=104; event('set_progress',{progress=.5})
            kyohud:draw(); assert(labels['3.0'])
            game_t=107; kyohud:draw(); assert(not kyohud._buffs.inspire)
        ''')

    def test_action_metadata_does_not_replace_a_timer(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local function action(ev,data) kyohud:handle_buff_event(ev,'inspire',data,'gameinfo_action') end
            action('activate',{clock='application',t=1000,duration=8})
            action('set_data',{clock='game',t=101,value=3})
            game_t,app_t=140,1003; kyohud:draw()
            assert(labels['5.0'], 'action metadata replaced or retagged its live deadline')
            app_t=1008; kyohud:draw(); assert(not kyohud._buffs.inspire)
        ''')

    def test_scalar_activation_cannot_retime_live_native_stacks(self):
        self.lua.execute('''
            assert(provider:add_timed_stack('grinder',{clock='game',expire_t=104}))
            provider:event('buff','activate','grinder',{clock='application',duration=9,stack_count=22,value=3})
            local b=provider:get_buff('grinder')
            assert(b.clock=='game' and b.expire_t==104 and b.stack_count==1 and b.value==3,
                'scalar activation replaced derived stack data or lost its value')
            app_t=2000; provider:update(); assert(provider:get_buff('grinder'))
            game_t=104; provider:update(); assert(not provider:get_buff('grinder'))
        ''')

    def test_nested_append_during_first_activation_notifies_final_count_once(self):
        self.lua.execute('''
            local counts={}
            provider:register_listener('append','buff','activate',function(_,id)
                assert(provider:add_timed_stack(id,{expire_t=110}))
            end)
            provider:register_listener('count','buff','set_stack_count',function(_,id,b)
                counts[#counts+1]=b.stack_count
            end)
            assert(provider:add_timed_stack('grinder',{expire_t=104}))
            assert(#counts==1 and counts[1]==2, 'nested append published the same count twice')
            game_t=104; provider:update(); assert(#counts==2 and counts[2]==1)
        ''')

    def test_listeners_never_receive_an_event_superseded_during_its_dispatch(self):
        self.lua.execute('''
            local id, resurrected, old_activate, old_deactivate='grinder',false,0,0
            local function on_activate(_,key,data)
                if data.expire_t~=104 then return end
                old_activate=old_activate+1
                if old_activate==1 then provider:event('buff','deactivate',key) end
            end
            local function on_deactivate(_,key)
                old_deactivate=old_deactivate+1
                if not resurrected then resurrected=true; assert(provider:add_timed_stack(key,{expire_t=110})) end
            end
            -- Whichever listener is first performs the change; pairs order is irrelevant.
            for _,name in ipairs({'a','b'}) do
                provider:register_listener(name,'buff','activate',on_activate)
                provider:register_listener(name,'buff','deactivate',on_deactivate)
            end
            assert(provider:add_timed_stack(id,{expire_t=104}))
            assert(provider:get_buff(id).expire_t==110 and old_activate==1 and old_deactivate==1,
                'a later listener received a superseded activation or deactivation')
        ''')

    def test_explicit_legacy_expiry_waits_for_a_real_clock_even_with_duration_hint(self):
        self.lua.execute('''
            assert(kyohud:TryRegisterGameInfoBridge())
            local sample=Application.time; Application.time=nil
            for _,p in ipairs({{'inspire',1005},{'overkill',1010}}) do
                kyohud:handle_buff_event('activate',p[1],{expire_t=p[2],duration=10})
            end
            kyohud:handle_buff_event('activate','bloodthirst_aced',{expire_t=1012,duration=1})
            game_t=101; kyohud:draw()
            assert(labels['9.0'] and not kyohud._buffs.bloodthirst_aced, 'legacy duration hint suppressed')
            game_t=102; kyohud:handle_buff_event('set_value','overkill',{value=1}); kyohud:draw()
            assert(kyohud._buffs.overkill.t_end==110 and labels['8.0'], 'legacy duration hint restarted')
            local sample_game=TimerManager.game; TimerManager.game=nil
            app_t=1005; Application.time=sample; kyohud:draw(); TimerManager.game=sample_game; kyohud:draw()
            assert(not kyohud._buffs.inspire and labels['5.0'] and kyohud._buffs.overkill.t_end==107,
                'legacy duration hint was cached as an absolute clock sample')
            assert(kyohud._buffs.bloodthirst_aced and labels['7.0'], 'expired estimate blocked real deadline')
            app_t=1200; game_t=103; kyohud:handle_buff_event('set_value','overkill',{value=2})
            kyohud:draw(); assert(labels['4.0'])
            game_t=107; kyohud:draw(); assert(not kyohud._buffs.overkill)
        ''')

    def test_nested_count_publications_supersede_only_the_same_entry(self):
        for mode, expected in (('append','1,2,2'), ('back_to_one','1,2,2,1,1'), ('other_id','1,1')):
            with self.subTest(mode=mode):
                self.lua.globals().mode, self.lua.globals().expected = mode, expected
                self.lua.execute('''
                    provider:reset(); game_t=100; local seen={}
                    local function observe(_,id,data)
                        if id~='grinder' then return end
                        seen[#seen+1]=data.stack_count
                        if #seen==1 then
                            if mode=='other_id' then
                                assert(provider:add_timed_stack('biker',{clock='application',expire_t=1009}))
                            else
                                assert(provider:add_timed_stack(id,{expire_t=102}))
                                if mode=='back_to_one' then game_t=102; provider:update() end
                            end
                        end
                    end
                    provider:register_listener('one','buff','set_stack_count',observe)
                    provider:register_listener('two','buff','set_stack_count',observe)
                    assert(provider:add_timed_stack('grinder',{expire_t=104}))
                    assert(table.concat(seen,',')==expected, 'outdated count dispatch: '..table.concat(seen,','))
                ''')
