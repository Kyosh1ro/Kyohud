"""Classic Dmg+ through the HUD hooks. No installed game or Lua dump required."""
import unittest

from test_kyodebug_classic import classic


def equip(vm):
    # Small contracts, not game formulas. An ordinary query reads each part
    # twice. Override data and the supplied receiver are observable in the test.
    vm.execute('''
        kh._BUFF_TOGGLE_SET = {damage_increase=true}
        local function class()
            local c = {}; c.__index = c; return c
        end
        NewRaycastWeaponBase, BlackMarketManager, WeaponFactoryManager = class(), class(), class()
        managers.blackmarket = setmetatable({}, BlackMarketManager)
        managers.weapon_factory = setmetatable({}, WeaponFactoryManager)
        parts = {a={type='test'}, b={type='ammo',custom_stats={ignore_damage_upgrades=false}}}
        spec = {default_blueprint={'a'},override={}}
        tweak_data.weapon = {item={categories={'test'}}, factory={model=spec,parts=parts}}
        function equip_base()
            return setmetatable({_name_id='item',_blueprint={'a','b'},_setup={user_unit=player}},
                NewRaycastWeaponBase)
        end
        base = equip_base()
        unit = {base=function() return base end}
        local inventory = {equipped_unit=function() return unit end}
        function player:inventory() return inventory end
        function player:character_damage() end
        function player:movement() return self end
        function NewRaycastWeaponBase:weapon_tweak_data() return tweak_data.weapon.item end
        function NewRaycastWeaponBase:categories() return self:weapon_tweak_data().categories end
        function NewRaycastWeaponBase:is_category() return false end
        function managers.player:get_property(key,d) return trigger or d end
        function managers.player:get_current_state() return {} end
        function managers.player:temporary_upgrade_value(c,k,d)
            if k=='combat_medic_damage_multiplier' then return medic or d end
            return d
        end
        function shown()
            local b = kh._buffs.damage_increase
            return b and b.value_text or '-'
        end
        copies, native, market_reads, factor = 0, 0, 0, 1.2
    ''')
    vm.execute('''
        function deep_clone(data)
            copies=copies+1
            local out={}; for k,v in pairs(data) do out[k]=v end
            return out
        end
    ''', name='@core/lib/utils/coretable.lua')
    vm.execute('''
        function WeaponFactoryManager:get_factory_id_by_weapon_id(name) return 'model' end
        function WeaponFactoryManager:is_part_valid(id) return parts[id]~=nil end
        function WeaponFactoryManager:_part_data(id, model, overrides)
            assert(self:is_part_valid(id))
            local override = overrides and overrides[id] or spec.override[id]
            return deep_clone(override or parts[id])
        end
        function WeaponFactoryManager:_get_override_parts(model, bp) return extra end
        function WeaponFactoryManager:_get_forbidden_parts(model, bp) return {} end
        function WeaponFactoryManager:get_assembled_blueprint(model, bp)
            self:_get_forbidden_parts(model,bp)
            for _,id in ipairs(bp) do self:_part_data(id,model) end
            return bp
        end
        function WeaponFactoryManager:get_ammo_data_from_weapon(model, bp)
            local overrides=self:_get_override_parts(model,bp)
            local stats
            for _,id in ipairs(self:get_assembled_blueprint(model,bp)) do
                stats=self:_part_data(id,model,overrides).custom_stats
            end
            return stats
        end
    ''', name='@lib/managers/weaponfactorymanager.lua')
    vm.execute('''
        function BlackMarketManager:ignore_damage_upgrades(name, bp)
            if bp then
                local f=managers.weapon_factory
                local data=f:get_ammo_data_from_weapon(f:get_factory_id_by_weapon_id(name),bp)
                if data and data.ignore_damage_upgrades~=nil then return data.ignore_damage_upgrades end
            end
            return tweak_data.weapon[name].ignore_damage_upgrades
        end
        function BlackMarketManager:_convert_add_to_mul(v) return v end
        function BlackMarketManager:is_weapon_modified(model, bp) return #bp>1 end
        function BlackMarketManager:damage_multiplier(name, cats, quiet, risk, state, bp)
            market_reads=market_reads+1
            assert(name=='item' and cats[1]=='test' and risk==nil)
            if self:ignore_damage_upgrades(name,bp) then return 1 end
            local mod=self:is_weapon_modified('model',bp) and bonus or 0
            return self:_convert_add_to_mul(factor+mod+(quiet and .1 or 0)+(state and .2 or 0))
                * managers.player:get_property('trigger_happy',1)
        end
    ''', name='@lib/managers/blackmarketmanager')
    vm.execute('''
        function NewRaycastWeaponBase:damage_multiplier()
            native=native+1
            local alt=self._alt_fire_active and self._alt_fire_data
            local state=self._setup.user_unit:movement()._current_state
            return managers.blackmarket:damage_multiplier(self._name_id,self:categories(),
                self._silencer,nil,state,self._blueprint) * (alt and alt.damage_mul or 1)
        end
    ''', name='@lib/units/weapons/newraycastweaponbase.lua')


class DamageViewTests(unittest.TestCase):
    def setUp(self):
        self.vm = classic()
        equip(self.vm)

    def test_live_text_and_copy_budget_with_same_equipment(self):
        counts = self.vm.execute('''
            local tick=Hooks.callbacks.KH_UpdateHUD
            local function step(expected)
                tick(hud,100,.5)
                assert(shown()==expected,shown())
            end
            step('+20%')
            trigger=1.25; step('+50%')
            trigger=1.5; step('+80%')
            trigger=nil; step('+20%')
            parts.b.custom_stats.ignore_damage_upgrades=true; step('-')
            tweak_data.weapon.item.ignore_damage_upgrades=true
            parts.b.custom_stats.ignore_damage_upgrades=false; step('+20%')
            base._blueprint[2]=nil; step('-')
            base._blueprint[2]='b'; step('+20%')
            return market_reads, native, copies
        ''')
        self.assertEqual(counts, (8, 0, 0))

    def test_inheritance_rechecks_each_link_and_keeps_manager_guards_strict(self):
        self.vm.execute('''
            local function derive(parent)
                local c=setmetatable({super=parent},parent);c.__index=c;return c
            end
            local root=NewRaycastWeaponBase
            local child=derive(root)
            local leaf=derive(child)
            setmetatable(base,leaf)
            local function check(expected, reads)
                assert(kh.ReadDamageMultiplier(base)==expected)
                assert(native==reads,native)
            end
            child.damage_multiplier=function() return 1.77 end
            check(1.77,0)
            child.damage_multiplier=nil;check(1.2,0)
            child.damage_multiplier=function() return 1.66 end
            check(1.66,0)
            child.damage_multiplier=nil;leaf.super=root;check(1.2,1)
            leaf.super=child;check(1.2,1)
            local original=root.damage_multiplier
            root.damage_multiplier=function() return 1.55 end
            check(1.55,1)
            root.damage_multiplier=original;check(1.2,1)
            local market=managers.blackmarket
            managers.blackmarket=setmetatable({},derive(BlackMarketManager));check(1.2,2)
            managers.blackmarket=market
            setmetatable(base,{__index=root});check(1.2,3)
            local c=root
            for i=1,8 do c=derive(c) end
            setmetatable(base,c);check(1.2,3)
            setmetatable(base,derive(c));check(1.2,4)
            setmetatable(base,leaf);check(1.2,4)
        ''')

    def test_existing_replacements_do_not_become_a_trusted_baseline(self):
        for path in ('@mods/custom/lib/managers/blackmarketmanager.lua',
                     '@lib/managers/blackmarketmanager.lua'):
            with self.subTest(path=path):
                vm = classic()
                equip(vm)
                vm.execute('''
                    function BlackMarketManager:ignore_damage_upgrades(name, bp)
                        return bp~=nil
                    end
                ''', name=path)
                self.assertEqual(vm.execute('''
                    kh:RefreshCalculatedBuffValues()
                    return shown(),native,market_reads
                '''), ('-', 1, 1))

    def test_replacements_at_each_level_and_restoration(self):
        self.vm.execute('''
            local function check(expected, count)
                kh:RefreshCalculatedBuffValues()
                assert(shown()==expected and native==count,shown()..':'..native)
            end
            check('+20%',0)
            local part=WeaponFactoryManager._part_data
            function WeaponFactoryManager:_part_data(id, model, overrides)
                return {custom_stats={ignore_damage_upgrades=true}}
            end
            check('-',1)
            WeaponFactoryManager._part_data=part
            check('+20%',1)
            managers.blackmarket.damage_multiplier=function() return 1.38 end
            check('+38%',2)
            managers.blackmarket.damage_multiplier=nil
            base.damage_multiplier=function() native=native+1;return 1.45 end
            check('+45%',3)
            base.damage_multiplier=nil
            local clone=deep_clone
            deep_clone=function(o) return clone(o) end
            check('+20%',4)
            deep_clone=clone
            local info=debug.getinfo; debug.getinfo=nil
            check('+20%',5)
            debug.getinfo=info
            check('+20%',5)
            assert(managers.weapon_factory._part_data==part and deep_clone==clone)
        ''')

    def test_overlays_and_nonstandard_parts_use_writable_copies(self):
        self.vm.execute('''
            local original=parts.b
            local ignore={custom_stats={ignore_damage_upgrades=true}}
            spec.override.b=ignore;kh:RefreshCalculatedBuffValues()
            assert(shown()=='-' and copies==2 and native==0)
            spec.override.b=nil;extra={b=ignore};kh:RefreshCalculatedBuffValues()
            assert(shown()=='-' and copies==3 and native==0)
            extra=nil;setmetatable(parts.b,{});kh:RefreshCalculatedBuffValues()
            assert(shown()=='+20%' and copies==5 and native==0)
            assert(parts.b==original and not original.custom_stats.ignore_damage_upgrades)
        ''')

    def test_rendered_transitions_hidden_preview_and_new_heist(self):
        self.vm.execute('''
            local draw, texts=kh._panel.text, {}
            function kh._panel:text(s)
                if s.layer==102 then texts[#texts+1]=s.text
                else assert(s.layer==101 and s.color==Color.black and texts[#texts]==s.text) end
                return draw(self,s)
            end
            local function step(expected, count)
                texts={};Hooks.callbacks.KH_UpdateHUD(hud,100,.5)
                assert(table.concat(texts,'|')==expected,table.concat(texts,'|'))
                assert(market_reads==count and native==0,market_reads)
            end
            step('+20%|Dmg+',1)
            base._silencer=true;player._current_state={};step('+50%|Dmg+',2)
            base._alt_fire_active=true;base._alt_fire_data={damage_mul=1.2};step('+80%|Dmg+',3)
            kh.settings.damage_increase=false;step('',3)
            base=equip_base();factor=1.4;player._current_state=nil;step('',3)
            kh.settings.damage_increase=true;medic=1.1;step('+54%|Dmg+',4)
            kh.settings.enable_buffs=false;step('',4)
            kh.settings.enable_buffs=true;kh._debug_preview_active=true
            kh:RefreshCalculatedBuffValues();assert(market_reads==4)
            kh._debug_preview_active=false
            local saved=unit;unit=nil;medic=nil;step('',4)
            unit=saved;factor=1.25;step('+25%|Dmg+',5)
            factor=1.05;Hooks.callbacks.KH_InitHUD(hud)
            assert(shown()=='-' and market_reads==6 and native==0)
        ''')

    def test_hot_view_does_not_repeat_introspection_or_hold_equipment(self):
        self.vm.execute('''
            local info,dump=debug.getinfo,string.dump
            local checks,inspections=0,0
            debug.getinfo=function(...) checks=checks+1;return info(...) end
            string.dump=function(...) inspections=inspections+1;return dump(...) end
            kh:RefreshCalculatedBuffValues()
            assert(native==0 and checks>0 and inspections>0)
            local first,second=checks,inspections
            base=equip_base();factor=1.6
            kh:RefreshCalculatedBuffValues()
            assert(shown()=='+60%' and checks==first and inspections==second)
            assert(native==0 and market_reads==2)
        ''')
