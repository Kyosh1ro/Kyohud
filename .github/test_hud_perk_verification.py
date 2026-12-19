"""Red-first per-channel perk verification and native-resume forwarding.

TEST ONLY. The intended production APIs do not exist yet:

    P:verify_perk(kind)   -- player panel targeted verifier
    G:verify_perk(kind)   -- owned gauge targeted verifier
    kind = "maniac" | "absorption" | "dodge"

Both tests assert those functions are callable before driving any behaviour, so
the first RED is an explicit missing-API failure rather than a later helper
error. No test-side verifier is implemented, no whitelist/state is seeded and no
production or older test file is modified.

The fixtures and native relays come from the existing native-write suite:
fixture(native_custom_source=True) mounts the positive local player under a
native HUDTeammate chain and publishes the real .7 dodge radial. Absorption is
then published through the actual HUDManager:set_absorb_active relay and an
ordinary runtime update, exactly like the existing native blink coverage.
"""
import unittest

from test_hud_perk_native_writes import fixture

API_PREFLIGHT = r'''
_perk_verify_api = {
    player = type(_P) == "table" and type(_P.verify_perk) == "function",
    gauge = type(_P) == "table" and type(_P._gauge) == "table"
        and type(_P._gauge.verify_perk) == "function",
}
'''


def _require_api(case, lua):
    lua.execute(API_PREFLIGHT)
    api = lua.globals()._perk_verify_api
    case.assertTrue(bool(api["player"]),
        "RED: P:verify_perk(kind) must exist on the owned player panel and "
        "certify maniac/absorption/dodge primitives")
    case.assertTrue(bool(api["gauge"]),
        "RED: G:verify_perk(kind) must exist on the owned gauge and certify "
        "maniac/absorption/dodge primitives")


CHANNEL_SCRIPT = r'''
local P = _P
local G = P._gauge
local RT = _RT

local function near(a, b)
    return type(a) == "number" and type(b) == "number"
        and math.abs(a - b) <= 0.0001
end

local function geom(p)
    return {x = p:x(), y = p:y(), w = p:w(), h = p:h()}
end

local function same_geom(a, b)
    return a ~= nil and b ~= nil
        and near(a.x, b.x) and near(a.y, b.y)
        and near(a.w, b.w) and near(a.h, b.h)
end

local function corrupt(p, label)
    local before = geom(p)
    p:set_shape(before.x + 3, before.y, before.w, before.h)
    local after = geom(p)
    assert(not same_geom(after, before),
        "test corruption must alter the " .. label .. " geometry")
    assert(near(after.x, before.x + 3),
        "test corruption must be observable on the " .. label .. " primitive")
    return before
end

local function restore(p, before, label)
    p:set_shape(before.x, before.y, before.w, before.h)
    assert(same_geom(geom(p), before),
        "test restoration must exactly restore the " .. label .. " geometry")
end

local function full_positive(label)
    assert(P:verify() == true,
        "full P:verify must stay positive at " .. label)
    assert(G:verify() == true,
        "full G:verify must stay positive at " .. label)
end

local function targeted_positive(kind, label)
    assert(P:verify_perk(kind) == true,
        "P:verify_perk(" .. kind .. ") must certify the positive " .. label)
    assert(G:verify_perk(kind) == true,
        "G:verify_perk(" .. kind .. ") must certify the positive " .. label)
end

-- Actual absorption setup through the real native relay and an ordinary update.
managers.player.damage_absorption = function() return 5 end
_mgr:set_absorb_active(_PP, 5)
_RT:update(_mgr, 1.1, .1)

assert(RT._h5_groups ~= nil and RT._h5_groups.local_p_maniac ~= nil,
    "positive precondition: the local Maniac group is leased")
assert(RT._h5_groups ~= nil and RT._h5_groups.local_p_dodge ~= nil,
    "positive precondition: the local dodge group is leased")
assert(RT._h5_groups ~= nil and RT._h5_groups.local_p_absorption ~= nil,
    "positive precondition: the local absorption group is leased")
assert(G._info_meter_fill ~= nil and G._info_meter_fill:visible() == true,
    "positive precondition: the owned Maniac fill is visible")
assert(G._absorb_armor ~= nil and G._absorb_armor:visible() == true,
    "positive precondition: the owned absorption contour edge is visible")
assert(G._dodge_indicator ~= nil and G._dodge_indicator:visible() == true,
    "positive precondition: the owned dodge indicator is visible")
full_positive("the positive setup")

local function check_channel(kind, label, target)
    assert(target ~= nil, label .. " required primitive must exist")
    assert(target:visible() == true,
        label .. " required primitive must be visibly rendered")
    full_positive("positive " .. label)
    targeted_positive(kind, label)
    local identity = target
    local before = corrupt(target, label)
    assert(P:verify_perk(kind) == false,
        "P:verify_perk(" .. kind .. ") must reject the corrupted " .. label)
    assert(G:verify_perk(kind) == false,
        "G:verify_perk(" .. kind .. ") must reject the corrupted " .. label)
    restore(target, before, label)
    assert(target == identity,
        label .. " primitive identity must stay stable across corruption")
    assert(P:verify_perk(kind) == true,
        "P:verify_perk(" .. kind .. ") must certify the exact "
            .. label .. " restoration")
    assert(G:verify_perk(kind) == true,
        "G:verify_perk(" .. kind .. ") must certify the exact "
            .. label .. " restoration")
    full_positive("restored " .. label)
end

check_channel("maniac", "info_meter_fill", G._info_meter_fill)
check_channel("absorption", "absorption contour edge", G._absorb_armor)
check_channel("dodge", "dodge_indicator", G._dodge_indicator)

-- Base armor/HP geometry is part of every targeted channel.
local base = {
    {label = "armor_fill", primitive = G._armor_fill_poly},
    {label = "health_fill", primitive = G.health_fill},
}
for _, entry in ipairs(base) do
    assert(entry.primitive ~= nil and entry.primitive:visible() == true,
        "positive precondition: owned " .. entry.label .. " must be visible")
    local identity = entry.primitive
    local before = corrupt(entry.primitive, entry.label)
    for _, kind in ipairs({"maniac", "absorption", "dodge"}) do
        assert(P:verify_perk(kind) == false,
            "P:verify_perk(" .. kind .. ") must reject corrupted base "
                .. entry.label)
    end
    restore(entry.primitive, before, entry.label)
    assert(entry.primitive == identity,
        "base " .. entry.label .. " identity must stay stable")
    for _, kind in ipairs({"maniac", "absorption", "dodge"}) do
        assert(P:verify_perk(kind) == true,
            "P:verify_perk(" .. kind .. ") must accept restored base "
                .. entry.label)
    end
end
full_positive("base geometry restoration")

-- Unknown channels fail closed.
assert(P:verify_perk("unknown") == false,
    "P:verify_perk must return false for an unknown kind")
assert(G:verify_perk("unknown") == false,
    "G:verify_perk must return false for an unknown kind")

-- A missing or dead required target fails its own channel.
local channels = {
    {kind = "maniac", field = "_info_meter_fill"},
    {kind = "absorption", field = "_absorb_armor"},
    {kind = "dodge", field = "_dodge_indicator"},
}
for _, channel in ipairs(channels) do
    local saved = G[channel.field]
    assert(saved ~= nil,
        "positive precondition: the required " .. channel.kind
            .. " target must exist")
    G[channel.field] = nil
    assert(P:verify_perk(channel.kind) == false,
        "P:verify_perk(" .. channel.kind
            .. ") must reject a missing required target")
    assert(G:verify_perk(channel.kind) == false,
        "G:verify_perk(" .. channel.kind
            .. ") must reject a missing required target")
    G[channel.field] = saved
    assert(G[channel.field] == saved,
        channel.kind .. " required target identity must stay stable")
    assert(P:verify_perk(channel.kind) == true,
        "restoring the " .. channel.kind
            .. " target must let P:verify_perk certify")

    local old_alive = alive
    alive = function(obj)
        if obj == saved then return false end
        return old_alive(obj)
    end
    local dead_p = P:verify_perk(channel.kind)
    local dead_g = G:verify_perk(channel.kind)
    alive = old_alive
    assert(dead_p == false,
        "P:verify_perk(" .. channel.kind
            .. ") must reject a dead required target")
    assert(dead_g == false,
        "G:verify_perk(" .. channel.kind
            .. ") must reject a dead required target")
    assert(P:verify_perk(channel.kind) == true,
        "the live restored " .. channel.kind .. " target must certify again")
end
full_positive("required-target restoration")

-- The owned root must be exposed: hidden or alpha-0 roots fail every channel.
local root = P._root
local root_visible = root:visible()
local root_alpha = root:alpha()
for _, kind in ipairs({"maniac", "absorption", "dodge"}) do
    root:set_visible(false)
    assert(P:verify_perk(kind) == false,
        "P:verify_perk(" .. kind .. ") must reject a hidden owned root")
    root:set_visible(root_visible)
    root:set_alpha(0)
    assert(P:verify_perk(kind) == false,
        "P:verify_perk(" .. kind .. ") must reject an alpha-0 owned root")
    root:set_alpha(root_alpha)
    assert(P:verify_perk(kind) == true,
        "restoring the owned root must let P:verify_perk(" .. kind .. ") certify")
end
full_positive("owned root restoration")

-- A targeted pass is not a global certification: the metadata flags must stay
-- exactly as the caller left them.
P._verify_ok_now = false
P._render_verified = false
assert(P:verify_perk("maniac") == true,
    "targeted verification with caller flags false must still certify")
assert(G:verify_perk("maniac") == true,
    "gauge targeted verification with caller flags false must still certify")
assert(P._verify_ok_now == false,
    "P:verify_perk must not promote _verify_ok_now")
assert(P._render_verified == false,
    "P:verify_perk must not promote _render_verified")
'''


RESUME_SCRIPT = r'''
local P = _P
local G = P._gauge
local RT = _RT
local chain = _chain

local function near(a, b)
    return type(a) == "number" and type(b) == "number"
        and math.abs(a - b) <= 0.0001
end

local function geom(p)
    return {x = p:x(), y = p:y(), w = p:w(), h = p:h()}
end

local function same_geom(a, b)
    return a ~= nil and b ~= nil
        and near(a.x, b.x) and near(a.y, b.y)
        and near(a.w, b.w) and near(a.h, b.h)
end

local function pack(...)
    return {n = select("#", ...), ...}
end

-- Positive absorption source through the actual native entry and update.
managers.player.damage_absorption = function() return 5 end
_mgr:set_absorb_active(_PP, 5)
_RT:update(_mgr, 1.1, .1)
assert(RT._h5_groups ~= nil and RT._h5_groups.local_p_absorption ~= nil,
    "positive precondition: absorption must be leased")
assert(G._absorb_armor ~= nil and G._absorb_armor:visible() == true,
    "positive precondition: absorption contour must be visible")
assert(P._root:visible() == true and P:verify() == true,
    "positive precondition: the owned player must certify")

-- Wrap the real verifiers, preserving receiver, arguments and return arity.
local counts = {full = 0, target = 0, target_true = 0, target_false = 0}
local raw_full = P.verify
local raw_target = P.verify_perk
P.verify = function(self, ...)
    counts.full = counts.full + 1
    local result = pack(raw_full(self, ...))
    return unpack(result, 1, result.n)
end
P.verify_perk = function(self, ...)
    counts.target = counts.target + 1
    local result = pack(raw_target(self, ...))
    if result[1] == true then
        counts.target_true = counts.target_true + 1
    elseif result[1] == false then
        counts.target_false = counts.target_false + 1
    end
    return unpack(result, 1, result.n)
end

-- Count real outer native transactions through the installed seam. The native
-- absorption body runs inside a batch, so its leaf setters are nested; the
-- batch boundary is the outer transaction and must forward one targeted check.
local outer = 0
local raw_batch = RT._perk_batch_begin
local raw_before = RT._perk_native_before
assert(type(raw_batch) == "function" and type(raw_before) == "function",
    "positive precondition: the real native write seam must be installed")
local function count_outer(rec)
    if type(rec) == "table" and rec.txn == 1 then
        outer = outer + 1
    end
    return rec
end
RT._perk_batch_begin = function(self, ...)
    return count_outer(raw_batch(self, ...))
end
RT._perk_native_before = function(self, ...)
    return count_outer(raw_before(self, ...))
end

-- Actual native blink coroutine driven by the existing scheduler.
chain.absorb_health:animate(function(o)
    chain.teammate:animate_update_absorb_active(o)
end)
local f0, t0, tf0, o0 = counts.full, counts.target, counts.target_false, outer
_KY_step_animations(.016)
_KY_step_animations(.05)
local full_delta = counts.full - f0
local target_delta = counts.target - t0
local outer_delta = outer - o0
assert(_KY_ANIM_ERROR == nil, "the native blink must not raise Lua errors")
assert(outer_delta > 0,
    "the native blink must perform actual outer native transactions")
assert(full_delta == 0,
    "native-only blink resumes must not call the full P:verify")
assert(target_delta >= outer_delta,
    "each outer native transaction must invoke P:verify_perk at least once")
assert(counts.target_false == tf0,
    "positive native resumes must not fail the targeted verifier")

-- Corrupt the required absorption contour edge between two resumes. The next
-- native-only resume must run a fresh targeted verifier and fall back to the
-- native blink value instead of reusing a cached pass.
local edge = G._absorb_armor
local before = geom(edge)
edge:set_shape(before.x + 3, before.y, before.w, before.h)
assert(not same_geom(geom(edge), before),
    "test corruption must alter the absorption contour geometry")

local f1, t1, tf1 = counts.full, counts.target, counts.target_false
_KY_step_animations(.05)
local full_delta_bad = counts.full - f1
local target_delta_bad = counts.target - t1
local false_delta_bad = counts.target_false - tf1
assert(_KY_ANIM_ERROR == nil,
    "the corrupt native resume must not raise Lua errors")
assert(full_delta_bad == 0,
    "a corrupt native-only resume must not call the full P:verify")
assert(target_delta_bad > 0,
    "a corrupt native-only resume must invoke a fresh P:verify_perk")
assert(false_delta_bad > 0,
    "a corrupt native-only resume must fail the fresh targeted verifier")
local group = RT._h5_groups and RT._h5_groups.local_p_absorption
assert(group == nil or group._release_pending == true,
    "a corrupt native resume must release the absorption lease")
local binding = RT._absorption_binding
assert(not (binding and binding.leased == true and binding.certified == true),
    "a corrupt native resume must not keep a leased+certified absorption binding")
assert(chain.absorb_shield:alpha() > 0.5 and chain.absorb_health:alpha() > 0.5,
    "a corrupt native resume must fall back to the native blink alpha")
assert(chain.radial:child("radial_absorb_shield_active") == chain.absorb_shield
    and chain.radial:child("radial_absorb_health_active") == chain.absorb_health,
    "the native absorption leaves must keep their identity")

-- Exact restoration plus ordinary updates must recover the owned replacement.
edge:set_shape(before.x, before.y, before.w, before.h)
assert(same_geom(geom(edge), before),
    "test restoration must exactly restore the absorption contour")
RT:update(_mgr, 1.2, .1)
RT:update(_mgr, 1.3, .1)
assert(RT._h5_groups ~= nil and RT._h5_groups.local_p_absorption ~= nil,
    "the restored absorption contour must reacquire the local lease")
assert(near(chain.absorb_shield:alpha(), 0)
    and near(chain.absorb_health:alpha(), 0),
    "recovered native absorption leaves must be leased to alpha 0")
local recovered = RT._absorption_binding
assert(recovered ~= nil and recovered.leased == true
    and recovered.certified == true,
    "the recovered absorption binding must be leased and certified")
assert(P._root:visible() == true and P:verify() == true,
    "the recovered owned player must be visible and certified")

-- The full general verifier still runs when explicitly requested.
local full_before = counts.full
assert(P:verify() == true,
    "the explicit full verifier must still certify after recovery")
assert(counts.full == full_before + 1,
    "the explicit full verifier must still be invoked on explicit calls")
'''


class PerkVerificationTests(unittest.TestCase):
    def test_channel_verification_corruption_restoration_and_fail_closed(self):
        lua = fixture(native_custom_source=True)
        _require_api(self, lua)
        lua.execute(CHANNEL_SCRIPT)

    def test_native_blink_resumes_forward_fresh_targeted_verification(self):
        lua = fixture(native_custom_source=True)
        _require_api(self, lua)
        lua.execute(RESUME_SCRIPT)


if __name__ == "__main__":
    unittest.main()
