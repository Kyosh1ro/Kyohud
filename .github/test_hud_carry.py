"""Carried loot belongs to one player; secured loot and HUDTemp have separate lifetimes."""
import json
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime
from test_hud_crew import STUBS, ROSTER_SETUP
from test_hud_final_integration import _crew_lua
from test_hud_mission import LOOTMANAGER_FIXTURE
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel

ROOT = Path(__file__).resolve().parents[1]
HUD = 'lib/managers/hudmanagerpd2'
MODULES = {'layout', 'native_visibility', 'runtime', 'mission', 'actors', 'gauge', 'player',
           'crew_card', 'crew', 'carry', 'pickups'}

NATIVE = r'''
local function pack(...) return {n=select('#', ...), ...} end
function Hooks:PostHook(cls, method, id, fn)
    local orig = assert(cls[method]); table.insert(self._all, {id=id, method=method})
    cls[method] = function(...)
        local r = pack(orig(...)); fn(...); return unpack(r, 1, r.n)
    end
end
function Hooks:PreHook(cls, method, id, fn)
    local orig = assert(cls[method]); table.insert(self._all, {id=id, method=method})
    cls[method] = function(...) fn(...); return orig(...) end
end
function Hooks:GetFunction(cls, method) return cls[method] end
function Hooks:OverrideFunction(cls, method, fn)
    table.insert(self._all, {id='override',method=method}); cls[method]=fn
end
mgr, pm, session = managers.hud, managers.player, managers.network:session()
me, remote = session:local_peer(), session:peer(2)
local texts = {hud_carry_gold='Or', hud_carry_diamonds='Bijoux', hud_carry_lance_bag='Perceuse thermique'}
local orig_text = managers.localization.text
function managers.localization:text(k) return texts[k] or orig_text(self, k) end
tweak_data.carry = {small_loot={}, gold={name_id='hud_carry_gold',bag_value='gold'},
    diamonds={name_id='hud_carry_diamonds',bag_value='diamonds'},
    lance_bag={name_id='hud_carry_lance_bag',skip_exit_secure=true}}
tweak_data.hud = {medium_font_noshadow='fonts/font_medium_mf'}
local prices = {gold=200, diamonds=150, lance_bag=30000} -- native fallback is nonzero even for the drill
function managers.loot:get_real_value(id, mul) return prices[id] * (mul or 1) end
function HUDManager:loot_value_updated() end
managers.experience = {cash_string=function(_, n) assert(type(n)=='number'); return '$' .. n end}
DB = {has=function(_, kind, path) return kind=='texture' and path=='guis/textures/pd2/hud_tabs' end}
Idstring = function(s) return s end
pm._global = pm._global or {}; pm._global.synced_carry = {}; local_reads, crew_reads = 0, 0
function pm:get_my_carry_data()
    local_reads=local_reads+1
    local s=managers.network:session(); if not s then return true end
    return self._global.synced_carry[s:local_peer():id()]
end
function pm:get_synced_carry(id) crew_reads=crew_reads+1; return self._global.synced_carry[id] end
HUDTemp = {}; local hudtemp = setmetatable({}, {__index=HUDTemp}); mgr._hud_temp = hudtemp
local temp = panel_double:panel({name='temp_panel',w=panel_double:w(),h=panel_double:h()})
announcement = temp:panel({name='bag_panel',w=204,h=56,visible=false})
instruction = temp:text({name='throw_instruction',w=300,h=40,visible=false})
hudtemp._hud_panel,hudtemp._temp_panel=panel_double,temp
hudtemp._bg_box=announcement:panel({w=204,h=56}); hudtemp._bg_box:text({name='bag_text'})
announcement:text({name='bag_text',visible=false}); hudtemp._bag_panel_w,hudtemp._bag_panel_h=204,56
function HUDTemp:set_throw_bag_text() instruction:set_text(bound_throw_text or '[G] POUR LANCER') end
hudtemp:set_throw_bag_text()
function HUDTemp:_animate_show_bag_panel(bag) instruction:set_visible(true) end
function HUDTemp:show_carry_bag(id, value)
    self.shows=(self.shows or 0)+1; self.current=id; announcement:set_visible(true); self.value=value
end
function HUDTemp:hide_carry_bag() self.current=nil; instruction:set_visible(false) end -- panel closes later
function finish_stock_close() assert(hudtemp.current==nil); announcement:set_visible(false) end
function HUDManager:temp_show_carry_bag(id, value) self._hud_temp:show_carry_bag(id,value) end
function HUDManager:temp_hide_carry_bag() self._hud_temp:hide_carry_bag() end
function HUDManager:add_teammate_special_equipment(i, data) self._teammate_panels[i]:add_special_equipment(data) end
function HUDManager:remove_teammate_special_equipment(i, id) self._teammate_panels[i]:remove_special_equipment(id) end
function HUDManager:clear_player_special_equipments() self._teammate_panels[HUDManager.PLAYER_PANEL]:clear_special_equipment() end
for i,member in ipairs(mgr._teammate_panels) do
    member._panel=panel_double:panel({name='native_slot_'..i})
    member._player_panel=member._panel:panel({name='player'})
    local bag=member._player_panel:panel({name='carry_panel',visible=false})
    bag:bitmap({name='bg',w=100,h=32,visible=false})
    bag:bitmap({name='bag',w=32,h=32,visible=true})
    local value=bag:text({name='value',visible=false})
    member._carry_panel=bag
    function member:set_carry_info(id,amount) bag:set_visible(true); value:set_text(managers.experience:cash_string(amount)) end
    function member:remove_carry_info() bag:set_visible(false) end
end
native_bag=mgr._teammate_panels[2]._carry_panel; native_value=native_bag:child('value')
native_icon=native_bag:child('bag'); native_bg=native_bag:child('bg')
function HUDManager:set_teammate_carry_info(slot,id,value)
    if slot~=HUDManager.PLAYER_PANEL then self._teammate_panels[slot]:set_carry_info(id,value) end
end
function HUDManager:remove_teammate_carry_info(slot)
    if slot~=HUDManager.PLAYER_PANEL then self._teammate_panels[slot]:remove_carry_info() end
end
function HUDManager:remove_teammate_panel(i)
    self._teammate_panels[i]:remove_carry_info(); self._teammate_panels[i]._peer_id=nil
    self._hud.teammate_panels_data[i].taken=false
end
function HUDManager:add_teammate_panel(character_name, player_name, ai, peer_id)
    for i, data in ipairs(self._hud.teammate_panels_data) do
        if not data.taken then
            local panel=self._teammate_panels[i]; panel._peer_id,panel._ai=peer_id,ai
            local r=pm:get_synced_carry(peer_id)
            if r then self:set_teammate_carry_info(i,r.carry_id,managers.loot:get_real_value(r.carry_id,r.multiplier)) end
            data.taken=true
            return i -- the criminal's panel_id is published by the caller afterwards
        end
    end
end
function managers.criminals:character_data_by_peer_id(id)
    for _,ch in ipairs(self:characters()) do if ch.peer_id==id then return ch.taken and ch.data or nil end end
end
function pm:set_synced_carry(peer,id,mul)
    self._global.synced_carry[peer:id()]={carry_id=id,multiplier=mul}
    local ch=managers.criminals:character_data_by_peer_id(peer:id())
    if ch and ch.panel_id then mgr:set_teammate_carry_info(ch.panel_id,id,managers.loot:get_real_value(id,mul)) end
end
function pm:remove_synced_carry(peer)
    self._global.synced_carry[peer:id()]=nil
    local ch=managers.criminals:character_data_by_peer_id(peer:id())
    if ch and ch.panel_id then mgr:remove_teammate_carry_info(ch.panel_id) end
end
function take(id,mul)
    pm:set_synced_carry(me,id,mul)
    local value=managers.loot:get_real_value(id,mul)
    mgr:set_teammate_carry_info(HUDManager.PLAYER_PANEL,id,value); mgr:temp_show_carry_bag(id,value)
end
function release(bank)
    if bank then
        local r=pm:get_my_carry_data(); managers.loot:sync_secure_loot(r.carry_id,r.multiplier,false,me:id())
    end
    mgr:remove_teammate_carry_info(HUDManager.PLAYER_PANEL); mgr:temp_hide_carry_bag(); pm:remove_synced_carry(me)
end
function badge_text(parent)
    local badge=parent and parent:child('kyohud_carry_badge')
    if not badge or not badge:visible() or not parent:visible() then return nil end
    assert(badge:parent()==parent and badge:child('bag'):visible(), 'visible pictogram on the owner')
    return badge:child('label'):text()
end
'''


def runtime(before_mount='', before_hooks=''):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = ROOT.as_posix() + '/'
    lua.execute(STUBS)
    lua.execute(ROSTER_SETUP)
    lua.execute(LOOTMANAGER_FIXTURE)
    lua.execute(NATIVE)
    lua.execute(before_hooks)
    for hook in json.loads((ROOT / 'mod.txt').read_text(encoding='utf-8-sig'))['hooks']:
        path = ROOT / hook['script_path']
        if hook['hook_id'] == HUD and path.stem in MODULES:
            lua.globals().RequiredScript = HUD
            lua.execute(path.read_text(encoding='utf-8-sig'))
    lua.execute(before_mount)
    lua.execute('''
        R,P,C = kyohud.hud.runtime, kyohud.hud.player, kyohud.hud.crew
        kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true; kyohud.settings.enable_crew=true
        function frame(t) R:update(mgr, t, .05) end
        R:mount(mgr); frame(1)
        assert(P:verify() and C:_verify_render(), 'positive player and crew presentation')
    ''')
    return lua


class CarryTests(unittest.TestCase):
    def test_exact_peer_leaves_follow_certified_badge(self):
        runtime().execute('''
            local other=native_bag:rect({name='other'})
            native_bg:set_alpha(.6)
            pm:set_synced_carry(remote,'gold',2); frame(1.06)
            local c=C._cards[2]
            assert(kyohud.hud.carry:peer_badge_certified(c))
            assert(native_value:alpha()==0 and native_icon:alpha()==0 and native_bg:alpha()==0,'duplicate')
            assert(native_bag:visible() and native_bag:alpha()==1 and other:alpha()==1)
            local label=c._carry_badge.label
            label:set_alpha(0); frame(1.16)
            assert(native_value:alpha()==1 and native_icon:alpha()==1 and native_bg:alpha()==.6,'restore')
            label:set_alpha(1); frame(1.26); assert(native_value:alpha()==0)
            pm:remove_synced_carry(remote); frame(1.36)
            assert(native_value:alpha()==1 and native_icon:alpha()==1 and native_bg:alpha()==.6)
        ''')

    def test_mission_drill_has_no_price_at_pickup_dock_or_on_a_crew_card(self):
        lua = runtime()
        lua.execute('''
            take('lance_bag',1); assert(managers.loot:get_real_value('lance_bag',1)==30000)
            assert(badge_text(R._root_panel)=='Perceuse thermique','pickup must not show the default price')
            pm:set_synced_carry(remote,'lance_bag',1); frame(1.06); frame(2.66)
            assert(P._carry_badge.hint:visible() and badge_text(R._root_panel)=='Perceuse thermique')
            assert(badge_text(C._cards[2].root)=='Carrying : Perceuse thermique')
            release(false); take('gold',2); assert(badge_text(R._root_panel)=='Or · $400')
        ''')

    def test_local_loot_above_picked_up_equipment_and_larger_than_crew(self):
        lua = runtime('''
            -- HUDTeammate attaches special-equipment panels to the slot itself.
            local slot=mgr._teammate_panels[HUDManager.PLAYER_PANEL]
            local team=panel_double:panel({name='teammates_panel',y=panel_double:h()-120,w=panel_double:w(),h=120})
            slot._panel=team:panel({name='4',x=team:w()-204,w=204,h=120})
            slot._special_equipment={}
            function slot:add_special_equipment(data)
                local list=slot._special_equipment; local i=#list; local cols=math.floor(slot._panel:w()/32)
                local item=slot._panel:panel({name=data.id,x=204-32*(i%cols+1),y=-32*math.floor(i/cols),w=32,h=32})
                table.insert(list,item); return item
            end
            function slot:remove_special_equipment(id)
                local list=slot._special_equipment
                for i,item in ipairs(list) do if item:name()==id then slot._panel:remove(table.remove(list,i)); break end end
                for i,item in ipairs(list) do item:set_position(204-32*((i-1)%6+1),-32*math.floor((i-1)/6)) end
            end
            function slot:clear_special_equipment()
                local list=slot._special_equipment; while #list>0 do slot._panel:remove(table.remove(list)) end
            end
            function acquire_item(id)
                mgr:add_teammate_special_equipment(HUDManager.PLAYER_PANEL,{id=id})
                return slot._special_equipment[#slot._special_equipment]
            end
            function screen_y(p) local y=0; while p do y=y+p:y(); p=p:parent() end; return y end
        ''')
        lua.execute('''
            local gauge=P._gauge.root; local gy=screen_y(gauge); local px,py,pw,ph=P._root:x(),P._root:y(),P._root:w(),P._root:h()
            take('diamonds',2); pm:set_synced_carry(remote,'gold',2); frame(1.06); frame(3.06)
            local b=P._carry_badge.root; local crew=C._cards[2].root:child('kyohud_carry_badge')
            assert(b:visible() and b:child('label'):text()=='Bijoux · $300' and crew:visible())
            local y=screen_y(b); assert(y+b:h()<gy,'local carried loot must be above, not below the HUD')
            assert(b:h()>=1.4*crew:h() and b:child('label'):font_size()>=1.4*crew:child('label'):font_size())
            assert(b:child('bag'):w()>=1.4*crew:child('bag'):w())
            local card=acquire_item('bank_manager_key'); frame(3.12)
            local y1=screen_y(b); assert(y1<y and y1+b:h()<screen_y(card) and card:visible())
            local reads,orig=0,card.y; function card:y() reads=reads+1; return orig(self) end
            for i=1,20 do R:update(mgr,3.12+i*.002,.002) end; assert(reads==0,'no native pickup poll')
            local saw=acquire_item('saw'); frame(3.18); assert(screen_y(b)==y1 and screen_y(saw)==screen_y(card))
            for i=3,7 do acquire_item('pickup_'..i) end; frame(3.24)
            local list=mgr._teammate_panels[HUDManager.PLAYER_PANEL]._special_equipment
            assert(screen_y(list[7])==screen_y(card)-32 and screen_y(b)+b:h()<screen_y(list[7]) and screen_y(b)<y1)
            local last=list[7]; mgr:remove_teammate_special_equipment(HUDManager.PLAYER_PANEL,'pickup_3'); frame(3.30)
            assert(list[6]==last and screen_y(last)==screen_y(card) and screen_y(b)==y1,'middle removal reflows the same last panel')
            mgr:clear_player_special_equipments(); frame(3.36)
            assert(screen_y(b)==y and screen_y(gauge)==gy and P:verify() and C:_verify_render())
            assert(P._root:x()==px and P._root:y()==py and P._root:w()==pw and P._root:h()==ph)
            assert(b:parent():visible() and b:y()>=0 and b:y()+b:h()<=b:parent():h() and crew:child('label'):text()=='Carrying : Or – $400')
        ''')

    def test_one_local_badge_holds_at_center_then_moves_to_its_dock(self):
        lua = runtime()
        lua.execute('''
            panel_double:set_shape(29,17,1280,720); mgr:resolution_changed(); frame(2)
            local temp=mgr._hud_temp; local root=R._root_panel
            local stamina=temp._temp_panel:panel({name='stamina_panel',visible=true})
            local other=temp._temp_panel:text({name='third_party',text='other'})
            local function near(a,b) return math.abs(a-b)<.51 end
            take('diamonds',2)
            assert(not announcement:visible(),'stock opening and KyoHUD must never be shown together')
            local b=assert(root:child('kyohud_carry_badge')); assert(badge_text(root)=='Bijoux · $300')
            local x0,y0=b:x(),b:y(); local icon,label=b:child('bag'),b:child('label')
            assert(near(x0+b:w()/2,root:w()/2) and near(y0+b:h()/2,root:h()/2),'center on pickup')
            local hint=assert(root:child('kyohud_carry_throw_hint')); assert(not hint:visible())
            frame(2.001); frame(2.95); assert(near(b:x(),x0) and near(b:y(),y0),'hold for reading')
            local samples={}; for i=1,3 do
                frame(3.001+i*.125); samples[i]={b:x(),b:y()}; assert(not hint:visible())
            end
            frame(3.501); local x1,y1=b:x(),b:y()
            assert(x1>x0 and near(x1+b:w(),P._root:x()+P._root:w()) and y1+b:h()<P._root:y()+P._gauge.root:y())
            for i,v in ipairs(samples) do assert(near(v[1],x0+(x1-x0)*i/4) and near(v[2],y0+(y1-y0)*i/4),'linear flight') end
            assert(root:child('kyohud_carry_badge')==b and b:child('bag')==icon and b:child('label')==label)
            assert(hint:visible() and hint:text()=='[G] POUR LANCER' and hint:y()+hint:h()<=y1)
            assert(not announcement:visible() and not instruction:visible() and not temp.shows)
            assert(stamina:visible() and other:visible() and other:text()=='other')
            frame(5); assert(b:x()==x1 and b:y()==y1 and badge_text(root)=='Bijoux · $300')
            release(false); assert(not b:visible() and not hint:visible() and not announcement:visible())
        ''')

    def test_drop_during_flight_and_repick_same_bag_uses_one_new_timer(self):
        lua = runtime()
        lua.execute('''
            take('gold',1); frame(1.001); frame(2.2); local b=P._carry_badge.root
            local root=R._root_panel; local hint=root:child('kyohud_carry_throw_hint'); local x=b:x()
            assert(b:x()+b:w()/2>root:w()/2 and not hint:visible())
            -- A repeated UI publication for the same live record does not restart the slide.
            mgr:temp_show_carry_bag('gold',200); assert(math.abs(b:x()-x)<.01)
            frame(2.205); assert(b:x()>x and not P._update_ran_now,'motion also runs between player renders')
            mgr:temp_hide_carry_bag(); assert(not b:visible() and not hint:visible())
            frame(2.3); assert(not b:visible(),'hide precedes the removal of the synced record')
            pm:remove_synced_carry(me); take('gold',1); frame(2.305)
            assert(root:child('kyohud_carry_badge')==b and math.abs(b:x()+b:w()/2-root:w()/2)<.01)
            bound_throw_text='[RB] POUR LANCER'; mgr._hud_temp:set_throw_bag_text()
            frame(2.8); assert(not hint:visible() and not announcement:visible(),'old landing cannot publish')
            frame(3.805); assert(hint:visible() and hint:text()==bound_throw_text and not instruction:visible())
            bound_throw_text='[F] POUR LANCER'; mgr._hud_temp:set_throw_bag_text(); frame(3.812)
            assert(hint:text()==bound_throw_text and hint:visible())
            local dock=b:x(); mgr:temp_show_carry_bag('gold',200); assert(b:x()==dock and hint:visible())
            release(true); assert(not b:visible() and not hint:visible() and not mgr._hud_temp.shows)
        ''')

    def test_third_party_or_unroutable_writers_keep_their_only_local_presentation(self):
        for case, before_hooks in {
                'alternate HUD retaining stock children': '''
                    mgr._hud_temp._custom_temp_panel=panel_double:panel({name='custom_temp_panel'})
                    function HUDTemp:show_carry_bag(id,value) self.external=value; return 'foreign',value end''',
                'instance override': '''function mgr._hud_temp:show_carry_bag(id,value) self.external=value; return 'foreign',value end''',
                'third-party writer using the stock hierarchy': '''
                    HUDTemp.show_carry_bag=assert(loadstring('return function(self,id,value) self.external=value; return "foreign",value end',
                        '@mods/alternate/hudtemp.lua'))()''',
                'no cancellable SuperBLT hook': 'Hooks.OverrideFunction=nil',
        }.items():
            with self.subTest(case=case):
                lua = runtime(before_hooks=before_hooks)
                lua.execute("take('diamonds',2); frame(1.06)")
                self.assertIsNone(lua.eval('badge_text(R._root_panel)'))
                self.assertIsNone(lua.eval("R._root_panel:child('kyohud_carry_throw_hint')"))
                if 'SuperBLT' not in case:
                    self.assertEqual(lua.eval('mgr._hud_temp.external'), 300)
                    self.assertEqual(lua.execute("return mgr._hud_temp:show_carry_bag('diamonds',300)"), ('foreign', 300))
                else:
                    self.assertTrue(lua.eval('announcement:visible() and mgr._hud_temp.shows==1'))

    def test_fractional_workspace_preserves_fit_and_does_not_repeat_measurements(self):
        lua = runtime()
        lua.execute('''
            -- Diesel returns floats, not a byte-identical copy of a Lua double.
            panel_double:set_shape(0,0,1366,768); mgr:resolution_changed(); frame(1.06)
            local panel=getmetatable(panel_double); local create=panel.text; local measures=0
            function panel:text(cfg)
                local result=create(self,cfg)
                if cfg and (cfg.name=='kyohud_carry_throw_hint' or (cfg.name=='label' and self:name()=='kyohud_carry_badge')) then
                    local setter,measure=result.set_font_size,result.text_rect
                    function result:set_font_size(s) setter(self,math.floor(s*1e5+.5)/1e5) end
                    function result:text_rect() measures=measures+1; return measure(self) end
                end
                return result
            end
            take('diamonds',2); assert(badge_text(R._root_panel)=='Bijoux · $300' and not mgr._hud_temp.shows)
            local n=measures; assert(n>=2)
            for i=1,130 do frame(1.06+i/60) end
            assert(measures==n and R._root_panel:child('kyohud_carry_throw_hint'):visible())
        ''')

    def test_cannot_claim_open_when_the_owned_ink_is_clipped(self):
        lua = runtime()
        lua.execute('''
            local root=R._root_panel; local panel=getmetatable(root); local create=panel.text
            function panel:text(cfg)
                local result=create(self,cfg)
                if cfg and cfg.name=='label' and self:name()=='kyohud_carry_badge' then
                    function result:set_shape(x,y,w,h) self._x,self._y,self._w,self._h=x,y,1,h end
                end
                return result
            end
            take('gold',2); frame(1.06)
            assert(badge_text(root)==nil and announcement:visible() and mgr._hud_temp.shows==1,'one readable renderer')
            assert(P:verify())
        ''')

    def test_carry_sync_during_flight_updates_value_without_skipping_to_landing(self):
        lua = runtime()
        lua.execute('''
            take('diamonds',1); frame(1.06); frame(2.16); local b=P._carry_badge.root
            local x=b:x()+b:w()/2; local hint=R._root_panel:child('kyohud_carry_throw_hint'); assert(not hint:visible())
            pm:set_synced_carry(me,'diamonds',2); frame(2.22)
            assert(badge_text(R._root_panel)=='Bijoux · $300' and b:x()+b:w()/2>x and not hint:visible(),'stay in flight')
            frame(2.57); assert(hint:visible() and not announcement:visible())
        ''')

    def test_resize_mid_flight_retargets_same_badge_without_restarting(self):
        lua = runtime()
        lua.execute('''
            take('gold',2); frame(1.06); frame(2.20); local b=P._carry_badge.root
            panel_double:set_shape(21,8,1280,720); mgr:resolution_changed(); frame(2.31)
            local root=R._root_panel; local hint=root:child('kyohud_carry_throw_hint'); local x=b:x()+b:w()/2
            assert(root:child('kyohud_carry_badge')==b and x>root:w()/2 and not hint:visible())
            frame(2.561); local x1=b:x()+b:w()/2
            assert(math.abs(x-(root:w()/2+x1)/2)<.51 and math.abs(b:x()+b:w()-P._root:x()-P._root:w())<.51)
            assert(hint:visible() and not announcement:visible() and P:verify())
        ''')

    def test_native_handoff_can_recover_a_previously_unknown_price(self):
        lua = runtime()
        lua.execute('''
            local price=managers.loot.get_real_value; managers.loot.get_real_value=function() return nil end
            take('gold',2); local root=R._root_panel; assert(badge_text(root)=='Or')
            managers.loot.get_real_value=price; kyohud.settings.enable_player=false; R:refresh_settings(mgr)
            assert(badge_text(root)==nil and announcement:visible() and mgr._hud_temp.value==400 and mgr._hud_temp.shows==1)
            assert(pm:get_my_carry_data().carry_id=='gold' and managers.loot:get_secured_bags_amount(false)==0)
        ''')

    def test_loot_follows_real_local_loadout_and_its_temporary_row(self):
        lua, *loaded = _crew_lua()
        self.assertTrue(all(loaded))
        # Equipment's fixture supplies a minimal local-only session. Use the existing crew session.
        lua.execute('function managers.network:session() return self._session end')
        lua.execute(LOOTMANAGER_FIXTURE)
        lua.execute(NATIVE)
        lua.globals().RequiredScript = HUD
        lua.execute((ROOT / 'lua/hud/carry.lua').read_text(encoding='utf-8-sig'))
        lua.execute('''
            local R,P,W,E=kyohud.hud.runtime,kyohud.hud.player,kyohud.hud.weapons,kyohud.hud.equipment
            local s=kyohud.settings; s.enable_hud_foundation,s.enable_player,s.enable_weapons,s.enable_equipment=true,true,true,true
            s.enable_crew,s.hud_scale=true,1; panel_double:set_shape(0,0,1920,1080)
            local u1,b1=make_weapon('new_m1014'); b1:_native_set_ammo(8,6,32,40); b1:_native_set_fire_mode('auto')
            local u2,b2=make_weapon('new_m16'); b2:_native_set_ammo(30,25,120,150); b2:_native_set_fire_mode('single')
            inventory:_native_set_slot(1,u1); inventory:_native_set_slot(2,u2); inventory:_native_set_equipped(2)
            pm:_native_set_equipment('doctor_bag',{1}); pm._equipment.selected_index=1
            pm:_native_set_grenades('pocket',1,2); _native_set_projectile_tweak('pocket',{ability=true,base_cooldown=30})
            pm:_native_set_specials('cable_tie',{3}); _game_clock:set_time(1000); pm:_native_set_replenish_timer(1017)
            mgr:set_teammate_condition(4,'mugshot_normal',''); dispatch(HUDManager,'set_teammate_condition',mgr,4,'mugshot_normal','')
            R:mount(mgr); R:refresh_settings(mgr); R:update(mgr,1,.05)
            take('diamonds',2); R:update(mgr,1.06,.05); R:update(mgr,2.60,.05)
            local b=P._carry_badge.root; local gy=P._root:y()+P._gauge.root:y()
            local y,gap=b:y(),E._root:y()-b:y()-b:h()
            assert(gap>0 and E._root:y()<W._root:y() and E._temporal_height>0 and P._exp_condition_text=='')
            _game_clock:set_time(1020); pm:_native_set_replenish_timer(nil); R:update(mgr,3,.05)
            assert(b:y()>y and E._temporal_height==0 and math.abs(E._root:y()-b:y()-b:h()-gap)<.01)
            assert(P._root:y()+P._gauge.root:y()==gy and badge_text(R._root_panel)=='Bijoux · $300')
            assert(P:verify() and W:verify() and E:verify() and kyohud.hud.crew:_verify_render())
        ''')

    def test_lost_player_canvas_cannot_leave_an_orphan_or_remove_a_foreign_replacement(self):
        lua = runtime()
        lua.execute('''
            kyohud.settings.enable_crew=false; R:refresh_settings(mgr); take('gold',1); frame(1.06)
            local parent=R._root_panel; local badge=parent:child('kyohud_carry_badge'); assert(badge:visible())
            local name=P._root:name(); parent:remove(P._root); local other=parent:panel({name=name,w=16,h=16})
            frame(1.12); assert(not alive(badge) and not parent:child('kyohud_carry_badge'))
            assert(other:visible() and other:w()==16 and parent:child(name)==other and announcement:visible())
            parent:remove(other); frame(1.18); assert(P:verify() and badge_text(parent)==nil and mgr._hud_temp.shows==1)
            release(false); finish_stock_close(); take('gold',1); assert(badge_text(parent)=='Or · $200')
        ''')

    def test_manager_destroy_forgets_carry_without_calling_the_diesel_widgets(self):
        for state, lost_root in [('in flight', False), ('docked', True), ('already thrown', True)]:
            with self.subTest(state=state):
                lua = runtime(before_hooks='''
                    function HUDManager:destroy() self.destroy_calls=(self.destroy_calls or 0)+1 end
                ''')
                lua.globals().state, lua.globals().lost_root = state, lost_root
                touches = lua.execute('''
                    take('gold',2); frame(1.06); frame(2.26)
                    local carry, parent = kyohud.hud.carry, R._root_panel
                    local owner, badge, hint = carry._local, P._carry_badge.root, P._carry_badge.hint
                    assert(owner.claimed and owner.progress>0 and badge:visible() and not hint:visible())
                    if state~='in flight' then frame(2.66); assert(hint:visible()) end
                    if state=='already thrown' then release(false); assert(not badge:visible() and not carry._local) end
                    if lost_root then panel_double:remove(parent) end
                    assert(alive(parent)==not lost_root and alive(badge)==not lost_root and alive(hint)==not lost_root)

                    -- Count attempts outside pcall: a caught Lua error is not protection from a Diesel AV.
                    local calls={}
                    local function stale(method) calls[#calls+1]=method; error('retiring GUI: '..method) end
                    for _, node in ipairs({hint,badge}) do
                        local methods=getmetatable(node)
                        setmetatable(node,{__index=function(self,key)
                            if type(methods[key])=='function' then stale(self._name..':'..key) end
                            return methods[key]
                        end})
                    end
                    local child, remove=parent.child, parent.remove
                    function parent:child(name)
                        if name==hint._name or name==badge._name then stale('parent:child '..name) end
                        return child(self,name)
                    end
                    function parent:remove(node)
                        if node==hint or node==badge then stale('parent:remove '..node._name) end
                        return remove(self,node)
                    end
                    mgr:destroy(); mgr:destroy() -- production PreHook, then original; tolerate repeated teardown
                    assert(mgr.destroy_calls==2 and not mgr._hud_temp.shows)
                    assert(not carry._local and not owner.claimed and not owner.progress and not owner.started)
                    assert(not P._carry_badge and not P._carry_text and not P._carry_stack and not P._carry_present_due)
                    assert(not P._root and not R._root_panel and not alive(badge) and not alive(hint))
                    return table.concat(calls,', ')
                ''')
                self.assertEqual(touches, '')

    def test_live_unmount_skips_stale_carry_widgets_but_releases_the_attached_sibling(self):
        for name, dead in [('kyohud_carry_throw_hint', True), ('kyohud_carry_badge', False)]:
            with self.subTest(replaced=name, dead=dead):
                lua = runtime()
                lua.globals().name, lua.globals().dead = name, dead
                attempts = lua.execute('''
                    take('gold',2); frame(1.06); frame(2.66)
                    local parent, b=R._root_panel,P._carry_badge
                    assert(b.root:visible() and b.hint:visible())
                    local stale=parent:child(name); local sibling=stale==b.hint and b.root or b.hint
                    if dead then parent:remove(stale) end
                    -- Either a dead handle, or a stale one that still tests alive but isn't the named child.
                    local foreign=parent:panel({name=name,w=37,visible=true})
                    assert(alive(stale)==not dead and parent:child(name)==foreign and foreign~=stale)
                    local calls=0; function stale:parent() calls=calls+1; error('stale carry handle') end
                    kyohud.settings.enable_player=false; R:refresh_settings(mgr); R:refresh_settings(mgr)
                    assert(R._root_panel==parent and P._carry_badge==nil and not alive(sibling))
                    assert(parent:child(name)==foreign and alive(foreign) and foreign:visible() and foreign:w()==37)
                    assert(announcement:visible() and mgr._hud_temp.shows==1 and pm:get_my_carry_data().carry_id=='gold')
                    return calls
                ''')
                self.assertEqual(attempts, 0)

    def test_carry_and_local_pickup_layout_relays_are_registered_once(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(STUBS)
        lua.execute(ROSTER_SETUP)
        lua.execute(LOOTMANAGER_FIXTURE)
        lua.execute(NATIVE)
        src = (ROOT / 'lua/hud/carry.lua').read_text(encoding='utf-8-sig')
        lua.globals().RequiredScript = 'lib/managers/playermanager'
        lua.execute(src)
        self.assertEqual(lua.eval('#Hooks._all'), 0)
        lua.globals().RequiredScript = HUD
        lua.execute(src)
        lua.execute('owner_table=kyohud.hud.carry._owners; owner_key={}; owner_table[owner_key]=true')
        lua.execute(src)
        self.assertTrue(lua.eval('Kyosh1roHUD==kyohud and kyohud.hud.carry._owners==owner_table and owner_table[owner_key]'))
        self.assertCountEqual([(e['method'],e['id']) for e in lua.eval('Hooks._all').values()], [
            ('show_carry_bag','override'), ('temp_hide_carry_bag','KyoHUD_Carry_LocalHide'),
            ('set_teammate_carry_info','KyoHUD_Carry_PeerShow'), ('remove_teammate_carry_info','KyoHUD_Carry_PeerHide'),
            ('add_teammate_special_equipment','KyoHUD_Carry_PickupAdded'),
            ('remove_teammate_special_equipment','KyoHUD_Carry_PickupRemoved'),
            ('clear_player_special_equipments','KyoHUD_Carry_PickupsCleared'),
            ('set_throw_bag_text','KyoHUD_Carry_ThrowBinding'),
        ])

    def test_conflicting_child_and_missing_atlas_yield_only_the_badge(self):
        lua = runtime()
        lua.execute('''
            local foreign=R._root_panel:panel({name='kyohud_carry_badge',x=7,y=3,w=8,h=6,visible=true})
            local has=DB.has; DB.has=function() return false end
            take('gold',1); pm:set_synced_carry(remote,'diamonds',1); frame(1.06)
            assert(R._root_panel:child('kyohud_carry_badge')==foreign and not foreign:child('label'))
            assert(foreign:visible() and foreign:x()==7 and foreign:y()==3 and foreign:w()==8 and foreign:h()==6)
            assert(not C._cards[2].root:child('kyohud_carry_badge') and P:verify() and C:_verify_render())
            assert(announcement:visible() and native_bag:visible() and native_value:text()=='$150')
            R._root_panel:remove(foreign); DB.has=has; frame(1.12) -- fixture releases its sentinel
            assert(badge_text(R._root_panel)==nil and announcement:visible() and badge_text(C._cards[2].root)=='Carrying : Bijoux – $150')
            release(false); finish_stock_close(); take('gold',1); assert(badge_text(R._root_panel)=='Or · $200')
        ''')

    def test_client_distinguishes_peer_number_native_slot_and_card_position(self):
        lua = runtime('''
            local Peer=getmetatable(me)
            me,remote=Peer:new(3,'Client',10,0,nil),Peer:new(1,'Host',20,0,nil)
            session=getmetatable(session):new(me); managers.network._session=session
            session:_register_peer(me); session:_register_peer(remote)
            local ch=managers.criminals:characters(); ch[1].peer_id=3
            ch[2].peer_id,ch[2].data.panel_id=1,3; ch[3].data.panel_id=2; ch[4].taken=false
            mgr._teammate_panels[2]._ai,mgr._teammate_panels[2]._peer_id=true,nil
            mgr._teammate_panels[3]._ai,mgr._teammate_panels[3]._peer_id=false,1
            mgr._hud.teammate_panels_data[1].taken=false
            Network={is_server=function() return false end, is_client=function() return true end}
        ''')
        lua.execute('''
            take('diamonds',1); pm:set_synced_carry(remote,'gold',2); frame(1.06)
            local native=mgr._teammate_panels[3]._carry_panel
            assert(native:visible() and native:child('value'):text()=='$400')
            assert(C._cards[2]._name_text:text()=='Host' and badge_text(C._cards[2].root)=='Carrying : Or – $400')
            assert(badge_text(C._cards[1].root)==nil and badge_text(R._root_panel)=='Bijoux · $150')
            local guest=getmetatable(me):new(4,'Guest',9,0,nil); session:_register_peer(guest)
            local ch=managers.criminals:characters()[4]
            ch.taken,ch.peer_id,ch.data.ai,ch.data.panel_id=true,4,false,nil
            pm:set_synced_carry(guest,'diamonds',3) -- received before there is a HUD slot
            ch.data.panel_id=mgr:add_teammate_panel(ch.name,guest:name(),false,4)
            assert(ch.data.panel_id==1); frame(1.12)
            assert(C._cards[3]._name_text:text()=='Guest' and badge_text(C._cards[3].root)=='Carrying : Bijoux – $450')
            pm:remove_synced_carry(remote); frame(1.18)
            assert(not native:visible() and badge_text(C._cards[2].root)==nil)
            assert(badge_text(C._cards[3].root)=='Carrying : Bijoux – $450' and badge_text(R._root_panel)=='Bijoux · $150')
        ''')

    def test_rebuild_while_carrying_remounts_only_owned_badges(self):
        lua = runtime()
        lua.execute('''
            take('gold',2); pm:set_synced_carry(remote,'diamonds',1); frame(1.06)
            local p,c=R._root_panel:child('kyohud_carry_badge'),C._cards[2].root:child('kyohud_carry_badge')
            assert(p:visible() and c:visible() and not instruction:visible())
            panel_double:set_shape(0,0,1280,720); mgr:resolution_changed(); frame(1.60)
            assert(R._root_panel:child('kyohud_carry_badge')==p and C._cards[2].root:child('kyohud_carry_badge')==c)
            assert(P._root:y()+P._root:h()<=720 and p:visible() and c:visible())
            mgr:_setup_player_info_hud_pd2(); frame(1.66)
            assert(not alive(p) and not alive(c))
            assert(badge_text(R._root_panel)=='Or · $400' and badge_text(C._cards[2].root)=='Carrying : Bijoux – $150')
            assert(P._root:y()+P._root:h()<=720 and C:_verify_render() and P:verify())
            local docked=R._root_panel:child('kyohud_carry_badge'); local prompt=R._root_panel:child('kyohud_carry_throw_hint')
            assert(docked:x()>R._root_panel:w()/2 and prompt:visible() and not instruction:visible())
            assert(not announcement:visible() and native_bag:visible() and not mgr._hud_temp.shows)
            kyohud.settings.enable_hud_foundation=false; R:refresh_settings(mgr)
            assert(P._root==nil and C._root==nil and not alive(prompt) and mgr._hud_temp.shows==1 and announcement:visible())
            mgr._hud_temp:_animate_show_bag_panel(announcement); assert(instruction:visible() and native_value:text()=='$150')
        ''')

    def test_new_level_and_session_cannot_inherit_the_previous_carriers(self):
        lua = runtime()
        lua.execute('''
            take('gold',2); pm:set_synced_carry(remote,'diamonds',1); frame(1.06)
            assert(badge_text(R._root_panel)=='Or · $400' and badge_text(C._cards[2].root)=='Carrying : Bijoux – $150')
            local old=pm._global.synced_carry
            pm._global.synced_carry={} -- fresh registry from PlayerManager:_setup on the next level
            mgr:init_finalize(); frame(1.12)
            assert(P:verify() and C:_verify_render() and badge_text(R._root_panel)==nil and badge_text(C._cards[2].root)==nil)

            local Peer,Session=getmetatable(me),getmetatable(session)
            me,remote=Peer:new(1,'Next local',10,0,nil),Peer:new(2,'Next remote',10,0,nil)
            session=Session:new(me); session:_register_peer(me); session:_register_peer(remote); managers.network._session=session
            pm._global.synced_carry[me:id()]=old[me:id()]; pm._global.synced_carry[remote:id()]=old[remote:id()]
            mgr:init_finalize(); frame(1.70)
            assert(C._cards[2]._name_text:text()=='Next remote' and P:verify() and C:_verify_render())
            assert(badge_text(R._root_panel)==nil and badge_text(C._cards[2].root)==nil)
            take('diamonds',2); pm:set_synced_carry(remote,'gold',3); frame(1.76)
            assert(badge_text(R._root_panel)=='Bijoux · $300' and badge_text(C._cards[2].root)=='Carrying : Or – $600')
        ''')

    def test_existing_capture_times_carry_publications_and_layout_changes(self):
        lua = runtime()
        lua.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        cycles = "take('gold',1); pm:set_synced_carry(remote,'diamonds',1); release(false); pm:remove_synced_carry(remote)"
        lua.execute(cycles)
        self.assertEqual(lua.eval('clock_reads'), 0)
        _rearm_with_sentinel(lua)
        lua.execute("frame(2); frame(7); assert(R._residual_probe.active)")
        lua.execute("take('gold',1); pm:set_synced_carry(remote,'diamonds',1); frame(7.06); frame(7.07); frame(8.3); frame(8.56)")
        lua.execute("release(false); pm:remove_synced_carry(remote); frame(27.1); assert(R._residual_probe.done)")
        report = lua.eval("table.concat(log_texts,'\\n')")
        self.assertIn('; carry_local_event 2 ', report)
        self.assertIn('; carry_peer_event 2 ', report)
        self.assertIn('; carry_local_layout 1 ', report)
        self.assertIn('; carry_pickup_open 1 ', report)
        self.assertIn('; carry_pickup_land 1 ', report)
        done = lua.eval('clock_reads')
        lua.execute(cycles)
        self.assertEqual(lua.eval('clock_reads'), done)

    def test_unchanged_carriers_do_not_reprice_or_refit(self):
        lua = runtime()
        counts = lua.execute('''
            take('gold',2); pm:set_synced_carry(remote,'diamonds',2); frame(1.06)
            assert(badge_text(R._root_panel)=='Or · $400' and badge_text(C._cards[2].root)=='Carrying : Bijoux – $300')
            local prices,measures=0,0; local value=managers.loot.get_real_value
            function managers.loot:get_real_value(...) prices=prices+1; return value(self,...) end
            for _,parent in ipairs({R._root_panel,C._cards[2].root}) do
                local label=parent:child('kyohud_carry_badge'):child('label'); local measure=label.text_rect
                function label:text_rect() measures=measures+1; return measure(self) end
            end
            local_reads,crew_reads=0,0
            for i=1,40 do frame(1.06+i/60) end -- includes the ordinary roster refresh
            assert(badge_text(R._root_panel)=='Or · $400' and badge_text(C._cards[2].root)=='Carrying : Bijoux – $300')
            return prices,measures,local_reads,crew_reads
        ''')
        self.assertEqual(counts, (0, 0, 0, 0))

    def test_retired_badges_stop_reading_panels_and_are_reused(self):
        lua = runtime()
        touches = lua.execute('''
            take('gold',1); pm:set_synced_carry(remote,'diamonds',1); frame(1.06)
            local p,c=R._root_panel:child('kyohud_carry_badge'),C._cards[2].root:child('kyohud_carry_badge')
            assert(p:visible() and c:visible())
            release(false); pm:remove_synced_carry(remote); frame(1.12)
            assert(not p:visible() and not c:visible() and P._root:h()==P._layout_cache.h)
            local n=0
            for _,b in ipairs({p,c}) do
                for _,method in ipairs({'parent','visible','set_visible'}) do
                    local original=b[method]
                    b[method]=function(...) n=n+1; return original(...) end
                end
            end
            for i=1,20 do frame(1.12+i/60) end
            local idle=n
            take('diamonds',2); pm:set_synced_carry(remote,'gold',2); frame(1.60)
            assert(R._root_panel:child('kyohud_carry_badge')==p and badge_text(R._root_panel)=='Bijoux · $300')
            assert(C._cards[2].root:child('kyohud_carry_badge')==c and badge_text(C._cards[2].root)=='Carrying : Or – $400')
            return idle
        ''')
        self.assertEqual(touches, 0)

    def test_idle_uses_existing_actor_identity_and_never_resolves_loot(self):
        counts = []
        for enabled in (False, True):
            lua = runtime()
            if not enabled:
                lua.execute('kyohud.hud.carry=nil')
            counts.append(lua.execute('''
                local previous=session.local_peer; local n=0
                function session:local_peer() n=n+1; return previous(self) end
                local_reads, crew_reads=0,0
                for i=1,20 do frame(1+i/60) end
                assert(not R._root_panel:child('kyohud_carry_badge') and not C._cards[2].root:child('kyohud_carry_badge'))
                return n,local_reads,crew_reads
            '''))
        self.assertGreater(counts[0][0], 0)  # real actor/palette lookups still ran
        self.assertEqual(counts[1], counts[0])

    def test_disabled_modules_leave_open_local_vanilla_and_seed_remote_when_reenabled(self):
        lua = runtime()
        lua.execute('''
            kyohud.settings.enable_player=false; kyohud.settings.enable_crew=false; R:refresh_settings(mgr)
            local_reads,crew_reads=0,0
            take('gold',1); pm:set_synced_carry(remote,'diamonds',0)
            assert(announcement:visible() and native_bag:visible() and native_value:text()=='$0')
        ''')
        self.assertEqual(lua.eval('local_reads+crew_reads'), 0)
        lua.execute('''
            kyohud.settings.enable_player=true; kyohud.settings.enable_crew=true; R:refresh_settings(mgr); frame(1.06)
            assert(badge_text(R._root_panel)==nil and announcement:visible() and badge_text(C._cards[2].root)=='Carrying : Bijoux – $0')
            release(false); finish_stock_close(); take('gold',1); assert(badge_text(R._root_panel)=='Or · $200')
        ''')

    def test_unavailable_translation_yields_only_badge_unknown_price_is_not_zero(self):
        lua = runtime()
        lua.execute('''
            take('gold',1); frame(1.06); assert(badge_text(R._root_panel)=='Or · $200')
            tweak_data.carry.diamonds.name_id='key_absent'
            local real=managers.localization.text
            function managers.localization:text(k) if k=='key_absent' then return 'ERROR: '..k end; return real(self,k) end
            take('diamonds',1); frame(1.12)
        ''')
        self.assertIsNone(lua.eval('badge_text(R._root_panel)'))
        lua.execute('''
            assert(announcement:visible() and mgr._hud_temp.current=='diamonds' and P:verify())
            release(false); finish_stock_close()
            managers.loot.get_real_value=function() return nil end
            take('gold',1); frame(1.18); assert(badge_text(R._root_panel)=='Or')
        ''')

    def test_very_long_localized_name_keeps_legible_prefix_and_price(self):
        lua = runtime()
        lua.execute('''
            local real=managers.localization.text
            function managers.localization:text(k)
                if k=='hud_carry_gold' then return string.rep('Émeraude ',20) end
                return real(self,k)
            end
            pm:set_synced_carry(remote,'gold',2); frame(1.06)
        ''')
        label = lua.eval('badge_text(C._cards[2].root)')
        self.assertIsInstance(label, str)
        self.assertTrue(label.startswith('Carrying : Émeraude') and label.endswith('... – $400'), label)
        lua.execute('''
            local r=C._cards[2].root:child('kyohud_carry_badge'); local label=r:child('label')
            local _,_,w,h=label:text_rect(); assert(w<=label:w()+.01 and h<=label:h()+.01 and label:font_size()>=12)
            assert(native_value:text()=='$400' and C:_verify_render())
        ''')

    def test_simultaneous_local_and_peer_independent_of_status_and_secured_count(self):
        lua = runtime('kyohud.settings.enable_mission=true')
        lua.execute('''
            local M=kyohud.hud.mission
            counter=M._bags_prim
            assert(M._root_panel:visible() and counter:visible() and counter:text()=='0')
            ally_card=C._cards[2]; local root=ally_card.root
            footer=C._root:y()+root:y()+ally_card._backdrop:y()+ally_card._backdrop:h()
            take('diamonds',2); pm:set_synced_carry(remote,'gold',3); frame(1.06)
            assert(native_bag:visible() and native_value:text()=='$600' and not announcement:visible())
        ''')
        self.assertEqual(lua.eval('badge_text(ally_card.root)'), 'Carrying : Or – $600')
        lua.execute('''
            assert(badge_text(R._root_panel)=='Bijoux · $300' and badge_text(C._cards[1].root)==nil)
            local root,bg=ally_card.root,ally_card._backdrop; local badge=root:child('kyohud_carry_badge')
            assert(badge:y()+badge:h()<=ally_card._name_text:y() and math.abs(C._root:y()+root:y()+bg:y()+bg:h()-footer)<.01)
            mgr:set_teammate_condition(2,'mugshot_downed','À terre'); frame(1.12)
            assert(ally_card._status_text:visible() and ally_card._status_text:text()=='À terre')
            assert(badge_text(root)=='Carrying : Or – $600' and badge:y()>=ally_card._state_bg:y()+ally_card._state_bg:h())
            assert(counter:visible() and counter:text()=='0')
            release(true); frame(1.18)
            assert(badge_text(R._root_panel)==nil and badge_text(root)=='Carrying : Or – $600' and counter:text()=='1')
            pm:remove_synced_carry(remote); frame(1.24)
            assert(not native_bag:visible() and badge_text(root)==nil and counter:text()=='1' and C:_verify_render() and P:verify())
        ''')

    def test_arrival_replay_before_panel_id_and_reused_slot(self):
        lua = runtime("pm._global.synced_carry[2]={carry_id='gold',multiplier=2}")
        self.assertEqual(lua.eval('badge_text(C._cards[2].root)'), 'Carrying : Or – $400')
        lua.execute('''
            local ch=managers.criminals:characters()[2]
            local panel=mgr._teammate_panels[2]
            local old=pm._global.synced_carry[2]
            session._peers[2]=nil; pm._global.synced_carry[2]=nil
            mgr:remove_teammate_panel(2); ch.taken=false; ch.data.panel_id=nil; frame(1.06)
            assert(badge_text(C._cards[2].root)==nil)
            local peer=getmetatable(me):new(2,'Other player',10,0,nil)
            session:_register_peer(peer); ch.taken=true
            -- A stale table replay is not a new occupant's carry proof.
            pm._global.synced_carry[2]=old
            local slot=mgr:add_teammate_panel(ch.name,peer:name(),false,2)
            assert(slot==2 and panel==mgr._teammate_panels[slot] and native_bag:visible() and ch.data.panel_id==nil)
            ch.data.panel_id=slot; frame(1.12)
            assert(C._cards[2]._name_text:text()=='Other player' and badge_text(C._cards[2].root)==nil)
            pm:set_synced_carry(peer,'diamonds',1); frame(1.18)
            assert(badge_text(C._cards[2].root)=='Carrying : Bijoux – $150' and badge_text(R._root_panel)==nil)
            -- An actual arriving carrier: replay happens inside native add, before the next 0.5s poll.
            mgr:remove_teammate_panel(2); ch.data.panel_id=nil
            local newest=getmetatable(me):new(2,'Third',4,0,nil); session:_register_peer(newest)
            pm._global.synced_carry[2]={carry_id='gold',multiplier=3}
            ch.data.panel_id=mgr:add_teammate_panel(ch.name,newest:name(),false,2); frame(1.24)
            assert(C._cards[2]._name_text:text()=='Third' and badge_text(C._cards[2].root)=='Carrying : Or – $600')
        ''')

    def test_local_pickup_throw_and_bank_separate_from_native_announcement(self):
        lua = runtime()
        self.assertIsNone(lua.eval('badge_text(R._root_panel)'))
        lua.execute("take('diamonds', 2); frame(1.06)")
        self.assertTrue(lua.eval("not announcement:visible() and pm:get_my_carry_data().carry_id=='diamonds' and managers.loot:get_secured_bags_amount(false)==0"))
        self.assertEqual(lua.eval('badge_text(R._root_panel)'), 'Bijoux · $300')
        lua.execute('''
            local root=R._root_panel; local badge=root:child('kyohud_carry_badge')
            local gauge_y=P._root:y()+P._gauge.root:y()
            assert(badge:y()>=0 and badge:y()+badge:h()<gauge_y)
            assert(root:y()+root:h()<=panel_double:h() and badge_text(C._cards[2].root)==nil)
            local hint=root:child('kyohud_carry_throw_hint'); frame(1.12); assert(not hint:visible())
            release(false); frame(1.18)
            assert(badge_text(root)==nil and not announcement:visible() and not hint:visible() and not instruction:visible())
            assert(managers.loot:get_secured_bags_amount(false)==0 and mgr._hud_temp.current==nil)
            take('gold',1); frame(1.24)
            assert(badge_text(root)=='Or · $200' and root:child('kyohud_carry_badge')==badge)
            release(true); frame(1.30)
            assert(managers.loot:get_secured_bags_amount(false)==1 and badge_text(root)==nil)
            assert(P:verify() and P._root:y()+P._gauge.root:y()==gauge_y)
        ''')
