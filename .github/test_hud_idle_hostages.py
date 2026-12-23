"""R7: replace only the visible stock hostage counter in quiet play."""
import unittest

from test_hud_assault_render import _lua_with_assault_state


class IdleHostages(unittest.TestCase):
    def idle(self, count=4):
        lua, ok = _lua_with_assault_state(assault_mode=False, assault_number=0, hostages=count)
        self.assertTrue(ok)
        lua.execute('''
            rt, a, nv = kyohud.hud.runtime, kyohud.hud.assault, kyohud.hud.native_visibility
            _na.num_hostages:set_text(tostring(managers.groupai:state():hostage_count()))
            assert(_na.hostages_panel:visible() and _na.num_hostages:visible())
            rt:mount(managers.hud)
            a:update(managers.hud, 10, .05)
            assert(not a._state.presenting and not a._root_panel:visible())
            function covered(n)
                assert(not _na.num_hostages:visible(), 'stock counter still visible')
                assert(_na.hostages_panel:visible() and _na.hostages_bg_box:visible())
                assert(_na.icon_assaultbox:visible() and _na.bg_leaf:visible())
                assert(_na.text_panel:alpha() == .37 and _na.third_party:visible())
                local owned = a._idle_hostages
                assert(owned and owned._root_panel:visible() and owned._hostages_icon:visible())
                assert(owned._hostages_prim:visible() and owned._hostages_prim:text() == n)
                assert(owned._hostages_bg:visible() and not owned._converted_prim)
                local count = 0
                for _, e in ipairs(nv._entries) do
                    if e.owner == 'assault' then count = count + 1 end
                end
                assert(count == 7)
            end
        ''')
        return lua

    def test_idle_only_then_disable(self):
        self.idle().execute('''
            covered('4')
            local root = a._idle_hostages._root_panel
            managers.groupai:state()._hostage_count = 12
            _na.num_hostages:set_text('12')
            a:update(managers.hud, 11, .05)
            covered('12')
            assert(root == a._idle_hostages._root_panel)
            kyohud.settings.enable_assault = false
            a:refresh_settings(managers.hud)
            assert(_na.num_hostages:visible() and _na.hostages_icon:visible())
            assert(not alive(root) or not root:visible())
        ''')

    def test_hidden_native_and_alerts_win(self):
        self.idle(0).execute('''
            covered('0')
            local root = a._idle_hostages._root_panel
            _na.hostages_panel:set_visible(false)
            a:update(managers.hud, 10.1, .05)
            assert(not root:visible() and _na.num_hostages:visible())
            _na.hostages_panel:set_visible(true)
            managers.hud._hud_assault_corner._point_of_no_return = true
            a:update(managers.hud, 10.2, .05)
            assert(not root:visible() and _na.hostages_icon:visible())
            managers.hud._hud_assault_corner._point_of_no_return = false
            a:update(managers.hud, 10.3, .05)
            covered('0')
        ''')

    def test_handoff_and_resize_preserve_two_digits(self):
        self.idle(12).execute('''
            covered('12')
            local root = a._idle_hostages._root_panel
            managers.groupai:state()._assault_mode = true
            a:update(managers.hud, 11, .05)
            assert(a._root_panel:visible() and not root:visible(), 'handoff')
            assert(a._hostages_prim:text() == '12' and not _na.num_hostages:visible())
            for _, scale in ipairs({.95, 1.05, 1}) do
                kyohud.settings.hud_scale = scale
                a:refresh_settings(managers.hud)
                assert(a._root_panel:visible() and a:_verify_render(), 'scaled counter')
                local _, _, w = a._hostages_prim:text_rect()
                assert(math.abs(a._hostages_prim:w() - w) < .5)
            end
        ''')

    def test_actual_readback_before_mask(self):
        self.idle().execute('''
            covered('4')
            local row = a._idle_hostages
            local old = row._hostages_prim.set_text
            _na.num_hostages:set_text('7')
            row._hostages_prim.set_text = function() end
            a:update(managers.hud, 10.1, .05)
            assert(_na.num_hostages:visible() and not row._root_panel:visible())
            row._hostages_prim.set_text = old
            a:update(managers.hud, 10.2, .05)
            covered('7')
        ''')

    def test_failed_mark_on_resize_does_not_cover_native(self):
        from test_hud_r12_marks import install
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        install(lua)
        lua.execute(r"""
            RT:mount(managers.hud)
            local a = kyohud.hud.assault
            a:update(managers.hud, 1, .05)
            local plate = a._bg_rect
            assert(a._native_acquired and plate:texture_name()==target)
            local width = plate.texture_width
            function plate:texture_width() error('binding lost') end
            kyohud.settings.hud_scale = .95
            a:refresh_settings(managers.hud)
            assert(not a._native_acquired and _na.num_hostages:visible(), 'incomplete plate')
            plate.texture_width = width
            a:update(managers.hud, 2, .05)
            assert(a._native_acquired and a._bg_rect==plate and a:_verify_render())
        """)

    def test_independent_plate_alpha_handoff(self):
        self.idle(0).execute("""
            covered('0')
            local p = a._status_bg
            local set = p.set_color
            function p:set_color(c)
                local alpha = self:alpha()
                set(self,c)
                self:set_alpha(alpha)
            end
            p:set_alpha(1)
            managers.groupai:state()._assault_mode = true
            a:update(managers.hud, 99, .01)
            assert(a._native_acquired and a._root_panel:visible(), 'status alpha fallback')
            assert(math.abs(p:alpha()-237/255)<.001)
        """)

    def test_first_mount_opens_no_kyo_marker_file(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute("""
            _kyo_opens = 0
            local real_open = io.open
            io.open = function(path, mode)
                if type(path) == 'string' and type(ModPath) == 'string'
                    and path:sub(1, #ModPath) == ModPath
                    and path:sub(#ModPath + 1, #ModPath + 4) == 'KYO_' then
                    _kyo_opens = _kyo_opens + 1
                end
                return real_open(path, mode)
            end
            kyohud.hud.runtime:mount(managers.hud)
            kyohud.hud.assault:update(managers.hud, 1, .01)
            assert(kyohud.hud.assault._native_acquired,
                'non-vacuous positive setup: first mount must certify the assault')
            local handle = io.open(ModPath .. 'lua/hud/assault.lua', 'r')
            _kyo_forward_ok = handle ~= nil
            if handle then handle:close() end
        """)
        g = lua.globals()
        self.assertIsNotNone(g._kyo_opens,
                             'the forwarding meter must be installed before the first mount')
        self.assertIs(g._kyo_forward_ok, True,
                      'the meter must forward legitimate file reads unblocked')
        self.assertEqual(int(g._kyo_opens), 0,
                         'RED: the first assault mount must attempt zero ModPath KYO_ '
                         'marker file opens')

    def test_converted_icon_mismatch_releases_and_reacquires_native(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute("""
            kyohud.hud.runtime:mount(managers.hud)
            local a = kyohud.hud.assault
            a:update(managers.hud, 1, .01)
            assert(a._native_acquired)
            local icon = a._converted_icon
            local getter = icon.texture_name
            function icon:texture_name() return 'wrong' end
            for n=2,22 do a:update(managers.hud,n,.01) end
            assert(not a._native_acquired and _na.num_hostages:visible())
            icon.texture_name = getter
            a:update(managers.hud,23,.01)
            assert(a._native_acquired)
        """)

    def test_callable_asset_handoff(self):
        lua, ok = _lua_with_assault_state(assault_mode=False, assault_number=0, hostages=0, converted_alive=0)
        self.assertTrue(ok)
        from test_hud_r12_marks import install
        install(lua)
        lua.execute("""
            local vector = Vector3
            Vector3 = setmetatable({}, {__call=function(_, ...) return vector(...) end})
            _init_fp._w, _init_fp._h = 1280, 720
            local a = kyohud.hud.assault
            kyohud.hud.runtime:mount(managers.hud)
            a:update(managers.hud, 20, .01)
            assert(a._native_targets.idle)
            local plate = a._idle_hostages._layout_cache.counter_hostages
            assert(plate.x0t > plate.x0b and plate.bx == 0, 'idle left cut')
            assert(a._idle_hostages._hostages_bg:texture_name()==target and _polygon_calls==0)
            managers.groupai:state()._assault_mode = true
            a:update(managers.hud, 99, .01)
            assert(a._native_acquired and a._root_panel:visible())
            for _,p in ipairs({a._bg_rect,a._status_bg,a._hostages_bg,a._converted_bg}) do
                assert(p:texture_name()==target and p._mark_attempt and p:visible())
            end
            assert(_polygon_calls==0)
        """)

    def test_ownership_conflict_does_not_rehide(self):
        self.idle().execute('''
            covered('4')
            _na.hostages_icon:set_visible(true)
            a:update(managers.hud, 10.1, .05)
            a:update(managers.hud, 11, .05)
            assert(_na.num_hostages:visible() and _na.hostages_icon:visible())
            assert(not a._idle_hostages._root_panel:visible())
        ''')
