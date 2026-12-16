"""World HUD on desktop: compare stock and active KyoHUD, not two copies of stock logic.

Portable checks use populated surfaces. KYOHUD_PD2_LUA supplies the original producers,
projection decisions, HUD update and coroutines; the camera and GUI are not Diesel.
"""
import os
import re
import unittest
from itertools import product
from pathlib import Path

from lupa.luajit21 import LuaError

import hud_notice_fixture as fixture

HUD = 'lib/managers/hudmanager'
PD2 = HUD + 'pd2'
CONTEXTS = ('lib/managers/playermanager', 'lib/units/beings/player/playerdamage',
            'lib/network/base/networkpeer', 'lib/units/interactions/interactionext',
            'lib/managers/hud/hudteammate', HUD, PD2, 'lib/managers/mission/elementwaypoint',
            'lib/units/props/waypointext', 'lib/network/handlers/unitnetworkhandler')
HOSTS = ('hud_notice_gui.lua', 'world_marker_host.lua', 'world_markers_native.lua')
PORTABLE = (('visible', 'w.portable_open(); w.step(.125)'), ('hidden', 'w.hide_portable(); w.step(.125)'))
MUTATION = """Hooks:PostHook(HUDManager,'update','InjectedMarkerFlash',function()
    local p=s.player.panel:child('bitmap41'); if not p then return end
    local alpha=p:alpha(); p:set_alpha(0); p:set_alpha(alpha) end)"""
DUPLICATE = """Hooks:PostHook(HUDManager,'update','InjectedExtraLabel',function()
    local p=s.full.panel:child('name_label1')
    if p and not w.copy then w.copy=kyohud.hud.runtime._root_panel:text({name='other_caption',
        text=p:child('text'):text(),w=220,h=24}) end end)"""

FULL = ('lib/utils/game_state_machine/gamestatefilters', 'core/lib/managers/coreguidatamanager',
        'lib/managers/menu/circleguiobject', 'lib/units/props/waypointext')
METHODS = {
    HUD: '''HUDManager:script HUDManager:update HUDManager:_init_player_hud_values HUDManager:_setup_workspaces
        HUDManager:workspace HUDManager:alive HUDManager:_player_hud_layout HUDManager:add_waypoint
        HUDManager:remove_waypoint HUDManager:get_waypoint_data HUDManager:set_waypoint_timer_pause
        HUDManager:change_waypoint_icon HUDManager:remove_hud_info_by_unit HUDManager:_update_name_labels HUDManager:_update_waypoints''',
    PD2: '''HUDManager:_add_name_label HUDManager:align_teammate_name_label HUDManager:_get_name_label
        HUDManager:_name_label_by_peer_id HUDManager:_remove_name_label HUDManager:teammate_progress
        HUDManager:_animate_label_interact HUDManager:add_vehicle_name_label''',
    'lib/managers/hud/hudteammate': 'HUDTeammate:teammate_progress',
    'lib/managers/hud/hudinteraction': 'HUDInteraction:_animate_interaction_complete',
    'lib/units/vehicles/basevehiclestate': 'BaseVehicleState:create_name_hud BaseVehicleState:remove_name_hud',
    'lib/units/interactions/interactionext': '''IntimitateInteractionExt:interact IntimitateInteractionExt:_at_interact_interupt
        IntimitateInteractionExt:sync_interacted''',
    'lib/managers/mission/elementwaypoint': '''ElementWaypoint:on_executed ElementWaypoint:client_on_executed
        ElementWaypoint:operation_remove''',
    'lib/managers/criminalsmanager': '''CriminalsManager:character_by_peer_id CriminalsManager:character_data_by_peer_id
        CriminalsManager:character_color_id_by_unit''',
    'lib/managers/experiencemanager': 'ExperienceManager:gui_string',
    'lib/tweak_data/hudiconstweakdata': 'HudIconsTweakData:get_icon_data',
    'lib/network/base/basenetworksession': 'BaseNetworkSession:peer_by_user_id',
    'lib/network/base/networkpeer': 'NetworkPeer:user_id',
    'lib/network/base/handlers/basenetworkhandler': 'BaseNetworkHandler._verify_gamestate BaseNetworkHandler._verify_sender',
    'lib/utils/game_state_machine/gamestatemachine': 'GameStateMachine:verify_game_state',
    'lib/network/handlers/unitnetworkhandler': 'UnitNetworkHandler:sync_teammate_progress',
    'core/lib/utils/coremath': 'math.bezier',
    'core/lib/utils/coreevent': 'callback',
}


def game_chunks():
    chunks = fixture.game_chunks(METHODS, FULL)
    # These methods close over file-local mutable vectors. Include the declarations
    # from the same checkout in the same lexical chunk; never substitute globals.
    src = fixture.downed.read(Path(os.environ['KYOHUD_PD2_LUA']) / (HUD + '.lua'))
    for i, (name, body) in enumerate(chunks):
        if name in ('HUDManager:_update_name_labels', 'HUDManager:_update_waypoints'):
            locals_ = re.search(r'^((?:local \w+ = Vector3\(\)\n)+)\n' + re.escape('function ' + name + '('), src, re.M)
            if not locals_:
                raise AssertionError('missing native vector declarations for ' + name)
            chunks[i] = name, locals_[1] + body
    return chunks


PROJECTION = (
    ('present', 'w.mission(s.pm:player_unit()); w.add_label(); w.step(.125)'),
    ('on_screen', 'w.step(.5); w.step(.5)'),
    ('throttled', 'w.cam.pos.x=70; w.head_height=185; w.step(.001)'),
    ('offscreen', 'w.cam.pos.x=-6000; w.step(.3)'),
    ('edge', 'w.step(.7)'),
    ('behind', 'w.cam.pos=Vector3(0,2400,160); w.step(.1)'),
    ('back', 'w.cam.pos=Vector3(0,0,160); w.step(.3); w.step(.7)'),
    ('no_camera', 'w.camera=false; w.cam.pos.x=140; w.step(.125)'),
    ('recovered', 'w.camera=true; w.step(.125)'),
    ('removed', 'w.element:operation_remove(); s.helper:unit()._alive=false; w.step(.125)'),
)

INTERACTION = (
    ('ready', 'w.add_label(); w.mission(s.pm:player_unit()); w.step(.125)'),
    ('ignored', "w.interact(true,false,w.unknown); s.queued='menu_main'; w.interact(true,false); s.queued='ingame_standard'"),
    ('start', 'w.interact(true,false)'), ('action_half', 'w.step(.5); w.step(.5)'),
    ('driving', 'w.driving=true; w.step(.25)'), ('on_foot', 'w.driving=false; w.step(.25)'),
    ('cancel', 'w.interact(false,false)'), ('stopped', 'w.step(.25)'),
    ('awaiting_success', 'w.interact(true,false); w.step(2); w.step(.125)'),
    ('confirmed', 'w.interact(false,true)'), ('effect', 'w.step(.25)'), ('finished', 'w.step(.5)'),
)


def boot(mod, chunks, client, size, scale, fault=None):
    def setup(vm):
        if chunks is not None:
            # Retain the game's chunk identity for the stock writer guard. The
            # shared notice loader normally labels isolated methods by symbol.
            vm.execute(dict(chunks)['HUDTeammate:teammate_progress'], name='@lib/managers/hud/hudteammate.lua')
        vm.globals().w.setup(client, *size)

    lua = fixture.scene(HOSTS, chunks, mod=mod, contexts=(*CONTEXTS, *METHODS, *FULL), fault=fault,
                        before_mod=setup)
    if mod:
        lua.globals().kyohud.settings.hud_scale = scale
        lua.execute('kyohud.settings.enable_killfeed=true')
    lua.execute('hud:init_finalize(); w.step(.125)')
    if mod:
        lua.execute('assert(s.card_health()=="75%"); kyohud:add_kill("Patrouille",5,false)')
    return lua


class WorldMarkerTests(unittest.TestCase):
    def compare(self, steps, chunks=None, *, client=False, size=(1920, 1080), scale=1, fault=None):
        results = []
        for mod in (False, True):
            lua = boot(mod, chunks, client, size, scale, fault if mod else None)
            w, g, s = lua.globals().w, lua.globals().notice_gui, lua.globals().s
            frames = {}
            for phase, action in steps:
                before = g.draws
                lua.execute(action, name='@world/' + phase)
                frames[phase] = dict(w.snapshot().items())
                if mod and phase in ('visible', 'on_screen', 'action_half', 'effect', 'moving_unit'):
                    self.assertGreater(g.draws, before, 'KyoHUD did not redraw during ' + phase)
                    self.assertEqual(g.count_in(lua.globals().notice_gui.combat(), 'Patrouille'), 1)
                    self.assertEqual(s.card_health(), '75%')
                if mod and phase == 'throttled':
                    self.assertEqual(g.draws, before, 'expected a throttled combat draw')
                if chunks is not None and phase in ('on_screen', 'throttled', 'edge', 'action_half', 'effect', 'moving_unit'):
                    w.clear_sightline()
                if mod and phase in ('action_half', 'driving', 'stopped', 'effect'):
                    w.check_card({'action_half': 'Crochetage 50%', 'driving': 'Crochetage 62%'}.get(phase))
                    self.assertEqual(s.calls.KyohHUD_Actors_Progress, frames[phase]['relay'])
            self.assertEqual([*w.writes.values(), *s.mod_writes.values()], [], 'non-native write to a world HUD surface')
            results.append((frames, dict(w.native.items())))
        stock, active = results
        for phase in stock[0]:
            # Only the slot's own circle (including its two completion bitmaps)
            # is replaced. Keep comparing the entire world trace and fraction.
            if chunks is not None:
                self.expect(active[0][phase], mate_ring=False, mate_fraction=0,
                            all_rings=active[0][phase].get('world_rings', 0))
            for key in sorted(stock[0][phase].keys() | active[0][phase].keys()):
                if chunks is not None and key in ('mate_ring', 'mate_fraction', 'all_rings'):
                    continue  # asserted separately above; stock counts checked below
                self.assertEqual(active[0][phase].get(key), stock[0][phase].get(key), f'{phase}.{key}')
        self.assertEqual(active[1], stock[1], 'native world HUD write trace changed')
        return stock[0]

    def expect(self, frame, **fields):
        for key, value in fields.items():
            self.assertEqual(frame.get(key), value, key)

    def test_portable_world_surfaces_survive_real_mod_draws(self):
        frames = self.compare(PORTABLE)
        self.assertEqual((frames['visible']['icons'], frames['visible']['names']), (1, 1))
        self.assertEqual((frames['hidden']['icons'], frames['hidden']['names']), (0, 0))

    def test_detects_native_marker_write_even_when_restored(self):
        with self.assertRaisesRegex(AssertionError, 'non-native write'):
            self.compare(PORTABLE, fault=MUTATION)

    def test_detects_duplicate_name_under_an_unrelated_owned_panel(self):
        with self.assertRaisesRegex(AssertionError, r'visible\.names'):
            self.compare(PORTABLE, fault=DUPLICATE)

    def test_native_mission_and_name_project_each_frame_and_return_from_offscreen(self):
        t = self.compare(PROJECTION, game_chunks())
        self.assertEqual(t['present']['state'], 'present_ended')  # The first on-screen update need not change this string.
        self.assertEqual((t['on_screen']['names'], t['on_screen']['icons'], t['on_screen']['arrows']), (1, 1, 0))
        self.assertEqual(t['on_screen']['distance'], '13m')
        self.assertEqual(t['on_screen']['caption'], ' ')  # Stock ignores the published mission caption for this primitive.
        self.assertEqual(t['on_screen']['request'], 'Rejoignez le point de rassemblement')
        self.assertNotEqual(t['throttled']['wx'], t['on_screen']['wx'])
        self.assertNotEqual(t['throttled']['ly'], t['on_screen']['ly'])
        for phase in ('offscreen', 'edge', 'behind'):
            self.assertEqual((t[phase]['state'], t[phase]['names'], t[phase]['arrows'], t[phase]['show_distance']),
                             ('offscreen', 0, 1, False), phase)
        self.assertNotEqual(t['offscreen']['wx'], t['edge']['wx'])
        self.assertEqual((t['back']['state'], t['back']['names'], t['back']['show_distance']), ('onscreen', 1, True))
        self.assertEqual(t['back'], t['no_camera'])
        self.assertNotEqual(t['recovered']['lx'], t['back']['lx'])
        self.assertEqual((t['removed']['labels'], t['removed']['icons'], t['removed']['names']), (0, 0, 0))

    def test_projected_sightlines_in_two_native_workspaces_at_low_and_high_hud_scales(self):
        chunks = game_chunks()
        for (width, height), scale in product(((1024, 768), (1920, 1080), (2560, 1080)), (.85, 1.10)):
            with self.subTest(screen=(width, height), hud_scale=scale):
                t = self.compare(PROJECTION[:3], chunks, client=True, size=(width, height), scale=scale)
                self.expect(t['present'], mission_forwards=1, full_calls=1, safe_calls=0)
                self.expect(t['on_screen'], full_calls=3, safe_calls=2, names=1, icons=1, caption_alpha=0)
                self.expect(t['throttled'], full_calls=4, safe_calls=3, names=1, icons=1)
                # Analytic screen points from the input camera, not coordinates copied from a second HUD.
                for key, expected in (('screen_wx', width/2 + height/2*360/1200),
                                      ('screen_wy', height/2 - height/2*200/1200),
                                      ('screen_lx', width/2 - height/2*360/1200),
                                      ('screen_ly', height/2 - height/2*30/1200)):
                    self.assertAlmostEqual(t['on_screen'][key], expected, places=5, msg=key)

    def test_native_remote_interaction_cancel_confirm_and_effect_are_not_the_card_banner(self):
        chunks = game_chunks()
        for client in (False, True):
            with self.subTest(client=client):
                t = self.compare(INTERACTION, chunks, client=client)
                self.expect(t['ignored'], actions=0, relay=0, all_rings=0)
                self.expect(t['start'], actions=1, relay=1, fraction=0, ring=True, mate_ring=True)
                self.expect(t['action_half'], names=1, actions=1, fraction=.5, mate_fraction=.5, world_rings=1, all_rings=2)
                self.expect(t['driving'], names=0, actions=0, world_rings=0, mate_ring=True, fraction=.625)
                self.expect(t['on_foot'], names=1, actions=1, fraction=.75)
                for phase in ('cancel', 'stopped'):
                    self.expect(t[phase], relay=2, names=1, actions=0, all_rings=0, fraction=.75)
                self.expect(t['awaiting_success'], relay=3, actions=1, all_rings=2, fraction=1, mate_fraction=1)
                self.expect(t['confirmed'], relay=4, actions=0, world_rings=2, all_rings=4, flash_size=48, flash_alpha=1)
                self.expect(t['effect'], actions=0, ring=False, mate_ring=False, world_rings=2, all_rings=4)
                self.assertGreater(t['effect']['flash_size'], t['confirmed']['flash_size'])
                self.assertTrue(0 < t['effect']['flash_alpha'] < 1)
                self.expect(t['finished'], relay=4, names=1, actions=0, world_rings=0, all_rings=0, flash_size=None)

    def test_native_aim_and_vehicle_occupant_visibility(self):
        steps = (('initial', 'w.add_label(); w.create_vehicle(); w.step(.125)'),
                 ('aiming', 'w.position=Vector3(100,1200,0); w.ads=true; w.step(.125)'),
                 ('passenger', 'w.label.movement.vehicle_seat={occupant=s.helper:unit()}; w.vehicle_pos.x=200; w.step(.125)'),
                 ('vehicle_gone', 'w.vehicle:remove_name_hud(); w.label.movement.vehicle_seat=nil; w.ads=false; w.step(.125)'),
                 ('dead', 's.helper:unit()._alive=false; w.step(.125); assert(not alive(w.label.panel))'))
        t = self.compare(steps, game_chunks())
        self.expect(t['initial'], names=1, vehicles=1, labels=2, lalpha=1)
        self.assertTrue(0 < t['aiming']['lalpha'] < 1)
        self.expect(t['passenger'], names=0, vehicles=1, labels=2)
        self.assertNotEqual(t['passenger']['vx'], t['initial']['vx'])
        self.expect(t['vehicle_gone'], names=1, vehicles=0, lalpha=1, labels=1)
        self.expect(t['dead'], names=0, labels=0)

    def test_native_waypoint_buffer_and_same_id_replacement_leave_the_name_label_alone(self):
        steps = (
            ('filtered', 'w.add_label(); w.element._values.only_on_instigator=true; w.mission(s.helper:unit()); w.step(.125)'),
            ('buffered', 'safe_key=PlayerBase.PLAYER_INFO_HUD_PD2:key(); component=hud._component_map[safe_key]; '
                         'hud._component_map[safe_key]=nil; w.mission(s.pm:player_unit())'),
            ('replayed', 'hud._component_map[safe_key]=component; '
                         'hud._component_map[PlayerBase.PLAYER_HUD:key()]={panel=panel_double:new("legacy_hud")}; '
                         'hud:_player_hud_layout(); w.step(.125); old=hud:get_waypoint_data(41); assert(old)'),
            ('changed', 'hud:change_waypoint_icon(41,"pd2_defend"); w.step(.125); assert(old==hud:get_waypoint_data(41))'),
            ('replaced', 'w.mission(s.pm:player_unit()); w.step(.125); assert(hud:get_waypoint_data(41)~=old); '
                         'for _,p in ipairs({old.bitmap,old.arrow,old.distance,old.text}) do assert(not alive(p)) end'),
            ('removed', 'w.element:operation_remove(); w.step(.125)'),
        )
        t = self.compare(steps, game_chunks(), client=True)
        self.expect(t['filtered'], mission_forwards=1, names=1, icons=0, stored=False)
        self.expect(t['buffered'], mission_forwards=2, names=1, icons=0, stored=True)
        self.expect(t['replayed'], mission_forwards=2, names=1, icons=1, atlas_x=0)
        self.expect(t['changed'], names=1, icons=1, atlas_x=160)
        self.expect(t['replaced'], mission_forwards=3, names=1, icons=1, atlas_x=0)
        self.expect(t['removed'], names=1, icons=0, stored=False)

    def test_native_timed_waypoint_respects_nested_pause_while_offscreen(self):
        # A timed HUD input, distinct from ElementWaypoint which publishes no timer.
        steps = (
            ('present', 'hud:add_waypoint(41,{icon="pd2_defend",position=w.element._values.position,'
                        'distance=true,timer=4,present_timer=.5}); w.step(.125)'),
            ('elapsed', 'w.step(.375); w.step(.5)'),
            ('paused', 'hud:set_waypoint_timer_pause(41,true); hud:set_waypoint_timer_pause(41,true); '
                       'w.cam.pos.x=-6000; w.step(.5)'),
            ('still_paused', 'hud:set_waypoint_timer_pause(41,false); w.step(.5)'),
            ('counting', 'hud:set_waypoint_timer_pause(41,false); w.step(.5)'),
            ('returned', 'w.cam.pos.x=0; w.step(.5)'),
            ('zero', 'w.step(2.5)'),
            ('removed', 'local p=hud:get_waypoint_data(41); hud:remove_waypoint(41); w.step(.125); '
                        'assert(not alive(p.timer_gui) and not alive(p.distance))'),
        )
        t = self.compare(steps, game_chunks())
        self.expect(t['present'], state='present', digits='04', show_time=True)
        self.expect(t['elapsed'], time=3, digits='03', show_time=True)
        for phase in ('paused', 'still_paused'):
            self.expect(t[phase], time=3, digits='03', show_time=False, state='offscreen', arrows=1)
        self.expect(t['counting'], time=2.5, show_time=False)
        self.expect(t['returned'], time=2, digits='02', show_time=True, state='onscreen', arrows=0)
        self.expect(t['zero'], digits='00', icons=1)
        self.expect(t['removed'], icons=0, show_time=None)

    def test_native_prop_waypoint_follows_its_locator_not_the_unit_origin(self):
        steps = (('present', 'w.mission(s.pm:player_unit()); w.add_label(); w.create_prop(); w.step(.125)'),
                 ('settled', 'w.step(1)'), ('moving_unit', 'w.locator=Vector3(600,1000,300); w.step(.125)'),
                 ('prop_gone', 'local p=hud:get_waypoint_data("73"); w.ext:destroy(); w.step(.125); '
                               'assert(not alive(p.bitmap) and not alive(p.arrow) and not alive(p.text) and not w.extension_on)'))
        t = self.compare(steps, game_chunks())
        self.expect(t['settled'], names=1, icons=2, prop_z=300, prop_no_sync=True)
        self.expect(t['moving_unit'], names=1, icons=2, prop_z=380, prop_no_sync=True)
        self.assertGreater(t['moving_unit']['px'], t['settled']['px'])
        self.assertLess(t['moving_unit']['py'], t['settled']['py'])
        self.expect(t['prop_gone'], icons=1, names=1, prop_z=None)

    def test_detects_restored_ring_mutation_and_copy_during_native_animation(self):
        chunks = game_chunks()
        for fault, reason in (("local c=w.label.interact._circle; local a=c:alpha(); c:set_alpha(0); c:set_alpha(a)", 'non-native write'),
                              ("if not w.copy then w.copy=kyohud.hud.runtime._root_panel:text({name='other',text='CROCHETAGE',w=140,h=24}) end", r'action_half\.actions')):
            with self.subTest(reason=reason), self.assertRaisesRegex(AssertionError, reason):
                self.compare(INTERACTION[:4], chunks, fault="Hooks:PostHook(HUDManager,'update','InjectedWorldFault',function() "
                             "if w.label and w.label.interact:visible() then " + fault + ' end end)')

    def test_detects_opaque_obstruction_without_copying_any_world_text(self):
        with self.assertRaisesRegex(LuaError, 'unrelated_cover covers projected bitmap41'):
            self.compare(PROJECTION[:2], game_chunks(), fault="""Hooks:PostHook(HUDManager,'update','InjectedOpaqueCover',function()
                local wp=hud:get_waypoint_data(41); if wp then
                    local c=w.cover or kyohud.hud.runtime._root_panel:rect({name='unrelated_cover',color=Color.white,w=4,h=4})
                    c:set_center(wp.bitmap:center()); w.cover=c end end)""")


if __name__ == '__main__':
    unittest.main()
