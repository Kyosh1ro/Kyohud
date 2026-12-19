"""Local player_turret HUD handoff, through local ammo/selection relays and real H5 leases."""
import unittest

from test_hud_weapons_integration import _ACTIVATE_BOILER, _lua_with_weapons_runtime


# Desktop, local peer with a taken criminal/panel: PM sync also relays the tuple
# before HUDManager's own set_teammate_ammo_amount. Only model the ammo UI here.
NATIVE_HUD = r'''
    local mgr = managers.hud
    local entry = mgr._teammate_panels[HUDManager.PLAYER_PANEL]
    entry._panel = panel_double:panel({name="native_entry"})
    entry._player_panel = entry._panel:panel({name="player"})
    local weapons = entry._player_panel:panel({name="weapons_panel"})
    native_slots = {}
    for i, kind in ipairs({"secondary", "primary"}) do
        local p = weapons:panel({name=kind .. "_weapon_panel"})
        p:text({name="ammo_clip"}); p:text({name="ammo_total"})
        p:rect({name="bg"}):set_alpha(.65)
        native_slots[i] = p
    end
    function entry:set_ammo_amount_by_type(kind, capacity, clip, total, maximum)
        local p = weapons:child(kind .. "_weapon_panel")
        p:set_visible(true)
        for name, count in pairs({ammo_clip=clip, ammo_total=total}) do
            local leaf = p:child(name)
            leaf:set_text(string.format("%03d", count))
            leaf:set_color(Color(1,1,1)) -- native color also rewrites leaf alpha
        end
    end
    function entry:set_weapon_selected(id, icon)
        native_slots[1]:set_alpha(id == 1 and 1 or .5)
        native_slots[2]:set_alpha(id == 2 and 1 or .5)
    end
    function HUDManager:set_teammate_ammo_amount(id, index, ...)
        self._teammate_panels[id]:set_ammo_amount_by_type(index == 1 and "secondary" or "primary", ...)
    end
    function managers.player:update_synced_ammo_info_to_peers(index, ...)
        mgr:set_teammate_ammo_amount(HUDManager.PLAYER_PANEL, index, ...)
    end
    function HUDManager:set_ammo_amount(index, ...)
        managers.player:update_synced_ammo_info_to_peers(index, ...)
        self:set_teammate_ammo_amount(HUDManager.PLAYER_PANEL, index, ...)
    end
    function HUDManager:_set_teammate_weapon_selected(id, index, icon)
        self._teammate_panels[id]:set_weapon_selected(index, icon)
    end
    function HUDManager:set_weapon_selected_by_inventory_index(index)
        self:_set_teammate_weapon_selected(HUDManager.PLAYER_PANEL, index)
    end
    -- These two native methods have no return values. Drive the real PostHooks.
    function Hooks:PostHook(class, method, id, callback)
        local original = class[method]
        class[method] = function(self, ...)
            original(self, ...)
            callback(self, ...)
        end
    end
'''

REPLAY = r'''
    mgr, W, R = managers.hud, kyohud.hud.weapons, kyohud.hud.runtime
    local pm = managers.player
    pm._current_state = "standard"
    function pm:current_state() return self._current_state end
    turret, turret_base = make_weapon("mounted")
    turret_base:_native_set_ammo(250, 173, 491, 500)
    function publish_inventory()
        for i, data in pairs(inventory:available_selections()) do
            mgr:set_ammo_amount(i, data.unit:base():ammo_info())
        end
    end
    function enter_turret()
        -- PM has set _current_state before movement changes state. The super
        -- PlayerStandard:enter publishes both weapons before PlayerTurret:enter.
        pm._current_state = "player_turret"
        publish_inventory()
        mgr:set_ammo_amount(1, 0, 0, 0, 0)
        mgr:set_ammo_amount(2, turret:base():ammo_info())
        mgr:set_weapon_selected_by_inventory_index(2)
    end
    function exit_turret()
        pm._current_state = "standard"
        mgr:set_weapon_selected_by_inventory_index(inventory:equipped_selection())
        publish_inventory() -- PlayerTurret:exit
        publish_inventory() -- PlayerStandard:enter
    end
    function effective(p)
        assert(alive(p))
        while p do
            if not p:visible() or p:alpha() <= 0 then return false end
            p = p:parent()
        end
        return true
    end
    function assert_native_only()
        for i, slot in ipairs(native_slots) do
            for _, leaf in ipairs({W._cards[i]._clip_text, W._cards[i]._reserve_text}) do
                assert(not effective(leaf), 'personal counter visible during native handoff')
            end
            for _, name in ipairs({'ammo_clip', 'ammo_total'}) do
                assert(effective(slot:child(name)), 'native '..i..' '..name..' masked')
            end
            assert(slot:child('bg'):alpha() == .65, 'native baseline not restored')
        end
        assert(not R._h5_groups.local_p_w, 'local weapons lease retained')
    end
    function assert_owned(selected, clip1, reserve1, clip2, reserve2)
        for i, expected in ipairs({{clip1,reserve1},{clip2,reserve2}}) do
            local c = W._cards[i]
            assert(effective(c._clip_text) and effective(c._reserve_text))
            assert(c._clip_text:text() == string.format('%03d',expected[1]) and c._reserve_text:text() == string.format('%03d',expected[2]))
            assert(effective(c._mode_text) == (selected == i), 'wrong prominent weapon')
            assert(not effective(native_slots[i]:child('ammo_clip')))
            assert(not effective(native_slots[i]:child('ammo_total')))
        end
        assert(R._h5_groups.local_p_w and W:verify(), 'missing positive coverage')
    end
    publish_inventory()
    kyohud.settings.enable_weapons = true
    R:refresh_settings(mgr)
    R:update(mgr, 1, .05)
    assert_owned(2, '6','26', '25','95')
    for _, method in ipairs({'set_teammate_ammo_amount','_set_teammate_weapon_selected'}) do
        local hooked = mgr[method]
        mgr[method] = function(self, ...)
            hooked(self, ...)
            assert_native_only() -- after *each* synchronous relay; no update/repair
        end
    end
'''


class LocalTurretHandoffTests(unittest.TestCase):
    def personal_weapons(self):
        lua, _, _ = _lua_with_weapons_runtime(NATIVE_HUD)
        lua.execute(_ACTIVATE_BOILER)
        lua.execute(REPLAY)
        return lua

    def test_entry_without_state_or_local_inventory_yields_on_publication(self):
        for fault in ('managers.player.current_state = nil', 'player_unit.inventory = nil'):
            with self.subTest(fault=fault):
                lua = self.personal_weapons()
                lua.execute(fault + '; enter_turret(); R:update(mgr, 1.06, .06); assert_native_only()')

    def replay(self):
        lua = self.personal_weapons()
        lua.execute('''
            enter_turret()
            assert(native_slots[1]:child('ammo_clip'):text() == '000')
            assert(native_slots[2]:child('ammo_clip'):text() == '173')
            assert(native_slots[2]:child('ammo_total'):text() == '491')
            assert(native_slots[2]:alpha() == 1 and native_slots[1]:alpha() == .5)
            R:update(mgr, 1.01, .01); assert_native_only()
            mgr:set_ammo_amount(2, 250, 172, 490, 500)
            R:update(mgr, 1.06, .05); assert_native_only()
            assert(native_slots[2]:child('ammo_clip'):text() == '172')
            base1:_native_set_ammo(8, 3, 29, 40)
            base2:_native_set_ammo(30, 19, 103, 150)
            inventory:_native_set_equipped(1)
        ''')
        return lua

    def test_return_to_both_live_weapons_before_next_poll(self):
        lua = self.replay()
        lua.execute('''
            exit_turret()
            assert(native_slots[1]:alpha() == 1 and native_slots[2]:alpha() == .5)
            assert(native_slots[1]:child('ammo_clip'):text() == '003')
            assert(native_slots[2]:child('ammo_total'):text() == '103')
            R:update(mgr, 1.07, .01); assert_native_only()
            R:update(mgr, 1.12, .05); assert_owned(1, '3','26', '19','84')
            assert(W._last_poll == 1)
        ''')

    def test_native_fallback_on_exit_without_source_or_verified_render(self):
        for fault in ('player_unit.inventory = nil', 'W._cards[2]._clip_text.set_text = function() end'):
            with self.subTest(fault=fault):
                lua = self.replay()
                lua.execute(fault + '''
                    exit_turret()
                    R:update(mgr, 1.12, .06)
                    assert(not W._root:visible() and not R._h5_groups.local_p_w)
                    assert(effective(native_slots[1]:child('ammo_clip')))
                    assert(effective(native_slots[2]:child('ammo_total')))
                    assert(native_slots[1]:child('ammo_clip'):text() == '003')
                    assert(native_slots[2]:child('ammo_total'):text() == '103')
                ''')
