"""Held Tab: native worn armor and whole-outfit detection, including vanilla peers."""
import os
import re
import unittest
from pathlib import Path

import test_hud_team_tab as board
import test_hud_team_tab_weapons as weapons
from hud_notice_fixture import game_chunks


def native_chunks():
    bm = ('equipped_armor', 'get_armor_icon', '_get_item_icon', 'outfit_string_index', 'unpack_outfit_from_string',
          'get_suspicion_offset_of_peer', 'get_concealment_of_peer', '_get_concealment_from_peer',
          '_get_concealment', '_calculate_suspicion_offset')
    chunks = game_chunks({weapons.BM: ' '.join('BlackMarketManager:' + s for s in bm),
                          weapons.WFM: 'WeaponFactoryManager:get_default_blueprint_by_factory_id',
                          weapons.PEER: 'NetworkPeer:armor_id NetworkPeer:blackmarket_outfit'}, ())
    checkout = Path(os.environ['KYOHUD_PD2_LUA'])
    # The index getter closes over a file-local mapping. The real risk curve is not linear.
    source = (checkout / (weapons.BM + '.lua')).read_text('utf-8-sig')
    index = re.search(r'local BM_STRING_TO_INDEX\s*=\s*\{[^}]+\}', source).group()
    source = (checkout / 'lib/tweak_data/weapontweakdata.lua').read_text('utf-8-sig')
    curve = re.search(r'self\.stats\.concealment\s*=\s*(\{[^}]+\})', source)[1]
    return [(n, index + '\n' + body if n == 'BlackMarketManager:outfit_string_index' else body) for n, body in chunks] + [
        ('tab/detection-curve', 'tab.concealment_curve=' + curve)]


SETUP = '''
    local state=managers.groupai:state()
    function state:whisper_mode() return true end
    function state:get_nr_successful_alarm_pager_bluffs() return 0 end
    tweak_data.player=tweak_data.player or {};tweak_data.player.alarm_pager={bluff_success_chance={1,1,1,1,0}}
    local bm=managers.blackmarket; bm.outfit_string_index=BlackMarketManager.outfit_string_index
    tweak_data.blackmarket=tweak_data.blackmarket or {}; tweak_data.blackmarket.armors={level_1={},level_3={},level_7={}}
    tweak_data.blackmarket.melee_weapons={knife={}}; tweak_data.player=tweak_data.player or {}; tweak_data.player.SUSPICION_OFFSET_LERP=.75
    tweak_data.weapon.stats={concealment=tab.concealment_curve}; tweak_data.screen_colors.ghost_color=Color(255,76,166,255)/255
    bm._defaults={armor='level_1',melee_weapon='knife'}
    function bm:mask_blueprint_from_outfit_string() return {} end
    function bm:cosmetics_from_outfit_string() end
    function managers.weapon_factory:unpack_blueprint_from_string() return {} end
    function bm:calculate_weapon_visibility(w)
        local id=managers.weapon_factory:get_weapon_id_by_factory_id(w.factory_id)
        return assert(({new_m4=28,akm=14,amcar=0,glock_17=1,deagle=1})[id])
    end
    function bm:calculate_armor_visibility(a) assert(tweak_data.blackmarket.armors[a]); return 0 end
    function bm:calculate_melee_weapon_visibility(m) assert(m=='knife'); return 0 end
    tab.team_bonus=0; function bm:team_visibility_modifiers() return tab.team_bonus end
    managers.modifiers={modify_value=function(_,key,value) assert(key=='BlackMarketManager:GetConcealment');return value end}
    tab.risk_reads,tab.armor_icons=0,0
    function bm:get_suspicion_offset_of_peer(p,scale)
        tab.risk_reads=tab.risk_reads+1;return BlackMarketManager.get_suspicion_offset_of_peer(self,p,scale)
    end
    function bm:get_armor_icon(id) tab.armor_icons=tab.armor_icons+1;return BlackMarketManager.get_armor_icon(self,id) end
    function tab.protection(p,armor,primary,secondary)
        tab.loadout(p,primary,secondary);local fields=string.split(p:profile('outfit_string'),' ')
        fields[5],fields[15],fields[16]=armor,'0','knife';p._profile.outfit_string=table.concat(fields,' ')
    end
    tab.me,tab.peer=s.session:local_peer(),s.session:peer(2)
    tab.protection(tab.me,'level_7-level_7-level_7-none-none-default-default','new_m4','glock_17')
    tab.protection(tab.peer,'level_7-level_3-level_1-none-none-default-default','akm','deagle')
    function tab.armor_ink(slot)
        local root=assert(s.full.panel:child('kyohud_team_tab')); local row=root:child('team'):child('row_'..slot)
        local icon,num
        c.walk(row,function(p) if not c.ink(p) then return end
            if p._kind=='bitmap' and p.tab_path and p.tab_path:find('/blackmarket/icons/armors/',1,true) then
                assert(not icon,'duplicate armor');icon=p
            elseif p._kind=='text' and p:name()=='detection' and p:text()~='' then assert(not num);num=p end
        end)
        if not icon then assert(not num,'floating number without armor');return nil end
        local box=c.ink(icon);assert(box[1]>=row:world_x() and box[3]<=row:child('ping'):world_x())
        if not num then return icon.tab_path:match('[^/]+$') end
        local ink=c.ink(num);assert(ink[1]>=box[1] and ink[2]>=box[2] and ink[3]<=box[3] and ink[4]<=box[4] and num:world_layer()>icon:world_layer(),'risk is not over the armor')
        local color=num:color();return icon.tab_path:match('[^/]+$'),num:text(),math.round(color.r*255),math.round(color.g*255),math.round(color.b*255),math.round(color.a*255)
    end
'''


class TeamTabArmorTests(unittest.TestCase):
    def setUp(self):
        # Gate once per test, not once per resolution/subtest when the checkout is absent.
        self.chunks = board.game() + weapons.native_chunks() + native_chunks()

    def scene(self, size):
        vm = board.boot(size, self.chunks, True, None, True)
        board.prepare(vm, 'french')
        vm.globals().wfact = vm.table_from(weapons.IDS)
        vm.execute(weapons.SETUP); vm.execute(SETUP)
        return vm

    def test_stock_outfit_string_paints_local_armor_and_unspawned_peer_loadout(self):
        vm = self.scene(board.SIZES[0])
        writers = {weapons.BM: 'BlackMarketManager:outfit_string BlackMarketManager:_outfit_string_mask '
                               'BlackMarketManager:outfit_string_from_cosmetics',
                   weapons.WFM: 'WeaponFactoryManager:blueprint_to_string'}
        for name, body in game_chunks(writers, ()):
            vm.execute(body, name='@' + name)
        # Feed the exact bytes produced by the game into the peer profile; don't split/rejoin them.
        # Only the sender can read its crafted inventory. The receiving HUD keeps the traps from weapons.SETUP.
        vm.execute('''
            function managers.blackmarket:equipped_mask() return 'dallas' end
            tweak_data.blackmarket.characters={russian={}}
            Global.blackmarket_manager={characters={russian={equipped=true}}}
            local function none() return 'none' end
            local sender=setmetatable({equipped_armor_skin=none, equipped_player_style=none,
                get_suit_variation=none, equipped_glove_id=none, equipped_deployable=function() end,
                visibility_modifiers=function() return 0 end, equipped_grenade=function() return 'frag' end,
                equipped_melee_weapon=function() return 'knife' end}, {__index=BlackMarketManager})
            local function gun(id)
                local f=wfact[id]; tweak_data.weapon.factory[f].uses_parts={'test_part'}
                return {factory_id=f,blueprint={'test_part'}}
            end
            local function publish(peer, worn, primary, secondary)
                local skills=peer:skills(); function managers.skilltree:pack_to_string() return skills end
                function sender:equipped_primary() return gun(primary) end
                function sender:equipped_secondary() return gun(secondary) end
                function sender:equipped_armor(kit,state) return state and worn or 'level_7' end
                peer._profile.outfit_string=sender:outfit_string()
            end
            publish(tab.me,'level_7','new_m4','glock_17'); publish(tab.peer,'level_1','akm','deagle')
            tab.peer._unit=nil; tab.recs[2].unit=nil; tab.original=tab.peer:profile('outfit_string')
        ''', name='@tab/stock_outfit_publisher')
        self.assertEqual(vm.execute('''local b=managers.blackmarket; return tab.original:sub(1,7),
            tab.me:armor_id(true), math.round(b:get_suspicion_offset_of_peer(tab.me,.75)*100),
            tab.peer:armor_id(true), math.round(b:get_suspicion_offset_of_peer(tab.peer,.75)*100)'''),
            (' dallas', 'level_7', 75, 'level_1', 23))
        board.edge(vm, 'press'); self.assertTrue(vm.eval('observe().visible'))
        ink = vm.globals().tab.armor_ink
        self.assertEqual(ink(4), ('level_7','75',255,42,0,255))
        self.assertEqual(ink(2), ('level_1','23',76,166,255,255))
        self.assertEqual(weapons.ids(vm,2), [('akm',1),('deagle',1)])
        # A leading separator is legitimate; an empty field inside the publication still isn't.
        vm.execute("tab.peer._profile.outfit_string=tab.original:gsub(' knife ','  ',1);tab.frame(.26)")
        self.assertEqual(ink(2), 'level_1')
        vm.execute("tab.peer._profile.outfit_string=tab.original:gsub(' nothing ','  ',1);tab.frame(.26)")
        self.assertIsNone(ink(2))
        vm.execute('tab.peer._profile.outfit_string=tab.original;tab.frame(.26)')
        self.assertEqual(ink(2), ('level_1','23',76,166,255,255))

    def test_paints_current_armor_and_native_risk_for_each_human(self):
        for size in board.SIZES:
            with self.subTest(size=size):
                vm = self.scene(size)
                # Neither a husk nor KyoHUD on the other player is required.
                vm.execute('tab.peer._unit=nil; tab.recs[2].unit=nil; tab.packets=0; LuaNetworking={SendToPeer=function() tab.packets=tab.packets+1 end}')
                self.assertEqual(vm.execute('local b=managers.blackmarket;return tab.peer:armor_id(true),'
                                            'math.round(b:get_suspicion_offset_of_peer(tab.me,.75)*100),'
                                            'math.round(b:get_suspicion_offset_of_peer(tab.peer,.75)*100)'), ('level_1',75,23))
                board.edge(vm,'press'); self.assertTrue(vm.eval('observe().visible'))
                self.assertEqual(vm.globals().tab.armor_ink(4), ('level_7','75',255,42,0,255))
                self.assertEqual(vm.globals().tab.armor_ink(2), ('level_1','23',76,166,255,255))
                for slot in (1,3): self.assertIsNone(vm.globals().tab.armor_ink(slot))
                self.assertIn('ARMURE',board.text(vm)); self.assertNotIn('RÉANIMATIONS',board.text(vm))
                counts=vm.execute('return tab.risk_reads,tab.armor_icons,tab.weapon_db')
                vm.execute('for i=1,20 do tab.frame(.016) end;for i=1,4 do tab.frame(.26) end')
                self.assertEqual(vm.execute('return tab.risk_reads,tab.armor_icons,tab.weapon_db'),counts)
                vm.execute("tab.protection(tab.peer,'level_7-level_3-level_1-none-none-default-default','amcar','deagle');tab.frame(.26)")
                self.assertEqual(vm.globals().tab.armor_ink(2), ('level_1','3',76,166,255,255))
                self.assertEqual(vm.eval('tab.armor_icons'),counts[1], 'risk alone must not look up the same image')
                vm.execute("tab.protection(tab.peer,'level_3','new_m4','deagle');tab.frame(.26)")
                self.assertEqual(vm.globals().tab.armor_ink(2), ('level_3','75',255,42,0,255))
                vm.execute("tab.team_bonus=14;tab.frame(1.02)")
                self.assertEqual(vm.globals().tab.armor_ink(2), ('level_3','23',76,166,255,255))
                vm.execute("local p=NetworkPeer:new(2,'New Arrival',0,0,nil);s.session:_register_peer(p);tab.frame(.26)")
                self.assertIsNone(vm.globals().tab.armor_ink(2));self.assertIn('New Arrival',board.text(vm))
                self.assertEqual(vm.eval('tab.packets'),0);vm.globals().check_board(*board.CARDS)
                board.edge(vm,'release'); self.assertFalse(vm.eval('observe().found'))

    def test_partial_outfit_keeps_confirmed_armor_without_guessing_a_risk(self):
        vm = self.scene(board.SIZES[1]); board.edge(vm, 'press')
        ink = vm.globals().tab.armor_ink
        self.assertEqual(ink(2), ('level_1','23',76,166,255,255))
        vm.execute("tab.original=tab.peer:profile('outfit_string'); "
                   "function tab.publish(key,value) local parts=string.split(tab.original,' '); "
                   "parts[managers.blackmarket:outfit_string_index(key)]=value; "
                   "tab.peer._profile.outfit_string=table.concat(parts,' ');tab.frame(.26) end")
        for key in ('primary_blueprint', 'secondary_blueprint', 'melee_weapon', 'concealment_modifier'):
            with self.subTest(key=key):
                vm.globals().tab.publish(key, 'nil')
                self.assertEqual(ink(2), 'level_1', 'do not paint the risk of a substituted default')
                vm.globals().tab.publish(key, '')
                self.assertEqual(ink(2), 'level_1', 'a missing later field does not change the worn armor')
                vm.globals().tab.publish(key, 'knife' if key == 'melee_weapon' else '0')
                self.assertEqual(ink(2), ('level_1','23',76,166,255,255))
        vm.globals().tab.publish('armor', 'unknown_armor'); self.assertIsNone(ink(2))
        vm.globals().check_board(*board.CARDS)

    def test_same_outfit_risk_follows_changed_weapon_definitions(self):
        vm = self.scene(board.SIZES[0]); board.edge(vm, 'press'); ink = vm.globals().tab.armor_ink
        self.assertEqual(ink(2), ('level_1','23',76,166,255,255))
        vm.execute('local d={};for k,v in pairs(tweak_data.upgrades.definitions) do d[k]=v end; '
                   'd.akm={factory_id=wfact.akm,category="weapon",weapon_id="amcar"};tweak_data.upgrades.definitions=d;tab.frame(.26)')
        self.assertEqual(vm.eval('math.round(managers.blackmarket:get_suspicion_offset_of_peer(tab.peer,.75)*100)'), 3)
        self.assertEqual(ink(2), ('level_1','3',76,166,255,255))
        vm.execute('tab.upgrades=managers.upgrades;managers.upgrades=nil;tab.frame(.26)')
        self.assertEqual(ink(2), 'level_1')
        vm.execute('managers.upgrades=tab.upgrades;tab.frame(.26)')
        self.assertEqual(ink(2), ('level_1','3',76,166,255,255))

    def test_missing_armor_texture_hides_the_badge_until_the_icon_recovers(self):
        vm = self.scene(board.SIZES[1]); board.edge(vm, 'press'); ink = vm.globals().tab.armor_ink
        self.assertEqual(ink(2), ('level_1','23',76,166,255,255))
        vm.execute("tab.missing_texture=Idstring('guis/textures/pd2/blackmarket/icons/armors/level_3'):key(); "
                   "tab.protection(tab.peer,'level_3','akm','deagle');tab.frame(.26)")
        self.assertIsNone(ink(2)); self.assertEqual(ink(4), ('level_7','75',255,42,0,255))
        count = vm.eval('tab.armor_icons'); vm.execute('tab.missing_texture=nil;tab.frame(.26)')
        self.assertEqual(vm.eval('tab.armor_icons'), count); self.assertIsNone(ink(2))
        vm.execute('tab.frame(1.02)'); self.assertEqual(ink(2), ('level_3','23',76,166,255,255))

    def test_unpublished_local_outfit_uses_worn_armor_and_native_hud_offset(self):
        vm = self.scene(board.SIZES[0])
        vm.execute('''tab.me._profile.outfit_string=nil
            local b=managers.blackmarket; function b:equipped_deployable() end;function b:forced_armor() end
            Global.blackmarket_manager={armors={level_1={},level_3={},level_7={equipped=true,unlocked=true,owned=true}}}
            function managers.player:current_state() return tab.state end;function managers.player:equipment_slot() end
            tab.state='civilian';tab.settings={hud_offset=.03}
            local u=managers.player:player_unit(); local base=u:base(); function base:suspicion_settings() return tab.settings end
            u.base=function() return base end''')
        board.edge(vm, 'press'); ink = vm.globals().tab.armor_ink
        self.assertEqual(ink(4), ('level_1','3',76,166,255,255))
        vm.execute("tab.state='standard';tab.settings.hud_offset=nil;tab.frame(1.02)")
        self.assertEqual(ink(4), 'level_7', 'known armor remains without a published risk')
        vm.execute('tab.settings.hud_offset=.75;tab.frame(1.02)')
        self.assertEqual(ink(4), ('level_7','75',255,42,0,255)); vm.globals().check_board(*board.CARDS)
