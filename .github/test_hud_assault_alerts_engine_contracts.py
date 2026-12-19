"""Engine contract: callable TABLE Idstring ACCEPTED, float32 readback tolerance.

R7 V3: Assault still owns bitmap icons and must probe DB.has through an
Idstring callable table. Alerts casing/PNR no longer create owned bitmaps:
their certified replacements must not probe DB.has or expose icon fields.
Casing tiny-width getter tolerance and dual-channel alpha contracts remain.
"""
import unittest

from test_hud_presentation_recovery import runtime as _rt
from test_hud_assault_render import _lua_with_assault_state
from test_hud_alerts_casing import _lua_with_assault_and_alerts_casing_slice


class CallableTableIdstringAcceptedTests(unittest.TestCase):
    """callable TABLE Idstring accepted for Assault; alerts own no bitmap."""

    def test_callable_table_idstring_accepted_all_modes(self):
        before = r'''
            _db_calls = 0
            -- Isolate alert modes from Assault's own bitmap probes.
            kyohud.settings.enable_assault = (presentation_mode == "assault")
            if Idstring == nil then Idstring = function(path) return path end end
            local _saved_Idstring = Idstring
            Idstring = setmetatable({}, {
                __call = function(_, path) return _saved_Idstring(path) end
            })
            assert(type(Idstring) == "table",
                "Idstring must be table, got " .. type(Idstring))
            DB = {has = function(self, kind, path)
                _db_calls = _db_calls + 1
                return true
            end}
        '''
        for mode in ("assault", "casing", "pnr"):
            with self.subTest(mode=mode):
                lua = _rt(mode, before)
                lua.execute(r'''
                    assert(subject:_verify_render(),
                        "callable table Idstring: _verify_render must be true (desired GREEN)")
                    local saved_root = subject[root_field]
                    local pid = _panel_id
                    if presentation_mode == "assault" then
                        assert(_db_calls > 0,
                            "Assault bitmap textures must probe DB.has, got 0")
                        assert(subject._hostages_icon ~= nil
                            and subject._converted_icon ~= nil,
                            "Assault R7 V3 bitmap counter icons must exist")
                        assert(subject._glyph_prim == nil,
                            "Assault R7 V3 must not own a police badge glyph")
                    else
                        assert(_db_calls == 0,
                            "R7 V3 alerts use no owned bitmap textures, got DB.has probes="
                            .. tostring(_db_calls))
                        assert(subject._casing_icon == nil and subject._pnr_icon == nil,
                            "R7 V3 alerts must not create owned bitmap icons")
                    end
                    kyohud.hud.runtime:update(managers.hud, 1.6, 0.05)
                    kyohud.hud.runtime:update(managers.hud, 2.2, 0.05)
                    assert(subject[root_field] == saved_root,
                        "root identity preserved across updates")
                    assert(_panel_id == pid, "no allocations across updates")
                    assert(subject:_verify_render(),
                        "still verified after ordinary updates")
                ''')


class CasingTinyWidthGetterDeviationTests(unittest.TestCase):
    """casing tiny width deviation via getter replacement, not setter mutation."""

    def test_casing_tiny_width_deviation_accepted(self):
        lua = _rt("casing")
        lua.execute(r'''
            local AL = kyohud.hud.alerts
            local tp = AL._casing_ticker_panel
            local saved_w = tp.w
            tp.w = function(self) return saved_w(self) - 0.00000666863471 end
            assert(subject:_verify_render(),
                "tiny getter deviation must certify (desired GREEN)")
            local saved_root = subject[root_field]
            local saved_tp = tp
            local pid = _panel_id
            kyohud.hud.runtime:update(managers.hud, 1.6, 0.05)
            kyohud.hud.runtime:update(managers.hud, 2.2, 0.05)
            assert(subject:_verify_render(), "still verified after updates")
            assert(subject[root_field] == saved_root, "root identity preserved")
            assert(AL._casing_ticker_panel == saved_tp, "ticker identity preserved")
            assert(_panel_id == pid, "no allocations")
            tp.w = saved_w
        ''')


class CasingInvalidGeometryMatrixTests(unittest.TestCase):
    """casing invalid geometry matrix x,y,w,h each +0.6, NaN, infinity rejected."""

    def test_casing_invalid_geometry_matrix(self):
        lua = _rt("casing")
        lua.execute(r'''
            local AL = kyohud.hud.alerts
            local tp = AL._casing_ticker_panel
            local fields = {"x", "y", "w", "h"}
            for _, f in ipairs(fields) do
                local saved = tp[f]
                tp[f] = function(self) return saved(self) + 0.6 end
                assert(not subject:_verify_render(),
                    f .. " +0.6 must be rejected")
                tp[f] = saved
                assert(subject:_verify_render(), f .. " restored")

                tp[f] = function(self) return 0/0 end
                assert(not subject:_verify_render(), f .. " NaN must be rejected")
                tp[f] = saved

                tp[f] = function(self) return math.huge end
                assert(not subject:_verify_render(), f .. " infinity must be rejected")
                tp[f] = saved
                assert(subject:_verify_render(), f .. " restored after infinity")
            end
            local orig_alpha = tp.alpha
            tp.alpha = function() return 0.3 end
            assert(not subject:_verify_render(), "alpha mismatch rejected")
            tp.alpha = orig_alpha
            assert(subject:_verify_render(), "alpha restored")

            local orig_layer = tp.layer
            tp.layer = function(self) return orig_layer(self) + 99 end
            assert(not subject:_verify_render(), "layer mismatch rejected")
            tp.layer = orig_layer
            assert(subject:_verify_render(), "layer restored")

            local orig_parent = tp.parent
            local fake = _make_panel_extended("fake_casing_parent")
            tp.parent = function() return fake end
            assert(not subject:_verify_render(), "parent mismatch rejected")
            tp.parent = orig_parent
            assert(subject:_verify_render(), "parent restored")
        ''')


class DoubleAlphaApplicationContractTests(unittest.TestCase):
    """Dual-channel alpha: tint*primitive product, independent setters."""

    def test_casing_pnr_double_alpha_contract(self):
        """R7 V3: certify effective alpha DARK_A and recover through ordinary updates.

        Fixture exposes defect: tint_alpha from opts.color.a (not opts.alpha),
        set_color preserves c.a as _tint_alpha. Production must set opaque tint
        then local alpha so effective color().a equals local alpha DARK_A.
        """
        desired = 0xED / 255
        for mode, desired_effective_a in [("casing", desired), ("pnr", desired)]:
            with self.subTest(mode=mode, desired=desired_effective_a):
                before = r'''
                    _dual_color_calls = 0
                    _dual_alpha_calls = 0
                    local original_factory = _make_panel_extended
                    function _make_panel_extended(name)
                        local p = original_factory(name)
                        local original_rect = p.rect
                        function p:rect(opts)
                            local ch = original_rect(self, opts)
                            if opts and (opts.name == "kyohud_casing_bg" or opts.name == "pnr_time_bg") then
                                local tint_r = 1
                                local tint_g = 1
                                local tint_b = 1
                                if opts.color then
                                    tint_r = opts.color.r
                                    tint_g = opts.color.g
                                    tint_b = opts.color.b
                                end
                                local tint_a = (opts.color and opts.color.a) or 1
                                local prim_a = 1
                                if opts.alpha ~= nil then
                                    prim_a = opts.alpha
                                end
                                ch._tint = {r=tint_r, g=tint_g, b=tint_b}
                                ch._tint_alpha = tint_a
                                ch._primitive_alpha = prim_a
                                function ch:color()
                                    local eff_a = self._tint_alpha * self._primitive_alpha
                                    return {r=self._tint.r, g=self._tint.g, b=self._tint.b, a=eff_a,
                                            [1]=self._tint.r, [2]=self._tint.g, [3]=self._tint.b, [4]=eff_a}
                                end
                                function ch:alpha()
                                    return self._primitive_alpha
                                end
                                function ch:set_color(c)
                                    _dual_color_calls = _dual_color_calls + 1
                                    if c then
                                        self._tint_alpha = c.a
                                        self._tint = {r=c.r, g=c.g, b=c.b}
                                    end
                                end
                                function ch:set_alpha(a)
                                    _dual_alpha_calls = _dual_alpha_calls + 1
                                    self._primitive_alpha = a
                                end
                            end
                            return ch
                        end
                        return p
                    end
                '''
                lua = _rt(mode, before)
                lua.globals().desired_effective = desired_effective_a
                lua.execute(r'''
                    local bg_field = presentation_mode == "casing" and "_casing_bg" or "_pnr_time_bg"
                    local bg = subject[bg_field]
                    local root = subject[root_field]
                    local n = _panel_id

                    local c1 = _dual_color_calls
                    local a1 = _dual_alpha_calls

                    assert(subject:_verify_render(), "initial positive certification")

                    local ec = bg:color().a
                    local pa = bg:alpha()
                    local ta = bg._tint_alpha
                    assert(math.abs(ec - desired_effective) < 0.001,
                        "effective color().a must be " .. desired_effective .. " got " .. ec)
                    assert(math.abs(pa - desired_effective) < 0.001,
                        "alpha() must be " .. desired_effective .. " got " .. pa)
                    assert(math.abs(ta - 1.0) < 0.001,
                        "tint_alpha must be 1 after sync, got " .. ta)

                    kyohud.hud.runtime:update(managers.hud, 1.6, 0.05)
                    kyohud.hud.runtime:update(managers.hud, 2.2, 0.05)

                    local c2 = _dual_color_calls
                    local a2 = _dual_alpha_calls
                    assert(c2 == c1, "set_color not repeated once stable")
                    assert(a2 == a1, "set_alpha not repeated once stable")

                    assert(subject[bg_field] == bg, "same bg identity")
                    assert(subject[root_field] == root, "same root identity")
                    assert(_panel_id == n, "no allocations")

                    bg:set_color(Color(1, 0.42, 0.43, 0.44))
                    assert(not subject:_verify_render(), "corrupt RGB rejected")
                    kyohud.hud.runtime:update(managers.hud, 2.8, 0.05)
                    assert(subject:_verify_render(), "RGB recovered through production")
                    assert(subject[bg_field] == bg, "bg identity preserved after RGB recovery")

                    bg:set_alpha(0.3)
                    assert(not subject:_verify_render(), "corrupt primitive alpha rejected")
                    kyohud.hud.runtime:update(managers.hud, 3.4, 0.05)
                    assert(subject:_verify_render(), "primitive alpha recovered through production")
                    assert(subject[bg_field] == bg, "bg identity preserved after alpha recovery")
                ''')


class IdleHostageAlertsBoundaryTests(unittest.TestCase):
    """Targeted idle-hostage native bounds and alert preemption release."""

    def test_native_idle_hostage_acquires_exactly_seven_targets(self):
        lua, ok = _lua_with_assault_state(
            assault_mode=False, assault_number=0, hostages=4)
        self.assertTrue(ok, "assault fixture prerequisite must exist")
        lua.execute(r'''
            local RT = kyohud.hud.runtime
            local A = kyohud.hud.assault
            local nv = kyohud.hud.native_visibility
            _na.num_hostages:set_text(tostring(managers.groupai:state():hostage_count()))
            assert(_na.hostages_panel:visible() == true
                and _na.num_hostages:visible() == true,
                "prerequisite: visible vanilla hostage panel")
            RT:mount(managers.hud)
            A:update(managers.hud, 10, 0.05)
            assert(not A._state.presenting, "idle must not present assault")
            assert(A._root_panel == nil or A._root_panel:visible() == false,
                "idle must hide assault root")

            local owned = A._idle_hostages
            assert(owned and owned._root_panel and owned._root_panel:visible() == true,
                "owned idle hostage counter must be visible")
            assert(owned._hostages_icon:visible() == true)
            assert(owned._hostages_prim:visible() == true
                and owned._hostages_prim:text() == "4")
            assert(owned._hostages_bg:visible() == true)
            assert(owned._converted_prim == nil,
                "idle hostage counter must not synthesize converted total")

            local leaves = {
                _na.num_hostages,
                _na.hostages_icon,
                _na.h_bg, _na.h_lt, _na.h_lb, _na.h_rt, _na.h_rb,
            }
            for i, leaf in ipairs(leaves) do
                assert(leaf:visible() == false,
                    "exact idle hostage leaf #" .. tostring(i) .. " must be masked")
            end
            local count = 0
            for _, e in ipairs(nv._entries or {}) do
                if e.owner == "assault" then count = count + 1 end
            end
            assert(count == 7,
                "visible vanilla idle hostages must acquire exactly 7 targets, got "
                .. tostring(count))
            assert(_na.hostages_panel:visible() == true
                and _na.hostages_bg_box:visible() == true,
                "native hostage parents stay untouched")

            -- Blocked idle (native PNR flag) must not acquire or show idle.
            _na.num_hostages:set_visible(true)
            _na.hostages_icon:set_visible(true)
            managers.hud._hud_assault_corner._point_of_no_return = true
            A:update(managers.hud, 10.1, 0.05)
            local blocked = 0
            for _, e in ipairs(nv._entries or {}) do
                if e.owner == "assault" then blocked = blocked + 1 end
            end
            assert(blocked == 0, "blocked idle must not hold native targets")
            assert(owned._root_panel:visible() == false,
                "blocked idle must hide owned counter")
            assert(_na.num_hostages:visible() == true,
                "blocked idle must restore native hostage text")
        ''')

    def test_alert_preemption_hides_idle_hostages_immediately(self):
        for enable_alerts in (False, True):
            with self.subTest(enable_alerts=enable_alerts):
                lua, ok = _lua_with_assault_and_alerts_casing_slice(enable_alerts)
                self.assertTrue(ok, "alerts fixture prerequisite must exist")
                lua.execute(r'''
                    local RT = kyohud.hud.runtime
                    local A = kyohud.hud.assault
                    local nv = kyohud.hud.native_visibility
                    local state = managers.groupai:state()
                    state._assault_mode = false
                    state._assault_number = 0
                    state._hunt_mode = false
                    managers.hud._hud_assault_corner._assault = false
                    managers.hud._hud_assault_corner._assault_mode = "normal"
                    _na.num_hostages:set_text(tostring(state:hostage_count()))
                    assert(_na.hostages_panel:visible() == true
                        and _na.num_hostages:visible() == true)
                    RT:mount(managers.hud)
                    RT:update(managers.hud, 10, 0.05)
                    local idle = A._idle_hostages
                    assert(idle and idle._root_panel and idle._root_panel:visible() == true,
                        "prerequisite: visible owned idle hostage counter")
                    local count = 0
                    for _, e in ipairs(nv._entries or {}) do
                        if e.owner == "assault" then count = count + 1 end
                    end
                    assert(count == 7, "prerequisite: 7 idle targets, got " .. tostring(count))

                    -- Native casing show preemption runs before native writes.
                    managers.hud:show_casing(nil)
                    assert(idle._root_panel:visible() == false,
                        "idle hostage root must hide immediately on preemption")
                    local after = 0
                    for _, e in ipairs(nv._entries or {}) do
                        if e.owner == "assault" then after = after + 1 end
                    end
                    assert(after == 0,
                        "idle hostage ownership must release immediately on preemption")
                    assert(_na.num_hostages:visible() == true,
                        "native hostage text must be restored immediately")
                    for i, leaf in ipairs({_na.hostages_icon,
                        _na.h_bg, _na.h_lt, _na.h_lb, _na.h_rt, _na.h_rb}) do
                        assert(leaf:visible() == true,
                            "native hostage leaf #" .. tostring(i)
                            .. " restored immediately")
                    end
                    assert(_na.hostages_panel:visible() == true
                        and _na.hostages_bg_box:visible() == true,
                        "native hostage parents remain untouched")
                ''')


if __name__ == "__main__":
    unittest.main()
