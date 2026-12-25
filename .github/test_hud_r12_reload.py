"""Local ammunition: native colour resets alpha, including on an inactive gun.

Actual desktop writer and relays; only weapon mechanics and Diesel are doubles.
Covers the local half of copycat, not the killfeed or a network participant.
"""
import os
import unittest
from pathlib import Path

from test_hud_firemode_handoff import mounted
from test_hud_r12_ammo import COMMON
from test_hud_r12_perks import load, methods
from test_hud_r12_side_effects import dispatcher


ROOT = Path(__file__).resolve().parents[1]
SEAM = ROOT / 'lua/hud/perk_native_writes.lua'


def armed():
    relay = methods('managers/hudmanagerpd2.lua', 'HUDManager:set_teammate_ammo_amount', 'HUDManager:set_ammo_amount')
    writer = methods('managers/hud/hudteammate.lua', 'HUDTeammate:set_ammo_amount_by_type')
    seam = SEAM.read_text('utf-8-sig')
    vm = mounted(SURFACE + dispatcher() + f"""
        assert(loadstring([====[{relay}]====], '@lib/managers/hudmanagerpd2.lua'))()
        assert(loadstring([====[{writer}]====], '@lib/managers/hud/hudteammate.lua'))()
        native_amount=HUDTeammate.set_ammo_amount_by_type
        for _,id in ipairs({{'lib/managers/hud/hudteammate','lib/managers/hudmanagerpd2'}}) do
            RequiredScript=id
            assert(loadstring([====[{seam}]====], '@mods/kyodev/lua/hud/perk_native_writes.lua'))()
            assert(not installed or installed==HUDTeammate.set_ammo_amount_by_type)
            installed=HUDTeammate.set_ammo_amount_by_type
        end
        assert(installed~=native_amount)
    """)
    vm.execute('PlayerManager=managers.player;pm=managers.player;PropertyManager={};TemporaryPropertyManager={}')
    load(vm, 'PlayerManager', 'managers/playermanager.lua',
         'update_synced_ammo_info_to_peers set_synced_ammo_info on_killshot set_property get_property '
         'activate_temporary_property get_temporary_property')
    load(vm, 'PropertyManager', 'utils/propertymanager.lua', 'init get_property set_property')
    load(vm, 'TemporaryPropertyManager', 'utils/temporarypropertymanager.lua', 'init activate_property get_property')
    vm.execute(COMMON + PLAYER + OBSERVE)
    return vm


SURFACE = '''
    -- bind the native class rather than the instance double of the selector harness
    entry.set_ammo_amount_by_type=nil;entry._id=HUDManager.PLAYER_PANEL
    local wrap=Color
    local function tint(...)
     local t=wrap(...);function t:with_alpha(a) return wrap(a,self.r,self.g,self.b) end;return t
    end
    Color=setmetatable({white=tint(1,1,1)},{__call=function(_,...)return tint(...)end})
    math.round=function(v) return math.floor(v+.5) end
    totals={};native_inks=0
    for i,leaf in ipairs(clips) do
        leaf:parent():bitmap({name='bg'}):set_alpha(.81)
        totals[i]=leaf:parent():child('ammo_total')
        for _,p in ipairs({leaf,totals[i]}) do
            p:set_alpha(.6)
            local paint=p.set_color
            function p:set_color(c) native_inks=native_inks+1;return paint(self,c) end
        end
    end
'''

PLAYER = '''
    local function ignore() end
    CopDamage={is_civilian=function(t) return t=='civilian' end}
    cop={base=function() return {_tweak_table='cop'} end,brain=function() return {} end,movement=function() return move end}
    move={};move.m_pos=function() return 0 end;distance=10;mvector3={distance_sq=function() return distance*distance end}
    pm._message_system={notify=ignore};pm._num_kills=0;pm._SHOCK_AND_AWE_TARGET_KILLS=5
    managers.modifiers={run_func=ignore,modify_value=function(_,k,v) return v end}
    function pm:get_current_state() return {_equipped_unit=gun} end
    tweak_data.upgrades={close_combat_distance=1800};tweak_data.upgrades.on_killshot_cooldown=1
    Message={};Application={time=function() return 100 end};pm._properties=PropertyManager;PropertyManager:init()
    function pm:has_category_upgrade() return false end;function pm:has_activate_temporary_upgrade() return false end
    function pm:upgrade_value(cat,k,default) return default or 0 end
    function player_unit:movement() return move end
    function player_unit:character_damage() return nil end
    local session={};managers.network={session=function() return session end};local peer={id=function() return 3 end};function session:local_peer() return peer end
    packets=0;reloaded=0;beep=0
    function session:send_to_peers_synched(name,i,cap,clip,total,max)
        assert(name=='sync_ammo_amount');packets=packets+1;wire=table.concat({i,cap,clip,total,max},',') end
    managers.criminals={character_by_peer_id=function(_,id) assert(id==3);return {taken=true,data={panel_id=HUDManager.PLAYER_PANEL}} end}
    pm._global={synced_ammo_info={}}
    managers.statistics={reloaded=function() reloaded=reloaded+1 end}
    function player_unit:sound() return {play=function(_,name) assert(name=='perkdeck_activate');beep=beep+1 end} end
    function inventory:unit_by_selection(i) return self:available_selections()[i].unit end
    for i,b in ipairs({base1,base2}) do
     function b:selection_index() return i end
     function b:can_reload() local cap,clip,total=self:ammo_info();return clip<cap and clip<total end
     function b:on_reload() local cap,clip,total,max=self:ammo_info();self:_native_set_ammo(cap,math.min(cap,total),total,max) end
    end
    pm._has_primary_reload_secondary=true;pm._has_secondary_reload_primary=true;gun=unit2
    function kill(id) pm:on_killshot(cop,'bullet',false,id or gun:base():get_name_id()) end
    pm._temporary_properties=TemporaryPropertyManager;TemporaryPropertyManager:init()
    pm._has_primary_reload_swap_secondary=true;pm._has_secondary_reload_swap_primary=true
'''

OBSERVE = '''
    m=mgr;RT=R;e=mgr._teammate_panels[HUDManager.PLAYER_PANEL]
    local initial=assert(R._h5_groups.local_p_w)
    local held=initial.generation
    local function expect(p,raw,native)
        assert(p:text()==raw,'native text '..p:text())
        assert(exposed(p)==native,'unexpected native visibility '..raw..' alpha='..p:alpha())
    end
    function digits(i,clip,reserve,clip_band,total_band)
        local c=assert(W._cards[i]);assert(exposed(c._clip_text) and exposed(c._reserve_text))
        ink(c._clip_text,clip_band or 'normal',clip)
        ink(c._reserve_text,total_band or 'normal',reserve)
    end
    function one(i,clip,total,reserve,clip_band,total_band)
        expect(clips[i],clip,false);expect(totals[i],total,false)
        digits(i,clip,reserve,clip_band,total_band)
        assert(R._h5_groups.local_p_w==initial and initial.generation==held and W:verify())
    end
    function publish(i,cap,n,t,max)
        local b=i==1 and base1 or base2
        b:_native_set_ammo(cap,n,t,max)
        mgr:set_teammate_ammo_amount(HUDManager.PLAYER_PANEL,i,b:ammo_info())
    end
    function restored(i,clip,total)
        expect(clips[i],clip,true);expect(totals[i],total,true)
        assert(not R._h5_groups.local_p_w)
        assert(not W._root or not alive(W._root) or not exposed(W._root))
    end
'''


class PortableRelay(unittest.TestCase):
    def test_native_parent_mismatch_never_requalifies_a_partial_pair(self):
        for fault in ('ammo_clip', 'ammo_total', 'bg', 'slot'):
            with self.subTest(fault=fault):
                v = self.vm()
                v.globals().fault = fault
                v.execute('''
                    local slot=clips[1]:parent();local p=fault=='slot' and slot or slot:child(fault)
                    local parent=p.parent;local t=W._cards[1]._clip_text
                    publish(1,8,2,4,40);one(1,'002','004','002','low','low');assert(p==slot or p:alpha()==0)
                    p.parent=function() return panel_double end
                    for _,at in ipairs({1.01,1.08,1.69}) do
                        R:update(mgr,at,.01)
                        assert(not exposed(t) and exposed(clips[1]) and exposed(totals[2]),'invalid native binding renewed')
                        assert(not (R._h5_groups and R._h5_groups.local_p_w) and exposed(tabs[2]))
                    end
                    p.parent=parent;R:update(mgr,1.75,.06)
                    digits(1,'002','002','low','low');assert(W._cards[1]._clip_text==t and not exposed(clips[1]))
                ''')

    def test_background_conflict_is_not_a_stock_text_recolour(self):
        for event in (True, False):
            with self.subTest(event=event):
                v = self.vm()
                v.globals().event = event
                v.execute('''
                    local slot=clips[1]:parent();local bg=slot:child('bg');assert(bg:alpha()==0)
                    publish(1,8,2,4,40);one(1,'002','004','002','low','low');bg:set_alpha(.37)
                    if event then publish(2,30,18,119,150) else R:update(mgr,1.01,.01) end
                    for _,at in ipairs({1.07,1.7}) do
                        assert(not exposed(W._root) and bg:alpha()==.37 and exposed(clips[1]))
                        R:update(mgr,at,.06)
                        assert(not exposed(W._root) and bg:alpha()==.37,'background illegally reclaimed')
                    end
                    slot:remove(bg);local new=slot:bitmap({name='bg'});new:set_alpha(.91)
                    R:update(mgr,1.76,.06);digits(1,'002','002','low','low')
                    assert(new:alpha()==0 and not exposed(clips[1]));disable();assert(new:alpha()==.91)
                ''')

    def test_padding_is_not_repainted_on_identical_publications_but_follows_actual_text(self):
        vm = self.vm()
        vm.execute('''
            local c=W._cards[1];local p=c._clip_text;local q=c._reserve_text
            publish(1,8,2,4,40);one(1,'002','004','002','low','low')
            local ap,bp=p.paints,q.paints
            publish(1,8,2,4,40);one(1,'002','004','002','low','low')
            R:update(mgr,1.06,.06)
            assert(p.paints==ap and q.paints==bp,'stable prefix repainted')
            local function padded(t)
                assert(t._ranges and t._ranges[1] and t._ranges[2] and not t._ranges[3],'prefix or significant digit')
            end
            padded(p);padded(q)
            p:set_text('999');publish(1,8,2,4,40);one(1,'002','004','002','low','low');padded(p)
            assert(p.paints==ap+1 and q.paints==bp)
            publish(1,2,2,4,4);one(1,'002','004','002');padded(p);padded(q)
            publish(1,120,110,222,300);one(1,'110','222','112');assert(not p._ranges and not q._ranges)
            publish(1,8,2,4,40);one(1,'002','004','002','low','low');padded(p);padded(q)
        ''')

    def test_inactive_slot_conflict_invalidates_the_visible_pair_on_the_other_publish(self):
        vm = self.vm()
        vm.execute('''
            publish(1,8,4,30,40);one(1,'004','030','026');digits(2,'025','095')
            totals[1]:set_alpha(.48);publish(2,30,23,113,150)
            assert(not exposed(W._root) and totals[1]:alpha()==.48 and exposed(clips[2]),'other weapon still paired')
            R:update(mgr,1.02,.02);R:update(mgr,1.07,.05)
            assert(totals[1]:alpha()==.48 and exposed(clips[2]) and not exposed(W._root))
        ''')

    def test_detached_or_transparent_owned_content_cannot_qualify_the_pair(self):
        for fault in ('detached', 'transparent', 'ancestor', 'badge'):
            with self.subTest(fault=fault):
                vm = self.vm()
                vm.globals().fault = fault
                vm.execute('''
                    local c=W._cards[1];local t=c._reserve_text;local p=t.parent
                    local root=R._parent_panel;local badge=W._cards[2]._mode_text
                    digits(1,'006','026');assert(exposed(badge))
                    if fault=='detached' then t.parent=function() return panel_double end
                    elseif fault=='badge' then badge.parent=function() return panel_double end
                    elseif fault=='ancestor' then root:set_visible(false)
                    else c._root:set_alpha(0) end
                    publish(1,8,2,4,40)
                    assert(not W._root:visible() and not R._h5_groups.local_p_w,'unreadable counters certified')
                    t.parent=p;badge.parent=nil;root:set_visible(true);c._root:set_alpha(1)
                    R:update(mgr,1.065,.065);digits(1,'002','002','low','low')
                    assert(W._cards[1]._reserve_text==t and not exposed(clips[1]))
                ''')

    def test_unrelated_write_between_publications_yields_until_the_leaf_changes(self):
        vm = self.vm()
        vm.execute('''
            publish(1,8,3,22,40);one(1,'003','022','019')
            local leaf=clips[1];local slot=leaf:parent();local t=W._cards[1]._clip_text
            leaf:set_alpha(.41)
            local previous=1
            for _,time in ipairs({1.01,1.07,1.7}) do
                R:update(mgr,time,time-previous);previous=time
                assert(not exposed(W._root) and leaf:alpha()==.41 and exposed(totals[1]),'external alpha lost')
                assert(not (R._h5_groups and R._h5_groups.local_p_w) and exposed(tabs[2]))
            end
            slot:remove(leaf);clips[1]=slot:text({name='ammo_clip'})
            clips[1]:set_alpha(.81);R:update(mgr,1.76,.06)
            digits(1,'003','019');assert(not exposed(clips[1]) and W._cards[1]._clip_text==t)
            disable();assert(clips[1]:alpha()==.81)
        ''')

    def test_silent_fresh_acquisition_refusal_is_not_a_persistent_conflict(self):
        vm = self.vm()
        vm.execute('''
            digits(2,'025','095');local p=clips[1];local setter=p.set_alpha
            local t=W._cards[2]._clip_text;local text=t.set_text
            t.set_text=function() end;publish(2,30,19,97,150);restored(2,'019','097');t.set_text=text
            p.set_alpha=function() end;R:update(mgr,1.06,.06)
            assert(exposed(p) and exposed(totals[2]) and not exposed(t),'failed acquisition left two views')
            p.set_alpha=setter;R:update(mgr,1.12,.06)
            digits(2,'019','078');assert(W._cards[2]._clip_text==t and not exposed(p))
        ''')

    def test_no_assumption_about_unknown_writer_or_alpha_preserving_colour(self):
        for stock in (False, True):
            with self.subTest(stock=stock):
                vm = self.vm() if stock else self.vm('@mods/other/writer.lua')
                vm.globals().stock = stock
                vm.execute('''
                    digits(1,'006','026')
                    if stock then
                        for _,p in ipairs({clips[1],totals[1]}) do
                            local color=p.set_color
                            p.set_color=function(self,c) local a=self:alpha();color(self,c);self:set_alpha(a) end
                        end
                    end
                    publish(1,8,3,10,40);assert(native_inks==2)
                    if not stock then
                        restored(1,'003','010');R:update(mgr,1.06,.06);restored(1,'003','010')
                    else
                        one(1,'003','010','007');disable();assert(clips[1]:alpha()==.6 and totals[1]:alpha()==.6)
                    end
                ''')

    @staticmethod
    def vm(source='@lib/managers/hud/hudteammate.lua'):
        seam = SEAM.read_text('utf-8-sig')
        vm = mounted(SURFACE + f'''
            assert(loadstring([==[
                function HUDTeammate:set_ammo_amount_by_type(kind, cap, clip, total, maximum, slot)
                    slot = slot or self._player_panel:child('weapons_panel'):child(kind..'_weapon_panel')
                    for _,key in ipairs({{'ammo_clip','ammo_total'}}) do
                        local p=slot:child(key)
                        p:set_text(string.format('%03d',key=='ammo_clip' and clip or total))
                        p:set_color(Color.white)
                    end
                    return true,nil,maximum,nil
                end
            ]==], '{source}'))()
            RequiredScript='lib/managers/hud/hudteammate'
            assert(loadstring([====[{seam}]====], '@mods/kyodev/lua/hud/perk_native_writes.lua'))()
        ''')
        vm.execute(COMMON + OBSERVE)
        return vm

    def test_relay_before_the_throttle_then_recover_and_preserve_returns(self):
        vm = self.vm()
        vm.execute('''
            digits(1,'006','026');digits(2,'025','095')
            publish(1,8,2,4,40);one(1,'002','004','002','low','low')
            R:update(mgr,1.01,.01);one(1,'002','004','002','low','low')
            local function result(a,b,c,d,...) assert(a and b==nil and c==150 and d==nil and select('#',...)==0) end
            local function check(...) assert(select('#',...)==4);result(...) end
            base2:_native_set_ammo(30,18,104,150)
            check(e:set_ammo_amount_by_type('primary',base2:ammo_info()))
            one(2,'018','104','086');assert(native_inks==4)
            managers.player.current_state=function() return 'player_turret' end
            publish(1,0,0,0,0);restored(1,'000','000');restored(2,'018','104')
            managers.player.current_state=function() return 'standard' end
            publish(1,8,6,32,40);R:update(mgr,1.065,.055)
            digits(1,'006','026');digits(2,'018','086');assert(not exposed(clips[1]))
            disable();restored(1,'006','032');restored(2,'018','104')
        ''')

    def test_writer_cannot_hide_a_different_absolute_tuple_or_a_hidden_root(self):
        for fault in ('mismatch', 'foundation', 'alpha', 'peer'):
            with self.subTest(fault=fault):
                vm = self.vm()
                vm.globals().fault = fault
                vm.execute('''
                    digits(2,'025','095')
                    if fault=='peer' then
                        local peer=setmetatable({_id=3,_main_player=false,_player_panel=e._player_panel},{__index=HUDTeammate})
                        local slot=panel_double:panel({name='peer'})
                        local clip=slot:text({name='ammo_clip'});slot:text({name='ammo_total'})
                        peer:set_ammo_amount_by_type('primary',30,1,16,150,slot)
                        assert(exposed(clip) and clip:text()=='001' and not exposed(clips[2]))
                        return
                    end
                    if fault=='foundation' then R._root_panel:set_visible(false) end
                    if fault=='alpha' then
                        local color=totals[2].set_color
                        totals[2].set_color=function(self,c) color(self,c);self:set_alpha(.39) end
                    end
                    if fault=='mismatch' then e:set_ammo_amount_by_type('primary',30,1,16,150)
                    else publish(2,30,1,16,150) end
                    restored(2,'001','016')
                    R._root_panel:set_visible(true);R:update(mgr,1.07,.07)
                    if fault=='alpha' then
                        assert(totals[2]:alpha()==.39 and not exposed(W._root))
                    else
                        digits(2,fault=='mismatch' and '025' or '001',fault=='mismatch' and '095' or '015',
                            fault=='mismatch' and 'normal' or 'low')
                    end
                ''')


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class ReloadHandoff(unittest.TestCase):
    def test_stock_manager_publishes_one_fresh_snapshot_per_relay(self):
        vm = armed()
        vm.execute('''
            local n,reader=0,W.refresh
            function W:refresh(...) n=n+1;return reader(self,...) end
            digits(2,'025','095')
            publish(2,30,19,110,150);one(2,'019','110','091');assert(n==1,'repeated snapshot '..n)
            base1:_native_set_ammo(8,3,33,40);mgr:set_ammo_amount(1,base1:ammo_info())
            one(1,'003','033','030');assert(n==3 and native_inks==6 and packets==1)
            base2:_native_set_ammo(30,18,109,150);e:set_ammo_amount_by_type('primary',base2:ammo_info())
            one(2,'018','109','091');assert(n==4)
        ''')

    def test_native_copycat_relay_twice_single_recharge_both_slots(self):
        for active in (1, 2):
            for enabled in (False, True):
                with self.subTest(active=active, enabled=enabled):
                    vm = armed()
                    vm.globals().which, vm.globals().enabled = active, enabled
                    vm.execute('''
                        gun=inventory:unit_by_selection(which);inventory:_native_set_equipped(which)
                        mgr:set_teammate_weapon_firemode(HUDManager.PLAYER_PANEL,which,which==1 and 'auto' or 'single')
                        R:update(mgr,1.055,.055)
                        local target=3-which
                        local primary=target==2
                        local counter=primary and 'secondary_reload_primary_kills' or 'primary_reload_secondary_kills'
                        local swap=primary and 'intant_swap_to_primary' or 'intant_swap_to_secondary'
                        local clip=primary and '030' or '008';local total=primary and '120' or '032'
                        local reserve=primary and '090' or '024'
                        local c=W._cards[target];local retained=c._clip_text
                        local function check()
                            if enabled then
                                one(target,clip,total,reserve)
                                assert(W._cards[target]._clip_text==retained and not exposed(c._mode_text))
                                digits(which,primary and '006' or '025',primary and '026' or '095')
                                assert(exposed(W._cards[which]._mode_text))
                            else restored(target,clip,total) end
                        end
                        digits(1,'006','026');digits(2,'025','095')
                        if not enabled then disable() end
                        local seen=0
                        Hooks:PostHook(HUDManager,'set_teammate_ammo_amount','ObserveBoth',function(h,id,i)
                            assert(i==target and id==HUDManager.PLAYER_PANEL and h==mgr)
                            seen=seen+1;check()
                        end)
                        kill('wrong_gun');for j=1,9 do kill() end
                        assert(pm:get_property(counter)==9 and packets==0 and reloaded==0 and beep==0)
                        kill();assert(packets==1 and reloaded==1 and beep==1 and native_inks==4 and seen==2)
                        assert(wire==(primary and '2,30,30,120,150' or '1,8,8,32,40'))
                        assert(pm:get_property(counter)==0 and pm:get_temporary_property(swap)==true)
                        assert(pm._temporary_properties._properties[swap][2]==103)
                        check();R:update(mgr,1.065,.01);check();R:update(mgr,1.115,.05);check()
                        if enabled then assert(W._last_poll==1) end
                        for j=1,10 do kill() end -- full magazine: native refusal
                        assert(packets==1 and reloaded==1 and beep==1 and seen==2 and pm:get_property(counter)==0)
                        if enabled then disable();restored(target,clip,total) end
                        assert(clips[target]:alpha()==1 and totals[target]:alpha()==1)
                        assert(clips[which]:alpha()==.6 and totals[which]:alpha()==.6)
                        kyohud.settings.enable_weapons=true;R:refresh_settings(mgr);R:update(mgr,1.19,.075)
                        digits(target,clip,reserve);assert(not exposed(clips[target]))
                    ''')

    def test_real_writer_on_both_guns_aba_alt_empty_and_no_stale_ink(self):
        vm = armed()
        vm.execute('''
            for i=1,2 do
                publish(i,16,5,12,120);one(i,'005','012','007')
                publish(i,30,5,12,120);one(i,'005','012','007','low','low')
                publish(i,16,5,12,120);one(i,'005','012','007')
                e._alt_ammo=true
                publish(i,16,5,12,120);one(i,'005','007','007','normal','low')
                publish(i,16,5,5,120);one(i,'005','000','000','normal','empty')
                publish(i,16,0,0,120);one(i,'000','000','000','empty','empty')
                e._alt_ammo=false
                publish(i,16,5,12,120);one(i,'005','012','007')
            end
            R:update(mgr,1.01,.01);one(1,'005','012','007');one(2,'005','012','007')
            assert(native_inks==28 and not W._update_ran_now)
            disable();restored(1,'005','012');restored(2,'005','012')
        ''')

    def test_render_refusal_and_native_rollback_recover_without_a_poll(self):
        for failure in ('text', 'alpha', 'read', 'throw'):
            with self.subTest(failure=failure):
                vm = armed()
                vm.globals().failure = failure
                vm.execute('''
                    local t=W._cards[2]._clip_text;local n=totals[2]
                    local text,alpha,read,paint=t.set_text,n.set_alpha,n.alpha,n.set_color
                    if failure=='text' then t.set_text=function() end
                    elseif failure=='alpha' then n.set_alpha=function() end
                    elseif failure=='read' then n.alpha=function() error('unreadable') end
                    else n.set_color=function(...) paint(...);error('writer error') end end
                    local ok,err=pcall(publish,2,30,23,113,150)
                    assert((failure=='throw' and not ok and err:find('writer error')) or (failure~='throw' and ok))
                    t.set_text,n.set_alpha,n.alpha,n.set_color=text,alpha,read,paint
                    assert(not exposed(t) and exposed(clips[2]) and exposed(n),'broken replacement remained')
                    R:update(mgr,1.01,.01);assert(not exposed(t))
                    R:update(mgr,1.065,.055);digits(2,'023','090')
                    assert(W._last_poll==1 and W._cards[2]._clip_text==t and not exposed(clips[2]) and not exposed(n))
                ''')

    def test_conflict_does_not_authorize_forced_reacquisition_or_touch_another_panel(self):
        vm = armed()
        vm.execute('''
            local stray=e._player_panel:panel({name='other'})
            local a=stray:text({name='ammo_clip'});local b=stray:text({name='ammo_total'})
            e:set_ammo_amount_by_type('secondary',8,5,23,40,stray)
            assert(exposed(a) and exposed(b) and a:text()=='005' and b:text()=='023')
            assert(not exposed(clips[1]) and not exposed(totals[1]));digits(1,'006','026')
            clips[1]:set_alpha(.41)
            publish(1,8,4,22,40);restored(1,'004','022')
            clips[1]:set_alpha(.41);R:update(mgr,1.06,.06);R:update(mgr,1.68,.62)
            assert(clips[1]:alpha()==.41 and exposed(clips[1]) and not exposed(W._root))
            disable();assert(clips[1]:alpha()==.41 and exposed(a) and exposed(b))
        ''')
