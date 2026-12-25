"""Exercise the stock equipment writers after local and remote H5 acquisition.

The native amount and icon are separate leaves. The recovery ghosts, cooldown
and ability icon are deliberately NOT among those amount targets.
"""
import os
import unittest
from pathlib import Path

from test_hud_crew_header_buff_lag import _session
from test_hud_crew_transient import SETUP
from test_hud_local_stoic import combat, TEAM, HUD
from test_hud_r12_side_effects import dispatcher, methods


ROOT = Path(__file__).resolve().parents[1]
STOCK = os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28')


def stock_methods():
    relay = methods('managers/hudmanagerpd2.lua', *('HUDManager:' + s for s in (
        'set_deployable_equipment set_teammate_deployable_equipment_amount set_cable_tie '
        'set_cable_ties_amount set_teammate_grenades set_teammate_grenades_amount '
        'animate_grenade_flash set_ability_icon').split()))
    writer = methods('managers/hud/hudteammate.lua', *('HUDTeammate:' + s for s in (
        'set_deployable_equipment set_deployable_equipment_amount set_cable_tie set_cable_ties_amount '
        'set_grenades set_grenades_amount _set_amount_string animate_grenade_flash set_ability_icon').split()))
    return dispatcher() + f'''
        assert(loadstring([====[{relay}]====], '@{HUD}.lua'))()
        assert(loadstring([====[{writer}]====], '@{TEAM}.lua'))()
    '''


SURFACE = r'''
    PlayerBase.USE_GRENADES = true
    if type(Color)=='function' then
        local base=Color
        local white=base(1,1,1,1)
        function white:with_alpha(a) return base(a,1,1,1) end
        Color=setmetatable({white=white},{__call=function(_,...)return base(...)end})
    end
    assert(Color.white:with_alpha(.5).a==.5)
    local player=entry._player_panel
    stocks={}; paints=0
    for i,channel in ipairs({'deployable_equipment_panel','cable_ties_panel','grenades_panel'}) do
        local p=player:child(channel) or player:panel({name=channel})
        entry['_'..channel]=p
        local key=({'equipment','cable_ties','grenades_icon'})[i]
        local icon=p:child(key) or p:bitmap({name=key})
        local count=p:child('amount') or p:text({name='amount'})
        local bg=p:child('bg') or p:bitmap({name='bg'})
        if entry._main_player then
            for _,obj in ipairs({icon,count,bg}) do obj:set_alpha(.78);obj:set_shape(0,0,20,20) end
        end
        local tint=icon.set_color
        function icon:set_color(c)
            paints=paints+1
            tint(self,c)
            if coupled then self:set_alpha(c.a) end
        end
        stocks[i]={panel=p,icon=icon,amount=count,bg=bg}
    end
    function exposed(p)
        assert(p)
        while p do
            if not alive(p) or not p:visible() or p:alpha()<=0 then return false end
            p=p:parent()
        end
        return true
    end
    function check_stock(i,want,stage)
        local item=stocks[i]
        assert(exposed(item.panel), 'native parent unavailable')
        assert(not exposed(item.icon), stage..' leaked icon '..i..' alpha='..item.icon:alpha())
        assert(not exposed(item.amount) and not exposed(item.bg),stage..' released stock '..i)
        assert(exposed(item.label) and item.label:text()==want,
            stage..' expected '..want..' on '..i..', got '..tostring(item.label:text()))
        assert(R._h5_groups[group]==lease and lease.generation==held,stage..' changed lease')
    end
'''


REMOTE = r'''
    assert(entry._id==2 and entry._peer_id==2)
    setmetatable(entry,{__index=HUDTeammate})
    pm=managers.player;mgr=managers.hud
    local installed=kyohud.hud._installed_hooks
    -- These three fixture writers are being replaced with their originals.
    for _,k in ipairs({'Deployable','CableTies','Grenades'}) do installed['KyohHUD_Actors_PM_'..k]=nil end
    function _remote_peer:on_used_cable_tie() used=used+1 end
    used=0;visuals=0
    local character=managers.criminals:characters()[2]
    assert(character.peer_id==2 and character.taken)
    local unit=assert(character.unit)
    function _remote_peer:unit() return unit end
    function unit:movement() return self end
    function unit:set_visual_deployable_equipment(id,n) visuals=visuals+1 end
    tweak_data.equipments.specials={cable_tie={icon='ties'}}
    Application={digest_value=function(_,n,encode)
        if encode then return {native=n} end
        return type(n)=='table' and n.native or n
    end}
    ingame=true
    UnitNetworkHandler={_gamestate_filter={any_ingame='ingame'},
        _verify_gamestate=function(k) return k=='ingame' and ingame end,
        _verify_sender=function(s) if s=='ok' then return managers.network:session():peer(2) end end}
    function send(i,n,s)
        if i==1 then UnitNetworkHandler:sync_deployable_equipment('ammo_bag',n,s or 'ok')
        elseif i==2 then UnitNetworkHandler:sync_cable_ties(n,s or 'ok')
        else UnitNetworkHandler:sync_grenades('smoke_screen_grenade',n,0,s or 'ok') end
    end
'''


LABELS = r'''
    local main=entry._main_player
    R=kyohud.hud.runtime
    group=main and 'local_p_e' or 'crew_2'
    lease=assert(R._h5_groups[group]);held=lease.generation
    stocks[1].label=main and E._rows[1]._value or card._equipment_text
    stocks[2].label=main and E._rows[3]._value or card._cables_text
    stocks[3].label=main and E._rows[4]._value or card._projectile_text
    check_stock(1,'2','initial');check_stock(2,main and '3' or '1','initial');check_stock(3,'1','initial')
    function tick(t)
        if main then RT:update(mgr,1+t,.005) else update(2.15+t) end
    end
'''


LOCAL = r'''
    function send(i,n)
        if i==1 then
            pm._equipment.selections[1].amount[1]=Application:digest_value(n,true)
            mgr:set_teammate_deployable_equipment_amount(slot,1,{amount=n})
        elseif i==2 then
            pm:_native_set_specials('cable_tie',{n})
            mgr:set_cable_ties_amount(slot,n)
        else
            pm:_native_set_grenades('damage_control',n,1)
            mgr:set_teammate_grenades_amount(slot,{amount=n})
        end
    end
'''


def remote(coupled=True):
    vm = _session(1198, 673.875)
    vm.globals().coupled = coupled
    vm.execute(SETUP + SURFACE + REMOTE + stock_methods())
    vm.execute(methods('network/handlers/unitnetworkhandler.lua', 'UnitNetworkHandler:sync_deployable_equipment',
                       'UnitNetworkHandler:sync_cable_ties', 'UnitNetworkHandler:sync_grenades'))
    vm.execute(methods('managers/playermanager.lua', 'PlayerManager:set_synced_deployable_equipment',
                       'PlayerManager:set_synced_cable_ties', 'PlayerManager:set_synced_grenades'))
    vm.execute('original=PlayerManager.set_synced_grenades')
    vm.globals().RequiredScript = 'lib/managers/playermanager'
    vm.execute((ROOT / 'lua/hud/actors.lua').read_text('utf-8-sig'))
    for context in (TEAM, HUD):
        vm.globals().RequiredScript = context
        vm.execute((ROOT / 'lua/hud/perk_native_writes.lua').read_text('utf-8-sig'))
    # The HUD relay is shared even in a crew-only session without local cells.
    vm.execute((ROOT / 'lua/hud/equipment.lua').read_text('utf-8-sig'))
    vm.execute('assert(not kyohud.hud.equipment._mounted)')
    vm.execute('assert(pm.set_synced_grenades~=original); start()\n' + LABELS)
    return vm


def local(coupled=True):
    return local_session(stock_methods(), coupled)


def local_session(source, coupled):
    vm = combat(extra='coupled=' + str(coupled).lower() + '\n' + source + SURFACE + LOCAL)
    vm.execute(LABELS)
    return vm


def inventory(coupled=True):
    native = methods('managers/playermanager.lua', *('PlayerManager:' + s for s in (
        'remove_special add_cable_ties update_synced_cable_ties_to_peers set_synced_cable_ties '
        'add_grenade_amount update_grenades_amount_to_peers set_synced_grenades get_grenade_amount').split()))
    vm = local_session(stock_methods() + '\n' + native + '\noriginal=PlayerManager.remove_special\n', coupled)
    vm.execute('''
        assert(pm.remove_special~=original and pm.remove_special==PlayerManager.remove_special)
        local session=managers.network:session()
        local id=session:local_peer():id()
        assert(id==1 and E._peer_id==id and pm._equipment.specials.cable_tie.is_cable_tie)
        sent_stock={}
        function session:send_to_peers_synched(name,...)
            sent_stock[#sent_stock+1]={name,...}
        end
        function session:peer() return nil end
        function managers.criminals:character_data_by_peer_id(who)
            assert(who==id);return {panel_id=slot}
        end
        function Application:debug() end
        pm._global.synced_cable_ties={[id]={amount=3}}
        tweak_data.equipments={specials={cable_tie={icon='ties',max_quantity=6}}}
        tweak_data.hud_icons={get_icon_data=function(_,k) return k,{0,0,20,20} end}
        function pm:get_max_grenades_by_peer_id(who) assert(who==id);return 1 end
        function pm:got_max_grenades() return false end
        function pm:replenish_grenades(t) assert(t==10) end
        source_order={}
        Hooks:PostHook(HUDManager,'set_cable_ties_amount','observe_ties',function()
            local held=pm._equipment.specials.cable_tie
            source_order[#source_order+1]=Application:digest_value(held.amount,false)
        end)
        Hooks:PostHook(HUDManager,'set_teammate_grenades_amount','observe_grenade',function()
            source_order[#source_order+1]=pm:get_grenade_amount(id)
        end)
    ''')
    return vm



ROUND_TRIP = r'''
    local i=channel
    local initial=stocks[i].label:text()
    local zero=entry._main_player and '00' or '0'
    send(i,0)
    assert(paints==1 and stocks[i].amount:text()==zero,'stock did not paint '..stocks[i].amount:text())
    check_stock(i,'0','publication')
    tick(.005);check_stock(i,'0','throttle')
    tick(.065);check_stock(i,'0','presentation')
    send(i,tonumber(initial));assert(paints==2)
    check_stock(i,initial,'return')
    tick(.071);check_stock(i,initial,'short return')
    tick(.61);check_stock(i,initial,'poll')
    if entry._main_player then check_block('100%') else
        assert(C:_verify_render() and _parent_writes==0)
        assert(visuals==(i==1 and 2 or 0) and used==(i==2 and 1 or 0))
        assert(ghost:alpha()==.73 and ghost:visible() and not radial:visible())
    end
'''


@unittest.skipUnless(STOCK, 'PAYDAY 2 and SuperBLT source comparison')
class NativeStock(unittest.TestCase):
    def run_stock(self, factory):
        for coupled in (True, False):
            for i in (1, 2, 3):
                with self.subTest(coupled=coupled, channel=i):
                    vm = factory(coupled)
                    vm.globals().channel = i
                    vm.execute(ROUND_TRIP)

    def test_remote_stock_uses_the_peer_registration_and_actual_writer(self):
        self.run_stock(remote)

    def test_local_stock_updates_only_the_represented_cell(self):
        self.run_stock(local)

    def test_same_size_publications_do_not_repaint_static_equipment(self):
        for i, initial in ((1, 2), (2, 3), (3, 1)):
            with self.subTest(channel=i):
                vm = local()
                vm.globals().channel, vm.globals().initial = i, initial
                vm.execute('''
                    local total,static,changed=0,0,0
                    local label=stocks[channel].label
                    local before=_alloc_count()
                    for _,row in ipairs(E._rows) do
                        for _,k in ipairs({'render','cell_layout','cell_width'}) do
                            local orig=row[k]
                            row[k]=function(self,...)
                                if k~='cell_width' or self._value~=label then static=static+1 end
                                return orig(self,...)
                            end
                        end
                        local p=row._value
                        for _,k in ipairs({'set_text','set_visible','set_shape','set_color','set_alpha','set_font_size'}) do
                            local orig=p[k]
                            p[k]=function(self,...)
                                total=total+1
                                if self==label and k=='set_text' then changed=changed+1 end
                                return orig(self,...)
                            end
                        end
                    end
                    local n=channel==1 and 1 or 0
                    for _,amount in ipairs({initial,n,n,initial}) do
                        send(channel,amount)
                        check_stock(channel,tostring(amount),'retained value')
                        assert(E:verify() and _alloc_count()==before)
                    end
                    assert(static==0,'unnecessary cell work '..static)
                    assert(total==2 and changed==2,'unnecessary writes '..total..'/'..changed)
                ''')

    def test_stock_amount_only_reuses_layout_when_selection_ink_and_owner_still_match(self):
        local().execute('''
            local r,d,links=E._rows[1],E._rows[2],E._rows[3]
            local width,scale=links._geometry.w,E._layout.e
            assert(r._selected and not d._selected and d._value:text()=='3|2')
            send(1,0);check_stock(1,'0','empty selection');assert(not r._selected and not d._selected)
            send(1,2);check_stock(1,'2','restock');assert(r._selected)
            pm._equipment.selected_index=2
            pm._equipment.selections[2].amount[2]=Application:digest_value(1,true)
            send(2,3);assert(not r._selected and d._selected and d._value:text()=='3|1')
            send(2,100);check_stock(2,'100','wide');assert(links._geometry.w>width)
            kyohud.settings.hud_scale=.95;send(2,1);check_stock(2,'1','scale')
            assert(E._layout.e<scale and E:verify())
            pm._equipment.selections[1].equipment='other'
            send(2,1);assert(r._width_id=='other' and E:verify())
            r._value:set_text('oops');send(2,1);check_stock(1,'2','sibling drift')
            local orig=E.verify
            r._value:set_text('oops');E.verify=function()return true end;send(2,1);E.verify=orig
            assert(r._value:text()=='2' and exposed(stocks[2].amount) and not exposed(links._value))
            tick(.75);assert(E:verify() and exposed(links._value) and not exposed(stocks[2].amount))
        ''')

    def test_stock_sync_preserves_clock_charge_priority_and_adjacent_expiry(self):
        local().execute('''
            local row=E._rows[4]
            _game_clock:set_time(1000);pm:_native_set_replenish_timer(1010)
            mgr:set_teammate_grenade_cooldown(slot,{duration=10,end_time=1010})
            send(3,0);check_stock(3,'10s','starting');assert(exposed(row._recharge_reveal))
            _game_clock:set_time(1001);send(2,1);check_stock(3,'9s','adjacent')
            _game_clock:set_time(1002);pm._timers.replenish_grenades.t=1006
            mgr:set_teammate_grenade_cooldown(slot,{duration=10,end_time=1006})
            send(3,0);check_stock(3,'4s','accelerated')
            _game_clock:set_time(1004);send(3,1);check_stock(3,'1','charged')
            assert(exposed(row._recharge_reveal) and E:verify())
            _game_clock:set_time(1006);send(3,0);check_stock(3,'0','expired')
            assert(not exposed(row._recharge_reveal) and E:verify())
        ''')


    def test_consumption_publishes_the_accepted_local_special_after_the_early_hud_call(self):
        for coupled in (False, True):
            with self.subTest(coupled=coupled):
                inventory(coupled).execute('''
                    pm:remove_special('cable_tie',2)
                    assert(#sent_stock==1 and sent_stock[1][1]=='sync_cable_ties' and sent_stock[1][2]==1)
                    assert(paints==2 and source_order[1]==3 and E._snapshot.cables.raw==1)
                    check_stock(2,'1','after removal');tick(.005);check_stock(2,'1','shortly after removal')
                    pm:remove_special('cable_tie')
                    assert(not pm._equipment.specials.cable_tie and source_order[2]==1)
                    check_stock(2,'0','last tie');tick(.01);check_stock(2,'0','throttle')
                    pm:add_cable_ties(1);check_stock(2,'1','new entry')
                    pm:add_cable_ties(2);check_stock(2,'3','existing entry')
                    assert(#sent_stock==4 and paints==8 and source_order[3]==1)
                    tick(.1);check_stock(2,'3','return')
                ''')

    def test_grenade_publishes_only_after_native_sync_and_keeps_its_return(self):
        for coupled in (False, True):
            with self.subTest(coupled=coupled):
                inventory(coupled).execute('''
                    assert(pm:add_grenade_amount(-1)==0)
                    assert(#sent_stock==1 and sent_stock[1][1]=='sync_grenades' and sent_stock[1][3]==0)
                    assert(paints==2 and source_order[1]==1 and source_order[2]==0)
                    check_stock(3,'0','committed');tick(.005);check_stock(3,'0','shortly after sync')
                ''')


    def test_detached_owned_quantity_yields_without_writing_through_it(self):
        for factory in (local, remote):
            with self.subTest(role=factory.__name__):
                factory().execute('''
                    local x=stocks[2];local y=x.label
                    local get,set=y.parent,y.set_text
                    local foreign=R._root_panel:panel({name='other_hud'})
                    foreign:set_visible(false)
                    local attempts=0
                    y.parent=function()return foreign end
                    function y:set_text(...)attempts=attempts+1;return set(self,...)end
                    send(2,0)
                    for _,t in ipairs({0,.008,.075,.65}) do
                        if t>0 then tick(t) end
                        assert(attempts==0,'detached setter '..t)
                        assert(not exposed(y) and exposed(x.amount) and exposed(x.icon),'detached stock '..t)
                        assert(not foreign:visible())
                    end
                    y.parent=get;tick(1.3)
                    assert(exposed(y) and y:text()=='0' and not exposed(x.amount) and not exposed(x.icon))
                ''')

    def test_inherited_cell_alpha_cannot_hide_missing_ink(self):
        local().execute('''
            local x=stocks[2];local y=x.label;local panel=y:parent()
            panel:set_alpha(0);send(2,0)
            for _,t in ipairs({0,.005,.075,.65}) do
                if t>0 then tick(t) end
                assert(not exposed(y) and exposed(x.icon) and exposed(x.amount),'transparent tile '..t)
            end
            panel:set_alpha(1);tick(1.3)
            assert(exposed(y) and y:text()=='0' and not exposed(x.amount))
        ''')

    def test_changed_row_verifier_cannot_hide_missing_ink(self):
        local().execute('''
            local r=E._rows[1];r._value:set_text('oops');r.verify=function()return true end
            send(2,1);check_stock(1,'2','sibling verifier');check_stock(2,'1','accepted')
        ''')


    def test_refused_or_unreadable_renderer_does_not_double_the_restored_stock(self):
        for factory in (local, remote):
            for field in ('alpha', 'label', 'root'):
                with self.subTest(role=factory.__name__, field=field):
                    vm = factory()
                    vm.globals().fault = field
                    vm.execute('''
                        local x=stocks[2];local y=x.label;local set=x.icon.set_alpha;local text=y.set_text
                        local root=entry._main_player and E._root or card.root
                        local root_alpha=root.set_alpha
                        if fault=='alpha' then
                            function x.icon:set_alpha(n) if n~=0 then set(self,n) end end
                        elseif fault=='label' then y.set_text=function() end
                        else root:set_alpha(0);root.set_alpha=function() end end
                        send(2,0)
                        for _,t in ipairs({0,.005,.07}) do
                            if t>0 then tick(t) end
                            assert(not exposed(y) and exposed(x.icon) and exposed(x.amount),'double/missing fallback '..t)
                            assert(x.icon:alpha()==.5 and x.amount:text()==(entry._main_player and '00' or '0'))
                        end
                        x.icon.set_alpha=set;y.set_text=text;root.set_alpha=root_alpha;root:set_alpha(1)
                        tick(.76)
                        assert(exposed(y) and y:text()=='0' and not exposed(x.icon) and not exposed(x.amount),'recovery')
                        assert(y==stocks[2].label and R._h5_groups[group])
                    ''')

    def test_old_occupant_is_not_repainted_while_the_slot_is_being_reassigned(self):
        vm = remote()
        vm.execute('''
            local x=stocks[3];local old=card._presented_actor
            local original=_remote_peer.unit
            local next_unit={}
            function _remote_peer:unit() return next_unit end
            send(3,0)
            for _,t in ipairs({0,.008,.075}) do
                if t>0 then tick(t) end
                assert(not exposed(x.label) and exposed(x.amount) and exposed(x.icon),'old unit '..t)
                assert(old.equipment.projectile.amount==1)
            end
            _remote_peer.unit=original;tick(.16)
            assert(exposed(x.label) and x.label:text()=='0' and not exposed(x.icon))
        ''')


    def test_incomplete_stock_handoff_outlives_roster_poll_on_same_occupant(self):
        for fault in ('nil', 'other', 'unreadable'):
            with self.subTest(fault=fault):
                vm = remote()
                vm.globals().fault = fault
                vm.execute('''
                    local x=stocks[3];local old=card._presented_actor
                    local original=_remote_peer.unit;local next_unit={}
                    function _remote_peer:unit()
                        if fault=='other' then return next_unit end
                        if fault=='unreadable' then error('unreadable unit') end
                    end
                    send(3,0)
                    for _,t in ipairs({0,.008,.075,.61,.8}) do
                        if t>0 then tick(t) end
                        assert(not exposed(x.label) and exposed(x.amount) and exposed(x.icon),'old unit '..t)
                        assert(old.equipment.projectile.amount==1)
                    end
                    _remote_peer.unit=original;tick(.96)
                    assert(exposed(x.label) and x.label:text()=='0' and not exposed(x.icon))
                    assert(C:_verify_render() and C._cards[2]==card and _parent_writes==0)
                ''')


    def test_foreign_alpha_pre_post_or_sibling_survives_until_exact_leaf_replacement(self):
        for factory in (local, remote):
            for phase in ('before', 'after', 'background', 'tick'):
                with self.subTest(role=factory.__name__, phase=phase):
                    vm = factory()
                    vm.globals().phase = phase
                    vm.execute('''
                        local x=stocks[2];local y=x.label;local a=x.icon
                        local foreign=(phase=='background' or phase=='tick') and x.bg or a
                        local which=foreign==a and 'cable_ties' or 'bg'
                        local paint=a.set_color
                        if phase=='after' then
                            function a:set_color(c) paint(self,c);self:set_alpha(.37) end
                        else foreign:set_alpha(.41) end
                        local seen=0;local set=foreign.set_alpha
                        function foreign:set_alpha(v) if v==0 then seen=seen+1 end;set(self,v) end
                        if phase=='tick' then tick(.004) else send(2,0) end
                        -- The genuine writer may overwrite a pre-existing tint. Never undo
                        -- its call; just refuse to assume that the exposed leaf is ours.
                        local expected=phase=='after' and .37 or phase=='before' and .5 or .41
                        for _,t in ipairs({0,.009,.08,.72}) do
                            if t>0 then tick(t) end
                            assert(foreign:alpha()==expected and seen==0,'foreign reclaimed '..t)
                            assert(not exposed(y) and exposed(x.amount) and exposed(a),'no single fallback '..t)
                        end
                        x.panel:remove(foreign)
                        local fresh=x.panel:bitmap({name=which});fresh:set_shape(0,0,20,20);fresh:set_alpha(.91)
                        tick(.81)
                        assert(exposed(y) and y:text()==(phase=='tick' and (entry._main_player and '3' or '1') or '0'))
                        assert(fresh:alpha()==0 and x.amount:alpha()==0 and seen==0,'new leaf not acquired')
                        kyohud.settings.enable_equipment=false;kyohud.settings.enable_crew=false;R:refresh_settings(mgr)
                        assert(fresh:alpha()==.91 and x.amount:alpha()>0 and seen==0)
                    ''')

    def test_writer_and_parent_identity_are_not_implied_by_an_unchanged_name(self):
        for factory in (local, remote):
            for fault in ('writer', 'parent', 'panel', 'amount'):
                with self.subTest(role=factory.__name__, fault=fault):
                    vm = factory()
                    vm.globals().fault = fault
                    vm.execute('''
                        local x=stocks[2];local y=x.label;local fn=entry.set_cable_ties_amount
                        local leaf=fault=='panel' and x.panel or fault=='amount' and x.amount or x.icon
                        local parent=leaf.parent
                        if fault=='writer' then
                            function entry:set_cable_ties_amount(n) return fn(self,n) end
                        else leaf.parent=function() return stocks[3].panel end end
                        send(2,0)
                        for _,t in ipairs({0,.005,.068,.62}) do
                            if t>0 then tick(t) end
                            assert(not exposed(y) and exposed(x.amount) and exposed(x.icon),'unverified binding '..t)
                        end
                        leaf.parent=parent;entry.set_cable_ties_amount=fn;tick(.71)
                        assert(exposed(y) and y:text()=='0' and not exposed(x.icon) and not exposed(x.amount))
                    ''')

    def test_release_uses_latest_intent_not_the_initial_tint(self):
        for factory in (local, remote):
            for coupled in (True, False):
                for final in (0, 1):
                    with self.subTest(role=factory.__name__, coupled=coupled, final=final):
                        vm = factory(coupled)
                        vm.globals().final = final
                        vm.execute('''
                            local n=kyohud.hud.native_visibility
                            local priors={}
                            for i,x in ipairs(stocks) do
                                priors[i]=assert(n:_held_native_alpha(lease.owner,held,x.icon))
                                send(i,1-final);send(i,final);check_stock(i,tostring(final),'last')
                            end
                            kyohud.settings.enable_equipment=false;kyohud.settings.enable_crew=false;R:refresh_settings(mgr)
                            for i,x in ipairs(stocks) do
                                local expected=coupled and (final==0 and .5 or 1) or priors[i]
                                assert(x.icon:alpha()==expected and exposed(x.amount) and exposed(x.bg),'old tint '..i)
                            end
                        ''')


    def test_rejected_peers_do_not_repaint_or_lose_the_live_lease(self):
        remote().execute('''
            for i=1,3 do send(i,0,'invalid');ingame=false;send(i,0);ingame=true end
            tick(.01);tick(.08)
            assert(paints==0 and visuals==0 and used==0)
            check_stock(1,'2','reject');check_stock(2,'1','reject');check_stock(3,'1','reject')
            send(2,0);assert(used==1 and paints==1);check_stock(2,'0','accepted')
        ''')
