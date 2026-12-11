"""Portable coverage for live team statistics, including peer identity and missing data."""
import json
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime
from test_hud_crew import STUBS, ROSTER_SETUP
from test_hud_alerts_integration import _lua_with_options

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'lua/hud/team_tab_data.lua'
SETUP = '''
clock=10; Application={time=function() return clock end}
kyohud.settings={enable_team_tab=true}; IS_VR=false
tweak_data.chat_colors={Color(.2,.8,.2),Color(.3,.5,1),Color(1,.5,.1),Color(.7,.3,.2),Color(.7,.7,.7)}
hud=managers.hud; s=managers.network:session(); me=s:local_peer(); peer=s:peer(2)
local Peer=getmetatable(peer)
function Peer:ip_verified() return true end
function Peer:synched() return true end
function Peer:synced_mods() return self.mods or {} end
peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
managers.statistics={_global={session={revives={npc_count=3,player_count=4}}},
    session_total_kills=function() return 35 end,session_total_specials_kills=function() return 0 end}
wire={}; LuaNetworking={AddReceiveHook=function(_,id,key,f) wire[id]=f end,
    SendToPeer=function(_,id,msg,payload) sent[#sent+1]={id,msg,payload} end}; sent={}
'''


class TeamTabDataTests(unittest.TestCase):
    def vm(self):
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.execute(STUBS + ROSTER_SETUP + SETUP)
        self.assertTrue(DATA.is_file(), 'missing live heist roster provider')
        vm.globals().data = vm.execute(DATA.read_text('utf-8-sig'), name='@lua/hud/team_tab_data.lua')
        vm.execute('data:open(hud)')
        return vm

    def test_native_slot_order_local_zero_and_unavailable_bot(self):
        vm = self.vm()
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[1].name,r[2].name,r[3].name,r[4].name'),
                         ('Dallas','AlPhA','Hoxton','LocalHost'))
        self.assertEqual(vm.execute('local r=data:rows(hud);return r[4].kills,r[4].specials,r[4].revives,r[1].kills,r[2].kills'),
                         (35,0,7,None,None))
        vm.execute('managers.statistics._global.session.revives.npc_count=nil; managers.criminals:characters()[2].taken=false')
        self.assertEqual(vm.execute('local r=data:rows(hud);return r[4].revives,r[2]'),(None,None))

    def test_remote_self_report_only_for_matching_request_and_current_occupant(self):
        vm = self.vm()
        vm.execute('data:rows(hud); assert(#sent==1 and sent[1][1]==2); msg=sent[1][2]; seq=assert(sent[1][3]:match("^Q:(%d+)$"))')
        for packet, sender in [('R:9999:18:2:0',2),('R:%s:18:x:0',2),('R:%s:18:2:0',3)]:
            vm.globals().template,vm.globals().sender=packet,sender
            vm.execute('wire[msg](template:format(seq),sender)')
            self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))
        vm.execute('wire[msg]("R:"..seq..":18:2:0",2)')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2]; return r.kills,r.specials,r.revives'),(18,2,0))
        vm.execute('local newcomer=getmetatable(peer):new(2,"Replacement",0,0,nil); s:_register_peer(newcomer)')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2];return r.name,r.kills,#sent'),('Replacement',None,1))
        vm.execute('data:close(hud); wire[msg]("R:"..seq..":51:7:2",2)')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))

    def test_missing_deck_translation_retries_only_the_label_at_one_second(self):
        vm = self.vm()
        vm.execute('''peer.mods={}; token=string.rep('0_',14)..'0-2_9'; translations,reads,decodes=0,0,0
            function peer:profile(k) if k=='outfit_string' then return 'outfit:'..token end end
            function peer:skills() reads=reads+1; return token end
            managers.skilltree={unpack_from_string=function(_,raw)
                assert(raw==token); decodes=decodes+1; local pts={}; for i=1,15 do pts[i]='0' end; return {skills=pts} end}
            tweak_data.skilltree={specializations={[2]={name_id='late_deck'}}}
            local original=managers.localization.text
            function managers.localization:text(k,...)
                if k~='late_deck' then return original(self,k,...) end
                translations=translations+1; return ready and 'Muscle' or 'ERROR: late_deck'
            end''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].perk'))
        vm.execute('ready=true; clock=10.25')
        self.assertIsNone(vm.eval('data:rows(hud)[2].perk'))
        self.assertEqual(vm.execute('return translations,reads,decodes'),(1,1,1))
        vm.execute('clock=11'); self.assertEqual(vm.eval('data:rows(hud)[2].perk'),'Muscle')
        self.assertEqual(vm.execute('return translations,reads,decodes'),(2,1,1))
        vm.execute("token=string.rep('9',129); data:rows(hud); clock=15; data:rows(hud)")
        self.assertIsNone(vm.eval('data:rows(hud)[2].perk'))
        self.assertEqual(vm.execute('return translations,reads,decodes,#sent'),(2,2,1,0))

    def test_unmodded_remote_native_skills_perk_ping_and_zero_packets(self):
        vm = self.vm()
        vm.execute('''
            peer.mods = {}
            local token = '21_13_6_0_8_0_12_0_0_0_22_1_9_23_0-2_9'
            function peer:profile(key)
                if key == 'outfit_string' then return string.rep('x ',17)..token..' none none' end
            end
            function peer:skills() return token end
            function peer:qos() return {ping = 74.9} end
            managers.skilltree = {unpack_from_string = function(self, raw)
                assert(raw==token)
                return {skills={'21','13','6','0','8','0','12','0','0','0','22','1','9','23','0'},
                    specializations={'2','9'}}
            end}
            tweak_data.skilltree = {specializations = {[2] = {name_id = 'tab_test_muscle'}}}
            local base_text = managers.localization.text
            function managers.localization:text(key, macros)
                if key == 'tab_test_muscle' then return 'Muscle' end
                return base_text(self, key, macros)
            end
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2]; return r.skills'),
                         'M:21 13 06  E:00 08 00  T:12 00 00  G:00 22 01  F:09 23 00')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2]; return r.perk'), 'Muscle')
        self.assertEqual(vm.execute('local r=data:rows(hud)[2]; return r.ping'), 74)
        self.assertEqual(vm.execute('local r=data:rows(hud)[4]; return r.ping'), 0)
        for slot in (1, 3):
            self.assertIsNone(vm.eval(f'data:rows(hud)[{slot}].perk'))
            self.assertIsNone(vm.eval(f'data:rows(hud)[{slot}].ping'))
            self.assertIsNone(vm.eval(f'data:rows(hud)[{slot}].skills'))
        self.assertEqual(vm.eval('#sent'), 0)

    def test_native_weapon_ids_before_spawn_for_local_and_unmodded_remote(self):
        """Before spawn (nil units) each human row resolves its own weapon ids
        from the raw outfit string via the native outfit_string_index
        fields (primary 7, secondary 9), mapped through
        weapon_upgrade_by_factory_id and confirmed in tweak_data.weapon:
        local new_m4/glock_17, remote amcar/serbu. Changing the remote raw
        outfit changes only its own primary id; the local row never
        follows it; missing weapon fields stay nil; no active_weapon
        leaks pre-spawn; the equipped blackmarket getters are never
        called and an unmodded peer is never queried."""
        vm = self.vm()
        self.assertIsNone(vm.eval('managers.criminals:characters()[1].unit'),
            'fixture must stay before spawn, no weapon may come from a unit')
        self.assertIsNone(vm.eval('managers.criminals:characters()[2].unit'),
            'fixture must stay before spawn, no weapon may come from a unit')
        vm.execute(r'''
            peer.mods={}; sent={}; unsafe_gets=0
            local outfit_string_index={primary=7,secondary=9,skills=18}
            managers.blackmarket={outfit_string_index=function(_,category)
                    return outfit_string_index[category]
                end,
                equipped_primary=function() unsafe_gets=unsafe_gets+1 end,
                equipped_secondary=function() unsafe_gets=unsafe_gets+1 end}
            local stock={wpn_fps_ass_m4='new_m4',wpn_fps_pis_g17='glock_17',
                wpn_fps_ass_amcar='amcar',wpn_fps_shot_serbu='serbu'}
            managers.upgrades={weapon_upgrade_by_factory_id=function(_,factory_id)
                local wid=stock[factory_id]
                return wid and {category='weapon',factory_id=factory_id,weapon_id=wid} or nil
            end}
            tweak_data.weapon={
                factory={wpn_fps_ass_m4={},wpn_fps_pis_g17={},wpn_fps_ass_amcar={},wpn_fps_shot_serbu={}},
                new_m4={name_id='bm_w_m4',use_data={selection_index=2}},
                glock_17={name_id='bm_w_g17',use_data={selection_index=1}},
                amcar={name_id='bm_w_amcar',use_data={selection_index=2}},
                serbu={name_id='bm_w_serbu',use_data={selection_index=1}}}
            function outfit(primary,secondary)
                return table.concat({'x','x','x','x','x','x',primary,'0',secondary,'0',
                    'x','x','x','x','x','x','x',
                    '00_00_00_00_00_00_00_00_00_00_00_00_00_00_00-2_9','nil-1-0','nil-1-0'},' ')
            end
            local_outfit=outfit('wpn_fps_ass_m4','wpn_fps_pis_g17')
            remote_outfit=outfit('wpn_fps_ass_amcar','wpn_fps_shot_serbu')
            function me:profile(k) if k=='outfit_string' then return local_outfit end end
            function peer:profile(k) if k=='outfit_string' then return remote_outfit end end
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[4].primary_weapon,r[4].secondary_weapon'),
                         ('new_m4', 'glock_17'),
            'the local row must carry its own confirmed stock loadout ids')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[2].primary_weapon,r[2].secondary_weapon'),
                         ('amcar', 'serbu'),
            'the unmodded remote row must carry the ids of its own raw outfit')
        self.assertIsNone(vm.eval('data:rows(hud)[4].active_weapon'),
            'no active weapon may be reported pre-spawn')
        self.assertIsNone(vm.eval('data:rows(hud)[2].active_weapon'),
            'no active weapon may be reported pre-spawn')
        for slot in (1, 3):
            self.assertIsNone(vm.eval(f'data:rows(hud)[{slot}].primary_weapon'),
                'bots must not inherit the local loadout')
            self.assertIsNone(vm.eval(f'data:rows(hud)[{slot}].secondary_weapon'),
                'bots must not inherit the local loadout')
        self.assertEqual(vm.eval('#sent'), 0,
            'no request may be sent to an unmodded peer')
        vm.execute("remote_outfit=outfit('wpn_fps_ass_m4','wpn_fps_shot_serbu')")
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[2].primary_weapon,r[2].secondary_weapon'),
                         ('new_m4', 'serbu'),
            'changing the remote raw outfit must change only its own primary id')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[4].primary_weapon,r[4].secondary_weapon'),
                         ('new_m4', 'glock_17'),
            'the local row must not follow the remote outfit')
        vm.execute("remote_outfit=outfit('nil','nil')")
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[2].primary_weapon,r[2].secondary_weapon'),
                         (None, None),
            'missing weapon fields must stay nil, never the AMCAR/G17 defaults')
        vm.execute("remote_outfit=outfit('wpn_fps_shot_r870','wpn_fps_shot_serbu')")
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[2].primary_weapon,r[2].secondary_weapon'),
                         (None, 'serbu'),
            'a genuine unsupported factory must not leak an id')
        vm.execute('managers.criminals:characters()[2].taken=false')
        self.assertIsNone(vm.eval('data:rows(hud)[2]'),
            'losing the slot must clear the remote row and its weapon ids')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[4].primary_weapon,r[4].secondary_weapon'),
                         ('new_m4', 'glock_17'),
            'the local row must survive losing the remote slot')
        self.assertEqual(vm.eval('#sent'), 0,
            'still no request may be sent to an unmodded peer')
        self.assertEqual(vm.eval('unsafe_gets'), 0,
            'the equipped blackmarket getters must never be called')

    def test_outfit_read_before_upgrades_manager_resolves_when_it_arrives(self):
        """A peer whose unchanged published outfit is read before
        managers.upgrades exists must resolve through the live
        weapon_upgrade_by_factory_id lookup once the manager arrives
        (primary 7 = wpn_fps_ass_m4, literal nil secondary 9 stays nil),
        follow a later definitions change to amcar instead of a stale
        new_m4, and never report an active weapon pre-spawn nor send a
        request to the unmodded peer."""
        vm = self.vm()
        vm.execute(r'''
            peer.mods={}; sent={}
            managers.blackmarket={outfit_string_index=function(_,category)
                return ({primary=7,secondary=9,skills=18})[category] end}
            tweak_data.weapon={
                new_m4={name_id='bm_w_m4',use_data={selection_index=2}},
                amcar={name_id='bm_w_amcar',use_data={selection_index=2}}}
            function peer:profile(k)
                if k=='outfit_string' then return 'x x x x x x wpn_fps_ass_m4 0 nil' end
            end
        ''')
        self.assertIsNone(vm.eval('data:rows(hud)[2].primary_weapon'))
        self.assertIsNone(vm.eval('data:rows(hud)[2].active_weapon'))
        vm.execute(r'''
            tweak_data.upgrades={definitions={
                wpn_fps_ass_m4={category='weapon',factory_id='wpn_fps_ass_m4',weapon_id='new_m4'}}}
            managers.upgrades={weapon_upgrade_by_factory_id=function(self,factory)
                local d=tweak_data.upgrades.definitions[factory]
                return type(d)=='table' and d or nil
            end}
        ''')
        self.assertEqual(vm.eval('data:rows(hud)[2].primary_weapon'), 'new_m4',
            'RED: an unchanged outfit must resolve once the upgrades manager arrives')
        self.assertIsNone(vm.eval('data:rows(hud)[2].active_weapon'))
        vm.execute("tweak_data.upgrades.definitions={"
                   "wpn_fps_ass_m4={category='weapon',factory_id='wpn_fps_ass_m4',weapon_id='amcar'}}")
        self.assertEqual(vm.eval('data:rows(hud)[2].primary_weapon'), 'amcar',
            'RED: the row must follow the live definitions, not a stale new_m4')
        self.assertIsNone(vm.eval('data:rows(hud)[2].active_weapon'))
        self.assertEqual(vm.eval('#sent'), 0,
            'RED: no request may reach an unmodded peer')

    def test_query_cooldown_disable_and_heist_reset(self):
        vm = self.vm()
        vm.execute('data:rows(hud); msg=sent[1][2]; sent={}; wire[msg]("Q:75",2); wire[msg]("Q:76",2)')
        self.assertEqual(vm.eval('#sent'),1)
        self.assertEqual(vm.eval('sent[1][3]'),'R:75:35:0:7')
        vm.execute('data:close(hud); clock=30; kyohud.settings.enable_team_tab=false; wire[msg]("Q:79",2)')
        self.assertEqual(vm.eval('#sent'),1)
        vm.execute('kyohud.settings.enable_team_tab=true; data:open(hud); data:rows(hud); seq=sent[#sent][3]:match("^Q:(%d+)$"); '
                   'wire[msg]("R:"..seq..":21:2:0",2); assert(data:rows(hud)[2].kills==21); '
                   'managers.statistics._global.session={revives={player_count=0,npc_count=0}}')
        self.assertIsNone(vm.eval('data:rows(hud)[2].kills'))

    def test_menu_and_translations_ship_without_score_column(self):
        menu=json.loads((ROOT/'menu/menu.json').read_text('utf-8-sig'))
        by_key=[item for item in menu['items'] if item.get('value')=='enable_team_tab']
        self.assertEqual(len(by_key),1); self.assertIs(by_key[0]['default_value'],False)
        for loc in ('english','french'):
            strings=json.loads((ROOT/'loc'/f'{loc}.json').read_text('utf-8-sig'))
            for k in (by_key[0]['title'],by_key[0]['description'],'ky_tab_team','ky_tab_player','ky_tab_kills','ky_tab_specials','ky_hud_player_armor','ky_tab_weapons'):
                self.assertTrue(strings[k].strip())
            self.assertNotIn('ky_tab_revives', strings)

    def test_menu_callback_roundtrips_both_values_independent_of_foundation(self):
        vm, ok = _lua_with_options()
        self.assertTrue(ok)
        self.assertIs(vm.eval('kyohud.settings.enable_team_tab'), False)
        menu = json.loads((ROOT/'menu/menu.json').read_text('utf-8-sig'))
        item = next(item for item in menu['items'] if item.get('value') == 'enable_team_tab')
        self.assertNotIn('enabled_by', item)
        vm.globals().cb = item['callback']
        for value in (True, False):
            vm.globals().value = value
            vm.execute('kyohud.settings.enable_hud_foundation=false; '
                       'MenuCallbackHandler[cb](nil,{value=function() return value and "on" or "off" end}); '
                        'kyohud.settings.enable_team_tab=not value; kyohud.Load()')
            self.assertIs(vm.eval('kyohud.settings.enable_team_tab'), value)

    def test_self_resolved_at_player_panel_when_native_panel_id_missing(self):
        """Native add_mugshot_by_unit can return before assigning the local
        record's data.panel_id while CriminalsManager already registered a
        taken human record with rec.peer_id == me:id(); the real
        HUDManager.PLAYER_PANEL is 4. The roster must then show self exactly
        once at the actual local slot with the native local kills, specials,
        revives and 0 ms, keep the other real rows in place, never send a
        request addressed to self and never promote a bot or remote with an
        unknown slot into the free local slot. A legitimately missing local
        record must leave the local slot absent."""
        vm = self.vm()
        self.assertEqual(vm.eval('HUDManager.PLAYER_PANEL'), 4)
        vm.execute(r'''
            me=managers.network:session():local_peer(); my_id=me:id()
            scan_self=function(rows)
                local n,slot=0,nil
                for i=1,4 do
                    if rows[i] and rows[i].name==me:name() then n=n+1; slot=i end
                end
                return n,slot
            end
            has_named=function(rows,wanted)
                for i=1,4 do
                    if rows[i] and rows[i].name==wanted then return true end
                end
                return false
            end
            sent_hits_self=function()
                for _,entry in ipairs(sent) do
                    if entry[1]==my_id then return true end
                end
                return false
            end
            -- Host topology: the local record was registered taken and human
            -- (peer_id == me:id()) but add_mugshot_by_unit returned before
            -- assigning data.panel_id; a bot is stuck without a slot too.
            managers.criminals:characters()[1].data.panel_id=nil
            managers.criminals:_set_character(5,{name='jowi',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=nil}})
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[1].name,r[2].name,r[3].name'),
                         ('Dallas','AlPhA','Hoxton'))
        self.assertEqual(vm.execute('return scan_self(data:rows(hud))'), (1, 4),
            'RED: self must appear exactly once at the actual local slot despite the missing native panel_id')
        self.assertEqual(vm.eval('data:rows(hud)[4].name'), 'LocalHost')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[4].kills,r[4].specials,r[4].revives,r[4].ping'),
                         (35, 0, 7, 0),
            'RED: the self row must carry native local kills/specials/revives and 0 ms')
        self.assertIs(vm.eval('data:rows(hud)[4].ai'), False)
        self.assertFalse(vm.eval('has_named(data:rows(hud),"jowi")'),
            'RED: a bot with an unknown slot must not be promoted into the local slot')
        self.assertEqual(vm.execute('return sent_hits_self(), #sent'), (False, 1),
            'RED: no request may ever be addressed to self')
        self.assertEqual(vm.eval('sent[1][1]'), 2)

        vm.execute(r'''
            -- Solo with bots: no remote peer remains registered.
            sent={}
            managers.network:session()._peers[2]=nil
            local c=managers.criminals
            c:_set_character(1,{name='american',taken=true,unit=nil,peer_id=1,data={ai=false,panel_id=nil}})
            c:_set_character(2,{name='russian',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=1}})
            c:_set_character(3,{name='german',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=2}})
            c:_set_character(4,{name='spanish',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=3}})
            c:_set_character(5,{name='jowi',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=nil}})
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[1].name,r[2].name,r[3].name'),
                         ('Dallas','Hoxton','Chains'))
        self.assertEqual(vm.execute('return scan_self(data:rows(hud))'), (1, 4),
            'RED: solo with bots must still show self exactly once at the local slot')
        self.assertEqual(vm.eval('data:rows(hud)[4].name'), 'LocalHost')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[4].kills,r[4].specials,r[4].revives,r[4].ping'),
                         (35, 0, 7, 0))
        self.assertIs(vm.eval('data:rows(hud)[4].ai'), False)
        self.assertFalse(vm.eval('has_named(data:rows(hud),"jowi")'))
        self.assertEqual(vm.execute('return sent_hits_self(), #sent'), (False, 0),
            'RED: solo play must not send any request, including to self')

        vm.execute(r'''
            -- Client topology with differing peer ids: local peer id 2,
            -- remote host id 1, and a late remote human with an unknown slot
            -- that must never be promoted into the local slot.
            sent={}
            local Peer=getmetatable(managers.network:session():local_peer())
            local Session=getmetatable(managers.network:session())
            me=Peer:new(2,'ClientKyo',10,2,nil); my_id=me:id()
            local hostp=Peer:new(1,'HostGuy',5,0,nil)
            local latep=Peer:new(3,'LateJoiner',5,0,nil)
            hostp.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            latep.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            local s=Session:new(me)
            s:_register_peer(me); s:_register_peer(hostp); s:_register_peer(latep)
            managers.network._session=s
            local c=managers.criminals
            c:_set_character(1,{name='russian',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=1}})
            c:_set_character(2,{name='spanish',taken=true,unit=nil,peer_id=1,data={ai=false,panel_id=2}})
            c:_set_character(3,{name='american',taken=true,unit=nil,peer_id=2,data={ai=false,panel_id=nil}})
            c:_set_character(4,{name='german',taken=true,unit=nil,peer_id=nil,data={ai=true,panel_id=3}})
            c:_set_character(5,{name='biker',taken=true,unit=nil,peer_id=3,data={ai=false,panel_id=nil}})
        ''')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[1].name,r[2].name,r[3].name'),
                         ('Dallas','HostGuy','Hoxton'))
        self.assertEqual(vm.execute('return scan_self(data:rows(hud))'), (1, 4),
            'RED: as a client (peer id 2) self must appear exactly once at the local slot')
        self.assertEqual(vm.eval('data:rows(hud)[4].name'), 'ClientKyo')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[4].kills,r[4].specials,r[4].revives,r[4].ping'),
                         (35, 0, 7, 0))
        self.assertIs(vm.eval('data:rows(hud)[4].ai'), False)
        self.assertFalse(vm.eval('has_named(data:rows(hud),"biker")'),
            'RED: a remote human with an unknown slot must not be promoted')
        self.assertFalse(vm.eval('has_named(data:rows(hud),"LateJoiner")'))
        self.assertEqual(vm.execute('return sent_hits_self(), #sent'), (False, 1),
            'RED: as a client no request may be addressed to self')
        self.assertEqual(vm.eval('sent[1][1]'), 1)

        vm.execute('managers.criminals:characters()[3].taken=false')
        self.assertIsNone(vm.eval('data:rows(hud)[4]'),
            'RED: a legitimately missing local record must leave the local slot absent')
        self.assertEqual(vm.execute('local r=data:rows(hud); return r[1].name,r[2].name,r[3].name'),
                         ('Dallas','HostGuy','Hoxton'))
        self.assertEqual(vm.execute('return sent_hits_self(), #sent'), (False, 1))
