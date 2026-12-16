"""KyoDebug against the classic HUD's actual manifest and Lua callbacks."""
import json
from pathlib import Path
import tempfile
import unittest

from lupa.luajit21 import LuaRuntime

from kyodebug.report import MAX_PHASES, log_report, timing
from test_buff_order_aggregates import LUA_STUBS
from test_kyodebug_auto import HUD, MENU, TOOL, perf

ROOT = Path(__file__).resolve().parents[1]


def classic(root='@mods/kyodev/', debug_first=True):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.execute(LUA_STUBS)
    vm.globals().ModPath = ROOT.as_posix() + '/'
    vm.execute('''
        lines, clears, ticks, reads, clocks, cpu = {}, 0, 0, 0, 0, 0
        function log(s) lines[#lines+1] = s end
        os.clock = function() clocks=clocks+1; return cpu end
        collectgarbage = function(op) assert(op=='count'); reads=reads+1; return 10000+reads end
        function HUDManager:update() ticks=ticks+1; return 'native' end
        function HUDManager:show_stats_screen() end
        function HUDManager:destroy() self.dead=true end
        local function noop() end
        local function w() return 1920 end
        local function h() return 1080 end
        local text = {set_text=noop, text_rect=function() return 0,0,45,16 end,
            set_color=noop, set_rotation=noop, set_alpha=noop}
        local panel = {w=w, h=h, clear=function() clears=clears+1 end}
        for _,k in ipairs({'text','gradient','rect','bitmap','polygon','polyline','remove'}) do
            panel[k] = function() return text end
        end
        local parent = {child=noop, panel=function() return panel end, w=w, h=h}
        hud = {script=function() return {panel=parent} end}
        PlayerBase = {PLAYER_INFO_HUD_PD2=1}
        player = {}
        managers.hud = hud
        managers.player = {player_unit=function() return player end}
        managers.network = {session=function() return {} end}
        Network = {is_server=function() return true end}
        tweak_data.menu = {}
        tweak_data.upgrades = {wild_max_triggers_per_time=10}
        function frame(t,dt)
            dt=dt or .05
            Hooks.callbacks.KyoDebug_Update(hud,t,dt)
            assert(HUDManager.update(hud,t,dt)=='native')
            Hooks.callbacks.KH_UpdateHUD(hud,t,dt)
        end
    ''')
    for folder, source in ([(TOOL, '@mods/KyoDebug/'), (ROOT, root)] if debug_first else
                           [(ROOT, root), (TOOL, '@mods/KyoDebug/')]):
        hooks = json.loads((folder / 'mod.txt').read_text('utf-8-sig'))['hooks']
        for entry in hooks:
            if entry['hook_id'] == HUD or (folder == TOOL and entry['hook_id'] == MENU):
                vm.globals().RequiredScript = entry['hook_id']
                path = entry['script_path']
                # Exercise the published standalone profile, in manifest order.
                if folder == ROOT and path.startswith('lua/hud/'):
                    continue
                vm.execute((folder / path).read_text('utf-8-sig'), name=source+path)
    vm.execute('''
        kh=kyohud; kh.settings={enable_buffs=true,enable_killfeed=true}
        Hooks.callbacks.KH_InitHUD(hud)
        assert(kh._panel and kh._gameinfo_bridge_active and not kh.hud)
        original_draw,original_provider=kh.draw,kh.hudlist.update
    ''')
    return vm


class ClassicTests(unittest.TestCase):
    def test_classic_start_with_real_update_and_throttle(self):
        for first in (True, False):
            with self.subTest(debug_first=first):
                vm = classic(debug_first=first)
                vm.execute('''
                    frame(0,.01); frame(.04,.04); frame(.5,.5); frame(20)
                    assert(ticks==4 and clears==3)
                    assert(original_draw==kh.draw and original_provider==kh.hudlist.update)
                ''')
                text = perf(vm)
                self.assertIn('profile=classic', text)
                self.assertIn('role=host', text)
                self.assertIn('triggers=start stop=elapsed frames=3', text)
                self.assertIn('phase=buff_provider n=3 ', text)
                self.assertIn('phase=draw n=2 ', text)
                self.assertIn('phase=buff_values n=1 ', text)
                self.assertNotIn('phase=runtime ', text)

    def test_reject_incomplete_redesign_preview_and_wrong_sources(self):
        # Foundation off in the integrated manifest is not a standalone install:
        # never downgrade an unbound redesign runtime to the classic profiler.
        for path, setup in [('@mods/kyodev/', 'kh.hud={}'),
                            ('@mods/kyodev/', 'kh.settings.enable_hud_foundation=false; kh.hud={runtime={}}'),
                            ('@mods/kyodev/', 'kh._draw_unprofiled=kh.draw'),
                            ('@mods/kyodev/', 'kh._debug_preview_active=true'),
                            ('@mods/kyodev/', 'function kh.hudlist:update() end'),
                            ('@mods/kyodev-old/', ''), ('@mods/other/mods/kyodev/', '')]:
            with self.subTest(path=path, setup=setup):
                vm = classic(path)
                vm.execute(setup+'\nframe(0);frame(3);frame(25)')
                self.assertEqual((vm.globals().clocks, perf(vm)), (0, ''))

    def test_classic_loss_of_provider_does_not_replace_new_owner(self):
        vm = classic()
        vm.execute('''
            frame(0); frame(3)
            function replacement() end
            kh.hudlist.update=replacement; frame(3.1)
            assert(kh.hudlist.update==replacement and kh.draw==original_draw)
        ''')
        self.assertIn('stop=target_changed', perf(vm))

    def test_native_call_charged_to_one_stat_and_restored(self):
        vm = classic()
        vm.execute('''
            for i=1,16 do
                local name,v=debug.getupvalue(kh.RefreshCalculatedBuffValues,i)
                if name=='STAT_CARD_VALUE_TEXT' then cards=v end
            end
            assert(cards); saved={}
            for id,card in pairs(cards) do saved[id]=card.formatter end
            function managers.player:damage_reduction_skill_multiplier(kind)
                assert(kind=='bullet');cpu=cpu+.007;return .8
            end
            frame(0,.5);frame(.5,.5)
            assert(kh._buffs.damage_reduction.value_text=='-20%')
            frame(20)
            for id,card in pairs(cards) do assert(saved[id]==card.formatter) end
        ''')
        text = perf(vm)
        self.assertIn('stats=detail', text)
        self.assertIn('phase=damage_reduction n=2 valid=2 avg_ms=7.000 max_ms=7.000 slow2=2', text)
        for name in ('passive_health_regen', 'damage_increase', 'melee_damage_increase', 'total_dodge_chance'):
            self.assertIn(f'phase={name} n=2 valid=2 avg_ms=0.000', text)

    def test_missing_introspection_or_foreign_formatter_is_all_or_nothing(self):
        for setup in ('debug.getupvalue=nil', 'debug.getupvalue=function() error("off") end',
                      'cards.total_dodge_chance.formatter=function() return "0%" end',
                      'cards.damage_increase=cards.melee_damage_increase',
                      'cards.unknown=cards.total_dodge_chance'):
            with self.subTest(setup=setup):
                vm = classic()
                vm.execute('''
                    for i=1,16 do
                        local name,v=debug.getupvalue(kh.RefreshCalculatedBuffValues,i)
                        if name=='STAT_CARD_VALUE_TEXT' then cards=v end
                    end
                    local before=cards.damage_reduction.formatter
                ''' + setup + '''
                    frame(0,.5); assert(cards.damage_reduction.formatter==before); frame(20)
                ''')
                self.assertIn('phase=buff_values n=1 ', perf(vm))
                self.assertIn('stats=aggregate', perf(vm))
                self.assertNotIn('phase=damage_reduction ', perf(vm))

    def test_score_medals_and_render_via_real_kill(self):
        vm = classic()
        vm.execute('''
            frame(0)
            kh:add_kill('Enemy',25,true,nil,nil,nil,nil,'player')
            frame(.1); frame(21)
            assert(kh._heist_score_total==25 and kh._heist_kill_count==1 and kh._medal_card)
        ''')
        text = perf(vm)
        for name in ('kill_event', 'score_event', 'score_draw', 'medal_queue', 'medal_draw'):
            self.assertIn(f'phase={name} n=1 ', text)
        self.assertIn('phase=killfeed n=2 ', text)
        self.assertIn('triggers=start+kill', text)

    def test_later_combat_needs_new_kills_and_reserves_periodic_windows(self):
        vm = classic()
        vm.execute('''
            kh._event_assault_active=true; kh._sentry_kill_count=1
            frame(0); frame(20); frame(60); frame(62)
            kh._sentry_kill_count=2; frame(63); frame(83)
            kh._heist_kill_count=1; frame(124); frame(144)
            kh._sentry_kill_count=3; frame(185);frame(205)
            frame(244); frame(264)
        ''')
        text = perf(vm)
        self.assertIn('triggers=start+assault+kill stop=elapsed frames=1', text)
        self.assertEqual(text.count('triggers=combat stop=elapsed frames=1'), 2)
        self.assertIn('triggers=periodic stop=elapsed frames=1', text)
        self.assertEqual(text.count('PERF SUMMARY '), 4)

    def test_full_report_preserves_late_phases_and_spike_thresholds(self):
        vm = classic()
        vm.execute('''
            function managers.player:damage_reduction_skill_multiplier() cpu=cpu+.011;return .8 end
            frame(0,.5);frame(20)
        ''')
        text = perf(vm)
        self.assertIn('max_ms=11.000 slow2=1 slow5=1 slow10=1', text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '2026_12_14_log.txt'
            path.write_text(''.join(f'12:01:00 Lua: {line}\n' for line in text.splitlines()))
            result = '\n'.join(log_report(path, False)[0])
        self.assertIn('damage_reduction : 1/1', result)
        self.assertIn('≥ 10 ms : 1', result)
        self.assertIn('kill_event : aucun appel terminé', result)
        self.assertGreater(text.count('PERF PHASE '), 20)
        self.assertEqual(result.count('    '), text.count('PERF PHASE '))
        self.assertNotIn('mesure incomplète', result)

    def test_exact_gap_thresholds_do_not_count_rounding_noise(self):
        vm = classic()
        vm.execute('''
            for i=0,30 do frame(100+i*.05) end
            frame(120)
        ''')
        self.assertIn('gap33=30 gap50=0 gap_max_ms=50.00', perf(vm))

    def test_formatter_replacement_is_preserved_and_flagged(self):
        vm = classic()
        vm.execute('''
            for i=1,16 do
                local name,v=debug.getupvalue(kh.RefreshCalculatedBuffValues,i)
                if name=='STAT_CARD_VALUE_TEXT' then cards=v end
            end
            local original=cards.damage_increase.formatter
            frame(0,.5);assert(original~=cards.damage_increase.formatter)
            local replacement=function() return '-0%' end
            cards.damage_reduction.formatter=replacement
            frame(1,.5); Hooks.callbacks.KyoDebug_Destroy(hud)
            assert(cards.damage_reduction.formatter==replacement)
            assert(cards.damage_increase.formatter==original and kh.draw==original_draw)
        ''')
        self.assertIn('stop=destroy', perf(vm))
        self.assertIn('stats=partial', next(line for line in perf(vm).splitlines() if 'SUMMARY' in line))

    def test_legacy_report_and_explicit_overflow(self):
        old = 'phase=draw n=1 valid=1 avg_ms=3.000 max_ms=3.000 slow2=1'
        self.assertIn('pic 3.000 ms', timing(old))
        self.assertNotIn('≥ 5 ms', timing(old))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '2026_12_14_log.txt'
            prefix = '12:00:00 Lua: [KyoDebug] PERF '
            path.write_text(prefix+'SUMMARY mods/kyodev/ id=1 stop=elapsed\n'+
                            (prefix+'PHASE mods/kyodev/ id=1 '+old+'\n')*100)
            lines = log_report(path, False)[0]
        self.assertEqual(sum('pic 3.000 ms' in l for l in lines), MAX_PHASES)
        self.assertEqual(sum('bilan tronqué' in l for l in lines), 1)

    def test_source_refusal_is_explained_once_without_measuring_the_other_copy(self):
        for path, setup, reason in (
                ('@mods/copy/', '', 'draw_unverified'),
                ('@mods/kyodev/', 'debug.getinfo=nil', 'source_api_unavailable'),
                ('@mods/kyodev/', 'function kh.hudlist:update() end', 'provider_unverified'),
                ('@mods/kyodev/', 'function kh:ensure_panel() return true end', 'panel_unverified')):
            with self.subTest(reason=reason):
                vm = classic(path)
                vm.execute(setup + '\nfor i=0,300 do frame(i*.5) end')
                self.assertEqual((vm.globals().clocks, vm.globals().reads, perf(vm)), (0, 0, ''))
                self.assertEqual(vm.globals().clears, 301)
                self.assertTrue(vm.eval('kh.draw==original_draw'))
                lines = list(vm.globals().lines.values())
                self.assertEqual(lines.count('[KyoDebug] CHECK reason='+reason), 1)
                version = json.loads((TOOL/'mod.txt').read_text('utf-8-sig'))['version']
                self.assertEqual(lines.count('[KyoDebug] PROFILER version='+version), 1)
                with tempfile.TemporaryDirectory() as tmp:
                    p = Path(tmp)/'2026_12_14_log.txt'
                    p.write_text(''.join(f'20:11:47 Lua: {line}\n' for line in lines))
                    result = '\n'.join(log_report(p, False)[0])
                self.assertIn('reason='+reason, result)
                self.assertIn('PROFILER version='+version, result)
                self.assertNotIn('mods/copy', result)
                self.assertNotIn('PERF BEGIN', result)

    def test_delayed_sync_and_periodic_stats_share_one_throttled_update(self):
        vm = classic()
        vm.execute('''
            local value = 1.25
            local base = {weapon_tweak_data=function() return {categories={'test'}} end,
                is_category=function() return false end,
                damage_multiplier=function() cpu=cpu+.006; return value end}
            local unit = {base=function() return base end}
            local inventory = {equipped_unit=function() return unit end}
            function player:inventory() return inventory end
            function player:character_damage() end
            function managers.player:get_property(id,d) return d end
            function managers.player:get_current_state() return {} end
            function managers.player:temporary_upgrade_value(c,k,d) return d end
            frame(0,.5); frame(.5,.5); frame(1,.5); frame(1.49,.49)
            assert(not kh._bridge_delayed_sync_done and kh._buffs.damage_increase.value_text=='+25%')
            local draws = clears
            value = 1.5
            frame(1.5,.01)
            assert(clears==draws and kh._bridge_delayed_sync_done)
            assert(kh._buffs.damage_increase.value_text=='+50%')
            value = 1.05
            frame(2,.5); assert(not kh._buffs.damage_increase)
            frame(20)
        ''')
        text = perf(vm)
        self.assertIn('stats=detail', text)
        self.assertIn('phase=buff_sync n=1 valid=1 ', text)
        for name in ('buff_values', 'damage_native', 'damage_increase', 'damage_reduction',
                     'passive_health_regen', 'melee_damage_increase', 'total_dodge_chance',
                     'buff_counters', 'buff_hacker'):
            self.assertIn(f'phase={name} n=5 valid=5 ', text)

    def test_damage_sources_follow_the_live_receiver_without_extra_queries(self):
        vm = classic()
        vm.execute('''
            calls, enabled = 0, true
            function kh:is_buff_visible(id) return enabled and id=='damage_increase' end
            function player:inventory() return {equipped_unit=function()
                return {base=function() return equipped end} end} end
            function player:character_damage() end
            function managers.player:get_property(id,d) return d end
            function managers.player:get_current_state() return {} end
            function managers.player:temporary_upgrade_value(c,k,d) return d end
            equipped = {_blueprint={'private_item'}}
            function equipped:weapon_tweak_data() return {categories={'test'}} end
            function equipped:is_category() return false end
        ''')
        vm.execute('''
            function equipped:damage_multiplier()
                calls=calls+1; cpu=cpu+.006; return 1.25
            end
        ''', name='@lib/units/weapons/newraycastweaponbase.lua')
        vm.execute('''
            local function unused() error('extra query') end
            managers.blackmarket={damage_multiplier=unused, ignore_damage_upgrades=unused}
        ''', name='@lib/managers/blackmarketmanager')
        vm.execute('''
            local class={}
            class.__index=class
            function class:_part_data() error('extra query') end
            class.get_assembled_blueprint=class._part_data
            managers.weapon_factory=setmetatable({},class)
        ''', name='@lib/managers/weaponfactorymanager.lua')
        vm.execute('''
            function managers.weapon_factory:_part_data() error('extra query') end
        ''', name='@mods/private_path/lib/managers/weaponfactorymanager.lua')
        vm.execute('''
            local original, part = kh.ReadDamageMultiplier, managers.weapon_factory._part_data
            frame(0,.5); assert(kh._buffs.damage_increase.value_text=='+25%')
            enabled=false;frame(.5,.5);assert(not kh._buffs.damage_increase)
            enabled=true;frame(1,.5);frame(20)
            assert(calls==2 and kh.ReadDamageMultiplier==original)
            assert(managers.weapon_factory._part_data==part)
        ''')
        text = perf(vm)
        self.assertIn('phase=damage_native n=2 valid=2 avg_ms=6.000', text)
        summary, = [line for line in text.splitlines() if 'PERF SUMMARY' in line]
        self.assertIn('compat_n=2 compat_err=0 bp_table=2', summary)
        for field in ('src_base=new', 'src_market=file', 'src_ignore=file',
                      'src_assembled=file', 'src_part=other', 'src_ammo=missing'):
            self.assertIn(field, summary)
        self.assertNotIn('private_', text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '2026_12_14_log.txt'
            path.write_text(''.join(f'12:01:00 Lua: {line}\n' for line in text.splitlines()))
            result = '\n'.join(log_report(path, False)[0])
        self.assertIn('src_part=other', result)
        self.assertIn('kill_event : aucun appel terminé', result)

    def test_damage_sources_remember_transient_replacements_and_reset_at_limit(self):
        vm = classic(debug_first=False)
        vm.execute('''
            hits=0
            function original() hits=hits+1; return 1.25, nil, false, nil end
            equipped={damage_multiplier=original}
        ''', name='@lib/units/weapons/newraycastweaponbase.lua')
        vm.execute('''
            function replacement() hits=hits+1; return 1.5 end
        ''', name='@mods/private_path/unknown.lua')
        vm.execute('''
            local original_reader = kh.ReadDamageMultiplier
            frame(0,.01)
            local reader = kh.ReadDamageMultiplier
            assert(select('#',reader(equipped))==4)
            equipped.damage_multiplier=replacement
            assert(reader(equipped)==1.5)
            equipped.damage_multiplier=original
            for i=1,100 do assert(reader(equipped)==1.25) end
            assert(hits==102 and equipped.damage_multiplier==original)
            frame(20,.01); assert(kh.ReadDamageMultiplier==original_reader)
            assert(reader(equipped)==1.25 and hits==103)
            frame(121,.01); assert(kh.ReadDamageMultiplier(equipped)==1.25)
            Hooks.callbacks.KyoDebug_Destroy(hud)
            assert(kh.ReadDamageMultiplier==original_reader and hits==104)
        ''')
        text = perf(vm)
        first, second = [line for line in text.splitlines() if 'PERF SUMMARY' in line]
        self.assertIn('phase=damage_native n=102 valid=102 ', text)
        self.assertIn('compat_n=96 compat_err=0 bp_table=0 compat_cap=1', first)
        self.assertIn('src_base=new>other', first)
        self.assertIn('stop=destroy', second)
        self.assertIn('compat_n=1 compat_err=0 bp_table=0 compat_cap=0', second)
        self.assertIn('src_base=new ', second)
        self.assertNotIn('private_path', text)

    def test_damage_probe_does_not_invoke_custom_lookup_or_change_errors(self):
        vm = classic()
        vm.execute('''
            frame(0,.01)
            local hits, sentinel = 0, {}
            managers.blackmarket = setmetatable({}, {__index = function()
                hits=hits+1; error('unexpected manager lookup')
            end})
            managers.weapon_factory = setmetatable({}, {__metatable=false})
            local base = setmetatable({}, {__index = function(_, key)
                hits=hits+1; assert(key=='damage_multiplier')
                return function() error(sentinel) end
            end})
            local ok, err=pcall(kh.ReadDamageMultiplier,base)
            assert(not ok and err==sentinel and hits==1)
            frame(20,.01); assert(hits==1)
            frame(121,.01); frame(141,.01)
        ''')
        text = perf(vm)
        first, idle = [line for line in text.splitlines() if 'PERF SUMMARY' in line]
        self.assertIn('compat_n=1 compat_err=0', first)
        for field in ('src_base=unknown', 'src_market=unknown', 'src_part=unknown'):
            self.assertIn(field, first)
        self.assertEqual(text.count('phase=damage_native n=0 valid=0 '), 2)
        self.assertIn('compat_n=0 compat_err=0', idle)
        self.assertNotIn('src_', idle)

    def test_damage_native_scope_tracks_only_the_live_query(self):
        vm = classic()
        vm.execute('''
            local value, calls = 1.25, 0
            local base = {weapon_tweak_data=function() return {categories={'test'}} end,
                is_category=function() return false end}
            function base:damage_multiplier()
                calls=calls+1; cpu=cpu+.006; return value
            end
            function player:inventory() return {equipped_unit=function()
                return {base=function() return base end} end} end
            function player:character_damage() end
            function managers.player:get_property(id,d) cpu=cpu+.001;return d end
            function managers.player:get_current_state() return {} end
            function managers.player:temporary_upgrade_value(c,k,d) return d end
            local original = kh.ReadDamageMultiplier
            local enabled=true
            function kh:is_buff_visible(id) return enabled and id=='damage_increase' end
            frame(0,.5);assert(kh._buffs.damage_increase.value_text=='+25%')
            value=1.5;frame(.5,.5);assert(kh._buffs.damage_increase.value_text=='+50%')
            enabled=false;frame(1,.5);assert(not kh._buffs.damage_increase and calls==2)
            frame(20);assert(kh.ReadDamageMultiplier==original)
        ''')
        text = perf(vm)
        self.assertIn('phase=damage_increase n=2 valid=2 avg_ms=7.000', text)
        self.assertIn('phase=damage_native n=2 valid=2 avg_ms=6.000 max_ms=6.000 slow2=2 slow5=2', text)
