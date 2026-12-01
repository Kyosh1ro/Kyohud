"""LOCAL player Maniac (radial_info_meter), dodge (radial_custom) and absorption.

RED-first contract for the local decks still missing from the owned player HUD.
The native teammate chain of the LOCAL player slot is built at the owned player
rectangle with:

  entry -> player -> radial_health_panel
      -> radial_info_meter       (Maniac hysteria, alpha .7)
      -> radial_info_meter_bg    (Maniac capacity,  alpha .5)
      -> radial_custom           (dodge ring,       alpha .8)
      -> radial_absorb_shield_active / radial_absorb_health_active (hidden)

The real runtime, player, actors, gauge, native_visibility and runtime chunks
are loaded through ``test_hud_player._lua`` with the live local damage source
from ``test_hud_player_delayed_replacement.SETUP``. The Maniac source is the
genuine ``cocaine_stacking`` PlayerManager path read by actors; the dodge source
is published through the real ``ACT:_on_custom_radial`` callback; absorption is
published through the real ``HUDManager:set_absorb_active`` relay.

The native HUDTeammate class is a portable excerpt of
``lib/managers/hud/hudteammate.lua`` (lines 2508-2615) plus the exact ``over``
helper from ``core/lib/utils/coreevent.lua`` and the native
``set_custom_radial`` body. ``HUDManager:set_teammate_custom_radial`` forwards to
that body and then runs the real registered actors PostHook once through the
shared Hooks double, mirroring the native relay without test-side repair. New native-write tests invoke the
actual ``HUDTeammate:set_info_meter`` animation and the actual
``_animate_update_absorb`` coroutine on the real teammate ``self``; they do not
write native leaves directly and do not register synthetic production hooks.
The proposed production seam ``lua/hud/perk_native_writes.lua`` must exist and
is loaded literally when present; a missing seam fails an explicit assertion.
"""
import unittest
from pathlib import Path

from test_hud_player import _lua
from test_hud_player_delayed_replacement import SETUP

ROOT = Path(__file__).resolve().parents[1]
PERK_NATIVE_WRITES_PATH = ROOT / "lua" / "hud" / "perk_native_writes.lua"


def _read(path):
    return path.read_text(encoding="utf-8-sig") if path.is_file() else None


def _load_perk_native_writes(lua, case, required):
    source = _read(PERK_NATIVE_WRITES_PATH)
    if source is None:
        if required:
            case.fail(
                "RED: lua/hud/perk_native_writes.lua must provide the native "
                "write seam for HUDTeammate:set_info_meter and _animate_update_absorb")
        return False
    lua.execute(source)
    return True


NATIVE_CLASS_FIXTURE = r'''
-- Portable native excerpts. HUDTeammate:set_info_meter, _animate_update_absorb,
-- animate_update_absorb_active and set_absorb_active are copied verbatim from
-- Payday-2-LuaJIT-Complete lib/managers/hud/hudteammate.lua:2508-2615. over is
-- copied verbatim from core/lib/utils/coreevent.lua:228-244. HUDManager relays
-- are copied from lib/managers/hudmanagerpd2.lua:432-438. No test logic is
-- inserted into these bodies; they receive the real teammate self.
if not math.lerp then
    function math.lerp(a, b, t) return a + (b - a) * t end
end
if not math.clamp then
    function math.clamp(v, lo, hi) return math.max(lo, math.min(hi, v)) end
end
if not math.step then
    function math.step(v, target, amount)
        if target < v then return math.max(v - amount, target) end
        return math.min(v + amount, target)
    end
end

function over(seconds, f, fixed_dt)
    local t = 0

    while true do
        local dt = coroutine.yield()

        t = t + (fixed_dt and 0.03333333333333333 or dt)

        if seconds <= t then
            break
        end

        f(t / seconds, t)
    end

    f(1, seconds)
end

-- Compact native-shaped animation scheduler: panel:animate starts the coroutine
-- immediately with no dt; _KY_step_animations(dt) is the explicit later frame
-- resume. stop() only prevents further resumes, like the engine panel.
local Panel = getmetatable(_G.panel_double)
if type(Panel) ~= "table" then
    error("panel_double must expose its Panel metatable")
end
_G._KY_ANIMS = {}
_G._KY_ANIM_ERROR = nil

local function resume_animation(rec, ...)
    if rec.stopped or rec.done then return end
    local ok, err = coroutine.resume(rec.co, ...)
    if not ok then
        rec.done = true
        _G._KY_ANIM_ERROR = tostring(err)
        return
    end
    if coroutine.status(rec.co) == "dead" then rec.done = true end
end

function Panel:animate(fn, ...)
    if type(fn) ~= "function" then return end
    local rec = {panel = self, co = coroutine.create(fn), args = {...},
        stopped = false, done = false}
    _G._KY_ANIMS[#_G._KY_ANIMS + 1] = rec
    resume_animation(rec, self, unpack(rec.args))
end

function Panel:stop()
    for _, rec in ipairs(_G._KY_ANIMS) do
        if rec.panel == self then rec.stopped = true end
    end
end

function Panel:set_rotation(r) self._rotation = r end
function Panel:rotation() return self._rotation or 0 end

function _KY_step_animations(dt)
    for _, rec in ipairs(_G._KY_ANIMS) do
        if not rec.stopped and not rec.done then
            resume_animation(rec, dt)
        end
    end
end

-- The shared Hooks double only records callbacks. This wrapper runs the real
-- registered PostHook once, after the native body, with the same receiver and
-- positional arguments. The fixture never calls production callbacks by hand.
_G._KY_DISPATCH_COUNTS = _G._KY_DISPATCH_COUNTS or {}
local function _KY_install_post_dispatch(class, method)
    local native = class[method]
    if type(native) ~= "function" then return end
    class[method] = function(self, ...)
        local args = {n = select("#", ...), ...}
        local r1, r2, r3, r4 = native(self, unpack(args, 1, args.n))
        local ran = 0
        for _, entry in ipairs(Hooks._all or {}) do
            if entry.kind == "post" and entry.class == class
                and entry.method == method then
                entry.fn(self, unpack(args, 1, args.n))
                ran = ran + 1
            end
        end
        _G._KY_DISPATCH_COUNTS[method] = ran
        return r1, r2, r3, r4
    end
end

HUDTeammate = {}
HUDTeammate.__index = HUDTeammate

function HUDManager:set_info_meter(i, data)
    self._teammate_panels[i or HUDManager.PLAYER_PANEL]:set_info_meter(data)
end

function HUDManager:set_absorb_active(i, absorb_amount)
    self._teammate_panels[i or HUDManager.PLAYER_PANEL]:set_absorb_active(absorb_amount)
end

-- Native custom radial relay (hudmanagerpd2.lua): delegate to the teammate body
-- and then let the real registered actors PostHook observe the publication.
function HUDManager:set_teammate_custom_radial(i, data)
    self._teammate_panels[i]:set_custom_radial(data)
end

_KY_install_post_dispatch(HUDManager, "set_teammate_custom_radial")

-- The real actors chunk also registers KyohHUD_Actors_InfoMeter on
-- HUDManager:set_info_meter in the HUD-manager context; dispatch that
-- registered PostHook after the native body the same native-shaped way.
_KY_install_post_dispatch(HUDManager, "set_info_meter")

function HUDTeammate:_animate_update_absorb(o, radial_absorb_shield_name, radial_absorb_health_name, var_name, blink)
    repeat
        coroutine.yield()
    until alive(self._panel) and self[var_name] and self._armor_data and self._health_data

    local teammate_panel = self._panel:child("player")
    local radial_health_panel = self._radial_health_panel
    local radial_shield = radial_health_panel:child("radial_shield")
    local radial_health = radial_health_panel:child("radial_health")
    local radial_absorb_shield = radial_health_panel:child(radial_absorb_shield_name)
    local radial_absorb_health = radial_health_panel:child(radial_absorb_health_name)
    local radial_shield_rot = radial_shield:color().r
    local radial_health_rot = radial_health:color().r

    radial_absorb_shield:set_rotation((1 - radial_shield_rot) * 360)
    radial_absorb_health:set_rotation((1 - radial_health_rot) * 360)

    local current_absorb = 0
    local current_shield, current_health
    local step_speed = 1
    local lerp_speed = 1
    local dt, update_absorb
    local t = 0

    while alive(teammate_panel) do
        dt = coroutine.yield()

        if self[var_name] and self._armor_data and self._health_data then
            update_absorb = false
            current_shield = self._armor_data.current
            current_health = self._health_data.current

            if radial_shield:color().r ~= radial_shield_rot or radial_health:color().r ~= radial_health_rot then
                radial_shield_rot = radial_shield:color().r
                radial_health_rot = radial_health:color().r

                radial_absorb_shield:set_rotation((1 - radial_shield_rot) * 360)
                radial_absorb_health:set_rotation((1 - radial_health_rot) * 360)

                update_absorb = true
            end

            if current_absorb ~= self[var_name] then
                current_absorb = math.lerp(current_absorb, self[var_name], lerp_speed * dt)
                current_absorb = math.step(current_absorb, self[var_name], step_speed * dt)
                update_absorb = true
            end

            if blink then
                t = (t + dt * 0.5) % 1

                radial_absorb_shield:set_alpha(math.abs(math.sin(t * 180)) * 0.25 + 0.75)
                radial_absorb_health:set_alpha(math.abs(math.sin(t * 180)) * 0.25 + 0.75)
            end

            if update_absorb and current_absorb > 0 then
                local shield_ratio = current_shield == 0 and 0 or math.min(current_absorb / current_shield, 1)
                local health_ratio = current_health == 0 and 0 or math.min((current_absorb - shield_ratio * current_shield) / current_health, 1)
                local shield = math.clamp(shield_ratio * radial_shield_rot, 0, 1)
                local health = math.clamp(health_ratio * radial_health_rot, 0, 1)

                radial_absorb_shield:set_color(Color(1, shield, 1, 1))
                radial_absorb_health:set_color(Color(1, health, 1, 1))
                radial_absorb_shield:set_visible(shield > 0)
                radial_absorb_health:set_visible(health > 0)
            end
        end
    end
end

function HUDTeammate:animate_update_absorb_active(o)
    self:_animate_update_absorb(o, "radial_absorb_shield_active", "radial_absorb_health_active", "_absorb_active_amount", true)
end

function HUDTeammate:set_absorb_active(absorb_amount)
    self._absorb_active_amount = absorb_amount

    if self._main_player then
        managers.network:session():send_to_peers("sync_damage_absorption_hud", self._absorb_active_amount)
    end
end

function HUDTeammate:set_custom_radial(data)
    local radial_health_panel = self._radial_health_panel
    local radial_custom = radial_health_panel:child("radial_custom")
    local red = data.current / data.total
    radial_custom:set_color(Color(1, red, 1, 1))
    radial_custom:set_visible(red > 0)
end

function HUDTeammate:set_info_meter(data)
    local teammate_panel = self._panel:child("player")
    local radial_health_panel = self._radial_health_panel
    local radial_info_meter = radial_health_panel:child("radial_info_meter")
    local radial_info_meter_bg = radial_health_panel:child("radial_info_meter_bg")
    local red = math.clamp(data.total / data.max, 0, 1)

    radial_info_meter_bg:set_color(Color(1, red, 1, 1))
    radial_info_meter_bg:set_visible(red > 0)
    radial_info_meter_bg:set_rotation(red * 360)

    local red = math.clamp(data.current / data.max, 0, 1)

    radial_info_meter:stop()
    radial_info_meter:animate(function(o)
        local s = radial_info_meter:color().r
        local e = red

        over(0.2, function(p)
            local c = math.lerp(s, e, p)

            radial_info_meter:set_color(Color(1, c, 1, 1))
            radial_info_meter:set_visible(c > 0)
        end)
    end)
end
'''


PRELIM = r'''
local RT = kyohud.hud.runtime
local P = kyohud.hud.player
local ACT = kyohud.hud.actors
local mgr = managers.hud
local PP = HUDManager.PLAYER_PANEL
local cd = _KY_test_damage
local HUDTeammate = _G.HUDTeammate

local function near(a, b, eps)
    if type(a) ~= "number" or type(b) ~= "number" then return a == b end
    return math.abs(a - b) <= (eps or 0.01)
end

-- Genuine Maniac/cocaine source seed. actors._seed_health_effects reads these
-- getters on every refresh, so mutating the globals drives the owned meter.
_KY_INFO_CURRENT = 0.6
_KY_INFO_TOTAL = 0.8
managers.player.has_category_upgrade = function(self, category, name)
    return category == "player" and name == "cocaine_stacking"
end
local maniac_peer = {id = function() return 1 end}
local maniac_session = {local_peer = function() return maniac_peer end}
managers.network = {session = function() return maniac_session end}
local pm = managers.player
pm._global = pm._global or {}
pm._global.synced_cocaine_stacks = {}
function pm:get_peer_cocaine_damage_absorption_ratio(id)
    assert(self == pm and id == 1)
    return _KY_INFO_CURRENT
end
function pm:get_peer_cocaine_damage_absorption_max_ratio(id)
    assert(self == pm and id == 1)
    return _KY_INFO_TOTAL
end
function pm:get_local_cocaine_damage_absorption_ratio()
    return self:get_peer_cocaine_damage_absorption_ratio(managers.network:session():local_peer():id())
end
function pm:get_local_cocaine_damage_absorption_max_ratio()
    return self:get_peer_cocaine_damage_absorption_max_ratio(managers.network:session():local_peer():id())
end

local function build_local_chain()
    local px, py, pw, ph = P._root:x(), P._root:y(), P._root:w(), P._root:h()
    local entry = panel_double:panel({name = "local_maniac_dodge_entry"})
    entry:set_shape(px, py, pw, ph)
    entry:set_visible(true)
    entry:set_alpha(1)
    local player = entry:panel({name = "player"})
    player:set_shape(0, 0, pw, ph)
    player:set_visible(true)
    player:set_alpha(1)
    local radial = player:panel({name = "radial_health_panel"})
    radial:set_shape(0, 0, pw, ph)
    radial:set_visible(true)
    radial:set_alpha(1)

    local radial_shield = radial:bitmap({name = "radial_shield"})
    radial_shield:set_shape(0, 0, pw, ph)
    radial_shield:set_visible(true)
    radial_shield:set_color(Color(1, 0.7, 0, 0))

    local radial_health = radial:bitmap({name = "radial_health"})
    radial_health:set_shape(0, 0, pw, ph)
    radial_health:set_visible(true)
    radial_health:set_color(Color(1, 0.6, 0, 0))

    local rim = radial:bitmap({name = "radial_info_meter"})
    rim:set_shape(0, 0, pw, ph)
    rim:set_visible(true)
    rim:set_color(Color(1, 0.6, 1, 1))
    rim:set_alpha(0.7)

    local rimbg = radial:bitmap({name = "radial_info_meter_bg"})
    rimbg:set_shape(0, 0, pw, ph)
    rimbg:set_visible(true)
    rimbg:set_color(Color(1, 0.8, 1, 1))
    rimbg:set_alpha(0.5)

    local custom = radial:bitmap({name = "radial_custom"})
    custom:set_shape(0, 0, pw, ph)
    custom:set_visible(true)
    custom:set_color(Color(1, 0.7, 1, 1))
    custom:set_alpha(0.8)

    local absorb_shield = radial:bitmap({name = "radial_absorb_shield_active"})
    absorb_shield:set_shape(0, 0, pw, ph)
    absorb_shield:set_color(Color(1, 0, 0, 0))
    absorb_shield:set_visible(false)

    local absorb_health = radial:bitmap({name = "radial_absorb_health_active"})
    absorb_health:set_shape(0, 0, pw, ph)
    absorb_health:set_color(Color(1, 0, 0, 0))
    absorb_health:set_visible(false)

    local entry_state = mgr._teammate_panels[PP] or {}
    entry_state._peer_id = nil
    entry_state._ai = false
    entry_state._panel = entry
    entry_state._special_equipment = entry_state._special_equipment or {}
    entry_state._radial_health_panel = radial
    entry_state._health_data = {current = cd._health, total = cd._health_max}
    entry_state._armor_data = {current = cd._armor, total = cd._armor_max}
    entry_state._main_player = false
    entry_state._absorb_active_amount = 0
    setmetatable(entry_state, HUDTeammate)
    mgr._teammate_panels[PP] = entry_state

    return {
        entry = entry, player = player, radial = radial,
        rim = rim, rimbg = rimbg, custom = custom,
        radial_shield = radial_shield, radial_health = radial_health,
        absorb_shield = absorb_shield, absorb_health = absorb_health,
        teammate = entry_state, pw = pw, ph = ph,
    }
end

local function leaf_leased(leaf)
    local groups = RT._h5_groups
    if type(groups) ~= "table" then return false end
    for _, state in pairs(groups) do
        if type(state) == "table" and state.property == "alpha"
            and type(state.targets) == "table" then
            for i = 1, #state.targets do
                if state.targets[i] == leaf then return true end
            end
        end
    end
    return false
end

local function mount_positive()
    kyohud.settings.enable_hud_foundation = true
    kyohud.settings.enable_player = true
    kyohud.settings.player_value_mode = 1
    cd._health = 60
    cd._health_max = 100
    cd._armor = 25
    cd._armor_max = 50
    RT:refresh_settings(mgr)
    local chain = build_local_chain()
    -- Publish the dodge ring through the real actors callback.
    ACT:_on_custom_radial(PP, {current = 0.7, total = 1})
    return chain
end
'''

POSITIVE = r'''
local chain = mount_positive()

-- Pre-acquisition observations: the native leaves must still carry their exact
-- fixture alphas (set_alpha after set_color) before the owned H5 lease runs.
_pre_rim_alpha = chain.rim:alpha()
_pre_rimbg_alpha = chain.rimbg:alpha()
_pre_custom_alpha = chain.custom:alpha()
_pre_rim_ink_alpha = chain.rim:color().a
_pre_rimbg_ink_alpha = chain.rimbg:color().a
_pre_custom_ink_alpha = chain.custom:color().a

RT:update(mgr, 1.0, 0.1)

local gauge = P._gauge
_maniac_bg_exists = gauge ~= nil and gauge._info_meter_bg ~= nil
_maniac_fill_exists = gauge ~= nil and gauge._info_meter_fill ~= nil
_maniac_bg_visible = _maniac_bg_exists and gauge._info_meter_bg:visible() == true
_maniac_fill_visible = _maniac_fill_exists and gauge._info_meter_fill:visible() == true
_maniac_fill_w = _maniac_fill_exists and gauge._info_meter_fill:w() or -1

_dodge_bg_exists = gauge ~= nil and gauge._dodge_bg ~= nil
_dodge_fill_exists = gauge ~= nil and gauge._dodge_indicator ~= nil
_dodge_bg_visible = _dodge_bg_exists and gauge._dodge_bg:visible() == true
_dodge_fill_visible = _dodge_fill_exists and gauge._dodge_indicator:visible() == true
_dodge_ink = _dodge_fill_exists and gauge._dodge_indicator:color() or nil

_player_visible = P._root ~= nil and P._root:visible() == true
_player_verify = P:verify() == true

_maniac_group = RT._h5_groups and RT._h5_groups["local_p_maniac"] ~= nil
_dodge_group = RT._h5_groups and RT._h5_groups["local_p_dodge"] ~= nil
_maniac_binding = RT._maniac_binding ~= nil
    and RT._maniac_binding.certified == true
    and RT._maniac_binding.leased == true
_dodge_binding = RT._dodge_binding ~= nil
    and RT._dodge_binding.certified == true
    and RT._dodge_binding.leased == true

_rim_alpha = chain.rim:alpha()
_rimbg_alpha = chain.rimbg:alpha()
_custom_alpha = chain.custom:alpha()
_rim_visible = chain.rim:visible()
_rimbg_visible = chain.rimbg:visible()
_custom_visible = chain.custom:visible()
_leaf_identity = chain.rim == chain.radial:child("radial_info_meter")
    and chain.rimbg == chain.radial:child("radial_info_meter_bg")
    and chain.custom == chain.radial:child("radial_custom")

-- A second ordinary frame must keep both leases and the owned block.
RT:update(mgr, 1.1, 0.1)
_second_player_visible = P._root:visible() == true
_second_rim_alpha = chain.rim:alpha()
_second_rimbg_alpha = chain.rimbg:alpha()
_second_custom_alpha = chain.custom:alpha()
_second_maniac_group = RT._h5_groups and RT._h5_groups["local_p_maniac"] ~= nil
_second_dodge_group = RT._h5_groups and RT._h5_groups["local_p_dodge"] ~= nil
'''

RELEASE = r'''
local chain = mount_positive()

-- Pre-acquisition observations: the fixture must publish .7/.5/.8 (set_alpha
-- after set_color) before the first lease rewrites the native leaves.
_pre_rim_alpha = chain.rim:alpha()
_pre_rimbg_alpha = chain.rimbg:alpha()
_pre_custom_alpha = chain.custom:alpha()
_pre_rim_ink_alpha = chain.rim:color().a
_pre_rimbg_ink_alpha = chain.rimbg:color().a
_pre_custom_ink_alpha = chain.custom:color().a

RT:update(mgr, 1.0, 0.1)
_positive_rim_alpha = chain.rim:alpha()
_positive_rimbg_alpha = chain.rimbg:alpha()
_positive_custom_alpha = chain.custom:alpha()

-- End both deck sources the way the native HUD does: total/current zero hide
-- radial_info_meter(_bg), and a zero custom ratio hides radial_custom.
_KY_INFO_CURRENT = 0
_KY_INFO_TOTAL = 0
chain.rim:set_visible(false)
chain.rimbg:set_visible(false)
chain.custom:set_visible(false)
ACT:_on_custom_radial(PP, {current = 0, total = 1})
RT:update(mgr, 1.1, 0.1)

local gauge = P._gauge
_release_maniac_hidden = gauge ~= nil and gauge._info_meter_bg ~= nil
    and gauge._info_meter_bg:visible() == false
    and gauge._info_meter_fill:visible() == false
_release_dodge_hidden = gauge ~= nil and gauge._dodge_bg ~= nil
    and gauge._dodge_bg:visible() == false
    and gauge._dodge_indicator:visible() == false
_release_rim_alpha = chain.rim:alpha()
_release_rimbg_alpha = chain.rimbg:alpha()
_release_custom_alpha = chain.custom:alpha()
_release_maniac_group_gone = (RT._h5_groups == nil)
    or (RT._h5_groups["local_p_maniac"] == nil)
_release_dodge_group_gone = (RT._h5_groups == nil)
    or (RT._h5_groups["local_p_dodge"] == nil)
_release_player_visible = P._root:visible() == true
_release_leaf_identity = chain.rim == chain.radial:child("radial_info_meter")
    and chain.rimbg == chain.radial:child("radial_info_meter_bg")
    and chain.custom == chain.radial:child("radial_custom")

-- Recovery on the same primitives: the native leaves become visible again,
-- exactly as the native HUD republishes a positive Maniac/dodge state.
_KY_INFO_CURRENT = 0.6
_KY_INFO_TOTAL = 0.8
chain.rim:set_visible(true)
chain.rimbg:set_visible(true)
chain.custom:set_visible(true)
ACT:_on_custom_radial(PP, {current = 0.7, total = 1})
RT:update(mgr, 1.2, 0.1)

_recover_rim_alpha = chain.rim:alpha()
_recover_rimbg_alpha = chain.rimbg:alpha()
_recover_custom_alpha = chain.custom:alpha()
_recover_maniac_group = RT._h5_groups and RT._h5_groups["local_p_maniac"] ~= nil
_recover_dodge_group = RT._h5_groups and RT._h5_groups["local_p_dodge"] ~= nil
_recover_player_visible = P._root:visible() == true
_recover_maniac_visible = P._gauge._info_meter_fill:visible() == true
_recover_dodge_visible = P._gauge._dodge_indicator:visible() == true
'''

INFO_METER_NATIVE_DISPATCH = r'''
local chain = mount_positive()

RT:update(mgr, 1.0, 0.1)
_info_initial_player_visible = P._root ~= nil and P._root:visible() == true
_info_initial_player_verified = P:verify() == true
_info_initial_rim_alpha = chain.rim:alpha()
_info_initial_rimbg_alpha = chain.rimbg:alpha()
_info_initial_rim_leased = leaf_leased(chain.rim)
_info_initial_rimbg_leased = leaf_leased(chain.rimbg)

-- PlayerManager publishes through the native HUDManager relay, which calls the
-- actual HUDTeammate:set_info_meter on this exact teammate self. The background
-- write is synchronous; the foreground write happens in the native over(0.2)
-- animation closure and is resumed here with explicit later dt frames.
mgr:set_info_meter(PP, {current = 0.6, total = 0.8, max = 1})
_KY_step_animations(0.1)
_KY_step_animations(0.1)
RT:update(mgr, 1.1, 0.1)

_info_native_player_visible = P._root ~= nil and P._root:visible() == true
_info_native_player_verified = P:verify() == true
_info_rim_alpha = chain.rim:alpha()
_info_rimbg_alpha = chain.rimbg:alpha()
_info_rim_leased = leaf_leased(chain.rim)
_info_rimbg_leased = leaf_leased(chain.rimbg)
_info_maniac_leased = RT._maniac_binding ~= nil
    and RT._maniac_binding.leased == true
    and RT._maniac_binding.certified == true
_info_anim_error = _KY_ANIM_ERROR

-- A second native dispatch must stay bracketed the same way.
mgr:set_info_meter(PP, {current = 0.6, total = 0.8, max = 1})
_KY_step_animations(0.1)
_KY_step_animations(0.1)
RT:update(mgr, 1.2, 0.1)

_info_second_player_visible = P._root ~= nil and P._root:visible() == true
_info_second_rim_alpha = chain.rim:alpha()
_info_second_rimbg_alpha = chain.rimbg:alpha()
_info_second_rim_leased = leaf_leased(chain.rim)
_info_second_rimbg_leased = leaf_leased(chain.rimbg)
'''

ABSORB_NATIVE_ANIMATION = r'''
local chain = mount_positive()
managers.player.damage_absorption = function() return 5 end

RT:update(mgr, 1.0, 0.1)
_absorb_initial_player_visible = P._root ~= nil and P._root:visible() == true
_absorb_initial_player_verified = P:verify() == true
local gauge = P._gauge
_absorb_owned_visible = gauge ~= nil and gauge._absorb_armor ~= nil
    and gauge._absorb_armor:visible() == true

-- Native creation starts this animation on radial_absorb_health_active. Start
-- the same coroutine with the real method and the real teammate self; the first
-- resume is immediate (warmup), the later resumes are explicit dt frames.
chain.absorb_health:animate(function(o)
    chain.teammate:animate_update_absorb_active(o)
end)

mgr:set_absorb_active(PP, 5)
_KY_step_animations(0.016)
_KY_step_animations(0.05)
RT:update(mgr, 1.1, 0.1)

_absorb_exact_shield = chain.radial:child("radial_absorb_shield_active") == chain.absorb_shield
_absorb_exact_health = chain.radial:child("radial_absorb_health_active") == chain.absorb_health
_absorb_player_visible = P._root ~= nil and P._root:visible() == true
_absorb_player_verified = P:verify() == true
_absorb_shield_alpha = chain.absorb_shield:alpha()
_absorb_health_alpha = chain.absorb_health:alpha()
_absorb_shield_leased = leaf_leased(chain.absorb_shield)
_absorb_health_leased = leaf_leased(chain.absorb_health)
_absorb_anim_error = _KY_ANIM_ERROR

-- Later blink resumes must keep the same exact replacement.
_KY_step_animations(0.05)
_KY_step_animations(0.05)
RT:update(mgr, 1.2, 0.1)

_absorb_blink_player_visible = P._root ~= nil and P._root:visible() == true
_absorb_blink_shield_alpha = chain.absorb_shield:alpha()
_absorb_blink_health_alpha = chain.absorb_health:alpha()
_absorb_blink_shield_leased = leaf_leased(chain.absorb_shield)
_absorb_blink_health_leased = leaf_leased(chain.absorb_health)
_absorb_blink_anim_error = _KY_ANIM_ERROR
'''

EXTERNAL_INFO_METER_WRITE = r'''
local chain = mount_positive()

RT:update(mgr, 1.0, 0.1)
_external_initial_player_visible = P._root ~= nil and P._root:visible() == true
_external_initial_rimbg_alpha = chain.rimbg:alpha()

-- This is an unbracketed native-leaf write, not a HUDTeammate call. It must
-- stay fail-closed: the strict lease is released, the foreign alpha is left
-- untouched, and the priority guard hides the owned block.
chain.rimbg:set_color(Color(1, 0.8, 1, 1))
chain.rimbg:set_visible(true)
RT:update(mgr, 1.1, 0.1)

_external_player_visible = P._root ~= nil and P._root:visible() == true
_external_rimbg_alpha = chain.rimbg:alpha()
_external_rimbg_visible = chain.rimbg:visible()
_external_rim_alpha = chain.rim:alpha()
_external_rimbg_leased = leaf_leased(chain.rimbg)
_external_maniac_group_gone = (RT._h5_groups == nil)
    or (RT._h5_groups["local_p_maniac"] == nil)
'''


class LocalManiacDodgePortTests(unittest.TestCase):
    def test_local_maniac_and_dodge_render_lease_and_stop_the_guard(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(NATIVE_CLASS_FIXTURE)
        lua.execute(PRELIM + POSITIVE)
        g = lua.globals()

        self.assertAlmostEqual(float(g._pre_rim_alpha), 0.7, places=5,
                               msg="fixture must set radial_info_meter alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rimbg_alpha), 0.5, places=5,
                               msg="fixture must set radial_info_meter_bg alpha after set_color")
        self.assertAlmostEqual(float(g._pre_custom_alpha), 0.8, places=5,
                               msg="fixture must set radial_custom alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rim_ink_alpha), 0.7, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter")
        self.assertAlmostEqual(float(g._pre_rimbg_ink_alpha), 0.5, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter_bg")
        self.assertAlmostEqual(float(g._pre_custom_ink_alpha), 0.8, places=5,
                               msg="set_alpha must survive set_color for radial_custom")

        self.assertIs(bool(g._maniac_bg_exists), True,
                      "owned gauge info-meter background must exist")
        self.assertIs(bool(g._maniac_fill_exists), True,
                      "owned gauge info-meter fill must exist")
        self.assertIs(bool(g._maniac_bg_visible), True,
                      "owned Maniac background must render the hysteria ratio")
        self.assertIs(bool(g._maniac_fill_visible), True,
                      "owned Maniac fill must render the hysteria ratio")
        self.assertGreater(float(g._maniac_fill_w), 0.0,
                           "owned Maniac fill must have a positive width")

        self.assertIs(bool(g._dodge_bg_exists), True,
                      "owned blue dodge background must exist")
        self.assertIs(bool(g._dodge_fill_exists), True,
                      "owned blue dodge indicator must exist")
        self.assertIs(bool(g._dodge_bg_visible), True,
                      "owned dodge background must be visible for ratio .7")
        self.assertIs(bool(g._dodge_fill_visible), True,
                      "owned dodge indicator must be visible for ratio .7")
        ink = g._dodge_ink
        self.assertIsNotNone(ink, "owned dodge indicator must expose its ink")
        if ink is not None:
            self.assertGreaterEqual(float(ink.b), float(ink.r),
                                    "dodge indicator must be blue (b >= r)")

        self.assertIs(bool(g._player_visible), True,
                      "the guard must not yield the LOCAL player block for a leased Maniac meter")
        self.assertIs(bool(g._player_verify), True,
                      "owned player render including Maniac/dodge must certify")

        self.assertIs(bool(g._maniac_group), True,
                      "the local Maniac H5 group must lease radial_info_meter")
        self.assertIs(bool(g._dodge_group), True,
                      "the local dodge H5 group must lease radial_custom")
        self.assertIs(bool(g._maniac_binding), True,
                      "the Maniac binding must be leased and certified")
        self.assertIs(bool(g._dodge_binding), True,
                      "the dodge binding must be leased and certified")

        self.assertAlmostEqual(float(g._rim_alpha), 0.0, places=4,
                               msg="native radial_info_meter must be leased to alpha 0")
        self.assertAlmostEqual(float(g._rimbg_alpha), 0.0, places=4,
                               msg="native radial_info_meter_bg must be leased to alpha 0")
        self.assertAlmostEqual(float(g._custom_alpha), 0.0, places=4,
                               msg="native radial_custom must be leased to alpha 0")
        self.assertIs(bool(g._rim_visible), True,
                      "leasing must not rewrite native radial_info_meter visibility")
        self.assertIs(bool(g._rimbg_visible), True,
                      "leasing must not rewrite native radial_info_meter_bg visibility")
        self.assertIs(bool(g._custom_visible), True,
                      "leasing must not rewrite native radial_custom visibility")
        self.assertIs(bool(g._leaf_identity), True,
                      "the lease must keep the exact same native leaves")

        self.assertIs(bool(g._second_player_visible), True,
                      "stable frames must keep the LOCAL player block visible")
        self.assertAlmostEqual(float(g._second_rim_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._second_rimbg_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._second_custom_alpha), 0.0, places=4)
        self.assertIs(bool(g._second_maniac_group), True,
                      "stable frames must keep the Maniac lease")
        self.assertIs(bool(g._second_dodge_group), True,
                      "stable frames must keep the dodge lease")

    def test_release_restores_exact_alphas_and_recovery_reacquires(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(NATIVE_CLASS_FIXTURE)
        lua.execute(PRELIM + RELEASE)
        g = lua.globals()

        self.assertAlmostEqual(float(g._pre_rim_alpha), 0.7, places=5,
                               msg="fixture must set radial_info_meter alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rimbg_alpha), 0.5, places=5,
                               msg="fixture must set radial_info_meter_bg alpha after set_color")
        self.assertAlmostEqual(float(g._pre_custom_alpha), 0.8, places=5,
                               msg="fixture must set radial_custom alpha after set_color")
        self.assertAlmostEqual(float(g._pre_rim_ink_alpha), 0.7, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter")
        self.assertAlmostEqual(float(g._pre_rimbg_ink_alpha), 0.5, places=5,
                               msg="set_alpha must survive set_color for radial_info_meter_bg")
        self.assertAlmostEqual(float(g._pre_custom_ink_alpha), 0.8, places=5,
                               msg="set_alpha must survive set_color for radial_custom")

        self.assertAlmostEqual(float(g._positive_rim_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._positive_rimbg_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._positive_custom_alpha), 0.0, places=4)

        self.assertIs(bool(g._release_maniac_hidden), True,
                      "stopping the Maniac source must hide the owned info meter")
        self.assertIs(bool(g._release_dodge_hidden), True,
                      "a zero dodge ratio must hide the owned blue indicator")
        self.assertAlmostEqual(float(g._release_rim_alpha), 0.7, places=5,
                               msg="release must restore the exact radial_info_meter alpha")
        self.assertAlmostEqual(float(g._release_rimbg_alpha), 0.5, places=5,
                               msg="release must restore the exact radial_info_meter_bg alpha")
        self.assertAlmostEqual(float(g._release_custom_alpha), 0.8, places=5,
                               msg="release must restore the exact radial_custom alpha")
        self.assertIs(bool(g._release_maniac_group_gone), True,
                      "stopping Maniac must release the local Maniac H5 group")
        self.assertIs(bool(g._release_dodge_group_gone), True,
                      "stopping dodge must release the local dodge H5 group")
        self.assertIs(bool(g._release_player_visible), True,
                      "releasing the owned decks must keep the player visible")
        self.assertIs(bool(g._release_leaf_identity), True,
                      "release must keep the exact same native leaves")

        self.assertAlmostEqual(float(g._recover_rim_alpha), 0.0, places=4,
                               msg="recovery must reacquire radial_info_meter")
        self.assertAlmostEqual(float(g._recover_rimbg_alpha), 0.0, places=4,
                               msg="recovery must reacquire radial_info_meter_bg")
        self.assertAlmostEqual(float(g._recover_custom_alpha), 0.0, places=4,
                               msg="recovery must reacquire radial_custom")
        self.assertIs(bool(g._recover_maniac_group), True,
                      "recovery must reacquire the Maniac H5 group")
        self.assertIs(bool(g._recover_dodge_group), True,
                      "recovery must reacquire the dodge H5 group")
        self.assertIs(bool(g._recover_player_visible), True,
                      "recovery must keep the player visible")
        self.assertIs(bool(g._recover_maniac_visible), True,
                      "recovery must show the owned Maniac meter again")
        self.assertIs(bool(g._recover_dodge_visible), True,
                      "recovery must show the owned dodge indicator again")

    def test_native_info_meter_dispatch_keeps_maniac_lease(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(NATIVE_CLASS_FIXTURE)
        _load_perk_native_writes(lua, self, required=True)
        lua.execute(PRELIM + INFO_METER_NATIVE_DISPATCH)
        g = lua.globals()

        self.assertIs(bool(g._info_initial_player_visible), True,
                      "positive precondition: owned player visible before native dispatch")
        self.assertIs(bool(g._info_initial_player_verified), True,
                      "positive precondition: owned player certifies before native dispatch")
        self.assertAlmostEqual(float(g._info_initial_rim_alpha), 0.0, places=4,
                               msg="positive precondition: radial_info_meter is leased")
        self.assertAlmostEqual(float(g._info_initial_rimbg_alpha), 0.0, places=4,
                               msg="positive precondition: radial_info_meter_bg is leased")
        self.assertIs(bool(g._info_initial_rim_leased), True)
        self.assertIs(bool(g._info_initial_rimbg_leased), True)

        self.assertIs(bool(g._info_native_player_visible), True,
                      "native HUDTeammate:set_info_meter background and over(0.2) "
                      "foreground writes must not hide the owned player")
        self.assertIs(bool(g._info_native_player_verified), True,
                      "owned player must certify after the native set_info_meter animation")
        self.assertAlmostEqual(float(g._info_rim_alpha), 0.0, places=4,
                               msg="native dispatcher writes must leave radial_info_meter leased")
        self.assertAlmostEqual(float(g._info_rimbg_alpha), 0.0, places=4,
                               msg="native dispatcher writes must leave radial_info_meter_bg leased")
        self.assertIs(bool(g._info_rim_leased), True,
                      "radial_info_meter must stay in an exact local lease")
        self.assertIs(bool(g._info_rimbg_leased), True,
                      "radial_info_meter_bg must stay in an exact local lease")
        self.assertIs(bool(g._info_maniac_leased), True,
                      "the Maniac binding must stay leased and certified")
        self.assertIsNone(g._info_anim_error,
                          "native animation and seam must not raise Lua errors")

        self.assertIs(bool(g._info_second_player_visible), True,
                      "a second native dispatch must not hide the owned player")
        self.assertAlmostEqual(float(g._info_second_rim_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._info_second_rimbg_alpha), 0.0, places=4)
        self.assertIs(bool(g._info_second_rim_leased), True)
        self.assertIs(bool(g._info_second_rimbg_leased), True)

    def test_native_absorb_animation_keeps_local_replacement(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(NATIVE_CLASS_FIXTURE)
        _load_perk_native_writes(lua, self, required=True)
        lua.execute(PRELIM + ABSORB_NATIVE_ANIMATION)
        g = lua.globals()

        self.assertIs(bool(g._absorb_initial_player_visible), True,
                      "positive precondition: owned player visible before absorption")
        self.assertIs(bool(g._absorb_initial_player_verified), True,
                      "positive precondition: owned player certifies before absorption")
        self.assertIs(bool(g._absorb_owned_visible), True,
                      "positive precondition: owned gauge renders the absorption amount")

        self.assertIs(bool(g._absorb_exact_shield), True,
                      "the native absorb shield must stay the exact radial child")
        self.assertIs(bool(g._absorb_exact_health), True,
                      "the native absorb health leaf must stay the exact radial child")
        self.assertIs(bool(g._absorb_player_visible), True,
                      "native _animate_update_absorb resumes must not hide the owned player")
        self.assertIs(bool(g._absorb_player_verified), True,
                      "the owned player including the absorb replacement must certify")
        self.assertAlmostEqual(float(g._absorb_shield_alpha), 0.0, places=4,
                               msg="radial_absorb_shield_active must be leased to alpha 0")
        self.assertAlmostEqual(float(g._absorb_health_alpha), 0.0, places=4,
                               msg="radial_absorb_health_active must be leased to alpha 0")
        self.assertIs(bool(g._absorb_shield_leased), True,
                      "radial_absorb_shield_active must stay in an exact local lease")
        self.assertIs(bool(g._absorb_health_leased), True,
                      "radial_absorb_health_active must stay in an exact local lease")
        self.assertIsNone(g._absorb_anim_error,
                          "native absorption coroutine and seam must not raise Lua errors")

        self.assertIs(bool(g._absorb_blink_player_visible), True,
                      "later native blink resumes must not hide the owned player")
        self.assertAlmostEqual(float(g._absorb_blink_shield_alpha), 0.0, places=4)
        self.assertAlmostEqual(float(g._absorb_blink_health_alpha), 0.0, places=4)
        self.assertIs(bool(g._absorb_blink_shield_leased), True)
        self.assertIs(bool(g._absorb_blink_health_leased), True)
        self.assertIsNone(g._absorb_blink_anim_error,
                          "later native absorption resumes must not raise Lua errors")

    def test_unbracketed_external_info_meter_write_stays_fail_closed(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok, "lua/hud/player.lua must exist")
        if not ok:
            return

        lua.execute(NATIVE_CLASS_FIXTURE)
        _load_perk_native_writes(lua, self, required=False)
        lua.execute(PRELIM + EXTERNAL_INFO_METER_WRITE)
        g = lua.globals()

        self.assertIs(bool(g._external_initial_player_visible), True,
                      "positive precondition: owned player visible before external write")
        self.assertAlmostEqual(float(g._external_initial_rimbg_alpha), 0.0, places=4,
                               msg="positive precondition: radial_info_meter_bg is leased")

        self.assertIs(bool(g._external_player_visible), False,
                      "an unbracketed external leaf write must keep the priority guard "
                      "fail-closed instead of being mistaken for a native dispatch")
        self.assertAlmostEqual(float(g._external_rimbg_alpha), 1.0, places=4,
                               msg="the external native value must be preserved, not overwritten")
        self.assertIs(bool(g._external_rimbg_visible), True,
                      "the external native visibility must be preserved")
        self.assertAlmostEqual(float(g._external_rim_alpha), 0.7, places=4,
                               msg="releasing the group must restore the untouched sibling alpha")
        self.assertIs(bool(g._external_rimbg_leased), False,
                      "the conflicting external write must release the exact lease")
        self.assertIs(bool(g._external_maniac_group_gone), True,
                      "the Maniac group must be released, not silently reacquired")


if __name__ == "__main__":
    unittest.main()
