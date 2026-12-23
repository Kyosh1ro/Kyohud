"""Remote status at the RPC boundary, independent of BLT-to-BLT messages."""
import json
import unittest

from test_hud_crew_dropin_h5 import ACTORS, dropin_runtime


CONTEXT = 'lib/network/handlers/unitnetworkhandler'
ROOT = ACTORS.parents[2]


def arrival():
    vm = dropin_runtime()
    vm.execute(r"""
        local pre = Hooks.PreHook
        function Hooks:PreHook(cls, name, id, callback)
            if cls ~= UnitNetworkHandler then return pre(self, cls, name, id, callback) end
            local original = assert(cls[name])
            cls[name] = function(...)
                callback(...)
                return original(...)
            end
        end
        damage_events = 0
        function managers.mission:call_global_event(event)
            assert(event == 'player_damaged'); damage_events = damage_events + 1
        end
        session = managers.network:session()
        record = managers.criminals:characters()[2]
        other = {inventory=host_unit.inventory,character_damage=host_unit.character_damage}
        function host_unit:unit_data() return {} end
        function mgr:set_mugshot_health(id) assert(not id) end
        function mgr:set_mugshot_armor(id) assert(not id) end
        function check_vitals(hp, ap, downs)
            assert(C:_verify_render() and C._root:visible() and card.root:visible())
            assert(math.abs(card._health_fill:w()/card._hp_bg:w()-hp) < .001, 'missing or stale health')
            assert(math.abs(card._armor_fill:w()/card._ar_bg:w()-ap) < .001, 'missing or stale armor')
            assert(card._downs_text:text() == downs, 'missing or stale revives')
            assert(native_ring_hidden() and native_badge_hidden())
        end
    """)
    vm.globals().RequiredScript = CONTEXT
    for _ in range(2):
        vm.execute((ROOT / 'lua/hud/dropin_health.lua').read_text(encoding='utf-8-sig'))
    return vm


class EarlyRemoteVitals(unittest.TestCase):
    def test_handler_loaded_once(self):
        manifest = json.loads((ROOT / 'mod.txt').read_text(encoding='utf-8-sig'))
        self.assertEqual(sum(h['hook_id'] == CONTEXT and h['script_path'] == 'lua/hud/dropin_health.lua'
                             for h in manifest['hooks']), 1)

    def test_absent_slot_is_not_loss_of_a_valid_publication(self):
        for server in (True, False):
            with self.subTest(server=server):
                vm = arrival()
                vm.globals().server = server
                vm.execute(r"""
                    function Network:is_server() return server end
                    function Network:is_client() return not server end
                    record.data.panel_id = nil
                    frame(2.03)
                    UnitNetworkHandler:set_health(host_unit,65,.4,host)
                    UnitNetworkHandler:set_armor(host_unit,80,.3,host)
                    UnitNetworkHandler:set_revives(host_unit,4,true,host)
                    assert(damage_events == 1 and a._armor_data.total == 100)
                    record.data.panel_id = 2
                    frame(2.55); check_vitals(.65,.8,'3')
                    local h = A:get_actor(2).health
                    assert(h.provenance == 'network_quantized' and h.total == 40 and h.current == 26)
                    frame(3.07); check_vitals(.65,.8,'3'); assert(damage_events == 1)
                """)

    def test_late_packet_from_retired_unit_cannot_hit_reused_slot(self):
        arrival().execute(r"""
            status(); frame(1.57); check_vitals(1,.8,'3')
            record.unit, host._unit = other, other
            UnitNetworkHandler:set_health(other,25,.5,host)
            frame(2.03); check_vitals(.25,0,'--')
            UnitNetworkHandler:set_health(host_unit,90,.5,host)
            UnitNetworkHandler:set_armor(host_unit,80,.3,host)
            UnitNetworkHandler:set_revives(host_unit,3,true,host)
            assert(damage_events == 2, 'the mod must not suppress the stock handler')
            check_vitals(.25,0,'--'); frame(2.05); frame(2.10); check_vitals(.25,0,'--')
        """)

    def test_newer_slot_publication_wins_and_old_pending_does_not_transfer(self):
        for replace in (True, False):
            with self.subTest(replace=replace):
                vm = arrival()
                vm.globals().swap = replace
                vm.execute(r"""
                    record.data.panel_id = nil; frame(2.03)
                    UnitNetworkHandler:set_health(host_unit,30,.4,host)
                    UnitNetworkHandler:set_armor(host_unit,80,.3,host)
                    if swap then
                        host = getmetatable(host):new(1,'Next',1,0,other)
                        session:_register_peer(host); record.unit = other
                    end
                    record.data.panel_id = 2
                    UnitNetworkHandler:set_health(host:unit(),0,.5,host)
                    frame(2.55); check_vitals(0,swap and 0 or .8,'--')
                    assert(not card._health_text:visible(), 'real zero is not an absent sample')
                """)

    def test_unqualified_direct_write_is_not_initial_wait(self):
        arrival().execute(r"""
            a._health_data = {current=1,total=4}
            rev_text:set_text('6x')
            frame(1.53)
            assert(hp:alpha() == 1 and bg:alpha() == .7 and ap:alpha() == 0)
            assert(rev_text:alpha() == .7 and rev_bg:alpha() == .8 and rev_arrow:alpha() == .7)
        """)
