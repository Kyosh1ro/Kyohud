"""Native perk writer boundaries: conflicts, lifecycle and coroutine semantics."""
from pathlib import Path
import unittest

from test_hud_player import _lua
from test_hud_player_delayed_replacement import SETUP
from test_hud_local_maniac_dodge import NATIVE_CLASS_FIXTURE, PRELIM

ROOT = Path(__file__).resolve().parents[1]
SEAM = (ROOT / "lua/hud/perk_native_writes.lua").read_text(encoding="utf-8-sig")
ACTORS = (ROOT / "lua/hud/actors.lua").read_text(encoding="utf-8-sig")


def _boot(pre_update=""):
    text = PRELIM + "\n_chain = mount_positive()\n"
    if pre_update:
        text += pre_update + "\n"
    text += ("_RT, _P, _mgr, _PP = RT, P, mgr, PP\n"
             "RT:update(mgr, 1.0, 0.1)\n"
             "assert(P._root:visible() and P:verify(), 'positive setup')\n")
    return text


BOOT = _boot()
DODGE_BOOT = _boot(
    "mgr:set_teammate_custom_radial(PP, {current=.7,total=1})")

# Zero-start Maniac source: the PM scalars and the actual native relay both
# publish 0/0 before the first runtime update, the initial zero tween is
# settled so both native info leaves stay hidden, and the initial tick renders
# a positive owned baseline without any Maniac lease or binding.
ZERO_INFO_BOOT = _boot(
    "_KY_INFO_CURRENT = 0\n"
    "_KY_INFO_TOTAL = 0\n"
    "mgr:set_info_meter(PP, {current = 0, total = 0, max = 1})\n"
    "_KY_step_animations(.3)\n")

COUNTERS = r'''
function _perk_counters_install()
    local rt = _RT
    local nv = kyohud.hud.native_visibility
    local P = _P
    _perk_counts = {nv_acquire = 0, nv_release = 0,
        h5_acquire = 0, h5_release = 0, verify = 0}
    _perk_raw = {nv_acquire = nv.acquire, nv_release = nv.release,
        h5_acquire = rt._h5_acquire_group, h5_release = rt._h5_release_group,
        verify = P.verify}
    nv.acquire = function(self, owner, generation, requests)
        _perk_counts.nv_acquire = _perk_counts.nv_acquire + 1
        return _perk_raw.nv_acquire(self, owner, generation, requests)
    end
    nv.release = function(self, owner, generation)
        _perk_counts.nv_release = _perk_counts.nv_release + 1
        return _perk_raw.nv_release(self, owner, generation)
    end
    rt._h5_acquire_group = function(self, group_key, targets, source_id, property)
        _perk_counts.h5_acquire = _perk_counts.h5_acquire + 1
        return _perk_raw.h5_acquire(self, group_key, targets, source_id, property)
    end
    rt._h5_release_group = function(self, group_key)
        _perk_counts.h5_release = _perk_counts.h5_release + 1
        return _perk_raw.h5_release(self, group_key)
    end
    P.verify = function(self, ...)
        _perk_counts.verify = _perk_counts.verify + 1
        return _perk_raw.verify(self, ...)
    end
end
'''

RECEIPT = r'''
function _perk_receipt_leaked()
    if _RT ~= nil then
        for key, value in pairs(_RT) do
            if type(key) == "string" and key:lower():find("receipt", 1, true)
                and (type(value) == "table" or value == true) then
                return true
            end
        end
    end
    local recs = _RT and _RT._perk_native_records
    if type(recs) == "table" then
        for _, rec in pairs(recs) do
            if type(rec) == "table" then
                for key, value in pairs(rec) do
                    if type(key) == "string" and key:lower():find("receipt", 1, true)
                        and (type(value) == "table" or value == true) then
                        return true
                    end
                end
            end
        end
    end
    return false
end
'''


def fixture(before="", native_custom_source=False, native_info_source=False):
    lua, ok = _lua(setup=SETUP)
    assert ok
    lua.execute(NATIVE_CLASS_FIXTURE)
    if native_custom_source or native_info_source:
        # actors.lua first loaded before the native HUDManager relay existed, so
        # its set_teammate_custom_radial PostHook was never registered. Re-run the
        # real chunk in its HUD-manager context so the actual registered PostHook
        # captures the source; earlier registrations are guarded by _installed_hooks.
        lua.execute('RequiredScript = "lib/managers/hudmanagerpd2"')
        lua.execute(ACTORS)
    if before:
        lua.execute(before)
    lua.execute(SEAM)
    if native_info_source:
        lua.execute(ZERO_INFO_BOOT)
    else:
        lua.execute(DODGE_BOOT if native_custom_source else BOOT)
    return lua


class NativePerkWriteSafetyTests(unittest.TestCase):
    def test_external_write_in_publication_gap_is_preserved(self):
        lua = fixture()
        lua.execute("""
        _mgr:set_info_meter(_PP, {current=.6,total=.8,max=1})
        _chain.rimbg:set_alpha(.37)
        _RT:update(_mgr,1.1,.1)
        assert(not _P._root:visible(), 'gap conflict must fail closed')
        assert(math.abs(_chain.rimbg:alpha()-.37)<.00001)
        assert(_RT._h5_groups.local_p_maniac == nil)
        _KY_step_animations(.1)
        _RT:update(_mgr,1.2,.1)
        assert(not _P._root:visible(), 'native resume must not clear external conflict')
        assert(math.abs(_chain.rimbg:alpha()-.37)<.00001)
        """)

    def test_external_write_before_native_dispatch_cannot_be_laundered(self):
        lua = fixture()
        lua.execute("""
        _chain.rimbg:set_alpha(.37)
        _mgr:set_info_meter(_PP, {current=.6,total=.8,max=1})
        _KY_step_animations(.1)
        _RT:update(_mgr,1.1,.1)
        assert(not _P._root:visible())
        assert(_RT._h5_groups.local_p_maniac == nil)
        _RT:update(_mgr,1.2,.1)
        assert(not _P._root:visible(), 'same leaves must stay blocked')
        """)

    def test_native_setter_error_restores_real_panel_and_propagates(self):
        lua = fixture()
        lua.execute("""
        local panel = _chain.teammate._radial_health_panel
        _chain.rimbg.set_color = function() error('native setter failure') end
        local ok, err = pcall(_mgr.set_info_meter, _mgr, _PP,
            {current=.6,total=.8,max=1})
        assert(not ok and tostring(err):find('native setter failure',1,true))
        assert(_chain.teammate._radial_health_panel == panel)
        assert(_RT._h5_groups.local_p_maniac == nil)
        """)

    def test_receiver_returns_and_yield_arity_are_preserved(self):
        lua = fixture("""
        HUDTeammate.set_info_meter = function(self, data)
            assert(self == _expected_self)
            return 'first', nil, data
        end
        HUDTeammate._animate_update_absorb = function(self, o, a,b,c,d,...)
            assert(self == _expected_self)
            local x,y = coroutine.yield('wait', nil, 3)
            return x, y, nil, 'last'
        end
        """)
        lua.execute("""
        _expected_self = _chain.teammate
        local panel = _chain.radial
        local a,b,c = _chain.teammate:set_info_meter(17)
        assert(a=='first' and b==nil and c==17)
        assert(_chain.teammate._radial_health_panel == panel)
        local co = coroutine.create(function()
            return _chain.teammate:_animate_update_absorb(nil,
                'radial_absorb_shield_active','radial_absorb_health_active','x',true)
        end)
        local ok,x,y,z = coroutine.resume(co)
        assert(ok and x=='wait' and y==nil and z==3)
        assert(_chain.teammate._radial_health_panel == panel)
        local ok,a,b,c,d = coroutine.resume(co,8,9)
        assert(ok and a==8 and b==9 and c==nil and d=='last')
        assert(_chain.teammate._radial_health_panel == panel)
        """)

    def test_coroutine_error_restores_real_panel(self):
        lua = fixture("""
        HUDTeammate._animate_update_absorb = function(self)
            coroutine.yield()
            error('resume failure')
        end
        """)
        lua.execute("""
        local panel = _chain.radial
        local co = coroutine.create(function()
            _chain.teammate:animate_update_absorb_active(nil)
        end)
        assert(coroutine.resume(co))
        assert(_chain.teammate._radial_health_panel == panel)
        local ok, err = coroutine.resume(co, .1)
        assert(not ok and tostring(err):find('resume failure',1,true))
        assert(_chain.teammate._radial_health_panel == panel)
        """)

    def test_early_coroutine_retains_mediation_after_enable(self):
        lua = fixture()
        lua.execute("""
        kyohud.settings.enable_player = false
        _chain.absorb_health:animate(function(o)
            _chain.teammate:animate_update_absorb_active(o)
        end)
        _mgr:set_absorb_active(_PP,5)
        _KY_step_animations(.01)
        assert(_chain.teammate._radial_health_panel == _chain.radial)
        kyohud.settings.enable_player = true
        managers.player.damage_absorption = function() return 5 end
        _RT:update(_mgr,1.1,.1)
        _KY_step_animations(.05)
        _RT:update(_mgr,1.2,.1)
        assert(_KY_ANIM_ERROR == nil)
        assert(_P._root:visible() and _P:verify())
        assert(_chain.absorb_shield:alpha()==0)
        """)

    def test_conflict_recovers_on_replaced_native_leaf_not_same_leaf(self):
        lua = fixture()
        lua.execute("""
        local owned = _P._gauge._info_meter_fill
        _chain.rimbg:set_alpha(.37)
        _RT:update(_mgr,1.1,.1)
        assert(not _P._root:visible())
        _chain.radial:remove(_chain.rimbg)
        local replacement = _chain.radial:bitmap({name='radial_info_meter_bg'})
        replacement:set_shape(0,0,_chain.pw,_chain.ph)
        replacement:set_color(Color(1,.8,1,1))
        replacement:set_visible(true)
        _RT:update(_mgr,1.2,.1)
        _RT:update(_mgr,1.3,.1)
        assert(_P._root:visible() and _P:verify())
        assert(_P._gauge._info_meter_fill==owned)
        assert(replacement:alpha()==0)
        """)

    def test_native_write_on_throttled_update_keeps_rendered_player(self):
        lua = fixture()
        lua.execute("""
        _mgr:set_info_meter(_PP,{current=.6,total=.8,max=1})
        _KY_step_animations(.016)
        _RT:update(_mgr,1.016,.016)
        assert(not _P._update_ran_now, 'exercise throttled player path')
        assert(_P._root:visible() and _P:verify())
        assert(_chain.rim:alpha()==0 and _chain.rimbg:alpha()==0)
        """)

    def test_runtime_and_class_contexts_work_in_both_orders(self):
        for first in ('runtime', 'class'):
            with self.subTest(first=first):
                lua, ok = _lua(setup=SETUP)
                self.assertTrue(ok)
                if first == 'runtime':
                    lua.execute(SEAM)
                    lua.execute(NATIVE_CLASS_FIXTURE)
                else:
                    lua.execute(NATIVE_CLASS_FIXTURE)
                    lua.execute('_saved_runtime=kyohud.hud.runtime; kyohud.hud.runtime=nil')
                    lua.execute(SEAM)
                    lua.execute('kyohud.hud.runtime=_saved_runtime')
                lua.execute(SEAM)
                lua.execute(BOOT + """
                _mgr:set_info_meter(_PP,{current=.6,total=.8,max=1})
                _KY_step_animations(.1)
                _RT:update(_mgr,1.1,.1)
                assert(_P._root:visible() and _chain.rim:alpha()==0)
                """)

    def test_duplicate_context_loads_do_not_double_wrap(self):
        lua = fixture()
        lua.execute("""
        _first_info = HUDTeammate.set_info_meter
        _first_absorb = HUDTeammate._animate_update_absorb
        _first_sync = _RT._sync_local_maniac
        RequiredScript = 'lib/managers/hud/hudteammate'
        """)
        lua.execute(SEAM)
        lua.execute("RequiredScript = 'lib/managers/hudmanagerpd2'")
        lua.execute(SEAM)
        lua.execute("""
        assert(HUDTeammate.set_info_meter == _first_info)
        assert(HUDTeammate._animate_update_absorb == _first_absorb)
        assert(_RT._sync_local_maniac == _first_sync)
        """)

    def test_disable_releases_and_pending_native_animation_remains_native(self):
        lua = fixture()
        lua.execute("""
        _mgr:set_info_meter(_PP,{current=.6,total=.8,max=1})
        kyohud.settings.enable_player = false
        _RT:refresh_settings(_mgr)
        _KY_step_animations(.1)
        _KY_step_animations(.1)
        _RT:update(_mgr,1.1,.1)
        assert(_KY_ANIM_ERROR == nil)
        assert(_chain.teammate._radial_health_panel == _chain.radial)
        assert(_chain.rim:alpha()==1 and _chain.rimbg:alpha()==1)
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_maniac == nil)
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_absorption == nil)
        """)

    def test_unknown_absorption_never_acquires(self):
        lua = fixture()
        lua.execute("""
        managers.player.damage_absorption = function() error('unknown source') end
        _chain.absorb_shield:set_visible(true)
        _chain.absorb_shield:set_alpha(.81)
        _RT:update(_mgr,1.1,.1)
        assert(_RT._h5_groups.local_p_absorption == nil)
        assert(math.abs(_chain.absorb_shield:alpha()-.81)<.00001)
        assert(not _P._root:visible())
        """)

    def test_original_methods_remain_native_when_disabled(self):
        lua = fixture()
        lua.execute("""
        kyohud.settings.enable_player = false
        _RT:refresh_settings(_mgr)
        _mgr:set_info_meter(_PP,{current=.2,total=.7,max=1})
        _KY_step_animations(.1)
        _KY_step_animations(.1)
        assert(_KY_ANIM_ERROR == nil)
        assert(_chain.rim:alpha()==1 and _chain.rim:color().r==.2)
        assert(_chain.rimbg:alpha()==1 and _chain.rimbg:color().r==.7)
        assert(_chain.rim:visible() and _chain.rimbg:visible())
        assert(_chain.rimbg:rotation()==.7*360)
        assert(_chain.teammate._radial_health_panel == _chain.radial)
        """)

    def test_invalid_health_split_does_not_hide_native_absorption(self):
        lua = fixture()
        lua.execute("""
        managers.player.damage_absorption = function() return 5 end
        _KY_test_damage._health_max = 0
        _chain.absorb_shield:set_visible(true)
        _chain.absorb_shield:set_alpha(.83)
        _RT:update(_mgr,1.1,.1)
        assert(_RT._h5_groups.local_p_absorption == nil)
        assert(math.abs(_chain.absorb_shield:alpha()-.83)<.00001)
        """)

    def test_priority_yield_releases_absorption_in_same_update(self):
        lua = fixture()
        lua.execute("""
        managers.player.damage_absorption = function() return 5 end
        _RT:update(_mgr,1.1,.1)
        assert(_RT._h5_groups.local_p_absorption)
        local blocker = _chain.radial:bitmap({name='radial_ability'})
        blocker:set_shape(0,0,_chain.pw,_chain.ph)
        blocker:set_visible(true)
        blocker:set_alpha(1)
        _RT:update(_mgr,1.2,.1)
        assert(not _P._root:visible())
        assert(_RT._h5_groups.local_p_absorption == nil)
        assert(_chain.absorb_shield:alpha()==1)
        """)

    def test_native_absorption_does_not_clear_external_blink_conflict(self):
        lua = fixture()
        lua.execute("""
        managers.player.damage_absorption = function() return 5 end
        _mgr:set_absorb_active(_PP,5)
        _chain.absorb_health:animate(function(o)
            _chain.teammate:animate_update_absorb_active(o)
        end)
        _KY_step_animations(.01)
        _RT:update(_mgr,1.1,.1)
        assert(_RT._h5_groups.local_p_absorption)
        _chain.absorb_shield:set_alpha(.37)
        _KY_step_animations(.05)
        _RT:update(_mgr,1.2,.1)
        assert(_KY_ANIM_ERROR==nil)
        assert(_RT._h5_groups.local_p_absorption == nil)
        assert(not _P._root:visible())
        """)

    def test_perf_uses_real_bounded_recorder_and_is_silent_outside_capture(self):
        lua = fixture()
        lua.execute("""
        local original_open = io.open
        io.open = function(path, mode)
            if path == ModPath .. 'KYO_RESIDUAL_PERF' then
                return {close=function() end}
            end
            return nil
        end
        _RT:_residual_load()
        io.open = original_open
        local p = _RT._residual_probe
        assert(p and not p.active)
        assert(p.phases.perk_native_write and p.phases.perk_native_sync)
        _mgr:set_info_meter(_PP,{current=.6,total=.8,max=1})
        assert(p.phases.perk_native_write.count == 0)
        p.active = true
        _KY_step_animations(.1)
        _RT:update(_mgr,1.1,.1)
        assert(p.phases.perk_native_write.count > 0)
        assert(p.phases.perk_native_sync.count > 0)
        _probe_logs = {}
        log = function(s) _probe_logs[#_probe_logs+1] = s end
        _RT:_residual_finish()
        assert(p.done)
        local report = table.concat(_probe_logs,' ')
        assert(report:find('perk_native_write',1,true))
        assert(report:find('perk_native_sync',1,true))
        local count = p.phases.perk_native_write.count
        _KY_step_animations(.1)
        assert(p.phases.perk_native_write.count == count)
        """)

    def test_native_info_meter_dispatch_never_unmasks_leaves_before_runtime_tick(self):
        lua = fixture()
        lua.execute("""
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'positive precondition: radial_info_meter(_bg) must be leased')
        _mgr:set_info_meter(_PP, {current=.6,total=.8,max=1})
        assert(math.abs(_chain.rimbg:alpha())<.00001,
            'synchronous native background write must stay leased before runtime tick')
        assert(_P._root:visible() and _P:verify(),
            'owned player must stay visible and certified before runtime tick')
        _KY_step_animations(.1)
        assert(math.abs(_chain.rim:alpha())<.00001,
            'native over(0.2) foreground write must stay leased before runtime tick')
        assert(math.abs(_chain.rimbg:alpha())<.00001,
            'native background write must stay leased after native animation')
        assert(_P._root:visible() and _P:verify(),
            'owned player must stay visible and certified after native animation')
        assert(_KY_ANIM_ERROR == nil, 'native dispatch must not raise Lua errors')
        """)

    def test_native_absorb_blink_never_unmasks_leaves_before_runtime_tick(self):
        lua = fixture()
        lua.execute("""
        managers.player.damage_absorption = function() return 5 end
        _mgr:set_absorb_active(_PP, 5)
        _RT:update(_mgr, 1.1, .1)
        assert(_RT._h5_groups and _RT._h5_groups.local_p_absorption,
            'positive precondition: absorption source must acquire the owned lease')
        assert(_P._root:visible() and _P:verify(),
            'owned player must render the absorption source')
        assert(math.abs(_chain.absorb_shield:alpha())<.00001
            and math.abs(_chain.absorb_health:alpha())<.00001,
            'absorption leaves must be leased to alpha 0')
        _chain.absorb_health:animate(function(o)
            _chain.teammate:animate_update_absorb_active(o)
        end)
        _KY_step_animations(.016)
        _KY_step_animations(.05)
        assert(math.abs(_chain.absorb_shield:alpha())<.00001
            and math.abs(_chain.absorb_health:alpha())<.00001,
            'native blink set_alpha and set_color must not unmask leased leaves')
        assert(_P._root:visible() and _P:verify(),
            'owned player must stay visible and certified after native blink')
        assert(_KY_ANIM_ERROR == nil, 'native absorption must not raise Lua errors')
        """)

    def test_new_maniac_source_publication_and_recovery(self):
        lua = fixture()
        lua.execute("""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local owned = _P._gauge._info_meter_fill
        assert(owned ~= nil, 'owned info meter fill must exist')
        assert(math.abs(_P._gauge._health_effects.info_meter.current - .6) < .00001,
            'fixture must start on the .6 owned source')
        _KY_INFO_CURRENT = .2
        _mgr:set_info_meter(_PP, {current=.2,total=.8,max=1})
        _KY_step_animations(.1)

        local pm_current = managers.player:get_local_cocaine_damage_absorption_ratio()
        assert(near(pm_current, .2),
            'authoritative PM getter must publish the new .2 source')
        local owned_current = _P._gauge._health_effects.info_meter.current
        local both_masked = near(_chain.rim:alpha(), 0)
            and near(_chain.rimbg:alpha(), 0)
        local fresh_ok = _P:verify()
        local binding = _RT._maniac_binding
        local advertised = binding ~= nil
            and binding.leased == true and binding.certified == true

        if both_masked then
            assert(near(owned_current, .2),
                'masked native leaves require the fresh authoritative owned value')
            assert(fresh_ok,
                'masked native leaves require a freshly certified owned render')
        elseif advertised then
            assert(near(owned_current, .2),
                'leased+certified binding must not advertise the stale owned value')
        end

        _RT:update(_mgr, 1.1, .1)
        _RT:update(_mgr, 1.2, .1)
        assert(_P._root:visible() and _P:verify(),
            'ordinary updates must recover the owned player')
        assert(near(_P._gauge._health_effects.info_meter.current, .2),
            'recovered owned gauge must show the new .2 source')
        assert(near(_chain.rim:alpha(), 0) and near(_chain.rimbg:alpha(), 0),
            'recovered native replacements must be leased to alpha 0')
        assert(_P._gauge._info_meter_fill == owned,
            'recovery must reuse the same owned fill primitive')
        local recovered = _RT._maniac_binding
        assert(recovered ~= nil and recovered.leased == true
            and recovered.certified == true,
            'recovered Maniac binding must be leased and certified')
        assert(_RT._h5_groups ~= nil and _RT._h5_groups.local_p_maniac ~= nil,
            'recovered Maniac group must be acquired')
        """)

    def test_zero_start_native_info_publication_transition_contract(self):
        lua = fixture(native_info_source=True)
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local rim = _chain.rim
        local rimbg = _chain.rimbg
        local radial = _chain.radial

        -- Zero-start baseline (the boot helper already asserted the owned
        -- player is visible and certified): no lease, no binding, both native
        -- info leaves hidden by their settled zero tween.
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_maniac == nil,
            'zero-start baseline: no local Maniac group may be held')
        assert(_RT._maniac_binding == nil,
            'zero-start baseline: no Maniac binding may exist')
        assert(rim:visible() == false and rimbg:visible() == false,
            'zero-start baseline: the settled zero tween must hide both leaves')

        -- Real first activation 0 -> (.4,.7,1) through the actual relay.
        _KY_INFO_CURRENT = .4
        _KY_INFO_TOTAL = .7
        _mgr:set_info_meter(_PP, {current = .4, total = .7, max = 1})
        assert(_KY_DISPATCH_COUNTS.set_info_meter == 1,
            'the registered actors PostHook must run exactly once per relay call')
        local captured = ACT:get_actor(_PP).health_effects.info_meter
        assert(near(captured.current, .4) and near(captured.total, .7),
            'the actual actors channel must capture the published source')

        -- Same-call boundary observations before any runtime tick. The desired
        -- contract accepts either a same-call lease or the first ordinary
        -- tick, so these are observations, not assertions.
        _obs_first_activation_same_call = {
            group = _RT._h5_groups ~= nil and _RT._h5_groups.local_p_maniac ~= nil,
            rim_alpha = rim:alpha(),
            rimbg_alpha = rimbg:alpha(),
        }

        -- Mid-tween first ordinary tick: the lease must be acquired before the
        -- priority guard can latch a hide inside the same update.
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.1, .1)
        assert(_P._root:visible() and _P:verify(),
            'the first ordinary tick must show and certify the owned player '
                .. 'instead of latching a priority hide')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the first activation must acquire the local Maniac lease by the '
                .. 'first ordinary tick')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'both native info leaves must be leased to alpha 0')
        local binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'the Maniac binding must be leased and certified after the first tick')
        assert(near(_P._gauge._health_effects.info_meter.current, .4),
            'the owned gauge must render the freshly published .4 source')

        -- Restored shown and certified after normal updates.
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.2, .1)
        assert(_P._root:visible() and _P:verify(),
            'normal updates must keep the owned player shown and certified')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac
            and _RT._maniac_binding
            and _RT._maniac_binding.leased == true
            and _RT._maniac_binding.certified == true,
            'normal updates must keep the Maniac lease held and certified')

        -- Source change (.6,.8) through the actual relay while the binding is
        -- held, landing during the actual over(0.2) native tween.
        _KY_INFO_CURRENT = .6
        _KY_INFO_TOTAL = .8
        _mgr:set_info_meter(_PP, {current = .6, total = .8, max = 1})
        assert(_KY_DISPATCH_COUNTS.set_info_meter == 1,
            'each relay call must dispatch the registered actors PostHook '
                .. 'exactly once')
        captured = ACT:get_actor(_PP).health_effects.info_meter
        assert(near(captured.current, .6) and near(captured.total, .8),
            'the actual actors channel must capture the changed source')

        -- Dodge-parity immediate contract at the relay return boundary: the
        -- native writes must stay bracketed, the exact lease held and the
        -- binding leased and certified, not only after a later runtime tick.
        assert(rim == radial:child('radial_info_meter')
            and rimbg == radial:child('radial_info_meter_bg'),
            'the exact native info leaves must be retained at relay return')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'a managed Maniac publication must not drop the exact lease at '
                .. 'relay return')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'native set_color/set_visible must stay bracketed at relay return, '
                .. 'not only after a later runtime tick')
        binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'the Maniac binding must stay leased and certified at relay return')
        assert(_P._root:visible() and _P:verify(),
            'the owned player must stay shown and certified at relay return')

        -- Per-frame runtime updates across the actual .2s tween, including
        -- throttled ones before the next full player capture refreshes the
        -- owned gauge to the changed source.
        _obs_b2_boundaries = {}
        for i = 1, 13 do
            _KY_step_animations(.016)
            _RT:update(_mgr, 1.2 + i * .016, .016)
            local exposed = math.abs(rim:alpha()) > .00001
                or math.abs(rimbg:alpha()) > .00001
            _obs_b2_boundaries[i] = {
                rim = rim:alpha(), rimbg = rimbg:alpha(),
                visible = _P._root:visible(), exposed = exposed,
            }
            assert(_P._root:visible() == true,
                'no ordinary tween boundary may hide the owned player (frame '
                    .. i .. ')')
            assert(not (exposed and _RT._h5_groups
                    and _RT._h5_groups.local_p_maniac),
                'a held lease must never coexist with exposed native leaves '
                    .. '(frame ' .. i .. ')')
        end

        -- Desired: no permanent hide; restored shown and certified after
        -- normal updates, with the changed source rendered and leased.
        _RT:update(_mgr, 1.6, .1)
        assert(_P._root:visible() and _P:verify(),
            'the owned player must recover shown and certified after the tween')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the changed source must reacquire the local Maniac lease')
        binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'the recovered Maniac binding must be leased and certified')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'the recovered native info leaves must be leased to alpha 0')
        assert(near(_P._gauge._health_effects.info_meter.current, .6),
            'the owned gauge must render the changed .6 source')
        captured = ACT:get_actor(_PP).health_effects.info_meter
        assert(near(captured.current, .6),
            'the actual actors channel must still hold the changed source')
        """)

    def test_nil_default_slot_info_relay_is_mediated_before_tick(self):
        lua = fixture(native_info_source=True)
        lua.execute("""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local rim = _chain.rim
        local rimbg = _chain.rimbg
        local radial = _chain.radial

        -- Zero fixture: publish the first real source through the actual
        -- PLAYER_PANEL relay and establish the held lease with one tick.
        _KY_INFO_CURRENT = .4
        _KY_INFO_TOTAL = .7
        _mgr:set_info_meter(_PP, {current = .4, total = .7, max = 1})
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.1, .1)
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'positive precondition: the .4/.7 relay must hold the local '
                .. 'Maniac lease')
        local binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'positive precondition: the Maniac binding must be leased and '
                .. 'certified')

        -- The real game also relays the local player with the default (nil)
        -- slot. The mediation must normalize nil exactly like PLAYER_PANEL.
        _KY_INFO_CURRENT = .6
        _KY_INFO_TOTAL = .8
        _mgr:set_info_meter(nil, {current = .6, total = .8, max = 1})
        assert(_KY_DISPATCH_COUNTS.set_info_meter == 1,
            'the nil-slot relay must dispatch the registered actors PostHook '
                .. 'exactly once')
        local captured = ACT:get_actor(_PP).health_effects.info_meter
        assert(near(captured.current, .6) and near(captured.total, .8),
            'the real actor PostHook must capture the new .6/.8 source for '
                .. 'the local slot')
        assert(rim == radial:child('radial_info_meter')
            and rimbg == radial:child('radial_info_meter_bg'),
            'the exact native info leaves must be retained at relay return')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the managed nil-slot publication must not drop the exact lease')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'the mediated nil-slot writes must stay bracketed at relay return, '
                .. 'not only after a later runtime tick')
        binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'the Maniac binding must stay leased and certified at relay return')
        assert(_P._root:visible() and _P:verify(),
            'the owned player must stay shown and certified at relay return, '
                .. 'before any runtime tick')

        -- The nil-slot publication must settle like an ordinary managed one.
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.2, .1)
        assert(_P._root:visible() and _P:verify(),
            'ordinary updates must keep the owned player shown and certified')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the nil-slot publication must keep the local Maniac lease held')
        binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'the Maniac binding must stay leased and certified after the tick')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'the native info leaves must stay leased to alpha 0 after the tick')
        assert(near(_P._gauge._health_effects.info_meter.current, .6),
            'the owned gauge must render the nil-slot .6 source after the tick')
        """)

    def test_cold_zero_nil_relay_throttled_first_update_keeps_hud(self):
        lua = fixture(native_info_source=True)
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local rim = _chain.rim
        local rimbg = _chain.rimbg

        -- Cold zero -> positive: the very first real source publication goes
        -- through the actual nil-default local relay from the settled zero
        -- boot, with a single real actors PostHook dispatch and capture.
        _KY_INFO_CURRENT = .4
        _KY_INFO_TOTAL = .7
        _mgr:set_info_meter(nil, {current = .4, total = .7, max = 1})
        assert(_KY_DISPATCH_COUNTS.set_info_meter == 1,
            'the cold nil-default relay must dispatch the registered actors '
                .. 'PostHook exactly once')
        local captured = ACT:get_actor(_PP).health_effects.info_meter
        assert(near(captured.current, .4) and near(captured.total, .7),
            'the real actors channel must capture the cold .4/.7 source for '
                .. 'the local slot')

        -- Actual first runtime update after the cold publication: throttled
        -- (dt .001 after the boot tick at 1.0), before any full player
        -- capture refresh.
        _KY_step_animations(.001)
        _RT:update(_mgr, 1.001, .001)
        assert(not _P._update_ran_now,
            'the cold first update must actually exercise the throttled path')
        assert(_P._root:visible() and _P:verify(),
            'the throttled first cold-start update must keep the owned player '
                .. 'shown and certified')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the throttled first cold-start update must hold the local '
                .. 'Maniac lease')
        local binding = _RT._maniac_binding
        assert(binding and binding.leased == true
            and binding.certified == true,
            'the Maniac binding must be leased and certified at the throttled '
                .. 'first cold-start update')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'both native info leaves must stay leased to alpha 0 at the '
                .. 'throttled first cold-start update')

        -- The 13 actual .016 tween/runtime frames after the throttled first
        -- update must never hide the owned HUD.
        for i = 1, 13 do
            _KY_step_animations(.016)
            _RT:update(_mgr, 1.001 + i * .016, .016)
            assert(_P._root:visible(),
                'no cold-start tween/runtime boundary may hide the owned '
                    .. 'player (frame ' .. i .. ')')
            local exposed = math.abs(rim:alpha()) > .00001
                or math.abs(rimbg:alpha()) > .00001
            assert(not (exposed and _RT._h5_groups
                    and _RT._h5_groups.local_p_maniac),
                'a held lease must never coexist with exposed native leaves '
                    .. '(frame ' .. i .. ')')
        end

        -- Ordinary settle after the cold-start tween.
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.6, .1)
        assert(_P._root:visible() and _P:verify(),
            'ordinary updates must keep the cold-start owned player shown '
                .. 'and certified')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the cold-start source must keep the local Maniac lease held')
        binding = _RT._maniac_binding
        assert(binding and binding.leased == true
            and binding.certified == true,
            'the cold-start Maniac binding must stay leased and certified')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'the cold-start native info leaves must stay leased to alpha 0')
        assert(_KY_ANIM_ERROR == nil,
            'the cold-start path must not raise Lua errors')
        assert(near(_P._gauge._health_effects.info_meter.current, .4),
            'the owned gauge must render the cold-start .4 source')
        """)

    def test_same_value_relay_without_authoritative_capture_fails_closed(self):
        lua = fixture(native_info_source=True)
        lua.execute("""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local slot = HUDManager.PLAYER_PANEL
        local rim = _chain.rim
        local rimbg = _chain.rimbg

        -- Positive managed publication: the same .4/.7 source relayed twice
        -- through the real PLAYER_PANEL path, lease held and certified.
        _KY_INFO_CURRENT = .4
        _KY_INFO_TOTAL = .7
        _mgr:set_info_meter(_PP, {current = .4, total = .7, max = 1})
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.1, .1)
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'positive precondition: the local Maniac lease must be held')
        _mgr:set_info_meter(_PP, {current = .4, total = .7, max = 1})
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'a managed same-value publication must keep the lease held')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'a managed same-value publication must keep both leaves leased '
                .. 'to alpha 0')
        local binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'a managed same-value publication must stay leased and certified')
        assert(_P._root:visible() and _P:verify(),
            'a managed same-value publication must keep the owned player '
                .. 'shown and certified')

        -- Remove only the authoritative local capture: the PM source stays
        -- .4/.7, so a stale same-value reuse would be indistinguishable.
        local raw_get_actor = ACT.get_actor
        ACT.get_actor = function(self, s)
            if s == slot then return nil end
            return raw_get_actor(self, s)
        end
        assert(ACT:get_actor(_PP) == nil,
            'the local getter substitution must report no source')
        local fg_r_before = rim:color().r

        -- A same-value relay without a fresh authoritative capture must fail
        -- closed: fall back native and never advertise the stale lease.
        _mgr:set_info_meter(_PP, {current = .4, total = .7, max = 1})
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_maniac == nil,
            'a relay without a fresh capture must release the local Maniac '
                .. 'lease even for the same value')
        binding = _RT._maniac_binding
        assert(not (binding and binding.leased == true
                and binding.certified == true),
            'the Maniac binding must not advertise leased+certified without '
                .. 'a fresh capture')
        assert(_RT._perk_sync_receipt == nil,
            'the failed fresh check must not leave a consumable receipt')
        assert(near(rim:alpha(), 1) and near(rimbg:alpha(), 1),
            'the native info leaves must fall back to the real native render')
        assert(rim:visible() and rimbg:visible(),
            'the fallback native leaves must be visible')
        assert(near(rim:color().r, fg_r_before)
            and near(rimbg:color().r, .7),
            'the native foreground tween progress must be preserved at relay '
                .. 'return and the background payload kept at .7')
        assert(rim == _chain.radial:child('radial_info_meter')
            and rimbg == _chain.radial:child('radial_info_meter_bg'),
            'the exact native info leaves must be retained after the fallback')

        -- Restore the getter: ordinary updates must recover the managed
        -- publication instead of latching a permanent priority hide.
        ACT.get_actor = raw_get_actor
        _KY_step_animations(.1)
        _RT:update(_mgr, 1.2, .1)
        assert(_P._root:visible() and _P:verify(),
            'ordinary updates must recover the owned player shown and '
                .. 'certified')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the recovery must reacquire the local Maniac lease')
        local recovered = _RT._maniac_binding
        assert(recovered and recovered.leased == true
            and recovered.certified == true,
            'the recovered Maniac binding must be leased and certified')
        assert(near(rim:alpha(), 0) and near(rimbg:alpha(), 0),
            'the recovered native info leaves must be leased to alpha 0')
        assert(near(_P._gauge._health_effects.info_meter.current, .4),
            'the recovered owned gauge must render the unchanged .4 source')
        """)

    def test_owned_corruption_before_native_resume_forces_native_fallback(self):
        lua = fixture()
        lua.execute("""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local owned = _P._gauge._info_meter_fill
        assert(owned ~= nil, 'owned info meter fill must exist')
        owned:set_shape(0, 0, 0, 0)
        assert(owned:w() == 0,
            'owned fill geometry must actually be corrupted before dispatch')

        _mgr:set_info_meter(_PP, {current=.6,total=.8,max=1})
        _KY_step_animations(.1)

        local fresh_ok = _P:verify()
        local both_masked = near(_chain.rim:alpha(), 0)
            and near(_chain.rimbg:alpha(), 0)
        local binding = _RT._maniac_binding
        local advertised = binding ~= nil
            and binding.leased == true and binding.certified == true

        if not fresh_ok then
            assert(not both_masked,
                'failed owned certification must not leave both native replacements masked')
            assert(not advertised,
                'failed owned certification must not keep a leased+certified binding')
        end

        _RT:update(_mgr, 1.1, .1)
        _RT:update(_mgr, 1.2, .1)
        assert(_P._root:visible() and _P:verify(),
            'ordinary updates must repair and certify the owned player')
        assert(_P._gauge._info_meter_fill == owned,
            'repair must keep the same owned fill primitive')
        assert(_P._gauge._info_meter_fill:w() > 0,
            'repair must restore the owned fill geometry')
        assert(near(_chain.rim:alpha(), 0) and near(_chain.rimbg:alpha(), 0),
            'recovered native replacements must be leased to alpha 0')
        local recovered = _RT._maniac_binding
        assert(recovered ~= nil and recovered.leased == true
            and recovered.certified == true,
            'repaired Maniac binding must be leased and certified')
        assert(_RT._h5_groups ~= nil and _RT._h5_groups.local_p_maniac ~= nil,
            'repaired Maniac group must be acquired')
        """)

    def test_maniac_source_loss_during_native_resume_does_not_remask(self):
        for managed in (False, True):
            for missing in ("network", "session", "peer", "id", "invalid_id", "registry", "getter"):
                with self.subTest(managed=managed, missing=missing):
                    lua = fixture(native_info_source=managed)
                    lua.globals().missing = missing
                    lua.globals().managed = managed
                    lua.execute(r'''
                    _KY_INFO_CURRENT, _KY_INFO_TOTAL = .4, .7
                    local function publish()
                        local data = {current=.4, total=.7, max=1}
                        if managed then
                            _mgr:set_info_meter(_PP, data)
                        else
                            _chain.teammate:set_info_meter(data)
                        end
                    end
                    publish()
                    _KY_step_animations(.1)
                    _RT:update(_mgr, 1.1, .1)
                    publish()
                    local rim, bg = _chain.rim, _chain.rimbg
                    local owned = _P._gauge._info_meter_fill
                    assert(owned and owned:visible())
                    assert(_RT._h5_groups.local_p_maniac and rim:alpha() == 0 and bg:alpha() == 0)
                    assert((_RT._maniac_publication ~= nil) == managed)

                    local local_calls, peer_calls = 0, 0
                    local network, session, peer = {}, {}, {}
                    function network:session()
                        if missing ~= 'session' then return session end
                    end
                    function session:local_peer()
                        if missing ~= 'peer' then return peer end
                    end
                    function peer:id()
                        if missing == 'id' then return nil end
                        if missing == 'invalid_id' then return '1' end
                        return 1
                    end
                    managers.network = network
                    if missing == 'network' then managers.network = nil end
                    local pm = managers.player
                    function pm:get_peer_cocaine_damage_absorption_ratio(id)
                        peer_calls = peer_calls + 1
                        return _KY_INFO_CURRENT
                    end
                    function pm:get_peer_cocaine_damage_absorption_max_ratio(id)
                        peer_calls = peer_calls + 1
                        return _KY_INFO_TOTAL
                    end
                    -- Real native delegation shape; count the attempt before a missing
                    -- prerequisite can raise inside the protected production call.
                    function pm:get_local_cocaine_damage_absorption_ratio()
                        local_calls = local_calls + 1
                        return self:get_peer_cocaine_damage_absorption_ratio(
                            managers.network:session():local_peer():id())
                    end
                    function pm:get_local_cocaine_damage_absorption_max_ratio()
                        local_calls = local_calls + 1
                        return self:get_peer_cocaine_damage_absorption_max_ratio(
                            managers.network:session():local_peer():id())
                    end
                    local registry = pm._global.synced_cocaine_stacks
                    local total_getter = pm.get_peer_cocaine_damage_absorption_max_ratio
                    if missing == 'registry' then pm._global.synced_cocaine_stacks = nil end
                    if missing == 'getter' then pm.get_peer_cocaine_damage_absorption_max_ratio = nil end
                    local function native_fallback()
                        assert(local_calls == 0 and peer_calls == 0,
                            'no Maniac getter may run without a valid local peer: '
                            .. local_calls .. ' local, ' .. peer_calls .. ' by peer')
                        assert(not _RT._h5_groups.local_p_maniac)
                        local binding = _RT._maniac_binding
                        assert(not binding or (not binding.leased and not binding.certified))
                        assert(rim:alpha() == 1 and bg:alpha() == 1,
                            'both exact native intentions must be restored')
                    end
                    _KY_step_animations(.1)
                    assert(_KY_ANIM_ERROR == nil)
                    native_fallback()
                    _RT:update(_mgr, 1.11, .01)
                    assert(_P._update_ran_now == false)
                    native_fallback()
                    _RT:update(_mgr, 1.2, .09)
                    native_fallback()
                    local snapshot = kyohud.hud.actors:get_actor(_PP).health_effects.info_meter
                    assert(snapshot.known == false, 'unavailable source is not known zero')
                    if managed then
                        publish()
                        native_fallback()
                    end

                    missing = nil
                    managers.network = network
                    pm._global.synced_cocaine_stacks = registry
                    pm.get_peer_cocaine_damage_absorption_max_ratio = total_getter
                    _RT:update(_mgr, 1.3, .1)
                    _RT:update(_mgr, 1.4, .1)
                    assert(_RT._h5_groups.local_p_maniac and rim:alpha() == 0 and bg:alpha() == 0)
                    assert(_RT._maniac_binding.leased and _RT._maniac_binding.certified)
                    assert(_P._gauge._info_meter_fill == owned and owned:visible())
                    ''')

    def test_stable_maniac_sync_certifies_once_per_update(self):
        lua = fixture()
        lua.execute("""
        local verify = _P.verify_perk
        local calls = 0
        _P.verify_perk = function(self, kind, ...)
            if kind == 'maniac' then calls = calls + 1 end
            return verify(self, kind, ...)
        end
        for i = 1, 20 do
            _RT:update(_mgr, 1 + i * .016, .016)
            assert(_RT._h5_groups.local_p_maniac)
            assert(_chain.rim:alpha() == 0 and _chain.rimbg:alpha() == 0)
        end
        assert(calls == 20, 'expected one fresh Maniac proof per stable update, got ' .. calls)
        """)

    def test_real_native_work_bounds_after_positive_setup(self):
        for kind in ("maniac", "absorption"):
            with self.subTest(kind=kind):
                lua = fixture()
                lua.execute(COUNTERS)
                if kind == "maniac":
                    lua.execute("""
                    _perk_counters_install()
                    _mgr:set_info_meter(_PP, {current=.6, total=.8, max=1})
                    _KY_step_animations(.1)
                    _KY_step_animations(.1)
                    assert(math.abs(_chain.rim:alpha()) < .00001,
                        'maniac foreground must stay leased before the runtime tick')
                    assert(math.abs(_chain.rimbg:alpha()) < .00001,
                        'maniac background must stay leased before the runtime tick')
                    _RT:update(_mgr, 1.2, .1)
                    """)
                    bound = 9
                else:
                    lua.execute("""
                    managers.player.damage_absorption = function() return 5 end
                    _mgr:set_absorb_active(_PP, 5)
                    _RT:update(_mgr, 1.1, .1)
                    _perk_counters_install()
                    _chain.absorb_health:animate(function(o)
                        _chain.teammate:animate_update_absorb_active(o)
                    end)
                    _KY_step_animations(.016)
                    _KY_step_animations(.05)
                    assert(math.abs(_chain.absorb_shield:alpha()) < .00001,
                        'absorption shield must stay leased before the runtime tick')
                    assert(math.abs(_chain.absorb_health:alpha()) < .00001,
                        'absorption health must stay leased before the runtime tick')
                    _RT:update(_mgr, 1.2, .1)
                    """)
                    bound = 10
                counts = lua.globals()._perk_counts
                detail = ', '.join(
                    '%s=%d' % (key, int(counts[key]))
                    for key in ("nv_acquire", "nv_release", "h5_acquire",
                                "h5_release", "verify"))
                acquired = int(counts["nv_acquire"])
                self.assertLessEqual(
                    acquired, bound,
                    '%s native_visibility.acquire=%d exceeds bound %d (%s)'
                    % (kind, acquired, bound, detail))

    def test_tiny_foreign_alpha_between_ready_and_acquire_fails_closed(self):
        lua = fixture()
        lua.execute(RECEIPT)
        lua.execute("""
        local rt = _RT
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'positive precondition: the local Maniac group is leased')
        local binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'positive precondition: the Maniac binding is leased and certified')
        local raw = rt._h5_acquire_group
        _perk_injected = false
        rt._h5_acquire_group = function(self, group_key, targets, source_id, property)
            if not _perk_injected and group_key == "local_p_maniac" then
                _perk_injected = true
                _chain.rimbg:set_alpha(1e-8)
            end
            return raw(self, group_key, targets, source_id, property)
        end
        _RT:update(_mgr, 1.1, .1)
        rt._h5_acquire_group = raw
        assert(_perk_injected,
            'injection must run at the raw Maniac acquire boundary')
        assert(math.abs(_chain.rimbg:alpha() - 1e-8) < 1e-12,
            'the tiny foreign alpha must be preserved exactly')
        local group = _RT._h5_groups and _RT._h5_groups.local_p_maniac
        assert(group == nil or group._release_pending == true,
            'the conflicting exact lease must not remain held')
        local now = _RT._maniac_binding
        assert(not (now and now.leased == true and now.certified == true),
            'the Maniac binding must not stay leased+certified after the conflict')
        assert(not _perk_receipt_leaked(),
            'a single-use validation receipt must not leak after the failed sync')
        """)

    def test_external_owner_reacquires_at_same_boundary_and_blocks_local_marker(self):
        lua = fixture()
        lua.execute(RECEIPT)
        lua.execute("""
        local rt = _RT
        local nv = kyohud.hud.native_visibility
        local radial = _chain.radial
        local rim = _chain.rim
        local rimbg = _chain.rimbg
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'positive precondition: the local Maniac group is leased')
        local raw = rt._h5_acquire_group
        _perk_owner_changed = false
        _perk_external_ok = false
        rt._h5_acquire_group = function(self, group_key, targets, source_id, property)
            if not _perk_owner_changed and group_key == "local_p_maniac" then
                _perk_owner_changed = true
                local state = self._h5_groups and self._h5_groups[group_key]
                assert(state ~= nil, 'the real local Maniac state must exist')
                nv:release(state.owner, state.generation)
                _perk_external_ok = nv:acquire(
                    "external_perk_test_owner", 991, state.requests)
                assert(_perk_external_ok == true,
                    'the actual external native_visibility acquisition must succeed')
            end
            return raw(self, group_key, targets, source_id, property)
        end
        _RT:update(_mgr, 1.1, .1)
        rt._h5_acquire_group = raw
        assert(_perk_owner_changed and _perk_external_ok,
            'the external ownership action must run and succeed')
        local group = _RT._h5_groups and _RT._h5_groups.local_p_maniac
        assert(group == nil or group._release_pending == true,
            'the local Maniac group must not stay held under the external owner')
        local binding = _RT._maniac_binding
        assert(not (binding and binding.leased == true and binding.certified == true),
            'the local Maniac binding must not advertise leased+certified')
        local retained = false
        if type(nv._entries) == "table" then
            for _, entry in ipairs(nv._entries) do
                if entry.owner == "external_perk_test_owner"
                    and entry.generation == 991 then
                    retained = true
                end
            end
        end
        assert(retained, 'the external ownership entry must remain retained')
        assert(math.abs(rim:alpha()) < 1e-12 and math.abs(rimbg:alpha()) < 1e-12,
            'the external alpha 0 intent must be preserved on both leaves')
        assert(rim == radial:child("radial_info_meter")
            and rimbg == radial:child("radial_info_meter_bg"),
            'the native leaf identities must be retained')
        assert(not _perk_receipt_leaked(),
            'no receipt may leak across the ownership change')
        """)

    def test_receipt_consumption_requires_live_required_leaf(self):
        lua = fixture()
        lua.execute(r"""
        local rt = _RT
        local raw = rt._h5_acquire_group
        local old_alive = alive
        local injected = false
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'positive precondition: the local Maniac group is leased')
        local binding = _RT._maniac_binding
        assert(binding and binding.leased == true and binding.certified == true,
            'positive precondition: the Maniac binding is leased and certified')

        rt._h5_acquire_group = function(self, group_key, targets, source_id, property)
            if not injected and group_key == "local_p_maniac" then
                injected = true
                alive = function(obj)
                    if obj == _chain.rimbg then return false end
                    return old_alive(obj)
                end
            end
            local ok, err = pcall(raw, self, group_key, targets, source_id, property)
            alive = old_alive
            if not ok then error(err, 0) end
        end

        _RT:update(_mgr, 1.1, .1)
        rt._h5_acquire_group = raw
        alive = old_alive

        assert(injected,
            'the liveness override must run at the Maniac acquire boundary')
        local group = _RT._h5_groups and _RT._h5_groups.local_p_maniac
        assert(group == nil,
            'a required leaf reported dead must not keep the group held')
        local now = _RT._maniac_binding
        assert(now == nil,
            'the Maniac binding must be dropped when the required leaf is dead')
        assert(_RT._perk_sync_receipt == nil,
            'the single-use receipt must be consumed or discarded')

        _RT:update(_mgr, 1.2, .1)
        assert(_P._root:visible() and _P:verify(),
            'the next ordinary update must recover the owned player')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_maniac,
            'the recovered Maniac group must be reacquired')
        local recovered = _RT._maniac_binding
        assert(recovered ~= nil and recovered.leased == true
            and recovered.certified == true,
            'the recovered Maniac binding must be leased and certified')
        """)

    def test_native_custom_radial_publication_keeps_dodge_lease_and_ratio(self):
        lua = fixture(native_custom_source=True)
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local custom = _chain.custom
        assert(_RT._h5_groups and _RT._h5_groups.local_p_dodge,
            'positive precondition: radial_custom must be leased')
        assert(_RT._dodge_binding and _RT._dodge_binding.leased == true
            and _RT._dodge_binding.certified == true,
            'positive precondition: the dodge binding must be leased and certified')
        assert(near(custom:alpha(), 0),
            'positive precondition: radial_custom is leased to alpha 0')
        assert(near(ACT:get_actor(_PP).health_effects.custom_radial.ratio, .7),
            'positive precondition: the actors source is the .7 dodge ratio')
        assert(near(_P._gauge._rendered_dodge_ratio, .7),
            'positive precondition: the owned bar renders the .7 ratio')
        assert(_P._root:visible() and _P:verify(),
            'positive precondition: the owned player certifies with dodge')

        -- Same ratio through the actual native relay. The registered actors
        -- PostHook runs once after the native body; no manual repair is done.
        _mgr:set_teammate_custom_radial(_PP, {current = .7, total = 1})
        assert(_G._KY_DISPATCH_COUNTS.set_teammate_custom_radial == 1,
            'the registered actors PostHook must run exactly once after the native body')
        assert(near(custom:alpha(), 0),
            'native set_color/set_visible must stay bracketed at relay return, '
            .. 'not only after a later runtime tick')
        assert(custom == _chain.radial:child('radial_custom'),
            'the exact native radial_custom leaf must be retained')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_dodge,
            'the local dodge lease must stay held before any next runtime tick')
        assert(_RT._dodge_binding and _RT._dodge_binding.leased == true
            and _RT._dodge_binding.certified == true,
            'the dodge binding must stay leased and certified without a tick')
        assert(near(_P._gauge._rendered_dodge_ratio, .7),
            'the owned dodge renderer must keep rendering the published .7 ratio')
        assert(_P._gauge._dodge_indicator:visible() == true,
            'the owned dodge indicator must stay visible')
        assert(_P._root:visible() and _P:verify(),
            'the owned player must stay rendered and certified at relay return')

        -- Changed source: the actual actors channel captures .4 and the owned
        -- binding/renderer follow it without a runtime tick or manual apply.
        _mgr:set_teammate_custom_radial(_PP, {current = .4, total = 1})
        assert(_G._KY_DISPATCH_COUNTS.set_teammate_custom_radial == 1,
            'each relay call must dispatch the registered actors PostHook exactly once')
        assert(near(ACT:get_actor(_PP).health_effects.custom_radial.ratio, .4),
            'the registered actors PostHook must capture the .4 dodge source')
        assert(near(_RT._dodge_binding.ratio, .4),
            'the dodge binding must reflect the .4 source at relay return')
        assert(near(_P._gauge._rendered_dodge_ratio, .4),
            'the owned renderer must reflect the .4 source without a tick')
        assert(near(custom:alpha(), 0),
            'the changed native publication must leave radial_custom leased to alpha 0')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_dodge,
            'the local dodge lease must stay held after the ratio change')
        assert(_P._root:visible() and _P:verify(),
            'the owned player must certify after the ratio change')

        -- Zero source hides the native leaf and the owned bar, and releases the
        -- lease without corrupting the native payload.
        _mgr:set_teammate_custom_radial(_PP, {current = 0, total = 1})
        assert(custom:visible() == false,
            'a zero native ratio must hide radial_custom')
        assert(near(custom:color().r, 0),
            'the native zero-ratio color payload must be preserved')
        assert(custom == _chain.radial:child('radial_custom'),
            'the exact native radial_custom leaf must be retained after release')
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_dodge == nil,
            'a zero dodge source must release the local dodge lease')
        local cleared = _RT._dodge_binding
        assert(not (cleared and cleared.leased == true and cleared.certified == true),
            'a zero dodge source must not keep a leased and certified binding')
        assert(_P._gauge._dodge_indicator:visible() == false,
            'the owned dodge indicator must hide for a zero source')
        assert(near(ACT:get_actor(_PP).health_effects.custom_radial.ratio, 0),
            'the actual actors source must record the zero dodge ratio')

        -- Recovery through the actual relay plus the ordinary runtime update.
        _mgr:set_teammate_custom_radial(_PP, {current = .7, total = 1})
        _RT:update(_mgr, 1.6, .1)
        assert(_RT._h5_groups and _RT._h5_groups.local_p_dodge,
            'the relay and ordinary update must reacquire the dodge lease')
        local recovered = _RT._dodge_binding
        assert(recovered and recovered.leased == true and recovered.certified == true,
            'the recovered dodge binding must be leased and certified')
        assert(near(custom:alpha(), 0),
            'the recovered native leaf must be leased to alpha 0')
        assert(near(_P._gauge._rendered_dodge_ratio, .7),
            'the recovered owned bar must render the .7 ratio')
        assert(_P._gauge._dodge_indicator:visible() == true,
            'the recovered owned dodge indicator must be visible')
        assert(_P._root:visible() and _P:verify(),
            'the recovered owned player must certify')
        """)

    def test_unmediated_custom_leaf_write_is_not_laundered_at_ordinary_update(self):
        lua = fixture()
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local custom = _chain.custom
        assert(_RT._h5_groups and _RT._h5_groups.local_p_dodge,
            'positive precondition: radial_custom must be leased')
        assert(_RT._dodge_binding and _RT._dodge_binding.leased == true
            and _RT._dodge_binding.certified == true,
            'positive precondition: the dodge binding must be leased and certified')
        assert(near(custom:alpha(), 0),
            'positive precondition: radial_custom is leased to alpha 0')

        -- An unbracketed leaf write is not a native relay publication. The next
        -- ordinary update must preserve it and fail the owned dodge closed.
        custom:set_color(Color(1, .7, 1, 1))
        _RT:update(_mgr, 1.1, .1)
        assert(near(custom:alpha(), 1),
            'the external native alpha must be preserved exactly')
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_dodge == nil,
            'the conflicting exact lease must be released')
        local binding = _RT._dodge_binding
        assert(not (binding and binding.leased == true and binding.certified == true),
            'the local dodge binding must not stay leased and certified')
        assert(_P._gauge._dodge_indicator:visible() == false,
            'the owned dodge fallback must hide')
        assert(_P._gauge._rendered_dodge_ratio == nil,
            'the owned dodge fallback must render no ratio')
        assert(custom == _chain.radial:child('radial_custom'),
            'the exact native radial_custom leaf must be retained')
        """)

    def test_missing_authoritative_dodge_source_fails_closed_then_recovers(self):
        lua = fixture(native_custom_source=True)
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local custom = _chain.custom
        local slot = HUDManager.PLAYER_PANEL

        -- Positive native-owned publication through the actual relay: the same
        -- .7 then the changed .4 source. The native leaf is leased alpha 0 and
        -- the owned bar renders the fresh authoritative .4.
        _mgr:set_teammate_custom_radial(_PP, {current = .7, total = 1})
        assert(near(custom:alpha(), 0),
            'same .7 relay must keep radial_custom leased to alpha 0')
        assert(near(_P._gauge._rendered_dodge_ratio, .7),
            'same .7 relay must keep rendering the owned .7 ratio')
        _mgr:set_teammate_custom_radial(_PP, {current = .4, total = 1})
        assert(near(ACT:get_actor(_PP).health_effects.custom_radial.ratio, .4),
            'the actual actors channel must capture the .4 relay source')
        assert(near(custom:alpha(), 0),
            'the changed .4 relay must keep radial_custom leased to alpha 0')
        assert(near(_P._gauge._rendered_dodge_ratio, .4),
            'the owned bar must render the fresh .4 source')
        assert(_RT._dodge_binding and _RT._dodge_binding.leased == true
            and _RT._dodge_binding.certified == true,
            'positive precondition: the dodge binding is leased and certified')

        -- The public getter temporarily loses only the local source. The
        -- ordinary throttled update must fail closed instead of reusing the
        -- stale gauge ratio.
        local raw_get_actor = ACT.get_actor
        ACT.get_actor = function(self, s)
            if s == slot then return nil end
            return raw_get_actor(self, s)
        end
        assert(ACT:get_actor(_PP) == nil,
            'the local getter substitution must report no source')

        _RT:update(_mgr, 1.001, .001)
        assert(near(custom:alpha(), 1),
            'missing authoritative source must restore native alpha 1')
        assert(custom == _chain.radial:child('radial_custom'),
            'the exact native radial_custom leaf must be retained')
        assert(near(custom:color().r, .4),
            'the native .4 color payload must be preserved on failure')
        assert(_P._gauge._dodge_indicator:visible() == false,
            'the owned dodge bar must hide when the source is missing')
        assert(_P._gauge._rendered_dodge_ratio == nil,
            'the owned dodge renderer must not fall back to a stale ratio')
        local binding = _RT._dodge_binding
        assert(not (binding and binding.leased == true and binding.certified == true),
            'no dodge binding may stay leased and certified without a source')
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_dodge == nil,
            'the local dodge lease must be released when the source is missing')

        -- The absent-source contract must be idempotent: a second and a third
        -- consecutive ordinary throttled update must stay failed closed. The
        -- release clears the fresh-authoritative flag, so a guard relying on
        -- that flag alone would let the stale gauge ratio resurrect here.
        local function assert_absent_source_contract(step)
            assert(near(custom:alpha(), 1),
                'missing source must keep native alpha 1 (' .. step .. ')')
            assert(custom == _chain.radial:child('radial_custom'),
                'the exact native radial_custom leaf must be retained (' .. step .. ')')
            assert(near(custom:color().r, .4),
                'the native .4 color payload must be preserved (' .. step .. ')')
            assert(_P._gauge._dodge_indicator:visible() == false,
                'the owned dodge bar must stay hidden without a source (' .. step .. ')')
            assert(_P._gauge._rendered_dodge_ratio == nil,
                'the owned dodge renderer must not resurrect a stale ratio (' .. step .. ')')
            local held = _RT._dodge_binding
            assert(not (held and held.leased == true and held.certified == true),
                'no dodge binding may stay leased and certified without a source ('
                    .. step .. ')')
            assert(not _RT._h5_groups or _RT._h5_groups.local_p_dodge == nil,
                'the local dodge lease must stay released without a source (' .. step .. ')')
        end

        -- A globally hidden owned root would conceal a resurrected local bar, so
        -- exercise the real sync directly before the next runtime update under
        -- the same missing getter and demand the same contract after each call.
        if _P._root:visible() ~= true then
            _RT:_sync_local_dodge()
            assert_absent_source_contract('direct sync 1')
            _RT:_sync_local_dodge()
            assert_absent_source_contract('direct sync 2')
        end

        _RT:update(_mgr, 1.0015, .0005)
        assert_absent_source_contract('second throttled update')
        _RT:update(_mgr, 1.00175, .00025)
        assert_absent_source_contract('third throttled update')

        ACT.get_actor = raw_get_actor
        _RT:update(_mgr, 1.002, .001)
        assert(near(custom:alpha(), 0),
            'the real getter must re-lease radial_custom to alpha 0')
        assert(custom == _chain.radial:child('radial_custom'),
            'recovery must keep the same native radial_custom leaf')
        assert(near(_P._gauge._rendered_dodge_ratio, .4),
            'the owned bar must recover the .4 source without a stale fallback')
        local recovered = _RT._dodge_binding
        assert(recovered ~= nil and recovered.leased == true
            and recovered.certified == true,
            'the recovered dodge binding must be leased and certified')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_dodge ~= nil,
            'the recovered dodge group must be acquired')
        assert(_P._root:visible() and _P:verify(),
            'the owned player must recover and certify after the getter returns')
        """)

    def test_same_ratio_publication_reverifies_corrupted_owned_dodge(self):
        lua = fixture(native_custom_source=True)
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local ACT = kyohud.hud.actors
        local custom = _chain.custom
        local gauge = _P._gauge
        local fill = gauge._dodge_indicator

        _mgr:set_teammate_custom_radial(_PP, {current = .7, total = 1})
        assert(near(custom:alpha(), 0),
            'positive precondition: radial_custom is leased to alpha 0')
        assert(near(gauge._rendered_dodge_ratio, .7),
            'positive precondition: the owned bar renders .7')
        assert(_RT._dodge_binding and _RT._dodge_binding.leased == true
            and _RT._dodge_binding.certified == true,
            'positive precondition: the dodge binding is leased and certified')

        -- Corrupt the actual owned dodge fill through the panel width setter
        -- while the authoritative source stays exactly the same .7.
        local original_w = fill:w()
        if type(fill.set_w) ~= 'function' then
            function fill:set_w(v)
                self:set_shape(self:x(), self:y(), v, self:h())
            end
        end
        fill:set_w(original_w + 3)
        assert(fill:w() == original_w + 3,
            'the owned dodge fill width must actually be corrupted')
        assert(near(ACT:get_actor(_PP).health_effects.custom_radial.ratio, .7),
            'the source ratio must remain the same .7')

        -- A same-ratio relay must not trust the previous frame flag: the real
        -- targeted P.verify_perk('dodge') has to inspect the corrupted owned
        -- primitive.
        local raw_verify_perk = _P.verify_perk
        local verify_count = 0
        _P.verify_perk = function(self, kind, ...)
            if kind == 'dodge' then
                verify_count = verify_count + 1
            end
            return raw_verify_perk(self, kind, ...)
        end
        _mgr:set_teammate_custom_radial(_PP, {current = .7, total = 1})
        _P.verify_perk = raw_verify_perk
        assert(verify_count > 0,
            'the same-ratio relay must run the real P.verify_perk(dodge)')

        assert(near(custom:alpha(), 1),
            'failed certification must restore the native alpha 1')
        assert(custom == _chain.radial:child('radial_custom'),
            'the exact native radial_custom leaf must be retained')
        assert(near(custom:color().r, .7),
            'the native .7 color payload must be preserved')
        assert(gauge._dodge_indicator:visible() == false,
            'the owned dodge bar must hide after failed certification')
        assert(gauge._rendered_dodge_ratio == nil,
            'the owned dodge renderer must clear the uncertified ratio')
        local binding = _RT._dodge_binding
        assert(not (binding and binding.leased == true and binding.certified == true),
            'failed certification must drop the leased and certified binding')
        assert(not _RT._h5_groups or _RT._h5_groups.local_p_dodge == nil,
            'failed certification must release the local dodge lease')
        """)

    def test_native_absorption_blink_does_not_query_network_dependent_getter(self):
        lua = fixture()
        lua.execute(r"""
        local function near(a, b)
            return type(a) == 'number' and type(b) == 'number'
                and math.abs(a - b) < .00001
        end
        local owned_shield = _chain.absorb_shield
        local owned_health = _chain.absorb_health
        local radial = _chain.radial

        -- Establish the native published amount 5 through the actual native
        -- entry and a normal runtime update with a valid gameplay getter.
        managers.player.damage_absorption = function(self) return 5 end
        _mgr:set_absorb_active(_PP, 5)
        _RT:update(_mgr, 1.1, .1)
        assert(_chain.teammate._absorb_active_amount == 5,
            'native entry must publish amount 5 before the blink')
        assert(_RT._h5_groups and _RT._h5_groups.local_p_absorption ~= nil,
            'positive precondition: the absorption lease must be acquired')
        assert(near(_P._gauge._absorption_render_amount, 5)
            and _P._gauge._absorption_render_known == true,
            'positive precondition: the owned render source must be amount 5')
        assert(near(owned_shield:alpha(), 0) and near(owned_health:alpha(), 0),
            'positive precondition: both native leaves must be leased to alpha 0')
        assert(_P._root:visible() and _P:verify(),
            'positive precondition: the owned player must be visible and certified')

        -- Network-dependent real PlayerManager:damage_absorption body
        -- (playermanager.lua:387-398). The empty _damage_absorption table keeps
        -- the digest loop inactive; a wrongly called getter must reach the
        -- actual local_peer() nil dereference.
        managers.player._damage_absorption = {}
        managers.network = managers.network or {}
        function managers.network:session()
            return {local_peer = function() return nil end}
        end
        managers.modifiers = managers.modifiers or {}
        managers.modifiers.modify_value = function(self, key, value)
            return value
        end
        local function native_absorption(self)
            local total = 0
            for _, absorption in pairs(self._damage_absorption) do
                total = total + Application:digest_value(absorption, false)
            end
            total = total + self:get_best_cocaine_damage_absorption(
                managers.network:session():local_peer():id())
            total = managers.modifiers:modify_value(
                "PlayerManager:GetDamageAbsorption", total)
            return total
        end
        _G._absorb_getter_attempts = 0
        managers.player.damage_absorption = function(self)
            _G._absorb_getter_attempts = _G._absorb_getter_attempts + 1
            return native_absorption(self)
        end

        -- Resume the actual native blink before any runtime repair.
        _chain.absorb_health:animate(function(o)
            _chain.teammate:animate_update_absorb_active(o)
        end)
        _KY_step_animations(.016)
        _KY_step_animations(.05)

        assert(_G._absorb_getter_attempts == 0,
            'the native HUD blink must validate the published _absorb_active_amount '
            .. 'and must not call the network-dependent PlayerManager getter')
        assert(owned_shield == radial:child('radial_absorb_shield_active')
            and owned_health == radial:child('radial_absorb_health_active'),
            'the native blink must retain the exact replacement leaf identities')
        assert(near(owned_shield:alpha(), 0) and near(owned_health:alpha(), 0),
            'the native blink must not leak the leased leaves above alpha 0')
        assert(_chain.teammate._absorb_active_amount == 5,
            'the published native absorption amount must remain 5')
        assert(near(_P._gauge._absorption_render_amount, 5)
            and _P._gauge._absorption_render_known == true,
            'the owned render source must remain the published amount 5')
        assert(_P._root:visible() and _P:verify(),
            'the owned player must remain visible and certified before any repair')
        assert(_KY_ANIM_ERROR == nil,
            'the native absorption blink must not raise Lua errors')
        """)


if __name__ == "__main__":
    unittest.main()
