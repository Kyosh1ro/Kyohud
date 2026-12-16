"""Heist Tab weapon rows, ported verbatim from the proven scratch replay.

Independent end-to-end fixture; no installed files or mod code are changed.
The original PAYDAY 2 callbacks come from game_chunks (KYOHUD_PD2_LUA gating);
everything else is the shared Tab board. Stock getters with inventory side
effects (equipped_primary/secondary) are booby-trapped: the real inventory
selection/unit methods must be the only source.
"""
import unittest

import test_hud_team_tab as board
from hud_notice_fixture import game_chunks

BM = 'lib/managers/blackmarketmanager'
INV = 'lib/units/beings/player/playerinventory'
WFM = 'lib/managers/weaponfactorymanager'
UP = 'lib/managers/upgradesmanager'
NPC = 'lib/units/weapons/newnpcraycastweaponbase'
PEER = 'lib/network/base/networkpeer'
HUSK = 'lib/units/beings/player/huskplayermovement'
IDS = {'new_m4': 'wpn_fps_ass_m4', 'akm': 'wpn_fps_ass_akm', 'glock_17': 'wpn_fps_pis_g17',
       'deagle': 'wpn_fps_pis_deagle', 'r870': 'wpn_fps_shot_r870', 'amcar': 'wpn_fps_ass_amcar'}


# Install and count the texture DB before the first HUD frame. Otherwise the
# crew heart's first successful lookup is deferred into the held-Tab window.
ICON_DB = '''
    tab.weapon_db=0
    DB={has=function(_,kind,path)
        tab.weapon_db=tab.weapon_db+1
        if not tab.missing_texture then return true end
        local id=type(path)=='string' and Idstring(path) or path
        return id:key()~=tab.missing_texture
    end}
'''


def native_chunks():
    return [('tab/icon-database', ICON_DB),
            ('tab/weapons-classes', 'BlackMarketManager={};PlayerInventory={};WeaponFactoryManager={};'
            'UpgradesManager={};NewNPCRaycastWeaponBase={};HuskPlayerMovement=HuskPlayerMovement or {};')] + \
        game_chunks({BM: 'BlackMarketManager:get_weapon_icon_path',
                     INV: 'PlayerInventory:unit_by_selection PlayerInventory:available_selections '
                          'PlayerInventory:equipped_selection PlayerInventory:equipped_unit',
                     WFM: 'WeaponFactoryManager:is_factory_id_real_weapon_id '
                          'WeaponFactoryManager:get_weapon_id_by_factory_id',
                     UP: 'UpgradesManager:weapon_upgrade_by_factory_id',
                     NPC: 'NewNPCRaycastWeaponBase:non_npc_name_id',
                     PEER: 'NetworkPeer:unit',
                     HUSK: 'HuskPlayerMovement:current_state_name'}, ())


SETUP = '''
    local oldbm=managers.blackmarket; setmetatable(oldbm,{__index=BlackMarketManager});
    function oldbm:outfit_string_index(k) return ({primary=7,secondary=9,skills=18})[k] end
    managers.weapon_factory=WeaponFactoryManager; managers.upgrades=UpgradesManager
    tweak_data.weapon=tweak_data.weapon or {}; tweak_data.weapon.factory={};tweak_data.upgrades={definitions={}}
    for id,f in pairs(wfact) do
        tweak_data.weapon[id]={name_id='bm_w_'..id,use_data={selection_index=(id=='glock_17' or id=='deagle') and 1 or 2}}
        tweak_data.weapon.factory[f]={};tweak_data.weapon.factory[f..'_npc']={}
        tweak_data.upgrades.definitions[id]={factory_id=f,category='weapon',weapon_id=id}
    end
    tab.weapon_paths,tab.weapon_factories=0,0
    local original=UpgradesManager.weapon_upgrade_by_factory_id
    function UpgradesManager:weapon_upgrade_by_factory_id(factory) tab.weapon_factories=tab.weapon_factories+1;return original(self,factory) end

    function oldbm:get_weapon_icon_path(id,skin) tab.weapon_paths=tab.weapon_paths+1;return BlackMarketManager.get_weapon_icon_path(self,id,skin) end
    function oldbm:equipped_primary() error('unsafe: may acquire/sell a crafted weapon',0) end
    function oldbm:equipped_secondary() error('unsafe: may acquire/sell a crafted weapon',0) end
    local P=getmetatable(panel_double).__index
    local make,change=P.bitmap,P.set_image
    function P:bitmap(cfg) local b=make(self,cfg); b.tab_path=cfg.texture;return b end
    function P:set_image(path,...) self.tab_path=path;return change(self,path,...) end
    function P:texture_width() return 256 end;function P:texture_height() return 128 end
    function tab.loadout(peer,a,b)
        local parts=string.split(peer:profile('outfit_string') or tab.outfit('0'), ' ')
        parts[7]=a and wfact[a] or 'nil';parts[8]='0';parts[9]=b and wfact[b] or 'nil';parts[10]='0'
        peer._profile.outfit_string=table.concat(parts,' ')
    end
    function tab.weapon_source(id,npc)
        local b={_factory_id=wfact[id]..(npc and '_npc' or ''),_name_id=npc and 'm4_crew' or id}
        b.get_name_id=function(self) return self._name_id end
        if npc then b.non_npc_name_id=NewNPCRaycastWeaponBase.non_npc_name_id end
        return {_alive=true,_shown=true,enabled=function() return true end,visible=function(self) return self._shown end,base=function() return b end}
    end
    function tab.inventory(rec,peer,primary,secondary,selected)
        local inv=setmetatable({_available_selections={},_equipped_selection=selected},{__index=PlayerInventory})
        local me=s.session:local_peer()
        local u=peer==me and managers.player:player_unit() or {_alive=true}
        if peer and peer~=me then
            local mov=setmetatable({_state='standard'},{__index=HuskPlayerMovement})
            u.movement=function() return mov end
        end
        u.inventory=function() return inv end
        if primary then inv._available_selections[2]={unit=tab.weapon_source(primary,peer~=me)} end
        if secondary then inv._available_selections[1]={unit=tab.weapon_source(secondary,peer~=me)} end
        rec.unit=u; if peer then peer._unit=u end
        return inv
    end
    local recs=managers.criminals:characters();local me=s.session:local_peer(); local remote=s.session:peer(2)
    tab.loadout(me,'new_m4','glock_17'); tab.loadout(remote,'akm','deagle')
    tab.self_inv=tab.inventory(recs[1],me,'new_m4','glock_17',2)
    tab.peer_inv=tab.inventory(recs[2],remote,'akm','deagle',1)
    tab.bot_inv=tab.inventory(recs[4],nil,'r870',nil,2)
    if s.session:peer(3) then tab.loadout(s.session:peer(3),'amcar',nil) end
    tab.recs=recs; tab.remote_unit=recs[2].unit
    function tab.weapon_ink(row)
        local root=s.full.panel:child('kyohud_team_tab');local out={}
        if root then c.walk(root:child('team'):child('row_'..row),function(n)
            if n._kind=='bitmap' and notice_gui.visible(n) and type(n.tab_path)=='string'
                and n.tab_path:find('/blackmarket/icons/weapons/',1,true) then
                out[#out+1]={id=n.tab_path:match('([^/]+)$'),x=n:world_x(),y=n:world_y(),w=n:w(),h=n:h(),alpha=n:alpha()}
            end
        end) end
        table.sort(out,function(a,b) return a.x<b.x end);return out
    end
'''


def ids(vm, slot):
    return [(q.id, q.alpha) for q in vm.eval(f'tab.weapon_ink({slot})').values()]


class TeamTabWeaponTests(unittest.TestCase):
    def test_throttled_frames_still_detect_resize_but_do_not_resample_crew(self):
        vm = board.boot(board.SIZES[0], board.game() + native_chunks(), True, None, True)
        board.prepare(vm, 'french')
        board.edge(vm, 'press')
        vm.execute('''
            local parent=s.full.panel
            local root=parent:child('kyohud_team_tab')
            assert(root and root:visible())
            local sizes,rows=0,0
            local function size(p) sizes=sizes+1; return p:w(),p:h() end
            root.size,parent.size=size,size
            local data=kyohud.team_tab_data
            local read=data.rows
            function data:rows(...) rows=rows+1; return read(self,...) end
            for i=1,20 do hud._hud_statsscreen:update(i,1/120) end
            assert(root:visible() and rows==0 and sizes==40, rows..'/'..sizes)
            parent:set_w(parent:w()+1)
            hud._hud_statsscreen:update(21,1/120)
            assert(not parent:child('kyohud_team_tab') and rows==0)
        ''')

    def test_stable_hold_reuses_private_rows_and_only_repaints_changes(self):
        vm = board.boot(board.SIZES[0], board.game() + native_chunks(), True, None, True)
        board.prepare(vm, 'french')
        vm.globals().wfact = vm.table_from(IDS)
        vm.execute(SETUP)
        vm.execute('''
            local P=getmetatable(panel_double).__index
            local alpha,write=P.set_alpha,P.set_text
            local d=kyohud.team_tab_data
            local rows,loc=d.rows,managers.localization.text
            calls={alpha=0,labels=0,days=0,rows=0,new=0}
            function P:set_alpha(...)
                if self:name()=='wpri' or self:name()=='wsec' then calls.alpha=calls.alpha+1 end
                return alpha(self,...)
            end
            function P:set_text(...)
                if self:name()=='column_kills' then calls.labels=calls.labels+1 end
                return write(self,...)
            end
            function managers.localization:text(k,...)
                if k=='hud_days_title' then calls.days=calls.days+1 end
                return loc(self,k,...)
            end
            function d:rows(...)
                local list=rows(self,...)
                calls.rows=calls.rows+1
                if list~=calls.list or list[4]~=calls.me then calls.new=calls.new+1 end
                calls.list,calls.me=list,list[4]
                return list
            end
        ''')
        board.edge(vm, 'press')
        vm.execute('''
            assert(observe().visible and calls.rows==1 and calls.days>0)
            calls.alpha,calls.days=0,0 -- exclude the native stats factory and initial paint
            for i=1,20 do hud._hud_statsscreen:update(i,.25) end
            assert(calls.rows==21 and observe().visible)
        ''')
        self.assertEqual(vm.execute('return calls.new,calls.days,calls.labels,calls.alpha'), (1, 0, 1, 0))
        vm.execute('''
            tab.peer_inv._equipped_selection=2
            tab.recs[4].taken=false
            function managers.job:current_stage() return 2 end
            hud._hud_statsscreen:update(21,.25)
            assert(calls.alpha==2 and calls.days==1 and not calls.list[3] and observe().visible)
            tweak_data.skilltree.specializations[18]={name_id='ky_tab_deck_long'}
            tab_strings.ky_tab_deck_long='Super Long Perk Name'
            s.session:local_peer()._profile.outfit_string=tab.outfit('00_12_03_00_00_18_06_00_00_23_06_00_00_16_00-18_9')
            hud._hud_statsscreen:update(22,.25)
            assert(calls.list[4].perk==tab_strings.ky_tab_deck_long and observe().visible)
            assert(calls.labels==1, 'a wider perk column must not re-fit the kills label')
            local provider=kyohud.team_tab_data
            local a,b=provider:rows(hud),provider:rows(hud)
            assert(a~=b and a[4]~=b[4])
        ''')
        self.assertEqual(ids(vm, 2), [('akm', 1), ('deagle', .35)])
        board.edge(vm, 'release')
        vm.execute('local count=calls.rows; tab.frame(.5); assert(not observe().visible and calls.rows==count)')

    def test_weapon_rows_paint_loadouts_swap_slots_and_clear_stale_peers(self):
        chunks = board.game() + native_chunks()
        for size in board.SIZES:
            with self.subTest(size=size):
                vm = board.boot(size, chunks, True, None, True)
                board.prepare(vm, 'french')
                vm.globals().wfact = vm.table_from(IDS)
                vm.execute(SETUP, name='@tab/stock-weapon-fixture')
                self.assertTrue(vm.eval('kyohud.hud.crew._cards[2]._downs_icon:visible()'))
                db_before_open = vm.eval('tab.weapon_db')
                self.assertEqual(
                    vm.execute("return managers.upgrades:weapon_upgrade_by_factory_id(wfact.new_m4).weapon_id, "
                               "tab.peer_inv:equipped_selection(), tab.peer_inv:equipped_unit():base()._factory_id"),
                    ('new_m4', 1, 'wpn_fps_pis_deagle_npc'),
                    'the real upgrade, selection, unit and npc-husk chunks must back the fixture')
                board.edge(vm, 'press')
                self.assertTrue(vm.eval('observe().visible'), 'the custom board must be up while Tab is held')
                self.assertEqual([w for w, a in ids(vm, 4)], ['new_m4', 'glock_17'],
                                 'local primary then secondary must actually be painted in order')
                self.assertEqual([w for w, a in ids(vm, 2)], ['akm', 'deagle'],
                                 'unmodded peer primary then secondary must actually be painted in order')
                self.assertEqual([w for w, a in ids(vm, 3)], ['r870'], 'the armed bot must show its one actual weapon')
                self.assertEqual(ids(vm, 1), [], 'the bot without any inventory must paint nothing')
                self.assertGreater(ids(vm, 4)[0][1], ids(vm, 4)[1][1],
                                   'local equipped primary must be brighter than the stowed secondary')
                self.assertLess(ids(vm, 2)[0][1], ids(vm, 2)[1][1],
                                'remote secondary must be brighter while selection 1 is equipped')
                counters = vm.execute('return tab.weapon_paths, tab.weapon_db')
                self.assertGreater(counters[1], db_before_open, 'initial Tab lookup must be counted')
                self.assertGreater(counters[0], 0, 'initial icons must be resolved through the real icon path lookup')
                vm.execute('tab.self_inv._equipped_selection=1;tab.peer_inv._equipped_selection=2;tab.frame(.26)')
                self.assertLess(ids(vm, 4)[0][1], ids(vm, 4)[1][1], 'local bright/dim must follow the swapped selection')
                self.assertGreater(ids(vm, 2)[0][1], ids(vm, 2)[1][1], 'peer bright/dim must follow the swapped selection')
                vm.execute("tab.newcomer=NetworkPeer:new(2,'New Arrival',0,0,nil); s.session:_register_peer(tab.newcomer); "
                           "tab.newcomer._profile={outfit_string=tab.outfit('0')}; tab.newcomer._rpc={latency=30}; tab.frame(.26)")
                self.assertTrue(vm.eval('tab.recs[2].unit==tab.remote_unit'),
                                'the replaced peer must not mutate the old criminal record unit')
                self.assertTrue(vm.eval("notice_gui.visible(assert(tab.label(s.full.panel:child('kyohud_team_tab')"
                                        ":child('team'):child('row_2'),'New Arrival')))"),
                                'the replacement peer must still be listed, only its weapons cleared')
                self.assertEqual(ids(vm, 2), [], 'replacing peer 2 must clear the stale paint of the old unit')
                self.assertEqual([w for w, a in ids(vm, 4)], ['new_m4', 'glock_17'], 'other rows keep their loadout icons')
                self.assertEqual(vm.execute('return tab.weapon_paths, tab.weapon_db'), counters,
                                 'slot swap and stale peer replacement must not resolve icon paths or re-check the DB')
                board.edge(vm, 'release')
                self.assertFalse(vm.eval('observe().found'), 'the board must fully retire on release')

    def test_responsive_columns_follow_the_deck_label_while_tab_stays_held(self):
        long_deck = 'Maître de l’équipage'
        chunks = board.game() + native_chunks()
        vm = board.boot(board.SIZES[1], chunks, True, None, True)
        board.prepare(vm, 'french')
        vm.globals().wfact = vm.table_from(IDS)
        vm.execute(SETUP, name='@tab/stock-weapon-fixture')
        vm.execute('''function tab.armor_states()
                local team=assert(s.full.panel:child('kyohud_team_tab'):child('team'))
                local states={notice_gui.visible(assert(team:child('column_armor')))}
                assert(not team:child('column_revives'))
                for i=1,4 do states[i+1]=notice_gui.visible(assert(team:child('row_'..i):child('armor'))) end
                return states
            end
            function tab.guns_between(row)
                local r=assert(s.full.panel:child('kyohud_team_tab'):child('team'):child('row_'..row))
                local specials,armor,ping=r:child('specials'),r:child('armor'),r:child('ping')
                local lo,hi=specials:world_x()+specials:w(),armor:world_x()
                assert(hi+armor:w()<=ping:world_x(),'armor overlaps ping')
                local imgs=tab.weapon_ink(row)
                assert(#imgs==2,'both local gun images must be visible, saw '..#imgs)
                local ids={}
                for i,b in ipairs(imgs) do
                    assert(b.x>lo and b.x+b.w<hi,'gun image must stay between specials and armor')
                    if i>1 then assert(b.x>=imgs[i-1].x+imgs[i-1].w,'gun images must not overlap') end
                    ids[i]=b.id
                end
                return ids
            end''', name='@tab/responsive-column-probe')
        vm.execute('s.full.panel:set_w(992)')
        board.edge(vm, 'press')
        self.assertTrue(vm.eval('observe().visible'), 'the custom board must be up while Tab is held')
        board_width = vm.eval("s.full.panel:child('kyohud_team_tab'):child('header'):w()")
        self.assertLessEqual(board_width, 920, 'keep the original margins on the smallest supported workspace')
        self.assertTrue(vm.eval("notice_gui.visible(assert(tab.label(s.full.panel:child('kyohud_team_tab')"
                                ":child('team'):child('row_2'),'Hacker')))"),
                        'the short deck must actually be painted before the swap')
        narrow = float(vm.execute("return s.full.panel:child('kyohud_team_tab'):child('team')"
                                  ":child('row_2'):child('perk'):w()"))
        states = [bool(v) for v in vm.eval('tab.armor_states()').values()]
        self.assertEqual(len(states), 5)
        self.assertTrue(all(states), 'armor must have a header and a slot in each row')
        self.assertEqual([str(v) for v in vm.eval('tab.guns_between(4)').values()], ['new_m4', 'glock_17'],
                         'both local gun images must paint between specials and ping')
        vm.globals().tab_strings.menu_st_spec_25 = long_deck
        vm.execute("tweak_data.skilltree.specializations[25]={name_id='menu_st_spec_25'}; "
                   "local remote=s.session:peer(2); remote._profile.outfit_string=tab.outfit(string.rep('0_',14)..'0-25_9'); "
                   "tab.loadout(remote,'akm','deagle'); tab.frame(.26)")
        self.assertTrue(vm.eval('observe().visible'), 'the deck swap must not retire the held board')
        wide = float(vm.execute("return s.full.panel:child('kyohud_team_tab'):child('team')"
                                ":child('row_2'):child('perk'):w()"))
        self.assertGreater(wide, narrow, 'the long deck label must widen the perk column')
        width, height, font, cell_h = vm.execute("local p=s.full.panel:child('kyohud_team_tab'):child('team'):child('row_2'):child('perk') "
                                                 "local _,_,w,h=p:text_rect() return w,h,p:font_size(),p:h()")
        self.assertGreaterEqual(font, 15, 'the full deck name must remain readable')
        self.assertLessEqual(width, wide + .5); self.assertLessEqual(height, cell_h + .5)
        self.assertGreater(height, font, 'the compact board must actually wrap the full long name')
        self.assertEqual(board_width, vm.eval("s.full.panel:child('kyohud_team_tab'):child('header'):w()"))
        self.assertEqual(vm.execute("return s.full.panel:child('kyohud_team_tab'):child('team')"
                                    ":child('row_2'):child('perk'):text()"), long_deck)
        self.assertTrue(all(vm.eval('tab.armor_states()').values()), 'long deck must not displace armor')
        self.assertEqual([str(v) for v in vm.eval('tab.guns_between(4)').values()], ['new_m4', 'glock_17'],
                         'the widened perk must not push the gun images out of specials..ping')
        vm.execute("local remote=s.session:peer(2); remote._profile.outfit_string="
                   "tab.outfit('21_13_06_00_08_00_12_00_00_00_22_01_09_23_00-21_9'); "
                   "tab.loadout(remote,'akm','deagle'); tab.frame(.26)")
        self.assertTrue(vm.eval('observe().visible'), 'the restored deck must not retire the held board')
        self.assertEqual(vm.execute("return s.full.panel:child('kyohud_team_tab'):child('team')"
                                    ":child('row_2'):child('perk'):text()"), 'Hacker')
        self.assertTrue(all(vm.eval('tab.armor_states()').values()))
        self.assertEqual(narrow, vm.eval("s.full.panel:child('kyohud_team_tab'):child('team'):child('row_2'):child('perk'):w()"))
        self.assertEqual([str(v) for v in vm.eval('tab.guns_between(4)').values()], ['new_m4', 'glock_17'],
                         'the restored columns must keep the gun images between specials and ping')
        board.edge(vm, 'release')
        self.assertFalse(vm.eval('observe().found'), 'the board must fully retire on release')


if __name__ == '__main__':
    unittest.main()
