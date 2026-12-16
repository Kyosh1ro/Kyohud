"""Bounded local player/crew phase-probe gate (TEST ONLY, RED on current).

The existing sentinel-gated residual probe must gain five nested phases for the
real local runtime updaters: player_capture, player_render, player_verify,
player_native_acquire and crew_native_acquire. The probe is armed only through
the real KYO_RESIDUAL_PERF sentinel re-execution helper; this test never forces
probe.active or fabricates phase records. Genuine R:update calls perform the 5s
warmup and the 20s capture, then must stop permanently after one report.

The fixture is test_hud_local_h5_lifecycle._local_runtime: player, weapons and
crew are enabled, equipment is disabled, and the globals R/mgr are the mounted
runtime and HUD manager produced by that fixture. Without the sentinel, ordinary
updates must not read the diagnostic clock or log anything.
"""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_residual_probe import (
    INSTALL_CLOCK_AND_LOG_COUNTERS,
    _rearm_with_sentinel,
)

PLAYER_PHASES = (
    "player_capture",
    "player_render",
    "player_verify",
    "player_native_acquire",
    "crew_native_acquire",
)


class PlayerPhaseProbeTests(unittest.TestCase):
    def test_disabled_sentinel_keeps_player_updates_quiet(self):
        """No sentinel: no probe, no os.clock read and no log during R:update."""
        lua = _local_runtime()
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        lua.execute(r'''
            local RT, manager = R, mgr
            probe_is_nil = RT._residual_probe == nil
            settings_ok = kyohud.settings.enable_player == true
                and kyohud.settings.enable_weapons == true
                and kyohud.settings.enable_crew == true
                and kyohud.settings.enable_equipment == false
            modules_ok = kyohud.hud.player._root ~= nil
                and kyohud.hud.weapons._root ~= nil
                and kyohud.hud.crew._root ~= nil
            update_ok, update_err = pcall(function()
                RT:update(manager, 10, .05)
                RT:update(manager, 15, .05)
                RT:update(manager, 15.01, .05)
                RT:update(manager, 15.08, .05)
                RT:update(manager, 35.1, .05)
                RT:update(manager, 36, .05)
            end)
            update_error = tostring(update_err or "")
            clock_reads_after = clock_reads
            log_count_after = #log_texts
        ''')
        g = lua.globals()
        self.assertIs(g.probe_is_nil, True,
                      "without the sentinel, the residual probe must be nil")
        self.assertIs(g.settings_ok, True,
                      "the fixture must keep player/weapons/crew on and equipment off")
        self.assertIs(g.modules_ok, True,
                      "the real player/weapons/crew roots must be mounted")
        self.assertIs(g.update_ok, True,
                      f"ordinary R:update must succeed: {g.update_error}")
        self.assertEqual(g.clock_reads_after, 0,
                         "disabled profiling must not read os.clock during updates")
        self.assertEqual(g.log_count_after, 0,
                         "disabled profiling must not log during updates")

    def test_armed_sentinel_reports_player_phases_then_stops(self):
        """Genuine R:update capture must record every player/crew phase once."""
        lua = _local_runtime()
        _rearm_with_sentinel(lua)
        self.assertEqual(lua.globals()._sentinel_opens, 1,
                         "the runtime chunk must open the sentinel exactly once")
        self.assertEqual(lua.globals()._sentinel_closes, 1,
                         "the runtime chunk must close the sentinel immediately")
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        lua.execute(r'''
            local RT, manager = R, mgr
            local probe = RT._residual_probe
            probe_is_table = type(probe) == "table"
            settings_ok = kyohud.settings.enable_player == true
                and kyohud.settings.enable_weapons == true
                and kyohud.settings.enable_crew == true
                and kyohud.settings.enable_equipment == false

            capture_ok, capture_err = pcall(function()
                RT:update(manager, 10, .05)
                RT:update(manager, 15, .05)
                RT:update(manager, 15.01, .05)
                RT:update(manager, 15.08, .05)
                RT:update(manager, 35.1, .05)
            end)
            capture_error = tostring(capture_err or "")
            capture_done = probe ~= nil and probe.done == true
            capture_active = probe ~= nil and probe.active == true

            local function count_of(name)
                local record = probe and probe.phases and probe.phases[name]
                if type(record) ~= "table" then return -1 end
                return record.count
            end

            phase_counts = {}
            phase_shape_ok = true
            for _, name in ipairs({"player_capture", "player_render",
                "player_verify", "player_native_acquire",
                "crew_native_acquire"}) do
                local record = probe and probe.phases and probe.phases[name]
                phase_counts[name] = count_of(name)
                if type(record) ~= "table"
                    or type(record.count) ~= "number"
                    or type(record.sum) ~= "number"
                    or type(record.max) ~= "number"
                    or record.count < 0
                    or record.sum < 0 or record.max < 0
                    or record.sum ~= record.sum or record.max ~= record.max
                    or record.sum == math.huge or record.sum == -math.huge
                    or record.max == math.huge or record.max == -math.huge then
                    phase_shape_ok = false
                end
            end
            old_player_count = count_of("player")
            old_crew_count = count_of("crew")

            local reports, report_text = 0, ""
            for _, message in ipairs(log_texts) do
                if message:find("[KyoHUD][ResidualProbe]", 1, true) then
                    reports = reports + 1
                    report_text = message
                end
            end
            report_count = reports
            probe_report_text = report_text
            clock_after_capture = clock_reads
            log_after_capture = #log_texts

            later_ok, later_err = pcall(function()
                RT:update(manager, 36, .05)
            end)
            later_error = tostring(later_err or "")
            later_done = probe ~= nil and probe.done == true
            later_active = probe ~= nil and probe.active == true
            clock_after_later = clock_reads
            log_after_later = #log_texts
        ''')
        g = lua.globals()
        self.assertIs(g.probe_is_table, True,
                      "the armed sentinel must create the residual probe")
        self.assertIs(g.settings_ok, True,
                      "the fixture must keep player/weapons/crew on and equipment off")
        self.assertIs(g.capture_ok, True,
                      f"capture frames must run through genuine R:update: {g.capture_error}")
        self.assertIs(g.capture_done, True,
                      "20 game seconds of capture must finish the probe")
        self.assertIs(g.capture_active, False,
                      "a completed probe must be inactive")
        self.assertIs(g.phase_shape_ok, True,
                      "RED: player/crew phases must expose finite non-negative count/sum/max")
        self.assertGreater(int(g.old_player_count), 0,
                           "genuine R:update must record the existing player phase")
        self.assertGreater(int(g.old_crew_count), 0,
                           "genuine R:update must record the existing crew phase")

        for name in PLAYER_PHASES:
            self.assertGreater(
                int(g.phase_counts[name]), 0,
                f"RED: genuine R:update must record {name}")

        self.assertEqual(g.report_count, 1,
                         "exactly one ResidualProbe report must be emitted")
        report_text = str(g.probe_report_text)
        self.assertIn("[KyoHUD][ResidualProbe]", report_text,
                      "the single report must carry the ResidualProbe prefix")
        for name in PLAYER_PHASES:
            self.assertIn(name, report_text,
                          f"the single report must name {name}")

        self.assertIs(g.later_ok, True,
                      f"post-capture R:update must still succeed: {g.later_error}")
        self.assertIs(g.later_done, True,
                      "a completed probe must stay done")
        self.assertIs(g.later_active, False,
                      "a completed probe must stay inactive")
        self.assertEqual(g.clock_after_later, g.clock_after_capture,
                         "no diagnostic os.clock read may occur after completion")
        self.assertEqual(g.log_after_later, g.log_after_capture,
                         "no log may occur after completion")

    def test_acquire_group_keeps_void_return_arity(self):
        """A missing local_ group must stay void with profiling off or active."""
        lua = _local_runtime()
        lua.execute(r'''
            local stamp = R._residual_stamp
            inactive_stamp_calls = 0
            R._residual_stamp = function(self)
                inactive_stamp_calls = inactive_stamp_calls + 1
                return stamp(self)
            end
            R:update(mgr, 10, .05)
            R:update(mgr, 15, .05)
            inactive_stamp_calls = 0
            disabled_arity = select("#",
                R:_h5_acquire_group("local_probe_missing", {}, nil))
            disabled_probe = R._residual_probe ~= nil
        ''')
        g = lua.globals()
        self.assertEqual((g.disabled_arity, g.disabled_probe,
                          g.inactive_stamp_calls), (0, False, 0),
                         "RED: unarmed profiling must stay void and un-stamped")
        lua = _local_runtime()
        _rearm_with_sentinel(lua)
        lua.execute(r'''
            R:update(mgr, 10, .05)
            R:update(mgr, 15, .05)
            armed_active = R._residual_probe.active == true
            armed_arity = select("#",
                R:_h5_acquire_group("local_probe_missing", {}, nil))
        ''')
        g = lua.globals()
        self.assertIs(g.armed_active, True, "5s warmup must activate capture")
        self.assertEqual(g.armed_arity, 0,
                         "RED: active capture must preserve void arity")


    def test_verify_reuses_one_descriptor_and_rejects_drift(self):
        """Positive baseline, one descriptor across 20 verifies, keyed drift.
        A varargs-only wrapper collects the descriptor identities returned by
        the real P._desired_layout during 20 direct successful P:verify calls;
        exactly one must be distinct (old production allocates 20, 300 for 100
        runtime updates). Without a render: an in-place layout cache shift
        rejects the unchanged root until restored; actual condition
        text/geometry drift under the same desired key is rejected and
        restored; a downs metrics height bump exercises the key; plain calls
        do not share root tables.
        """
        lua = _local_runtime()
        lua.execute(r'''
            baseline_ok = P:verify() == true
            local original, seen = P._desired_layout, {}
            P._desired_layout = function(self, ...)
                local dl = original(self, ...); seen[#seen + 1] = dl; return dl
            end
            verify_all_ok = true
            for _ = 1, 20 do if P:verify() ~= true then verify_all_ok = false end end
            P._desired_layout = original
            local unique = {}
            for _, dl in ipairs(seen) do unique[dl] = true end
            local distinct = 0; for _ in pairs(unique) do distinct = distinct + 1 end
            descriptor_calls, descriptor_distinct = #seen, distinct
            local lc, cond = P._layout_cache, P._condition_text
            local saved_x = lc.x
            lc.x = saved_x + 2
            rejects_shifted_cache_x = P:verify() == false
            lc.x = saved_x; restores_after_x = P:verify() == true
            local saved_text = cond:text()
            cond:set_text("KYOHUD_DRIFT")
            rejects_text_drift = P:verify() == false
            cond:set_text(saved_text); restores_after_text = P:verify() == true
            local sx, sy, sw, sh = cond:x(), cond:y(), cond:w(), cond:h()
            cond:set_shape(sx + 3, sy, sw, sh)
            rejects_geometry_drift = P:verify() == false
            cond:set_shape(sx, sy, sw, sh)
            restores_after_geometry = P:verify() == true
            local m = P._downs_metrics
            rejects_metrics, restores_metrics = false, false
            if m and m.height ~= nil then
                local saved_h = m.height; m.height = saved_h + 2
                rejects_metrics = P:verify() == false; m.height = saved_h
                restores_metrics = P:verify() == true
            end
            local dl1, dl2 = P:_desired_layout(), P:_desired_layout()
            plain_calls_unshared = dl1 ~= nil and dl2 ~= nil
                and dl1.root ~= nil and dl2.root ~= nil and dl1.root ~= dl2.root
        ''')
        g = lua.globals()
        self.assertIs(g.baseline_ok, True, "fresh fixture must certify the player render")
        self.assertIs(g.verify_all_ok, True, "all 20 direct verify calls must succeed")
        self.assertGreaterEqual(int(g.descriptor_calls), 1, "verify must consult the desired layout")
        self.assertEqual(int(g.descriptor_distinct), 1, "RED: 20 verifies must yield one distinct descriptor")
        self.assertIs(g.rejects_shifted_cache_x, True, "cache shift must reject the unchanged root")
        self.assertIs(g.restores_after_x, True, "restoring x must certify again without a render")
        self.assertIs(g.rejects_text_drift, True, "condition text drift must be rejected")
        self.assertIs(g.restores_after_text, True, "restored condition text must certify again")
        self.assertIs(g.rejects_geometry_drift, True, "condition geometry drift must be rejected")
        self.assertIs(g.restores_after_geometry, True, "restored geometry must certify again")
        self.assertIs(g.rejects_metrics, True, "metrics height bump must exercise the key")
        self.assertIs(g.restores_metrics, True, "restored metrics height must certify again")
        self.assertIs(g.plain_calls_unshared, True, "plain calls must not share root tables")


    def test_verify_reuses_hot_helpers(self):
        """Call-hook identity gate over 20 successful real P:verify calls.
        On the settled fixture (one positive certification with the real
        verifier first), a Lua call hook — jit.off() plus
        debug.sethook(..., "c") — records debug.getinfo(2, "nf") table keys
        retained by func for exactly chk_geom, chk_visible, chk_font_size,
        chk_text and chk_text_item. The verified baseline is that every name
        executes over 20 successful calls with 20 unique function objects
        (closures rebuilt inside P:verify per call). The gate therefore
        requires five helpers observed and 1 distinct function per helper —
        not an actual clock or GC threshold and not an absence shortcut. The
        hook is cleared immediately after the exercise and the verifier is
        never substituted.
        """
        lua = _local_runtime()
        lua.execute(r'''
            baseline_ok = P:verify() == true
            local helper_names = {"chk_geom", "chk_visible", "chk_font_size",
                "chk_text", "chk_text_item"}
            local helper_keys = {}
            for _, name in ipairs(helper_names) do helper_keys[name] = true end
            local retained = {}
            jit.off()
            debug.sethook(function()
                local info = debug.getinfo(2, "nf")
                local name = info and info.name
                if name ~= nil and helper_keys[name] then
                    local bucket = retained[name]
                    if bucket == nil then bucket = {}; retained[name] = bucket end
                    bucket[info.func] = true
                end
            end, "c")
            local exercise_ok = true
            local exercise_status, exercise_err = pcall(function()
                for _ = 1, 20 do
                    if P:verify() ~= true then exercise_ok = false end
                end
            end)
            debug.sethook()
            exercise_success = exercise_status == true and exercise_ok
            exercise_error = tostring(exercise_err or "")
            distinct_counts = {}
            local observed = true
            local one_per_helper = true
            for _, name in ipairs(helper_names) do
                local bucket = retained[name]
                local distinct = 0
                if bucket ~= nil then
                    for _ in pairs(bucket) do distinct = distinct + 1 end
                end
                distinct_counts[name] = distinct
                if distinct < 1 then observed = false end
                if distinct ~= 1 then one_per_helper = false end
            end
            five_helpers_observed = observed
            one_distinct_per_helper = one_per_helper
        ''')
        g = lua.globals()
        self.assertIs(g.baseline_ok, True,
                      "the settled fixture must certify with the real verifier")
        self.assertIs(g.exercise_success, True,
                      f"all 20 hooked verify calls must succeed: {g.exercise_error}")
        self.assertIs(g.five_helpers_observed, True,
                      "RED: every hot helper name must execute during the exercise")
        self.assertIs(g.one_distinct_per_helper, True,
                      "RED: each helper must retain exactly 1 distinct function "
                      "object, not 20 fresh closures rebuilt per verify call")
        for name in ("chk_geom", "chk_visible", "chk_font_size",
                     "chk_text", "chk_text_item"):
            self.assertGreaterEqual(
                int(g.distinct_counts[name]), 1,
                f"{name} must be observed by the call hook")


    def test_full_gauge_verify_reuses_protected_reader(self):
        """The full verifier must keep one protected reader and reread live data."""
        lua = _local_runtime()
        lua.execute(r'''
            assert(P:verify() == true)
            local armor = P._gauge.armor_fill
            local raw_x, raw_pcall = armor.x, pcall
            local current, readers, reads = nil, {}, 0
            local function pack(...) return {n = select("#", ...), ...} end
            armor.x = function(self, ...)
                reads = reads + 1
                assert(current ~= nil, "armor_fill.x must run protected")
                readers[current] = true
                return raw_x(self, ...)
            end
            pcall = function(fn, ...)
                local previous = current
                current = fn
                local result = pack(raw_pcall(fn, ...))
                current = previous
                return unpack(result, 1, result.n)
            end
            jit.off()
            gauge_calls_ok, gauge_error = raw_pcall(function()
                for _ = 1, 20 do assert(P:verify() == true) end
            end)
            pcall, armor.x = raw_pcall, raw_x
            gauge_reads, gauge_readers = reads, 0
            for _ in pairs(readers) do gauge_readers = gauge_readers + 1 end
            armor.x = function() error("broken armor getter") end
            gauge_rejected = P:verify() == false
            armor.x = raw_x
            gauge_recovered = P:verify() == true
        ''')
        g = lua.globals()
        self.assertIs(g.gauge_calls_ok, True, g.gauge_error)
        self.assertEqual(g.gauge_reads, 20)
        self.assertIs(g.gauge_rejected, True)
        self.assertIs(g.gauge_recovered, True)
        self.assertEqual(g.gauge_readers, 1)

    def test_targeted_gauge_verify_reuses_protected_reader(self):
        from test_hud_perk_native_writes import fixture
        lua = fixture()
        lua.execute(r'''
            local gauge = _P._gauge
            local armor = gauge.armor_fill
            local raw_parent, raw_pcall = armor.parent, pcall
            local current, readers, reads = nil, {}, 0
            local function pack(...) return {n = select("#", ...), ...} end
            armor.parent = function(self, ...)
                reads = reads + 1
                assert(type(current) == "function", "live parent read must run protected")
                readers[current] = true
                return raw_parent(self, ...)
            end
            pcall = function(fn, ...)
                local previous = current
                current = fn
                local result = pack(raw_pcall(fn, ...))
                current = previous
                return unpack(result, 1, result.n)
            end
            local ok, err = raw_pcall(function()
                for _ = 1, 8 do assert(gauge:verify_perk("maniac") == true) end
            end)
            pcall, armor.parent = raw_pcall, raw_parent
            assert(ok, err)
            assert(reads == 8, "the parent must be read during every certification")
            armor.parent = function() error("broken owned parent getter") end
            assert(gauge:verify_perk("maniac") == false)
            armor.parent = raw_parent
            assert(gauge.armor_fill == armor and gauge:verify_perk("maniac") == true)
            local distinct = 0
            for _ in pairs(readers) do distinct = distinct + 1 end
            assert(distinct == 1, "targeted certifier protected readers: " .. distinct)
        ''')

    def test_verify_perk_reuses_one_layout_and_rereads_geometry(self):
        """Reuse pure geometry without reusing a certification.
        The real perk_native_writes fixture boots the runtime and defines the
        real P. The actual G:apply_info_meter / G:apply_dodge paths publish the
        positive sources and the real P:verify_perk certifies both kinds. A
        varargs-only wrapper forwards all arguments to the real P._desired_layout
        and records the returned table identities across 20 paired real
        verify_perk("maniac")/verify_perk("dodge") calls: exactly 40 wrapper
        calls must yield one distinct layout table (RED: 40 fresh tables today).
        With the wrapper restored, the unchanged geometry must be re-read: a
        shifted _P._root shape must make Maniac reject without any rerender and
        certify again once restored; a shifted _P._layout_cache.x must make
        Dodge reject and certify again once restored; two plain
        P._desired_layout() calls must not share their root tables. The final
        distinct-identity assertion comes last. No verifier is stubbed and no
        expected state is written.
        """
        from test_hud_perk_native_writes import fixture
        lua = fixture()
        lua.execute(r'''
            local P = _P
            local G = P._gauge
            assert(G ~= nil, "owned player gauge must exist")
            assert(G:apply_info_meter({known = true, current = .6, total = .8, max = 1}) == true,
                "actual apply_info_meter must accept the positive .6/.8/1 source")
            assert(G:apply_dodge(.55, true) == true,
                "actual apply_dodge must accept the positive .55 source")
            maniac_positive = P:verify_perk("maniac") == true
            dodge_positive = P:verify_perk("dodge") == true

            local original, seen = P._desired_layout, {}
            P._desired_layout = function(self, ...)
                local dl = original(self, ...); seen[#seen + 1] = dl; return dl
            end
            local raw_parent = P._root.parent
            local root_reads = 0
            P._root.parent = function(self, ...)
                root_reads = root_reads + 1
                return raw_parent(self, ...)
            end
            paired_ok = true
            for _ = 1, 20 do
                if P:verify_perk("maniac") ~= true
                    or P:verify_perk("dodge") ~= true then
                    paired_ok = false
                end
            end
            P._root.parent = raw_parent
            root_reads_during_pairs = root_reads
            P._desired_layout = original
            local unique = {}
            for _, dl in ipairs(seen) do unique[dl] = true end
            local distinct = 0; for _ in pairs(unique) do distinct = distinct + 1 end
            descriptor_calls, descriptor_distinct = #seen, distinct

            local renders = 0
            local raw_render = P.render
            P.render = function(self, ...)
                renders = renders + 1
                return raw_render(self, ...)
            end
            local root = P._root
            local rx, ry, rw, rh = root:x(), root:y(), root:w(), root:h()
            root:set_shape(rx + 3, ry, rw, rh)
            rejects_shifted_root = P:verify_perk("maniac") == false
            root:set_shape(rx, ry, rw, rh)
            restores_after_root = P:verify_perk("maniac") == true
            local lc = P._layout_cache
            local saved_x = lc.x
            lc.x = saved_x + 3
            rejects_shifted_cache_x = P:verify_perk("dodge") == false
            lc.x = saved_x
            restores_after_cache_x = P:verify_perk("dodge") == true
            P.render = raw_render
            renders_during_drift = renders

            local dl1, dl2 = P:_desired_layout(), P:_desired_layout()
            plain_roots_unshared = dl1 ~= nil and dl2 ~= nil
                and dl1.root ~= nil and dl2.root ~= nil and dl1.root ~= dl2.root
        ''')
        g = lua.globals()
        self.assertIs(g.maniac_positive, True,
                      "real verify_perk(maniac) must certify the positive source")
        self.assertIs(g.dodge_positive, True,
                      "real verify_perk(dodge) must certify the positive source")
        self.assertIs(g.paired_ok, True,
                      "all 20 paired real verify_perk calls must succeed")
        self.assertEqual(int(g.descriptor_calls), 40,
                         "20 paired verify_perk calls must consult the desired "
                             "layout exactly 40 times")
        self.assertEqual(int(g.root_reads_during_pairs), 40,
                         "RED: 20 paired verify_perk calls must read the root "
                             "exactly once per successful verify (80 before)")
        self.assertIs(g.rejects_shifted_root, True,
                      "a shifted root shape must reject Maniac on re-read")
        self.assertIs(g.restores_after_root, True,
                      "restored root geometry must certify Maniac again")
        self.assertIs(g.rejects_shifted_cache_x, True,
                      "a shifted layout cache x must reject Dodge on re-read")
        self.assertIs(g.restores_after_cache_x, True,
                      "restored layout cache x must certify Dodge again")
        self.assertEqual(int(g.renders_during_drift), 0,
                         "the rejection/restore cycle must not trigger a rerender")
        self.assertIs(g.plain_roots_unshared, True,
                      "plain desired-layout calls must not share root tables")
        self.assertEqual(int(g.descriptor_distinct), 1,
                         "RED: 20 paired verify_perk calls must reuse one "
                             "distinct layout table (40 fresh tables today)")


if __name__ == "__main__":
    unittest.main()
