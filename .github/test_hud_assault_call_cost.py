"""Exercise the assault renderer's Diesel call boundary on the real Lua chunk."""
import unittest

from test_hud_assault_render import _lua_with_assault_state
from test_hud_assault_verify_reads import MOUNT_WARM


# Reach the actual local functions through the consumers that execute them;
# don't add public test hooks to the mod. Each fixture has a fresh Lua VM.
HELPERS = r'''
local A = kyohud.hud.assault
local function up(fn, name)
    for i = 1, 100 do
        local k, v = debug.getupvalue(fn, i)
        if k == name then return v end
        if not k then break end
    end
    error('missing assault helper: ' .. name)
end
local safe = up(A._update_title, 'a_safe_call')
local read = up(A._verify_light_root, 'a_read_method')
local rect = up(A._verify_light_text, 'a_read_text_rect')
local function pack(...) return {n=select('#', ...), ...} end
'''

COST = r'''
local kind = ...
local raw, seq, active = pcall, 0, nil
local lookups, calls, at_lookup, at_call = 0, 0, nil, nil
local obj
obj = setmetatable({}, {__index = function(self, key)
    assert(self == obj and key == (kind == 'rect' and 'text_rect' or 'probe'))
    lookups, at_lookup = lookups + 1, active
    return function(receiver, ...)
        assert(receiver == obj)
        calls, at_call = calls + 1, active
        if kind == 'safe' then
            assert(select('#', ...) == 3 and select(1, ...) == nil
                and select(2, ...) == 9 and select(3, ...) == nil)
        else assert(select('#', ...) == 0) end
        return false, nil, 13, 17, 'extra'
    end
end})
local function unwind(previous, ...) active = previous; return ... end
pcall = function(fn, ...)
    local previous = active
    seq = seq + 1; active = seq
    return unwind(previous, raw(fn, ...))
end
local result
if kind == 'safe' then result = pack(safe(obj, 'probe', nil, 9, nil))
elseif kind == 'read' then result = pack(read(obj, 'probe'))
else result = pack(rect(obj)) end
pcall = raw
assert(result[1] == (kind == 'safe' and 'ok' or true) and result[2] == false)
assert(result.n == (kind == 'rect' and 5 or 2))
if kind == 'rect' then assert(result[3] == nil and result[4] == 13 and result[5] == 17) end
return lookups, calls, seq, at_lookup, at_call
'''

CONTRACT = r'''
local obj = {}
local function failure(target, status)
    local s, r, t = pack(safe(target, 'get')), pack(read(target, 'get')), pack(rect(target))
    assert(s.n == 2 and s[1] == status and s[2] == nil)
    assert(r.n == 1 and r[1] == false and t.n == 1 and t[1] == false)
end
failure(nil, 'missing'); failure(obj, 'missing')
obj.get, obj.text_rect = true, true; failure(obj, 'missing')
local function broken() error('unreadable') end
obj.get, obj.text_rect = broken, broken; failure(obj, 'error')
obj.get, obj.text_rect = nil, nil
setmetatable(obj, {__index=broken}); failure(obj, 'error')
setmetatable(obj, nil)
obj.get = function() return nil, 'not the first result' end
obj.text_rect = function() return 0, 2, nil, nil end
local s, r, t = pack(safe(obj,'get')), pack(read(obj,'get')), pack(rect(obj))
assert(s.n == 2 and s[1] == 'ok' and s[2] == nil)
assert(r.n == 2 and r[1] == true and r[2] == nil)
assert(t.n == 5 and t[1] == true and t[2] == 0 and t[3] == 2 and t[4] == nil and t[5] == nil)
'''


class AssaultCallCostTests(unittest.TestCase):
    def test_title_opacity_and_ink_are_read_once_and_fail_closed_in_both_checks(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        lua.execute('''
            local a=kyohud.hud.assault
            for _,check in ipairs({a._verify_render_light,a._verify_render}) do
                for _,p in ipairs({a._title_panel,a._title_a,a._title_b}) do
                    local alpha,n=p.alpha,0
                    function p:alpha() n=n+1; return alpha(self) end
                    assert(check(a) and n==1, 'title alpha reads: '..n)
                    p:set_alpha(.6); assert(not check(a)); p:set_alpha(1)
                    p.alpha=alpha
                    assert(check(a))
                end
                local p=a._ticker_b
                local color=p.color
                function p:color() return setmetatable({}, {__index=function() error('detached color') end}) end
                assert(not check(a))
                p.color=color
                assert(check(a))
            end
        ''')

    def test_each_banner_publication_resolves_one_consistent_difficulty(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        lua.execute('''
            local a=kyohud.hud.assault
            local n=0
            function a:_resolve_banner_difficulty()
                n=n+1
                return 'Test '..n
            end
            for i=1,2 do
                a:_sync_ticker_text()
                assert(n==i and a._cached_label_key=='difficulty' and a._ticker_a:text()=='Test '..i, n)
            end
        ''')

    def test_full_check_reuses_only_current_counter_dimensions_and_stable_readers(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        result = lua.execute('''
            local a=kyohud.hud.assault
            assert(a:_verify_render() and a._native_acquired)
            local parts={a._root_panel,a._bg_rect,a._ticker_panel,a._ticker_a,a._ticker_b,
                a._hostages_prim,a._converted_prim,a._hostages_bg,a._converted_bg,a._hostages_icon,a._converted_icon,
                a._title_panel,a._title_a,a._title_b}
            local rects,shapes=0,0
            local function shape(p)
                shapes=shapes+1
                return p._x,p._y,p._w,p._h
            end
            for i=1,#parts do parts[i].shape=shape end
            for i=6,7 do
                local read=parts[i].text_rect
                parts[i].text_rect=function(p) rects=rects+1; return read(p) end
            end
            local raw,seen,first,n=pcall,{},0,0
            pcall=function(f,...)
                if not seen[f] then seen[f]=true;n=n+1 end
                return raw(f,...)
            end
            for i=1,20 do
                assert(a:_verify_render())
                if i==1 then first=n end
            end
            pcall=raw
            local reads,boxes=rects,shapes
            local p=a._converted_prim
            local parent=p._parent
            p._parent=a._ticker_panel; assert(not a:_verify_render()); p._parent=parent
            p.shape=function() return p._x+5,p._y,p._w,p._h end
            local drift=a:_verify_render()
            p.shape=shape; assert(a:_verify_render())
            return reads,boxes,n-first,drift
        ''')
        self.assertEqual(result, (20*2, 20*14, 0, False))

    def test_replaced_frame_leaf_cannot_validate_the_previous_native_set(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        lua.execute('''
            local a=kyohud.hud.assault
            local targets=a._native_targets
            assert(a._native_acquired and a:_try_acquire_native())
            local box=targets.hostage_bg
            local old=box:child('left_top')
            assert(old==targets.hostage_bg_leaves[2] and not old:visible())
            local new=box:rect({name='left_top',visible=true})
            assert(new~=old and new:visible())
            a:update(managers.hud,_t,1/60)
            assert(old:visible() and not kyohud.hud.native_visibility._whitelist[old])
            assert(a._native_acquired and a._native_targets.hostage_bg_leaves[2]==new and not new:visible())
            assert(a:_release_native() and new:visible())
        ''')

    def test_partial_frame_rebuild_cannot_hide_a_concurrent_external_write(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        lua.execute('''
            local a=kyohud.hud.assault
            local targets=a._native_targets
            assert(a._native_acquired and targets.text_panel:alpha()==0)
            targets.text_panel:set_alpha(.61)
            local new=targets.hostage_bg:rect({name='left_top',visible=true})
            for i=1,3 do
                a:update(managers.hud,_t+i/60,1/60)
                assert(not a._native_acquired and not a._root_panel:visible())
                assert(targets.text_panel:alpha()==.61 and new:visible())
            end
        ''')

    def test_optional_assault_capture_waits_for_a_live_wave_and_stops_once(self):
        lua, ok = _lua_with_assault_state(assault_mode=False)
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        from test_hud_residual_probe import INSTALL_REPORT_LOG
        lua.execute(INSTALL_REPORT_LOG + '''
            local rt,a,m=kyohud.hud.runtime,kyohud.hud.assault,managers.hud
            local reads,reports=0,log_texts
            function os.clock() reads=reads+1; return reads*.001 end
            local player={_alive=true}
            managers.player=managers.player or {}
            function managers.player:player_unit() return player end
            local open=io.open
            function io.open(path)
                if path==ModPath..'KYO_RESIDUAL_PERF' or path==ModPath..'KYO_ASSAULT_PERF' then
                    return {close=function() end}
                end
            end
            rt:_residual_load(); io.open=open
            local p=rt._residual_probe
            assert(p and p.mode=='assault' and rt:_residual_player_alive())
            rt:update(m,2,.01); rt:update(m,33,.01); rt:update(m,200,.01)
            assert(not a._state.active and not p.active and not p.done and reads==0 and #reports==0)
            managers.groupai:state()._assault_mode=true
            m:sync_start_assault(7)
            assert(a._state.active)
            rt:update(m,201,.01); rt:update(m,201.01,.01)
            assert(p.active and p.capture_start==201 and a._render_verified and a._native_acquired)
            assert(p.phases.assault_verify_full.count>0 and p.phases.assault_verify_light.count>0)
            assert(p.phases.assault_native.count==2 and p.phases.runtime.count==2 and reads>0)
            rt:update(m,221,.01)
            assert(p.done and #reports==1 and reports[1]:find('mode=assault',1,true))
            local stop=reads
            rt:update(m,250,.01); assert(reads==stop and #reports==1)
        ''')

    def test_light_geometry_takes_one_fresh_shape_per_object_and_rejects_bad_results(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        lua.execute('''
            local a=kyohud.hud.assault
            local parts={a._root_panel,a._ticker_panel,a._ticker_a,a._ticker_b,
                a._title_panel,a._title_a,a._title_b}
            local function shape(p)
                p.reads=p.reads+1
                return p._x,p._y,p._w,p._h
            end
            for i=1,7 do parts[i].reads=0; parts[i].shape=shape end
            assert(a:_verify_render_light())
            for i=1,7 do
                local p=parts[i]
                assert(p.reads==1,'missing compound read '..i)
            end
            for i=1,7 do
                local p=parts[i]
                p.shape=function() return p._x,p._y,nil,p._h end
                assert(not a:_verify_render_light())
                p.shape=function() error('lost shape') end
                assert(not a:_verify_render_light())
                p.shape=shape
                assert(a:_verify_render_light())
            end
        ''')

    def test_steady_assault_protects_fresh_targets_with_stable_readers(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        counts = lua.execute('''
            local a=kyohud.hud.assault
            assert(a._native_acquired and a._render_verified and #a._native_requests==14)
            local raw,seen,first=pcall,{},0
            local n=0
            pcall=function(f,...)
                if not seen[f] then seen[f]=true;n=n+1 end
                return raw(f,...)
            end
            for i=1,20 do
                assert(a:_verify_render_light() and a:_try_acquire_native())
                if i==1 then first=n end
            end
            pcall=raw
            local corner=managers.hud._hud_assault_corner
            local obj=corner._hostages_bg_box:child('right_bottom')
            local parent=obj.parent
            obj.parent=function() error('late stale parent') end
            assert(not a:_resolve_native_targets())
            obj.parent=parent
            assert(a:_resolve_native_targets().hostage_bg_leaves[5]==obj)
            return first,n
        ''')
        self.assertGreater(counts[0], 0)
        self.assertEqual(counts[0], counts[1])

    def test_light_verifier_measures_each_lane_once_and_detects_drift(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM)
        lua.execute('''
            local a=kyohud.hud.assault
            local reads={}
            for _,p in ipairs({a._ticker_a,a._ticker_b}) do
                reads[p]={}
                for _,key in ipairs({'x','w','text_rect'}) do
                    local read=p[key]
                    reads[p][key]=0
                    p[key]=function(self,...) reads[self][key]=reads[self][key]+1; return read(self,...) end
                end
            end
            for i=1,20 do assert(a:_verify_render_light()) end
            for _,r in pairs(reads) do for k,n in pairs(r) do assert(n==20,k..' '..n) end end
            local p=a._ticker_a
            local x=p:x(); p:set_x(x+9); assert(not a:_verify_render_light()); p:set_x(x)
            assert(a:_verify_render_light())
            p.text_rect=function() return 0,0,0,12 end
            assert(not a:_verify_render_light())
        ''')

    def test_one_protected_scope_per_lookup_and_invocation(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        for kind in ('safe', 'read', 'rect'):
            with self.subTest(operation=kind):
                self.assertEqual(lua.execute(HELPERS + COST, kind), (1, 1, 1, 1, 1))

    def test_missing_throwing_and_repaired_method_keep_status_and_arity(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(HELPERS + CONTRACT)

    def test_wave_received_before_owned_panel_is_replayed_at_mount(self):
        lua, ok = _lua_with_assault_state(assault_mode=False, assault_number=0)
        self.assertTrue(ok)
        lua.execute('''
            local a, m = kyohud.hud.assault, managers.hud
            assert(a._root_panel == nil)
            m:sync_start_assault(7)
            assert(a._root_panel == nil and m._hud_assault_corner._wave_number == 7)
            assert(a._event_manager == m and a._event_has_active and a._event_active
                and a._event_has_number and a._event_number == 7)
            kyohud.hud.runtime:update(m, 1, 1/60)
            assert(a._state.active and a._state.number == 7 and a._render_verified
                and a._native_acquired and a._root_panel:visible())
        ''')
