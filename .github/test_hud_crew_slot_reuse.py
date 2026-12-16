"""Human drop-in reuses a HUD slot without inheriting the departed player's data."""
import unittest

from test_hud_crew import _lua, ACTORS_PATH
from test_hud_crew_online_ammo import RENDER_SETUP


NATIVE_LIFECYCLE = r'''
    -- Define native methods before actors.lua registers its real callbacks.
    function Hooks:PostHook(cls, method, id, callback)
        table.insert(self._all, {kind="post", class=cls, method=method, id=id, fn=callback})
        local original = assert(cls[method])
        local function dispatch(receiver, args, n, ...)
            callback(receiver, unpack(args, 1, n))
            return ...
        end
        cls[method] = function(receiver, ...)
            return dispatch(receiver, {...}, select("#", ...), original(receiver, ...))
        end
    end
    local pre = Hooks.PreHook
    function Hooks:PreHook(cls, method, id, callback)
        pre(self, cls, method, id, callback)
        local original = assert(cls[method])
        cls[method] = function(receiver, ...)
            callback(receiver, ...)
            return original(receiver, ...)
        end
    end

    local hud, cm = managers.hud, managers.criminals
    local panels = hud._hud.teammate_panels_data
    local character = cm:characters()[2]
    local native = hud._teammate_panels[2]
    native._panel = panel_double:panel({name="native_ally"})
    native._panel:set_shape(0, 0, 432, 120)
    local player = native._panel:panel({name="player"})
    player:set_shape(0, 0, 432, 120)
    local weapons = player:panel({name="weapons_panel"})
    local ammo_panels, leaves = {}, {}
    for i, name in ipairs({"secondary_weapon_panel", "primary_weapon_panel"}) do
        local panel = weapons:panel({name=name})
        panel:set_shape(0, 0, 100, 40)
        ammo_panels[i] = panel
        leaves[i] = {}
        for _, name in ipairs({"bg", "ammo_clip", "ammo_total"}) do
            local leaf = panel:text({name=name})
            leaf:set_shape(0, 0, 10, 10)
            leaf:set_alpha(0.7)
            table.insert(leaves[i], leaf)
        end
    end

    function HUDManager:set_teammate_callsign(i, id) self._teammate_panels[i].callsign = id end
    function HUDManager:set_teammate_name(i, name) self._teammate_panels[i].name = name end
    function HUDManager:set_teammate_state(i, state) self._teammate_panels[i].state = state end
    local selected = HUDManager._set_teammate_weapon_selected
    function HUDManager:_set_teammate_weapon_selected(i, index, icon)
        selected(self, i, index, icon)
        native.selection_writes = (native.selection_writes or 0) + 1
    end
    function HUDManager:set_teammate_ammo_amount(i, index, max_clip, current_clip, current_left, max)
        local panel = self._teammate_panels[i]
        panel.ammo = panel.ammo or {}
        panel.ammo[index] = {max_clip, current_clip, current_left, max}
        if panel == native then
            ammo_panels[index]:set_visible(true)
            if character.data.panel_id == nil then
                assert(not panels[i].taken, "arrival replay precedes both slot records")
                native.replayed[index] = panel.ammo[index]
            end
        end
    end
    function PlayerManager:peer_dropped_out(peer)
        self._global.synced_ammo_info[peer:id()] = nil
    end
    function PlayerManager:set_synced_ammo_info(peer_id, selection, max_clip, clip, total, max)
        local registry = self._global.synced_ammo_info
        registry[peer_id] = registry[peer_id] or {}
        registry[peer_id][selection] = {max_clip, clip, total, max}
        for _, rec in ipairs(cm:characters()) do
            if rec.taken and rec.peer_id == peer_id and rec.data.panel_id then
                hud:set_teammate_ammo_amount(rec.data.panel_id, selection, max_clip, clip, total, max)
                break
            end
        end
    end
    function HUDManager:remove_teammate_panel(i)
        assert(i == 2 and self._teammate_panels[i] == native)
        native._panel:set_visible(false)
        for _, panel in ipairs(ammo_panels) do panel:set_visible(false) end
        native._peer_id, native._ai = nil, nil
        panels[i].taken = false
    end
    -- Normal drop-in (WaitManager clears any reservation before spawning).
    function HUDManager:add_teammate_panel(character_name, player_name, ai, peer_id)
        assert(character_name == character.name)
        for i, data in ipairs(panels) do
            if not data.taken then
                local panel = assert(self._teammate_panels[i])
                panel._panel:set_visible(true)
                panel._peer_id, panel._ai = peer_id, ai
                self:set_teammate_callsign(i, peer_id)
                self:set_teammate_name(i, player_name)
                self:set_teammate_state(i, "player")
                local inventory = character.unit:inventory()
                if alive(inventory:equipped_unit()) then
                    self:_set_teammate_weapon_selected(i, inventory:equipped_selection(), "weapon_icon")
                end
                for index, info in pairs(managers.player:get_synced_ammo_info(peer_id) or {}) do
                    self:set_teammate_ammo_amount(i, index, unpack(info))
                end
                data.taken = true
                return i
            end
        end
    end

    function slot_reuse_fixture() return character, native, panels, leaves end
'''


RUN = r'''
    local hud, pm = managers.hud, managers.player
    local character, native, panels, leaves = slot_reuse_fixture()
    local session = managers.network:session()
    local Peer = getmetatable(session:local_peer())
    Network = {is_server=function() return is_host end, is_client=function() return not is_host end}
    if not is_host then
        local client = Peer:new(3, "Local client", 10, 0, nil)
        session:_register_peer(client)
        session._local_peer = client
        managers.criminals:characters()[1].peer_id = 3
        local host_char = managers.criminals:characters()[3]
        host_char.peer_id, host_char.data.ai = 1, false
        hud._teammate_panels[1]._peer_id, hud._teammate_panels[1]._ai = 1, false
    end
    hud._teammate_panels[4]._peer_id = session:local_peer():id()

    local A, C, R = kyohud.hud.actors, kyohud.hud.crew, kyohud.hud.runtime
    kyohud.settings.enable_hud_foundation = true
    kyohud.settings.enable_crew = true
    local function ally()
        for _, entry in ipairs(A:get_crew_snapshot()) do
            if entry.peer_id == 2 then return entry end
        end
    end
    local function show(t) R:update(hud, t, 0.06) end
    local function check_card(card, name, clip, reserve, inactive)
        assert(card and card.root:visible() and C:_verify_render(), "crew card is not certified")
        assert(card._name_text:text() == name, "wrong rendered occupant: " .. card._name_text:text())
        local actual = table.concat({card._weapon_text:text(), card._reserve_text:text(),
            card._inactive_ammo_text:text()}, " ")
        local expected = table.concat({clip, reserve, inactive}, " ")
        assert(actual == expected, "expected " .. expected .. ", got " .. actual)
    end
    local function check_ammo_lease(index, acquired)
        for _, leaf in ipairs(leaves[index]) do
            assert(leaf:alpha() == (acquired and 0 or 0.7), "wrong H5 coverage for ammo " .. index)
        end
    end

    R:mount(hud); show(1)
    pm:set_synced_ammo_info(2, 1, 30, 7, 67, 120)
    pm:set_synced_ammo_info(2, 2, 40, 12, 95, 160)
    show(1.06)
    local a, old = session:peer(2), assert(ally())
    local card = C._cards[old.position]
    assert(old.slot == 2 and old.name == a:name() and old.weapon.selection_index == 1)
    check_card(card, a:name(), "007", "/060", "012/083")
    check_ammo_lease(1, true); check_ammo_lease(2, true)

    -- Session drops the peer and PM records before CriminalsManager clears its character.
    session._peers[2] = nil
    pm:peer_dropped_out(a)
    assert(pm:get_synced_ammo_info(2) == nil)
    hud:remove_teammate_panel(character.data.panel_id)
    assert(not panels[2].taken and native._peer_id == nil and not native._panel:visible())
    character.taken, character.unit, character.peer_id, character.data = false, nil, 0, {}
    show(1.12)
    assert(not ally() and not card.root:visible(), "departed ally still present")
    check_ammo_lease(1, false); check_ammo_lease(2, false)

    local b = Peer:new(2, "Bravo", 9, 0, nil)
    session:_register_peer(b)
    if replay_count >= 1 then pm:set_synced_ammo_info(2, 2, 40, 15, 85, 160) end
    if replay_count == 2 then pm:set_synced_ammo_info(2, 1, 30, 0, 0, 120) end
    assert(native.ammo[1][2] == 7 and native.ammo[2][2] == 12, "no HUD relay before slot assignment")
    local inventory = setmetatable({_equipped_selection=2, _equipped_unit=_G._gunB}, {__index=_G._inventory})
    character.taken, character.unit, character.peer_id, character.data =
        true, {inventory=function() return inventory end}, 2, {ai=false}
    native.replayed = {}
    -- HUDManager:add_mugshot publishes the returned slot only after add_teammate_panel.
    character.data.panel_id = hud:add_teammate_panel(character.name, b:name(), false, b:id())
    assert(character.data.panel_id == 2 and hud._teammate_panels[2] == native and panels[2].taken
        and native.name == b:name() and native._peer_id == b:id() and native.weapon_selection == 2)
    assert((native.replayed[2] and native.replayed[2][2]) == (replay_count >= 1 and 15 or nil))
    assert((native.replayed[1] and native.replayed[1][2]) == (replay_count == 2 and 0 or nil))

    -- arrival_t is a global set from Python: 1.51 is the normal roster poll
    -- baseline, 1.18 is the first presentation before the roster poll.
    local cm = managers.criminals
    local characters = cm.characters
    local roster_reads = 0
    function cm:characters() roster_reads = roster_reads + 1; return characters(self) end
    local early = arrival_t == 1.18
    local poll_time_before = C._last_poll_time
    if early then
        show(1.13)
        assert(not card.root:visible(), "replacement card stayed visible on the throttled frame")
        assert(roster_reads == 0, "throttled frame read the roster")
    end
    show(arrival_t)
    local fresh = assert(ally(), "replacement missing on first eligible presentation")
    assert(fresh.slot == old.slot and fresh.occupant_token ~= old.occupant_token and fresh.name == b:name())
    assert(fresh.weapon.selection_index == 2 and fresh.weapon.weapon_id ~= old.weapon.weapon_id)
    local slots = fresh.ammo_slots or {}
    assert((slots[1] and slots[1].current_clip) == (replay_count == 2 and 0 or nil))
    assert((slots[2] and slots[2].current_clip) == (replay_count >= 1 and 15 or nil))
    assert(C._cards[fresh.position] == card, "expected reuse of the owned card")
    check_card(card, b:name(), replay_count >= 1 and "015" or "---",
        replay_count >= 1 and "/070" or "/---", replay_count == 2 and "000/000" or "---/---")
    check_ammo_lease(1, replay_count == 2); check_ammo_lease(2, replay_count >= 1)
    assert(roster_reads == 1, "expected exactly one roster read at arrival_t")

    local selection_writes = native.selection_writes
    if replay_count == 0 then pm:set_synced_ammo_info(2, 2, 40, 15, 85, 160) end
    if replay_count < 2 then pm:set_synced_ammo_info(2, 1, 30, 0, 0, 120) end
    roster_reads = 0
    show(arrival_t + 0.06) -- A presentation frame well before the next roster poll.
    assert(native.selection_writes == selection_writes, "a second selection callback was needed")
    check_card(card, b:name(), "015", "/070", "000/000")
    check_ammo_lease(1, true); check_ammo_lease(2, true)
    assert(roster_reads == 0, "late publication forced a roster read")
    if early then
        assert(C._last_poll_time == poll_time_before, "first presentation forced a full roster poll")
        show(1.51)
        assert(C._last_poll_time == 1.51, "normal roster poll did not run at 1.51")
        assert(roster_reads == 1, "expected exactly one roster read on the normal poll")
        check_card(card, b:name(), "015", "/070", "000/000")
        check_ammo_lease(1, true); check_ammo_lease(2, true)
    end
'''


class CrewSlotReuseTests(unittest.TestCase):
    def test_human_drop_in_replays_only_the_new_peer_ammo(self):
        for host in (True, False):
            for replay_count in (0, 1, 2):
                for arrival_t in (1.51, 1.18):
                    with self.subTest(role="host" if host else "client", replay_count=replay_count,
                        arrival_t=arrival_t):
                        lua, loaded = _lua(setup=RENDER_SETUP + NATIVE_LIFECYCLE)
                        self.assertTrue(loaded)
                        lua.globals().RequiredScript = "lib/managers/playermanager"
                        lua.execute(ACTORS_PATH.read_text(encoding="utf-8-sig"))
                        lua.globals().is_host = host
                        lua.globals().replay_count = replay_count
                        lua.globals().arrival_t = arrival_t
                        lua.execute(RUN)


if __name__ == "__main__":
    unittest.main()
