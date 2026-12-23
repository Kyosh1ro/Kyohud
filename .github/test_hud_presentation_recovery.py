"""Real-chunk presentation recovery and native userdata boundaries."""
import unittest

from test_hud_assault_alerts_presentation import _lua_with_presentation_state
from test_hud_alerts_casing import _lua_with_assault_and_alerts_casing_slice


def runtime(mode, before=""):
    if mode == "assault":
        lua, ok = _lua_with_presentation_state()
    else:
        lua, ok = _lua_with_assault_and_alerts_casing_slice(True)
    assert ok
    lua.globals().presentation_mode = mode
    lua.execute(before)
    lua.execute(r'''
        local rt = kyohud.hud.runtime
        rt:mount(managers.hud)
        if presentation_mode == "assault" then
            subject = kyohud.hud.assault
            root_field = "_root_panel"
        else
            subject = kyohud.hud.alerts
            if presentation_mode == "casing" then
                managers.hud:show_casing(nil)
                root_field = "_casing_root_panel"
            else
                local s = managers.groupai:state()
                s._point_of_no_return_timer = 65.9
                s._point_of_no_return_id = 101
                s._point_of_no_return_tweak_id = "noreturn"
                s._is_inside_point_of_no_return = false
                managers.hud:show_point_of_no_return_timer("noreturn")
                managers.hud:feed_point_of_no_return_timer(65.9, false)
                root_field = "_root_panel"
            end
        end
        rt:update(managers.hud, 1, .05)
        assert(subject:_verify_render(), "positive initial render")
    ''')
    return lua


FIELDS = {
    "assault": ["_root_panel", "_bg_rect", "_status_bg", "_ticker_panel",
                "_ticker_a", "_ticker_b", "_title_panel", "_title_a", "_title_b",
                "_hostages_bg", "_converted_bg", "_hostages_icon",
                "_converted_icon", "_hostages_prim", "_converted_prim"],
    "casing": ["_casing_root_panel", "_casing_ticker_panel", "_casing_a",
               "_casing_b", "_casing_bg"],
    "pnr": ["_root_panel", "_pnr_bg", "_pnr_time_bg", "_pnr_accent", "_timer_prim",
            "_title_prim"],
}
DECORATION = {"assault": "_hostages_bg", "casing": "_casing_bg", "pnr": "_pnr_bg"}
ICON = {"assault": "_converted_icon"}
TEXT = {"assault": "_hostages_prim", "casing": "_casing_a", "pnr": "_timer_prim"}


class GeometryRecoveryTests(unittest.TestCase):
    def test_dead_status_icon_recreated_without_rebuilding_live_root(self):
        for mode, field in ICON.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p, root = subject[field], subject[root_field]
                    p._alive = false
                    assert(not subject:_verify_render(), "dead required icon rejected")
                    kyohud.hud.runtime:update(managers.hud,1.6,.05)
                    kyohud.hud.runtime:update(managers.hud,2.2,.05)
                    assert(subject:_verify_render(), "dead icon recovered")
                    assert(subject[field]~=p and subject[root_field]==root,
                        "only dead primitive recreated")
                ''')

    def test_noop_shape_setter_restores_native_then_recovers(self):
        for mode, field in DECORATION.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p, root = subject[field], subject[root_field]
                    local n, setter = _panel_id, p.set_shape
                    p:set_shape(p:x()+30,p:y(),p:w(),p:h())
                    p.set_shape = function() end
                    kyohud.hud.runtime:update(managers.hud,1.6,.05)
                    assert(not subject:_verify_render(), "no-op setter not certified")
                    assert(not root:visible(), "owned invalid presentation hidden")
                    local owner = presentation_mode=="assault" and "assault" or "alerts"
                    for _,entry in ipairs(kyohud.hud.native_visibility._entries) do
                        assert(entry.owner~=owner, "native intervention released")
                    end
                    p.set_shape = setter
                    kyohud.hud.runtime:update(managers.hud,2.2,.05)
                    assert(subject:_verify_render() and root:visible(), "recovery after setter repair")
                    assert(subject[field]==p and subject[root_field]==root and _panel_id==n,
                        "repair retains primitives without allocation")
                ''')

    def test_style_corruption_and_ordinary_update_recovery(self):
        for mode, field in DECORATION.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p, n = subject[field], _panel_id
                    p:set_color(Color(1,.42,.43,.44))
                    assert(not subject:_verify_render(), "corrupt decoration palette rejected")
                    kyohud.hud.runtime:update(managers.hud,1.6,.05)
                    assert(subject:_verify_render(), "decoration palette repaired")
                    assert(subject[field]==p and _panel_id==n, "same decoration retained")
                ''')

    def test_text_x_only_corruption_rejected(self):
        for mode, field in {"assault":"_hostages_prim", "casing":"_casing_a",
                            "pnr":"_title_prim"}.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p = subject[field]
                    p:set_shape(p:x()+30,p:y(),p:w(),p:h())
                    assert(not subject:_verify_render(), "text X corruption rejected")
                ''')

    def test_same_primitive_geometry_recovery(self):
        for mode, fields in FIELDS.items():
            for field in fields:
                with self.subTest(mode=mode, field=field):
                    lua = runtime(mode)
                    lua.globals().field = field
                    lua.execute(r'''
                        local p, root = subject[field], subject[root_field]
                        assert(p, field .. " required")
                        local n = _panel_id
                        p:set_shape(p:x()+30, p:y()+30, p:w()+30, p:h()+30)
                        assert(not subject:_verify_render(), field .. " corruption rejected")
                        kyohud.hud.runtime:update(managers.hud, 1.6, .05)
                        kyohud.hud.runtime:update(managers.hud, 2.2, .05)
                        assert(subject:_verify_render(), field .. " ordinary-update recovery")
                        assert(subject[field] == p and subject[root_field] == root,
                            "same actual primitive and root retained")
                        assert(_panel_id == n, "no allocations during repair")
                    ''')


class NativeUserdataAcceptanceTests(unittest.TestCase):
    def test_native_bitmap_api_and_converted_atlas_repair(self):
        for mode, field in ICON.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p = subject[field]
                    assert(type(p.texture_name)=="function" and type(p.set_image)=="function")
                    assert(p.texture==nil and p.set_texture==nil and p.texture_rect==nil,
                        "fixture must not invent unsupported Diesel bitmap methods")
                    if presentation_mode=="assault" then
                        local icon, n = subject._converted_icon, _panel_id
                        icon:set_texture_rect(0,0,1,1)
                        kyohud.hud.runtime:update(managers.hud,1.6,.05)
                        -- Inspect fixture setter output, not an invented native getter.
                        local rect = icon._texture_rect
                        assert(rect[1]==384 and rect[2]==512 and rect[3]==64 and rect[4]==64,
                            "bounded sync reapplies the native converted icon atlas crop")
                        assert(subject._converted_icon==icon and _panel_id==n)
                        assert(subject:_verify_render())
                    end
                ''')

    def test_missing_texture_keeps_native_visible(self):
        for mode in FIELDS:
            for throwing in [False, True]:
                with self.subTest(mode=mode, throwing=throwing):
                    if mode=="assault":
                        lua, ok = _lua_with_presentation_state()
                    else:
                        lua, ok = _lua_with_assault_and_alerts_casing_slice(True)
                    self.assertTrue(ok)
                    lua.globals().test_throw = throwing
                    lua.globals().presentation_mode = mode
                    lua.execute(r'''
                        kyohud.settings.enable_assault = (presentation_mode == "assault")
                        _db_calls = 0
                        function Idstring(path) return path end
                        DB = {has=function()
                            _db_calls = _db_calls + 1
                            if test_throw then error("unavailable DB") end
                            return false
                        end}
                        local rt = kyohud.hud.runtime
                        if presentation_mode == "assault" then
                            subject = kyohud.hud.assault
                            root_field = "_root_panel"
                        else
                            subject = kyohud.hud.alerts
                            root_field = presentation_mode == "casing"
                                and "_casing_root_panel" or "_root_panel"
                        end
                        rt:mount(managers.hud)
                        if presentation_mode=="casing" then
                            managers.hud:show_casing(nil)
                        elseif presentation_mode=="pnr" then
                            local s = managers.groupai:state()
                            s._point_of_no_return_timer,s._point_of_no_return_id=65.9,101
                            s._point_of_no_return_tweak_id="noreturn"
                            s._is_inside_point_of_no_return=false
                            managers.hud:show_point_of_no_return_timer("noreturn")
                            managers.hud:feed_point_of_no_return_timer(65.9,false)
                        end
                        rt:update(managers.hud,1,.05)
                        rt:update(managers.hud,1.6,.05)
                        if presentation_mode == "assault" then
                            assert(not subject:_verify_render(),
                                "missing Assault textures must fail closed")
                            assert(subject._root_panel ~= nil
                                and subject._root_panel:visible() == false,
                                "missing Assault textures must hide owned root")
                            local n = 0
                            for _, e in ipairs(kyohud.hud.native_visibility._entries or {}) do
                                if e.owner == "assault" then n = n + 1 end
                            end
                            assert(n == 0,
                                "missing replacement texture cannot mask native Assault HUD")
                        else
                            assert(_db_calls == 0,
                                "R7 V3 alerts have no owned textures and must not probe DB.has")
                            assert(subject:_verify_render(),
                                "R7 V3 alerts must render without bitmap textures")
                            assert(subject._casing_icon == nil and subject._pnr_icon == nil,
                                "R7 V3 alerts must not create owned bitmap icons")
                            local expected = presentation_mode == "casing" and 7 or 8
                            local n = 0
                            for _, e in ipairs(kyohud.hud.native_visibility._entries or {}) do
                                if e.owner == "alerts" then n = n + 1 end
                            end
                            assert(n == expected,
                                "alerts native mask count must be " .. expected
                                .. ", got " .. tostring(n))
                        end
                    ''')

    def test_color_userdata_positive_and_negative(self):
        for mode, field in DECORATION.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p = subject[field]
                    local c = p:color()
                    local channels = {r=c.r, g=c.g, b=c.b, a=c.a}
                    local proxy = newproxy(true)
                    getmetatable(proxy).__index = channels
                    p.color = function() return proxy end
                    assert(subject:_verify_render(), "native Color userdata accepted")
                    channels.r = .42
                    assert(not subject:_verify_render(), "wrong native Color rejected")
                    channels.r = c.r
                    assert(subject:_verify_render(), "native Color restored")
                ''')

    def test_idstring_userdata_positive_and_negative(self):
        for mode, field in ICON.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    function Idstring(path)
                        local proxy = newproxy(true)
                        getmetatable(proxy).__index = {
                            key = function() return "HASH:" .. path end
                        }
                        return proxy
                    end
                    local p = subject[field]
                    local path = p:texture_name()
                    local actual = Idstring(path)
                    p.texture_name = function() return actual end
                    assert(subject:_verify_render(), "native texture Idstring accepted")
                    actual = Idstring("wrong/texture")
                    assert(not subject:_verify_render(), "wrong native texture rejected")
                    actual = Idstring(path)
                    assert(subject:_verify_render(), "native texture restored")
                ''')

    def test_missing_alpha_fails_closed(self):
        for mode, field in TEXT.items():
            with self.subTest(mode=mode):
                lua = runtime(mode)
                lua.globals().field = field
                lua.execute(r'''
                    local p = subject[field]
                    local alpha = p.alpha
                    p.alpha = nil
                    assert(not subject:_verify_render(), "missing alpha readback rejected")
                    p.alpha = alpha
                    assert(subject:_verify_render(), "alpha readback restored")
                ''')


class LayoutScaleMatrixTests(unittest.TestCase):
    def test_scale_matrix(self):
        for mode in FIELDS:
            for w, h in [(1920, 1080), (1280, 720), (1680, 1050)]:
                for scale in [.95, 1, 1.05]:
                    with self.subTest(mode=mode, w=w, h=h, scale=scale):
                        lua = runtime(mode)
                        lua.globals().requested_scale = scale
                        lua.globals().requested_w = w
                        lua.globals().requested_h = h
                        lua.execute(r'''
                            _init_fp._w, _init_fp._h = requested_w, requested_h
                            kyohud.settings.hud_scale = requested_scale
                            local rt = kyohud.hud.runtime
                            rt:rebuild(managers.hud)
                            rt:update(managers.hud, 1.6, .05)
                            local p = subject[root_field]
                            local e = math.min(requested_w/1920, requested_h/1080)*requested_scale
                            local rh = presentation_mode == "casing" and 40 or 78
                            assert(math.abs(p:w()-383*e)<.01, "reference width")
                            assert(math.abs(p:h()-rh*e)<.01, "reference height")
                            assert(math.abs(p:y()-36*e)<.01, "reference top")
                            assert(math.abs(p:x()+p:w()+40*e-requested_w)<.01,
                                "reference right margin")
                            assert(subject:_verify_render(), "scaled render certified")
                        ''')

    def test_long_french_pnr_title(self):
        lua = runtime("pnr", r'''
            local original = managers.localization.text
            function managers.localization:text(key, macros)
                if key == "ky_hud_pnr_outside" then
                    return "POINT DE NON-RETOUR : ÉVACUEZ IMMÉDIATEMENT LA ZONE DANGEREUSE"
                end
                return original(self, key, macros)
            end
        ''')
        lua.execute(r'''
            local title, timer = subject._title_prim, subject._timer_prim
            assert(timer:text()=="01:05", "complete real timer")
            assert(subject._pnr_icon == nil
                and subject._root_panel:child("pnr_status") == nil
                and subject._root_panel:child("pnr_icon") == nil,
                "R7 V3 PNR has no owned status/icon cell")
            local _,_,tw,th = title:text_rect()
            assert(title:text()~="" and tw<=title:w()+.5, "fitted title ink")
            assert(title:x()+title:w()+10 <= timer:x()+.5, "title/timer gap")
            assert(subject:_verify_render(), "long UTF8 title certified")
        ''')


class AlertsNativeIdleSafetyTests(unittest.TestCase):
    """PNR/casing native leaves are restored on idle and passive transitions."""

    def test_pnr_idle_show_hide_and_passive_release_restore_native(self):
        lua, ok = _lua_with_assault_and_alerts_casing_slice(True)
        self.assertTrue(ok, "alerts fixture prerequisite must exist")
        lua.execute(r'''
            kyohud.settings.enable_assault = false
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts
            local nv = kyohud.hud.native_visibility
            local corner = managers.hud._hud_assault_corner
            local function count_alerts()
                local n = 0
                for _, e in ipairs(nv._entries or {}) do
                    if e.owner == "alerts" then n = n + 1 end
                end
                return n
            end
            local function assert_native_restored()
                assert(_na.icon_noreturnbox:visible() == true)
                for _, leaf in ipairs({_na.pnr_bg, _na.pnr_lt, _na.pnr_lb, _na.pnr_rt}) do
                    assert(leaf:visible() == true)
                end
                assert(_na.pnr_rb:visible() == false)
                assert(_na.pnr_text:visible() == true)
                assert(_na.pnr_timer:visible() == true)
                assert(_na.noreturn_bg_box:visible() == true
                    and math.abs(_na.noreturn_bg_box:alpha() - 0.87) < 0.001)
                assert(_na.pnr_third_party:visible() == true
                    and math.abs(_na.pnr_third_party:alpha() - 0.59) < 0.001)
            end
            local function assert_native_masked()
                for _, leaf in ipairs({_na.icon_noreturnbox, _na.pnr_text,
                    _na.pnr_timer, _na.pnr_bg, _na.pnr_lt, _na.pnr_lb,
                    _na.pnr_rt, _na.pnr_rb}) do
                    assert(leaf:visible() == false)
                end
                assert(_na.noreturn_bg_box:visible() == true
                    and math.abs(_na.noreturn_bg_box:alpha() - 0.87) < 0.001)
                assert(_na.pnr_third_party:visible() == true)
            end

            RT:mount(managers.hud)
            assert(_na.pnr_panel:visible() == false)
            assert_native_restored()
            for i = 1, 3 do
                RT:update(managers.hud, 10 + i * 0.1, 0.05)
            end
            assert(AL._root_panel == nil or AL._root_panel:visible() == false,
                "idle PNR must hide owned root")
            assert(count_alerts() == 0, "idle PNR must own no native targets")
            assert_native_restored()

            local s = managers.groupai:state()
            s._point_of_no_return_timer = 65.9
            s._point_of_no_return_id = 101
            s._point_of_no_return_tweak_id = "noreturn"
            s._is_inside_point_of_no_return = false
            managers.hud:show_point_of_no_return_timer("noreturn")
            managers.hud:feed_point_of_no_return_timer(65.9, false)
            RT:update(managers.hud, 11.0, 0.05)
            assert(AL:_verify_render(), "PNR must certify")
            assert(count_alerts() == 8, "PNR must acquire 8 exact leaves")
            assert(_na.pnr_panel:visible() == true)
            assert_native_masked()

            managers.hud:hide_point_of_no_return_timer()
            assert(AL._root_panel == nil or AL._root_panel:visible() == false,
                "PNR owned root hidden on hide event")
            assert(count_alerts() == 0, "PNR hide releases native immediately")
            assert_native_restored()
            assert(_na.pnr_panel:visible() == false)
            for i = 1, 3 do
                RT:update(managers.hud, 12 + i * 0.6, 0.05)
            end
            assert(count_alerts() == 0)
            assert_native_restored()

            managers.hud:show_point_of_no_return_timer("noreturn")
            managers.hud:feed_point_of_no_return_timer(65.9, false)
            RT:update(managers.hud, 15.0, 0.05)
            assert(count_alerts() == 8 and AL:_verify_render())
            corner._point_of_no_return = false
            RT:update(managers.hud, 15.6, 0.05)
            assert(not AL._state.active,
                "PNR active cleared when native source reports false")
            assert(count_alerts() == 0,
                "passive PNR idle transition releases native")
            assert(AL._root_panel == nil or AL._root_panel:visible() == false,
                "passive PNR idle transition hides owned root")
            assert_native_restored()
            for i = 1, 3 do
                RT:update(managers.hud, 16 + i * 0.6, 0.05)
            end
            assert(count_alerts() == 0)
            assert_native_restored()
        ''')

    def test_casing_idle_and_passive_transition_restore_native(self):
        lua, ok = _lua_with_assault_and_alerts_casing_slice(True)
        self.assertTrue(ok, "casing fixture prerequisite must exist")
        lua.execute(r'''
            kyohud.settings.enable_assault = false
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts
            local nv = kyohud.hud.native_visibility
            local corner = managers.hud._hud_assault_corner
            local function count_alerts()
                local n = 0
                for _, e in ipairs(nv._entries or {}) do
                    if e.owner == "alerts" then n = n + 1 end
                end
                return n
            end
            local function assert_native_restored()
                assert(_na.icon_casingbox:visible() == true)
                assert(math.abs(_na.icon_casingbox:alpha() - 0.63) < 0.001)
                for _, leaf in ipairs({_na.cas_bg, _na.cas_lt, _na.cas_lb, _na.cas_rt}) do
                    assert(leaf:visible() == true
                        and math.abs(leaf:alpha() - 0.43) < 0.001)
                end
                assert(_na.cas_rb:visible() == false
                    and math.abs(_na.cas_rb:alpha() - 0.43) < 0.001)
                assert(math.abs(_na.cas_text_panel:alpha() - 0.43) < 0.001)
                assert(_na.casing_bg_box:visible() == true
                    and math.abs(_na.casing_bg_box:alpha() - 0.87) < 0.001)
                assert(_na.decoy_tp:visible() == true
                    and math.abs(_na.decoy_tp:alpha() - 0.55) < 0.001)
                assert(_na.cas_third_party:visible() == true
                    and math.abs(_na.cas_third_party:alpha() - 0.59) < 0.001)
            end
            local function assert_native_masked()
                for _, leaf in ipairs({_na.icon_casingbox, _na.cas_bg,
                    _na.cas_lt, _na.cas_lb, _na.cas_rt, _na.cas_rb}) do
                    assert(leaf:visible() == false)
                end
                assert(math.abs(_na.cas_text_panel:alpha() - 0) < 0.001)
                assert(_na.casing_panel:visible() == true)
                assert(_na.casing_bg_box:visible() == true
                    and math.abs(_na.casing_bg_box:alpha() - 0.87) < 0.001)
                assert(_na.decoy_tp:visible() == true
                    and math.abs(_na.decoy_tp:alpha() - 0.55) < 0.001)
                assert(_na.cas_third_party:visible() == true
                    and math.abs(_na.cas_third_party:alpha() - 0.59) < 0.001)
            end

            RT:mount(managers.hud)
            assert(_na.casing_panel:visible() == false)
            assert_native_restored()
            for i = 1, 3 do
                RT:update(managers.hud, 10 + i * 0.1, 0.05)
            end
            assert(AL._casing_root_panel == nil
                or AL._casing_root_panel:visible() == false,
                "idle casing must hide owned root")
            assert(count_alerts() == 0, "idle casing must own no native targets")
            assert_native_restored()

            managers.hud:show_casing(nil)
            RT:update(managers.hud, 10.2, 0.05)
            assert(AL:_verify_render(), "casing must certify")
            assert(count_alerts() == 7, "casing must acquire 7 exact leaves")
            assert(AL._casing_root_panel:visible() == true)
            assert(_na.casing_panel:visible() == true)
            assert_native_masked()

            corner._casing = false
            RT:update(managers.hud, 10.8, 0.05)
            assert(AL._casing_active == false and AL._casing_mode == nil,
                "passive casing idle transition clears captured mode")
            assert(count_alerts() == 0,
                "passive casing idle transition releases native")
            assert(AL._casing_root_panel == nil
                or AL._casing_root_panel:visible() == false,
                "passive casing idle transition hides owned root")
            assert(_na.casing_panel:visible() == true,
                "native casing parent remains untouched")
            assert_native_restored()
            for i = 1, 3 do
                RT:update(managers.hud, 11 + i * 0.6, 0.05)
            end
            assert(count_alerts() == 0)
            assert_native_restored()
        ''')


if __name__ == "__main__":
    unittest.main()