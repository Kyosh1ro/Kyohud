"""R7 Mission top-left redesign: plates, bags icon/square, fitting and probes.

The production mission.lua chunk is loaded unmodified through
test_hud_mission._lua. This fixture only adds the native-shaped panel methods
the R7 layout requires (rect/bitmap/polygon and texture getters) and records
engine calls so stable feeds can prove that they do not rebuild meshes or
recreate primitives.
"""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_hud_mission import _lua
from test_hud_mission_phase_probe import INSTALL_DISPATCH, MOUNT_CERTIFY
from test_hud_residual_probe import (
    INSTALL_CLOCK_AND_LOG_COUNTERS,
    _rearm_with_sentinel,
)

R7_FIXTURE = r'''
_G._r7 = _G._r7 or {
    polygon_calls = 0,
    polygon_created = 0,
    rect_calls = 0,
    bitmap_calls = 0,
    clear_calls = 0,
    add_calls = 0,
    set_image_calls = 0,
    set_texture_rect_calls = 0,
    db_calls = 0,
}
_G._r7_reset = function()
    for k in pairs(_G._r7) do
        if k ~= "db_has" and k ~= "use_idstring" and k ~= "no_polygon_method"
            and k ~= "polygon_throw" and k ~= "polygon_nil"
            and k ~= "polygon_no_api" and k ~= "add_fail"
            and k ~= "clear_fail" and k ~= "bitmap_throw"
            and k ~= "bitmap_nil" and k ~= "texture_name_throw"
            and k ~= "texture_rect_throw" and k ~= "polygon_fail_after" then
            _G._r7[k] = 0
        end
    end
end

local function r7_copy_triangles(src)
    local out = {}
    if type(src) ~= "table" then return out end
    for i = 1, #src do
        local v = src[i]
        if type(v) == "table" then
            out[i] = { x = v.x or v[1] or 0, y = v.y or v[2] or 0, z = v.z or v[3] or 0 }
        else
            out[i] = v
        end
    end
    return out
end

Idstring = function(value)
    return {
        __id = value,
        key = function(self) return "ID:" .. tostring(self.__id) end,
    }
end

Vector3 = function(x, y, z)
    return { x = x or 0, y = y or 0, z = z or 0 }
end

local r7_base_make = _make_panel
function _make_panel(name)
    local p = r7_base_make(name)
    p._kind = p._kind or "panel"

    local r7_base_rect = p.rect
    function p:rect(opts)
        _G._r7.rect_calls = _G._r7.rect_calls + 1
        local r = r7_base_rect(self, opts)
        r._kind = "rect"
        if opts and opts.layer ~= nil then r._layer = opts.layer end
        return r
    end

    local r7_base_text = p.text
    function p:text(opts)
        local t = r7_base_text(self, opts)
        if opts and type(opts) == "table" then
            t._layer = opts.layer or 0
            if opts.align ~= nil then t._align = opts.align end
            if opts.vertical ~= nil then t._vertical = opts.vertical end
        end
        return t
    end

    function p:bitmap(opts)
        _G._r7.bitmap_calls = _G._r7.bitmap_calls + 1
        if _G._r7.bitmap_throw then error("bitmap failed") end
        if _G._r7.bitmap_nil then return nil end
        opts = opts or {}
        local b = r7_base_make(opts.name)
        b._kind = "bitmap"
        b._parent = self
        b._x, b._y = opts.x or 0, opts.y or 0
        b._w, b._h = opts.w or self:w(), opts.h or self:h()
        b._color = opts.color or Color(1, 1, 1)
        b._alpha = opts.alpha or 1
        b._visible = opts.visible ~= false
        b._layer = opts.layer or 0
        b._texture = opts.texture
        if type(opts.texture_rect) == "table" then
            local tr = opts.texture_rect
            b._texture_rect = { tr[1], tr[2], tr[3], tr[4] }
        else
            b._texture_rect = { 0, 0, 1, 1 }
        end
        function b:x() return self._x end
        function b:y() return self._y end
        function b:w() return self._w end
        function b:h() return self._h end
        function b:set_shape(x, y, w, h) self._x, self._y, self._w, self._h = x, y, w, h end
        function b:color() return self._color end
        function b:set_color(c) self._color = c end
        function b:alpha() return self._alpha end
        function b:set_alpha(a) self._alpha = a end
        function b:visible() return self._visible end
        function b:set_visible(v) self._visible = v end
        function b:texture_name()
            if _G._r7.texture_name_throw then error("texture read failed") end
            if _G._r7.texture_name_string or not _G._r7.use_idstring then
                return self._texture
            end
            return Idstring(self._texture)
        end
        function b:texture_rect()
            if _G._r7.texture_rect_throw then error("rect read failed") end
            local r = self._texture_rect
            return r[1], r[2], r[3], r[4]
        end
        function b:set_image(texture, x, y, w, h)
            _G._r7.set_image_calls = _G._r7.set_image_calls + 1
            self._texture = texture
            if x ~= nil then self._texture_rect = { x, y, w, h } end
        end
        function b:set_texture_rect(x, y, w, h)
            _G._r7.set_texture_rect_calls = _G._r7.set_texture_rect_calls + 1
            self._texture_rect = { x, y, w, h }
        end
        self._children[b._name] = b
        return b
    end

    function p:polygon(opts)
        _G._r7.polygon_calls = _G._r7.polygon_calls + 1
        if _G._r7.polygon_throw then error("polygon failed") end
        if _G._r7.polygon_nil then return nil end
        if _G._r7.polygon_fail_after and _G._r7.polygon_calls > _G._r7.polygon_fail_after then
            return nil
        end
        opts = opts or {}
        local g = r7_base_make(opts.name)
        g._kind = "polygon"
        g._parent = self
        g._x, g._y = opts.x or 0, opts.y or 0
        g._w, g._h = opts.w or self:w(), opts.h or self:h()
        g._color = opts.color or Color(1, 1, 1)
        g._alpha = opts.alpha or 1
        g._visible = opts.visible ~= false
        g._layer = opts.layer or 0
        g._polygon_opts = opts
        g._triangles = r7_copy_triangles(opts.triangles)
        function g:x() return self._x end
        function g:y() return self._y end
        function g:w() return self._w end
        function g:h() return self._h end
        function g:set_shape(x, y, w, h) self._x, self._y, self._w, self._h = x, y, w, h end
        function g:color() return self._color end
        function g:set_color(c) self._color = c end
        function g:alpha() return self._alpha end
        function g:set_alpha(a) self._alpha = a end
        function g:visible() return self._visible end
        function g:set_visible(v) self._visible = v end
        if not _G._r7.polygon_no_api then
            function g:clear()
                _G._r7.clear_calls = _G._r7.clear_calls + 1
                if _G._r7.clear_fail then return false end
                self._triangles = {}
            end
            function g:add_triangles(mesh)
                _G._r7.add_calls = _G._r7.add_calls + 1
                if _G._r7.add_fail then return false end
                local copy = r7_copy_triangles(mesh)
                for i = 1, #copy do self._triangles[#self._triangles + 1] = copy[i] end
            end
        end
        _G._r7.polygon_created = _G._r7.polygon_created + 1
        self._children[g._name] = g
        return g
    end
    if _G._r7.no_polygon_method then p.polygon = nil end
    return p
end
'''

ICON_SETUP = r'''
_G._r7.use_idstring = true
tweak_data.hud_icons = {
    pd2_loot = { texture = "guis/textures/pd2/hud_tabs", texture_rect = { 2, 34, 20, 17 } },
    get_icon_data = function(self, id)
        local data = self[id]
        if data then return data.texture, data.texture_rect end
        return id, { 0, 0, 48, 48 }
    end,
}
_G._r7.db_has = true
DB = {
    has = function(self, kind, path)
        _G._r7.db_calls = _G._r7.db_calls + 1
        return _G._r7.db_has ~= false
    end,
}
'''


def _r7_lua(icon=False, icon_string_name=False, long_text=False, bags_count=None,
            polygon=False):
    lua, ok = _lua()
    if not ok:
        return lua, False
    lua.execute(R7_FIXTURE)
    if not polygon:
        lua.execute("Vector3 = nil")
    if icon:
        lua.execute(ICON_SETUP)
    if icon_string_name:
        lua.globals()._r7.texture_name_string = True
    if long_text:
        lua.execute(r'''
            local long_title = "Le manoir de Scarface : infiltration de la résidence présidentielle"
            managers.job = { current_level_id = function() return "long_heist" end }
            tweak_data.levels = { long_heist = { name_id = "long_title" } }
            managers.localization = {
                text = function(self, key)
                    if key == "long_title" then return long_title end
                    if key == "ky_hud_mission_bags" then return "SACS TRÈS LONGS" end
                    return key
                end,
            }
        ''')
    if bags_count is not None:
        lua.execute(f'''
            managers.loot = {{
                get_secured_bags_amount = function() return {int(bags_count)} end,
            }}
        ''')
    lua.execute("kyohud.settings.enable_objectives = true")
    lua.execute(INSTALL_DISPATCH)
    lua.execute(MOUNT_CERTIFY)
    return lua, True


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(rgb):
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _composite(fg, alpha, bg):
    return tuple(fg[i] * alpha + bg[i] * (1.0 - alpha) for i in range(3))


def _contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _rgb(lua, expr):
    vals = lua.eval(f"(function() local c = {expr}; return c.r, c.g, c.b, c.a or 1 end)()")
    if not isinstance(vals, (tuple, list)):
        vals = (vals,)
    return tuple(float(v) for v in vals)


class MissionR7PresentationTests(unittest.TestCase):
    def test_geometry_palette_and_contrast_at_reference_scale(self):
        lua, ok = _r7_lua()
        self.assertTrue(ok)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local root = M._root_panel
            local g = M._layout_cache
            _g = {
                root_x = root:x(), root_y = root:y(),
                root_w = root:w(), root_h = root:h(),
                e = g.e,
                timer_bg = g.timer_bg, title_bg = g.title_bg, bags_bg = g.bags_bg,
                timer = g.timer, title = g.title, bags_label = g.bags_label,
                bags_icon = g.bags_icon, bags_square = g.bags_square,
                bags_square_fill = g.bags_square_fill, bags = g.bags,
                verified = M:_verify_render(),
                oblique = M._bg_oblique,
                icon_prim = M._bags_icon_prim,
                label_text = M._bags_label_prim:text(),
                label_visible = M._bags_label_prim:visible(),
                title_layer = M._title_prim._layer,
                timer_layer = M._timer_prim._layer,
                bags_layer = M._bags_prim._layer,
                label_layer = M._bags_label_prim._layer,
                bg_kind_timer = M._backgrounds.timer._kind,
                bg_kind_title = M._backgrounds.title._kind,
                bg_kind_bags = M._backgrounds.bags._kind,
                bg_layer_timer = M._backgrounds.timer._layer or 0,
                bg_layer_title = M._backgrounds.title._layer or 0,
                bg_layer_bags = M._backgrounds.bags._layer or 0,
                bg_alpha = M._backgrounds.timer:alpha(),
                square_alpha = M._bags_square_prim:alpha(),
                square_color = M._bags_square_prim:color(),
                fill_alpha = M._bags_square_fill_prim:alpha(),
                fill_color = M._bags_square_fill_prim:color(),
                square_x = M._bags_square_prim:x(), square_y = M._bags_square_prim:y(),
                fill_x = M._bags_square_fill_prim:x(), fill_y = M._bags_square_fill_prim:y(),
            }
        ''')
        g = lua.globals()._g
        self.assertIs(g.verified, True)
        self.assertAlmostEqual(float(g.root_x), 40.0)
        self.assertAlmostEqual(float(g.root_y), 36.0)
        self.assertAlmostEqual(float(g.root_h), 43.0)
        self.assertAlmostEqual(float(g.timer_bg["w"]), 96.0)
        self.assertAlmostEqual(float(g.title_bg["x"]), float(g.timer_bg["w"]) + 5.0)
        self.assertAlmostEqual(float(g.title_bg["w"]) + float(g.title_bg["x"]) + 5.0 + 78.0,
                               float(g.root_w))
        self.assertAlmostEqual(float(g.bags_bg["x"]), float(g.root_w) - 78.0)
        self.assertAlmostEqual(float(g.bags_bg["w"]), 78.0)
        self.assertAlmostEqual(float(g.timer["x"]), 5.0)
        self.assertAlmostEqual(float(g.timer["w"]), float(g.timer_bg["w"]) - 10.0)
        self.assertAlmostEqual(float(g.title["x"]), float(g.title_bg["x"]) + 11.0)
        self.assertAlmostEqual(float(g.title["w"]), float(g.title_bg["w"]) - 22.0)
        self.assertAlmostEqual(float(g.bags_label["x"]), float(g.bags_bg["x"]) + 6.0)
        self.assertAlmostEqual(float(g.bags_label["w"]), 36.0)
        self.assertAlmostEqual(float(g.bags_icon["x"]), float(g.bags_bg["x"]) + 12.0)
        self.assertAlmostEqual(float(g.bags_icon["w"]), 28.0)
        self.assertAlmostEqual(float(g.bags_icon["h"]), 24.0)
        self.assertAlmostEqual(float(g.bags_icon["y"]), (43.0 - 24.0) / 2.0)
        self.assertAlmostEqual(float(g.bags_square["x"]), float(g.root_w) - 6.0 - 28.0)
        self.assertAlmostEqual(float(g.bags_square["w"]), 28.0)
        self.assertAlmostEqual(float(g.bags_square["y"]), (43.0 - 28.0) / 2.0)
        self.assertAlmostEqual(float(g.bags_square_fill["x"]),
                               float(g.bags_square["x"]) + 1.0)
        self.assertAlmostEqual(float(g.bags_square_fill["y"]),
                               float(g.bags_square["y"]) + 1.0)
        self.assertAlmostEqual(float(g.bags_square_fill["w"]), 26.0)
        self.assertAlmostEqual(float(g.bags_square_fill["h"]), 26.0)
        self.assertAlmostEqual(float(g.bags["w"]), 28.0)
        self.assertIs(g.oblique, False)
        self.assertEqual(g.bg_kind_timer, "rect")
        self.assertEqual(g.bg_kind_title, "rect")
        self.assertEqual(g.bg_kind_bags, "rect")
        self.assertEqual(int(g.title_layer), 1)
        self.assertEqual(int(g.timer_layer), 1)
        self.assertEqual(int(g.bags_layer), 1)
        self.assertEqual(int(g.label_layer), 1)
        for key in ("bg_layer_timer", "bg_layer_title", "bg_layer_bags"):
            self.assertEqual(int(getattr(g, key)), -1)
        self.assertEqual(g.label_text, "BAGS")
        self.assertIs(g.label_visible, True)
        self.assertIsNone(g.icon_prim)
        self.assertAlmostEqual(float(g.bg_alpha), 237.0 / 255.0, places=4)
        self.assertAlmostEqual(float(g.square_alpha), 112.0 / 255.0, places=4)
        self.assertAlmostEqual(float(g.fill_alpha), 28.0 / 255.0, places=4)
        self.assertAlmostEqual(float(g.square_x), float(g.bags_square["x"]))
        self.assertAlmostEqual(float(g.square_y), float(g.bags_square["y"]))
        self.assertAlmostEqual(float(g.fill_x), float(g.bags_square_fill["x"]))
        self.assertAlmostEqual(float(g.fill_y), float(g.bags_square_fill["y"]))

        title_c = _rgb(lua, "kyohud.hud.mission._title_prim:color()")
        timer_c = _rgb(lua, "kyohud.hud.mission._timer_prim:color()")
        bags_c = _rgb(lua, "kyohud.hud.mission._bags_prim:color()")
        label_c = _rgb(lua, "kyohud.hud.mission._bags_label_prim:color()")
        bg_c = _rgb(lua, "kyohud.hud.mission._backgrounds.timer:color()")
        square_c = _rgb(lua, "kyohud.hud.mission._bags_square_prim:color()")
        fill_c = _rgb(lua, "kyohud.hud.mission._bags_square_fill_prim:color()")
        self.assertAlmostEqual(title_c[0], 250 / 255, places=4)
        self.assertAlmostEqual(timer_c[0], 255 / 255, places=4)
        self.assertAlmostEqual(timer_c[1], 218 / 255, places=4)
        self.assertAlmostEqual(timer_c[2], 96 / 255, places=4)
        self.assertAlmostEqual(bags_c[1], 218 / 255, places=4)
        self.assertAlmostEqual(label_c[0], 218 / 255, places=4)
        self.assertAlmostEqual(label_c[1], 224 / 255, places=4)
        self.assertAlmostEqual(label_c[2], 229 / 255, places=4)
        self.assertAlmostEqual(bg_c[0], 16 / 255, places=4)
        self.assertAlmostEqual(bg_c[1], 17 / 255, places=4)
        self.assertAlmostEqual(bg_c[2], 20 / 255, places=4)
        self.assertAlmostEqual(square_c[0], 255 / 255, places=4)
        self.assertAlmostEqual(square_c[1], 220 / 255, places=4)
        self.assertAlmostEqual(square_c[2], 96 / 255, places=4)
        self.assertAlmostEqual(fill_c[1], 220 / 255, places=4)

        bg_rgb = tuple(bg_c[i] * 255.0 for i in range(3))
        bg_alpha = float(g.bg_alpha)
        for scene, label in (((255, 255, 255), "light scene"), ((10, 12, 14), "dark scene")):
            effective = _composite(bg_rgb, bg_alpha, scene)
            for ink, name in (((title_c[0]*255, title_c[1]*255, title_c[2]*255), "title"),
                              ((timer_c[0]*255, timer_c[1]*255, timer_c[2]*255), "timer"),
                              ((label_c[0]*255, label_c[1]*255, label_c[2]*255), "bag label"),
                              ((bags_c[0]*255, bags_c[1]*255, bags_c[2]*255), "bag count")):
                ratio = _contrast(ink, effective)
                self.assertGreaterEqual(
                    ratio, 4.5,
                    f"{name} contrast {ratio:.2f} below 4.5 on {label}")
            fill_effective = _composite(
                (fill_c[0]*255, fill_c[1]*255, fill_c[2]*255),
                float(g.fill_alpha), effective)
            count_ratio = _contrast((bags_c[0]*255, bags_c[1]*255, bags_c[2]*255), fill_effective)
            self.assertGreaterEqual(count_ratio, 4.5,
                                    "bag count must stay legible inside the square fill")

    def test_layout_fits_16_9_ultrawide_and_scales(self):
        for width, height in ((1280, 720), (1920, 1080), (2560, 1080)):
            for scale in (0.95, 1.0, 1.05):
                with self.subTest(width=width, height=height, scale=scale):
                    lua, ok = _r7_lua()
                    self.assertTrue(ok)
                    lua.execute(f'''
                        kyohud.settings.hud_scale = {scale}
                        local parent = kyohud.hud.mission._parent_panel
                        parent._w, parent._h = {width}, {height}
                        local M = kyohud.hud.mission
                        M:_update_layout()
                        _ok_layout = M._layout_cache ~= nil
                        if _ok_layout then
                            local g = M._layout_cache
                            assert(g.timer_font_size == math.floor(34 * g.e), 'timer size')
                            assert(g.title_font_size == math.floor(30 * g.e), 'mission size')
                            _root = {{ g.root_x, g.root_y, g.root_w, g.root_h }}
                            _timer_bg = {{ g.timer_bg.x, g.timer_bg.w }}
                            _title_bg = {{ g.title_bg.x, g.title_bg.w }}
                            _bags_bg = {{ g.bags_bg.x, g.bags_bg.w }}
                            _title = {{ g.title.x, g.title.w }}
                            _bags = {{ g.bags.x, g.bags.w }}
                            _e = g.e
                        end
                    ''')
                    g = lua.globals()
                    self.assertTrue(bool(g._ok_layout))
                    e = float(g._e)
                    rx, ry, rw, rh = (float(g._root[i]) for i in range(1, 5))
                    self.assertAlmostEqual(rx, 40 * e, places=3)
                    self.assertAlmostEqual(ry, 36 * e, places=3)
                    self.assertAlmostEqual(rh, 43 * e, places=3)
                    self.assertGreater(rw, 0)
                    self.assertLessEqual(rx + rw, width + 0.001)
                    self.assertLessEqual(ry + rh, height + 0.001)
                    self.assertLessEqual(rw, 640 * e + 0.001)
                    tb = float(g._timer_bg[2])
                    xb = float(g._title_bg[1])
                    tw = float(g._title_bg[2])
                    bb = float(g._bags_bg[1])
                    bw = float(g._bags_bg[2])
                    self.assertAlmostEqual(xb, tb + 5 * e, places=3)
                    self.assertAlmostEqual(bb, rw - bw, places=3)
                    self.assertAlmostEqual(xb + tw + 5 * e + bw, rw, places=3)
                    self.assertAlmostEqual(bw, 78 * e, places=3)
                    title_x, title_w = float(g._title[1]), float(g._title[2])
                    bags_x, bags_w = float(g._bags[1]), float(g._bags[2])
                    self.assertGreater(title_w, 0)
                    self.assertLessEqual(title_x + title_w, bb + 0.001)
                    self.assertGreaterEqual(title_x, xb + 0.001)
                    self.assertAlmostEqual(bags_x, rw - 6 * e - 28 * e, places=3)
                    self.assertAlmostEqual(bags_w, 28 * e, places=3)
                    self.assertLessEqual(bags_x + bags_w, rw + 0.001)

    def test_long_title_label_and_count_fit_without_overflow(self):
        lua, ok = _r7_lua(long_text=True, bags_count=987)
        self.assertTrue(ok)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local title = M._title_prim
            local label = M._bags_label_prim
            local bags = M._bags_prim
            local function fits(p)
                local _, _, w, h = p:text_rect()
                return w <= p:w() + 0.5 and h <= p:h() + 0.5
            end
            _long = {
                verified = M:_verify_render(),
                title_text = title:text(),
                title_fits = fits(title),
                label_text = label:text(),
                label_fits = fits(label),
                bags_text = bags:text(),
                bags_fits = fits(bags),
                bags_font = bags:font_size(),
                label_font = label:font_size(),
                title_font = title:font_size(),
                root_w = M._root_panel:w(),
                title_bounds = { title:x(), title:y(), title:w(), title:h() },
                label_bounds = { label:x(), label:y(), label:w(), label:h() },
                bags_bounds = { bags:x(), bags:y(), bags:w(), bags:h() },
                layout = M._layout_cache,
            }
            local before_font = label:font_size()
            local before_text = label:text()
            kyohud.settings.hud_scale = 1.25
            kyohud.hud.runtime:refresh_settings(managers.hud)
            local after_title = M._title_prim:text()
            local after_label = M._bags_label_prim:text()
            _long_scaled = {
                verified = M:_verify_render(),
                same_title = M._title_prim == title,
                same_label = M._bags_label_prim == label,
                same_bags = M._bags_prim == bags,
                title_fits = fits(M._title_prim),
                label_fits = fits(M._bags_label_prim),
                bags_fits = fits(M._bags_prim),
                label_font_changed = M._bags_label_prim:font_size() ~= before_font,
                label_text_kept = after_label == before_text,
                title_text_set = after_title ~= "",
            }
        ''')
        g = lua.globals()
        long = g._long
        self.assertIs(long.verified, True)
        self.assertTrue(long.title_text.endswith("..."))
        self.assertTrue(long.title_fits)
        self.assertIn("SA", long.label_text)
        self.assertTrue(long.label_text.endswith("..."))
        self.assertTrue(long.label_fits)
        self.assertEqual(long.bags_text, "987")
        self.assertTrue(long.bags_fits)
        self.assertLess(float(long.bags_font), 25.0)
        self.assertLessEqual(float(long.root_w), 640.0)
        scaled = g._long_scaled
        self.assertIs(scaled.verified, True)
        self.assertIs(scaled.same_title, True)
        self.assertIs(scaled.same_label, True)
        self.assertIs(scaled.same_bags, True)
        self.assertIs(scaled.title_fits, True)
        self.assertIs(scaled.label_fits, True)
        self.assertIs(scaled.bags_fits, True)
        self.assertIs(scaled.label_text_kept, True)
        self.assertIs(scaled.title_text_set, True)


class MissionR7BagIconTests(unittest.TestCase):
    def _check_icon_geometry(self, lua):
        lua.execute(r'''
            local M = kyohud.hud.mission
            local icon = M._bags_icon_prim
            local g = M._layout_cache
            _icon = {
                exists = icon ~= nil,
                name_ok = M._root_panel:child("kyohud_mission_bags_icon") == icon,
                kind = icon and icon._kind,
                x = icon and icon:x(), y = icon and icon:y(),
                w = icon and icon:w(), h = icon and icon:h(),
                alpha = icon and icon:alpha(),
                visible = icon and icon:visible(),
                layer = icon and icon._layer,
                texture = icon and icon:texture_name(),
                color = icon and icon:color(),
                label_visible = M._bags_label_prim:visible(),
                verified = M:_verify_render(),
                exp = g.bags_icon,
                descriptor = M._bags_icon_descriptor,
            }
        ''')
        d = lua.globals()._icon
        self.assertIs(d.exists, True)
        self.assertIs(d.name_ok, True)
        self.assertEqual(d.kind, "bitmap")
        self.assertAlmostEqual(float(d.x), float(d.exp["x"]))
        self.assertAlmostEqual(float(d.y), float(d.exp["y"]))
        self.assertAlmostEqual(float(d.w), float(d.exp["w"]))
        self.assertAlmostEqual(float(d.h), float(d.exp["h"]))
        self.assertAlmostEqual(float(d.alpha), 1.0)
        self.assertIs(d.visible, True)
        self.assertEqual(int(d.layer), 0)
        self.assertIs(d.label_visible, False)
        self.assertIs(d.verified, True)
        self.assertEqual(d.descriptor.texture, "guis/textures/pd2/hud_tabs")
        self.assertEqual([d.descriptor.rect[i] for i in range(1, 5)],
                         [2, 34, 20, 17])

    def test_callable_diesel_factories(self):
        lua, ok = _lua()
        self.assertTrue(ok)
        lua.execute(R7_FIXTURE + ICON_SETUP + r"""
            local function factory(f)
                return setmetatable({}, {__call=function(_, ...) return f(...) end})
            end
            Vector3, Idstring = factory(Vector3), factory(Idstring)
            kyohud.settings.enable_objectives = true
        """)
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)
        self.assertTrue(lua.eval("kyohud.hud.mission._bg_oblique"))
        self._check_icon_geometry(lua)

    def test_icon_active_hides_label_and_repairs_texture_and_props(self):
        for mode in ("idstring", "string"):
            with self.subTest(mode=mode):
                lua, ok = _r7_lua(icon=True, icon_string_name=(mode == "string"))
                self.assertTrue(ok)
                self._check_icon_geometry(lua)
                tex = lua.eval("kyohud.hud.mission._bags_icon_prim:texture_name()")
                if mode == "idstring":
                    key = lua.eval("kyohud.hud.mission._bags_icon_prim:texture_name():key()")
                    self.assertEqual(key, "ID:guis/textures/pd2/hud_tabs")
                else:
                    self.assertEqual(tex, "guis/textures/pd2/hud_tabs")
                lua.execute(r'''
                    local M = kyohud.hud.mission
                    local icon = M._bags_icon_prim
                    _G._icon_prim = icon
                    _G._icon_label = M._bags_label_prim
                    _G._icon_verify = {}
                    icon:set_image("bad/texture", 0, 0, 1, 1)
                    _G._icon_verify.texture = M:_verify_render()
                    _G._dispatch_feed(125)
                    _G._icon_verify.repaired_texture = M:_verify_render()
                    _G._icon_verify.same = rawequal(M._bags_icon_prim, icon)
                    icon._texture_rect = { 9, 9, 9, 9 }
                    _G._icon_verify.rect = M:_verify_render()
                    _G._dispatch_feed(125)
                    _G._icon_verify.repaired_rect = M:_verify_render()
                    icon:set_color(Color(1, 0, 0))
                    _G._icon_verify.color = M:_verify_render()
                    _G._dispatch_feed(125)
                    _G._icon_verify.repaired_color = M:_verify_render()
                    icon:set_alpha(0.25)
                    _G._icon_verify.alpha = M:_verify_render()
                    _G._dispatch_feed(125)
                    _G._icon_verify.repaired_alpha = M:_verify_render()
                    icon:set_visible(false)
                    _G._icon_verify.visible = M:_verify_render()
                    _G._dispatch_feed(125)
                    _G._icon_verify.repaired_visible = M:_verify_render()
                    icon:set_shape(1, 2, 3, 4)
                    _G._icon_verify.shape = M:_verify_render()
                    _G._dispatch_feed(125)
                    _G._icon_verify.repaired_shape = M:_verify_render()
                    _G._icon_verify.same_end = rawequal(M._bags_icon_prim, icon)
                        and rawequal(M._bags_label_prim, _G._icon_label)
                ''')
                g = lua.globals()._icon_verify
                self.assertIs(g.texture, False)
                self.assertIs(g.repaired_texture, True)
                self.assertIs(g.same, True)
                self.assertIs(g.rect, False)
                self.assertIs(g.repaired_rect, True)
                self.assertIs(g.color, False)
                self.assertIs(g.repaired_color, True)
                self.assertIs(g.alpha, False)
                self.assertIs(g.repaired_alpha, True)
                self.assertIs(g.visible, False)
                self.assertIs(g.repaired_visible, True)
                self.assertIs(g.shape, False)
                self.assertIs(g.repaired_shape, True)
                self.assertIs(g.same_end, True)
                self.assertEqual(lua.globals()._r7.set_image_calls > 0, True)

    def test_icon_texture_getter_failure_fails_closed(self):
        lua, ok = _r7_lua(icon=True)
        self.assertTrue(ok)
        lua.execute(r'''
            local M = kyohud.hud.mission
            _G._r7.texture_name_throw = true
            _G._getter_fail = M:_verify_labels()
            _G._r7.texture_name_throw = false
            _G._getter_ok = M:_verify_labels()
            _G._r7.texture_rect_throw = true
            _G._rect_fail = M:_verify_labels()
            _G._r7.texture_rect_throw = false
            _G._rect_ok = M:_verify_labels()
        ''')
        self.assertIs(lua.globals()._getter_fail, False)
        self.assertIs(lua.globals()._getter_ok, True)
        self.assertIs(lua.globals()._rect_fail, False)
        self.assertIs(lua.globals()._rect_ok, True)

    def test_unavailable_db_or_bitmap_falls_back_to_label(self):
        cases = (
            ("db_false", "kyohud.settings.enable_mission = true; _G._r7.db_has = false", "db_false"),
            ("bitmap_nil", "_G._r7.bitmap_nil = true", "bitmap_nil"),
            ("bitmap_throw", "_G._r7.bitmap_throw = true", "bitmap_throw"),
        )
        for name, setup, _ in cases:
            with self.subTest(case=name):
                lua, ok = _r7_lua(icon=True)
                self.assertTrue(ok)
                # Re-mount in the same VM with the fallback condition active
                # before mission primitives are created.
                lua.execute(f'''
                    kyohud.settings.enable_mission = false
                    kyohud.hud.runtime:refresh_settings(managers.hud)
                    kyohud.hud.mission:unmount()
                    kyohud.hud.mission._bags_icon_resolved = false
                    kyohud.hud.mission._bags_icon_descriptor = nil
                    kyohud.hud.mission._bags_icon_prim = nil
                    kyohud.hud.mission._bags_icon_disabled_root = nil
                    kyohud.hud.mission._render_failed = false
                    _G._r7_reset()
                    {setup}
                    kyohud.settings.enable_mission = true
                    kyohud.hud.mission:mount(managers.hud)
                    local M = kyohud.hud.mission
                    _fb = {{
                        verified = M:_verify_render(),
                        icon = M._bags_icon_prim,
                        label_visible = M._bags_label_prim:visible(),
                        label_text = M._bags_label_prim:text(),
                        bitmap_calls = _G._r7.bitmap_calls,
                    }}
                    for _ = 1, 4 do _G._dispatch_feed(125) end
                    _fb.bitmap_calls_after = _G._r7.bitmap_calls
                    _fb.verified_after = M:_verify_render()
                ''')
                g = lua.globals()._fb
                self.assertIs(g.verified, True)
                self.assertIsNone(g.icon)
                self.assertIs(g.label_visible, True)
                self.assertEqual(g.label_text, "BAGS")
                self.assertIs(g.verified_after, True)
                if name == "db_false":
                    self.assertEqual(int(g.bitmap_calls), 0)
                else:
                    self.assertEqual(int(g.bitmap_calls), 1)
                    self.assertEqual(int(g.bitmap_calls_after), 1)

    def test_destroyed_icon_is_recreated_without_replacing_other_prims(self):
        lua, ok = _r7_lua(icon=True)
        self.assertTrue(ok)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local root = M._root_panel
            local icon = M._bags_icon_prim
            local title, label = M._title_prim, M._bags_label_prim
            _G._destroyed = {
                verified_before = M:_verify_render(),
                same_before = M._root_panel:child("kyohud_mission_bags_icon") == icon,
            }
            root:remove(icon)
            M._bags_icon_prim = nil
            _G._destroyed.before_recreate = M:_verify_render()
            M:update(managers.hud, 2.0, 0.05)
            _G._destroyed.verified_after = M:_verify_render()
            _G._destroyed.recreated = M._bags_icon_prim ~= nil
                and M._bags_icon_prim ~= icon
                and M._root_panel:child("kyohud_mission_bags_icon") == M._bags_icon_prim
            _G._destroyed.others_same = rawequal(M._title_prim, title)
                and rawequal(M._bags_label_prim, label)
        ''')
        g = lua.globals()._destroyed
        self.assertIs(g.verified_before, True)
        self.assertIs(g.same_before, True)
        self.assertIs(g.before_recreate, False)
        self.assertIs(g.verified_after, True)
        self.assertIs(g.recreated, True)
        self.assertIs(g.others_same, True)


class MissionR7PolygonBackgroundTests(unittest.TestCase):
    def _polygon_mesh_checks(self, lua):
        lua.execute(r'''
            local M = kyohud.hud.mission
            local g = M._layout_cache
            local poly = M._backgrounds
            _poly = {
                oblique = M._bg_oblique,
                verified = M:_verify_backgrounds(),
                bg_timer = poly.timer,
                bg_title = poly.title,
                bg_bags = poly.bags,
                kinds = {
                    poly.timer._kind, poly.title._kind, poly.bags._kind,
                },
                shapes = {
                    { poly.timer:x(), poly.timer:y(), poly.timer:w(), poly.timer:h() },
                    { poly.title:x(), poly.title:y(), poly.title:w(), poly.title:h() },
                    { poly.bags:x(), poly.bags:y(), poly.bags:w(), poly.bags:h() },
                },
                counts = {
                    #poly.timer._triangles, #poly.title._triangles, #poly.bags._triangles,
                },
                g = g,
            }
        ''')
        p = lua.globals()._poly
        self.assertIs(p.oblique, True)
        self.assertIs(p.verified, True)
        self.assertEqual([p.kinds[i] for i in range(1, 4)], ["polygon", "polygon", "polygon"])
        for i in range(1, 4):
            self.assertAlmostEqual(float(p.shapes[i][1]), 0.0)
            self.assertAlmostEqual(float(p.shapes[i][2]), 0.0)
            self.assertEqual(int(p.counts[i]), 6)
        g = p.g
        rw, rh = float(g.root_w), float(g.root_h)
        d = rh * 0.13
        tw = float(g.timer_bg["w"])
        tx, twid = float(g.title_bg["x"]), float(g.title_bg["w"])
        bx, bw = float(g.bags_bg["x"]), float(g.bags_bg["w"])
        for i in range(1, 4):
            self.assertAlmostEqual(float(p.shapes[i][3]), rw)
            self.assertAlmostEqual(float(p.shapes[i][4]), rh)
        timer = p.bg_timer._triangles
        self.assertAlmostEqual(float(timer[1].x), 0.0)
        self.assertAlmostEqual(float(timer[2].x), tw + d)
        self.assertAlmostEqual(float(timer[3].x), tw - d)
        title = p.bg_title._triangles
        self.assertAlmostEqual(float(title[1].x), tx + d)
        self.assertAlmostEqual(float(title[2].x), tx + twid + d)
        self.assertAlmostEqual(float(title[3].x), tx + twid - d)
        bags = p.bg_bags._triangles
        self.assertAlmostEqual(float(bags[1].x), bx + d)
        self.assertAlmostEqual(float(bags[2].x), bx + bw)
        self.assertAlmostEqual(float(bags[3].x), bx + bw)
        self.assertAlmostEqual(float(bags[1].y), 0.0)
        self.assertAlmostEqual(float(bags[3].y), rh)

    def test_polygon_backgrounds_mesh_shape_and_stable_feed_cost(self):
        lua, ok = _r7_lua(polygon=True)
        self.assertTrue(ok)
        self._polygon_mesh_checks(lua)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local ids = {
                root = M._root_panel,
                timer = M._backgrounds.timer,
                title = M._backgrounds.title,
                bags = M._backgrounds.bags,
                timer_prim = M._timer_prim,
                title_prim = M._title_prim,
                bags_prim = M._bags_prim,
                label_prim = M._bags_label_prim,
                square = M._bags_square_prim,
                fill = M._bags_square_fill_prim,
            }
            _G._dispatch_feed(125)
            _G._r7_reset()
            local bg_color_calls = 0
            local base_color = Color
            Color = setmetatable({}, { __call = function(_, ...)
                bg_color_calls = bg_color_calls + 1
                return base_color(...)
            end })
            _G._stable = {}
            for i = 1, 10 do _G._dispatch_feed(125 + i) end
            _G._stable.clear_calls = _G._r7.clear_calls
            _G._stable.add_calls = _G._r7.add_calls
            _G._stable.set_image_calls = _G._r7.set_image_calls
            _G._stable.polygon_calls = _G._r7.polygon_calls
            _G._stable.rect_calls = _G._r7.rect_calls
            _G._stable.bitmap_calls = _G._r7.bitmap_calls
            _G._stable.color_calls = bg_color_calls
            _G._stable.same_bg = rawequal(M._backgrounds.timer, ids.timer)
                and rawequal(M._backgrounds.title, ids.title)
                and rawequal(M._backgrounds.bags, ids.bags)
            _G._stable.same_prims = rawequal(M._timer_prim, ids.timer_prim)
                and rawequal(M._title_prim, ids.title_prim)
                and rawequal(M._bags_prim, ids.bags_prim)
                and rawequal(M._bags_label_prim, ids.label_prim)
                and rawequal(M._bags_square_prim, ids.square)
                and rawequal(M._bags_square_fill_prim, ids.fill)
            _G._stable.verified = M:_verify_render()
        ''')
        g = lua.globals()._stable
        self.assertIs(g.verified, True)
        self.assertIs(g.same_bg, True)
        self.assertIs(g.same_prims, True)
        for key in ("clear_calls", "add_calls", "set_image_calls", "polygon_calls",
                    "rect_calls", "bitmap_calls", "color_calls"):
            self.assertEqual(int(getattr(g, key)), 0,
                             f"stable feeds must not perform {key}")

    def test_layout_change_reuses_polygons_and_repairs_drift(self):
        lua, ok = _r7_lua(polygon=True)
        self.assertTrue(ok)
        self._polygon_mesh_checks(lua)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local ids = { M._backgrounds.timer, M._backgrounds.title, M._backgrounds.bags }
            _G._r7_reset()
            kyohud.settings.hud_scale = 1.1
            kyohud.hud.runtime:refresh_settings(managers.hud)
            local g = M._layout_cache
            _reuse = {
                cleared = _G._r7.clear_calls,
                added = _G._r7.add_calls,
                polygons = _G._r7.polygon_calls,
                rects = _G._r7.rect_calls,
                verified = M:_verify_render(),
                same = rawequal(M._backgrounds.timer, ids[1])
                    and rawequal(M._backgrounds.title, ids[2])
                    and rawequal(M._backgrounds.bags, ids[3]),
                shapes = {
                    { M._backgrounds.timer:w(), M._backgrounds.timer:h() },
                    { M._backgrounds.title:w(), M._backgrounds.title:h() },
                    { M._backgrounds.bags:w(), M._backgrounds.bags:h() },
                },
                root_w = g.root_w, root_h = g.root_h,
            }
            local p = M._backgrounds.title
            p:set_shape(1, 2, 3, 4)
            _reuse.shape_fail = M:_verify_render()
            _G._dispatch_feed(125)
            _reuse.shape_repair = M:_verify_render()
            p:set_color(Color(1, 0, 0))
            _reuse.color_fail = M:_verify_render()
            _G._dispatch_feed(125)
            _reuse.color_repair = M:_verify_render()
            p:set_alpha(0.1)
            _reuse.alpha_fail = M:_verify_render()
            _G._dispatch_feed(125)
            _reuse.alpha_repair = M:_verify_render()
            p:set_visible(false)
            _reuse.visible_fail = M:_verify_render()
            _G._dispatch_feed(125)
            _reuse.visible_repair = M:_verify_render()
            _reuse.same_end = rawequal(M._backgrounds.title, p)
        ''')
        g = lua.globals()._reuse
        self.assertEqual(int(g.cleared), 3)
        self.assertEqual(int(g.added), 3)
        self.assertEqual(int(g.polygons), 0)
        self.assertEqual(int(g.rects), 0)
        self.assertIs(g.verified, True)
        self.assertIs(g.same, True)
        for i in range(1, 4):
            self.assertAlmostEqual(float(g.shapes[i][1]), float(g.root_w))
            self.assertAlmostEqual(float(g.shapes[i][2]), float(g.root_h))
        self.assertIs(g.shape_fail, False)
        self.assertIs(g.shape_repair, True)
        self.assertIs(g.color_fail, False)
        self.assertIs(g.color_repair, True)
        self.assertIs(g.alpha_fail, False)
        self.assertIs(g.alpha_repair, True)
        self.assertIs(g.visible_fail, False)
        self.assertIs(g.visible_repair, True)
        self.assertIs(g.same_end, True)

    def test_polygon_apply_failure_falls_back_to_rects_and_reports(self):
        lua, ok = _r7_lua(polygon=True)
        self.assertTrue(ok)
        self._polygon_mesh_checks(lua)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local root = M._root_panel
            local old = { M._backgrounds.timer, M._backgrounds.title, M._backgrounds.bags }
            _G._r7_reset()
            _G._r7.add_fail = true
            kyohud.settings.hud_scale = 1.2
            kyohud.hud.runtime:refresh_settings(managers.hud)
            _G._fb_apply = {
                oblique = M._bg_oblique,
                verified = M:_verify_render(),
                kinds = {
                    M._backgrounds.timer._kind, M._backgrounds.title._kind, M._backgrounds.bags._kind,
                },
                old_dead = not alive(old[1]) and not alive(old[2]) and not alive(old[3]),
                leaked = root:child("mission_timer_bg") ~= M._backgrounds.timer
                    or root:child("mission_title_bg") ~= M._backgrounds.title
                    or root:child("mission_bags_bg") ~= M._backgrounds.bags,
                shapes = {
                    { M._backgrounds.timer:x(), M._backgrounds.timer:y(),
                      M._backgrounds.timer:w(), M._backgrounds.timer:h() },
                    { M._backgrounds.title:x(), M._backgrounds.title:y(),
                      M._backgrounds.title:w(), M._backgrounds.title:h() },
                    { M._backgrounds.bags:x(), M._backgrounds.bags:y(),
                      M._backgrounds.bags:w(), M._backgrounds.bags:h() },
                },
                g = M._layout_cache,
            }
            local polygons_before = _G._r7.polygon_calls
            _G._r7.add_fail = false
            for i = 1, 4 do _G._dispatch_feed(125) end
            _G._fb_apply.polygon_retry = _G._r7.polygon_calls - polygons_before
            _G._fb_apply.verified_after = M:_verify_render()
        ''')
        g = lua.globals()._fb_apply
        self.assertIs(g.oblique, False)
        self.assertIs(g.verified, True)
        self.assertEqual([g.kinds[i] for i in range(1, 4)], ["rect", "rect", "rect"])
        self.assertIs(g.old_dead, True)
        self.assertIs(g.leaked, False)
        exp = [("timer_bg", 0), ("title_bg", 1), ("bags_bg", 2)]
        for i, (key, j) in enumerate(exp, start=1):
            shape = g.shape = getattr(g, "shapes")[i]
            ref = g.g[key]
            for k, field in enumerate(("x", "y", "w", "h")):
                self.assertAlmostEqual(float(shape[k + 1]), float(ref[field]), places=3)
        self.assertEqual(int(g.polygon_retry), 0)
        self.assertIs(g.verified_after, True)

    def test_polygon_creation_failures_fall_back_cleanly(self):
        cases = (
            ("vector3_missing", "Vector3 = nil", True),
            ("no_polygon_method", "_G._r7.no_polygon_method = true", True),
            ("polygon_throws", "_G._r7.polygon_throw = true", True),
            ("polygon_nil", "_G._r7.polygon_nil = true", True),
            ("polygon_no_api", "_G._r7.polygon_no_api = true", True),
            ("polygon_partial", "_G._r7.polygon_fail_after = 1", False),
            ("polygon_add_fail", "_G._r7.add_fail = true", True),
            ("polygon_clear_fail", "_G._r7.clear_fail = true", True),
        )
        for name, setup, _ in cases:
            with self.subTest(case=name):
                lua, ok = _lua()
                self.assertTrue(ok)
                lua.execute(R7_FIXTURE)
                lua.execute(INSTALL_DISPATCH)
                # Apply the failure setup BEFORE mount, before parents exist.
                lua.execute(setup)
                lua.execute(MOUNT_CERTIFY)
                lua.execute(r'''
                    local M = kyohud.hud.mission
                    local root = M._root_panel
                    _G._fb = {
                        oblique = M._bg_oblique,
                        verified = M:_verify_render(),
                        kinds = {
                            M._backgrounds.timer._kind,
                            M._backgrounds.title._kind,
                            M._backgrounds.bags._kind,
                        },
                        timers = root:child("mission_timer_bg") == M._backgrounds.timer,
                        titles = root:child("mission_title_bg") == M._backgrounds.title,
                        bags = root:child("mission_bags_bg") == M._backgrounds.bags,
                    }
                    local poly_alive = 0
                    for _, child in pairs(root._children) do
                        if child._kind == "polygon" then poly_alive = poly_alive + 1 end
                    end
                    _G._fb.poly_alive = poly_alive
                ''')
                g = lua.globals()._fb
                self.assertIs(g.verified, True)
                self.assertIs(g.oblique, False)
                self.assertEqual([g.kinds[i] for i in range(1, 4)], ["rect", "rect", "rect"])
                self.assertIs(g.timers, True)
                self.assertIs(g.titles, True)
                self.assertIs(g.bags, True)
                self.assertEqual(int(g.poly_alive), 0)

    def test_corrupt_polygon_api_falls_back_to_rects_on_sync(self):
        lua, ok = _r7_lua(polygon=True)
        self.assertTrue(ok)
        self._polygon_mesh_checks(lua)
        lua.execute(r'''
            local M = kyohud.hud.mission
            local root = M._root_panel
            local p = M._backgrounds.timer
            p.clear = nil
            _G._api = { verify_bad = M:_verify_backgrounds() }
            _G._dispatch_feed(125)
            _G._api.verify_after = M:_verify_render()
            _G._api.oblique = M._bg_oblique
            _G._api.kind = M._backgrounds.timer._kind
            _G._api.old_dead = not alive(p)
            _G._api.leaked = root:child("mission_timer_bg") ~= M._backgrounds.timer
        ''')
        g = lua.globals()._api
        self.assertIs(g.verify_bad, False)
        self.assertIs(g.verify_after, True)
        self.assertIs(g.oblique, False)
        self.assertEqual(g.kind, "rect")
        self.assertIs(g.old_dead, True)
        self.assertIs(g.leaked, False)


class MissionR7ProbeTests(unittest.TestCase):
    def test_opt_in_mission_probe_counts_r7_sync_and_verify(self):
        lua, ok = _r7_lua(icon=True, polygon=True)
        self.assertTrue(ok)
        lua.execute("managers.player = { player_unit = function() return { _alive = true } end }")
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        _rearm_with_sentinel(lua)
        lua.execute(r'''
            local RT = kyohud.hud.runtime
            RT:_residual_tick(2)
            RT:_residual_tick(7.1)
            _probe = { active = RT._residual_probe.active == true }
            _G._r7_reset()
            _G._dispatch_feed(125)
            _G._dispatch_feed(125)
            _G._dispatch_feed(125)
        ''')
        lua.execute(r'''
            local RT = kyohud.hud.runtime
            local p = RT._residual_probe
            local function count(name)
                local ph = p and p.phases and p.phases[name]
                return ph and ph.count or -1
            end
            _probe.mission_sync = count("mission_sync")
            _probe.mission_verify = count("mission_verify")
            _probe.mission_labels_verify = count("mission_labels_verify")
            _probe.mission_title_sync = count("mission_title_sync")
            _probe.clear_calls = _G._r7.clear_calls
            _probe.add_calls = _G._r7.add_calls
            _probe.set_image_calls = _G._r7.set_image_calls
            _probe.polygon_calls = _G._r7.polygon_calls
            _probe.rect_calls = _G._r7.rect_calls
            local M = kyohud.hud.mission
            _probe.same_icon = M._bags_icon_prim ~= nil
            _probe.same_bg = M._backgrounds.timer ~= nil
                and M._backgrounds.title ~= nil and M._backgrounds.bags ~= nil
            _probe.verified = M:_verify_render()
        ''')
        g = lua.globals()._probe
        self.assertIs(g.active, True)
        self.assertEqual(int(g.mission_sync), 3)
        self.assertEqual(int(g.mission_verify), 3)
        self.assertEqual(int(g.mission_labels_verify), 3)
        self.assertEqual(int(g.mission_title_sync), 3)
        for key in ("clear_calls", "add_calls", "set_image_calls", "polygon_calls", "rect_calls"):
            self.assertEqual(int(getattr(g, key)), 0)
        self.assertIs(g.same_icon, True)
        self.assertIs(g.same_bg, True)
        self.assertIs(g.verified, True)


if __name__ == "__main__":
    unittest.main()
