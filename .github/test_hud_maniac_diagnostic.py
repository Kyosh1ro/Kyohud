"""Bounded opt-in Maniac first-rejection diagnostic, observing production logs.

Reuse the real KYO_STOIC_TRACE sentinel (once per VM), with a reserved budget
of 12 deduplicated diagnostic lines and 120 backdrop passes after the first
positive, visible exact local native info-meter leaf. Pre-activation idle has
no deadline. Exhaustion and arming survive runtime chunk reloads.

Records distinguish player_render / sync / priority / post_priority; direct
verifier calls default to pre_priority. full=P:verify, perk=P:verify_perk,
sync=runtime eligibility. Report the actual first failed branch and available
readbacks, not a test-side reconstruction. A new sync refusal can request one
snapshot at the actual native-priority entry, before its visibility writes.

No verifier wrappers/refactor, source fabrication, new native masking, altered
certification or root force-visible. Both native Maniac channels are distinct.
Disabled/completed capture is silent and does not read diagnostic native leaves;
logger failures must not change verifier results. Cache-known flags in records
are observed data, not certification or evidence that source checks ran.
"""

import re
import unittest

from test_hud_player import RUNTIME_PATH, _lua
from test_hud_perk_native_writes import ACTORS, SEAM, ZERO_INFO_BOOT
from test_hud_local_maniac_dodge import NATIVE_CLASS_FIXTURE
from test_hud_player_delayed_replacement import SETUP

MANIAC_PREAMBLE = r'''
local _KYO_SENTINEL_PATH = ModPath .. "KYO_STOIC_TRACE"
KYO_MANIAC_TEXT = ""
KYO_SENTINEL_OPENS = 0
KYO_SENTINEL_CLOSES = 0
local function _kyo_maniac_append(msg)
    msg = tostring(msg)
    if not msg:find("[KyoHUD][ManiacDiag]", 1, true) then return end
    KYO_MANIAC_TEXT = KYO_MANIAC_TEXT .. msg
    if msg:sub(-1) ~= "\n" then KYO_MANIAC_TEXT = KYO_MANIAC_TEXT .. "\n" end
end
local _kyo_real_open = io.open
local _kyo_sentinel_absent = _KYO_SENTINEL_ABSENT == true
io.open = function(path, mode, ...)
    if path ~= _KYO_SENTINEL_PATH then
        return _kyo_real_open(path, mode, ...)
    end
    KYO_SENTINEL_OPENS = KYO_SENTINEL_OPENS + 1
    if _kyo_sentinel_absent then return nil end
    return {
        read = function(_, fmt)
            if fmt == "*a" or fmt == "a" then return "" end
            return nil
        end,
        write = function() return true end,
        flush = function() return true end,
        close = function()
            KYO_SENTINEL_CLOSES = KYO_SENTINEL_CLOSES + 1
            return true
        end,
    }
end
local _kyo_real_log = log
log = function(...)
    local parts = {}
    for i = 1, select("#", ...) do
        parts[#parts + 1] = tostring(select(i, ...))
    end
    _kyo_maniac_append(table.concat(parts, " "))
    return _kyo_real_log(...)
end
'''

COMMON = r'''
function _KY_maniac_positive(t)
    _KY_INFO_CURRENT = 0.6
    _KY_INFO_TOTAL = 0.8
    _mgr:set_info_meter(_PP, {current = 0.6, total = 0.8, max = 1})
    _KY_step_animations(0.1)
    _KY_step_animations(0.1)
    _RT:update(_mgr, t, 0.1)
    assert(_P._root:visible(), 'owned player must stay visible')
    assert(_P:verify(), 'owned player must certify')
    assert(_P:verify_perk('maniac') == true,
        'targeted maniac verifier must certify the positive state')
    assert(_RT._maniac_binding ~= nil and _RT._maniac_binding.leased == true
        and _RT._maniac_binding.certified == true,
        'the maniac lease must be held')
end

function _KY_root_visible(flag)
    local root = _RT._root_panel
    if root ~= nil then root:set_visible(flag) end
end
'''

SENTINEL_SCRIPT = r'''
KYO_ARMED = kyohud.hud.runtime._stoic_trace_enabled == true
KYO_BOOT_TEXT = KYO_MANIAC_TEXT
KYO_BOOT_EMIT = kyohud.hud.runtime._maniac_diag_emitted
KYO_BOOT_OBSERVED = kyohud.hud.runtime._maniac_diag_observed
assert(loadstring(KYO_RUNTIME_SOURCE))()
KYO_RELOAD_OPENS = KYO_SENTINEL_OPENS
KYO_RELOAD_CLOSES = KYO_SENTINEL_CLOSES
KYO_RELOAD_ARMED = kyohud.hud.runtime._stoic_trace_enabled == true
KYO_RELOAD_EMIT = kyohud.hud.runtime._maniac_diag_emitted
KYO_RELOAD_OBSERVED = kyohud.hud.runtime._maniac_diag_observed
KYO_RELOAD_TEXT = KYO_MANIAC_TEXT
'''

TARGETED_FULL_SCRIPT = r'''
_KY_maniac_positive(1.1)
KYO_STOIC_PRE = kyohud.hud.runtime._stoic_trace_emitted or 0
KYO_PRIORITY_PRE = kyohud.hud.runtime._priority_trace_emitted or 0
KYO_MANIAC_TEXT = ""
local armor = _P._gauge._armor_bg
assert(armor ~= nil, 'owned armor background must exist')
local bx, by, bw, bh = armor:x(), armor:y(), armor:w(), armor:h()
KYO_BX_STR = tostring(bx)
armor:set_shape(-1, by, bw, bh)
KYO_BAD = _P:verify_perk('maniac')
KYO_BAD_TEXT = KYO_MANIAC_TEXT
armor:set_shape(bx, by, bw, bh)
KYO_MANIAC_TEXT = ""
KYO_RESTORED = _P:verify_perk('maniac')
KYO_RESTORED_FULL = _P:verify()
KYO_RESTORED_TEXT = KYO_MANIAC_TEXT

KYO_MANIAC_TEXT = ""
local real_log = log
log = function() error("injected maniac logger failure") end
armor:set_shape(bx, -1, bw, bh)
local throw_ok, throw_value = pcall(_P.verify_perk, _P, 'maniac')
KYO_THROW_BAD = (throw_ok == true and throw_value == false)
log = real_log
armor:set_shape(bx, by, bw, bh)
KYO_THROW_RESTORED = _P:verify_perk('maniac')

KYO_MANIAC_TEXT = ""
KYO_TARGETED_BEFORE = _P:verify_perk('maniac')
KYO_DOWNS_SAVED = _P._downs_measure_valid
_P._downs_measure_valid = false
KYO_FULL = _P:verify()
KYO_TARGETED_AFTER = _P:verify_perk('maniac')
KYO_FULL_TEXT = KYO_MANIAC_TEXT
_P._downs_measure_valid = KYO_DOWNS_SAVED
KYO_MANIAC_TEXT = ""
KYO_FULL_RESTORED = _P:verify()
KYO_FULL_RESTORED_TEXT = KYO_MANIAC_TEXT
KYO_STOIC_END = kyohud.hud.runtime._stoic_trace_emitted or 0
KYO_PRIORITY_END = kyohud.hud.runtime._priority_trace_emitted or 0
'''

PRIORITY_SCRIPT = r'''
_KY_maniac_positive(1.1)
KYO_MANIAC_TEXT = ""
assert(_RT._apply_native_priority ~= nil,
    'the runtime must expose _apply_native_priority')
local real_priority = _RT._apply_native_priority
KYO_PRIORITY_CALLS = 0
KYO_PRE_PRIORITY_TEXT = nil
KYO_PRE_ROOT_VISIBLE = nil
_RT._apply_native_priority = function(...)
    KYO_PRIORITY_CALLS = KYO_PRIORITY_CALLS + 1
    if KYO_PRE_PRIORITY_TEXT == nil then
        KYO_PRE_PRIORITY_TEXT = KYO_MANIAC_TEXT
        KYO_PRE_ROOT_VISIBLE = _P._root:visible()
    end
    return real_priority(...)
end
_KY_root_visible(false)
_RT:update(_mgr, 1.2, 0.1)
KYO_HID_TEXT = KYO_MANIAC_TEXT
KYO_HID_CALLS = KYO_PRIORITY_CALLS
KYO_HID_LEASE_GONE = _RT._maniac_binding == nil
    or _RT._maniac_binding.leased ~= true
'''

DISABLED_SCRIPT = r'''
KYO_DIS_ENABLED = kyohud.hud.runtime._stoic_trace_enabled
KYO_MANIAC_TEXT = ""
_KY_maniac_positive(1.1)
local armor = _P._gauge._armor_bg
assert(armor ~= nil, 'owned armor background must exist')
local bx, by, bw, bh = armor:x(), armor:y(), armor:w(), armor:h()
armor:set_shape(-1, by, bw, bh)
KYO_DIS_BAD = _P:verify_perk('maniac')
armor:set_shape(bx, by, bw, bh)
KYO_DIS_RESTORED = _P:verify_perk('maniac')
KYO_DIS_TEXT = KYO_MANIAC_TEXT
KYO_DIS_EMIT = kyohud.hud.runtime._maniac_diag_emitted
KYO_DIS_OBSERVED = kyohud.hud.runtime._maniac_diag_observed
KYO_DIS_OPENS = KYO_SENTINEL_OPENS
KYO_DIS_CLOSES = KYO_SENTINEL_CLOSES
'''

LATE_SCRIPT = r'''
KYO_BOOT_TEXT = KYO_MANIAC_TEXT
KYO_MANIAC_TEXT = ""
for i = 1, 120 do
    _RT:update(_mgr, 1.0 + 0.1 * i, 0.1)
end
KYO_IDLE_TEXT = KYO_MANIAC_TEXT
KYO_MANIAC_TEXT = ""
_KY_maniac_positive(10000.5)
KYO_ACTIVATE_TEXT = KYO_MANIAC_TEXT
KYO_MANIAC_TEXT = ""
local armor = _P._gauge._armor_bg
assert(armor ~= nil, 'owned armor background must exist')
local bx, by, bw, bh = armor:x(), armor:y(), armor:w(), armor:h()
local all_refused = true
local t = 10000.6
for i = 1, 16 do
    local v = -(100 + i)
    if i == 2 then v = -101 end
    armor:set_shape(v, by, bw, bh)
    local passed = _P:verify_perk('maniac')
    if passed ~= false then all_refused = false end
    armor:set_shape(bx, by, bw, bh)
    _P:verify_perk('maniac')
    t = t + 0.1
end
KYO_LATE_ALL_REFUSED = all_refused
KYO_LATE_TEXT = KYO_MANIAC_TEXT
KYO_EMIT_END = kyohud.hud.runtime._maniac_diag_emitted
KYO_MANIAC_TEXT = ""
armor:set_shape(-500, by, bw, bh)
KYO_AFTER_CAP_BAD = _P:verify_perk('maniac')
armor:set_shape(bx, by, bw, bh)
KYO_AFTER_CAP_TEXT = KYO_MANIAC_TEXT
assert(loadstring(KYO_RUNTIME_SOURCE))()
KYO_RELOAD_OPENS = KYO_SENTINEL_OPENS
KYO_RELOAD_EMIT = kyohud.hud.runtime._maniac_diag_emitted
armor:set_shape(-600, by, bw, bh)
KYO_RELOAD_BAD = _P:verify_perk('maniac')
armor:set_shape(bx, by, bw, bh)
KYO_RELOAD_TEXT = KYO_MANIAC_TEXT
'''

MARK = "[KyoHUD][ManiacDiag]"
_FIELD = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(\S+)")


def _records(text):
    if not text:
        return []
    return [MARK + part for part in text.split(MARK)[1:]]


def _fields(record):
    return dict(_FIELD.findall(record))


def _sync_records(text):
    out = []
    for record in _records(text):
        fields = _fields(record)
        if fields.get("phase") == "sync" and fields.get("kind") == "maniac":
            out.append(record)
    return out


def _priority_records(text):
    out = []
    for record in _records(text):
        fields = _fields(record)
        if fields.get("phase") == "priority" and fields.get("kind") == "maniac":
            out.append(record)
    return out


def _fixture(absent=False):
    setup = SETUP
    if absent:
        setup += "_KYO_SENTINEL_ABSENT = true\n"
    setup += MANIAC_PREAMBLE
    lua, ok = _lua(setup=setup)
    assert ok, "the real hud chunks must load"
    lua.execute(NATIVE_CLASS_FIXTURE)
    lua.execute('RequiredScript = "lib/managers/hudmanagerpd2"')
    lua.execute(ACTORS)
    lua.execute(SEAM)
    lua.execute(ZERO_INFO_BOOT)
    lua.execute(COMMON)
    return lua


def _assert_single_record(case, text, verifier, phase):
    records = _records(text)
    case.assertEqual(
        len(records), 1,
        f"the {verifier} refusal must be emitted exactly once, got {records}")
    fields = _fields(records[0])
    case.assertEqual(fields.get("kind"), "maniac",
                     "every record must carry kind=maniac")
    case.assertEqual(fields.get("verifier"), verifier,
                     f"the refusal must be labeled verifier={verifier}")
    case.assertEqual(fields.get("phase"), phase,
                     f"the refusal must be labeled phase={phase}")
    case.assertTrue(fields.get("predicate"),
                    "the record must name the first actual failed predicate")
    return fields


class ManiacDiagnosticSentinelTests(unittest.TestCase):
    def test_existing_sentinel_arms_once_waits_silently_and_survives_reload(
            self):
        lua = _fixture()
        lua.globals().KYO_RUNTIME_SOURCE = RUNTIME_PATH.read_text(
            encoding="utf-8-sig")
        lua.execute(SENTINEL_SCRIPT)
        g = lua.globals()

        self.assertEqual(int(g.KYO_SENTINEL_OPENS), 1,
                         "the existing KYO_STOIC_TRACE sentinel must be "
                         "opened once at runtime load")
        self.assertEqual(int(g.KYO_SENTINEL_CLOSES), 1,
                         "the existing sentinel must be closed once at "
                         "runtime load")
        self.assertTrue(bool(g.KYO_ARMED),
                        "an open sentinel must arm RT._stoic_trace_enabled, "
                        "which gates the diagnostic")

        self.assertEqual(_records(g.KYO_BOOT_TEXT), [],
                         "boot with zero known maniac is not maniac-relevant "
                         "and must wait silently: no boot refusal assumption")
        self.assertIsNotNone(
            g.KYO_BOOT_EMIT,
            "the reserved record counter must exist once armed")
        self.assertEqual(int(g.KYO_BOOT_EMIT), 0,
                         "no record may be emitted at boot")
        self.assertIsNotNone(
            g.KYO_BOOT_OBSERVED,
            "the observation counter must exist once armed")

        self.assertEqual(int(g.KYO_RELOAD_OPENS), 1,
                         "a runtime chunk reload must not re-probe the "
                         "sentinel")
        self.assertEqual(int(g.KYO_RELOAD_CLOSES), 1,
                         "a runtime chunk reload must not close the sentinel "
                         "again")
        self.assertTrue(bool(g.KYO_RELOAD_ARMED),
                        "the armed flag must survive a runtime chunk reload")
        self.assertEqual(int(g.KYO_RELOAD_EMIT), int(g.KYO_BOOT_EMIT),
                         "the reserved budget must not be reset by a reload")
        self.assertEqual(int(g.KYO_RELOAD_OBSERVED),
                         int(g.KYO_BOOT_OBSERVED),
                         "the observation counter must not be reset by a "
                         "reload")
        self.assertEqual(g.KYO_RELOAD_TEXT, g.KYO_BOOT_TEXT,
                         "a mere reload must not emit new records")


class ManiacDiagnosticVerifierObservationTests(unittest.TestCase):
    def test_targeted_geometry_and_full_flag_refusals_report_first_predicate(
            self):
        lua = _fixture()
        lua.execute(TARGETED_FULL_SCRIPT)
        g = lua.globals()

        self.assertEqual(int(g.KYO_STOIC_END), int(g.KYO_STOIC_PRE),
                         "isolated direct verifier calls must not make the "
                         "diagnostic feed the ordinary trace counter")
        self.assertEqual(int(g.KYO_PRIORITY_END), int(g.KYO_PRIORITY_PRE),
                         "isolated direct verifier calls must not make the "
                         "diagnostic feed the priority trace counter")

        self.assertIs(bool(g.KYO_BAD), False,
                      "the corrupted armor geometry must fail the targeted "
                      "verifier")
        fields = _assert_single_record(self, g.KYO_BAD_TEXT, "perk",
                                       "pre_priority")
        self.assertEqual(fields.get("property"), "x",
                         "the record must carry the property from the real "
                         f"descriptor, got {fields.get('property')}")
        self.assertEqual(fields.get("expected"), str(g.KYO_BX_STR),
                         "the record must report the exact real expected "
                         f"readback, got {fields.get('expected')}")
        self.assertEqual(fields.get("actual"), "-1",
                         "the record must report the exact real actual "
                         f"readback, got {fields.get('actual')}")
        self.assertTrue(fields.get("index", "").lstrip("-").isdigit(),
                        "the index must be numeric when the branch can read "
                        f"it, got {fields.get('index')}")

        self.assertIs(bool(g.KYO_RESTORED), True,
                      "the exact restoration must certify again")
        self.assertIs(bool(g.KYO_RESTORED_FULL), True,
                      "the restored state must certify the full verifier")
        bad_tuple = (fields.get("verifier"), fields.get("predicate"))
        for record in _records(g.KYO_RESTORED_TEXT):
            restored = _fields(record)
            self.assertNotEqual(
                (restored.get("verifier"), restored.get("predicate")),
                bad_tuple,
                "the restored state must not repeat the refusal")

        self.assertIs(bool(g.KYO_THROW_BAD), True,
                      "a throwing logger must not alter the verifier return")
        self.assertIs(bool(g.KYO_THROW_RESTORED), True,
                      "the throwing logger must not break the restoration")

        self.assertIs(bool(g.KYO_TARGETED_BEFORE), True,
                      "precondition: the targeted verifier certifies before "
                      "the full failure")
        self.assertIs(bool(g.KYO_FULL), False,
                      "the invalidated downs measure must fail the full "
                      "verifier")
        self.assertIs(bool(g.KYO_TARGETED_AFTER), True,
                      "the targeted maniac pass must still certify while the "
                      "full verifier refuses")
        full_fields = _assert_single_record(self, g.KYO_FULL_TEXT, "full",
                                            "pre_priority")
        self.assertTrue(full_fields.get("property"),
                        "the full record must name the failing property")
        self.assertIn("expected", full_fields,
                      "the full record must report the expected value")
        self.assertIn("actual", full_fields,
                      "the full record must report the actual value")

        self.assertIs(bool(g.KYO_FULL_RESTORED), True,
                      "restoring the flag must certify the full verifier")
        for record in _records(g.KYO_FULL_RESTORED_TEXT):
            restored = _fields(record)
            self.assertNotEqual(restored.get("verifier"), "full",
                                "the restored state must not repeat the full "
                                "refusal")


class ManiacDiagnosticSyncPhaseTests(unittest.TestCase):
    def test_hidden_ancestor_refusal_precedes_native_priority(self):
        lua = _fixture()
        lua.execute(PRIORITY_SCRIPT)
        g = lua.globals()

        self.assertGreaterEqual(
            int(g.KYO_HID_CALLS), 1,
            "the update must cross the native priority boundary through the "
            "real _apply_native_priority")
        self.assertIs(bool(g.KYO_HID_LEASE_GONE), True,
                      "the refused maniac lease must be released")

        records = _records(g.KYO_HID_TEXT)
        sync = _sync_records(g.KYO_HID_TEXT)
        priority = _priority_records(g.KYO_HID_TEXT)
        self.assertGreaterEqual(len(sync), 1,
                                f"a sync refusal must be emitted, got "
                                f"{records}")
        self.assertGreaterEqual(len(priority), 1,
                                "the refusal pass must collect a priority "
                                "snapshot")
        for record in sync:
            fields = _fields(record)
            self.assertEqual(fields.get("kind"), "maniac",
                             "every record must carry kind=maniac")
            self.assertEqual(fields.get("verifier"), "sync",
                             "the sync-path refusal must be labeled "
                             "verifier=sync")
            self.assertEqual(fields.get("phase"), "sync",
                             "the sync refusal must be labeled phase=sync")
            self.assertTrue(fields.get("predicate"),
                            "the refusal must name the first actual failed "
                            "predicate")
        self.assertLess(g.KYO_HID_TEXT.index(sync[0]),
                        g.KYO_HID_TEXT.index(priority[0]),
                        "the first sync refusal must precede the first native "
                        "priority snapshot")

        pre = _records(g.KYO_PRE_PRIORITY_TEXT or "")
        pre_sync = [r for r in pre if _fields(r).get("phase") == "sync"]
        pre_priority = [r for r in pre if _fields(r).get("phase") ==
                        "priority"]
        self.assertGreaterEqual(
            len(pre_sync), 1,
            "the sync refusal must already be recorded before the native "
            "priority call runs")
        self.assertEqual(len(pre_priority), 0,
                         "no priority snapshot may exist before the native "
                         "priority call runs")

        observed_visible = "true" if bool(g.KYO_PRE_ROOT_VISIBLE) else "false"
        for record in priority:
            fields = _fields(record)
            self.assertEqual(fields.get("root_visible"), observed_visible,
                             "the snapshot must capture the root visibility "
                             "observed before the native priority call")
            self.assertEqual(fields.get("root_exposed"), "false",
                             "the hidden ancestor must be reported as not "
                             "exposed at the priority boundary")


class ManiacDiagnosticDisabledTests(unittest.TestCase):
    def test_disabled_sentinel_stays_silent_without_behavior_change(self):
        lua = _fixture(absent=True)
        lua.execute(DISABLED_SCRIPT)
        g = lua.globals()

        self.assertFalse(g.KYO_DIS_ENABLED,
                         "an absent sentinel must not arm "
                          "RT._stoic_trace_enabled")
        self.assertEqual(int(g.KYO_DIS_OPENS), 1,
                         "an absent sentinel must still be probed exactly "
                         "once")
        self.assertEqual(int(g.KYO_DIS_CLOSES), 0,
                         "an absent sentinel must not be closed")
        self.assertEqual(_records(g.KYO_DIS_TEXT), [],
                         "a disabled diagnostic must never emit a record, "
                         "even through failing passes")
        self.assertTrue(
            g.KYO_DIS_EMIT is None or int(g.KYO_DIS_EMIT) == 0,
            "a disabled diagnostic must not create or consume the reserved "
            "budget")
        self.assertTrue(
            g.KYO_DIS_OBSERVED is None or int(g.KYO_DIS_OBSERVED) == 0,
            "a disabled diagnostic must not consume observation passes")
        self.assertIs(bool(g.KYO_DIS_BAD), False,
                      "the disabled diagnostic must not change the verifier "
                      "result")
        self.assertIs(bool(g.KYO_DIS_RESTORED), True,
                      "the disabled diagnostic must not change the restored "
                      "certification")


class ManiacDiagnosticBudgetTests(unittest.TestCase):
    def test_late_activation_cap_dedup_and_reload_stop(self):
        lua = _fixture()
        lua.globals().KYO_RUNTIME_SOURCE = RUNTIME_PATH.read_text(
            encoding="utf-8-sig")
        lua.execute(LATE_SCRIPT)
        g = lua.globals()

        self.assertEqual(_records(g.KYO_BOOT_TEXT), [],
                         "boot with zero known maniac must wait silently")
        self.assertEqual(_records(g.KYO_IDLE_TEXT), [],
                         "the 120 pre-activation idle passes must stay silent "
                         "and must not start or consume the pass window")
        self.assertEqual(_records(g.KYO_ACTIVATE_TEXT), [],
                         "the first positive activation must not emit a "
                         "refusal")
        self.assertIs(bool(g.KYO_LATE_ALL_REFUSED), True,
                      "every late corruption must refuse the targeted "
                      "verifier after the long idle stretch")

        late = _records(g.KYO_LATE_TEXT)
        self.assertEqual(len(late), 12,
                         f"the reserved budget must reach its hard cap of "
                         f"twelve records, got {late}")
        for record in late:
            fields = _fields(record)
            self.assertEqual(fields.get("kind"), "maniac",
                             "every record must carry kind=maniac")
            self.assertEqual(fields.get("verifier"), "perk",
                             "the late direct refusals must be labeled "
                             "verifier=perk")
            self.assertEqual(fields.get("phase"), "pre_priority",
                             "direct verifier calls default to "
                             "phase=pre_priority")
            self.assertTrue(fields.get("predicate"),
                            "each record must name its first failed "
                            "predicate")
        duplicates = [r for r in late if _fields(r).get("actual") == "-101"]
        self.assertEqual(len(duplicates), 1,
                         "the repeated identical corruption must be emitted "
                         "exactly once: distinct values only")
        stripped = [record.strip() for record in late]
        for left, right in zip(stripped, stripped[1:]):
            self.assertNotEqual(left, right,
                                "no pass may emit a consecutive duplicate "
                                "record")
        self.assertIsNotNone(g.KYO_EMIT_END,
                             "the reserved counter must track the emissions")
        self.assertEqual(int(g.KYO_EMIT_END), 12,
                         "the counter must respect the hard cap")

        self.assertIs(bool(g.KYO_AFTER_CAP_BAD), False,
                      "corruption must still refuse after the budget is "
                      "exhausted")
        self.assertEqual(_records(g.KYO_AFTER_CAP_TEXT), [],
                         "an exhausted diagnostic must stop permanently")

        self.assertEqual(int(g.KYO_RELOAD_OPENS), 1,
                         "a runtime chunk reload must not re-probe the "
                         "sentinel")
        self.assertEqual(int(g.KYO_RELOAD_EMIT), 12,
                         "the exhausted budget must not be reset by a "
                         "reload")
        self.assertIs(bool(g.KYO_RELOAD_BAD), False,
                      "corruption must still refuse after the reload")
        self.assertEqual(_records(g.KYO_RELOAD_TEXT), [],
                         "the reloaded runtime must not resurrect the "
                         "diagnostic budget")


class ManiacAncestryDiagnosticTests(unittest.TestCase):
    def test_depth_refusal_describes_real_ancestry_once_without_accepting_it(self):
        for mode, terminal in (("self", "self_parent"), ("alias", "self_parent"),
                               ("cycle", "cycle"), ("long", "nil"),
                               ("bounded", "depth_limit")):
            with self.subTest(mode=mode):
                lua = _fixture()
                lua.globals().KYO_CHAIN_MODE = mode
                lua.execute(r'''
_KY_maniac_positive(1.1)
local top = panel_double
local old_parent = top.parent
local calls = 0
local mode = KYO_CHAIN_MODE
if mode == "self" then
    top.parent = function(self) calls=calls+1; return self end
elseif mode == "alias" then
    local mt = {__eq = function(a,b) return a.alias_id == b.alias_id end}
    local function wrapper()
        return setmetatable({alias_id="same_native_node", _alive=true,
            visible=function() return true end, alpha=function() return 1 end,
            name=function() error("optional name unavailable") end,
            parent=function() calls=calls+1; return wrapper() end}, mt)
    end
    top.parent = function() calls=calls+1; return wrapper() end
elseif mode == "cycle" then
    local other = top:panel({name="cycle_peer"})
    top.parent = function() calls=calls+1; return other end
else
    local nodes = {}
    for i=1,(mode=="long" and 35 or 80) do
        nodes[i] = top:panel({name="ancestor_"..i})
    end
    for i=1,#nodes do
        local next_node = nodes[i+1]
        nodes[i].parent = function() calls=calls+1; return next_node end
    end
    top.parent = function() calls=calls+1; return nodes[1] end
end
KYO_MANIAC_TEXT = ""
KYO_CHAIN_REJECTED = _P:verify_perk('maniac') == false
KYO_CHAIN_LOG = KYO_MANIAC_TEXT
local start = calls
assert(_P:verify_perk('maniac') == false)
KYO_SECOND_READS = calls-start
local enabled = _RT._stoic_trace_enabled
_RT._stoic_trace_enabled = false
start = calls
assert(_P:verify_perk('maniac') == false)
KYO_BASE_READS = calls-start
_RT._stoic_trace_enabled = enabled
KYO_CHAIN_LOG_AFTER = KYO_MANIAC_TEXT
 top.parent = old_parent
KYO_CHAIN_RECOVERED = _P:verify_perk('maniac')
''')
                g = lua.globals()
                self.assertTrue(g.KYO_CHAIN_REJECTED)
                self.assertTrue(g.KYO_CHAIN_RECOVERED)
                chain_records = _records(g.KYO_CHAIN_LOG)
                workspace_proof = [
                    record for record in chain_records
                    if _fields(record).get("predicate") == "workspace_proof"]
                self.assertLessEqual(
                    len(workspace_proof), 1,
                    "at most one workspace-proof observation may precede the "
                    f"ancestry refusal, got {workspace_proof}")
                ancestry_records = [
                    record for record in chain_records
                    if _fields(record).get("predicate") == "ancestor_depth"]
                f = _assert_single_record(
                    self, "\n".join(ancestry_records), "perk", "pre_priority")
                self.assertEqual(f["predicate"], "ancestor_depth")
                self.assertEqual(f.get("chain_terminal"), terminal)
                if mode == "alias":
                    self.assertEqual(f["chain_raw_repeat"], "false")
                if mode == "self":
                    self.assertEqual(f["chain_raw_repeat"], "true")
                if mode == "long":
                    self.assertGreater(int(f["chain_hops"]), 32)
                self.assertIn("chain_path", f)
                self.assertLessEqual(int(f["chain_hops"]), 64)
                self.assertIn("chain_observation=after_refusal", g.KYO_CHAIN_LOG)
                self.assertEqual(g.KYO_SECOND_READS, g.KYO_BASE_READS)
                self.assertEqual(g.KYO_CHAIN_LOG_AFTER, g.KYO_CHAIN_LOG)


class ManiacDiagnosticSafetyTests(unittest.TestCase):
    def test_window_expires_after_active_passes_not_idle_time(self):
        lua = _fixture()
        lua.execute(r'''
_KY_maniac_positive(10000)
for i = 1, 125 do _RT:update(_mgr, 10000 + i * .1, .1) end
KYO_WINDOW_OBSERVED = _RT._maniac_diag_observed
KYO_WINDOW_DONE = _RT._maniac_diag_done
KYO_MANIAC_TEXT = ""
local p = _P._gauge._armor_bg
local x,y,w,h = p:x(),p:y(),p:w(),p:h()
p:set_shape(-999,y,w,h)
KYO_WINDOW_RESULT = _P:verify_perk('maniac')
p:set_shape(x,y,w,h)
KYO_WINDOW_TEXT = KYO_MANIAC_TEXT
''')
        g = lua.globals()
        self.assertTrue(g.KYO_WINDOW_DONE)
        self.assertEqual(g.KYO_WINDOW_OBSERVED, 120)
        self.assertFalse(g.KYO_WINDOW_RESULT)
        self.assertEqual(g.KYO_WINDOW_TEXT, "")

    def test_disabled_and_completed_capture_do_not_read_native_leaves(self):
        for absent in (True, False):
            with self.subTest(absent=absent):
                lua = _fixture(absent=absent)
                lua.execute(r'''
local entry = _mgr._teammate_panels[_PP]
local leaf = entry._radial_health_panel:child("radial_info_meter_bg")
local original = leaf.color
KYO_DIAG_READS = 0
leaf.color = function(self)
    KYO_DIAG_READS = KYO_DIAG_READS + 1
    return original(self)
end
if _RT._stoic_trace_enabled then _RT._maniac_diag_done = true end
for i=1,200 do _RT:_maniac_diag_poll(true) end
''')
                self.assertEqual(lua.globals().KYO_DIAG_READS, 0)

    def test_text_height_and_post_priority_are_not_mislabeled(self):
        lua = _fixture()
        lua.execute(r'''
_KY_maniac_positive(1.1)
local text, descriptor
for _, d in ipairs(_P._gauge._expected) do
    if d.text then text, descriptor = d.p, d; break end
end
assert(text and descriptor)
local original = text.text_rect
text.text_rect = function() return 0,0,0,descriptor.h + 20 end
KYO_MANIAC_TEXT = ""
KYO_BAD_HEIGHT = _P:verify()
KYO_HEIGHT_TEXT = KYO_MANIAC_TEXT
text.text_rect = original
assert(_P:verify())
local raw = _RT._coordinate_h5_native_duplicates
_RT._coordinate_h5_native_duplicates = function(self, ...)
    local result = raw(self, ...)
    KYO_MANIAC_TEXT = ""
    local saved = _P._downs_measure_valid
    _P._downs_measure_valid = false
    KYO_POST_RESULT = _P:verify()
    KYO_POST_TEXT = KYO_MANIAC_TEXT
    _P._downs_measure_valid = saved
    assert(_P:verify())
    return result
end
_RT:update(_mgr,1.2,.1)
KYO_PHASE_CLEARED = _RT._maniac_diag_phase == nil
''')
        g = lua.globals()
        self.assertFalse(g.KYO_BAD_HEIGHT)
        f = _assert_single_record(self, g.KYO_HEIGHT_TEXT, "full", "pre_priority")
        self.assertEqual(f["property"], "text_height")
        self.assertGreater(float(f["actual"]), float(f["expected"]))
        self.assertFalse(g.KYO_POST_RESULT)
        _assert_single_record(self, g.KYO_POST_TEXT, "full", "post_priority")
        self.assertTrue(g.KYO_PHASE_CLEARED)

    def test_full_geometry_reports_only_first_failure_with_actual_values(self):
        lua = _fixture()
        lua.execute(r'''
_KY_maniac_positive(1.1)
local p = _P._root
local x,y,w,h = p:x(),p:y(),p:w(),p:h()
KYO_MANIAC_TEXT = ""
KYO_EXPECTED_ROOT_X = tostring(x)
p:set_shape(-90,-91,w,h)
KYO_FULL_GEOM = _P:verify()
KYO_FULL_GEOM_TEXT = KYO_MANIAC_TEXT
p:set_shape(x,y,w,h)
KYO_FULL_GEOM_RECOVERED = _P:verify()
''')
        g = lua.globals()
        self.assertFalse(g.KYO_FULL_GEOM)
        self.assertTrue(g.KYO_FULL_GEOM_RECOVERED)
        f = _assert_single_record(self, g.KYO_FULL_GEOM_TEXT, "full", "pre_priority")
        self.assertEqual(f["property"], "x")
        self.assertEqual(f["expected"], g.KYO_EXPECTED_ROOT_X)
        self.assertEqual(f["actual"], "-90")
        self.assertIn("root_visible", f)
        self.assertIn("source_cache_known", f)


if __name__ == "__main__":
    unittest.main()
