"""Stable crew presentation and fresh H5 signatures, using real LuaJIT chunks."""
import unittest

from test_hud_crew_perkdeck_cost import _active


class CrewHarmonyCost(unittest.TestCase):
    def test_timeline_splits_crew_cost_without_reusing_a_prior_paint(self):
        from test_hud_timeline import arm, _local_runtime
        lua = _local_runtime()
        arm(lua)
        lua.execute('''
            local paint, sync = C._present_cards, rt._sync_crew_perkdeck
            C._present_cards = function(...)
                time=time+.012
                return paint(...)
            end
            step(15.1); assert(C._update_ran_now)
            rt._sync_crew_perkdeck = function(...)
                time=time+.011
                return sync(...)
            end
            step(15.108); assert(not C._update_ran_now)
            assert(#log_texts==0)
            step(195)
            local line = log_texts[1]
            assert(line:find('slow_crew_full=1 slow_crew_limited=1',1,true),line)
            assert(line:find('paint:12.00',1,true) and line:find('crew_sync:11.00',1,true),line)
            assert(line:find('h5_sig:',1,true) and #line<1600,line)
            assert(not log_texts[2]:find('paint:12.00',1,true))
        ''')

    def test_collection_storage_never_aliases_a_lease_or_nested_pass(self):
        from test_hud_local_h5_lifecycle import _local_runtime
        lua = _local_runtime()
        lua.execute('''
            local function step(t) R:update(mgr, t, .008) end
            step(2);step(2.01)
            local scratch = assert(R._h5_target_scratch, 'no target reuse')
            local function clean()
                assert(next(scratch)==nil)
                for _,group in pairs(R._h5_groups) do
                    assert(group.targets ~= scratch and #group.targets>0)
                    for i,p in ipairs(group.targets) do assert(group.requests[i].id==p) end
                end
            end
            clean()
            local original = R._sync_damage_feedback
            local entered = false
            R._sync_damage_feedback = function(self, ...)
                if not entered then
                    entered = true
                    assert(not self._h5_target_scratch)
                    self:_coordinate_h5_native_duplicates()
                    assert(self._h5_target_scratch ~= scratch)
                end
                return original(self, ...)
            end
            step(2.02)
            R._sync_damage_feedback = original
            assert(entered and R._h5_target_scratch==scratch)
            clean()
            local held = R._h5_groups.local_p_p.targets
            assert(#held>1 and held[1]==_LOCAL_NAME)
            R:_h5_release_group('local_p_p')
            assert(_LOCAL_NAME:alpha()==.7)
            step(2.11)
            assert(R._h5_groups.local_p_p.targets==scratch and scratch[1]==_LOCAL_NAME)
            assert(R._h5_target_scratch~=scratch and _LOCAL_NAME:alpha()==0)
            step(2.12)
            assert(#scratch==#held and scratch[1]==_LOCAL_NAME)
            local retained, acquire = {}, R._h5_acquire_group
            R._h5_acquire_group = function(self, key, targets, ...)
                retained[key] = targets
                return acquire(self, key, targets, ...)
            end
            step(2.13)
            R._h5_acquire_group = acquire
            step(2.14)
            assert(retained.local_p_p ~= scratch and retained.local_p_p[1]==_LOCAL_NAME)
            assert(#retained.local_p_p==#held and #retained.local_p_w>0)
            R:_release_all_h5()
            assert(not R._h5_target_scratch and _LOCAL_NAME:alpha()==.7)
        ''')

    def test_header_bounds_are_read_once_before_independent_verification(self):
        lua = _active()
        lua.execute('''
            local reads, paints = 0, 0
            local raw = card.update
            local painting = false
            card.update = function(self, ...)
                painting = true
                local ok = raw(self, ...)
                painting = false
                paints = paints + 1
                return ok
            end
            for _, key in ipairs({'_interaction_text', '_status_text'}) do
                local label = card[key]
                for _, dim in ipairs({'w', 'h'}) do
                    local get = label[dim]
                    label[dim] = function(self)
                        if painting then reads = reads + 1 end
                        return get(self)
                    end
                end
            end
            for i=1,30 do R:update(managers.hud, 1.4+i/60, 1/60) end
            assert(paints>0 and paints<30 and C:_verify_render() and shown:visible())
            assert(reads == 4*paints, 'reads='..reads..' paints='..paints)
            local p = card._status_text
            local setter = p.set_shape
            setter(p, 0, 0, 200, 200)
            p.set_shape = function() end
            R:update(managers.hud, 2.1, .1)
            assert(not C._render_verified and not C._root:visible())
            p.set_shape = setter
            R:update(managers.hud, 2.2, .1)
            assert(C:_verify_render() and C._root:visible())
        ''')

    def test_fresh_signature_has_no_per_call_writer_allocation(self):
        lua = _active()
        lua.execute('''
            -- Isolate allocation in this disposable VM, not the game's collector.
            jit.off()
            local cached = R._h5_coord_cache.crew_sig
            for i=1,20 do R:_h5_crew_coverage_signature() end
            collectgarbage('stop')
            local before = collectgarbage('count')
            for i=1,512 do R:_h5_crew_coverage_signature() end
            local bytes = (collectgarbage('count')-before)*1024/512
            collectgarbage('restart')
            local current = R:_h5_crew_coverage_signature()
            assert(#current > 20 and current ~= cached and #current == #cached)
            for i=1,#cached do assert(cached[i] == current[i]) end
            local entry = A._crew_entries[2]
            local previous = entry.occupant_token
            entry.occupant_token = {}
            current = R:_h5_crew_coverage_signature()
            local changed = false
            for i=1,#cached do
                if current[i] == entry.occupant_token and cached[i] == previous then changed = true end
            end
            assert(changed, 'the current occupant must be re-read')
            assert(bytes < 16, 'bytes per signature: '..bytes)
        ''')
