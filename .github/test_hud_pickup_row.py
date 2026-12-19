"""Mission-equipment rows (not carry bags): exercise local and remote HUD writers."""
import unittest
from test_hud_carry import HUD, ROOT, NATIVE, runtime
from test_hud_final_integration import _crew_lua
from test_hud_mission import LOOTMANAGER_FIXTURE
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel

# The stock writer targets its receiver's _panel/list, with native 32-unit items.
# Full stock bodies are not shipped with the mod or required for CI.
STOCK = r'''
assert(loadstring([[
HUDTeammate = {}
function HUDTeammate:layout_special_equipments()
    local w=self._panel:w(); local cols=math.floor(w/32)
    for i,box in ipairs(self._special_equipment) do
        local col=(i-1)%cols
        box:set_position(self._main_player and w-32*(col+1) or 48+32*col,-32*math.floor((i-1)/cols))
    end
end
function HUDTeammate:add_special_equipment(d)
    local box=self._panel:panel({name=d.id,w=32,h=32}); table.insert(self._special_equipment,box)
    box:bitmap({name='bitmap',texture=d.icon,w=32,h=32})
    if d.amount then
        box:text({name='amount',text=tostring(d.amount),visible=d.amount>1})
        box:bitmap({name='amount_bg',visible=d.amount>1})
    end
    self:layout_special_equipments()
end
function HUDTeammate:set_special_equipment_amount(id,n)
    for _,box in ipairs(self._special_equipment) do if box:name()==id then
        box:child('amount'):set_text(tostring(n)); box:child('amount'):set_visible(n>1)
        box:child('amount_bg'):set_visible(n>1); return
    end end
end
function HUDTeammate:remove_special_equipment(id)
    for i,box in ipairs(self._special_equipment) do if box:name()==id then
        self._panel:remove(table.remove(self._special_equipment,i)); self:layout_special_equipments(); return
    end end
end
function HUDTeammate:remove_panel()
    self._panel:set_visible(false)
    while self._special_equipment[1] do self._panel:remove(table.remove(self._special_equipment)) end
    self._peer_id,self._ai=nil,nil
end
function HUDTeammate:clear_special_equipment() self:remove_panel(); self._panel:set_visible(true) end
]], '@lib/managers/hud/hudteammate.lua'))()
local team=panel_double:panel({name='teammates_panel',w=panel_double:w(),h=120,y=panel_double:h()-120})
for i,slot in ipairs(mgr._teammate_panels) do
    setmetatable(slot,{__index=HUDTeammate}); slot._id=i; slot._main_player=i==HUDManager.PLAYER_PANEL
    slot._panel=team:panel({name=tostring(i),w=204,h=120,x=team:w()-204})
    slot._special_equipment={}
end
slot=mgr._teammate_panels[HUDManager.PLAYER_PANEL]; mate=mgr._teammate_panels[2]
function add_item(id,n,i) mgr:add_teammate_special_equipment(i or HUDManager.PLAYER_PANEL,{id=id,icon='ico_'..id,amount=n}) end
function row() return kyohud.hud.runtime._root_panel:child('kyohud_mission_pickups') end
function item(id) return (row() and row():child(id)) or slot._panel:child(id) end
function ypos(o) local y=0; while o~=panel_double do y=y+o:y(); o=o:parent() end; return y end
function HUDManager:destroy() self.destroys=(self.destroys or 0)+1 end
'''


REMOTE = r'''
-- Client #3, host #1 in native slot 3 but on the second owned card.
local Peer=getmetatable(me)
me,remote=Peer:new(3,'Client',10,0,nil),Peer:new(1,'Host',20,0,nil)
session=getmetatable(session):new(me); managers.network._session=session
session:_register_peer(me); session:_register_peer(remote)
local ch=managers.criminals:characters(); ch[1].peer_id=3
ch[2].peer_id,ch[2].data.panel_id=1,3; ch[3].data.panel_id=2; ch[4].taken=false
mate._ai,mate._peer_id=true,nil
host_slot=mgr._teammate_panels[3]; host_slot._ai,host_slot._peer_id=false,1
mgr._hud.teammate_panels_data[1].taken=false
Network={is_server=function() return false end, is_client=function() return true end}
pm._global.synced_equipment_possession={}
function pm:get_synced_equipment_possession(id) return self._global.synced_equipment_possession[id] end
function pm:set_synced_equipment_possession(id,key,n)
    local inv=self._global.synced_equipment_possession
    inv[id]=inv[id] or {}; local prev=inv[id][key]; inv[id][key]=n or 1
    local data=managers.criminals:character_data_by_peer_id(id)
    if data and data.panel_id then
        if prev then mgr._teammate_panels[data.panel_id]:set_special_equipment_amount(key,n)
        else add_item(key,n,data.panel_id) end
    end
end
function pm:remove_equipment_possession(id,key)
    self:get_synced_equipment_possession(id)[key]=nil
    mgr:remove_teammate_special_equipment(managers.criminals:character_data_by_peer_id(id).panel_id,key)
end
function peer_row(index) return C._root:child('kyohud_mission_pickups_'..(index or 3)) end
function xpos(o) local x=0; while o~=panel_double do x=x+o:x(); o=o:parent() end; return x end
'''


class CrewPickupRowTests(unittest.TestCase):
    def test_client_anchors_mission_items_to_the_actual_host_card(self):
        lua = runtime(before_hooks=STOCK + REMOTE)
        lua.execute('''
            local card=C._cards[2]; assert(card._name_text:text()=='Host')
            local y=ypos(card._backdrop); local x=xpos(card._tile)
            assert(x~=xpos(host_slot._panel)+48)
            pm:set_synced_equipment_possession(1,'key',1)
            pm:set_synced_equipment_possession(1,'saw',2); frame(1.06)
            local row=assert(peer_row(), 'missing owned host pickup row')
            local key,saw=assert(row:child('key')),assert(row:child('saw'))
            assert(not host_slot._panel:child('key') and #host_slot._special_equipment==0)
            assert(row:visible() and key:visible() and key:child('bitmap'):visible())
            assert(xpos(key)==x and xpos(saw)==x+32 and ypos(key)+32<y and row:y()>=0)
            pm:set_synced_equipment_possession(1,'saw',4)
            pm:remove_equipment_possession(1,'key'); pm:set_synced_carry(remote,'gold',2)
            mgr:set_teammate_condition(3,'mugshot_downed','DOWN'); frame(1.12)
            assert(not card._state_bg:visible() and card._status_text:visible() and badge_text(card.root)=='Carrying : Or – $400')
            assert(not row:child('key') and saw==row:child('saw') and xpos(saw)==x)
            assert(saw:child('amount'):text()=='4' and saw:child('amount'):visible())
            assert(ypos(saw)+32<ypos(card._backdrop) and row:y()>=0 and ypos(card._backdrop)==y)
            local bounds=C:get_buff_exclusions(panel_double)
            assert(bounds[2].y<=ypos(saw) and bounds.band.y<=ypos(saw))
            pm:remove_equipment_possession(1,'saw'); frame(1.18)
            assert(not peer_row() and not host_slot._panel:child('saw') and ypos(card._backdrop)==y)
        ''')

    def test_dropin_replay_precedes_panel_id_and_does_not_follow_the_previous_slot(self):
        replay = STOCK + REMOTE + '''
            local add=HUDManager.add_teammate_panel
            function HUDManager:add_teammate_panel(name, nick, ai, id)
                local s=add(self,name,nick,ai,id)
                for k,n in pairs(pm:get_synced_equipment_possession(id) or {}) do add_item(k,n,s) end
                return s
            end
        '''
        lua = runtime(before_hooks=replay)
        lua.execute('''
            local guest=getmetatable(me):new(4,'Guest',9,0,nil); session:_register_peer(guest)
            local ch=managers.criminals:characters()[4]
            ch.taken,ch.peer_id,ch.data.ai,ch.data.panel_id=true,4,false,nil
            pm:set_synced_equipment_possession(4,'key',2)
            ch.data.panel_id=mgr:add_teammate_panel(ch.name,guest:name(),false,4)
            assert(ch.data.panel_id==1); frame(1.01); frame(1.06)
            local item=assert(peer_row(1),'missing replay'):child('key')
            assert(C._cards[3]._name_text:text()=='Guest' and xpos(item)==xpos(C._cards[3]._tile))
            local native=mgr._teammate_panels[1]; assert(#native._special_equipment==0)
            session:_register_peer(getmetatable(me):new(4,'New peer',10,0,nil)); frame(1.12)
            assert(not peer_row(1) and not native._panel:child('key'))
        ''')

    def test_resize_rebuild_disable_and_foreign_writer(self):
        lua = runtime(before_hooks=STOCK + REMOTE)
        lua.execute('''
            pm:set_synced_equipment_possession(1,'key',1); frame(1.06)
            local old=assert(peer_row()); panel_double:set_shape(0,0,1280,720); mgr:resolution_changed(); frame(1.60)
            assert(xpos(peer_row():child('key'))==xpos(C._cards[2]._tile))
            mgr:_setup_player_info_hud_pd2(); frame(1.67)
            assert(peer_row()~=old and peer_row():child('key') and #host_slot._special_equipment==0)
            kyohud.settings.enable_crew=false; R:refresh_settings(mgr); R:refresh_settings(mgr)
            assert(#host_slot._special_equipment==1 and host_slot._panel:child('key'):x()==48)
        ''')
        lua = runtime(before_hooks=STOCK + REMOTE + 'host_slot._custom_player_panel=host_slot._panel')
        lua.execute("pm:set_synced_equipment_possession(1,'key',1); frame(1.06); assert(not peer_row() and host_slot._panel:child('key'))")

    def test_remove_panel_forgets_the_row_after_native_identity_is_cleared(self):
        lua = runtime(before_hooks=STOCK + REMOTE)
        lua.execute('''
            pm:set_synced_equipment_possession(1,'key',1); frame(1.06)
            assert(peer_row():child('key') and not host_slot._panel:child('key'))
            host_slot:remove_panel()
            assert(host_slot._peer_id==nil and not host_slot._panel:visible())
            assert(not peer_row() and not C._pickup_rows, 'retired crew row still attached')
            assert(not host_slot._panel:child('key') and pm:get_synced_equipment_possession(1).key==1)
        ''')

    def test_lost_owned_row_returns_once_to_the_same_native_inventory(self):
        lua = runtime(before_hooks=STOCK + REMOTE)
        lua.execute('''
            pm:set_synced_equipment_possession(1,'key',2); frame(1.06)
            local row=assert(peer_row()); assert(row:child('key') and #host_slot._special_equipment==0)
            C._root:remove(row); frame(1.12); frame(1.61)
            assert(not peer_row() and #host_slot._special_equipment==1, 'lost icon not restored')
            assert(host_slot._panel:child('key'):child('amount'):text()=='2')
            pm:remove_equipment_possession(1,'key'); assert(#host_slot._special_equipment==0)
        ''')

    def test_remote_probe_skips_throttled_frames_and_preserves_idle_widgets(self):
        lua = runtime(before_hooks=STOCK + REMOTE)
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        lua.execute("pm:set_synced_equipment_possession(1,'key',1); frame(1.06); assert(clock_reads==0)")
        _rearm_with_sentinel(lua)
        lua.execute('''
            frame(2); frame(7); pm:set_synced_equipment_possession(1,'saw',1); frame(7.06)
            local box=assert(peer_row()):child('saw'); local reads,orig=0,box.y
            function box:y() reads=reads+1; return orig(self) end
            for i=1,20 do R:update(mgr,7.06+i*.002,.002) end; frame(7.20)
            assert(reads==0 and box==peer_row():child('saw'))
            pm:remove_equipment_possession(1,'saw'); frame(7.26); frame(27.1)
        ''')
        report = lua.eval("table.concat(log_texts,'\\n')")
        self.assertIn('; crew_pickup_event 2 ', report)
        self.assertRegex(report, r'; crew_pickup_layout [1-9]\d* ')


class MissionPickupRowTests(unittest.TestCase):
    def test_row_clears_actual_loadout_with_or_without_a_bag(self):
        lua, *loaded = _crew_lua()
        self.assertTrue(all(loaded))
        lua.execute('function managers.network:session() return self._session end')
        lua.execute(LOOTMANAGER_FIXTURE); lua.execute(NATIVE); lua.execute(STOCK)
        lua.globals().RequiredScript = HUD
        for name in ('carry', 'pickups'):
            path = ROOT / 'lua/hud' / (name + '.lua')
            lua.execute(path.read_text(encoding='utf-8-sig'))
        lua.execute('''
            R,P,W,E=kyohud.hud.runtime,kyohud.hud.player,kyohud.hud.weapons,kyohud.hud.equipment
            local s=kyohud.settings; s.enable_hud_foundation,s.enable_player,s.enable_weapons,s.enable_equipment=true,true,true,true
            s.enable_crew,s.hud_scale=true,1; panel_double:set_shape(0,0,1920,1080)
            slot._panel:parent():set_position(0,960); slot._panel:set_position(1716,0)
            local u1,b1=make_weapon('new_m1014'); b1:_native_set_ammo(8,6,32,40); b1:_native_set_fire_mode('auto')
            local u2,b2=make_weapon('new_m16'); b2:_native_set_ammo(30,25,120,150); b2:_native_set_fire_mode('single')
            inventory:_native_set_slot(1,u1); inventory:_native_set_slot(2,u2); inventory:_native_set_equipped(2)
            pm:_native_set_equipment('doctor_bag',{1}); pm._equipment.selected_index=1
            pm:_native_set_grenades('pocket',1,2); _native_set_projectile_tweak('pocket',{ability=true,base_cooldown=30})
            pm:_native_set_specials('cable_tie',{3}); _game_clock:set_time(1000); pm:_native_set_replenish_timer(1017)
            mgr:set_teammate_condition(4,'mugshot_normal',''); dispatch(HUDManager,'set_teammate_condition',mgr,4,'mugshot_normal','')
            function frame(t) R:update(mgr,t,.05) end
            R:mount(mgr); R:refresh_settings(mgr); frame(1)
            add_item('bank_manager_key',1); frame(1.06)
            local key=assert(item('bank_manager_key')); local bg=assert(R._local_bg_panel)
            assert(ypos(key)+key:h()<bg:y(), 'actual mission icon, not just the bag, must be above the visible loadout')
            assert(row() and key:parent()==row() and key:visible() and key:child('bitmap'):visible() and not slot._panel:child('bank_manager_key'))
            local right=row():x()+key:x()+key:w()
            assert(math.abs(right-(panel_double:w()-40))<.51,'original player anchor, not the native slot')
            assert(math.abs(right-(P._root:x()+P._root:w()-2))<.51,'inside footer margin')
            local base=bg:y()+bg:h(); assert(math.abs(base-panel_double:h())<.51)
            take('lance_bag',1); frame(1.12); frame(2.68)
            local b=P._carry_badge.root; assert(badge_text(R._root_panel)=='Perceuse thermique' and b:y()+b:h()<ypos(key))
            local first_y=ypos(key); local bag_y=b:y(); _game_clock:set_time(1020); pm:_native_set_replenish_timer(nil); frame(3)
            assert(ypos(key)>first_y and b:y()>bag_y and ypos(key)+key:h()<bg:y() and b:y()+b:h()<ypos(key))
            for i=2,7 do add_item('equip'..i,1) end; frame(3.06)
            assert(item('equip2'):x()<key:x() and ypos(item('equip2'))==ypos(key))
            local last=item('equip7'); assert(ypos(last)+last:h()<=ypos(key) and b:y()+b:h()<ypos(last))
            mgr:remove_teammate_special_equipment(4,'equip3'); frame(3.12)
            assert(item('equip7')==last and ypos(last)==ypos(key) and math.abs(base-bg:y()-bg:h())<.5)
            mgr:clear_player_special_equipments(); frame(3.18); assert(not item('bank_manager_key') and b:y()+b:h()<bg:y())
        ''')

    def test_counts_peers_disable_and_clear_use_only_one_renderer(self):
        lua = runtime(before_hooks=STOCK)
        lua.execute('''
            add_item('saw',2,2); add_item('key',3); frame(1.06)
            local k=assert(item('key')); assert(row() and k:parent()==row() and #slot._special_equipment==0)
            assert(mate._panel:child('saw') and #mate._special_equipment==1 and not row():child('saw'))
            slot:set_special_equipment_amount('key',1); assert(k:child('amount'):text()=='1' and not k:child('amount'):visible())
            slot:set_special_equipment_amount('key',4); assert(k:child('amount'):text()=='4' and k:child('amount_bg'):visible())
            kyohud.settings.enable_player=false; R:refresh_settings(mgr); R:refresh_settings(mgr)
            local restored=slot._panel:child('key'); assert(restored and not alive(k) and #slot._special_equipment==1)
            assert(restored:child('amount'):text()=='4' and restored:child('bitmap'):texture_name()=='ico_key')
            mgr:clear_player_special_equipments(); assert(#slot._special_equipment==0 and mate._panel:child('saw'))
        ''')

    def test_local_and_synced_publication_share_the_same_instance_and_count(self):
        lua = runtime(before_hooks=STOCK)
        lua.execute('''
            add_item('key',1); local first=assert(row():child('key'))
            add_item('key',nil); add_item('key',3); frame(1.06)
            assert(row() and row():child('key')==first and #slot._special_equipment==0,'same pickup, not two icons')
            assert(first:child('amount'):visible() and first:child('amount'):text()=='3')
            add_item('saw',1); mgr:remove_teammate_special_equipment(4,'key')
            assert(not item('key') and item('saw'):parent()==row())
        ''')

    def test_reused_local_slot_does_not_inherit_icons_or_replay_into_a_peer(self):
        for field in ('_ai=true', '_peer_id=2'):
            with self.subTest(field=field):
                lua = runtime(before_hooks=STOCK)
                lua.execute("add_item('key',1); assert(row()); slot." + field + '''; frame(1.06)
                    assert(not row() and not slot._panel:child('key'))
                    add_item('other_saw',2); assert(not row() and slot._panel:child('other_saw'))
                ''')

    def test_temporary_priority_does_not_strand_equipment_in_the_native_slot(self):
        lua = runtime(before_hooks=STOCK)
        lua.execute('''
            add_item('key',1); local first=assert(item('key')); local pickups=kyohud.hud.pickups
            pickups:sync(P,true); assert(not (row() and row():visible()) and not slot._panel:child('key'))
            pickups:sync(P,false); assert(row():visible() and item('key')==first)
        ''')

    def test_unavailable_owned_item_yields_the_updated_count_without_touching_a_replacement(self):
        lua = runtime(before_hooks=STOCK)
        lua.execute('''
            add_item('key',2); add_item('saw',1); local r=assert(row()); r:remove(r:child('key'))
            local replacement=r:panel({name='key',w=45}); local calls=0
            for _,m in ipairs({'parent','set_text','set_visible','set_position'}) do replacement[m]=function() calls=calls+1 end end
            slot:set_special_equipment_amount('key',3)
            assert(calls==0 and not row() and slot._panel:child('saw') and slot._panel:child('key'):child('amount'):text()=='3')
        ''')

    def test_layout_and_event_probes_are_opt_in_and_idle_rows_do_not_read_widgets(self):
        lua = runtime(before_hooks=STOCK)
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        lua.execute("add_item('key',1); slot:remove_special_equipment('key'); assert(clock_reads==0)")
        _rearm_with_sentinel(lua)
        lua.execute('''
            frame(2); frame(7); add_item('key',1); local b=item('key'); local reads,orig=0,b.y
            function b:y() reads=reads+1; return orig(self) end
            frame(7.06); local settled=reads
            for i=1,20 do R:update(mgr,7.06+i*.002,.002) end; frame(7.20)
            assert(reads==settled,'no repeated geometry reads on stable or throttled frames')
            slot:set_special_equipment_amount('key',2); slot:remove_special_equipment('key')
            frame(27.1); assert(R._residual_probe.done)
        ''')
        report = lua.eval("table.concat(log_texts,'\\n')")
        self.assertIn('; mission_pickup_event 3 ', report)
        self.assertRegex(report, r'; mission_pickup_layout [1-9]\d* ')

    def test_amount_homonym_and_detached_slot_are_never_written_or_probed(self):
        lua = runtime(before_hooks=STOCK)
        hits = lua.execute('''
            add_item('key',2); local box=item('key'); box:remove(box:child('amount'))
            local fake=box:text({name='amount',text='foreign'}); local hits=0
            fake.set_text=function() hits=hits+1 end; fake.set_visible=fake.set_text
            slot:set_special_equipment_amount('key',3)
            assert(not row() and slot._panel:child('key'):child('amount'):text()=='3')
            slot:remove_special_equipment('key'); add_item('saw',2); assert(row())
            local native=slot._panel; local team=native:parent(); team:remove(native)
            native._alive=true; team:panel({name='4',w=204}); native.child=fake.set_text
            -- Isolate the pickup handoff; the independent native-priority pass also reads the slot.
            kyohud.settings.enable_player=false; P:refresh_settings(mgr)
            return hits
        ''')
        self.assertEqual(hits, 0)

    def test_native_slot_recreation_only_recovers_items_still_in_the_same_inventory(self):
        lua = runtime(before_hooks=STOCK)
        lua.execute('''
            pm._equipment={specials={key={},saw={}}}; add_item('key',1); add_item('saw',2); frame(1.06)
            local old=slot; local team=old._panel:parent(); team:remove(old._panel)
            slot=setmetatable({_main_player=true,_special_equipment={},_panel=team:panel({name='4',w=204})},{__index=HUDTeammate})
            mgr._teammate_panels[4]=slot; pm._equipment.specials.key=nil
            mgr:_setup_player_info_hud_pd2(); frame(1.12)
            assert(row() and row():child('saw') and row():child('saw'):child('amount'):text()=='2' and not item('key'))
            pm._equipment={specials={}}; mgr:init_finalize(); frame(1.7)
            assert(not row() and not slot._panel:child('saw'))
        ''')

    def test_graphical_rebuild_and_teardown_do_not_replay_or_probe_retiring_widgets(self):
        lua = runtime(before_hooks=STOCK)
        n = lua.execute('''
            add_item('saw',2); frame(1.06); local old=assert(row()); mgr:_setup_player_info_hud_pd2(); frame(1.12)
            assert(row() and row()~=old and not alive(old) and row():child('saw'):child('amount'):text()=='2')
            local contacts=0; local function stale() contacts=contacts+1; error('retiring mission widgets') end
            local r=row(); local saw=r:child('saw')
            for _,obj in ipairs({r,saw}) do for _,m in ipairs({'parent','child','visible','set_visible','x','y','w','h','remove'}) do obj[m]=stale end end
            mgr:destroy(); mgr:destroy(); assert(mgr.destroys==2 and #slot._special_equipment==0)
            return contacts
        ''')
        self.assertEqual(n, 0)

    def test_foreign_writer_or_preexisting_native_item_stays_with_its_owner(self):
        for extra in ("slot._custom_player_panel=slot._panel", "add_item('preexisting',1)",
                      "HUDTeammate.layout_special_equipments=assert(loadstring('return function() end','@mods/other/hud.lua'))()"):
            with self.subTest(extra=extra):
                lua = runtime(before_hooks=STOCK + extra)
                lua.execute("add_item('key',1); frame(1.06); assert(not row() and slot._panel:child('key'))")
