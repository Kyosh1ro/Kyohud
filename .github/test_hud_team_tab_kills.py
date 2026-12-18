"""Event-only observations are lower bounds, never invented remote totals."""
from pathlib import Path
import unittest

import test_hud_team_tab_data as data_tests

ROOT = Path(__file__).resolve().parents[1]
KILLS = ROOT / 'lua/hud/team_tab_kills.lua'
SETUP = r'''
    data:close(hud)
    peer.mods={}
    managers.statistics.special_unit_ids={'shield','tank','medic','sniper'}
    CopDamage={is_civilian=function(kind) return kind=='civilian' or kind=='civilian_female' end}
    function make_unit(kind, stats)
        local base={_tweak_table=kind,_stats_name=stats}
        local damage={}
        local unit={base=function() return base end, character_damage=function() return damage end}
        return unit,base,damage
    end
    remote_unit=make_unit('husk_player')
    peer._unit=remote_unit
    function peer:unit() return self._unit end
    function s:peer_by_unit(u)
        for _,p in pairs(self._peers) do if p:unit()==u then return p end end
    end
    managers.criminals:characters()[2].unit=remote_unit
    EnemyManager={on_enemy_died=function(self,u,info) stock_calls=stock_calls+1;return 'stock',nil,7 end}
    BaseNetworkSession={remove_peer=function(self,p,id) self._peers[id]=nil end}
    stock_calls=0
    managers.enemy=setmetatable({}, {__index=EnemyManager})
    installed={}
    function Hooks:PostHook(c,key,id,fn)
        assert(type(c[key])=='function',key)
        if installed[id] then return end
        installed[id]=true
        local original=c[key]
        local function finish(self,args,...)
            fn(self,unpack(args,1,args.n))
            return ...
        end
        c[key]=function(self,...)
            local args={n=select('#',...),...}
            return finish(self,args,original(self,...))
        end
    end
    function death(u,attacker,variant)
        return managers.enemy:on_enemy_died(u,{attacker_unit=attacker,variant=variant or 'bullet',result={type='death'}})
    end
'''


def install(vm):
    # The optional read lets the RED reach the rendered-data assertion and lets
    # the bench execute the exact before-image with no observer installed.
    if KILLS.is_file():
        for ctx in ('unknown', 'lib/managers/enemymanager', 'lib/network/base/basenetworksession'):
            vm.globals().RequiredScript = ctx
            vm.execute(KILLS.read_text('utf-8-sig'), name='@lua/hud/team_tab_kills.lua')


def runtime():
    vm = data_tests.TeamTabDataTests().vm()
    vm.execute(SETUP)
    install(vm)
    return vm


class TeamTabKillTests(unittest.TestCase):
    def test_early_load_keeps_the_existing_compatibility_state(self):
        from lupa.luajit21 import LuaRuntime
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.execute("Kyosh1roHUD={sentinel={}};existing=Kyosh1roHUD;RequiredScript='unknown'")
        vm.execute(KILLS.read_text('utf-8-sig'))
        self.assertTrue(vm.eval('kyohud==existing and Kyosh1roHUD==existing and kyohud.sentinel~=nil'))

    def test_disabled_observer_needs_no_protected_or_engine_calls(self):
        vm = runtime()
        vm.execute(r'''
            local k=kyohud.team_tab_kills
            local raw=pcall;protected=0
            pcall=function(...) protected=protected+1;return raw(...) end
            kyohud.settings.enable_team_tab=false
            k:on_death(managers.enemy,make_unit('shield'),{result={type='death'},attacker_unit=remote_unit})
            pcall=raw
        ''')
        self.assertEqual(vm.eval('protected'), 0, 'disabled tracking must not enter the protected native reader')

    def test_manifest_and_reloads_have_death_departure_and_roster_hooks(self):
        import json
        vm = runtime()
        vm.execute('saved=kyohud.team_tab_kills;saved.sentinel={};saved_count=saved.counts')
        install(vm)
        self.assertTrue(vm.eval('saved==kyohud.team_tab_kills and saved.counts==saved_count and saved.sentinel~=nil'))
        self.assertEqual(set(vm.globals().installed.keys()), {'KyoHUD_TeamTabDeath', 'KyoHUD_TeamTabDeparture'})
        vm.execute('''RequiredScript='lib/managers/criminalsmanager'
            local function stock() return 7 end
            CriminalsManager={add_character=stock,set_unit=stock,_remove=stock}''')
        for _ in range(2):
            vm.execute(KILLS.read_text('utf-8-sig'))
        for key in ('add_character', 'set_unit', '_remove'):
            self.assertTrue(vm.globals().installed['KyoHUD_TabRoster_' + key])
            vm.execute(f'''data.bots={{}}; assert(CriminalsManager.{key}({{}})==7 and data.bots)
                assert(CriminalsManager.{key}(managers.criminals)==7 and not data.bots)''')
        for cls in ('TeamAIMovement', 'HuskTeamAIMovement'):
            vm.globals().RequiredScript = 'lib/units/player_team/' + cls.lower()
            vm.execute(f'{cls}={{add_weapons=function() return 7 end}}')
            vm.execute(KILLS.read_text('utf-8-sig'))
            vm.execute(f'''local u={{}}; data.bots={{{{unit=u}},{{unit={{}}}}}}
                assert({cls}.add_weapons({{_unit=u}})==7 and not data.bots[1] and data.bots[2])''')
        hooks = json.loads((ROOT / 'mod.txt').read_text('utf-8-sig'))['hooks']
        self.assertEqual([h['hook_id'] for h in hooks if h['script_path']=='lua/hud/team_tab_kills.lua'],
                         ['lib/managers/criminalsmanager','lib/units/player_team/teamaimovement',
                          'lib/units/player_team/huskteamaimovement','lib/managers/enemymanager','lib/network/base/basenetworksession'])

    def test_closed_tab_observes_human_deaths_before_first_press(self):
        vm = runtime()
        vm.execute("victim=make_unit('shield'); a,b,c=death(victim,remote_unit); data:open(hud)")
        self.assertEqual(vm.execute('local r=data:rows(hud)[2]; return r.kills,r.specials,r.revives'), (1, 1, None))
        self.assertEqual(vm.execute('local r=data:rows(hud)[2]; return r.kills_partial,r.specials_partial'), (True, True))
        self.assertEqual(vm.execute('return a,b,c,stock_calls,#sent'), ('stock', None, 7, 1, 0))

    def test_duplicates_variants_ambiguous_and_nonhuman_sources(self):
        vm = runtime()
        vm.execute(r'''
            victim=make_unit('shield')
            death(victim,nil);death(victim,remote_unit,'poison');death(victim,remote_unit,'bullet')
            local projectile,pbase=make_unit('projectile')
            pbase.thrower_unit=function() return remote_unit end
            death(make_unit('swat'),projectile,'fire')
            local turret,tbase=make_unit('sentry')
            tbase.sentry_gun=true;tbase.get_owner=function() return remote_unit end
            death(make_unit('tank'),turret)
            death(make_unit('civilian'),remote_unit)
            death(make_unit('medic'),make_unit('team_ai'))
            death(make_unit('medic'),make_unit('converted'))
            death(make_unit('medic'),nil)
            tbase.get_owner=function() return nil end
            death(make_unit('medic'),turret)
            data:open(hud)
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives,#sent'), (3, 2, None, 0))
        vm.execute('death(victim,remote_unit); data:close(hud);death(make_unit("swat"),remote_unit);data:open(hud)')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials'), (4, 2))

    def test_compatible_totals_expiry_return_and_backward_packets_never_sum(self):
        vm = runtime()
        vm.execute(r'''
            death(make_unit('swat'),remote_unit);data:open(hud)
            peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            data:rows(hud);local q=sent[#sent];channel=q[2];nonce=q[3]:match('Q:(%d+)')
            wire[channel]('R:'..nonce..':20:3:0',2)
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives,r.kills_partial'), (20, 3, 0, None))
        vm.execute('clock=23')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives,r.kills_partial'), (20, 3, None, True))
        vm.execute(r'''
            nonce=sent[#sent][3]:match('Q:(%d+)');wire[channel]('R:'..nonce..':1:0:1',2)
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.kills_partial,r.specials_partial'), (20, 3, True, True))
        vm.execute(r'''
            clock=28;data:rows(hud);nonce=sent[#sent][3]:match('Q:(%d+)')
            wire[channel]('R:'..nonce..':21:4:2',2)
            wire[channel]('R:'..nonce..':99:9:9',2)
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives,r.kills_partial'), (21, 4, 2, None))

    def test_reply_just_before_close_still_sets_a_floor_after_expiry(self):
        vm = runtime()
        vm.execute(r'''
            data:open(hud);peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            assert(data:rows(hud)[2].kills==nil and #sent==1)
            local q=sent[1];wire[q[2]]('R:'..q[3]:sub(3)..':20:3:2',2)
            -- Release before the next 250 ms roster refresh.
            data:close(hud);clock=24;data:open(hud)
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives,r.kills_partial,r.specials_partial'),
                         (20, 3, None, True, True))

    def test_ambiguous_local_identity_cannot_credit_a_remote_peer(self):
        vm = runtime()
        vm.execute(r'''
            local me=s.local_peer
            s.local_peer=function() end
            death(make_unit('swat'),remote_unit)
            s.local_peer=function() return getmetatable(peer):new(2,'Duplicate',0,0,nil) end
            death(make_unit('swat'),remote_unit)
            s.local_peer=me;data:open(hud)
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))
        vm.execute("death(make_unit('swat'),remote_unit)")
        self.assertEqual(vm.eval('data:rows(hud)[2].kills'), 1)

    def test_missing_local_id_or_duplicate_unit_is_not_remote(self):
        vm = runtime()
        vm.execute(r'''
            local id=me.id
            me.id=function() end;death(make_unit('swat'),remote_unit);me.id=id
            local resolve=s.peer_by_unit
            me._unit=remote_unit;s.peer_by_unit=function() return peer end
            death(make_unit('swat'),remote_unit)
            s.peer_by_unit=resolve;me._unit=nil;data:open(hud)
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))

    def test_local_and_unattributed_deaths_do_not_read_victim_or_search_peers(self):
        vm = runtime()
        vm.execute(r'''
            me._unit=make_unit('player');v=make_unit('shield')
            local read,resolve=v.character_damage,s.peer_by_unit
            reads,lookups=0,0
            function v:character_damage() reads=reads+1;return read(self) end
            function s:peer_by_unit(u) lookups=lookups+1;return resolve(self,u) end
            death(v,me._unit);death(v,nil)
        ''')
        self.assertEqual(vm.execute('return reads,lookups,stock_calls,#sent'), (0, 0, 2, 0))
        vm.execute('death(v,remote_unit);data:open(hud)')
        self.assertEqual(vm.execute('return reads,lookups,data:rows(hud)[2].kills'), (1, 1, 1))

    def test_packet_needs_local_identity_without_consuming_the_request_on_failure(self):
        vm = runtime()
        vm.execute(r'''
            peer.mods={{name='KyoHUD - Killfeed & Combat Score'}};data:open(hud);data:rows(hud)
            local q=sent[1];answer=wire[q[2]];prefix='R:'..q[3]:sub(3)..':'
            local me=s.local_peer
            s.local_peer=function() end;answer(prefix..'99:9:1',2)
            s.local_peer=function() return getmetatable(peer):new(2,'Duplicate',0,0,nil) end
            answer(prefix..'98:8:1',2);s.local_peer=me
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))
        vm.execute("answer(prefix..'3:1:0',2)")
        self.assertEqual(vm.eval('data:rows(hud)[2].kills'), 3)

    def test_empty_special_catalog_is_unknown_until_a_classified_death(self):
        vm = runtime()
        vm.execute(r'''
            managers.statistics.special_unit_ids={};death(make_unit('shield'),remote_unit);data:open(hud)
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials'), (1, None))
        vm.execute("managers.statistics.special_unit_ids={'shield'};death(make_unit('swat','shield'),remote_unit)")
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials'), (2, 1))

    def test_stable_row_uses_one_live_roster_lookup_and_id_check(self):
        vm = runtime()
        vm.execute(r'''
            death(make_unit('shield'),remote_unit);data:open(hud)
            assert(data:rows(hud)[2].kills==1)
            sessions,lookups,ids=0,0,0
            local session,lookup,identity=managers.network.session,s.peer,peer.id
            function managers.network:session() sessions=sessions+1;return session(self) end
            function s:peer(id) lookups=lookups+1;return lookup(self,id) end
            function peer:id() ids=ids+1;return identity(self) end
            local r=data:rows(hud)[2];assert(r.kills==1 and r.specials==1 and #sent==0)
        ''')
        self.assertEqual(vm.execute('return sessions,lookups,ids'), (1, 1, 1))
        vm.execute(r'''
            local next_session=setmetatable({},{__index=s})
            function managers.network:session() return next_session end
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))

    def test_direct_and_indirect_attackers_are_each_checked_live_once(self):
        vm = runtime()
        vm.execute(r'''
            local check=alive;reads=0
            function alive(u) if u==remote_unit then reads=reads+1 end;return check(u) end
            death(make_unit('swat'),remote_unit)
            local proj,base=make_unit('projectile')
            base.thrower_unit=function() return remote_unit end
            death(make_unit('swat'),proj)
            alive=check -- isolate the event from the TAB's own loadout read
            data:open(hud);assert(data:rows(hud)[2].kills==2)
        ''')
        self.assertEqual(vm.eval('reads'), 2)

    def test_clock_reversal_does_not_make_an_old_reply_recent(self):
        vm = runtime()
        vm.execute(r'''
            data:open(hud);peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            data:rows(hud);local q=sent[#sent];local nonce=q[3]:match('Q:(%d+)')
            wire[q[2]]('R:'..nonce..':20:3:0',2)
            assert(data:rows(hud)[2].kills==20)
            clock=5
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.kills_partial'), (20, True))

    def test_zero_and_invalid_packets_stay_distinct_from_unknown(self):
        vm = runtime()
        vm.execute(r'''
            data:open(hud);peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            data:rows(hud);local q=sent[#sent];channel=q[2];nonce=q[3]:match('Q:(%d+)')
            wire[channel]('R:'..nonce..':0:1:0',2)
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))
        vm.execute("wire[channel]('R:'..nonce..':0:0:0',2)")
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives,r.kills_partial'), (0, 0, 0, None))
        vm.execute('clock=24')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.kills_partial'), (0, 0, True))

    def test_new_heist_peer_reuse_slot_move_and_departure(self):
        vm = runtime()
        vm.execute("death(make_unit('shield'),remote_unit);data:open(hud);assert(data:rows(hud)[2].kills==1)")
        vm.execute('managers.criminals:characters()[4].taken=false;managers.criminals:characters()[2].data.panel_id=3')
        self.assertEqual(vm.eval('data:rows(hud)[3].kills'), 1)
        vm.execute(r'''
            BaseNetworkSession.remove_peer(s,peer,2)
            s:_register_peer(peer)
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[3].kills'))
        vm.execute("death(make_unit('swat'),remote_unit); assert(data:rows(hud)[3].kills==1)")
        vm.execute('managers.statistics._global.session={revives={npc_count=0,player_count=0}}')
        self.assertIsNone(vm.eval('data:rows(hud)[3].kills'))
        vm.execute("death(make_unit('tank'),remote_unit);assert(data:rows(hud)[3].specials==1)")
        vm.execute(r'''
            local next_peer=getmetatable(peer):new(2,'New',0,0,remote_unit)
            s:_register_peer(next_peer)
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[3].kills'))

    def test_disabled_no_effect_and_fragile_sources_recover(self):
        vm = runtime()
        vm.execute(r'''
            local u=make_unit('shield')
            local read=u.base
            u.base=function() error('lost source') end
            assert(pcall(death,u,remote_unit))
            u.base=read
            kyohud.settings.enable_team_tab=false;death(u,remote_unit)
            kyohud.settings.enable_team_tab=true;data:open(hud)
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))
        vm.execute("death(make_unit('swat'),remote_unit)")
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials,r.revives'), (1, 0, None))
        vm.execute('managers.statistics.special_unit_ids=nil;death(make_unit("tank"),remote_unit)')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.kills,r.specials'), (2, 0))


if __name__ == '__main__':
    unittest.main()
