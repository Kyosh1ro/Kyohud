"""Local player/crew verification reuse and void acquisition arity.

The fixture is test_hud_local_h5_lifecycle._local_runtime: player, weapons and
crew are enabled, equipment is disabled, and the globals R/mgr/P/W/C are the
mounted runtime and modules produced by that fixture. The descriptor, hot-helper
and protected-reader reuse contracts are asserted against the real verifiers;
the H5 acquisition path must keep its void return arity.
"""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime


class PlayerPhaseProbeTests(unittest.TestCase):
    def test_acquire_group_keeps_void_return_arity(self):
        """A missing local_ group must stay void (zero returns) on every call."""
        lua = _local_runtime()
        lua.execute(r'''
            R:update(mgr, 10, .05)
            R:update(mgr, 15, .05)
            mounted_arity = select("#",
                R:_h5_acquire_group("local_probe_missing", {}, nil))
            empty_arity = select("#",
                R:_h5_acquire_group("local_p_p", {}, nil))
        ''')
        g = lua.globals()
        self.assertEqual(g.mounted_arity, 0,
                         "RED: _h5_acquire_group must preserve void return arity")
        self.assertEqual(g.empty_arity, 0,
                         "RED: empty targets must keep the void return arity")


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
