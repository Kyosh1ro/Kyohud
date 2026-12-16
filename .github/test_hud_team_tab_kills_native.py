"""Supplement portable cases with exact local host/client death methods."""
import os
from pathlib import Path
import unittest
from test_hud_local_custody_native import definitions
import test_hud_team_tab_data as data_tests
from test_hud_team_tab_kills import SETUP, install

GAME = os.environ.get('KYOHUD_PD2_LUA')
HOOKS = Path(os.environ.get('KYOHUD_SUPERBLT', 'G:/SteamLibrary/steamapps/common/PAYDAY 2/mods/base')) / 'req/core/Hooks.lua'

NATIVE_BOUNDARY = r'''
    local noop=function() end
    math.clamp=function(n,lo,hi) return math.min(hi,math.max(lo,n)) end
    managers.modifiers={run_func=noop};managers.mutators={notify=noop}
    function managers.mutators:is_mutator_active() return false end
    Network={is_server=function() return not client_role end}
    managers.mission={call_global_event=function(_,event)
        assert(event=='enemy_killed');stock_calls=stock_calls+1
    end}
    managers.hud.remove_waypoint=noop
    managers.enemy._enemy_data={unit_data={},corpses={}}
    managers.enemy._timer={time=function() return clock end}
    managers.enemy.on_enemy_unregistered=noop
    managers.enemy._should_detach_character_on_death=function() return false end
    managers.enemy._destroy_unit_gfx_lod_data=noop
    Message={OnCopDamageDeath=1}
    managers.statistics.killed_by_anyone=noop
    managers.statistics.killed=function() error('remote kill changed local statistics') end
    CopDamage.MAD_3_ACHIEVEMENT=noop;CopDamage._notify_listeners=noop
    CopDamage._variant_to_idx={dot={fire=2,poison=1}}
    CopDamage._result_type_to_idx={dot={healed=2,poison_hurt=1}}
    for _,key in ipairs({'_check_friend_4','_check_ranc_9','_remove_debug_gui','drop_pickup',
        '_chk_unique_death_requirements','set_mover_collision_state','_on_death',
        'chk_health_sequences','_call_listeners','chk_disable_aoe_damage','_update_debug_ws'}) do CopDamage[key]=noop end
    function CopDamage:chk_immune_to_attacker() return false end
    function CopDamage:_apply_damage_reduction(n) return n end
    function CopDamage:_apply_min_health_limit(n,p) return n,p end
    function CopDamage:check_medic_heal() return false end
    function CopDamage:_send_dot_attack_result(...) publications=publications+1 end
    net=s;net._peers_all=net._peers
    local seq=100
    function make_native(cls)
        local u,b,d=make_unit('shield')
        seq=seq+1
        function u:key() return seq end
        function u:id() return seq end
        function u:unit_data() return {} end
        function u:inventory() return {drop_shield=noop} end
        function u:movement() return {remove_giveaway=noop} end
        function u:interaction() return nil end
        b.set_slot=noop;b.char_tweak=function() return {} end
        d._unit=u;d._HEALTH_INIT=100;d._HEALTH_INIT_PRECENT=1;d._health=100
        setmetatable(d,{__index=cls})
        return u,d
    end
    function remote_unit:id() return 2 end
    function remote_unit:key() return 2 end
    function remote_unit:inventory() return nil end
    table.get_key=function(t,v) for k,n in pairs(t) do if n==v then return k end end end
    publications=0
'''


@unittest.skipUnless(GAME, 'set KYOHUD_PD2_LUA for the original death methods')
class NativeTeamTabDeathTests(unittest.TestCase):
    def test_host_and_client_native_dot_paths_with_real_superblt_dispatch(self):
        assert GAME is not None
        if not HOOKS.is_file():
            self.skipTest('installed Hooks.lua unavailable; portable dispatcher tested separately')
        for client in (False, True):
            with self.subTest(client=client):
                vm = data_tests.TeamTabDataTests().vm()
                vm.execute(SETUP + NATIVE_BOUNDARY)
                vm.execute('Hooks={};HuskCopDamage=setmetatable({}, {__index=CopDamage})')
                vm.execute(HOOKS.read_text('utf-8-sig'), name='@SuperBLT/Hooks.lua')
                required = {
                    'units/enemies/cop/copdamage': ['CopDamage:die', 'CopDamage:damage_dot', 'CopDamage:sync_damage_dot',
                                                   'CopDamage:chk_killshot', 'CopDamage:_on_damage_received'],
                    'units/enemies/cop/huskcopdamage': ['HuskCopDamage:die'],
                    'managers/enemymanager': ['EnemyManager:on_enemy_died'],
                    'network/base/basenetworksession': ['BaseNetworkSession:peer_by_unit', 'BaseNetworkSession:peer'],
                }
                for path, symbols in required.items():
                    for symbol, source in definitions(Path(GAME) / 'lib' / (path + '.lua'), symbols):
                        vm.execute(source, name='@lib/' + path + '.lua')
                vm.globals().client_role = client
                # The portable fixture has its own instance method, which would
                # otherwise shadow the newly loaded native class definition.
                vm.execute('net.peer_by_unit=BaseNetworkSession.peer_by_unit;net.peer=BaseNetworkSession.peer')
                install(vm)
                install(vm)
                vm.execute(r'''
                    local cls=client_role and HuskCopDamage or CopDamage
                    victim,d=make_native(cls)
                    if client_role then
                        d:sync_damage_dot(remote_unit,100,true,1,0,nil)
                        d:sync_damage_dot(remote_unit,100,true,1,0,nil)
                    else
                        d:damage_dot({damage=100,attacker_unit=remote_unit,variant='poison',col_ray={position={}}})
                        d:damage_dot({damage=100,attacker_unit=remote_unit,variant='poison',col_ray={position={}}})
                    end
                    assert(d._dead and stock_calls==1,'original death and manager must execute exactly once')
                    assert(managers.enemy._enemy_data.corpses[victim:key()].unit==victim)
                    assert(net:peer_by_unit(remote_unit)==peer and net:peer(2)==peer)
                    data:open(hud)
                    local r=data:rows(hud)[2]
                    assert(r.kills==1 and r.specials==1 and r.kills_partial and #sent==0)
                    assert(publications==(client_role and 0 or 1),'native network publication count changed')
                    assert(#Hooks._function_hooks[EnemyManager].on_enemy_died.overrides.post==1)
                ''')


if __name__ == '__main__':
    unittest.main()
