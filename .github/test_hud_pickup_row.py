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
        box:set_position(w-32*((i-1)%cols+1),-32*math.floor((i-1)/cols))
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
            assert(math.abs(row():x()+key:x()+key:w()-(P._root:x()+P._root:w()))<.51,'right-aligned to the player, not the native slot')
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
