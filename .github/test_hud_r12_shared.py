"""F2.9: accepted team data through the real provider, bridge and buff row."""
import unittest

from test_classic_render import runtime


# The PM accepts a clamped, absolute amount, not the sender's delta. Keep this
# boundary separate from the provider so that a re-read during PreHook fails.
PRODUCERS = r'''
    function PlayerManager:get_synced_cocaine_stacks(id) return stacks[id] end
    function PlayerManager:set_synced_cocaine_stacks(id, amount, enabled, level, power)
        stacks[id]={amount=amount,in_use=enabled,upgrade_level=level,power_level=power}
        self:update_cocaine_hud()
    end
    function PlayerManager:get_best_cocaine_damage_absorption(me)
        local best, owner = 0, 0
        for id, data in pairs(stacks) do
            if id==me or data.in_use then
                local v=data.amount / tweak_data.upgrades.cocaine_stacks_convert_levels[data.upgrade_level] * .1
                if v>best then best, owner=v, id end
            end
        end
        return best, owner
    end
    function PlayerManager:get_local_cocaine_damage_absorption_max() return 600/25*.1 end
    function PlayerManager:peer_dropped_out(peer)
        if Network:is_server() then self:transfer_special_equipment(peer:id(),true,true) end
        stacks[peer:id()]=nil
        self._global.synced_team_upgrades[peer:id()]=nil
        self:update_cocaine_hud()
        self:remove_from_player_list(peer:unit())
    end
    function UnitNetworkHandler:sync_cocaine_stacks(amount,enabled,level,power,rpc)
        local peer=self._verify_sender(rpc)
        if not self._verify_gamestate(self._gamestate_filter.any_ingame) or not peer then return end
        local old=stacks[peer:id()]
        if old then amount=math.min(old.amount+240,amount) end
        managers.player:set_synced_cocaine_stacks(peer:id(),amount,enabled,level,power)
    end
'''

SETUP = r'''
    RequiredScript='lib/managers/playermanager'
    Network={is_server=function() return server end}
    tweak_data.upgrades={max_total_cocaine_stacks=600, cocaine_stacks_convert_levels={30,25},
        max_cocaine_stacks_per_tick=240, cocaine_stacks_dmg_absorption_value=.1,
        values={team={damage_dampener={team_damage_reduction={.92}}}}}
    peers={}; session={}; online=session; calls, drops, transfers, reads=0,0,0,0
    function join(id)
        local p={id=function() return id end,unit=function() end}
        peers[id]=p; return p
    end
    for i=1,4 do join(i) end
    function session:peer(id) return peers[id] end
    function session:local_peer() return peers[1] end
    managers.network={session=function() return online end}
    managers.criminals={character_data_by_peer_id=function() end}
    managers.vehicle={remove_player_from_all_vehicles=function() end}
    stacks={}; model={synced_cocaine_stacks=stacks}
    for _,k in ipairs({'synced_team_upgrades','synced_equipment_possession','synced_equipment_possession_waiting',
        'synced_deployables','synced_cable_ties','synced_grenades','synced_ammo_info','synced_carry','synced_bipod'}) do
        model[k]={}
    end
    PlayerManager={}; pm=setmetatable({_global=model},{__index=PlayerManager}); managers.player=pm
    function pm:upgrade_value_by_level(_,_,_,default) return default end
    function pm:upgrade_value(_,_,default) return default end
    function pm:transfer_special_equipment() transfers=transfers+1 end
    function pm:get_synced_carry() end
    function pm:get_player_turret_for_peer() end
    function pm:remove_from_player_list() drops=drops+1 end
    function pm:update_cocaine_hud() calls=calls+1 end
    UnitNetworkHandler={_gamestate_filter={any_ingame='playing'},_verify_gamestate=function() return true end,
        _verify_sender=function(p) if online and online:peer(p:id())==p then return p end end}
'''

DISPATCH = r'''
    local function install(class,method,fn,pre)
        local native=class[method]
        if type(native)~='function' then return end
        class[method]=function(...)
            if pre then fn(...) end
            native(...)
            if not pre then fn(...) end
        end
    end
    Hooks={PreHook=function(_,c,m,_,f) install(c,m,f,true) end,
           PostHook=function(_,c,m,_,f) install(c,m,f,false) end}
'''

OBSERVE = r'''
    local best=pm.get_best_cocaine_damage_absorption
    function pm:get_best_cocaine_damage_absorption(id) reads=reads+1; return best(self,id) end
    function PlayerManager:add_synced_team_upgrade(id,category,kind,level)
        local upgrades=model.synced_team_upgrades
        upgrades[id]=upgrades[id] or {}
        upgrades[id][category]=upgrades[id][category] or {}
        upgrades[id][category][kind]=level
    end
    dofile(ModPath..'lua/hudlist.lua'); dofile(ModPath..'lua/hudlist.lua')
    init(); provider=kh.hudlist
    function publish(id,n,enabled)
        UnitNetworkHandler:sync_cocaine_stacks(n,enabled~=false,1,1,peers[id])
    end
    function leave(id)
        local p=peers[id]; peers[id]=nil
        pm:peer_dropped_out(p)
    end
    function expect(n,owner)
        tick(clock+.06,.06)
        local b=provider:get_buff('maniac')
        if n then
            local want=string.format('-%.1f',n)
            local p=label(want)
            assert(p and p.width>0 and p.height>0, 'missing visible Maniac '..want)
            local a=p
            while a and a~=native do assert(alive(a) and a.alpha>0); a=a.parent end
            assert(a==native and b and math.abs(b.value-n)<.00001)
            assert(math.abs(b.progress-n/2.4)<.00001 and b.best_peer==owner)
            assert(b.provenance==(owner==1 and 'local' or 'synchronized'))
        else
            assert(not b and not label('-1.0') and not label('-0.4') and not label('-0.2'), 'stale Maniac')
        end
    end
'''


def shared(server=True):
    vm = runtime()
    vm.globals().server = server
    vm.execute(SETUP + PRODUCERS + DISPATCH + OBSERVE)
    return vm


class SharedContributions(unittest.TestCase):
    def test_hud_init_reads_current_team_records_not_old_notifications(self):
        for server in (True, False):
            with self.subTest(server=server):
                vm = shared(server)
                vm.execute(r'''
                    local t=tweak_data.upgrades.values.team
                    t.armor={multiplier={1.05},passive_regen_time_multiplier={.9}}
                    -- Setup recreates synchronized tables but not acquired local upgrades.
                    model.team_upgrades={armor={multiplier=1}}
                    pm:add_synced_team_upgrade(2,'armor','passive_regen_time_multiplier',1)
                    publish(3,120);expect(.4,3)
                    local previous_calls=calls
                    assert(kh._buffs.armorer and not kh._buffs.crew_chief)
                    init();expect(.4,3)
                    assert(provider:get_team_source_count('crew_chief')==1,'lost local passive')
                    assert(provider:get_team_source_count('armorer')==1,'lost synchronized passive')
                    assert(kh._buffs.armorer and kh._buffs.crew_chief and #leaves('bitmap')==3)
                    assert(calls==previous_calls and transfers==0 and drops==0)
                    leave(3);leave(2);expect(nil)
                    assert(not kh._buffs.armorer and kh._buffs.crew_chief and #leaves('bitmap')==1)
                    join(2);join(3);publish(3,120);expect(.4,3)
                    pm:add_synced_team_upgrade(2,'armor','passive_regen_time_multiplier',1)
                    model.synced_team_upgrades={};model.synced_cocaine_stacks={};model.team_upgrades={}
                    local n=reads
                    init();expect(nil);tick(clock+2.25,2.25)
                    assert(reads==n and not kh._buffs.armorer and not kh._buffs.crew_chief)
                    assert(not next(provider._team_sources) and #leaves('bitmap')==0)
                ''')

    def test_team_rank_not_peer_count_reaches_ink_and_downgrades_on_departure(self):
        for localized, prefix in ((None, 'Lv'), ('Niv', 'Niv'), ('LOC:missing', 'Lv')):
            with self.subTest(localized=localized):
                vm = shared()
                vm.globals().translated, vm.globals().prefix = localized, prefix
                vm.execute(r'''
                    local t=tweak_data.upgrades.values.team
                    t.stamina={passive_multiplier={1.5,1.3},hostage_multiplier={1.12},multiplier={1.5}}
                    t.health={passive_multiplier={1.1},hostage_multiplier={1.06}}
                    t.armor={multiplier={1.05},passive_regen_time_multiplier={.9},regen_time_multiplier={.75}}
                    t.damage={hostage_absorption={.05}}
                    t.damage_dampener.hostage_multiplier={.92}
                    managers.localization={}
                    function managers.localization:text(k)
                        if k=='ky_hud_buff_team_level' then return translated end
                        return 'ERROR: '..k
                    end
                    -- The classic double handles the numeric Color overloads only.
                    local mt=getmetatable(Color);local call=mt.__call
                    mt.__call=function(c,r,...)
                        if type(r)=='string' and #r==6 then
                            return call(c,tonumber(r:sub(1,2),16)/255,tonumber(r:sub(3,4),16)/255,
                                tonumber(r:sub(5,6),16)/255)
                        end
                        return call(c,r,...)
                    end
                    local function drawn(n,level)
                        tick(clock+.06,.06)
                        local icons=leaves('bitmap')
                        assert(#icons==n,'wrong number of team icons: '..#icons)
                        local faces=0
                        for _,p in ipairs(leaves('text')) do
                            assert(not p.label:match('^x%d'), 'team count shown as stacks')
                            if p.layer==102 then
                                faces=faces+1
                                assert(level and p.label==prefix..level,'not a rank: '..p.label)
                                local _,_,w=p:text_rect();assert(w<=p.width and p.height>0)
                                while p~=native do assert(alive(p) and p.alpha>0);p=p.parent end
                            end
                        end
                        assert(faces==(level and 1 or 0),'missing or duplicated crew rank')
                        for _,p in ipairs(icons) do
                            local color=p.color
                            assert(color.r==82/255 and color.g==214/255 and color.b==1,'lost team tint')
                            assert(p.width>0 and p.height>0 and p.texture)
                            while p~=native do assert(alive(p) and p.alpha>0);p=p.parent end
                        end
                    end
                    pm:add_synced_team_upgrade(2,'damage_dampener','team_damage_reduction',1);drawn(1,1)
                    for _,u in ipairs({{'stamina','passive_multiplier',3},{'health','passive_multiplier',5},
                        {'armor','multiplier',7},{'health','hostage_multiplier',9},
                        {'stamina','hostage_multiplier',9},{'damage_dampener','hostage_multiplier',9}}) do
                        pm:add_synced_team_upgrade(3,u[1],u[2],1);drawn(1,u[3])
                        local n=builds
                        pm:add_synced_team_upgrade(3,u[1],u[2],1);drawn(1,u[3]);assert(builds==n)
                        leave(3);drawn(1,1);join(3)
                    end
                    local activations=0
                    provider:register_listener('tiers','buff','activate',function(_,id)
                        if id=='crew_chief' then activations=activations+1 end
                    end)
                    for _,u in ipairs({{'armor','passive_regen_time_multiplier'},{'armor','regen_time_multiplier'},
                        {'damage','hostage_absorption'},{'stamina','multiplier'},{'stamina','hostage_multiplier'}}) do
                        pm:add_synced_team_upgrade(4,u[1],u[2],1)
                    end
                    model.team_upgrades={stamina={passive_multiplier=2},health={passive_multiplier=1}}
                    assert(provider:get_team_source_count('crew_chief')==2)
                    activations=0
                    init();drawn(5,9);assert(activations==1)
                    leave(4);drawn(1,5);leave(2);drawn(1,5)
                    -- A new absolute snapshot must not inherit the previous level or expose peers as stacks.
                    kh:handle_buff_event('activate','crew_chief',{stack_count=3},'gameinfo_buff')
                    drawn(1,nil);kh:SyncGameInfoBuffs();drawn(1,5)
                    model.team_upgrades={};init();drawn(0,nil)
                ''')

    def test_capacity_changes_repaint_a_real_meter_not_a_fake_countdown(self):
        shared().execute(r'''
            function meter(width)
                local label_node=label('-1.0'); assert(label_node and label_node.alpha>0)
                local rail,fill
                for _,p in ipairs(leaves('rect',label_node.parent)) do
                    if p.name=='maniac_track' then assert(not rail); rail=p end
                    if p.name=='maniac_fill' then assert(not fill); fill=p end
                end
                assert(rail and fill and rail.alpha>0 and fill.alpha>0,'missing visible capacity')
                assert(rail.x==fill.x and rail.y==fill.y and rail.width>0 and rail.height>0)
                assert(math.abs(fill.width/rail.width-width)<.00001)
                assert(not provider:get_buff('maniac_debuff') and #leaves('polyline')==0)
            end
            publish(2,300); expect(1,2); meter(1/2.4)
            function pm:get_local_cocaine_damage_absorption_max() return 2 end
            publish(2,300); tick(clock+.06); meter(.5)
            local n=builds; tick(clock+.06); meter(.5); assert(builds==n)
            function pm:get_local_cocaine_damage_absorption_max() return nil end
            publish(2,300); tick(clock+.06); assert(label('-1.0') and #leaves('rect')==0)
            function pm:get_local_cocaine_damage_absorption_max() return 2.4 end
            publish(2,300); expect(1,2); meter(1/2.4)
            leave(2); expect(nil); assert(#leaves('rect')==0)
        ''')

    def test_session_recovery_does_not_inherit_the_previous_registry(self):
        for action in ('online=setmetatable({},{__index=session})',
                       'model.synced_cocaine_stacks={}; online=session', 'provider:reset(); online=session'):
            with self.subTest(action=action):
                vm=shared()
                vm.execute('publish(2,300); publish(3,120); expect(1,2); online=nil; leave(2); expect(nil)')
                vm.execute(action)
                vm.execute('local before=reads; tick(clock+.6,.6); expect(nil); assert(reads==before)')

    def test_owner_leaves_then_last_leaves_without_a_further_publication(self):
        for server in (True, False):
            with self.subTest(server=server):
                shared(server).execute(r'''
                    publish(2,300); publish(3,120); expect(1,2)
                    leave(2); expect(.4,3); assert(not label('-1.0'))
                    leave(3); expect(nil)
                    assert(drops==2 and transfers==(server and 2 or 0) and calls==4)
                ''')

    def test_nonwinner_tie_local_decay_and_reused_id(self):
        shared().execute(r'''
            pm._damage_dealt_to_cops_decay_t=108
            local former=peers[2]
            publish(2,300); publish(3,120); expect(1,2)
            leave(3); expect(1,2)
            join(3); publish(3,300); local _,winner=pm:get_best_cocaine_damage_absorption(1)
            expect(1,winner); leave(2); expect(1,3)
            join(2); UnitNetworkHandler:sync_cocaine_stacks(600,true,1,1,former)
            assert(stacks[2]==nil); publish(2,120); publish(4,600,false)
            pm:set_synced_cocaine_stacks(1,60,true,1,1)
            local timer=provider:get_buff('maniac_debuff'); assert(timer.expire_t==108)
            leave(3); leave(2); expect(.2,1)
            assert(provider:get_buff('maniac_debuff').expire_t==108 and not label('-1.0'))
            local before=reads; for i=1,120 do tick(clock+1/60,1/60) end; assert(reads==before)
        ''')

    def test_unavailable_session_withdraws_stale_value_then_recovers_once(self):
        shared().execute(r'''
            publish(2,300); publish(3,120); expect(1,2)
            online=nil; leave(2); expect(nil)
            online=session; tick(clock+.6,.6); expect(.4,3)
            local before=reads; for i=1,100 do tick(clock+.06,.06) end
            assert(reads==before)
        ''')

    def test_two_departures_in_one_tick_and_team_sources_are_independent(self):
        shared().execute(r'''
            for i=2,3 do pm:add_synced_team_upgrade(i,'damage_dampener','team_damage_reduction',1) end
            publish(2,300); publish(3,120); expect(1,2)
            assert(provider:get_team_source_count('crew_chief')==2)
            leave(3); assert(provider:get_team_source_count('crew_chief')==1)
            leave(2); expect(nil); assert(not provider:get_buff('crew_chief'))
        ''')
