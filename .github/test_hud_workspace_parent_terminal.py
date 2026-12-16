"""RED-first contract: the saferect workspace root may sit one hop above the
engine self-parent terminal.

Real engine ancestry (five hops):

    player_root -> runtime_root -> script.panel -> ws:panel() -> Object(self-parent)

The legacy fixture collapses ws:panel() onto the self-parent terminal. The
approved correction tracks the previous ancestor through the original
traversal loop and accepts ws_panel ~= candidate only when
previous_ancestor == fresh ws_panel and fresh ws_panel:parent() == candidate.
Every fresh manager/runtime/script/screen configuration check, every exposure
check, the 32-hop cap and the downstream primitive certification stay
required. Matching only ws_panel.parent() is insufficient because a foreign
workspace can share the same global self-parent terminal.

These tests drive only the real production verifiers (P:verify,
P:verify_perk and the RT:update sync path); no test reimplements the feature.
The engine-shape acceptance and its restores are the meaningful RED today;
the foreign-root and freshness refusals pin the correction. Every Lua
assertion outcome is recorded as scalar KY_* globals.
"""

import re
import unittest

from test_hud_perk_workspace_root import WS_HELPERS, _fixture

ENGINE_HELPERS = r'''
function _KY_engine_install()
    _KY_ws_install()
    local terminal = panel_double:panel({name = "native_terminal"})
    _KY_ENGINE_TERMINAL = terminal
    terminal.parent = function(self) return self end
    _KY_WS_ROOT.parent = function() return terminal end
    panel_double.parent = function() return _KY_WS_ROOT end
end
'''

T1_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_ENGINE_PRE_MANIAC = _P:verify_perk('maniac')
KY_ENGINE_PRE_ABSORPTION = _P:verify_perk('absorption')
KY_ENGINE_PRE_DODGE = _P:verify_perk('dodge')
KY_ENGINE_PRE_FULL = _P:verify()
KY_ENGINE_PRE_LEASED = _RT._maniac_binding ~= nil
    and _RT._maniac_binding.leased == true
    and _RT._maniac_binding.certified == true
_KY_engine_install()
KY_ENGINE_MANIAC = _P:verify_perk('maniac')
KY_ENGINE_ABSORPTION = _P:verify_perk('absorption')
KY_ENGINE_DODGE = _P:verify_perk('dodge')
KY_ENGINE_FULL = _P:verify()
_RT:update(_mgr, 1.2, 0.1)
KY_ENGINE_LEASED = _RT._maniac_binding ~= nil
    and _RT._maniac_binding.leased == true
    and _RT._maniac_binding.certified == true
KY_ENGINE_RIM_ALPHA = _chain.rim:alpha()
KY_ENGINE_RIMBG_ALPHA = _chain.rimbg:alpha()
KY_ENGINE_VISIBLE = _P._root:visible()
'''

T2_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_ENGINE_PRE2 = _P:verify_perk('maniac')
    and _P:verify_perk('absorption')
    and _P:verify_perk('dodge')
_KY_engine_install()
KY_ENGINE_ACCEPTED2 = _P:verify_perk('maniac')
local nodes = {
    player_root = _P._root,
    runtime_root = _RT._root_panel,
    script_panel = panel_double,
    ws_panel = _KY_WS_ROOT,
    terminal = _KY_ENGINE_TERMINAL,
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
KY_ENGINE_EXPOSURE_REJECTED = rejected
KY_ENGINE_EXPOSURE_RESTORED = restored
local armor = _P._gauge._armor_bg
local bx, by, bw, bh = armor:x(), armor:y(), armor:w(), armor:h()
armor:set_shape(-3, by, bw, bh)
KY_ENGINE_GEOM_REJECTED = _P:verify_perk('maniac') == false
armor:set_shape(bx, by, bw, bh)
KY_ENGINE_GEOM_RESTORED = _P:verify_perk('maniac')
'''

T3_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_ENGINE_PRE3 = _P:verify_perk('maniac')
    and _P:verify_perk('absorption')
    and _P:verify_perk('dodge')
_KY_engine_install()
KY_ENGINE_ACCEPTED3 = _P:verify_perk('maniac')
local foreign_ws = panel_double:panel({name = "ky_foreign_ws_same_terminal"})
foreign_ws.parent = function() return _KY_ENGINE_TERMINAL end
_KY_WS.panel = function() return foreign_ws end
KY_ENGINE_FOREIGN_PANEL_REJECTED = _P:verify_perk('maniac') == false
_KY_WS.panel = _KY_WS_PANEL
KY_ENGINE_FOREIGN_PANEL_RESTORED = _P:verify_perk('maniac')
local foreign_ancestor = panel_double:panel({name = "ky_foreign_ancestor"})
foreign_ancestor.parent = function() return _KY_ENGINE_TERMINAL end
panel_double.parent = function() return foreign_ancestor end
KY_ENGINE_FOREIGN_ANCESTRY_REJECTED = _P:verify_perk('maniac') == false
panel_double.parent = function() return _KY_WS_ROOT end
KY_ENGINE_FOREIGN_ANCESTRY_RESTORED = _P:verify_perk('maniac')
'''

T4_SCRIPT = r'''
_KY_maniac_positive(1.1)
KY_ENGINE_PRE4 = _P:verify_perk('maniac')
    and _P:verify_perk('absorption')
    and _P:verify_perk('dodge')
_KY_engine_install()
KY_ENGINE_ACCEPTED4 = _P:verify_perk('maniac')
local foreign_parent = panel_double:panel({name = "ky_foreign_parent"})
foreign_parent.parent = function(self) return self end
local reads = 0
_KY_WS_ROOT.parent = function(self)
    reads = reads + 1
    if reads == 1 then return _KY_ENGINE_TERMINAL end
    return foreign_parent
end
local function _kyo_proof_ref(v)
    local ok, s = pcall(tostring, v)
    if not ok or type(s) ~= "string" or s == "" then s = type(v) end
    s = s:gsub("%s+", "_")
    if #s > 96 then s = s:sub(1, 96) end
    return s
end
KYO_MANIAC_TEXT = ""
KY_ENGINE_FRESH_FALSE = _P:verify_perk('maniac') == false
KY_ENGINE_FRESH_LOG = KYO_MANIAC_TEXT
KYO_MANIAC_EXPECTED_REF = _kyo_proof_ref(_KY_ENGINE_TERMINAL)
KYO_MANIAC_ACTUAL_REF = _kyo_proof_ref(foreign_parent)
_KY_WS_ROOT.parent = function() return _KY_ENGINE_TERMINAL end
KY_ENGINE_FRESH_RESTORED = _P:verify_perk('maniac')
local old_panel = _KY_WS.panel
_KY_WS.panel = function() error("ws panel unavailable") end
local ok, res = pcall(function() return _P:verify_perk('maniac') end)
KY_ENGINE_THROW_UNRAISED = ok
KY_ENGINE_THROW_FALSE = ok and res == false
_KY_WS.panel = old_panel
KY_ENGINE_THROW_RESTORED = _P:verify_perk('maniac')
'''


class WorkspaceParentTerminalTests(unittest.TestCase):
    def test_engine_five_hop_topology_certifies_and_preserves_lease(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + ENGINE_HELPERS + T1_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_ENGINE_PRE_MANIAC), True,
                      "positive precondition: the nil-top baseline certifies "
                      "the maniac verifier before the topology mutation")
        self.assertIs(bool(g.KY_ENGINE_PRE_ABSORPTION), True,
                      "positive precondition: the nil-top baseline certifies "
                      "the absorption verifier before the topology mutation")
        self.assertIs(bool(g.KY_ENGINE_PRE_DODGE), True,
                      "positive precondition: the nil-top baseline certifies "
                      "the dodge verifier before the topology mutation")
        self.assertIs(bool(g.KY_ENGINE_PRE_FULL), True,
                      "positive precondition: the full verifier certifies on "
                      "the nil-top baseline")
        self.assertIs(bool(g.KY_ENGINE_PRE_LEASED), True,
                      "positive precondition: the maniac lease is held before "
                      "the topology mutation")

        self.assertIs(bool(g.KY_ENGINE_MANIAC), True,
                      "RED: the real five-hop engine topology with a distinct "
                      "ws:panel() above the self-parent terminal must certify "
                      "the maniac verifier")
        self.assertIs(bool(g.KY_ENGINE_ABSORPTION), True,
                      "the engine topology must certify the absorption "
                      "verifier")
        self.assertIs(bool(g.KY_ENGINE_DODGE), True,
                      "the engine topology must certify the dodge verifier")
        self.assertIs(bool(g.KY_ENGINE_FULL), True,
                      "the full verifier must certify on the engine topology")

        self.assertIs(bool(g.KY_ENGINE_LEASED), True,
                      "the RT:update sync path must preserve the leased and "
                      "certified maniac binding")
        self.assertEqual(float(g.KY_ENGINE_RIM_ALPHA), 0.0,
                         msg="the sync path must keep the native "
                             "radial_info_meter leased at alpha exactly 0")
        self.assertEqual(float(g.KY_ENGINE_RIMBG_ALPHA), 0.0,
                         msg="the sync path must keep the native "
                             "radial_info_meter_bg leased at alpha exactly 0")
        self.assertIs(bool(g.KY_ENGINE_VISIBLE), True,
                      "the sync path must keep the owned player visible")

    def test_exposure_and_downstream_primitive_certification_stay_required(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + ENGINE_HELPERS + T2_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_ENGINE_PRE2), True,
                      "positive precondition: the nil-top baseline certifies "
                      "all targeted verifiers before the topology mutation")
        self.assertIs(bool(g.KY_ENGINE_ACCEPTED2), True,
                      "RED: the genuine engine topology must be accepted "
                      "before the exposure and geometry mutations")
        self.assertIs(bool(g.KY_ENGINE_EXPOSURE_REJECTED), True,
                      "every hidden or fully transparent traversed ancestor, "
                      "including the distinct ws:panel() and the terminal, "
                      "must refuse the targeted verifier")
        self.assertIs(bool(g.KY_ENGINE_EXPOSURE_RESTORED), True,
                      "restoring each traversed ancestor exposure must "
                      "certify again")
        self.assertIs(bool(g.KY_ENGINE_GEOM_REJECTED), True,
                      "an owned info-meter gauge geometry corruption must "
                      "still refuse the targeted verifier after acceptance")
        self.assertIs(bool(g.KY_ENGINE_GEOM_RESTORED), True,
                      "restoring the same gauge geometry object must certify "
                      "again: downstream certification is not skipped")

    def test_foreign_workspace_sharing_the_terminal_stays_refused(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + ENGINE_HELPERS + T3_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_ENGINE_PRE3), True,
                      "positive precondition: the nil-top baseline certifies "
                      "all targeted verifiers before the topology mutation")
        self.assertIs(bool(g.KY_ENGINE_ACCEPTED3), True,
                      "RED: the genuine engine topology must be accepted "
                      "before the foreign-root mutations")
        self.assertIs(bool(g.KY_ENGINE_FOREIGN_PANEL_REJECTED), True,
                      "a foreign ws:panel() publication whose parent is the "
                      "same self-parent terminal must be refused: sharing only "
                      "ws_panel.parent() is insufficient")
        self.assertIs(bool(g.KY_ENGINE_FOREIGN_PANEL_RESTORED), True,
                      "restoring the genuine ws:panel() publication must "
                      "certify again")
        self.assertIs(bool(g.KY_ENGINE_FOREIGN_ANCESTRY_REJECTED), True,
                      "an ancestry that bypasses the actual workspace and "
                      "reaches the terminal through a foreign panel must be "
                      "refused even though the genuine ws:panel() shares that "
                      "terminal")
        self.assertIs(bool(g.KY_ENGINE_FOREIGN_ANCESTRY_RESTORED), True,
                      "restoring the genuine ancestry must certify again")

    def test_workspace_parent_freshness_and_throwing_getter_stay_refused(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + ENGINE_HELPERS + T4_SCRIPT)
        g = lua.globals()

        self.assertIs(bool(g.KY_ENGINE_PRE4), True,
                      "positive precondition: the nil-top baseline certifies "
                      "all targeted verifiers before the topology mutation")
        self.assertIs(bool(g.KY_ENGINE_ACCEPTED4), True,
                      "RED: the genuine engine topology must be accepted "
                      "before the freshness mutations")
        self.assertIs(bool(g.KY_ENGINE_FRESH_FALSE), True,
                      "a workspace parent that returns the terminal during "
                      "traversal but a foreign panel on the helper's fresh "
                      "read must be refused: no stale acceptance survives")
        fresh_log = str(g.KY_ENGINE_FRESH_LOG)
        proof_lines = [
            line for line in fresh_log.splitlines()
            if "predicate=workspace_proof" in line
            and "property=workspace_root_parent" in line
        ]
        self.assertEqual(len(proof_lines), 1,
                         "the freshness refusal must emit exactly one real "
                         "workspace_root_parent proof diagnostic line")
        proof_text = proof_lines[0]
        proof_match = re.search(
            r"expected_ref=(\S+) actual_ref=(\S+) parent_read_status=(\S+)",
            proof_text)
        self.assertIsNotNone(
            proof_match,
            "the emitted workspace_root_parent diagnostic must carry "
            "expected_ref, actual_ref and parent_read_status")
        self.assertEqual(
            proof_match.group(1), str(g.KYO_MANIAC_EXPECTED_REF),
            "expected_ref must name the native self-parent terminal")
        self.assertEqual(
            proof_match.group(2), str(g.KYO_MANIAC_ACTUAL_REF),
            "actual_ref must name the fresh workspace parent rather than the "
            "workspace panel")
        self.assertEqual(
            proof_match.group(3), "ok",
            "parent_read_status must report the successful fresh parent read")
        self.assertIs(bool(g.KY_ENGINE_FRESH_RESTORED), True,
                      "restoring the ordinary workspace parent must certify "
                      "again")
        self.assertIs(bool(g.KY_ENGINE_THROW_UNRAISED), True,
                      "a throwing ws:panel() getter must not propagate an "
                      "exception out of the real verifier")
        self.assertIs(bool(g.KY_ENGINE_THROW_FALSE), True,
                      "the throwing ws:panel() getter must yield a false "
                      "verifier result")
        self.assertIs(bool(g.KY_ENGINE_THROW_RESTORED), True,
                      "restoring the genuine ws:panel() getter must certify "
                      "again")


if __name__ == "__main__":
    unittest.main()
