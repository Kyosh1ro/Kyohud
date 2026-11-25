"""RED-first contract: only the current HUDManager saferect workspace root.

Observed engine failure: P:verify_perk('maniac') refuses ancestor_depth because
the genuine ancestry ends at ancestor5 with parent()==itself -- the real
workspace root self-parents in the Diesel engine. The chain is:

  P._root -> RT._root_panel -> script.panel (= RT._parent_panel = panel_double)
          -> gui -> workspace root (parent()==itself)

The proposed correction must accept ONLY that identified root, proven fresh at
the self-parent through the native-verified APIs: mgr:workspace("saferect"),
ws:panel() identity, mgr:script(PlayerBase.PLAYER_INFO_HUD_PD2).panel ==
RT._parent_panel, RT._root_panel:parent() == script.panel, ws:key() resolving
to managers.gui_data with workspace_object == "screen". A nil top stays valid
without any proof; arbitrary self-parents, cycles, foreign roots, throwing or
nil workspace getters, script/runtime identity mismatches stay refused; the
32-hop depth cap, every exposure check and the downstream gauge certification
stay required; no stale certificate survives a mutated workspace publication.

Four tests drive only the real production verifiers (P:verify, P:verify_perk,
RT:update sync path); no test-side verifier reimplements the feature. Test 1 is
a meaningful RED today at the self-parent acceptance assertion; the rejection
and freshness refusals of tests 2-4 hold on the current production and pin the
correction. Every Lua assertion outcome is recorded as scalar KY_* globals.
"""

import unittest

from test_hud_maniac_diagnostic import _fixture

WS_HELPERS = r'''
function _KY_ws_install()
    if _KY_WS_INSTALLED then return end
    _KY_WS_INSTALLED = true
    local ws_root = panel_double:panel({name = "ky_saferect_ws_root"})
    local gui = panel_double:panel({name = "ky_player_info_gui"})
    _KY_WS_ROOT = ws_root
    _KY_WS_GUI = gui
    _KY_WS = {
        key = function() return "ky_saferect_ws" end,
        panel = function() return ws_root end,
    }
    _KY_WS_PANEL = _KY_WS.panel
    _KY_WS_DATA = {w = 1920, h = 1080, x = 0, y = 0, on_screen_width = 1920}
    _KY_WS_CONFIG = {workspace_object = "screen"}
    _KY_OLD_GUI_DATA = managers.gui_data
    _KY_OLD_WORKSPACE = rawget(_mgr, "workspace")
    _KY_OLD_TOP_PARENT = rawget(panel_double, "parent")
    managers.gui_data = {
        _ws_size_data = {ky_saferect_ws = _KY_WS_DATA},
        _workspace_configuration = {ky_saferect_ws = _KY_WS_CONFIG},
    }
    _mgr.workspace = function(self, name)
        assert(name == "saferect", "the workspace proof must query saferect")
        return _KY_WS
    end
    panel_double.parent = function() return gui end
    gui.parent = function() return ws_root end
    ws_root.parent = function(self) return self end
end

function _KY_ws_break(mode)
    if mode == "nil_ws" then
        _mgr.workspace = function(self, name) return nil end
    elseif mode == "throw_ws" then
        _mgr.workspace = function(self, name) error("workspace unavailable") end
    elseif mode == "wrong_ws" then
        local foreign_root = panel_double:panel({name = "ky_wrong_ws_root"})
        _KY_WS.panel = function() return foreign_root end
    elseif mode == "wrong_panel" then
        local foreign_root = panel_double:panel({name = "ky_foreign_panel_root"})
        _KY_WS.panel = function() return foreign_root end
    elseif mode == "script_mismatch" then
        _KY_OLD_SAFE_SCRIPT = managers.hud._safe_script
        managers.hud._safe_script = {panel = _KY_WS_GUI}
    elseif mode == "rt_manager" then
        _KY_OLD_RT_MANAGER = _RT._manager
        _RT._manager = {kyo_foreign_manager = true}
    elseif mode == "rt_root" then
        _KY_OLD_P_PARENT = _P._parent_panel
        _P._parent_panel = panel_double:panel({name = "ky_foreign_rt_root"})
    elseif mode == "self_parent" then
        panel_double.parent = function(self) return self end
    elseif mode == "cycle" then
        local a = panel_double:panel({name = "ky_cycle_a"})
        local b = panel_double:panel({name = "ky_cycle_b"})
        a.parent = function() return b end
        b.parent = function() return a end
        panel_double.parent = function() return a end
    elseif mode == "missing_ws" then
        _mgr.workspace = nil
    elseif mode == "no_cfg" then
        managers.gui_data._workspace_configuration = {}
    elseif mode == "non_screen" then
        _KY_WS_CONFIG.workspace_object = "menu"
    elseif mode == "throwing_panel" then
        _KY_WS.panel = function() error("ws panel unavailable") end
    end
end

function _KY_ws_uninstall()
    if not _KY_WS_INSTALLED then return end
    _KY_WS_INSTALLED = false
    if _KY_OLD_SAFE_SCRIPT ~= nil then managers.hud._safe_script = _KY_OLD_SAFE_SCRIPT end
    if _KY_OLD_RT_MANAGER ~= nil then _RT._manager = _KY_OLD_RT_MANAGER end
    if _KY_OLD_P_PARENT ~= nil then _P._parent_panel = _KY_OLD_P_PARENT end
    _KY_WS.panel = _KY_WS_PANEL
    _mgr.workspace = _KY_OLD_WORKSPACE
    managers.gui_data = _KY_OLD_GUI_DATA
    panel_double.parent = _KY_OLD_TOP_PARENT
    _KY_WS_GUI.parent = nil
    _KY_WS_ROOT.parent = nil
end
'''

T1_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_T1_PRE_MANIAC = _P:verify_perk('maniac')
KY_T1_PRE_ABSORPTION = _P:verify_perk('absorption')
KY_T1_PRE_DODGE = _P:verify_perk('dodge')
KY_T1_PRE_FULL = _P:verify()
KY_T1_PRE_LEASED = _RT._maniac_binding ~= nil
    and _RT._maniac_binding.leased == true
    and _RT._maniac_binding.certified == true
KY_T1_PRE_RIM_ALPHA = _chain.rim:alpha()
KY_T1_PRE_RIMBG_ALPHA = _chain.rimbg:alpha()
_KY_ws_install()
KY_T1_MANIAC = _P:verify_perk('maniac')
KY_T1_ABSORPTION = _P:verify_perk('absorption')
KY_T1_DODGE = _P:verify_perk('dodge')
KY_T1_FULL = _P:verify()
_RT:update(_mgr, 1.2, 0.1)
KY_T1_LEASED = _RT._maniac_binding ~= nil
    and _RT._maniac_binding.leased == true
    and _RT._maniac_binding.certified == true
KY_T1_RIM_ALPHA = _chain.rim:alpha()
KY_T1_RIMBG_ALPHA = _chain.rimbg:alpha()
KY_T1_VISIBLE = _P._root:visible()
'''

T2_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_T2_PRE = _P:verify_perk('maniac') == true
    and _P:verify_perk('absorption') == true
    and _P:verify_perk('dodge') == true
    and _P:verify() == true
_KY_ws_install()
_KY_ws_break(KYO_MODE)
KY_T2_REJECTED = _P:verify_perk('maniac') == false
    and _P:verify_perk('absorption') == false
    and _P:verify_perk('dodge') == false
_KY_ws_uninstall()
KY_T2_RESTORED = _P:verify_perk('maniac') == true
    and _P:verify_perk('absorption') == true
    and _P:verify_perk('dodge') == true
    and _P:verify() == true
'''

T3_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_T3_PRE = _P:verify_perk('maniac') and _P:verify_perk('absorption')
    and _P:verify_perk('dodge')
_KY_ws_install()
KY_T3_ACCEPTED = _P:verify_perk('maniac')
local nodes = {
    player_root = _P._root,
    runtime_root = _RT._root_panel,
    script_panel = panel_double,
    gui = _KY_WS_GUI,
    ws_root = _KY_WS_ROOT,
}
local rejected, restored = true, true
for _, node in pairs(nodes) do
    local v0 = node:visible()
    local a0 = node:alpha()
    node:set_visible(false)
    if _P:verify_perk('maniac') ~= false then rejected = false end
    node:set_visible(v0)
    if _P:verify_perk('maniac') ~= true then restored = false end
    node:set_alpha(0)
    if _P:verify_perk('maniac') ~= false then rejected = false end
    node:set_alpha(a0)
    if _P:verify_perk('maniac') ~= true then restored = false end
end
KY_T3_EXPOSURE_REJECTED = rejected
KY_T3_EXPOSURE_RESTORED = restored
local armor = _P._gauge._armor_bg
local bx, by, bw, bh = armor:x(), armor:y(), armor:w(), armor:h()
armor:set_shape(-3, by, bw, bh)
KY_T3_GEOM_REJECTED = _P:verify_perk('maniac') == false
armor:set_shape(bx, by, bw, bh)
KY_T3_GEOM_RESTORED = _P:verify_perk('maniac')
'''

T4_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_T4_PRE = _P:verify_perk('maniac') and _P:verify_perk('absorption')
    and _P:verify_perk('dodge')
_KY_ws_install()
KY_T4_ACCEPTED = _P:verify_perk('maniac')
local foreign = panel_double:panel({name = "ky_t4_foreign_root"})
_KY_WS.panel = function() return foreign end
KY_T4_FOREIGN_REJECTED = _P:verify_perk('maniac') == false
_KY_WS.panel = _KY_WS_PANEL
KY_T4_FOREIGN_RESTORED = _P:verify_perk('maniac')
_KY_WS.panel = function() return panel_double end
KY_T4_SCRIPT_REJECTED = _P:verify_perk('maniac') == false
_KY_WS.panel = _KY_WS_PANEL
KY_T4_SCRIPT_RESTORED = _P:verify_perk('maniac')
KY_T4_STILL_LEASED = _RT._maniac_binding ~= nil
    and _RT._maniac_binding.leased == true
    and _RT._maniac_binding.certified == true
'''

T2_MODES = (
    "nil_ws", "throw_ws", "wrong_ws", "wrong_panel", "script_mismatch",
    "rt_manager", "rt_root", "self_parent", "cycle", "missing_ws", "no_cfg",
    "non_screen", "throwing_panel",
)


class WorkspaceRootAcceptanceTests(unittest.TestCase):
    def test_genuine_workspace_self_parent_certifies_and_preserves_lease(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + T1_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_T1_PRE_MANIAC), True,
                      "positive precondition: the maniac verifier certifies "
                      "before the workspace topology is installed")
        self.assertIs(bool(g.KY_T1_PRE_ABSORPTION), True,
                      "positive precondition: the absorption verifier "
                      "certifies before the topology is installed")
        self.assertIs(bool(g.KY_T1_PRE_DODGE), True,
                      "positive precondition: the dodge verifier certifies "
                      "before the topology is installed")
        self.assertIs(bool(g.KY_T1_PRE_FULL), True,
                      "positive precondition: the full verifier certifies "
                      "before the topology is installed")
        self.assertIs(bool(g.KY_T1_PRE_LEASED), True,
                      "positive precondition: the maniac lease is held")
        self.assertEqual(float(g.KY_T1_PRE_RIM_ALPHA), 0.0,
                         msg="positive precondition: the native "
                             "radial_info_meter is leased at alpha 0")
        self.assertEqual(float(g.KY_T1_PRE_RIMBG_ALPHA), 0.0,
                         msg="positive precondition: the native "
                             "radial_info_meter_bg is leased at alpha 0")

        self.assertIs(bool(g.KY_T1_MANIAC), True,
                      "RED: the genuine saferect workspace root self-parent "
                      "must be accepted by the targeted maniac verifier")
        self.assertIs(bool(g.KY_T1_ABSORPTION), True,
                      "the genuine workspace root must also certify the "
                      "targeted absorption verifier")
        self.assertIs(bool(g.KY_T1_DODGE), True,
                      "the genuine workspace root must also certify the "
                      "targeted dodge verifier")
        self.assertIs(bool(g.KY_T1_FULL), True,
                      "the full verifier must keep certifying with the "
                      "genuine workspace topology in place")

        self.assertIs(bool(g.KY_T1_LEASED), True,
                      "the RT:update sync path must preserve the leased and "
                      "certified maniac binding under the accepted root")
        self.assertEqual(float(g.KY_T1_RIM_ALPHA), 0.0,
                         msg="the sync path must keep the native "
                             "radial_info_meter leased at alpha exactly 0")
        self.assertEqual(float(g.KY_T1_RIMBG_ALPHA), 0.0,
                         msg="the sync path must keep the native "
                             "radial_info_meter_bg leased at alpha exactly 0")
        self.assertIs(bool(g.KY_T1_VISIBLE), True,
                      "the sync path must keep the owned player visible under "
                      "the accepted root")


class UnprovenWorkspaceRootRejectionTests(unittest.TestCase):
    def test_unproven_roots_stay_rejected_and_original_fixture_recovers(self):
        for mode in T2_MODES:
            with self.subTest(mode=mode):
                lua = _fixture()
                lua.globals().KYO_MODE = mode
                lua.execute(WS_HELPERS + T2_SCRIPT)
                g = lua.globals()

                self.assertIs(bool(g.KY_T2_PRE), True,
                              f"positive precondition before the {mode} "
                              "mutation: all three targeted verifiers and the "
                              "full verifier certify on the original fixture")
                self.assertIs(bool(g.KY_T2_REJECTED), True,
                              f"the {mode} workspace root must stay refused by "
                              "all three targeted verifiers")
                self.assertIs(bool(g.KY_T2_RESTORED), True,
                              f"restoring the original native-shaped fixture "
                              f"after {mode} must certify all three targeted "
                              "verifiers and the full verifier again")


class WorkspaceRootExposureTests(unittest.TestCase):
    def test_exposure_and_gauge_certification_stay_required_after_acceptance(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + T3_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_T3_PRE), True,
                      "positive precondition: all three targeted verifiers "
                      "certify before the topology is installed")
        self.assertIs(bool(g.KY_T3_ACCEPTED), True,
                      "RED: the genuine workspace root must be accepted before "
                      "the exposure mutations")

        self.assertIs(bool(g.KY_T3_EXPOSURE_REJECTED), True,
                      "every hidden or fully transparent ancestor on the "
                      "proven chain must refuse the targeted verifier")
        self.assertIs(bool(g.KY_T3_EXPOSURE_RESTORED), True,
                      "restoring each ancestor exposure must certify again")

        self.assertIs(bool(g.KY_T3_GEOM_REJECTED), True,
                      "an owned info-meter gauge geometry corruption must "
                      "still refuse the targeted verifier after acceptance")
        self.assertIs(bool(g.KY_T3_GEOM_RESTORED), True,
                      "restoring the gauge geometry must certify again: "
                      "downstream certification is not skipped")


class WorkspaceRootFreshnessTests(unittest.TestCase):
    def test_mutated_workspace_publication_rejects_and_recovers(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + T4_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_T4_PRE), True,
                      "positive precondition: all three targeted verifiers "
                      "certify before the topology is installed")
        self.assertIs(bool(g.KY_T4_ACCEPTED), True,
                      "RED: the genuine workspace root must be accepted before "
                      "the publication mutations")

        self.assertIs(bool(g.KY_T4_FOREIGN_REJECTED), True,
                      "a foreign ws:panel() publication must be refused "
                      "immediately")
        self.assertIs(bool(g.KY_T4_FOREIGN_RESTORED), True,
                      "restoring the genuine ws:panel() publication must "
                      "certify again: no stale certificate survives a mutated "
                      "publication")
        self.assertIs(bool(g.KY_T4_SCRIPT_REJECTED), True,
                      "a ws:panel() publication returning the script panel "
                      "identity must be refused immediately")
        self.assertIs(bool(g.KY_T4_SCRIPT_RESTORED), True,
                      "restoring the genuine ws:panel() publication must "
                      "certify again")
        self.assertIs(bool(g.KY_T4_STILL_LEASED), True,
                      "direct verifier observation must not disturb the "
                      "maniac lease")


if __name__ == "__main__":
    unittest.main()
