"""Shared R2.7 replay: real TAB input/view plus the ordinary HUD runtime."""
from pathlib import Path
from unittest.mock import patch

import hud_notice_fixture as fixture
import test_hud_team_tab as tab_tests
import test_hud_team_tab_kills as kills

ROOT = Path(__file__).resolve().parents[1]


def tab_runtime(foundation=True):
    original = fixture.scene

    def scene(*args, before_mod=None, **kwargs):
        def prepare(vm):
            if before_mod:
                before_mod(vm)
            # Nested dofiles must use the same source version as direct loads.
            # Return nothing, as permitted by the real SuperBLT loader.
            vm.globals().r27_read = lambda path: Path(path).read_text('utf-8-sig')
            vm.execute('''
                function dofile(path) assert(loadstring(r27_read(path), "@"..path))() end
                wire,sent={},{}
                LuaNetworking={AddReceiveHook=function(_,id,key,f) wire[id]=f end,
                    SendToPeer=function(_,id,msg,payload) sent[#sent+1]={id,msg,payload} end}
            ''')
        return original(*args, before_mod=prepare, **kwargs)

    with patch.object(fixture, 'scene', scene):
        vm = tab_tests.boot(tab_tests.SIZES[0], tab_tests.game(), True, None, foundation)
    tab_tests.prepare(vm)
    vm.execute('''data=kyohud.team_tab_data;net_session=managers.network:session()
        peer=net_session:peer(2)
        local Peer=getmetatable(peer)
        function Peer:ip_verified() return true end
        function Peer:synched() return true end
        function Peer:synced_mods() return self.mods or {} end''')
    vm.execute(kills.SETUP.replace('function s:peer_by_unit', 'function net_session:peer_by_unit'))
    vm.execute('''
        -- The TAB/recurrent-runtime bench has three remote humans, not just
        -- one human and two cheap bot rows. Native slots differ from peer IDs.
        local Peer=getmetatable(peer)
        for _,pair in ipairs({{3,3,1},{4,4,3}}) do
            local id,record,slot=unpack(pair)
            local u=make_unit('husk_player')
            net_session:_register_peer(Peer:new(id,'Ally'..id,20,0,u))
            local rec=managers.criminals:characters()[record]
            rec.peer_id,rec.unit,rec.data.ai=id,u,false
            local native=hud._teammate_panels[slot]
            native._peer_id,native._ai,native._id,native._main_player=id,false,slot,false
        end
        for i=1,3 do
            hud:set_teammate_health(i,{current=.8,total=1})
            hud:set_teammate_armor(i,{current=.6,total=1})
        end
    ''')
    kills.install(vm)
    vm.execute('''
        function tab_edge(edge)
            tab.edge=edge;PlayerStandard._update_check_actions(tab.standard,s.time,.016,false)
        end
        function tab_count(slot,field)
            local root=s.full.panel:child('kyohud_team_tab')
            local team=root and root:child('team')
            local row=team and team:child('row_'..slot)
            local p=row and row:child(field)
            return p and p:text()
        end
    ''')
    return vm
