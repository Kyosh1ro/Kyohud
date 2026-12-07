"""Send the host's real health to the drop-in peer without waiting for damage."""
import json
import unittest

from test_hud_crew import ROOT, ACTORS_PATH
from test_hud_crew_online_native import online_runtime


SENDER = r'''
    local host_unit = {id = function() return 41 end, character_damage = function() return host_damage end}
    local host = {unit = function() return host_unit end}
    local arrivals, other = {}, {}
    host_damage = {get_real_health = function() return real_health end, _max_health = function() return 40 end}
    NetworkPeer = {}
    NetworkPeer.__index = NetworkPeer
    function NetworkPeer:id() return self._id end
    function NetworkPeer:unit() return self._unit end
    function NetworkPeer:ip_verified() return self.verified end
    function NetworkPeer:synched() return self.ready end
    function NetworkPeer:synced_mods() return self.mods end
    function NetworkPeer:spawn_unit(spawn_point_id, is_drop_in)
        if self._unit or not self.ready then return end
        self._unit = {}
        arrivals[#arrivals+1] = self
        return self._unit
    end
    LuaNetworking = {}
    function LuaNetworking:SendToPeer(id, message_id, data)
        assert(id == 3 and arrivals[#arrivals]:unit(), "target only the spawned arrival")
        outbound[#outbound+1] = {message_id, data}
    end
    function LuaNetworking:AddReceiveHook(id, key, fn)
        assert(not receiver, "no double registration")
        receiver = function(sender, message_id, data)
            if message_id == id then fn(data, sender) end
        end
    end
    local peer = setmetatable({_id=3, verified=true, ready=true}, NetworkPeer)
    local session = {
        local_peer = function() return host end,
        peer = function(_, id) return id == 3 and peer or other end,
    }
    function install_sender()
        local real_post = Hooks.PostHook
        function Hooks:PostHook(cls, method, id, callback)
            if cls ~= NetworkPeer then return real_post(self, cls, method, id, callback) end
            local original = assert(cls[method])
            cls[method] = function(receiver, ...)
                local result = original(receiver, ...)
                self._return = result
                callback(receiver, ...)
                self._return = nil
                return result
            end
        end
        function Hooks:GetReturn() return self._return end
    end
    function spawn_case(case)
        outbound, real_health = {}, case == 'zero' and 0 or 24.4
        if case == 'invalid' then real_health = 0/0 end
        Network = {is_server = function() return case ~= 'client' end}
        local old_managers = managers
        managers = {network={session=function() return session end}, player={player_unit=function() return host_unit end}}
        peer._unit = case == 'occupied' and {} or nil
        peer.ready = case ~= 'not_ready'
        peer.verified = case ~= 'unverified'
        peer.mods = case ~= 'vanilla' and {{name='KyoHUD - Killfeed & Combat Score'}} or {}
        kyohud.settings.enable_hud_foundation = case ~= 'disabled'
        kyohud.settings.enable_crew = true
        local result = peer:spawn_unit(0, case ~= 'normal')
        managers = old_managers
        kyohud.settings.enable_hud_foundation = true
        if case == 'dropin' or case == 'zero' then
            assert(result == peer:unit() and #outbound == 1, "drop-in missing the host's health publication")
            return outbound[1][2]
        end
        assert(#outbound == 0, 'unexpected publication: '..case)
    end
'''


class CrewDropInHealthTests(unittest.TestCase):
    def test_idle_host_health_is_published_then_rendered_without_a_damage_event(self):
        lua = online_runtime()
        lua.execute(SENDER + "\ninstall_sender()")
        manifest = json.loads((ROOT / "mod.txt").read_text(encoding="utf-8-sig"))
        context = "lib/network/base/networkpeer"
        lua.globals().RequiredScript = context
        for hook in manifest["hooks"]:
            if hook["hook_id"] == context:
                src = (ROOT / hook["script_path"]).read_text(encoding="utf-8-sig")
                lua.execute(src)
                lua.execute(src)  # Loader repeat must not double-publish.
        for case in ("occupied", "not_ready", "unverified", "client", "disabled", "normal", "invalid", "vanilla"):
            lua.globals().spawn_case(case)
        zero = lua.globals().spawn_case("zero")
        self.assertNotEqual(zero, lua.globals().spawn_case("dropin"))

        lua.execute(r'''
            -- This fixture puts a human at slot 2. Make that peer the host now
            -- observed by local client #3; there has been no health setter yet.
            local session = managers.network:session()
            local Peer = getmetatable(session:local_peer())
            local cm = managers.criminals
            local rec = cm:characters()[2]
            local unit = rec.unit
            function unit:id() return 41 end
            local host = Peer:new(1, 'Existing host', 14, 0, unit)
            function session:server_peer() return host end
            function host:ip_verified() return true end
            function cm:character_data_by_peer_id(id) if id == 1 then return rec.data end end
            function cm:character_unit_by_peer_id(id) if id == 1 then return rec.unit end end
            local client = Peer:new(3, 'Drop-in client', 10, 0, nil)
            session:_register_peer(host); session:_register_peer(client)
            session._local_peer = client
            rec.peer_id = 1
            local hud = managers.hud
            hud._teammate_panels[2]._peer_id = 1
            hud._teammate_panels[4]._peer_id = 3
            managers.criminals:characters()[1].peer_id = 3
            Network = {is_server=function() return false end, is_client=function() return true end}
            local radial = hud._teammate_panels[2]._panel:child('player'):panel({name='radial_health_panel'})
            host_health_leaf = radial:bitmap({name='radial_health'})
            host_health_leaf:set_shape(0,0,10,10)
            host_health_leaf:set_alpha(.7)
            ally_circle = hud._teammate_panels[2]._panel:child('player'):panel({name='interact_panel'})
            ally_circle:set_alpha(.8); ally_circle:set_visible(true)
            local prior = HUDManager.set_teammate_health
            function HUDManager:set_teammate_health(slot, data)
                self._teammate_panels[slot]._health_data = data
                prior(self, slot, data)
            end
            kyohud.hud._installed_hooks.KyohHUD_Actors_Health = nil
        ''')
        lua.globals().RequiredScript = "lib/managers/hudmanagerpd2"
        lua.execute(ACTORS_PATH.read_text(encoding="utf-8-sig"))
        lua.globals().zero_packet = zero
        lua.execute(r'''
            local hud = managers.hud
            R:update(hud, 1.51, .05)
            local card = C._cards[2]
            assert(card.root:visible() and card._health_fill:w() == 0 and host_health_leaf:alpha() == .7)
            local packet = assert(outbound[1])
            receiver(2, packet[1], packet[2]) -- not the host
            receiver(1, packet[1], packet[2] .. ',1') -- malformed
            receiver(1, packet[1], (packet[2]:gsub('^41,', '42,'))) -- wrong unit
            assert(not A:get_actor(2) or not A:get_actor(2).health)
            receiver(1, packet[1], packet[2])
            R:update(hud, 1.57, .06)
            assert(A:get_actor(2) and A:get_actor(2).health, "qualified health received: " .. packet[2])
            local ratio = card._health_fill:w() / card._hp_bg:w()
            assert(math.abs(ratio - .61) < .001, "health fill: " .. tostring(ratio) .. " packet: " .. packet[2])
            assert(card.root:visible() and C:_verify_render() and host_health_leaf:alpha() == 0)
            assert(ally_circle:visible() and ally_circle:alpha() == .8, 'native interaction is untouched')
            hud:set_teammate_health(2, {current=12,total=40,max=40})
            receiver(1, packet[1], zero_packet)
            assert(math.abs(A:get_actor(2).health.ratio - .3) < .001, 'native health wins over late bootstrap')
        ''')
