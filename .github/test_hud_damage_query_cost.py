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
    def test_timeline_damage_paths_and_same_query_costs(self):
        import test_hud_residual_probe as probe
        vm = scene()
        vm.execute((Path(__file__).resolve().parents[1] / 'lua/hud/runtime.lua').read_text('utf-8-sig'))
        vm.execute(probe.INSTALL_REPORT_LOG + probe.SENTINEL_INSTALL.replace('local handle = {',
                   'local handle = {read=function() return "timeline" end,'))
        vm.execute('rt=kh.hud.runtime;rt:_residual_load()')
        vm.execute(probe.SENTINEL_RESTORE + """
            kh.settings.enable_hud_foundation=true
            rt._residual_player_alive=function() return true end
            local timeline=rt._timeline
            timeline:tick(rt,10);timeline:tick(rt,15)
            function player:movement() cpu=cpu+.003;return self end
            sample('+20%')
            parts.a.adds={'b'};sample('+20%')
            base.damage_multiplier=function() cpu=cpu+.012;return 1.5 end
            kh:RefreshCalculatedBuffValues();assert(shown()=='+50%')
            base.damage_multiplier=nil;parts.a.adds=nil;sample('+20%')
            assert(#log_texts==0)
            timeline:tick(rt,195)
            local line=table.concat(log_texts,' ')
            assert(line:find('damage=4 plain=2 assembly=1 native=1',1,true),line)
            assert(line:find('shadow:1=1',1,true) and line:find('dslow=1',1,true),line)
            assert(line:find('dpeak=native:12.00',1,true) and line:find('native_ms=12.00',1,true),line)
            assert(line:find('other_ms=0.00',1,true) and not rt._timeline,line)
            local before=clocks;sample('+20%');assert(clocks==before)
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

    def test_detailed_probe_separates_plain_assembly_and_native(self):
        scene().execute("""
            local counts={}
            kh.hud={runtime={_residual_probe={active=true},
                _residual_stamp=function() return 1 end,
                _residual_record=function(_,key) counts[key]=(counts[key] or 0)+1 end}}
            sample('+20%')
            parts.a.adds={'b'};sample('+20%')
            base.damage_multiplier=function() return 1.5 end
            kh:RefreshCalculatedBuffValues();assert(shown()=='+50%')
            assert(counts.buff_damage_plain==1 and counts.buff_damage_assembly==1
                and counts.buff_damage_fallback==1,'damage probe paths')
            kh.hud.runtime._residual_probe.done=true
            kh:RefreshCalculatedBuffValues();assert(counts.buff_damage_fallback==1)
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
