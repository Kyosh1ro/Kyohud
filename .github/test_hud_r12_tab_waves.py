"""Finite-wave TAB through the original input, factory and Skirmish relays."""
import unittest

from test_hud_team_tab import SIZES, boot, edge, fixture, game, prepare, text


SKIRMISH = 'lib/managers/skirmishmanager'
SCREEN = 'lib/managers/hud/hudstatsscreenskirmish'
SETUP = """
local sk,job=managers.skirmish,managers.job
local level=job:current_level_data()
local state=managers.groupai:state()
local mode=arena and 'skirmish' or 'safehouse'
local id=arena and 'skm_bank' or 'chill_combat'
level.group_ai_state,level.wave_count=mode,arena and 9 or 3
tweak_data.levels[id]=level
function job:current_job_id() return id end
function job:current_level_id() return id end
function job:current_level_data() return level end
job.current_level_wave_count=JobManager.current_level_wave_count
for k,v in pairs(SkirmishManager) do sk[k]=v end
Global.game_settings.weekly_skirmish=weekly
function Network:is_server() return host end
function Network:is_client() return not host end
function state:get_assault_number() return assault end
assault=host and 2 or 0
sk._synced_wave_number=host and 0 or 2
sk._current_ransom_amount=1250000
hud._hud_assault_corner={_wave_number=arena and 0 or 2,_max_waves=level.wave_count}
tab_strings.hud_weekly_skirmish='Weekly Holdout'
tab_strings.hud_skirmish='Holdout'
tab_strings.hud_skirmish_ransom='Ransom'
active={vault={text='Protect the hostage',description='Keep the police away.'}}
function managers.objectives:get_active_objectives() return active end
function managers.player:num_local_minions() return 2 end
function managers.hud:present_mid_text(params) announced=(announced or 0)+1 end
"""


def wave_scene(arena=True, host=True, weekly=False, size=SIZES[0], mod=True):
    methods={SKIRMISH:' '.join('SkirmishManager:'+s for s in (
        'is_skirmish', 'is_weekly_skirmish', 'current_wave_number', 'current_ransom_amount', 'set_ransom_amount')),
        'lib/managers/jobmanager':'JobManager:current_level_wave_count'}
    chunks=game()+[('waves/classes','SkirmishManager={};JobManager={}')] + fixture.game_chunks(methods,(SCREEN,))
    vm=boot(size,chunks,True,None,True)
    prepare(vm)
    vm.globals().arena, vm.globals().host, vm.globals().weekly=arena,host,weekly
    vm.execute(SETUP)
    vm.globals().kyohud.settings.enable_team_tab=mod
    return vm


class WaveBoardTests(unittest.TestCase):
    def test_holdout_both_roles_and_weekly_preserve_live_team_and_ransom(self):
        for host in (False,True):
            for weekly in (False,True):
                for size in SIZES:
                    with self.subTest(host=host, weekly=weekly, size=size):
                        vm=wave_scene(True,host,weekly,size)
                        edge(vm,'press')
                        self.assertTrue(vm.eval('getmetatable(hud._hud_statsscreen)==HUDStatsScreenSkirmish'))
                        self.assertTrue(vm.eval('observe().visible'), 'stock holdout route still active')
                        shown=text(vm)
                        for value in ('WEEKLY HOLDOUT' if weekly else 'HOLDOUT','Branch Bank','WAVE 2/9',
                                      'RANSOM','$1,250,000','Protect the hostage','Keep the police away.',
                                      'CREW / SKILLS','37','5','Hacker','Inside job'):
                            self.assertIn(value,shown)
                        self.assertFalse(any('Instant cash' in s or 'Payout' in s for s in shown))
                        vm.execute('check_board(); managers.skirmish:set_ransom_amount(2600000)')
                        self.assertEqual(vm.eval('announced'),1)
                        self.assertEqual(text(vm).count('$2,600,000'),1)
                        self.assertNotIn('$1,250,000',text(vm))
                        vm.execute("""
                            if host then assault=3 else hud._hud_assault_corner._wave_number=3 end
                            active.vault.description='Defend the doors.';tab.frame(.26);check_board()
                        """)
                        self.assertIn('WAVE 3/9',text(vm));self.assertIn('Defend the doors.',text(vm))
                        self.assertNotIn('Keep the police away.',text(vm))
                        vm.execute("active={};tab.frame(1.05);check_board()")
                        self.assertNotIn('Protect the hostage',text(vm))
                        edge(vm,'release');vm.execute('tab.frame(.34)')
                        self.assertFalse(vm.eval('observe().found or hud:showing_stats_screen()'))
                        self.assertTrue(vm.eval('rawget(hud._hud_statsscreen,"show")==nil'))

    def test_raid_counts_waves_not_days_keeps_normal_rewards_and_no_ransom(self):
        for host in (True,False):
            with self.subTest(host=host):
                vm=wave_scene(False,host)
                edge(vm,'press');vm.execute('tab.frame(.02); tab.frame(.02)')
                self.assertTrue(vm.eval('getmetatable(hud._hud_statsscreen)==HUDStatsScreen'))
                shown=text(vm)
                self.assertTrue(any('WAVE 2/3' in s and 'HARD' in s for s in shown),shown[:12])
                self.assertTrue(any('Payout' in s for s in shown))
                self.assertFalse(any('RANSOM' in s or 'Day ' in s for s in shown))
                self.assertIn('Protect the hostage',shown);self.assertIn('Keep the police away.',shown)
                vm.execute("""
                    active.other={text='Keep control',description='Do not let go.'}
                    assault=3;hud._hud_assault_corner._wave_number=3;tab.frame(.28);check_board()
                """)
                self.assertTrue(any('WAVE 3/3' in s for s in text(vm)))
                self.assertIn('Do not let go.',text(vm))
                vm.execute('active.vault=nil;tab.frame(.31);check_board()')
                self.assertNotIn('Protect the hostage',text(vm));self.assertIn('Keep control',text(vm))
                edge(vm,'release');self.assertFalse(vm.eval('observe().found'))

    def test_closed_and_unqualified_modes_keep_the_factory_and_never_own_a_foreign_method(self):
        for fault in ('disabled','foreign','bad total','invalid wave','late writer','lost relay','overflow'):
            with self.subTest(fault=fault):
                vm=wave_scene(mod=fault!='disabled')
                override="""
                    local old=HUDStatsScreenSkirmish.recreate_left
                    function HUDStatsScreenSkirmish:recreate_left(...)
                        foreign=(foreign or 0)+1;return old(self,...)
                    end
                """
                if fault=='foreign': vm.execute(override,name='@mods/other/left.lua')
                if fault=='bad total': vm.execute('hud._hud_assault_corner._max_waves=3')
                if fault=='invalid wave': vm.execute('assault=10')
                edge(vm,'press')
                if fault in ('late writer','lost relay','overflow'):
                    self.assertTrue(vm.eval('observe().visible'))
                    if fault=='late writer': vm.execute(override,name='@mods/other/left.lua')
                    if fault=='lost relay': vm.execute('hud._hud_assault_corner=nil')
                    if fault=='overflow': vm.execute("active.vault.text=string.rep('W',500)")
                vm.execute('tab.frame(.31);tab.frame(.35)')
                self.assertFalse(vm.eval('observe().found'))
                self.assertTrue(vm.eval('hud:showing_stats_screen() and hud._hud_statsscreen._left:alpha()>0'))
                if 'writer' in fault or fault=='foreign': self.assertGreater(vm.eval('foreign'),0)
                edge(vm,'release')

    def test_wave_readbacks_and_restoration_on_reopen(self):
        for path in ('header/day_risk','header/loot/mode','header/payout','header/instant_cash',
                     'objective_1/title','objective_1/detail'):
            with self.subTest(path=path):
                vm=wave_scene()
                edge(vm,'press');vm.execute('tab.frame(.4);check_board()')
                vm.globals().path=path
                vm.execute("""
                    local node=assert(s.full.panel:child('kyohud_team_tab'))
                    for part in path:gmatch('[^/]+') do node=assert(node:child(part)) end
                    assert(c.ink(node) and node:text()~='')
                    node:set_alpha(0);tab.frame(.28);tab.frame(.35)
                """)
                self.assertFalse(vm.eval('observe().found'))
                self.assertTrue(vm.eval('hud._hud_statsscreen._left:alpha()>0'))
                edge(vm,'release');vm.execute('tab.frame(.5)');edge(vm,'press')
                self.assertIn('WAVE 2/9',text(vm));edge(vm,'release')

    def test_live_wave_edits_never_write_through_a_detached_surface(self):
        for path, action in (
                ('header', 'assault=3'),
                ('header/day_risk', 'assault=3'),
                ('header/loot', 'Global.game_settings.weekly_skirmish=true'),
                ('header/loot/mode', 'Global.game_settings.weekly_skirmish=true'),
                ('header/payout', 'managers.skirmish:set_ransom_amount(2600000)'),
                ('objective_1/title', "active.vault.text='Next step'"),
                ('objective_1/detail', "active.vault.description='Hold the doors.'"),
                ('objective_1', 'active={}')):
            with self.subTest(path=path):
                vm=wave_scene();edge(vm,'press');vm.globals().path=path
                writes, restored=vm.execute("""
                    tab.frame(.4);check_board()
                    local node=assert(s.full.panel:child('kyohud_team_tab'))
                    for part in path:gmatch('[^/]+') do node=assert(node:child(part)) end
                    assert(node:visible() and node:parent()~=s.full.panel)
                    local n=0
                    node.parent=function() return s.full.panel end
                    local function observe_writes(p)
                        for _,key in ipairs({'set_text','set_font_size','set_range_color','show','hide'}) do
                            local setter=p[key]
                            if setter then p[key]=function(...) n=n+1;return setter(...) end end
                        end
                    end
                    observe_writes(node)
                    if path=='header' then observe_writes(node:child('day_risk')) end
                    if path=='header/loot' then observe_writes(node:child('mode')) end
                """+action+""";
                    tab.frame(.28);tab.frame(.35)
                    return n,not observe().found and hud:showing_stats_screen() and hud._hud_statsscreen._left:alpha()>0
                """)
                self.assertEqual((writes,restored),(0,True))
                if path=='header/payout': self.assertEqual(vm.eval('announced'),1)
                edge(vm,'release');vm.execute('tab.frame(.5)');edge(vm,'press')
                vm.execute('check_board()');edge(vm,'release')

    def test_raid_rejects_lost_header_text_before_width_and_risk_writes(self):
        for key in ('heist', 'day_risk'):
            with self.subTest(key=key):
                vm=wave_scene(False);edge(vm,'press');vm.globals().target=key
                writes=vm.execute("""
                    tab.frame(.4);check_board()
                    local header=s.full.panel:child('kyohud_team_tab'):child('header')
                    local node=assert(header:child(target))
                    assert(c.ink(node) and node:parent()==header)
                    node.parent=function() return s.full.panel end
                    local n=0
                    for _,key in ipairs({'set_w','set_text','set_range_color'}) do
                        local f=node[key];node[key]=function(...) n=n+1;return f(...) end
                    end
                    if target=='heist' then managers.job:current_level_data().name_id='another'
                    else assault=3;hud._hud_assault_corner._wave_number=3 end
                    tab.frame(.28);tab.frame(.35)
                    assert(not observe().found and hud:showing_stats_screen() and hud._hud_statsscreen._left:alpha()>0)
                    return n
                """)
                self.assertEqual(writes,0)
                edge(vm,'release')

    def test_zero_before_first_assault_reopen_and_client_join_do_not_reuse_the_last_total(self):
        vm=wave_scene(host=False)
        vm.execute('managers.skirmish._synced_wave_number=0;managers.skirmish._current_ransom_amount=0')
        edge(vm,'press');self.assertIn('WAVE 0/9',text(vm));self.assertIn('$0',text(vm))
        edge(vm,'release');vm.execute('tab.frame(.4);assault=5;Global.game_settings.weekly_skirmish=true')
        edge(vm,'press');self.assertIn('WAVE 5/9',text(vm));self.assertIn('WEEKLY HOLDOUT',text(vm))
        edge(vm,'release')
