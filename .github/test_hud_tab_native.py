"""P3: ordinary desktop heist Tab (NewHudStatsScreen), not the legacy stats GUI.

Two isolated LuaJIT VMs per size, no mod vs the manifest's in-scope contexts.
The portable run checks populated surfaces; only the checkout drives the game
controller, stats factory/layout/animations, loot publications and updater.
The host reproduces the four stock GUI root layers and the saferect setup
callback. Pictograms, font metrics and the compositor are doubles, not pixels.
"""
import unittest

from lupa.luajit21 import LuaError

import hud_notice_fixture as fixture

HUD = 'lib/managers/hudmanager'
PD2 = HUD + 'pd2'
STANDARD = 'lib/units/beings/player/states/playerstandard'
LOOT = 'lib/managers/lootmanager'
FULL = ('core/lib/managers/coreguidatamanager', 'lib/managers/menu/extendedpanel',
        'lib/managers/menu/uiplacer', 'lib/managers/menu/extendeduielemets', 'lib/managers/hud/newhudstatsscreen')
METHODS = {
    'core/lib/utils/coreevent': 'callback',
    'lib/managers/hud/hudobjectives': 'HUDBGBox_create',
    HUD: 'HUDManager:_setup_workspaces HUDManager:workspace HUDManager:load_hud HUDManager:setup HUDManager:layout '
         'HUDManager:_create_bounding_boxes HUDManager:_create_overlay_list HUDManager:_collision_rects HUDManager:_is_mutex '
         'HUDManager:alive HUDManager:exists HUDManager:script HUDManager:show HUDManager:_validate_components '
         'HUDManager:update HUDManager:add_updator HUDManager:remove_updator',
    PD2: 'HUDManager:_setup_stats_screen HUDManager:show_stats_screen HUDManager:hide_stats_screen '
         'HUDManager:showing_stats_screen HUDManager:loot_value_updated',
    'lib/units/beings/player/playerbase': 'PlayerBase:stats_screen_visible PlayerBase:set_stats_screen_visible',
    STANDARD: 'PlayerStandard:_get_input PlayerStandard:_update_check_actions',
    LOOT: 'LootManager:sync_secure_loot LootManager:_check_triggers LootManager:get_mandatory_bags_data '
          'LootManager:get_secured_mandatory_bags_amount LootManager:get_secured_bonus_bags_amount '
          'LootManager:get_secured_mandatory_bags_value LootManager:get_secured_bonus_bags_value '
          'LootManager:get_real_value LootManager:get_real_total_small_loot_value',
    'lib/managers/moneymanager': 'MoneyManager:get_secured_mandatory_bags_money MoneyManager:get_secured_bonus_bags_money',
    'lib/managers/experiencemanager': 'ExperienceManager:cash_string',
}
CONTEXTS = ('lib/managers/menumanager', 'lib/managers/playermanager', STANDARD, LOOT, *FULL, *METHODS)
SIZES = ((1920, 1080), (1024, 768))
CARDS = ('Patrouille', 'Garde', 'Renfort')
# Observe both sides of synchronous publications, plus the moving panes. No
# manual hide/fullscreen toggles or direct call to a stats rebuild in the replay.
FLOW = (('before', ''), ('press', "tab.input('press')"), ('opening', 'tab.frame(.165)'),
        ('open', "tab.input('held'); tab.frame(.165)"), ('bag', "tab.bank('gold')"),
        ('held', 'tab.progress=6; tab.frame(.125)'), ('bonus', "tab.bank('painting')"),
        ('release', "tab.input('release')"), ('closing', 'tab.frame(.165)'),
        ('returned', 'tab.frame(.21)'), ('fresh_kill', 'tab.frame(.15)'))
SETTLED = {'open', 'bag', 'held', 'bonus'}
PORTABLE = tuple(step for step in FLOW if step[0] not in ('opening', 'closing'))


def game():
    chunks = fixture.game_chunks(METHODS, FULL)
    # The complete _get_input body closes over this module-local platform flag.
    return [(name, ('local win32 = IS_PC\n' if name == 'PlayerStandard:_get_input' else '') + code)
            for name, code in chunks]


def boot(size, chunks, mod, fault, foundation, cards=CARDS, *, mode=1):
    def configure(vm):
        vm.globals().tab.setup(*size)
        if mod:
            vm.globals().kyohud.settings = None  # load the actual killfeed defaults via ky_options

    vm = fixture.scene(('hud_notice_gui.lua', 'text_chat_gui.lua', 'tab_screen_host.lua', 'tab_screen_observer.lua'),
                       chunks, mod=mod, contexts=CONTEXTS, before_mod=configure, fault=fault if mod else None)
    if mod:
        opts = vm.globals().kyohud.settings
        opts.killfeed_mode = mode  # The card oracle checks each requested name separately.
        opts.enable_hud_foundation = opts.enable_player = opts.enable_crew = foundation
        if cards != CARDS:
            opts.killfeed_size = len(cards)
    if chunks is None:
        vm.execute('tab.mount_portable()')
    vm.execute('hud:init_finalize(); tab.frame(.1)')
    if mod:
        for name in cards:
            vm.globals().kyohud.add_kill(vm.globals().kyohud, name, 5, False)
    vm.execute('tab.frame(.15)')
    return vm


def inject(body):
    return "Hooks:PostHook(HUDManager,'update','InjectedTabFault',function() " \
           "if tab.full and tab.full:visible() and not tab.injected and tab.left:x()>0 then tab.injected=true; " + body + ' end end)'


FLASH = inject("local p=tab.label(tab.left,'OPEN THE VAULT'); local a=p:alpha(); p:set_alpha(0); p:set_alpha(a)")
COPY = inject("s.full.panel:text({name='copy',text='OPEN THE VAULT',x=500,y=60,w=230,h=28})")
ICON_COPY = inject("s.full.panel:bitmap({texture='guis/dlcs/trk/textures/pd2/lock',x=500,y=60,w=50,h=50})")


def cover(layer):
    # Exactly the same painted rectangle; change only the layer of its ancestor.
    return inject("local p=tab.label(tab.left,'OPEN THE VAULT'); local src,dst=hud._workspace,hud._saferect; "
                  "local x=(src.x+(p:world_x()+4)*src.scale-dst.x)/dst.scale; "
                  "local y=(src.y+(p:world_y()+4)*src.scale-dst.y)/dst.scale; "
                  f"local a=s.player.panel:panel({{w=s.player.panel:w(),h=s.player.panel:h(),layer={layer}-2}}); "
                  "a:rect({name='foreign_cover',layer=2,x=x,y=y,w=12,h=8,color=Color.white})")


class HeistTabTests(unittest.TestCase):
    def compare(self, size, chunks=None, *, steps=FLOW, foundation=False, fault=None, cards=CARDS, check_underlay=False):
        runs = []
        for mod in (False, True):
            vm = boot(size, chunks, mod, fault, foundation, cards)
            t, gui, s = vm.globals().tab, vm.globals().notice_gui, vm.globals().s
            frames, live_cards = {}, cards if mod else ()
            for phase, action in steps:
                draws = gui.draws
                if mod and phase == 'fresh_kill':
                    kh = vm.globals().kyohud
                    kh.add_kill(kh, 'Relève', 5, False)
                    live_cards = (*cards[1:], 'Relève')
                vm.execute(action, name='@tab/' + phase)
                frames[phase] = dict(t.snapshot(phase in SETTLED, *live_cards).items())
                self.assertEqual(list(t.foreign.values()) + list(s.mod_writes.values()), [], phase + ': write to native Tab/HUD')
                self.assertEqual(frames[phase]['extra'], '', phase + ': off-panel Tab copy')
                if mod:
                    if 'tab.frame(' in action and not phase.startswith('slide_'):
                        self.assertGreater(gui.draws, draws, phase + ': no killfeed redraw')
                    if phase == 'fresh_kill':
                        self.assertEqual(gui.count(cards[0]), 0, 'oldest card was not retired')
                    if check_underlay and phase == 'open':
                        self.assertTrue(t.underlays['foreign_cover/OPEN THE VAULT'], 'control did not actually intersect')
                    if foundation:
                        self.assertEqual(t.actor_labels(), ('75%', 'Dallas', 'AlPhA', 'Hoxton'), phase)
                if chunks and phase == 'open':
                    vm.execute("tab.old_bag=tab.label(tab.left,'1/2'); tab.track=tab.label(tab.right,'Inside job')")
                if chunks and phase in ('bag', 'held', 'bonus'):
                    vm.execute("assert(tab.track==tab.label(tab.right,'Inside job')); "
                               "assert(not tab.attached(tab.old_bag,tab.left))")
            runs.append((frames, list(t.writes.values())))
        (stock, writes), (active, observed) = runs
        self.assertTrue(writes, 'empty native observation')
        for phase in stock:
            for key in stock[phase].keys() | active[phase].keys():
                self.assertEqual(active[phase].get(key), stock[phase].get(key), f'{phase}.{key}')
        self.assertEqual(observed, writes, 'native write sequence changed')
        return stock

    def test_portable_populated_tab_update_and_return_with_active_feed(self):
        for size in SIZES:
            with self.subTest(size=size):
                f = self.compare(size, steps=PORTABLE)
                for phase, count in (('open', '1/2'), ('bag', '2/2'), ('bonus', '2/2+1')):
                    self.assertCountEqual(f[phase]['labels'].splitlines(), ['OPEN THE VAULT', count, 'Inside job'])
                self.assertEqual(f['returned']['labels'], '')

    def test_portable_detects_native_flash_duplicate_and_cross_workspace_cover(self):
        self.check_detectors(None, PORTABLE)

    def check_detectors(self, chunks, steps):
        self.compare(SIZES[1], chunks, steps=steps, fault=cover(54), check_underlay=True)
        faults = [(FLASH, AssertionError, 'write to native Tab/HUD'), (COPY, AssertionError, 'off-panel Tab copy'),
                  (cover(55), LuaError, r'foreign_cover \(55 vs 55\) covers Tab: OPEN THE VAULT'),
                  (cover(56), LuaError, r'foreign_cover \(56 vs 55\) covers Tab: OPEN THE VAULT')]
        if chunks:
            faults.append((ICON_COPY, AssertionError, 'off-panel Tab copy'))
        for fault, error, why in faults:
            with self.subTest(why=why), self.assertRaisesRegex(error, why):
                self.compare(SIZES[1], chunks, steps=steps, fault=fault)

    def test_native_detectors_on_real_stats_contents(self):
        self.check_detectors(game(), FLOW)

    def test_native_tab_loot_and_hud_handoff(self):
        chunks = game()
        for size in SIZES:
            for foundation in (False, True):
                with self.subTest(size=size, player_and_crew=foundation):
                    f = self.compare(size, chunks, foundation=foundation)
                    for phase in f:
                        expected = phase in ('press', 'opening', 'open', 'bag', 'held', 'bonus')
                        for key in ('pressed', 'showing', 'updater'):
                            self.assertEqual(f[phase][key], expected, f'{phase}.{key}')
                        self.assertEqual(f[phase]['loaded'], phase != 'before', phase + ': first-press factory')
                        self.assertFalse(f[phase]['safe']); self.assertTrue(f[phase]['player'] and f[phase]['player_full'])
                    self.assertFalse(f['before']['full']); self.assertEqual(f['before']['labels'], '')
                    for key in ('left_alpha', 'right_alpha', 'objectives_panel'):
                        self.assertGreater(f['opening'][key], 0); self.assertLess(f['opening'][key], 1)
                        self.assertGreater(f['closing'][key], 0); self.assertLess(f['closing'][key], 1)
                    for phase, bags, money, progress, n in (('open', '1/2', '$1,250', 2, 2), ('bag', '2/2', '$2,500', 2, 3),
                                                             ('held', '2/2', '$2,500', 6, 3), ('bonus', '2/2+1', '$3,300', 6, 4)):
                        frame = f[phase]
                        self.assertEqual(frame['secured'], n)
                        self.assertCountEqual(frame['labels'].splitlines(), ['DAY 1/2', 'BRANCH BANK', 'DIFFICULTY', 'HARD',
                            'Payout $7,500', 'OBJECTIVES', 'OPEN THE VAULT', 'Find the keycard.', 'Bags secured', bags,
                            'BODY BAGS', '3', 'Bag value', money, 'INSTANT CASH', '$175', 'Tracked', 'Inside job',
                            'Visit the vault.', 'PLAYING: The Mark', f' {progress} / 10 ', '<progress>',
                            'guis/textures/pd2/hud_tabs', 'test/body_bag', 'test/tracked', 'guis/dlcs/trk/textures/pd2/lock'])
                        self.assertEqual((frame['teammates_panel'], frame['objectives_panel'], frame['chat_panel']), (.5, 0, .5))
                    self.assertEqual(f['release']['geometry'], f['bonus']['geometry'])  # closing hasn't advanced yet
                    for phase in ('returned', 'fresh_kill'):
                        frame = f[phase]
                        self.assertTrue(frame['full'] and frame['requested'])  # stock leaves the component shown
                        self.assertEqual(frame['labels'], '')
                        self.assertEqual((frame['left_alpha'], frame['right_alpha'], frame['bottom_alpha']), (0, 0, 0))
                        self.assertEqual((frame['teammates_panel'], frame['objectives_panel'], frame['chat_panel']), (1, 1, 1))

    def test_native_full_killfeed_during_both_slides(self):
        chunks = game()

        def slide(side):
            return [(f'slide_{side}_{i}', 'tab.frame(1/60)') for i in range(20)]

        steps = (('before', 'tab.fill_tracker()'), FLOW[1], *slide('in'), *FLOW[3:8], *slide('out'), *FLOW[-2:])
        for size in SIZES:
            with self.subTest(size=size):
                f = self.compare(size, chunks, steps=steps, foundation=True, cards=(*CARDS, 'Agent', 'Sniper'))
                for phase in SETTLED:
                    labels = f[phase]['labels'].splitlines()
                    for title in ('Inside job', 'The extra mile', 'Last one out', 'Spotter'):
                        self.assertEqual(labels.count(title), 1, phase)
                    self.assertEqual(labels.count('<progress>'), 4, phase)


if __name__ == '__main__':
    unittest.main()
