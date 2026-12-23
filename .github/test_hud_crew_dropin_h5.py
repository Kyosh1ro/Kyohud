"""Drop-in client: a visible host card only replaces channels it can render."""
import itertools
import unittest

from test_hud_crew_native_colors import ACTORS, NATIVE_WRITERS, SCHEDULER, SEAM
from test_hud_crew_online_native import online_runtime


NATIVE_HUD = NATIVE_WRITERS.split("_crew_entry =", 1)[0].replace(
    '            assert(o == _crew_health, "native callback receiver must stay real")\n', ''
) + r'''
function HUDTeammate:set_revives_amount(amount)
    local revive = self._panel:child('player'):child('revive_panel')
    revive:child('revive_amount'):set_text(tostring(math.max(amount - 1, 0)) .. 'x')
    revive:child('revive_bg'):set_color(tweak_data.hud.revive_colors[amount])
end
function HUDManager:set_teammate_revives(slot, amount)
    self._teammate_panels[slot]:set_revives_amount(amount)
end
'''

# Engine/network doubles at the relay boundary; the KyoHUD PostHooks, card,
# compositor, alpha lease service and native-write adapter are the real chunks.
NATIVE_RPC = r'''
function UnitNetworkHandler:set_armor(unit, percent, max_mul, sender)
    local peer = self._verify_sender(sender)
    local data = managers.criminals:character_data_by_peer_id(peer:id())
    if data and data.panel_id then
        managers.hud:set_teammate_armor(data.panel_id, {current=percent*max_mul,total=100*max_mul,max=100*max_mul})
    end
end
function UnitNetworkHandler:set_health(unit, percent, max_mul, sender)
    local peer = self._verify_sender(sender)
    local data = managers.criminals:character_data_by_peer_id(peer:id())
    if data and data.panel_id then
        managers.hud:set_teammate_health(data.panel_id, {current=percent*max_mul,total=100*max_mul,max=100*max_mul})
    end
    if percent ~= 100 then managers.mission:call_global_event('player_damaged') end
end
function UnitNetworkHandler:set_revives(unit, amount, is_max, sender)
    local peer = self._verify_sender(sender)
    local data = managers.criminals:character_data_by_peer_id(peer:id())
    if data and data.panel_id then managers.hud:set_teammate_revives(data.panel_id, amount) end
end
'''

SETUP = r'''
mgr = managers.hud
local session = managers.network:session()
local Peer = getmetatable(session:local_peer())
local records = managers.criminals:characters()
records[1].peer_id = 3
records[2].peer_id = 1
host_unit = records[2].unit
function host_unit:character_damage() return nil end
host = Peer:new(1, 'Existing host', 14, 0, host_unit)
function session:server_peer() return host end
session:_register_peer(host)
session._local_peer = Peer:new(3, 'Drop-in client', 10, 0, nil)
session:_register_peer(session._local_peer)
function managers.criminals:character_data_by_peer_id(id)
    if id == 1 then return records[2].data end
end
Network = {is_client=function() return true end, is_server=function() return false end}
function managers.player:has_activate_temporary_upgrade() return false end
function HUDTeammate:update_delayed_damage() end
function HUDTeammate:_damage_taken() end
managers.mission = {call_global_event=function(_, event) assert(event == 'player_damaged') end}
UnitNetworkHandler = {
    _gamestate_filter={any_ingame={}},
    _verify_gamestate=function() return true end,
    _verify_sender=function(sender) if sender == host then return host end end,
}

a = mgr._teammate_panels[2]
a._peer_id, a._ai, a._id = 1, false, 2
mgr._teammate_panels[4]._peer_id = 3
setmetatable(a, {__index=HUDTeammate})
a._player_panel = a._panel:child('player')
a._radial_health_panel = a._player_panel:panel({name='radial_health_panel'})
a._health_data, a._armor_data = {current=0,total=0}, {current=0,total=0}
local revive = a._player_panel:child('revive_panel')
local radial = a._radial_health_panel
bg = radial:bitmap({name='radial_bg'})
hp = radial:bitmap({name='radial_health'})
ap = radial:bitmap({name='radial_shield'})
rev_bg, rev_text, rev_arrow = revive:child('revive_bg'), revive:child('revive_amount'), revive:child('revive_arrow')
local native_revives = tweak_data.hud or {}
tweak_data.hud = native_revives
native_revives.revive_colors = {[4]=Color(.8,.36,.34,.34), [3]=Color(.9,.35,.32,.32)}
for _, leaf in ipairs({bg,hp,ap,rev_bg,rev_text,rev_arrow}) do
    leaf:set_shape(0,0,10,10)
    leaf:set_alpha(.7)
    local color = leaf.set_color
    leaf.set_color = function(self, c)
        color(self, c)
        self._alpha = c.a  -- Diesel set_color writes alpha as well as RGB.
    end
end
interaction = a._player_panel:panel({name='interact_panel'})
interaction:set_visible(false); interaction:set_alpha(.6)

-- Preserve the incumbent native artwork without claiming those values are
-- publications for the current occupant. The roster rebuild does not seed
-- HP/armor/downs from these leaves. The horizontal card starts at unknown.
a:set_health({current=20,total=20}); _KY_step_animations(.20)
a:set_armor({current=100,total=100})
a:set_revives_amount(4)
A:on_heist_start(mgr)
-- Reinstalls the PostHooks on the new native-shaped relay functions.
local ids = kyohud.hud._installed_hooks
ids.KyohHUD_Actors_Health, ids.KyohHUD_Actors_Armor, ids.KyohHUD_Actors_Revives = nil, nil, nil
'''

START = r'''
function frame(t) R:update(mgr, t, .05) end
function status()
    UnitNetworkHandler:set_armor(host_unit, 80, .3, host)
    UnitNetworkHandler:set_health(host_unit, 100, .4, host)
    UnitNetworkHandler:set_revives(host_unit, 4, true, host)
end
function native_ring_hidden()
    return bg:alpha() == 0 and hp:alpha() == 0 and ap:alpha() == 0
end
function native_badge_hidden()
    return rev_bg:alpha() == 0 and rev_text:alpha() == 0 and rev_arrow:alpha() == 0
end
frame(1.51)
card = C._cards[2]
assert(card.root:visible() and C:_verify_render() and C._native_coverage[2].peer_id == 1,
    'visible host card before any qualified vitals')
assert(card._health_fill:w() == 0 and card._downs_text:text() == '--')
assert(hp:color().r == 1 and ap:color().r == 1 and rev_text:text() == '3x')
assert(card._armor_fill:w() == 0 and not C._native_coverage[2].health and not C._native_coverage[2].armor)
assert(native_ring_hidden() and native_badge_hidden(), 'first certified wait must replace stale stock art')
assert(interaction:visible() == false and interaction:alpha() == .6)
'''


def dropin_runtime():
    lua = online_runtime()
    lua.execute(SCHEDULER + NATIVE_HUD + SETUP + NATIVE_RPC)
    lua.globals().RequiredScript = "lib/managers/hudmanagerpd2"
    lua.execute(ACTORS.read_text(encoding="utf-8-sig"))
    seam = SEAM.read_text(encoding="utf-8-sig")
    for context in ("lib/managers/hud/hudteammate", "lib/managers/hudmanagerpd2"):
        lua.globals().RequiredScript = context
        lua.execute(seam)
    lua.execute(START)
    return lua


class CrewDropInH5Tests(unittest.TestCase):
    def test_first_publications_are_visible_at_each_handoff_in_all_six_orders(self):
        messages = {'health': '65,.4', 'armor': '80,.3', 'revives': '4,true'}
        for order in itertools.permutations(messages):
            with self.subTest(order=order):
                lua = dropin_runtime()
                lua.execute(r'''
                    local function exposed(p)
                        local a = 1
                        while p do
                            if not p:visible() then return false end
                            a = a * p:alpha()
                            p = p:parent()
                        end
                        return a > 0
                    end
                    function check(h, ar, d)
                        assert(card == C._cards[2] and C:_verify_render() and exposed(card.root))
                        assert(exposed(card._hp_bg) and exposed(card._ar_bg) and exposed(card._downs_text))
                        assert(card._downs_text:text() == d and card._downs_text:w() > 0, 'downs at handoff')
                        assert(math.abs(card._health_fill:w()/card._hp_bg:w() - (h or 0)) < .001, 'HP at handoff')
                        assert(math.abs(card._armor_fill:w()/card._ar_bg:w() - (ar or 0)) < .001, 'armor at handoff')
                        assert(not h or exposed(card._health_fill))
                        assert(not ar or exposed(card._armor_fill))
                        assert(h or (exposed(card._health_text) and card._health_text:text() == '--'))
                        for _,leaf in ipairs({hp,ap,bg,rev_text,rev_arrow,rev_bg}) do
                            assert(not exposed(leaf) and leaf:alpha() == 0, 'exposed stock artwork')
                        end
                        assert(not interaction:visible() and interaction:alpha() == .6 and _parent_writes == 0)
                    end
                    check(nil,nil,'--')
                ''')
                seen = set()
                for key, t in zip(order, (1.57, 1.63, 1.69)):
                    lua.execute(f'UnitNetworkHandler:set_{key}(host_unit,{messages[key]},host)')
                    seen.add(key)
                    args = (.65 if 'health' in seen else None, .8 if 'armor' in seen else None,
                            '3' if 'revives' in seen else '--')
                    for step in ('', f'frame({t - .05}); assert(not C._update_ran_now)', f'frame({t})'):
                        lua.execute(step)
                        lua.globals().check(*args)
                lua.execute(r'''
                    UnitNetworkHandler:set_health(host_unit,90,.4,host)
                    check(.9,.8,'3')
                    for _,dt in ipairs({.01,.05,.12,.23}) do
                        _KY_step_animations(dt); assert(not _KY_ANIM_ERROR); check(.9,.8,'3')
                    end
                    UnitNetworkHandler:set_health(host_unit,0,.4,host)
                    check(0,.8,'3'); assert(not card._health_text:visible())
                    UnitNetworkHandler:set_armor(host_unit,0,.3,host); check(0,0,'3')
                    UnitNetworkHandler:set_revives(host_unit,3,false,host); check(0,0,'2')
                    status(); status(); check(1,.8,'3')
                ''')

    def test_first_host_status_arrives_after_unit_binding_but_before_roster_poll(self):
        lua = dropin_runtime()
        lua.execute(r'''
            local rec = managers.criminals:characters()[2]
            rec.unit, host._unit = nil, nil -- mugshot without a unit while joining
            frame(2.03)
            assert(not A._crew_entries[2]._unit)
            rec.unit, host._unit = host_unit, host_unit
            status() -- NetworkPeer:set_unit triggers a vanilla status publication
            assert(A:get_actor(2).downs == 3 and A:get_actor(2).armor.ratio == .8)
            assert(rev_text:text() == '3x')
            frame(2.55) -- first poll that sees the host's actual unit
            assert(A._crew_entries[2]._unit == host_unit and C:_verify_render())
            assert(card._downs_text:text() == '3', 'roster erased the incoming host revives')
            assert(card._health_fill:w() == card._hp_bg:w() and C._native_coverage[2].armor)
            assert(native_ring_hidden() and native_badge_hidden())
            frame(2.56); frame(3.07)
            assert(native_ring_hidden() and native_badge_hidden() and _parent_writes == 0)
        ''')

    def test_only_channels_published_by_the_new_unit_survive_a_slot_transition(self):
        lua = dropin_runtime()
        lua.execute(r'''
            status(); frame(1.57)
            assert(native_ring_hidden() and native_badge_hidden())
            local rec = managers.criminals:characters()[2]
            local replacement = {inventory=host_unit.inventory, character_damage=host_unit.character_damage}
            rec.unit, host._unit = replacement, replacement
            UnitNetworkHandler:set_health(replacement, 0, .4, host)
            frame(2.03)
            local s = A:get_actor(2)
            assert(s and s.health and s.health.ratio == 0, 'real zero from new unit lost')
            assert(not s.armor and not s.revives and not s.downs and card._downs_text:text() == '--')
            assert(native_ring_hidden() and native_badge_hidden() and not card._health_text:visible())
        ''')

    def test_vanilla_host_first_publications_cover_only_the_drawn_channels(self):
        dropin_runtime().execute(r'''
            -- Vanilla host: no SuperBLT health packet. Each native RPC is independent.
            UnitNetworkHandler:set_armor(host_unit, 80, .3, host)
            frame(1.52)
            assert(not C._update_ran_now and native_ring_hidden() and native_badge_hidden())
            frame(1.57)
            assert(C._native_coverage[2].armor and not C._native_coverage[2].health)
            assert(native_ring_hidden() and native_badge_hidden())
            UnitNetworkHandler:set_health(host_unit, 65, .4, host)
            frame(1.63)
            assert(C:_verify_render() and C._cards[2] == card)
            assert(math.abs(card._health_fill:w()/card._hp_bg:w() - .65) < .001)
            assert(native_ring_hidden() and card._downs_text:text() == '--' and native_badge_hidden())
            _KY_step_animations(.06)
            assert(_KY_ANIM_ERROR == nil and hp:color().r > .65 and native_ring_hidden(),
                'first health tween resumes after acquisition without re-exposing the ring')
            UnitNetworkHandler:set_revives(host_unit, 4, true, host)
            frame(1.69)
            assert(card._downs_text:text() == '3' and native_ring_hidden() and native_badge_hidden())
            assert(interaction:visible() == false and interaction:alpha() == .6)
        ''')

    def test_native_fallback_when_render_or_hp_data_is_lost(self):
        dropin_runtime().execute(r'''
            status(); frame(1.57)
            assert(native_ring_hidden() and native_badge_hidden() and card.root:visible())
            local text = card._downs_text
            local set = text.set_text
            text:set_text('broken readback'); text.set_text = function() end
            frame(1.63)
            assert(not C._root:visible() and hp:alpha() == 1 and ap:alpha() == 1 and bg:alpha() == .7)
            assert(rev_bg:alpha() == .8 and rev_text:alpha() == .7 and rev_arrow:alpha() == .7)
            text.set_text = set
            frame(1.69)
            assert(card.root:visible() and native_ring_hidden() and native_badge_hidden())
            -- The native setter accepts this, but zero total is not an authoritative HP ratio.
            UnitNetworkHandler:set_health(host_unit, 100, 0, host)
            frame(1.75)
            assert(card.root:visible() and card._health_fill:w() == 0)
            assert(bg:alpha() == .7 and hp:alpha() == 1 and ap:alpha() == 0 and native_badge_hidden())
        ''')

    def test_status_republication_cannot_expose_an_already_certified_ring_or_badge(self):
        dropin_runtime().execute(r'''
            status(); frame(1.57)
            assert(card.root:visible() and native_ring_hidden() and native_badge_hidden())
            UnitNetworkHandler:set_revives(host_unit, 3, false, host)
            assert(rev_text:text() == '2x' and rev_bg:color().r == .35, 'native status writer ran')
            local badge_alpha_after_rpc = rev_bg:alpha()
            frame(1.58)
            assert(not C._update_ran_now, 'duplicate gate still runs on a throttled presentation')
            assert(card.root:visible() and native_ring_hidden() and native_badge_hidden(),
                'repeat revives publication tore down the certified ring or badge lease')
            assert(badge_alpha_after_rpc == 0, 'revive_bg was exposed between the native setter and H5')
            frame(1.64)
            assert(card._downs_text:text() == '2' and native_badge_hidden())
            kyohud.settings.enable_crew = false
            frame(1.70)
            assert(rev_bg:alpha() == .9 and rev_text:alpha() == .7 and rev_arrow:alpha() == .7,
                'restore the latest native color alpha, not the pre-publication value')
            assert(_parent_writes == 0)
        ''')

    def test_badge_writer_cannot_remask_after_owner_or_alpha_conflict(self):
        for conflict in ('peer', 'alpha'):
            with self.subTest(conflict=conflict):
                lua = dropin_runtime()
                lua.globals().conflict = conflict
                lua.execute(r'''
                    status(); frame(1.57)
                    assert(native_ring_hidden() and native_badge_hidden())
                    if conflict == 'peer' then
                        local session = managers.network:session()
                        local Peer = getmetatable(host)
                        session:_register_peer(Peer:new(1, 'Replacement', 0, 0, nil))
                        assert(session:peer(1) ~= host)
                    else
                        rev_bg:set_alpha(.42)
                    end
                    mgr:set_teammate_revives(2, 3)
                    assert(rev_text:text() == '2x' and rev_bg:alpha() == .9,
                        'an old lease must not suppress a native write after conflict')
                    frame(1.58)
                    assert(rev_bg:alpha() == .9 and rev_text:alpha() == .7 and rev_arrow:alpha() == .7)
                ''')
