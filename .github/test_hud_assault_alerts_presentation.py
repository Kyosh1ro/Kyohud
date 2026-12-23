"""R7 V3 -- hud/assault.lua: Assault banner presentation regression tests.

R7 V3 reference at 1920x1080 scale=1 (e=1):
  - Root 383e x 78e at right margin 40e / top 36e.
  - Upper row: 383e x 40e split into slanted title plate and status plate.
    Title plate starts at x=0, width 241e before the 5e plate gap; status
    plate x=246e, width 137e. Short oblique cuts extend plate bounds by
    0.13*h (5.2e). No owned police-badge bitmap (native leaves remain leased).
    Main title scrolls as a repeated ribbon in a distinct clipped panel;
    the fixed status lane owns the difficulty/phase text.
  - Counters: two dark intrinsic cells 66e wide, 34e high, 5e apart at y=44e.
    Cell ink #101114 @ 237/255; counter text #FAFAFA, 22e, icons 24e.
    Hostages icon native hud_icon_hostage; converted icon native atlas crop
    (384,512,64,64). Cell geometry includes 0.13*h oblique cuts.
"""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

from test_hud_assault import (
    STUBS,
    NATIVE_ASSAULT_CORNER_FIXTURE,
    HUDMANAGER_ASSAULT_FIXTURE,
    GROUPAI_STATE_FIXTURE,
)
from test_hud_assault_render import (
    DIESEL,
    HUD_RELAY_FIXTURE,
    ASSAULT_PATH,
    LAYOUT_PATH,
    RUNTIME_PATH,
    NATIVE_VIS_PATH,
    attach_native,
)

ROOT = Path(__file__).resolve().parents[1]

BITMAP_ENHANCEMENT = r'''
local _orig_make = _make_panel_extended
function _make_panel_extended(name)
    local p = _orig_make(name)
    function p:color() return self._color end
    local _base_set_color = p.set_color
    function p:set_color(c)
        if _base_set_color then _base_set_color(self, c) end
        if c then
            if c.a ~= nil then self._alpha = c.a end
            self._color = {r=c.r, g=c.g, b=c.b, a=c.a}
        end
    end
    local _base_set_alpha = p.set_alpha
    function p:set_alpha(a)
        if _base_set_alpha then _base_set_alpha(self, a) end
        if self._color then self._color = {r=self._color.r, g=self._color.g, b=self._color.b, a=a} end
    end
    function p:bitmap(opts)
        local ch = _make_panel_extended(opts and opts.name)
        ch._parent = self
        ch._is_bitmap = true
        ch._texture = opts and opts.texture
        if opts then
            if opts.x then ch._x = opts.x end
            if opts.y then ch._y = opts.y end
            if opts.w then ch._w = opts.w end
            if opts.h then ch._h = opts.h end
            if opts.visible ~= nil then ch._visible = opts.visible end
            if opts.alpha ~= nil then ch._alpha = opts.alpha end
            if opts.color then
                ch._color = {r=opts.color.r, g=opts.color.g, b=opts.color.b, a=opts.color.a}
            else
                ch._color = {r=1, g=1, b=1, a=1}
            end
            if opts.layer ~= nil then ch._layer = opts.layer; ch._layer_explicit = true end
        end
        local _tr_x, _tr_y, _tr_w, _tr_h = 0, 0, ch._w, ch._h
        if opts and opts.texture_rect then
            _tr_x = opts.texture_rect[1]
            _tr_y = opts.texture_rect[2]
            _tr_w = opts.texture_rect[3]
            _tr_h = opts.texture_rect[4]
        end
        function ch:set_texture_rect(x, y, w, h)
            _tr_x, _tr_y, _tr_w, _tr_h = x, y, w, h
            self._texture_rect = {x,y,w,h}
        end
        ch._texture_rect = {_tr_x,_tr_y,_tr_w,_tr_h}
        function ch:texture_name() return self._texture end
        function ch:set_image(t,x,y,w,h)
            self._texture = t
            if x~=nil then self:set_texture_rect(x,y,w,h) end
        end
        function ch:set_shape(x, y, w, h)
            self._x = x
            self._y = y
            self._w = w
            self._h = h
        end
        self._children[ch._name] = ch
        return ch
    end
    function p:set_shape(x, y, w, h)
        self._x = x
        self._y = y
        self._w = w
        self._h = h
    end
    return p
end
'''


def _lua_presentation():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = ROOT.as_posix() + "/"
    lua.execute(STUBS)
    lua.execute(
        '_G.Color=function(a1,a2,a3,a4)'
        ' if a4==nil then return{r=a1,g=a2,b=a3,a=1}'
        ' else return{a=a1,r=a2,g=a3,b=a4} end end'
    )
    lua.execute(
        'tweak_data.hud = tweak_data.hud or {};'
        ' tweak_data.hud.medium_font_noshadow = "fonts/font_medium_mf"'
    )
    lua.execute(NATIVE_ASSAULT_CORNER_FIXTURE)
    lua.execute(HUDMANAGER_ASSAULT_FIXTURE)
    lua.execute(GROUPAI_STATE_FIXTURE)
    lua.execute('''
        function GroupAIState:hostage_count() return self._hostage_count end
        function GroupAIState:all_converted_enemies() return self._converted end
    ''')
    lua.execute(DIESEL)
    lua.execute(BITMAP_ENHANCEMENT)
    lua.execute(HUD_RELAY_FIXTURE)
    lua.execute(
        "_init_fp = _make_panel_extended('safe_hud_parent');"
        " _init_fp._w=1920; _init_fp._h=1080"
    )
    lua.execute(
        "_init_mgr_safe = {panel = _init_fp};"
        " _G.managers.hud = setmetatable({"
        " script = function(self, name) return _init_mgr_safe end,"
        " disabled = function() return false end"
        " }, {__index = HUDManager})"
    )
    lua.execute('RequiredScript = "lib/managers/hudmanagerpd2"')
    for path in [LAYOUT_PATH, NATIVE_VIS_PATH, RUNTIME_PATH]:
        lua.execute(path.read_text(encoding="utf-8-sig"))
    lua.execute(ASSAULT_PATH.read_text(encoding="utf-8-sig"))
    return lua, True


def _lua_with_presentation_state(difficulty_stars=3, hostages=4,
                                 converted_alive=2, assault_mode=True,
                                 hunt_mode=False, assault_number=3):
    lua, ok = _lua_presentation()
    if not ok:
        return lua, ok
    attach_native(lua)
    lua.execute(f'''
        managers.job._difficulty_stars = {difficulty_stars}
        local state = managers.groupai:state()
        state._assault_mode = {str(assault_mode).lower()}
        state._hunt_mode = {str(hunt_mode).lower()}
        state._assault_number = {assault_number}
        state._hostage_count = {hostages}
        state._converted = {{}}
        for _i = 1, {converted_alive} do
            local u = {{
                _alive = true,
                character_damage = function(self)
                    return {{dead = function() return false end}}
                end,
            }}
            table.insert(state._converted, u)
        end
        kyohud.settings.enable_hud_foundation = true
        kyohud.settings.enable_assault = true
        kyohud.killstreak = 17
        _sentinel_before = kyohud.killstreak
    ''')
    return lua, ok


class AssaultR7V3PresentationTests(unittest.TestCase):
    """R7 V3 Assault composition: slanted plates, dark status lane, counters."""

    def test_presentation_primitives_certified_state(self):
        """Each required primitive must pass negative corruption then restore positive."""
        lua, ok = _lua_with_presentation_state(
            difficulty_stars=3, hostages=4, converted_alive=2,
            assault_mode=True, hunt_mode=False, assault_number=3,
        )
        self.assertTrue(ok, "assault.lua must exist")

        lua.execute(r'''
            local RT = kyohud.hud.runtime
            RT:mount(managers.hud)
            local A = kyohud.hud.assault
            A:mount(managers.hud)
            A:update(managers.hud, 1.0, 0.05)

            assert(A:_verify_render(), "initial render must verify")
            assert(A._glyph_prim == nil, "R7 V3 must not own a police-badge glyph")

            local function snap(p)
                return {
                    x=p:x(), y=p:y(), w=p:w(), h=p:h(),
                    c=p._color and {r=p._color.r, g=p._color.g, b=p._color.b, a=p._color.a},
                    v=p._visible, t=p._texture, layer=p._layer,
                    text=p._text and p._text or nil,
                }
            end

            local function restore(p, s)
                p:set_shape(s.x, s.y, s.w, s.h)
                if s.c then p:set_color(Color(s.c.a, s.c.r, s.c.g, s.c.b)) end
                if s.v ~= nil then p:set_visible(s.v) end
                if s.layer ~= nil then p:set_layer(s.layer) end
                if s.text ~= nil and p.set_text then p:set_text(s.text) end
            end

            local function test_geom(f, p)
                local s = snap(p)
                p:set_shape(s.x+30, s.y, s.w, s.h)
                assert(not A:_verify_render(), f.."_x rejected")
                p:set_shape(s.x, s.y, s.w, s.h)
                assert(A:_verify_render(), f.."_x restore")

                p:set_shape(s.x, s.y+30, s.w, s.h)
                assert(not A:_verify_render(), f.."_y rejected")
                p:set_shape(s.x, s.y, s.w, s.h)
                assert(A:_verify_render(), f.."_y restore")

                p:set_shape(s.x, s.y, s.w+30, s.h)
                assert(not A:_verify_render(), f.."_w rejected")
                p:set_shape(s.x, s.y, s.w, s.h)
                assert(A:_verify_render(), f.."_w restore")

                p:set_shape(s.x, s.y, s.w, s.h+30)
                assert(not A:_verify_render(), f.."_h rejected")
                p:set_shape(s.x, s.y, s.w, s.h)
                assert(A:_verify_render(), f.."_h restore")
                return s
            end

            local function test_vis(f, p)
                local s = snap(p)
                p:set_visible(false)
                assert(not A:_verify_render(), f.."_vis rejected")
                p:set_visible(s.v)
                assert(A:_verify_render(), f.."_vis restore")
            end

            local function test_col(f, p)
                local s = snap(p)
                p:set_color(Color(1, .2, .3, .4))
                assert(not A:_verify_render(), f.."_col rejected")
                if s.c then p:set_color(Color(s.c.a, s.c.r, s.c.g, s.c.b)) end
                assert(A:_verify_render(), f.."_col restore")
            end

            local function test_alpha(f, p)
                local s = snap(p)
                p:set_alpha(0)
                assert(not A:_verify_render(), f.."_alpha rejected")
                if s.c then p:set_color(Color(s.c.a, s.c.r, s.c.g, s.c.b)) end
                assert(A:_verify_render(), f.."_alpha restore")
            end

            local function test_layer(f, p)
                local s = snap(p)
                p:set_layer((s.layer or 0) + 7)
                assert(not A:_verify_render(), f.."_layer rejected")
                p:set_layer(s.layer)
                assert(A:_verify_render(), f.."_layer restore")
            end

            local function test_tex(f, p)
                local s = snap(p)
                local orig_method = p.texture_name
                p.texture_name = nil
                assert(not A:_verify_render(), f.."_tex_method rejected")
                p.texture_name = orig_method
                assert(A:_verify_render(), f.."_tex_method restore")

                p:set_image("wrong/path")
                assert(not A:_verify_render(), f.."_tex_path rejected")
                p:set_image(s.t)
                assert(A:_verify_render(), f.."_tex_path restore")
            end

            local function test_text(f, p)
                local s = snap(p)
                p:set_text("CORRUPT")
                assert(not A:_verify_render(), f.."_text rejected")
                p:set_text(s.text)
                assert(A:_verify_render(), f.."_text restore")
            end

            test_geom("bg_rect", A._bg_rect)
            test_vis("bg_rect", A._bg_rect)
            test_col("bg_rect", A._bg_rect)
            test_alpha("bg_rect", A._bg_rect)
            test_layer("bg_rect", A._bg_rect)

            test_geom("status_bg", A._status_bg)
            test_vis("status_bg", A._status_bg)
            test_col("status_bg", A._status_bg)
            test_alpha("status_bg", A._status_bg)
            test_layer("status_bg", A._status_bg)

            test_geom("ticker_panel", A._ticker_panel)
            test_vis("ticker_panel", A._ticker_panel)
            test_layer("ticker_panel", A._ticker_panel)

            test_geom("ticker_a", A._ticker_a)
            test_vis("ticker_a", A._ticker_a)
            test_col("ticker_a", A._ticker_a)
            test_alpha("ticker_a", A._ticker_a)
            test_layer("ticker_a", A._ticker_a)
            test_text("ticker_a", A._ticker_a)

            test_geom("ticker_b", A._ticker_b)
            test_vis("ticker_b", A._ticker_b)
            test_col("ticker_b", A._ticker_b)
            test_alpha("ticker_b", A._ticker_b)
            test_layer("ticker_b", A._ticker_b)

            test_geom("title_panel", A._title_panel)
            test_vis("title_panel", A._title_panel)
            test_layer("title_panel", A._title_panel)

            test_geom("title_a", A._title_a)
            test_vis("title_a", A._title_a)
            test_col("title_a", A._title_a)
            test_alpha("title_a", A._title_a)
            test_layer("title_a", A._title_a)
            test_text("title_a", A._title_a)

            test_geom("title_b", A._title_b)
            test_vis("title_b", A._title_b)
            test_col("title_b", A._title_b)
            test_alpha("title_b", A._title_b)
            test_layer("title_b", A._title_b)

            test_geom("hostages_bg", A._hostages_bg)
            test_vis("hostages_bg", A._hostages_bg)
            test_col("hostages_bg", A._hostages_bg)
            test_alpha("hostages_bg", A._hostages_bg)
            test_layer("hostages_bg", A._hostages_bg)

            test_geom("converted_bg", A._converted_bg)
            test_vis("converted_bg", A._converted_bg)
            test_col("converted_bg", A._converted_bg)
            test_alpha("converted_bg", A._converted_bg)
            test_layer("converted_bg", A._converted_bg)

            test_geom("hostages_icon", A._hostages_icon)
            test_vis("hostages_icon", A._hostages_icon)
            test_tex("hostages_icon", A._hostages_icon)

            test_geom("converted_icon", A._converted_icon)
            test_vis("converted_icon", A._converted_icon)
            test_tex("converted_icon", A._converted_icon)

            test_geom("hostages_prim", A._hostages_prim)
            test_vis("hostages_prim", A._hostages_prim)
            test_col("hostages_prim", A._hostages_prim)
            test_alpha("hostages_prim", A._hostages_prim)
            test_layer("hostages_prim", A._hostages_prim)
            test_text("hostages_prim", A._hostages_prim)

            test_geom("converted_prim", A._converted_prim)
            test_vis("converted_prim", A._converted_prim)
            test_col("converted_prim", A._converted_prim)
            test_alpha("converted_prim", A._converted_prim)
            test_layer("converted_prim", A._converted_prim)
            test_text("converted_prim", A._converted_prim)

            assert(A:_verify_render(), "final render must verify")
        ''')

    def test_r7_v3_geometry_and_colors(self):
        """R7 V3 layout, straight fallback gaps, palettes, counters and icons."""
        lua, ok = _lua_with_presentation_state(
            difficulty_stars=3, hostages=4, converted_alive=2,
            assault_mode=True, hunt_mode=False, assault_number=3,
        )
        self.assertTrue(ok, "assault.lua must exist")

        lua.execute(r'''
            local RT = kyohud.hud.runtime
            RT:mount(managers.hud)

            local A = kyohud.hud.assault
            assert(A and type(A.mount) == "function", "assault table must exist")
            A:mount(managers.hud)
            A:update(managers.hud, 1.0, 0.05)

            local parent_w, parent_h = RT._root_panel:w(), RT._root_panel:h()
            assert(parent_w == 1920 and parent_h == 1080,
                "test parent must be 1920x1080")

            local scale = kyohud.settings.hud_scale or 1
            local e = math.min(parent_w / 1920, parent_h / 1080) * scale
            assert(math.abs(e - 1) < 0.001, "e must be 1 at 1920x1080 scale=1")

            local tol = 0.5
            local expected = {
                ticker_w = 383 * e, ticker_h = 40 * e,
                right_margin = 40 * e, top = 36 * e,
                gap = 5 * e, plate_status_w = 137 * e,
                title_plate_w = (383 - 137 - 5) * e,
                status_x = (383 - 137) * e,
                title_box_x = 10 * e,
                title_box_w = (383 - 137 - 5 - 22) * e,
                ticker_x = ((383 - 137) + 9) * e,
                ticker_w_inner = (137 - 9 - 7) * e,
                counter_w = 66 * e, counter_gap = 5 * e,
                counter_y = 44 * e, counter_h = 34 * e,
                counter_font = 22 * e, ticker_font = 20 * e,
                icon_size = 24 * e, icon_gap = 6 * e, cell_pad = 10 * e,
                root_w = 383 * e, root_h = 78 * e,
            }
            expected.root_x = parent_w - expected.right_margin - expected.root_w
            expected.root_y = expected.top
            local skew = 0 -- Rectangular fallback must not overlap at the join.
            local cell_skew = 0

            local root = A._root_panel
            assert(math.abs(root:x() - expected.root_x) < tol)
            assert(math.abs(root:y() - expected.root_y) < tol)
            assert(math.abs(root:w() - expected.root_w) < tol)
            assert(math.abs(root:h() - expected.root_h) < tol)
            assert(root:visible() == true)

            local function rect(p)
                return p:x(), p:y(), p:w(), p:h()
            end

            -- Fallback excludes mask overscan. The DDS fixture checks the slanted path.
            local bx, by, bw, bh = rect(A._bg_rect)
            assert(math.abs(bx - 0) < tol and math.abs(by - 0) < tol)
            assert(math.abs(bw - (expected.title_plate_w + skew)) < tol,
                "title plate width must preserve the clear gap, got " .. bw)
            assert(math.abs(bh - expected.ticker_h) < tol)

            bx, by, bw, bh = rect(A._status_bg)
            assert(math.abs(bx - (expected.status_x - skew)) < tol,
                "status plate left bound must preserve the clear gap, got " .. bx)
            assert(math.abs(by - 0) < tol)
            assert(math.abs(bw - (expected.plate_status_w + skew)) < tol,
                "status plate width must preserve the clear gap, got " .. bw)
            assert(math.abs(bh - expected.ticker_h) < tol)

            assert(math.abs(A._ticker_panel:x() - expected.ticker_x) < tol)
            assert(math.abs(A._ticker_panel:y() - 0) < tol)
            assert(math.abs(A._ticker_panel:w() - expected.ticker_w_inner) < tol)
            assert(math.abs(A._ticker_panel:h() - expected.ticker_h) < tol)
            assert(math.abs(A._ticker_panel:alpha() - 1) < 0.001)
            assert(A._ticker_panel:layer() == 1)
            assert(A._ticker_panel._clipping == true,
                "status ticker panel must clip")

            assert(math.abs(A._title_panel:x() - expected.title_box_x) < tol)
            assert(math.abs(A._title_panel:y() - 0) < tol)
            assert(math.abs(A._title_panel:w() - expected.title_box_w) < tol)
            assert(math.abs(A._title_panel:h() - expected.ticker_h) < tol)
            assert(A._title_panel._clipping == true,
                "main title panel must clip")
            assert(math.abs(A._title_panel:alpha() - 1) < 0.001)
            assert(A._title_panel:layer() == 1)

            local status_text = A._ticker_a:text()
            assert(type(status_text) == "string" and status_text ~= "",
                "status lane text must be present")
            assert(A._ticker_b:text() == status_text,
                "fixed status pair must match")
            assert(math.abs(A._ticker_a:font_size() - expected.ticker_font) < tol)
            assert(math.abs(A._ticker_b:font_size() - expected.ticker_font) < tol)
            local sx, sy, sw, sh = rect(A._ticker_a)
            assert(math.abs(sx) < tol and math.abs(sy) < tol)
            assert(math.abs(sw - expected.ticker_w_inner) < tol)
            assert(math.abs(sh - expected.ticker_h) < tol)

            local title_text = A._title_a:text()
            assert(type(title_text) == "string" and title_text ~= "",
                "main title text must be present")
            assert(title_text:find("POLICE ASSAULT IN PROGRESS", 1, true) ~= nil,
                "main title must use the R7 V3 assault title, got " .. title_text)
            assert(title_text:find("///", 1, true) ~= nil,
                "main title ribbon must include the /// separator")
            assert(A._title_b:text() == title_text,
                "title ribbon pair must match")
            assert(A._title_w >= expected.title_box_w,
                "title ribbon run must cover the clipped title box")
            assert(math.abs(A._title_a:w() - A._title_w) < tol)
            assert(math.abs(A._title_a:y()) < tol)
            assert(math.abs(A._title_a:h() - expected.ticker_h) < tol)
            assert(math.abs(A._title_a:x() - A._title_x) < tol)
            assert(math.abs(A._title_b:x() - (A._title_x + A._title_w)) < tol)
            assert(math.abs(A._title_a:font_size() - expected.ticker_font) < tol)

            -- Counter cells and their oblique bounds.
            local hx, hy, hw, hh = rect(A._hostages_bg)
            assert(math.abs(hx - expected.status_x) < tol)
            assert(math.abs(hy - expected.counter_y) < tol)
            assert(math.abs(hh - expected.counter_h) < tol)
            assert(math.abs(hw - (expected.counter_w + cell_skew)) < tol,
                "hostages cell must preserve the clear gap, got " .. hw)

            local cx, cy, cw, ch = rect(A._converted_bg)
            local converted_x = expected.root_w - expected.counter_w
            assert(math.abs(cx - (converted_x - cell_skew)) < tol,
                "converted cell must preserve the clear gap, got " .. cx)
            assert(math.abs(cy - expected.counter_y) < tol)
            assert(math.abs(cw - (expected.counter_w + cell_skew)) < tol)
            assert(math.abs(ch - expected.counter_h) < tol)

            assert(A._hostages_prim:text() == "4",
                "hostages text must be exact 4")
            assert(A._converted_prim:text() == "2",
                "converted text must be exact 2")
            assert(math.abs(A._hostages_prim:font_size() - expected.counter_font) < tol)
            assert(math.abs(A._converted_prim:font_size() - expected.counter_font) < tol)

            local _,_,htw,hth = A._hostages_prim:text_rect()
            local _,_,ctw,cth = A._converted_prim:text_rect()
            local inset = expected.cell_pad + expected.icon_size + expected.icon_gap
            local hpx, hpy, hpw, hph = rect(A._hostages_prim)
            local cpx, cpy, cpw, cph = rect(A._converted_prim)
            assert(math.abs(hpx - (expected.status_x + inset)) < tol)
            assert(math.abs(cpx - (converted_x + inset)) < tol)
            assert(math.abs(hpy - expected.counter_y) < tol
                and math.abs(cpy - expected.counter_y) < tol)
            assert(math.abs(hpw - htw) < tol and math.abs(cpw - ctw) < tol)
            assert(math.abs(hph - expected.counter_h) < tol
                and math.abs(cph - expected.counter_h) < tol)
            assert(hth <= expected.counter_h + tol and cth <= expected.counter_h + tol)

            local icon_y = expected.counter_y
                + math.floor((expected.counter_h - expected.icon_size) / 2)
            local ix, iy, iw, ih = rect(A._hostages_icon)
            assert(math.abs(ix - (expected.status_x + expected.cell_pad)) < tol)
            assert(math.abs(iy - icon_y) < tol)
            assert(math.abs(iw - expected.icon_size) < tol
                and math.abs(ih - expected.icon_size) < tol)
            ix, iy, iw, ih = rect(A._converted_icon)
            assert(math.abs(ix - (converted_x + expected.cell_pad)) < tol)
            assert(math.abs(iy - icon_y) < tol)
            assert(math.abs(iw - expected.icon_size) < tol
                and math.abs(ih - expected.icon_size) < tol)

            local function check_color(label, prim, r, g, b, a)
                local c = prim:color()
                assert(c ~= nil, label .. " must have color")
                assert(math.abs(c.r - r) < 0.01, label .. " r mismatch " .. tostring(c.r))
                assert(math.abs(c.g - g) < 0.01, label .. " g mismatch " .. tostring(c.g))
                assert(math.abs(c.b - b) < 0.01, label .. " b mismatch " .. tostring(c.b))
                assert(math.abs(c.a - a) < 0.02, label .. " a mismatch " .. tostring(c.a))
            end

            local PAL_R, PAL_G, PAL_B = 1, 220 / 255, 69 / 255
            local CELL_R, CELL_G, CELL_B, CELL_A = 16 / 255, 17 / 255, 20 / 255, 237 / 255
            local INK_R, INK_G, INK_B = 19 / 255, 20 / 255, 22 / 255
            local COUNTER = 250 / 255

            check_color("bg_rect", A._bg_rect, PAL_R, PAL_G, PAL_B, 1)
            assert(A._bg_rect:layer() == 0)
            check_color("status_bg", A._status_bg, CELL_R, CELL_G, CELL_B, CELL_A)
            assert(A._status_bg:layer() == 0)

            check_color("ticker_a", A._ticker_a, PAL_R, PAL_G, PAL_B, 1)
            check_color("ticker_b", A._ticker_b, PAL_R, PAL_G, PAL_B, 1)
            assert(A._ticker_a:layer() == 1 and A._ticker_b:layer() == 1)

            check_color("title_a", A._title_a, INK_R, INK_G, INK_B, 1)
            check_color("title_b", A._title_b, INK_R, INK_G, INK_B, 1)
            assert(A._title_a:layer() == 1 and A._title_b:layer() == 1)

            check_color("hostages_bg", A._hostages_bg, CELL_R, CELL_G, CELL_B, CELL_A)
            check_color("converted_bg", A._converted_bg, CELL_R, CELL_G, CELL_B, CELL_A)
            assert(A._hostages_bg:layer() == 1 and A._converted_bg:layer() == 1)

            check_color("hostages_prim", A._hostages_prim, COUNTER, COUNTER, COUNTER, 1)
            check_color("converted_prim", A._converted_prim, COUNTER, COUNTER, COUNTER, 1)
            assert(A._hostages_prim:layer() == 2 and A._converted_prim:layer() == 2)

            assert(A._hostages_icon:texture_name() == "guis/textures/pd2/hud_icon_hostage")
            assert(A._converted_icon:texture_name() == "guis/textures/pd2/skilltree/icons_atlas")
            assert(A._hostages_icon:layer() == 2 and A._converted_icon:layer() == 2)
            check_color("hostages_icon", A._hostages_icon, 1, 1, 1, 1)
            check_color("converted_icon", A._converted_icon, 1, 1, 1, 1)

            assert(A._glyph_prim == nil, "R7 V3 has no owned police badge")
            assert(A:_verify_render(), "R7 V3 render must certify")
        ''')


if __name__ == "__main__":
    unittest.main()
