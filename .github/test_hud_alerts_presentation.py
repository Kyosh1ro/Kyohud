"""R7 V3 -- hud/alerts.lua presentation for casing and PNR.

R7 V3 reference at 1920x1080 scale=1 (e=1):
  Casing (recon / civilian): full-width dark plate 383x40 (#101114 @ 0.93),
    no lateral icon cell, cyan scrolling ticker (#9EDBEB) with "   ///   "
    separator, speed 43 e/s.
  PNR: title + timer only, no inside/outside label and no icon cell.
    Left coloured plate 383*215/357 wide in #FF756A with dark title
    (#131416), 20e centered, fitted to the inner width; right dark plate
    (#101114 @ 0.93) with timer in #FF756A, 24e centered.
"""
import unittest

from test_hud_alerts_casing import _lua_with_assault_and_alerts_casing_slice

LUA_SHARED_HELPERS = r'''
    local TOL = 0.5

    local function al_is_finite(v)
        if type(v) ~= "number" then return false end
        if v ~= v then return false end
        if v == math.huge or v == -math.huge then return false end
        return true
    end

    local function assert_rect(label, prim, ex, ey, ew, eh)
        assert(type(prim) == "table", label .. " must exist as table")
        assert(math.abs(prim:x() - ex) < TOL,
            label .. " x expected " .. ex .. " got " .. tostring(prim:x()))
        assert(math.abs(prim:y() - ey) < TOL,
            label .. " y expected " .. ey .. " got " .. tostring(prim:y()))
        assert(math.abs(prim:w() - ew) < TOL,
            label .. " w expected " .. ew .. " got " .. tostring(prim:w()))
        assert(math.abs(prim:h() - eh) < TOL,
            label .. " h expected " .. eh .. " got " .. tostring(prim:h()))
    end

    local function assert_color(label, prim, er, eg, eb, ea)
        local c = prim._color
        assert(c ~= nil, label .. " must have _color")
        assert(math.abs(c.r - er) < 0.01,
            label .. " r expected " .. er .. " got " .. tostring(c.r))
        assert(math.abs(c.g - eg) < 0.01,
            label .. " g expected " .. eg .. " got " .. tostring(c.g))
        assert(math.abs(c.b - eb) < 0.01,
            label .. " b expected " .. eb .. " got " .. tostring(c.b))
        if ea ~= nil then
            assert(math.abs(c.a - ea) < 0.02,
                label .. " a expected " .. ea .. " got " .. tostring(c.a))
        end
    end

    local function snap_rect(p)
        return {x=p:x(), y=p:y(), w=p:w(), h=p:h()}
    end

    local function corrupt_restore_x(label, prim, verify_fn)
        local s = snap_rect(prim)
        prim:set_shape(s.x + 30, s.y, s.w, s.h)
        assert(not verify_fn(),
            label .. " corrupt x+30 must fail _verify_render")
        prim:set_shape(s.x, s.y, s.w, s.h)
        assert(verify_fn(),
            label .. " restore x must pass _verify_render")
    end

    local function pnr_plate_geometry(root_w, h, es, font_size)
        local left_w = root_w * 215 / 357
        local gap = root_w * 5 / 357
        local right_x = left_w + gap
        local right_w = root_w - right_x
        return {
            left_w = left_w,
            right_x = right_x,
            right_w = right_w,
            left = {x=0, y=0, w=left_w, h=h},
            right = {x=right_x, y=0, w=right_w, h=h},
            title = {x=10*es, y=0, w=left_w-22*es, h=h},
            timer = {x=right_x+9*es, y=0, w=right_w-16*es, h=h},
            title_font = font_size,
            timer_font = math.max(12, math.floor(24*es)),
        }
    end

    local DARK_R = 0x10 / 255
    local DARK_G = 0x11 / 255
    local DARK_B = 0x14 / 255
    local DARK_A = 0xED / 255
    local PNR_R = 1
    local PNR_G = 0x75 / 255
    local PNR_B = 0x6A / 255
    local CASING_R = 0x9E / 255
    local CASING_G = 0xDB / 255
    local CASING_B = 0xEB / 255
    local INK_R = 0x13 / 255
    local INK_G = 0x14 / 255
    local INK_B = 0x16 / 255
'''


def _fresh_lua():
    lua, ok = _lua_with_assault_and_alerts_casing_slice(True)
    return lua, ok


class CasingR7PresentationTests(unittest.TestCase):
    """Casing R7: full-width dark plate, no icon, cyan scrolling ticker."""

    def test_casing_r7_geometry_primitives_and_corruption(self):
        lua, ok = _fresh_lua()
        self.assertTrue(ok, "assault.lua fixture prerequisite must exist")
        lua.execute(LUA_SHARED_HELPERS + r'''
            kyohud.settings.enable_alerts = true
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts

            RT:mount(managers.hud)
            managers.hud:show_casing(nil)
            RT:update(managers.hud, 1.0, 0.05)

            local pw = RT._root_panel:w()

            assert_rect("casing_root", AL._casing_root_panel,
                pw - 40 - 383, 36, 383, 40)
            assert(AL._casing_root_panel:visible() == true,
                "casing_root must be visible")

            assert(AL._casing_ticker_panel._clipping == true,
                "ticker_panel must have clipping=true")
            assert_rect("ticker_panel", AL._casing_ticker_panel, 0, 0, 383, 40)

            assert_rect("_casing_bg", AL._casing_bg, 0, 0, 383, 40)
            assert_color("_casing_bg", AL._casing_bg,
                DARK_R, DARK_G, DARK_B, DARK_A)

            assert(AL._casing_icon == nil,
                "R7 casing must not create a lateral icon bitmap")
            assert(AL._casing_root_panel:child("kyohud_casing_icon") == nil,
                "R7 casing root must not expose an icon child")

            local a_text = AL._casing_a:text()
            assert(a_text == "CASING MODE   ///   ",
                "normal casing ticker must include the /// separator, got " .. tostring(a_text))
            assert_color("casing_a", AL._casing_a,
                CASING_R, CASING_G, CASING_B, 1)

            assert(AL:_verify_render() == true,
                "R7 _verify_render must be true for casing")

            corrupt_restore_x("_casing_bg", AL._casing_bg, function()
                return AL:_verify_render()
            end)

            local ax0, bx0 = AL._casing_a:x(), AL._casing_b:x()
            local id_a, id_b = AL._casing_a, AL._casing_b
            RT:update(managers.hud, 1.05, 0.05)
            local moved = ax0 - AL._casing_a:x()
            assert(moved > 0, "ticker_a must move left after tick")
            assert(math.abs(moved - 43 * 0.05) < 0.05,
                "ticker speed must be 43e/s, got " .. tostring(moved / 0.05))
            assert(math.abs((bx0 - AL._casing_b:x()) - moved) < 0.01,
                "ticker_b must follow ticker_a")
            assert(rawequal(id_a, AL._casing_a) and rawequal(id_b, AL._casing_b),
                "ticker identities preserved")

            managers.hud:show_casing("civilian")
            RT:update(managers.hud, 1.10, 0.05)
            assert(AL._casing_a:text() == "CIVILIAN MODE   ///   ",
                "civilian text must include separator, got " .. tostring(AL._casing_a:text()))
            assert(AL:_verify_render() == true,
                "R7 casing render must verify after civilian switch")

            assert(kyohud.killstreak == _sentinel_before,
                "combat sentinel preserved")
        ''')


class PnrR7PresentationTests(unittest.TestCase):
    """PNR R7: title + timer only, two plates, no status/icon."""

    def test_pnr_r7_geometry_primitives_and_corruption(self):
        lua, ok = _fresh_lua()
        self.assertTrue(ok, "assault.lua fixture prerequisite must exist")
        lua.execute(LUA_SHARED_HELPERS + r'''
            kyohud.settings.enable_alerts = true
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts
            local nv = kyohud.hud.native_visibility
            local state = managers.groupai:state()

            RT:mount(managers.hud)
            state._point_of_no_return_timer = 65.9
            state._point_of_no_return_id = 101
            state._point_of_no_return_tweak_id = "noreturn"
            state._is_inside_point_of_no_return = false
            managers.hud:show_point_of_no_return_timer("noreturn")
            managers.hud:feed_point_of_no_return_timer(65.9, false)
            RT:update(managers.hud, 1.0, 0.05)

            local pw = RT._root_panel:w()
            local pnr = pnr_plate_geometry(383, 40, 1, 20)

            assert_rect("pnr_root", AL._root_panel,
                pw - 40 - 383, 36, 383, 78)
            assert(AL._root_panel:visible() == true,
                "pnr_root must be visible")

            assert_rect("_pnr_bg", AL._pnr_bg,
                pnr.left.x, pnr.left.y, pnr.left.w, pnr.left.h)
            assert_color("_pnr_bg", AL._pnr_bg, PNR_R, PNR_G, PNR_B, 1)

            assert_rect("_pnr_time_bg", AL._pnr_time_bg,
                pnr.right.x, pnr.right.y, pnr.right.w, pnr.right.h)
            assert_color("_pnr_time_bg", AL._pnr_time_bg,
                DARK_R, DARK_G, DARK_B, DARK_A)

            local pnr_timer = AL._root_panel:child("pnr_timer")
            local pnr_title = AL._root_panel:child("pnr_title")
            assert(type(pnr_timer) == "table", "pnr_timer must exist")
            assert(type(pnr_title) == "table", "pnr_title must exist")
            assert(AL._root_panel:child("pnr_status") == nil,
                "R7 PNR must not create inside/outside status text")
            assert(AL._root_panel:child("pnr_status_bg") == nil,
                "R7 PNR must not create status background")
            assert(AL._root_panel:child("pnr_icon") == nil,
                "R7 PNR must not create lateral icon bitmap")
            assert(AL._pnr_icon == nil and AL._status_prim == nil
                and AL._pnr_status_bg == nil,
                "R7 PNR status/icon fields must stay nil")

            assert(pnr_timer:text() == "01:05",
                "timer text must be 01:05, got " .. tostring(pnr_timer:text()))
            assert_rect("pnr_timer", pnr_timer,
                pnr.timer.x, pnr.timer.y, pnr.timer.w, pnr.timer.h)
            assert(math.abs(pnr_timer:font_size() - pnr.timer_font) < TOL,
                "timer font must be 24e, got " .. tostring(pnr_timer:font_size()))
            assert_color("pnr_timer", pnr_timer, PNR_R, PNR_G, PNR_B, 1)

            assert_rect("pnr_title", pnr_title,
                pnr.title.x, pnr.title.y, pnr.title.w, pnr.title.h)
            assert(math.abs(pnr_title:font_size() - pnr.title_font) < TOL,
                "title font must be 20e, got " .. tostring(pnr_title:font_size()))
            assert_color("pnr_title", pnr_title, INK_R, INK_G, INK_B, 1)
            local title_text = pnr_title:text()
            assert(type(title_text) == "string" and #title_text > 0
                and not title_text:find("^LOC:"),
                "pnr_title must be resolved, got " .. tostring(title_text))
            local ok_tr, _, _, t_ink_w, _ = pcall(function() return pnr_title:text_rect() end)
            assert(ok_tr and al_is_finite(t_ink_w) and t_ink_w <= pnr.title.w + TOL,
                "title measured ink must fit title plate")
            local ok_tm, _, _, tm_ink_w, _ = pcall(function() return pnr_timer:text_rect() end)
            assert(ok_tm and al_is_finite(tm_ink_w) and tm_ink_w <= pnr.timer.w + TOL,
                "timer measured ink must fit timer plate")

            assert(AL:_verify_render() == true,
                "R7 _verify_render must be true for PNR")

            corrupt_restore_x("_pnr_bg", AL._pnr_bg, function()
                return AL:_verify_render()
            end)
            corrupt_restore_x("_pnr_time_bg", AL._pnr_time_bg, function()
                return AL:_verify_render()
            end)

            state._point_of_no_return_timer = 65.1
            state._is_inside_point_of_no_return = true
            managers.hud:feed_point_of_no_return_timer(65.1, true)
            RT:update(managers.hud, 1.05, 0.05)
            assert(pnr_timer:text() == "01:05",
                "timer must remain 01:05 after inside feed")
            assert(AL._root_panel:child("pnr_status") == nil,
                "inside feed must not create status text")
            assert(AL:_verify_render() == true,
                "render must verify after inside feed")

            local alerts_nv = 0
            for _, ent in ipairs(nv._entries or {}) do
                if ent.owner == "alerts" then alerts_nv = alerts_nv + 1 end
            end
            assert(alerts_nv == 8,
                "expected 8 alerts NV records, got " .. tostring(alerts_nv))

            assert(kyohud.killstreak == _sentinel_before,
                "combat sentinel preserved")
        ''')

    def test_pnr_r7_long_french_title_is_fitted(self):
        lua, ok = _fresh_lua()
        self.assertTrue(ok, "assault.lua fixture prerequisite must exist")
        lua.execute(LUA_SHARED_HELPERS + r'''
            kyohud.settings.enable_alerts = true
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts
            local state = managers.groupai:state()
            local original = managers.localization.text
            function managers.localization:text(key, macros)
                if key == "ky_hud_pnr_title" then
                    return "POINT DE NON-RETOUR : EVACUEZ IMMEDIATEMENT LA ZONE DANGEREUSE"
                end
                return original(self, key, macros)
            end

            RT:mount(managers.hud)
            state._point_of_no_return_timer = 65.9
            state._point_of_no_return_id = 101
            state._point_of_no_return_tweak_id = "noreturn"
            state._is_inside_point_of_no_return = false
            managers.hud:show_point_of_no_return_timer("noreturn")
            managers.hud:feed_point_of_no_return_timer(65.9, false)
            RT:update(managers.hud, 1.0, 0.05)

            local title = AL._title_prim
            local text = title:text()
            assert(type(text) == "string" and text ~= ""
                and not text:find("^LOC:"), "title must resolve")
            assert(text ~= "POINT DE NON-RETOUR : EVACUEZ IMMEDIATEMENT LA ZONE DANGEREUSE",
                "long title must be fitted/truncated")
            assert(text:sub(-3) == "...", "long title must end with ellipsis")
            local _, _, tw = title:text_rect()
            assert(tw <= title:w() + TOL, "fitted title ink must stay in its plate")
            assert(AL:_verify_render() == true, "long title render must certify")
        ''')

    def test_pnr_r7_scale_matrix(self):
        lua, ok = _fresh_lua()
        self.assertTrue(ok, "assault.lua fixture prerequisite must exist")
        lua.execute(LUA_SHARED_HELPERS + r'''
            kyohud.settings.enable_alerts = true
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts
            local state = managers.groupai:state()
            local corners = {
                {w=1280, h=720}, {w=1920, h=1080}, {w=2560, h=1080},
            }
            local scales = {0.95, 1, 1.05}
            for _, dim in ipairs(corners) do
                for _, scale in ipairs(scales) do
                    _init_fp._w, _init_fp._h = dim.w, dim.h
                    kyohud.settings.hud_scale = scale
                    RT:rebuild(managers.hud)
                    state._point_of_no_return_timer = 65.9
                    state._point_of_no_return_id = 101
                    state._point_of_no_return_tweak_id = "noreturn"
                    state._is_inside_point_of_no_return = false
                    managers.hud:show_point_of_no_return_timer("noreturn")
                    managers.hud:feed_point_of_no_return_timer(65.9, false)
                    RT:update(managers.hud, 1.0, 0.05)
                    local e = math.min(dim.w/1920, dim.h/1080) * scale
                    local pnr = pnr_plate_geometry(383*e, 40*e, e,
                        math.max(12, math.floor(20*e)))
                    assert(math.abs(AL._root_panel:w() - 383*e) < 0.05,
                        "root scaled width")
                    assert(math.abs(AL._root_panel:h() - 78*e) < 0.05,
                        "root scaled height")
                    assert(math.abs(AL._pnr_bg:w() - pnr.left.w) < 0.05,
                        "left plate scaled width")
                    assert(math.abs(AL._pnr_time_bg:x() - pnr.right.x) < 0.05,
                        "right plate scaled x")
                    assert(math.abs(AL._pnr_time_bg:w() - pnr.right.w) < 0.05,
                        "right plate scaled width")
                    assert(math.abs(AL._title_prim:w() - pnr.title.w) < 0.05,
                        "title box scaled width")
                    assert(math.abs(AL._timer_prim:x() - pnr.timer.x) < 0.05,
                        "timer box scaled x")
                    assert(math.abs(AL._timer_prim:font_size() - pnr.timer_font) < 0.01,
                        "timer font scaled")
                    assert(AL:_verify_render() == true,
                        "scaled render must verify")
                end
            end
        ''')


class AlertsProbeTests(unittest.TestCase):
    """Opt-in bounded probes stay silent unless the runtime capture is active."""

    def test_probes_are_opt_in_bounded_and_reset_off_capture(self):
        lua, ok = _fresh_lua()
        self.assertTrue(ok, "assault.lua fixture prerequisite must exist")
        lua.execute(LUA_SHARED_HELPERS + r'''
            kyohud.settings.enable_alerts = true
            local RT = kyohud.hud.runtime
            local AL = kyohud.hud.alerts
            local state = managers.groupai:state()

            RT:mount(managers.hud)
            state._point_of_no_return_timer = 65.9
            state._point_of_no_return_id = 101
            state._point_of_no_return_tweak_id = "noreturn"
            state._is_inside_point_of_no_return = false
            managers.hud:show_point_of_no_return_timer("noreturn")
            managers.hud:feed_point_of_no_return_timer(65.9, false)
            RT:update(managers.hud, 1.0, 0.05)

            assert(AL._probe == nil,
                "no probe state may be allocated outside an active capture")

            local log_calls = 0
            local saved_log = log
            log = function() log_calls = log_calls + 1 end

            local probe = {active=true, done=false, phases={}}
            RT._residual_probe = probe
            AL._probe = nil
            AL:_sync_primitives()
            assert(AL._probe ~= nil,
                "active capture must collect bounded alert probes")
            local sync = AL._probe.phases.alerts_pnr_sync
            assert(sync and sync.count == 1,
                "alerts_pnr_sync must be recorded once")
            assert(al_is_finite(sync.sum) and sync.sum >= 0
                and al_is_finite(sync.max) and sync.max >= 0,
                "probe aggregates must stay finite and non-negative")

            assert(AL:_verify_render() == true, "render verifies")
            local verify = AL._probe.phases.alerts_verify_pnr
            assert(verify and verify.count == 1,
                "alerts_verify_pnr must be recorded once")

            AL:_sync_casing_primitives()
            local casing_sync = AL._probe.phases.alerts_casing_sync
            assert(casing_sync and casing_sync.count == 1,
                "alerts_casing_sync must be recorded even without a casing panel")

            for i = 1, 320 do AL:_sync_primitives() end
            local total = 0
            for _, ph in pairs(AL._probe.phases) do total = total + ph.count end
            assert(total <= 240,
                "probe sample volume must be bounded, got " .. tostring(total))
            local capped = total

            probe.active = false
            AL:_sync_primitives()
            local after_off = 0
            for _, ph in pairs(AL._probe.phases) do after_off = after_off + ph.count end
            assert(after_off == capped,
                "inactive capture must not record further samples")

            probe.active = true
            probe.done = true
            AL:_sync_primitives()
            local after_done = 0
            for _, ph in pairs(AL._probe.phases) do after_done = after_done + ph.count end
            assert(after_done == capped,
                "finished capture must not record further samples")

            assert(log_calls == 0, "probes must never log")
            RT._residual_probe = nil
            log = saved_log
        ''')


if __name__ == "__main__":
    unittest.main()
