"""RED-first contract: the existing [KyoHUD][ManiacDiag] recorder gains the
reserved workspace-proof observation (predicate=workspace_proof).

Observed engine failure: prove_saferect_true_root refuses some first guard but
emits no detail. The new instrumentation must reuse the existing recorder,
opt-in and budgets, with one reserved workspace-proof observation per VM:
predicate=workspace_proof, phase=pre_priority, kind=maniac, verifier=perk,
property=<first failed guard name>, expected and actual values available.
For workspace_root_identity failures the line additionally carries
expected_ref/actual_ref/candidate_ref (safely formatted, no invented
constants) plus, only while that one diagnostic is active, the extra
protected ws_panel parent read exposed as ws_parent_is_candidate
(true|false|unknown), showing whether the expected workspace panel sits
immediately below the self-parent candidate. Guard and result stay
unchanged: the observation is one-shot per VM, a second identical call adds
no proof line; absorption and dodge failures must neither consume the maniac
capture nor be labelled kind=maniac; a diagnostic logger raising under a
different fresh failure must never alter the verifier's return.

Three tests drive only the real production verifiers (_P:verify_perk) with
the attached WS_HELPERS fixture; no test defines a recorder or proof helper.
The proof-content assertions are a meaningful RED today; the rejections and
recoveries already hold on current production and are pinned here. Every Lua
assertion outcome is recorded as scalar KY_* globals read from
KYO_MANIAC_TEXT captures.
"""

import unittest

from test_hud_perk_workspace_root import WS_HELPERS, _fixture

MANIAC_DIAG_PREFIX = "[KyoHUD][ManiacDiag]"

GUARD_CASES = (
    ("wrong_ws", "workspace_root_identity"),
    ("non_screen", "workspace_object"),
    ("script_mismatch", "script_panel_identity"),
    ("nil_ws", "workspace"),
    ("throw_ws", "workspace"),
)

T1_LUA = r'''
_KY_maniac_positive(1.1)
_KY_ws_install()
_KY_ws_break(KYO_MODE)
KYO_MANIAC_TEXT = ""
KY_G_REJECTED = _P:verify_perk('maniac') == false
KY_G_PROOF = KYO_MANIAC_TEXT or ""
KYO_MANIAC_TEXT = ""
KY_G_REJECTED2 = _P:verify_perk('maniac') == false
KY_G_PROOF2 = KYO_MANIAC_TEXT or ""
_KY_ws_uninstall()
KY_G_RESTORED = _P:verify_perk('maniac') == true
'''

T2_LUA = r'''
_KY_maniac_positive(1.1)
_KY_ws_install()
local non_traversed_ws = panel_double:panel({name = "ky_non_traversed_ws"})
non_traversed_ws.parent = function() return _KY_WS_ROOT end
_KY_WS.panel = function() return non_traversed_ws end
KYO_MANIAC_TEXT = ""
KY_W_REJECTED = _P:verify_perk('maniac') == false
KY_W_PROOF = KYO_MANIAC_TEXT or ""
_KY_WS.panel = _KY_WS_PANEL
KY_W_RESTORED = _P:verify_perk('maniac') == true
_KY_ws_uninstall()
'''

T3A_LUA = r'''
_KY_maniac_positive(1.1)
_KY_ws_install()
_KY_ws_break("wrong_ws")
KYO_MANIAC_TEXT = ""
KY_A_REJECTED = _P:verify_perk('maniac') == false
KY_A_PROOF = KYO_MANIAC_TEXT or ""
'''

T3B_LUA = r'''
_KY_maniac_positive(1.1)
_KY_ws_install()
_KY_ws_break("wrong_ws")
KYO_MANIAC_TEXT = ""
KY_B_ABS = _P:verify_perk('absorption') == false
KY_B_DODGE = _P:verify_perk('dodge') == false
KY_B_OTHER = KYO_MANIAC_TEXT or ""
KYO_MANIAC_TEXT = ""
KY_B_MANIAC = _P:verify_perk('maniac') == false
KY_B_PROOF = KYO_MANIAC_TEXT or ""
'''

T3C_LUA = r'''
_KY_maniac_positive(1.1)
_KY_ws_install()
_KY_ws_break("nil_ws")
KYO_MANIAC_TEXT = false
local ok, res = pcall(function() return _P:verify_perk('maniac') end)
KY_C_UNRAISED = ok
KY_C_RETURN = ok and res == false
'''


def _maniac_lines(text):
    if not text:
        return []
    return [line.strip() for line in text.splitlines()
            if line.strip().startswith(MANIAC_DIAG_PREFIX)]


def _proof_lines(text):
    return [line for line in _maniac_lines(text)
            if "predicate=workspace_proof" in line]


def _proof_fields(line):
    fields = {}
    for token in line.split():
        key, sep, value = token.partition("=")
        if sep and key and value:
            fields[key] = value
    return fields


class WorkspaceProofDiagnosticTests(unittest.TestCase):
    def test_first_failed_guard_records_single_one_shot_proof_line(self):
        for mode, guard in GUARD_CASES:
            with self.subTest(mode=mode):
                lua = _fixture()
                lua.globals().KYO_MODE = mode
                lua.execute(WS_HELPERS + T1_LUA)
                g = lua.globals()

                self.assertIs(bool(g.KY_G_REJECTED), True,
                              f"the {mode} workspace mutation must stay refused "
                              f"by the real maniac verifier")
                self.assertIs(bool(g.KY_G_RESTORED), True,
                              f"uninstalling the {mode} topology must restore "
                              f"certification on the fresh positive VM")

                proof = _proof_lines(g.KY_G_PROOF)
                self.assertEqual(len(proof), 1,
                                 f"the first failed guard of {mode} must emit "
                                 f"exactly one workspace-proof record, got "
                                 f"{proof!r}")
                fields = _proof_fields(proof[0])
                self.assertEqual(fields.get("phase"), "pre_priority",
                                 f"the {mode} proof must be recorded at the "
                                 f"pre-priority phase")
                self.assertEqual(fields.get("kind"), "maniac",
                                 f"the {mode} proof must be maniac-labelled")
                self.assertEqual(fields.get("verifier"), "perk",
                                 f"the {mode} proof must name the perk verifier")
                self.assertEqual(fields.get("property"), guard,
                                 f"the {mode} first failed guard must be "
                                 f"recorded as property={guard}")
                self.assertTrue(fields.get("expected"),
                                f"the {mode} proof must expose the expected "
                                f"value of the failed guard")
                self.assertTrue(fields.get("actual"),
                                f"the {mode} proof must expose the actual "
                                f"value of the failed guard")

                if mode == "wrong_ws":
                    for ref in ("expected_ref", "actual_ref", "candidate_ref"):
                        self.assertTrue(fields.get(ref),
                                        f"the wrong_ws identity failure must "
                                        f"safely format {ref} without invented "
                                        f"constant refs")
                    self.assertIn(fields.get("ws_parent_is_candidate"),
                                  ("true", "false", "unknown"),
                                  f"the wrong_ws identity failure must report "
                                  f"the protected ws_parent_is_candidate "
                                  f"relation")

                self.assertEqual(_proof_lines(g.KY_G_PROOF2), [],
                                 f"the second identical {mode} call must add no "
                                 f"new proof logs: the observation is one-shot "
                                 f"per VM")
                self.assertIs(bool(g.KY_G_REJECTED2), True,
                              f"the second identical {mode} call must stay "
                              f"refused")

    def test_non_traversed_workspace_below_terminal_records_protected_parent_relation(self):
        lua = _fixture()
        lua.execute(WS_HELPERS + T2_LUA)
        g = lua.globals()

        self.assertIs(bool(g.KY_W_REJECTED), True,
                      "publishing a non-traversed workspace panel whose actual "
                      "parent is the self-parent terminal must stay refused: "
                      "sharing only ws_panel.parent() is insufficient, and this "
                      "asserts the diagnostic relation rather than a functional "
                      "acceptance of this unproven topology")

        proof = _proof_lines(g.KY_W_PROOF)
        self.assertEqual(len(proof), 1,
                         f"the non-traversed terminal-published topology must "
                         f"emit exactly one workspace-proof record, got "
                         f"{proof!r}")
        fields = _proof_fields(proof[0])
        self.assertEqual(fields.get("phase"), "pre_priority",
                         "the proof must be recorded at the pre-priority "
                         "phase")
        self.assertEqual(fields.get("kind"), "maniac",
                         "the proof must be maniac-labelled")
        self.assertEqual(fields.get("verifier"), "perk",
                         "the proof must name the perk verifier")
        self.assertEqual(fields.get("property"), "workspace_root_identity",
                         "the first failed guard must be recorded as "
                         "workspace_root_identity")
        for ref in ("expected_ref", "actual_ref", "candidate_ref"):
            self.assertTrue(fields.get(ref),
                            f"the identity failure must safely format {ref}")
        self.assertEqual(fields.get("ws_parent_is_candidate"), "true",
                         "the diagnostic must read the protected ws panel "
                         "parent only for this one active failure and report "
                         "that the expected workspace panel sits immediately "
                         "below the self-parent terminal")
        self.assertEqual(fields.get("ws_panel_is_previous_ancestor"), "false",
                         "a non-traversed workspace panel must be reported as "
                         "not being the previous ancestor of the self-parent "
                         "terminal")

        self.assertIs(bool(g.KY_W_RESTORED), True,
                      "restoring the genuine ws:panel() publication must "
                      "certify again")

    def test_absent_diagnostic_and_other_families_leave_maniac_capture_intact(self):
        absent = _fixture(absent=True)
        absent.execute(WS_HELPERS + T3A_LUA)
        g = absent.globals()
        self.assertIs(bool(g.KY_A_REJECTED), True,
                      "with the diagnostic absent the wrong_ws mutation must "
                      "still be refused by the real maniac verifier")
        self.assertEqual(_proof_lines(g.KY_A_PROOF), [],
                         "with the diagnostic absent the refused maniac call "
                         "must record no workspace-proof line")

        armed = _fixture()
        armed.execute(WS_HELPERS + T3B_LUA)
        g = armed.globals()
        self.assertIs(bool(g.KY_B_ABS), True,
                      "the absorption verifier must refuse the wrong_ws "
                      "mutation")
        self.assertIs(bool(g.KY_B_DODGE), True,
                      "the dodge verifier must refuse the wrong_ws mutation")
        self.assertEqual(_proof_lines(g.KY_B_OTHER), [],
                         "absorption and dodge failures must neither consume "
                         "nor emit the reserved workspace-proof observation")
        self.assertEqual([line for line in _maniac_lines(g.KY_B_OTHER)
                          if "kind=maniac" in line], [],
                         "other-family failures must never be falsely "
                         "labelled kind=maniac")
        self.assertIs(bool(g.KY_B_MANIAC), True,
                      "the actual maniac verifier must refuse the wrong_ws "
                      "mutation after the other-family calls")
        proof = _proof_lines(g.KY_B_PROOF)
        self.assertEqual(len(proof), 1,
                         f"the first maniac failure must still emit exactly "
                         f"one workspace-proof record because the other-kind "
                         f"calls cannot consume the capture, got {proof!r}")
        fields = _proof_fields(proof[0])
        self.assertEqual(fields.get("phase"), "pre_priority",
                         "the maniac proof must be recorded at the "
                         "pre-priority phase")
        self.assertEqual(fields.get("kind"), "maniac",
                         "the maniac proof must be maniac-labelled")
        self.assertEqual(fields.get("verifier"), "perk",
                         "the maniac proof must name the perk verifier")
        self.assertEqual(fields.get("property"), "workspace_root_identity",
                         "the maniac first failed guard must be recorded as "
                         "workspace_root_identity")
        self.assertTrue(fields.get("expected"),
                        "the maniac proof must expose the expected value")
        self.assertTrue(fields.get("actual"),
                        "the maniac proof must expose the actual value")
        for ref in ("expected_ref", "actual_ref", "candidate_ref"):
            self.assertTrue(fields.get(ref),
                            f"the maniac identity failure must safely format "
                            f"{ref}")

        raising = _fixture()
        raising.execute(WS_HELPERS + T3C_LUA)
        g = raising.globals()
        self.assertIs(bool(g.KY_C_UNRAISED), True,
                      "a diagnostic logger raising on the fresh nil_ws "
                      "failure must not propagate out of the real verifier")
        self.assertIs(bool(g.KY_C_RETURN), True,
                      "the raising logger must not alter the verifier's "
                      "false return")


if __name__ == "__main__":
    unittest.main()
