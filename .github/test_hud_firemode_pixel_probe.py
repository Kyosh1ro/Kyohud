"""Development keybind: sample the real leases and set up (not simulate) the Diesel comparison."""
import json
from pathlib import Path
import unittest

from test_hud_firemode_handoff import mounted


PROBE = Path(__file__).parent / 'firemode_pixel_probe'
ATLAS = 'guis/textures/pd2/hud_fireselector'
SETUP = r'''
    messages = {}; log = function(msg) messages[#messages + 1] = msg end
    local P = getmetatable(tabs[1])
    function P:tree_visible()
        return self:visible() and (self:parent() == nil or self:parent():tree_visible())
    end
    function P:world_shape() return self:x(), self:y(), self:w(), self:h() end
    local bitmap = P.bitmap
    function P:bitmap(cfg)
        local b = bitmap(self, cfg); b._blend = cfg.blend_mode or 'normal'; return b
    end
    function P:blend_mode() return self._blend or 'normal' end
    atlas = 'guis/textures/pd2/hud_fireselector'
    local function asset_id(path) return {key = function() return path end} end
    Idstring = asset_id
    tweak_data.hud_icons = {get_icon_data = function(_, id)
        assert(id == 'firemode_auto'); return atlas, {12,0,8,18}
    end}
    for i = 1, 2 do
        for _, b in ipairs(icons[i]) do
            b._texture = asset_id(atlas); b._blend = 'mul'; b:set_shape(20*i,30,8,18)
        end
        tabs[i]._texture = asset_id('guis/textures/pd2/hud_tabs')
    end
    native_writes = 0
    local function protect(p)
        for _, child in pairs(p:children()) do protect(child) end
        for _, key in ipairs({'clear','remove','set_visible','set_alpha','set_color','set_image',
            'set_shape','set_parent','panel','bitmap','rect'}) do
            p[key] = function() native_writes = native_writes+1; error('native mutation: '..key) end
        end
    end
    protect(mgr._teammate_panels[HUDManager.PLAYER_PANEL]._panel)
    function swatch() return R._root_panel:child('kyohud_firemode_pixel_probe') end
'''


class FiremodePixelProbeTests(unittest.TestCase):
    def capture(self):
        manifest = PROBE / 'mod.txt'
        self.assertTrue(manifest.is_file(), 'missing standalone diagnostic keybind')
        manifest = json.loads(manifest.read_text('utf-8-sig'))
        self.assertNotIn('hooks', manifest)
        self.assertNotIn('persist_scripts', manifest)
        bind, = manifest['keybinds']
        self.assertTrue(bind['run_in_game'])
        self.assertFalse(bind['run_in_menu'])
        script = PROBE / bind['script_path']
        self.assertTrue(script.is_file(), 'keybind script missing')
        lua = mounted()
        lua.execute(SETUP)
        return lua, script.read_text('utf-8-sig')

    def test_keypress_reads_live_sprites_and_compares_one_variable_without_native_writes(self):
        lua, script = self.capture()
        lua.execute(script)
        rows = list(lua.globals().messages.values())
        primary = next(s for s in rows if 'primary/firemode_single ' in s)
        for field in ('texture='+ATLAS, 'blend=mul', 'visible=false', 'tree=false',
                      'alpha=0.63', 'bounds=40,30,8,18', 'lease=held property=visible'):
            self.assertIn(field, primary)
        secondary = next(s for s in rows if 'secondary/firemode_single ' in s)
        self.assertIn('visible=false', secondary)
        self.assertIn('lease=held', secondary)
        self.assertIn('lease=held property=alpha', next(s for s in rows if 'primary/weapon_selection ' in s))
        self.assertTrue(any('badge=SINGLE' in s for s in rows))
        self.assertEqual(len([s for s in rows if 'leaf=' in s]), 6)
        self.assertLessEqual(len(rows), 10)
        lua.execute('''
            local p=swatch(); assert(p and p:parent()==R._root_panel)
            local a,b=p:child('sample_1'),p:child('sample_2')
            assert(a and b and a:visible() and b:visible() and not p:child('sample_3'))
            assert(a:alpha()==1 and b:alpha()==0 and a:blend_mode()=='mul' and b:blend_mode()=='mul')
            assert(a:texture_name()==atlas and b:texture_name()==atlas and a:w()==b:w() and a:h()==b:h())
            for i=1,4 do assert(a._texture_rect[i]==b._texture_rect[i]) end
            for i=1,3 do assert(p:child('tile_'..i):color().r==1) end
        ''')
        lua.execute(script)  # second press removes only this diagnostic's panel
        self.assertIsNone(lua.eval('swatch()'))
        self.assertEqual(lua.eval('native_writes'), 0)

    def test_stale_lease_missing_bitmap_and_name_collision_are_not_claimed_or_modified(self):
        lua, script = self.capture()
        lua.execute('''
            R._h5_groups.local_p_w_selector.generation = -1
            local foreign=R._root_panel:panel({name='kyohud_firemode_pixel_probe'})
            foreign:rect({name='mine'})
            icons[2][1]._alive = false
        ''')
        lua.execute(script)
        rows = list(lua.globals().messages.values())
        self.assertTrue(any('secondary/firemode_auto ' in s and 'lease=held' not in s for s in rows))
        self.assertTrue(any('primary/firemode_single ' in s and 'missing' in s for s in rows))
        self.assertTrue(lua.eval("swatch():child('mine') ~= nil and swatch():child('sample_1') == nil"))
        self.assertEqual(lua.eval('native_writes'), 0)

    def test_no_live_kyohud_is_one_message_not_a_native_fallback_panel(self):
        lua, script = self.capture()
        lua.execute('R._mounted=false')
        lua.execute(script)
        self.assertEqual(lua.eval('#messages'), 1)
        self.assertIsNone(lua.eval('swatch()'))
        self.assertEqual(lua.eval('native_writes'), 0)

    def test_external_alpha_and_dimmed_parent_report_readback_not_the_lease_value(self):
        lua, script = self.capture()
        lua.execute('''
            icons[2][1]._color.a = .4
            tabs[2]:parent()._color = Color(.5,1,1,1)
        ''')
        lua.execute(script)
        row = next(s for s in lua.globals().messages.values() if 'primary/firemode_single ' in s)
        self.assertIn('lease=held', row)
        self.assertIn('alpha=0.4', row)
        self.assertIn('ancestor_product=0.2', row)
        self.assertEqual(lua.eval('native_writes'), 0)
