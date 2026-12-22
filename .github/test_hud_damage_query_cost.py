"""Dmg+ reads: use real factory traversal when a blueprint can change assembly."""
import os
from pathlib import Path
import unittest

from test_damage_view import classic, equip


SOURCE = os.environ.get('KYOHUD_PD2_LUA')


def scene():
    vm = classic()
    equip(vm)
    name = 'lib/managers/weaponfactorymanager.lua'
    source = (Path(os.environ['KYOHUD_PD2_LUA']) / name).read_text('utf-8-sig')
    for key in ('get_ammo_data_from_weapon', 'get_assembled_blueprint', '_get_override_parts',
                '_get_forbidden_parts', '_part_data', 'is_part_valid'):
        start = source.index('function WeaponFactoryManager:' + key + '(')
        vm.execute(source[start:source.index('\nend', start) + 4], name='@' + name)
    vm.execute("""
        assembly=0
        local assembled=WeaponFactoryManager.get_assembled_blueprint
        function sample(expected)
            debug.sethook(function()
                if debug.getinfo(2,'f').func==assembled then assembly=assembly+1 end
            end,'c')
            kh:RefreshCalculatedBuffValues()
            debug.sethook()
            assert(shown()==expected and native==0,shown())
        end
        parts.b.type='barrel'
        tweak_data.weapon.item.ignore_damage_upgrades=false
    """)
    return vm


@unittest.skipUnless(SOURCE, 'requires PD2 Lua checkout')
class DamageQueryTests(unittest.TestCase):
    def test_live_damage_query_switches_paths_without_caching_a_shadow(self):
        scene().execute("""
            local calls=0
            sample('+20%');assert(assembly==0 and market_reads==1)
            parts.a.adds={'b'};sample('+20%');assert(assembly>0 and market_reads==2)
            local assembled=assembly
            base.damage_multiplier=function(self)
                assert(self==base);calls=calls+1;return 1.5
            end
            kh:RefreshCalculatedBuffValues()
            assert(shown()=='+50%' and calls==1 and market_reads==2)
            base.damage_multiplier=nil;parts.a.adds=nil;sample('+20%')
            assert(assembly==assembled and calls==1 and market_reads==3)
        """)

    def test_plain_parts_bypass_assembly_without_caching_ammo(self):
        scene().execute("""
            sample('+20%')
            trigger=1.5;sample('+80%');trigger=nil
            assert(assembly==0,'unnecessary assembly: '..assembly)
            parts.b.type='ammo';parts.b.custom_stats.ignore_damage_upgrades=true
            sample('-')
            parts.b.custom_stats.ignore_damage_upgrades=false;sample('+20%')
            parts.b.custom_stats.ignore_damage_upgrades=true;parts.a.forbids={'b'}
            sample('+20%');assert(assembly>0)
            parts.a.forbids=nil;parts.a.adds={'b'};base._blueprint={'a'}
            sample('-')
            parts.a.adds=nil;spec.adds={a={'b'}};sample('-')
            spec.adds=nil;sample('+20%');assert(market_reads==8)
        """)

    def test_multiple_ammo_and_override_transitions(self):
        scene().execute("""
            parts.a.type='ammo';parts.b.type='ammo'
            parts.a.custom_stats={ignore_damage_upgrades=true}
            sample('+20%')
            base._blueprint={'b','a'};sample('-')
            spec.override.a={custom_stats={ignore_damage_upgrades=false}}
            sample('+20%');assert(assembly>0 and copies>0)
            spec.override.a=nil;parts.a.custom_stats=nil
            tweak_data.weapon.item.ignore_damage_upgrades=true;sample('-')
            assert(market_reads==4)
        """)
