"""Local projectile ammo: PlayerStandard publications -> registered hooks -> both HUD cards."""
import unittest

from test_hud_weapons_integration import _lua_with_weapons_runtime
from test_hud_weapons_turret import NATIVE_HUD


# Portable native doubles: only the ammo-changing branches, not ballistics,
# animation lengths or a second implementation of KyoHUD's reserve calculation.
NATIVE_ACTIONS = r'''
    -- Unlike the two void HUD relays, equip_selection returns the native result.
    local function pack(...) return {n=select('#', ...), ...} end
    function Hooks:PostHook(class, method, id, callback)
        local original = assert(class[method])
        class[method] = function(...)
            local result = pack(original(...))
            callback(...)
            return unpack(result, 1, result.n)
        end
    end
    function RaycastWeaponBase:selection_index() return self._tweak.use_data.selection_index end
    function RaycastWeaponBase:start_shooting_allowed() return self._can_fire ~= false end
    function RaycastWeaponBase:fire()
        local a = self._ammo_info
        if a.current_clip == 0 then return end
        a.current_clip = a.current_clip - 1
        a.total = a.total - 1
        return {}
    end
    function RaycastWeaponBase:trigger_pressed()
        if self:start_shooting_allowed() then return self:fire() end
    end
    function RaycastWeaponBase:start_reload() self._reload_ammo_base = self:ammo_base() end
    function RaycastWeaponBase:on_reload()
        local a = self._reload_ammo_base._ammo_info
        a.current_clip = math.min(a.max_clip, a.total)
        self._reload_ammo_base = nil
    end

    BowWeaponBase = setmetatable({}, {__index=RaycastWeaponBase})
    BowWeaponBase.__index = BowWeaponBase
    function BowWeaponBase:trigger_held()
        if not self._charging and not self._cancelled then self._charging = true end
    end
    function BowWeaponBase:steelsight_pressed()
        if self._charging then self._cancelled = true end
    end
    function BowWeaponBase:trigger_released()
        local fired
        if self._charging and not self._cancelled and self:start_shooting_allowed() then
            fired = self:fire()
        end
        self._charging, self._cancelled = nil, nil
        return fired
    end
    CrossbowWeaponBase = setmetatable({}, {__index=RaycastWeaponBase})
    CrossbowWeaponBase.__index = CrossbowWeaponBase
    function CrossbowWeaponBase:should_reload_immediately() return true end

    function publish(base) managers.hud:set_ammo_amount(base:selection_index(), base:ammo_info()) end
    function after_trigger(fired)
        -- PlayerStandard:_check_action_primary_attack: no publication unless fired.
        if fired then publish(inventory:equipped_unit():base()) end
        return fired
    end
    function finish_reload()
        local base = inventory:equipped_unit():base()
        base:on_reload()
        publish(base) -- PlayerStandard:_update_reload_timers, not reload entry
    end
    function PlayerInventory:unequip_selection() self:_native_set_equipped(nil) end
    function PlayerInventory:equip_selection(index, instant)
        if index == self:equipped_selection() or not self:available_selections()[index] then return false end
        if self:equipped_unit() then self:unequip_selection(nil, instant) end
        self:_native_set_equipped(index)
        -- The equip listener selects first, then republishes BOTH absolute tuples.
        managers.hud:set_weapon_selected_by_inventory_index(index)
        for _, data in pairs(self:available_selections()) do publish(data.unit:base()) end
        return true
    end
'''

SETUP = r'''
    mgr, R, W = managers.hud, kyohud.hud.runtime, kyohud.hud.weapons
    managers.player.current_state = function() return 'standard' end
    inventory._unit = player_unit
    local function install(index, id, class, total, maximum)
        local unit, base = make_weapon(id)
        setmetatable(base, class)
        base._tweak.use_data = {selection_index=index}
        base:_native_set_ammo(1, 1, total, maximum)
        inventory:_native_set_slot(index, unit)
        return base
    end
    crossbow = install(1, 'hunter', CrossbowWeaponBase, 2, 25)
    bow = install(2, 'plainsrider', BowWeaponBase, 8, 50)
    bow._no_reload = false -- BowWeaponBase:init; clip is NOT generally tied to total.
    assert(inventory:equip_selection(2, false))
    kyohud.settings.enable_hud_foundation = true
    kyohud.settings.enable_weapons = true
    R:mount(mgr)
    R:update(mgr, 1, .05) -- prime the ordinary 0.5 s rescue poll

    publications = 0
    local original = mgr.set_ammo_amount
    function mgr:set_ammo_amount(...)
        publications = publications + 1
        return original(self, ...)
    end
    local function visible(p)
        assert(alive(p))
        while p do
            if not p:visible() or p:alpha() <= 0 then return false end
            p = p:parent()
        end
        return true
    end
    function card(i)
        local c = W._cards[i]
        assert(visible(c._clip_text) and visible(c._reserve_text), 'invisible card counters: '..i)
        return c._clip_text:text(), c._reserve_text:text(), visible(c._mode_text)
    end
    function native(i)
        local clip, total = native_slots[i]:child('ammo_clip'), native_slots[i]:child('ammo_total')
        return clip:text(), total:text(), visible(clip), visible(total)
    end
'''


class BowCrossbowAmmoTests(unittest.TestCase):
    def setUp(self):
        self.lua, _, _ = _lua_with_weapons_runtime(NATIVE_HUD + NATIVE_ACTIONS)
        self.lua.execute(SETUP)
        self.g = self.lua.globals()
        self.t = 1.0
        self.assert_cards(2, ('1', '1'), ('1', '7'))
        self.assertEqual(self.g.native(1), ('001', '002', False, False))
        self.assertEqual(self.g.native(2), ('001', '008', False, False))

    def assert_cards(self, selected, secondary, primary):
        for i, counts in enumerate((secondary, primary), 1):
            self.assertEqual(self.g.card(i), (*(v.zfill(3) if v.isdigit() else v for v in counts), i == selected), f'weapon card {i}')

    def first_presentation(self, selected, secondary, primary):
        # Only the owning runtime gets a frame; never repair the sample via refresh().
        for dt, eligible in ((.01, False), (.05, True)):
            self.t += dt
            self.g.R.update(self.g.R, self.g.mgr, self.t, dt)
            self.assertEqual(self.g.W._update_ran_now, eligible)
            self.assertEqual(self.g.W._last_poll, 1, 'rescue poll obscured the publication')
        self.assert_cards(selected, secondary, primary)

    def test_bow_draw_cancel_release_then_accepted_shot_and_reload(self):
        self.lua.execute('bow:trigger_held(); assert(bow._charging and not bow._cancelled)')
        self.first_presentation(2, ('1', '1'), ('1', '7'))
        self.lua.execute('bow:steelsight_pressed(); assert(bow._cancelled)')
        self.assertIsNone(self.lua.eval('after_trigger(bow:trigger_released())'))
        self.assertEqual(self.g.publications, 0)
        self.assertEqual(self.lua.eval('bow:ammo_info()'), (1, 1, 8, 50))
        self.first_presentation(2, ('1', '1'), ('1', '7'))

        self.lua.execute('bow:trigger_held(); assert(after_trigger(bow:trigger_released()))')
        self.assertEqual(self.g.publications, 1)
        self.assertEqual(self.g.native(2)[:2], ('000', '007'))  # absolute native tuple
        self.first_presentation(2, ('1', '1'), ('0', '7'))
        self.lua.execute('bow:start_reload(); finish_reload()')
        self.assertEqual(self.g.native(2)[:2], ('001', '007'))
        self.first_presentation(2, ('1', '1'), ('1', '6'))
        self.lua.execute('inventory:equip_selection(1, false)')
        self.first_presentation(1, ('1', '1'), ('1', '6'))
        self.lua.execute('inventory:equip_selection(2, false)')
        self.first_presentation(2, ('1', '1'), ('1', '6'))

    def test_crossbow_empty_clip_reload_and_round_trip_keep_last_bolt(self):
        self.lua.execute('inventory:equip_selection(1, false)')
        self.first_presentation(1, ('1', '1'), ('1', '7'))
        self.lua.execute('crossbow._can_fire = false')
        self.assertIsNone(self.lua.eval('after_trigger(crossbow:trigger_pressed())'))
        self.assertEqual(self.g.publications, 2)  # equip listener only
        self.first_presentation(1, ('1', '1'), ('1', '7'))
        self.lua.execute('crossbow._can_fire = true; assert(after_trigger(crossbow:trigger_pressed()))')
        self.assertEqual(self.g.native(1)[:2], ('000', '001'))
        self.first_presentation(1, ('0', '1'), ('1', '7'))
        # PlayerStandard's empty-clip single-fire branch requests a reload without a new press.
        self.lua.execute('if crossbow:should_reload_immediately() then crossbow:start_reload() end')
        self.assertEqual(self.g.publications, 3)  # starting is not completing
        self.first_presentation(1, ('0', '1'), ('1', '7'))
        self.g.finish_reload()
        self.assertEqual(self.g.native(1)[:2], ('001', '001'))
        self.first_presentation(1, ('1', '0'), ('1', '7'))
        self.lua.execute('inventory:equip_selection(2, false)')
        self.first_presentation(2, ('1', '0'), ('1', '7'))
        self.lua.execute('inventory:equip_selection(1, false)')
        self.first_presentation(1, ('1', '0'), ('1', '7'))
        self.lua.execute('assert(after_trigger(crossbow:trigger_pressed()))')
        self.first_presentation(1, ('0', '0'), ('1', '7'))

    def check_native_fallback(self, i, base, other, secondary, primary, native_total):
        # The other weapon can still publish. Do not feed nil to the native setter.
        base.ammo_info = self.lua.eval('function() return nil end')
        self.g.publish(other)
        self.first_presentation(2, secondary, primary)
        self.assertEqual(self.g.native(i), ('001', native_total, True, True))
        base.ammo_info = None  # restore the inherited getter
        self.g.publish(base)
        self.first_presentation(2, ('1', '1'), ('1', '7'))
        self.assertEqual(self.g.native(i), ('001', native_total, False, False))

    def test_unavailable_bow_ammo_yields_native_then_recovers(self):
        self.check_native_fallback(2, self.g.bow, self.g.crossbow, ('1', '1'), ('--', '--'), '008')

    def test_unavailable_crossbow_ammo_yields_native_then_recovers(self):
        self.check_native_fallback(1, self.g.crossbow, self.g.bow, ('--', '--'), ('1', '7'), '002')
