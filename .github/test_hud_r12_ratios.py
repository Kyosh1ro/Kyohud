"""T4: follow the two independent Yakuza thresholds through the visible row."""
import os
import unittest

from test_classic_render import runtime
from test_hud_r12_shared import DISPATCH


SETUP = r'''
    PlayerManager={_global={upgrades={player={}}},_players={}}
    PlayerDamage={_max_health_reduction=1, _health=100,_revives=3}
    managers.player=PlayerManager;pm=managers.player;dm=PlayerDamage
    player={character_damage=function() return dm end};pm._players[1]=player;dm._unit=player
    function pm:check_skills() end
    function pm:player_unit() return self._players[1] end
    function pm:player_destroyed(i) self._players[i]=nil end
    function pm:spawned_player(i,u) self._players[i]=u end
    function pm:get_hostage_bonus_addend() return 0 end
    function pm:fixed_health_regen() return 0 end
    function dm:get_real_health() return self._health end
    function dm:_max_health() return 100 end
    function dm:_check_update_max_health() end
    function dm:_send_set_health() end
    function dm:_set_health_effect() end
    function dm:need_revive() return self._bleed_out or self._incapacitated end
    function dm:_upd_health_regen() end
    function Application:digest_value(x) return x end
    function math.clamp(v,a,b) return math.min(b,math.max(v,a)) end
    function managers.hud:set_player_health(data) last=data; pubs=pubs+1 end
    pubs=0
    tweak_data.vr={heartbeat_time=2}
    tweak_data.upgrades={player_damage_health_ratio_threshold=.5, values={player={
        movement_speed_damage_health_ratio_multiplier={.2}, armor_regen_damage_health_ratio_multiplier={.2,.4,.6},
        armor_regen_damage_health_ratio_threshold_multiplier={2}, movement_speed_damage_health_ratio_threshold_multiplier={2},
        damage_health_ratio_multiplier={1}}}}
    skills=pm._global.upgrades.player
    skills.armor_regen_damage_health_ratio_multiplier=3;skills.movement_speed_damage_health_ratio_multiplier=1
    skills.armor_regen_damage_health_ratio_threshold_multiplier=1;skills.movement_speed_damage_health_ratio_threshold_multiplier=1
'''

PORTABLE = r'''
    function dm:on_downed() self._damage_to_hot_stack={} end
    function dm:_check_bleed_out()
        if self._health==0 and not self.defer_down then
            self._bleed_out=true
            self:on_downed()
        end
    end
    function dm:set_health(x)
        self._health=x
        managers.hud:set_player_health({current=x,total=self:_max_health()})
    end
    function dm:health_ratio() return self:get_real_health()/self:_max_health() end
    function pm:has_category_upgrade(c,k) return self._global.upgrades[c][k]~=nil end
    function pm:upgrade_value(c,k,d)
        local level=self._global.upgrades[c][k]
        if level then return tweak_data.upgrades.values[c][k][level] end
        return d
    end
    function pm:get_damage_health_ratio(r,c)
        local threshold=self:upgrade_value('player',c..'_damage_health_ratio_threshold_multiplier',1)*.5
        return math.max(0,1-r/threshold)
    end
'''

OBSERVE = r'''
    local ratio=pm.get_damage_health_ratio
    reads=0
    function pm:get_damage_health_ratio(r,c)
        reads=reads+1
        if c==broken then error('unreadable '..c) end
        return ratio(self,r,c)
    end
    function install(context)
        RequiredScript=context
        dofile(ModPath..'lua/hudlist.lua');dofile(ModPath..'lua/hudlist.lua')
    end
    local d,m='lib/units/beings/player/playerdamage','lib/managers/playermanager'
    if reverse then install(m);install(d) else install(d);install(m) end
    init();provider=kh.hudlist
    function expect(face,n)
        tick(clock+.06,.06)
        local out={}
        for _,p in ipairs(leaves('text')) do
            if p.layer==102 then
                out[#out+1]=p.label
                local _,_,w=p:text_rect();assert(w<=p.width and p.height>0)
                while p~=native do assert(alive(p) and p.alpha>0);p=p.parent end
            end
        end
        table.sort(out)
        local value=table.concat(out,'/')
        assert(value==face,'expected ['..face..'], got ['..value..']')
        assert(#leaves('bitmap')==n)
    end
'''


def ratios(reverse=False, stock=False):
    vm = runtime()
    vm.globals().reverse = reverse
    vm.execute(SETUP)
    if stock:
        from test_hud_r12_side_effects import dispatcher, methods
        vm.execute(dispatcher())
        vm.execute(methods('managers/playermanager.lua', 'PlayerManager:player_unit', 'PlayerManager:upgrade_value',
                           'PlayerManager:has_category_upgrade', 'PlayerManager:get_damage_health_ratio',
                           'PlayerManager:_get_damage_health_ratio_threshold'))
        vm.execute(methods('units/beings/player/playerdamage.lua', 'PlayerDamage:health_ratio', 'PlayerDamage:set_health',
                           'PlayerDamage:_check_bleed_out', 'PlayerDamage:on_downed', 'PlayerDamage:need_revive'))
        # Expose only actual class methods to SuperBLT. Unrelated hooks do not run.
        vm.execute('''
            local function unused() error('unrelated player callback') end
            dm.add_damage_to_hot=unused
            for key in ([[_dodge_shot_gain _on_grenade_cooldown_end _on_messiah_recharge_event
                activate_temporary_upgrade activate_temporary_upgrade_by_level add_synced_team_upgrade
                aquire_team_upgrade chk_wild_kill_counter count_down_player_minions count_up_player_minions
                deactivate_temporary_upgrade disable_cooldown_upgrade on_headshot_dealt peer_dropped_out
                remove_property replenish_grenades set_property set_synced_cocaine_stacks speed_up_grenade_cooldown
                start_custom_cooldown unaquire_team_upgrade update use_messiah_charge]]):gmatch('%S+') do
                pm[key]=unused
            end
        ''')
    else:
        vm.execute(DISPATCH + PORTABLE)
    vm.execute(OBSERVE)
    return vm


class HealthRatioLifecycle(unittest.TestCase):
    def test_hud_reset_reconstructs_only_current_sources_at_constant_health(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                ratios(reverse).execute('''
                    dm:set_health(25);expect('+15%/-45%',2)
                    assert(last.current==25 and last.total==100 and pubs==1)
                    skills.armor_regen_damage_health_ratio_threshold_multiplier=nil
                    init();expect('+15%/-30%',2);assert(pubs==1)
                    local before=reads
                    dm:set_health(25);expect('+15%/-30%',2);assert(reads==before and pubs==2)
                    player.dead=true;init();expect('',0)
                    player.dead=nil;dm:set_health(25);expect('+15%/-30%',2)
                ''')

    def test_zero_before_bleedout_and_no_revival_of_a_downed_sample(self):
        ratios().execute('''
            skills.damage_health_ratio_multiplier=1
            dm:set_health(25);expect('+15%/+50%/-45%',3)
            dm:set_health(0);expect('+100%/+20%/-60%',3)
            dm.defer_down=true;dm:_check_bleed_out();expect('+100%/+20%/-60%',3)
            assert(not dm:need_revive())
            dm.defer_down=false;dm:_check_bleed_out();expect('',0);assert(dm:need_revive())
            pm:check_skills();expect('',0);init();expect('',0)
            dm._bleed_out=nil;dm:set_health(25);expect('+15%/+50%/-45%',3)
            skills.damage_health_ratio_multiplier=nil;pm:check_skills();expect('+15%/-45%',2)
            player.dead=true;pm:check_skills();expect('',0)
            player.dead=nil;pm:check_skills();expect('+15%/-45%',2)
        ''')

    def test_regeneration_is_not_owned_by_a_departed_player(self):
        ratios().execute('''
            dm:set_health(25);expect('+15%/-45%',2)
            skills.passive_health_regen=1;tweak_data.upgrades.values.player.passive_health_regen={.03}
            dm._health_regen_update_timer=4;dm:_upd_health_regen();tick(clock+.06,.06)
            assert(provider:get_buff('muscle_regen') and provider:get_buff('muscle_regen').value==0.03)
            assert(#leaves('bitmap')==3)
            local stop=provider:get_buff('muscle_regen').expire_t
            dm._health_regen_update_timer=stop-clock
            init();assert(provider:get_buff('muscle_regen') and provider:get_buff('muscle_regen').expire_t==stop)
            pm:player_destroyed(1);dm:_upd_health_regen();expect('',0)
            dm:set_health(25);expect('',0)
            dm._health_regen_update_timer=4;pm:spawned_player(1,player);tick(clock+.06,.06)
            assert(provider:get_buff('muscle_regen') and provider:get_buff('muscle_regen').value==0.03)
            assert(#leaves('bitmap')==3)
        ''')

    def test_regen_retry_uses_the_current_countdown_not_a_new_interval(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                ratios(reverse).execute('''
                    for k in pairs(skills) do skills[k]=nil end
                    skills.passive_health_regen=1;tweak_data.upgrades.values.player.passive_health_regen={.03}
                    dm._health_regen_update_timer=4;dm:set_health(25);tick(clock,.06)
                    assert(label('3% / 5s'));local due=clock+4
                    local good=player.character_damage;player.character_damage=function() end
                    init();player.character_damage=good
                    dm._health_regen_update_timer=3.94;tick(clock+.06,.06)
                    assert(label('3% / 5s') and label('3.9'),'missing Muscle after reload')
                    assert(math.abs(provider:get_buff('muscle_regen').expire_t-due)<.001)
                    pm:player_destroyed(1);dm:_upd_health_regen();expect('',0)
                ''')

    def test_invalid_ratio_and_unreadable_down_do_not_invent_health_bonuses(self):
        for fault in ('negative', 'lost', 'unknown'):
            with self.subTest(fault=fault):
                vm = ratios()
                vm.globals().fault = fault
                vm.execute('''
                    dm:set_health(25);expect('+15%/-45%',2)
                    local ratio,down=dm.health_ratio,dm.need_revive
                    if fault=='negative' then dm.health_ratio=function() return -.3 end
                    elseif fault=='lost' then dm.need_revive=function() error('state lost') end
                    else dm.need_revive=function() return 0 end end
                    dm:set_health(25);expect('',0)
                    dm.health_ratio,dm.need_revive=ratio,down
                    dm:set_health(25);expect('+15%/-45%',2)
                ''')

    def test_wrong_extension_cannot_claim_a_new_occupant_during_bind_or_retry(self):
        for retry in (True, False):
            with self.subTest(retry=retry):
                vm = ratios()
                vm.globals().retry = retry
                vm.execute('''
                    dm:set_health(25);expect('+15%/-45%',2)
                    pm:player_destroyed(1);expect('',0)
                    local current
                    local unit={character_damage=function() return current end}
                    if not retry then current=dm end
                    pm:spawned_player(1,unit);current=dm
                    dm:set_health(25);expect('',0)
                    current=setmetatable({_unit=unit},{__index=dm})
                    current:set_health(75);expect('+5%/-15%',2)
                    dm:set_health(0);dm:_check_bleed_out();expect('+5%/-15%',2)
                ''')

    def test_missing_unit_cannot_resurrect_regen_or_ratios(self):
        ratios().execute('''
            skills.passive_health_regen=1;tweak_data.upgrades.values.player.passive_health_regen={.03}
            dm._health_regen_update_timer=4;dm:set_health(25);tick(clock,.06)
            assert(label('3% / 5s'));pm:player_destroyed(1);expect('',0)
            dm._unit=nil;pm.player_unit=nil;dm:_upd_health_regen()
            dm:set_health(25);dm:_check_bleed_out();tick(clock+.06,.06)
            assert(not provider:get_buff('muscle_regen') and #leaves('bitmap')==0,'unbound damage')
        ''')

    def test_ratio_loss_and_retry_do_not_poison_other_categories(self):
        ratios().execute('''
            dm:set_health(25);expect('+15%/-45%',2)
            local good=dm.health_ratio
            dm.health_ratio=function() return 0/0 end;dm:set_health(25);expect('',0)
            dm.health_ratio=good;dm:set_health(25);expect('+15%/-45%',2)
            broken='armor_regen';dm:set_health(75);expect('+5%',1)
            broken=nil;dm:set_health(75);expect('+5%/-15%',2)
            local before=reads;dm:set_health(75);assert(reads==before)
            dm:set_health(100);expect('',0)
        ''')

    def test_despawn_then_early_spawn_does_not_inherit_the_previous_sample(self):
        ratios().execute('''
            dm:set_health(25);expect('+15%/-45%',2)
            pm:player_destroyed(2);expect('+15%/-45%',2)
            pm:player_destroyed(1);expect('',0)
            local other=setmetatable({},{__index=dm})
            local replacement={character_damage=function() return other end}
            other._unit=replacement
            other:set_health(75);pm:spawned_player(1,replacement);expect('+5%/-15%',2)
            dm:set_health(10);dm:_upd_health_regen();expect('+5%/-15%',2)
            dm:set_health(0);dm:_check_bleed_out();expect('+5%/-15%',2)
            dm._bleed_out=false;pm:spawned_player(1,player);dm:set_health(25);expect('+15%/-45%',2)
            dm:set_health(0);dm:_check_bleed_out();expect('',0)
        ''')

    @unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
    def test_native_final_health_and_both_dynamic_thresholds(self):
        ratios(stock=True).execute('''
            dm:set_health(75);expect('+5%/-15%',2)
            skills.movement_speed_damage_health_ratio_threshold_multiplier=nil
            pm:check_skills();expect('-15%',1)
            skills.armor_regen_damage_health_ratio_threshold_multiplier=nil
            pm:check_skills();expect('',0)
            skills.movement_speed_damage_health_ratio_threshold_multiplier=1
            pm:check_skills();expect('+5%',1)
            dm._max_health_reduction=.3
            assert(dm:set_health(99));expect('+14%/-24%',2)
            assert(last.current==30 and last.total==100 and pubs==2)
            init();expect('+14%/-24%',2);assert(pubs==2)
            assert(dm:set_health(99)==false);expect('+14%/-24%',2)
        ''')
