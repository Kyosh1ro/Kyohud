"""Local perk publications: count writes to the actual retained gauge, not the native relay."""
import itertools
import unittest

from test_hud_perk_native_writes import fixture


WATCH = '''
local g = _P._gauge
local ui = getmetatable(panel_double).__index
local tracked = {}
for _, d in ipairs(g._expected) do tracked[d.p] = true end
local track, fill, native = g._armor_bg, g._dodge_indicator, _chain.custom
local writes, shapes = 0, 0
local setters = {'set_visible', 'set_layer', 'set_color', 'set_alpha', 'set_shape', 'set_text',
    'set_font_size', 'set_range_color', 'set_align', 'set_position', 'set_image', 'set_rotation'}
for _, key in ipairs(setters) do
    local setter = assert(ui[key])
    ui[key] = function(self, ...)
        if tracked[self] then
            writes = writes + 1
            if self == fill and key == 'set_shape' then shapes = shapes + 1 end
        end
        return setter(self, ...)
    end
end
local function publish(x)
    _mgr:set_teammate_custom_radial(_PP, {current=x, total=1})
end
local function check(x)
    assert(_P._gauge == g and g._dodge_indicator == fill and track:w() > 0)
    assert(_P._root:visible() and g._dodge_bg:visible() and fill:visible() and _P:verify())
    assert(math.abs(fill:w() - x * track:w()) < .001 and g._rendered_dodge_ratio == x)
    assert(_RT._h5_groups.local_p_dodge and native:alpha() == 0)
end
'''


METER = WATCH + '''
local meter, capacity = g._info_meter_fill, g._info_meter_bg
local function signal(current, total)
    _KY_INFO_CURRENT, _KY_INFO_TOTAL = current, total
    _mgr:set_info_meter(_PP, {current=current, total=total, max=1})
end
local function leased(current, total)
    assert(_P._root:visible() and g == _P._gauge and _P:verify() and _P:verify_perk('maniac'))
    assert(meter == g._info_meter_fill and capacity == g._info_meter_bg and track:w() > 0)
    assert(meter:visible() and capacity:visible() and _RT._h5_groups.local_p_maniac)
    assert(_chain.rim:alpha() == 0 and _chain.rimbg:alpha() == 0)
    local s = g._health_effects.info_meter
    assert(s.known and s.current == current and s.total == total)
    assert(math.abs(meter:w() - track:w() * current) < .001)
    assert(math.abs(capacity:w() - track:w() * total) < .001)
end
local function settle(current, total)
    writes = 0
    signal(current, total); leased(current, total)
    _KY_step_animations(.3); assert(not _KY_ANIM_ERROR); leased(current, total)
    return writes
end
assert(not _RT._h5_groups.local_p_maniac and not meter:visible())
if not cold then settle(.4, .7) end
'''


class MeterPaint(unittest.TestCase):
    def test_capacity_and_fill_progress_independently_without_repainting_the_player(self):
        vm = fixture(native_info_source=True)
        counts = vm.execute(METER + '''
            _RT:update(_mgr, 1.001, .001); assert(not _P._update_ran_now)
            local same = settle(.4, .7)
            local progress = settle(.55, .7)
            local changed_max = settle(.55, .8)
            local empty = settle(0, .8)
            local both = settle(.34, .6)
            signal(0, 0); _KY_step_animations(.3)
            assert(_P:verify() and not meter:visible() and not capacity:visible())
            assert(not _chain.rim:visible() and not _chain.rimbg:visible())
            _RT:update(_mgr, 1.1, .099); assert(not _RT._h5_groups.local_p_maniac)
            settle(.6, .8)
            return same, progress, changed_max, empty, both
        ''')
        self.assertEqual(counts, (0, 1, 1, 1, 2))

    def test_a_real_capture_repairs_drift_and_refreshes_concurrent_damage(self):
        for verifier in ('gauge', 'player', 'original'):
            with self.subTest(verifier=verifier):
                vm = fixture(native_info_source=True)
                vm.globals().verifier = verifier
                vm.execute(METER + '''
                    local full, gauge = _P.verify, g.verify
                    g.health_text:set_text('oops'); meter:set_alpha(.12)
                    assert(not gauge(g))
                    if verifier == 'player' then _P.verify = function() return true end end
                    if verifier == 'gauge' then g.verify = function() return true end end
                    signal(.5, .7)
                    _P.verify, g.verify = full, gauge
                    leased(.5, .7); assert(g.health_text:text() == '60%')
                    _KY_step_animations(.3)
                    _KY_test_damage._health = 32
                    _mgr:set_player_health({current=32, total=100})
                    settle(.5, .7); assert(g.health_text:text() == '32%')
                    assert(_P._delayed_source_receipt.health_current == 32)
                ''')

    def test_failed_publication_exposes_only_native_then_reuses_the_meter(self):
        failures = ('silent', 'throws', 'missing', 'decline', 'late', 'source', 'full_source', 'stale')
        for cold, failure in itertools.product((True, False), failures):
            with self.subTest(cold=cold, failure=failure):
                vm = fixture(native_info_source=True)
                vm.globals().failure = failure
                vm.globals().cold = cold
                vm.execute(METER + '''
                    local capture, verify = _P._capture_and_render, _P.verify_perk
                    local actors, n = kyohud.hud.actors, 0
                    local get = actors.get_actor
                    if failure == 'silent' or failure == 'throws' then
                        meter.set_shape = function()
                            n = n + 1
                            if failure == 'throws' then error('refused') end
                        end
                    elseif failure == 'missing' then _P._capture_and_render = nil
                    elseif failure == 'decline' then
                        _P._capture_and_render = function() n = n + 1; return false end
                    elseif failure == 'late' then
                        _P.verify_perk = function(self, kind, ...)
                            if kind == 'maniac' then
                                n = n + 1
                                if n == 2 then return false end
                            end
                            return verify(self, kind, ...)
                        end
                    else
                        actors.get_actor = function(self, slot, channel)
                            if slot == _PP and (failure == 'source' and channel == 'info_meter'
                                or failure == 'full_source' and not channel) then
                                n = n + 1; return nil
                            end
                            local result = get(self, slot, channel)
                            if slot == _PP and failure == 'stale' and not channel then
                                n = n + 1; result.health_effects.info_meter.current = .23
                            end
                            return result
                        end
                    end
                    signal(.55, .7)
                    assert(failure == 'missing' or n > 0)
                    local function fallback(settled)
                        assert(not _RT._h5_groups.local_p_maniac, 'uncertified lease')
                        assert(_chain.rim:alpha() == 1 and _chain.rimbg:alpha() == 1)
                        -- The real native tween starts at the old width (zero at cold start).
                        assert(_chain.rim:visible() == (settled or not cold) and _chain.rimbg:visible())
                        assert(math.abs(_chain.rimbg:color().r - .7) < .001)
                        assert(not _RT._maniac_publication and not g._info_meter_publication)
                        assert(not _P._root:visible() or (not meter:visible() and not capacity:visible()),
                            'native and owned meters overlap')
                    end
                    fallback(false); _KY_step_animations(.3); fallback(true)
                    assert(not _KY_ANIM_ERROR and math.abs(_chain.rim:color().r - .55) < .001)
                    meter.set_shape = nil
                    _P._capture_and_render, _P.verify_perk, actors.get_actor = capture, verify, get
                    _RT:update(_mgr, 1.001, .001); assert(not _P._update_ran_now); fallback(true)
                    _RT:update(_mgr, 1.1, .099); _RT:update(_mgr, 1.2, .1); leased(.55, .7)
                ''')

    def test_swan_song_layout_cannot_republish_a_withdrawn_maniac_snapshot(self):
        for failure, next_ratio in itertools.product(('shape', 'tween', 'detached'), (0, .63)):
            with self.subTest(failure=failure, next_ratio=next_ratio):
                vm = fixture(native_info_source=True)
                vm.globals().failure, vm.globals().next_ratio = failure, next_ratio
                vm.execute(METER + '''
                    publish(.57); _RT:update(_mgr, 1.001, .001); check(.57); leased(.4, .7)
                    local attempts = 0
                    if failure == 'shape' then meter.set_shape = function() error('refused') end end
                    if failure == 'detached' then
                        meter.parent = function() return _chain.radial end
                        for _, k in ipairs(setters) do meter[k] = function() attempts = attempts + 1 end end
                    end
                    signal(.55, .7); _KY_step_animations(.1)
                    if failure == 'tween' then leased(.55, .7); meter:set_alpha(.13) end
                    _KY_step_animations(.2); assert(not _KY_ANIM_ERROR)
                    if failure == 'shape' then meter.set_shape = nil end
                    local function fallback()
                        assert(not _RT._h5_groups.local_p_maniac)
                        assert(_chain.rim:alpha() == 1 and _chain.rimbg:alpha() == 1)
                        assert(not capacity:visible() and (failure == 'detached' or not meter:visible()),
                            'another perk revived the withdrawn meter')
                        assert(attempts == 0, 'foreign meter was written')
                    end
                    fallback(); publish(next_ratio); fallback()
                    if failure == 'detached' then
                        meter.parent = nil
                        for _, k in ipairs(setters) do meter[k] = nil end
                    elseif next_ratio > 0 then check(next_ratio)
                    else assert(not fill:visible() and not native:visible()) end
                    _RT:update(_mgr, 1.1, .099); _RT:update(_mgr, 1.2, .1); leased(.55, .7)
                ''')

    def test_meter_detached_during_readback_is_not_resized(self):
        vm = fixture(native_info_source=True)
        vm.execute(METER + '''
            local layer, resize = meter.layer, meter.set_shape
            local reads, attempts = 0, 0
            meter.layer = function(...)
                reads = reads + 1
                meter.parent = function() return _chain.radial end
                return layer(...)
            end
            meter.set_shape = function(...)
                attempts = attempts + 1
                return resize(...)
            end
            signal(.5, .7); _KY_step_animations(.3)
            assert(reads > 0 and not _KY_ANIM_ERROR and not _RT._h5_groups.local_p_maniac)
            assert(_chain.rim:alpha() == 1 and _chain.rimbg:alpha() == 1 and not capacity:visible())
            assert(attempts == 0, 'resized detached meter during publication')
            meter.parent, meter.layer, meter.set_shape = nil, nil, nil
            _RT:update(_mgr, 1.1, .1); _RT:update(_mgr, 1.2, .1); leased(.5, .7)
        ''')

    def test_terminal_failure_mutes_only_the_owned_pair_until_repair(self):
        for part, refusal in itertools.product(('fill', 'capacity'), ('silent', 'throws')):
            with self.subTest(part=part, refusal=refusal):
                vm = fixture(native_info_source=True)
                vm.globals().part, vm.globals().refusal = part, refusal
                vm.execute(METER + '''
                    local p = part == 'fill' and meter or capacity
                    local n = 0
                    p.set_visible = function()
                        n = n + 1
                        if refusal == 'throws' then error('refused') end
                    end
                    signal(0, 0)
                    assert(n > 0 and not _RT._h5_groups.local_p_maniac)
                    assert(not meter:visible() or meter:alpha() == 0)
                    assert(not capacity:visible() or capacity:alpha() == 0)
                    assert(not g:verify() and not g._info_meter_publication)
                    p.set_visible = nil; _KY_step_animations(.3)
                    assert(not _chain.rim:visible() and not _chain.rimbg:visible())
                    _RT:update(_mgr, 1.1, .1); assert(_P:verify() and not meter:visible() and not capacity:visible())
                    settle(.55, .7)
                ''')


class PerkPaint(unittest.TestCase):
    def test_all_perk_checks_follow_live_rails_in_order_and_reject_substitution(self):
        fixture().execute('''
            local g = _P._gauge
            local keys = {'_armor_bg', 'armor_fill', '_health_bg', 'health_fill'}
            local seq = {}
            for i, key in ipairs(keys) do
                local p = assert(g[key])
                local parent = p.parent
                p.parent = function(self, ...)
                    seq[#seq + 1] = i
                    return parent(self, ...)
                end
            end
            for _, kind in ipairs({'vitals', 'maniac', 'dodge', 'absorption'}) do
                for i, key in ipairs(keys) do
                    local p = g[key]
                    seq = {}; assert(g:verify_perk(kind) and table.concat(seq) == '1234')
                    local read = p.alpha
                    p.alpha = function() return 0/0 end
                    assert(not g:verify_perk(kind))
                    p.alpha = read
                    g[key] = nil
                    assert(not g:verify_perk(kind))
                    g[key] = g[keys[i%4+1]]
                    assert(not g:verify_perk(kind), 'accepted another valid rail as '..key..' for '..kind)
                    assert(not g:verify(), 'full gauge missed the same substitution')
                    g[key] = p
                    seq = {}; assert(g:verify_perk(kind) and table.concat(seq) == '1234')
                    assert(g:verify())
                end
            end
        ''')

    def test_substituted_rail_cannot_be_rebound_by_a_repair_or_a_meter_commit(self):
        fixture(native_info_source=True).execute(METER + '''
            leased(.4, .7)
            local track, body = g._armor_bg, g.armor_fill
            assert(body ~= track and g:verify())
            g._armor_bg = body
            writes = 0
            assert(not g:apply_info_meter({known=true, current=.3, total=.7, max=1}), 'used fill as track')
            g:_layout()
            assert(writes == 0 and not g:verify() and not g:verify_perk('maniac'))
            g._armor_bg = track
            _RT:update(_mgr, 1.1, .1); _RT:update(_mgr, 1.2, .1)
            leased(.4, .7); assert(g._armor_bg == track and g.armor_fill == body)
        ''')

    def test_retirement_stops_writing_if_an_owned_setter_detaches_its_target(self):
        for part in ('back', 'fill', 'capacity', 'meter'):
            with self.subTest(part=part):
                dodge = part in ('back', 'fill')
                vm = fixture(native_custom_source=True) if dodge else fixture(native_info_source=True)
                vm.globals().part = part
                vm.execute((WATCH if dodge else METER) + '''
                    local blue = part == 'back' or part == 'fill'
                    local p = ({back=g._dodge_bg, fill=fill, capacity=capacity, meter=meter})[part]
                    assert(p:visible() and p:parent() == g.root and _P:verify())
                    local changed, foreign = 0, 0
                    for _, key in ipairs(setters) do
                        local setter = p[key]
                        p[key] = function(self, ...)
                            if self:parent() ~= g.root then foreign = foreign + 1 end
                            local result = setter(self, ...)
                            if key == 'set_shape' then
                                changed = changed + 1
                                self.parent = function() return _chain.radial end
                            end
                            return result
                        end
                    end
                    if blue then
                        publish(0)
                        assert(not native:visible() and not _RT._h5_groups.local_p_dodge)
                    else
                        signal(0, 0); _KY_step_animations(.3)
                        assert(not _KY_ANIM_ERROR and not _RT._h5_groups.local_p_maniac)
                        assert(_chain.rim:alpha() == 1 and _chain.rimbg:alpha() == 1)
                    end
                    assert(changed == 1 and foreign == 0, 'foreign writes: '..foreign)
                    p.parent = nil
                    for _, key in ipairs(setters) do p[key] = nil end
                    _RT:update(_mgr, 1.1, .1); _RT:update(_mgr, 1.2, .1)
                    assert(_P:verify() and not p:visible())
                ''')

    def test_retirement_and_fresh_restart_only_touch_the_blue_pair(self):
        vm = fixture(native_custom_source=True)
        counts = vm.execute(WATCH + '''
            _RT:update(_mgr, 1.001, .001); assert(not _P._update_ran_now)
            check(.7)
            local back = g._dodge_bg
            local other = 0
            for _, key in ipairs(setters) do
                local setter = ui[key]
                ui[key] = function(self, ...)
                    if tracked[self] and self ~= back and self ~= fill then other = other + 1 end
                    return setter(self, ...)
                end
            end
            writes = 0
            publish(0)
            assert(not native:visible() and not _RT._h5_groups.local_p_dodge)
            assert(not back:visible() and not fill:visible() and fill:w() == 0 and _P:verify())
            local finish = writes
            writes = 0
            publish(0); publish(.51)
            assert(native:visible() and native:alpha() == 1 and not fill:visible() and not back:visible())
            assert(not _RT._h5_groups.local_p_dodge and _P:verify())
            local pending = writes
            writes = 0
            _RT:update(_mgr, 1.003, .002); assert(not _P._update_ran_now); check(.51)
            assert(back == g._dodge_bg and back:w() == track:w())
            return finish, pending, writes, other
        ''')
        finish, pending, restart, other = counts
        self.assertEqual((pending, other), (0, 0), counts)
        self.assertTrue(0 < finish <= 4 and 0 < restart <= 4, counts)

    def test_swan_song_progress_only_changes_fill_between_presentations(self):
        vm = fixture(native_custom_source=True)
        counts = vm.execute(WATCH + '''
            _RT:update(_mgr, 1.001, .001); assert(not _P._update_ran_now)
            check(.7); writes, shapes = 0, 0
            for _, x in ipairs({.65, .4, .4, .16, .63}) do publish(x); check(x) end
            local n, s = writes, shapes
            publish(0)
            assert(not native:visible() and not fill:visible() and not g._dodge_bg:visible())
            assert(not _RT._h5_groups.local_p_dodge and _P:verify())
            -- No active lease after zero: show the native publication until
            -- ordinary sync, even on a tick too early to present the player.
            publish(.51)
            assert(native:visible() and native:alpha() == 1 and math.abs(native:color().r - .51) < .001)
            assert(not fill:visible() and not _RT._h5_groups.local_p_dodge)
            _RT:update(_mgr, 1.003, .002); assert(not _P._update_ran_now); check(.51)
            return n, s
        ''')
        self.assertEqual(counts, (4, 4))

    def test_changed_progress_repairs_drift_even_with_a_replaced_verifier(self):
        for replaced in (False, True):
            with self.subTest(replaced=replaced):
                vm = fixture(native_custom_source=True)
                vm.globals().replaced = replaced
                vm.execute(WATCH + '''
                    check(.7)
                    local verify = g.verify
                    g.health_text:set_text('oops'); g._dodge_bg:set_alpha(.12)
                    assert(not verify(g))
                    if replaced then g.verify = function() return true end end
                    publish(.4); g.verify = verify; check(.4)
                    assert(g.health_text:text() == '60%' and math.abs(g._dodge_bg:alpha() - .35) < .001)
                ''')

    def test_zero_retires_both_primitives_even_if_one_setter_fails(self):
        for part in ('fill', 'back'):
            for key in ('set_shape', 'set_visible'):
                with self.subTest(part=part, key=key):
                    vm = fixture(native_custom_source=True)
                    vm.globals().part, vm.globals().key = part, key
                    vm.execute(WATCH + '''
                        check(.7)
                        local back = g._dodge_bg
                        local p = part == 'fill' and fill or back
                        local attempts = 0
                        p[key] = function()
                            attempts = attempts + 1
                            if key == 'set_shape' then error('refused') end
                        end
                        publish(0)
                        assert(attempts > 0 and not native:visible() and not _RT._h5_groups.local_p_dodge)
                        assert(not back:visible() or back:alpha() == 0)
                        assert(not fill:visible() or fill:alpha() == 0)
                        assert(not g:verify(), 'failed withdrawal is not a full certificate')
                        p[key] = nil
                        _RT:update(_mgr, 1.1, .1); assert(not fill:visible() and not back:visible())
                        publish(.53); _RT:update(_mgr, 1.2, .1); check(.53)
                        assert(g._dodge_bg == back and math.abs(fill:alpha() - .55) < .001)
                    ''')

    def test_refusal_at_final_readback_or_acquisition_withdraws_the_render(self):
        for refusal in ('verify', 'acquire'):
            with self.subTest(refusal=refusal):
                vm = fixture(native_custom_source=True)
                vm.globals().refusal = refusal
                vm.execute(WATCH + '''
                    check(.7)
                    local verify, acquire = _P.verify_perk, _RT._h5_acquire_group
                    local proofs, attempts = 0, 0
                    _P.verify_perk = function(self, kind, ...)
                        if kind == 'dodge' then
                            proofs = proofs + 1
                            if refusal == 'verify' and proofs == 2 then return false end
                        end
                        return verify(self, kind, ...)
                    end
                    _RT._h5_acquire_group = function(self, key, ...)
                        if key == 'local_p_dodge' then attempts = attempts + 1; return false end
                        return acquire(self, key, ...)
                    end
                    publish(.47)
                    assert(proofs == 2 and attempts == (refusal == 'verify' and 0 or 1))
                    assert(native:visible() and native:alpha() == 1 and math.abs(native:color().r - .47) < .001)
                    assert(not _RT._h5_groups.local_p_dodge and not _RT._dodge_binding.leased)
                    assert(not fill:visible() and not g._dodge_bg:visible(), 'duplicate after late refusal')
                    _P.verify_perk, _RT._h5_acquire_group = verify, acquire
                    _RT:update(_mgr, 1.10, .10)
                    if refusal == 'verify' then check(.47)
                    else assert(native:alpha() == 1 and not fill:visible(), 'conflict stays blocked') end
                ''')

    def test_fill_detached_during_readback_is_not_resized(self):
        vm = fixture(native_custom_source=True)
        vm.execute(WATCH + '''
            check(.7)
            local measure, resize = g.health_text.text_rect, fill.set_shape
            local reads, attempts = 0, 0
            g.health_text.text_rect = function(...)
                reads = reads + 1
                fill.parent = function() return _chain.radial end
                return measure(...)
            end
            fill.set_shape = function(...)
                attempts = attempts + 1
                return resize(...)
            end
            publish(.44)
            assert(reads > 0 and not _RT._h5_groups.local_p_dodge)
            assert(native:visible() and native:alpha() == 1 and not g._dodge_bg:visible())
            assert(attempts == 0, 'resized detached fill during publication')
            g.health_text.text_rect, fill.parent, fill.set_shape = nil, nil, nil
            _RT:update(_mgr, 1.1, .1); _RT:update(_mgr, 1.2, .1); check(.44)
        ''')

    def test_detached_fill_is_never_written_or_accepted(self):
        vm = fixture(native_custom_source=True)
        vm.execute(WATCH + '''
            check(.7)
            local attempts = 0
            fill.parent = function() return _chain.radial end
            for _, k in ipairs(setters) do fill[k] = function() attempts = attempts + 1 end end
            publish(.47)
            assert(native:alpha() == 1 and native:visible() and not _RT._h5_groups.local_p_dodge)
            assert(attempts == 0, 'must not touch a detached fill')
            assert(not g._dodge_bg:visible() and not g:verify_perk('dodge'))
            fill.parent = nil
            for _, k in ipairs(setters) do fill[k] = nil end
            _RT:update(_mgr, 1.1, .1); _RT:update(_mgr, 1.2, .1); check(.47)
        ''')

    def test_rejected_shape_restores_native_before_return_then_recovers(self):
        for throws in (False, True):
            with self.subTest(throws=throws):
                vm = fixture(native_custom_source=True)
                vm.globals().throws = throws
                vm.execute(WATCH + '''
                    check(.7)
                    local attempts = 0
                    function fill:set_shape(...)
                        attempts = attempts + 1
                        if throws then error('shape refused') end
                    end
                    publish(.4)
                    assert(attempts > 0 and not fill:visible() and not _RT._h5_groups.local_p_dodge)
                    assert(native:visible() and native:alpha() == 1 and math.abs(native:color().r - .4) < .001)
                    fill.set_shape = nil
                    _RT:update(_mgr, 1.1, .1); _RT:update(_mgr, 1.2, .1); check(.4)
                ''')
