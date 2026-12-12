"""Desktop firemode handoff: effective alpha/visibility, not Diesel pixel output."""
import unittest

from test_hud_weapons_integration import _ACTIVATE_BOILER, _lua_with_weapons_runtime


NATIVE = r'''
    HUDTeammate = {}
    local entry = managers.hud._teammate_panels[HUDManager.PLAYER_PANEL]
    setmetatable(entry, {__index=HUDTeammate}); entry._main_player = true
    entry._panel = panel_double:panel({name="teammate"})
    entry._player_panel = entry._panel:panel({name="player"})
    local wp = entry._player_panel:panel({name="weapons_panel"})
    icons, tabs, clips = {}, {}, {}
    local atlas = 'guis/textures/pd2/hud_fireselector'
    local function create_modes(sel, i, single)
        icons[i] = {}
        for j, name in ipairs({'firemode_single', 'firemode_auto'}) do
            local old = sel:child(name)
            if alive(old) then sel:remove(old) end
            local b = sel:bitmap({name=name, texture=atlas, blend_mode='mul'})
            b:set_visible((j == 1) == single)
            b:set_alpha(j == 1 and .63 or .81)
            icons[i][j] = b
        end
    end
    for i, kind in ipairs({"secondary", "primary"}) do
        local slot = wp:panel({name=kind.."_weapon_panel"})
        local sel = slot:panel({name="weapon_selection"})
        tabs[i] = sel:bitmap({name="weapon_selection"})
        tabs[i]:set_alpha(.72)
        create_modes(sel, i, i == 2)
        clips[i] = slot:text({name="ammo_clip"})
        slot:text({name="ammo_total"})
    end
    function entry:set_ammo_amount_by_type(kind, max_clip, clip, total, max)
        local p = wp:child(kind.."_weapon_panel")
        p:set_visible(true)
        p:child("ammo_clip"):set_text(string.format('%03d',clip))
        p:child("ammo_clip"):set_color(Color(1,1,1))
        p:child("ammo_total"):set_text(string.format('%03d',total))
        p:child("ammo_total"):set_color(Color(1,1,1))
    end
    function HUDManager:set_teammate_ammo_amount(id, i, ...)
        i = (tonumber(i) - 1) % 2 + 1
        self._teammate_panels[id]:set_ammo_amount_by_type(i == 1 and "secondary" or "primary", ...)
    end
    -- Same selection/mapping/ALT and visibility writes as the desktop HUDTeammate setter.
    function HUDTeammate:set_weapon_firemode(i, mode, alt)
        local map = i == 1 and self._firemode_secondary_mapping or self._firemode_primary_mapping
        mode = map and map[mode] or mode
        if alt then mode = mode == "single" and "auto" or "single" end
        icons[i][1]:set_visible(mode == "single")
        icons[i][2]:set_visible(mode ~= "single")
    end
    function HUDManager:set_teammate_weapon_firemode(i, ...)
        self._teammate_panels[i]:set_weapon_firemode(...)
    end
    function HUDTeammate:recreate_weapon_firemode()
        for i = 1, 2 do create_modes(tabs[i]:parent(), i, i == 1) end
    end
    function HUDManager:recreate_weapon_firemode(i) self._teammate_panels[i]:recreate_weapon_firemode() end
    local record_post = Hooks.PostHook
    function Hooks:PostHook(cls, method, id, f)
        record_post(self,cls,method,id,f)
        local orig=cls[method]; cls[method]=function(...) orig(...); f(...) end
    end
    local record_pre = Hooks.PreHook
    function Hooks:PreHook(cls, method, id, f)
        record_pre(self,cls,method,id,f)
        local orig=cls[method]; cls[method]=function(...) f(...); return orig(...) end
    end
'''


def mounted(extra_native=''):
    lua, _, _ = _lua_with_weapons_runtime(NATIVE + extra_native)
    lua.execute(_ACTIVATE_BOILER)
    lua.execute('''
        mgr, R, W = managers.hud, kyohud.hud.runtime, kyohud.hud.weapons
        kyohud.settings.enable_weapons = true
        R:refresh_settings(mgr); R:update(mgr, 1, .05)
        assert(W:verify() and W._root:visible() and W._cards[2]._mode_text:visible())
        assert(W._cards[2]._mode_text:text() == 'SINGLE' and clips[2]:alpha() == 0)
        function exposed(p)
            assert(alive(p))
            while p do
                if not p:visible() or p:alpha() <= 0 then return false end
                p = p:parent()
            end
            return true
        end
        function selector(i)
            return exposed(icons[i][1]), exposed(icons[i][2]), exposed(tabs[i])
        end
        function visible_pair(i) return icons[i][1]:visible(), icons[i][2]:visible() end
        function badge() return W._cards[2]._mode_text:text() end
        function disable() kyohud.settings.enable_weapons=false; R:refresh_settings(mgr) end
        assert(exposed(W._cards[2]._mode_text))
        for i = 1, 2 do
            assert(not exposed(icons[i][1]) and not exposed(icons[i][2]) and tabs[i]:alpha() == 0)
        end
    ''')
    return lua


class LocalFiremodeHandoffTests(unittest.TestCase):
    def test_idle_native_bitmaps_are_culled_not_just_transparent(self):
        lua = mounted()
        for tick in ('', 'R:update(mgr,1.01,.01)', 'R:update(mgr,1.07,.06)'):
            lua.execute(tick)
            self.assertTrue(lua.eval('exposed(W._cards[2]._mode_text)'))
            for i in (1, 2):
                self.assertEqual(lua.eval('visible_pair')(i), (False, False),
                                 'a native mul bitmap is still enabled for drawing')
        lua.execute('disable()')
        self.assertEqual(lua.eval('visible_pair')(1), (False, True))
        self.assertEqual(lua.eval('visible_pair')(2), (True, False))

    def test_recreated_bitmaps_are_culled_at_return_and_restore_new_choice(self):
        lua = mounted()
        lua.execute('''
            old = icons[1][1]; mgr:recreate_weapon_firemode(HUDManager.PLAYER_PANEL)
            assert(not alive(old) and icons[1][1] ~= old and alive(icons[1][1]))
        ''')
        for i in (1, 2):
            self.assertEqual(lua.eval('visible_pair')(i), (False, False))
        lua.execute('disable()')
        self.assertEqual(lua.eval('visible_pair')(1), (True, False))
        self.assertEqual(lua.eval('visible_pair')(2), (False, True))

    def test_optional_burst_writer_can_restore_both_icons_visible(self):
        lua = mounted('''
            function HUDTeammate:set_weapon_firemode_burst(slot)
                local pair = icons[slot]
                before_burst = {pair[1]:visible(), pair[2]:visible()}
                pair[1]:set_visible(true); pair[2]:set_visible(true)
            end
        ''')
        lua.execute('''
            base2:_native_set_fire_mode('burst')
            mgr._teammate_panels[HUDManager.PLAYER_PANEL]:set_weapon_firemode_burst(2)
        ''')
        self.assertEqual(lua.eval('unpack(before_burst)'), (True, False))
        self.assertEqual(lua.eval('badge()'), 'BURST')
        self.assertEqual(lua.eval('visible_pair')(2), (False, False))
        lua.execute('disable()')
        self.assertEqual(lua.eval('visible_pair')(2), (True, True))
        self.assertEqual(lua.eval('visible_pair')(1), (False, True))

    def test_ammo_recolor_does_not_expose_selectors_even_on_throttled_frame(self):
        lua = mounted()
        lua.execute('''
            base2:_native_set_ammo(30,24,119,150)
            mgr:set_teammate_ammo_amount(HUDManager.PLAYER_PANEL, 2, base2:ammo_info())
            assert(clips[2]:text() == '024' and clips[2]:alpha() == 1, 'native write must run')
            R:update(mgr, 1.01, .01)
            assert(not W._update_ran_now and exposed(W._cards[2]._mode_text) and badge() == 'SINGLE')
        ''')
        for i in (1, 2):
            self.assertEqual(lua.eval('selector')(i), (False, False, False), 'native selector exposed')
        lua.execute('R:update(mgr, 1.06, .05); disable()')
        self.assertEqual(lua.eval('selector')(1), (False, True, True))
        self.assertEqual(lua.eval('selector')(2), (True, False, True))

    def test_badge_failure_during_mode_publication_returns_all_weapon_leaves(self):
        lua = mounted()
        lua.execute('''
            local label = W._cards[2]._mode_text
            native_visible = label.set_visible
            label:set_visible(false); label.set_visible = function() end
            base2:_native_set_fire_mode('auto')
            mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'auto',false)
            assert(not exposed(W._root))
        ''')
        self.assertEqual(lua.eval('selector')(2), (False, True, True))
        self.assertTrue(lua.eval('exposed(clips[1]) and exposed(clips[2])'))
        lua.execute('W._cards[2]._mode_text.set_visible=native_visible; R:update(mgr,1.06,.06)')
        self.assertEqual(lua.eval('badge()'), 'AUTO')
        self.assertEqual(lua.eval('selector')(2), (False, False, False))

    def test_mode_event_after_root_loss_restores_ammo_and_tabs_immediately(self):
        lua = mounted()
        lua.execute('''
            W._root:set_visible(false)
            base2:_native_set_fire_mode('auto')
            mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'auto',false)
            assert(not exposed(W._root))
        ''')
        self.assertEqual(lua.eval('selector')(2), (False, True, True))
        self.assertTrue(lua.eval('exposed(clips[1]) and exposed(clips[2])'))

    def test_without_a_drawn_selected_badge_both_native_modes_stay_available(self):
        for fault, damage, repair in (
            ('hidden label', 'W._cards[2]._mode_text:set_visible(false)', ''),
            ('invisible card', 'W._cards[2]._root:set_alpha(0)', 'W._cards[2]._root:set_alpha(1)'),
            ('erased text', "W._cards[2]._mode_text:set_text('')", ''),
            ('unknown selection', '''
                original_selection = inventory.equipped_selection
                inventory.equipped_selection = function() return nil end
                mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'single',false)
                assert(W._current_snapshot.selected == nil)
            ''', '''
                inventory.equipped_selection = original_selection
                mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'single',false)
            '''),
        ):
            with self.subTest(fault=fault):
                lua = mounted()
                lua.execute(damage + '\nR:update(mgr,1.01,.01); assert(not W._update_ran_now)')
                self.assertEqual(lua.eval('visible_pair')(1), (False, True))
                self.assertEqual(lua.eval('visible_pair')(2), (True, False))
                lua.execute(repair + '\nR:update(mgr,1.07,.06)')
                self.assertTrue(lua.eval("exposed(W._cards[2]._mode_text) and badge() == 'SINGLE'"))
                for i in (1, 2):
                    self.assertEqual(lua.eval('visible_pair')(i), (False, False))

    def test_foreign_texture_is_not_owned_and_known_dlc_keys_requalify(self):
        lua = mounted()
        lua.execute('''
            -- Idstring wrappers can differ, keys are stable. Same-name foreign
            -- bitmaps must not inherit the previous stock texture's coverage.
            function Idstring(path) return {key=function() return 'key:'..path end} end
            icons[2][1]:set_image(Idstring('third_party/selector')); R:update(mgr,1.06,.06)
        ''')
        self.assertEqual(lua.eval('visible_pair')(2), (True, False))
        self.assertEqual(lua.eval('visible_pair')(1), (False, False))
        self.assertTrue(lua.eval('kyohud.hud.native_visibility._whitelist[icons[2][1]] == nil'))
        lua.execute('''
            icons[2][1]:set_image(Idstring('guis/dlcs/pxp4/textures/pd2/hud_fireselector_supernova'))
            icons[2][2]:set_image(Idstring('guis/dlcs/pxp2/textures/pd2/hud_fireselector_volley'))
            R:update(mgr,1.12,.06)
        ''')
        self.assertEqual(lua.eval('visible_pair')(2), (False, False))

    def test_stable_frames_have_no_native_selector_writes_and_probe_counts_phases(self):
        from test_hud_residual_probe import SENTINEL_INSTALL, SENTINEL_RESTORE

        lua = mounted()
        lua.execute("ModPath='test-only/'")
        lua.execute(SENTINEL_INSTALL + 'R:_residual_load()\n' + SENTINEL_RESTORE)
        lua.execute('''
            local probe = R._residual_probe
            assert(probe and not probe.active); probe.active=true; probe.capture_start=1
            writes=0
            for _, pair in ipairs(icons) do for _, b in ipairs(pair) do
                for _, prop in ipairs({'set_visible','set_alpha'}) do
                    local setter=b[prop]; b[prop]=function(...) writes=writes+1; return setter(...) end
                end
            end end
            R:update(mgr,1.01,.01); assert(not W._update_ran_now)
            R:update(mgr,1.07,.06); assert(W._update_ran_now)
        ''')
        self.assertEqual(lua.eval('writes'), 0)
        lua.execute("mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'single',false)")
        for phase, count in (('weapon_leaves_present', 1), ('weapon_leaves_throttled', 1), ('weapon_mode_hook', 2)):
            self.assertEqual(lua.eval('function(k) local p=R._residual_probe.phases[k];return p and p.count end')(phase), count, phase)

    def test_native_flip_and_alt_restore_last_native_choice_not_initial_choice(self):
        lua = mounted()
        lua.execute('''
            base2:_native_set_fire_mode('auto')
            mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'auto',false)
        ''')
        self.assertEqual(lua.eval('selector')(2), (False, False, False))
        self.assertEqual(lua.eval('visible_pair')(2), (False, False))
        lua.execute('R:update(mgr,1.06,.06)')
        self.assertEqual(lua.eval('badge()'), 'AUTO')
        lua.execute('disable()')
        self.assertEqual(lua.eval('selector')(2), (False, True, True))
        lua.execute('''
            kyohud.settings.enable_weapons=true; R:refresh_settings(mgr); R:update(mgr,1.1,.1)
            base2:_native_set_alt_fire(true)
            mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,2,'auto',true)
        ''')
        self.assertEqual(lua.eval('selector')(2), (False, False, False))
        self.assertEqual(lua.eval('visible_pair')(2), (False, False))
        lua.execute('R:update(mgr,1.16,.06)')
        self.assertEqual(lua.eval('badge()'), 'AUTO ALT')
        lua.execute('disable()')
        self.assertEqual(lua.eval('selector')(2), (True, False, True))

    def test_turret_publication_returns_both_selectors_immediately(self):
        lua = mounted()
        for i in (1, 2):
            self.assertEqual(lua.eval('selector')(i), (False, False, False))
        lua.execute('''
            managers.player.current_state=function() return 'player_turret' end
            mgr:set_teammate_ammo_amount(HUDManager.PLAYER_PANEL,1,0,0,0,0)
            assert(not W._root:visible())
        ''')
        self.assertEqual(lua.eval('selector')(1), (False, True, True))
        self.assertEqual(lua.eval('selector')(2), (True, False, True))

    def test_badge_render_loss_restores_both_slots_until_recovery(self):
        lua = mounted()
        lua.execute('''
            local text = W._cards[2]._mode_text
            native_set_visible = text.set_visible
            text:set_visible(false); text.set_visible = function() end
            R:update(mgr, 1.06, .06)
            assert(not W:verify() and not exposed(W._root))
        ''')
        self.assertEqual(lua.eval('selector')(1), (False, True, True))
        self.assertEqual(lua.eval('selector')(2), (True, False, True))
        lua.execute('''
            W._cards[2]._mode_text.set_visible = native_set_visible
            R:update(mgr, 1.12, .06)
            assert(W:verify() and exposed(W._cards[2]._mode_text) and badge() == 'SINGLE')
        ''')
        for i in (1, 2):
            self.assertEqual(lua.eval('selector')(i), (False, False, False))
