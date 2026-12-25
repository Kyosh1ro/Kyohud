"""Civilian hides only gear. A husk repeats the same decision on every update."""
import os
import unittest
from unittest.mock import patch

import test_hud_crew_online_native as crew
from test_hud_local_stoic import combat
from test_hud_r12_side_effects import dispatcher, methods


GEAR = r'''
function attach_gear(p)
    function p:panel() return self._panel end
    p._player_panel = assert(p._panel:child('player'))
    parents = {}
    for i, name in ipairs({'weapons_panel','deployable_equipment_panel','cable_ties_panel','grenades_panel'}) do
        local item = p._player_panel:child(name) or p._player_panel:panel({name=name})
        if i > 1 then p['_'..name] = item end
        parents[i] = item
        local set = item.set_visible
        function item:set_visible(value)
            writes = writes+1
            return set(self, value)
        end
    end
    writes = 0
end
function stock(visible, calls)
    for i=1,4 do assert(parents[i]:visible()==visible, 'original did not run') end
    assert(writes==4*calls, 'additional parent write: '..writes)
end
'''

PORTABLE = r'''
function HUDManager:hide_player_gear(i)
    if self._teammate_panels[i] then for _,p in ipairs(parents) do p:set_visible(false) end end
end
function HUDManager:show_player_gear(i)
    if self._teammate_panels[i] then for _,p in ipairs(parents) do p:set_visible(true) end end
end
function HUDManager:hide_local_player_gear() self:hide_player_gear(self.PLAYER_PANEL) end
function HUDManager:show_local_player_gear() self:show_player_gear(self.PLAYER_PANEL) end
'''

LOCAL = r'''
attach_gear(entry)
local clip, item = W._cards[2]._clip_text, E._rows[4]._value
function local_check(hidden)
    assert(shown(G.health_text) and G.health_text:text()=='100%' and P:verify(), 'lost vitals')
    assert(clip==W._cards[2]._clip_text and item==E._rows[4]._value)
    assert(shown(clip)~=hidden, 'local weapons ignore civilian')
    assert(shown(item)~=hidden, 'local equipment ignores civilian')
    assert(shown(RT._local_bg_panel)~=hidden, 'empty shared backdrop')
    if not hidden then check_block('100%') end
end
local_check(false)
'''

REMOTE = r'''
mgr=managers.hud
current=mgr._teammate_panels[2]
attach_gear(current)
card=C._cards[2]
local other=C._cards[1]
local other_visible=other.root:visible()
local function shown(p)
    while p do
        if not alive(p) or not p:visible() or p:alpha()<=0 then return false end
        p=p:parent()
    end
    return true
end
function peer_check(hidden)
    assert(card==C._cards[2] and C:_verify_render() and shown(card._name_text))
    assert(shown(card._downs_text) and card._downs_text:text()=='3' and shown(card._health_text))
    assert(shown(card._ar_bg) and shown(card._hp_bg) and not shown(card._armor_text))
    assert(other.root:visible()==other_visible and _parent_writes==0)
    for _,key in ipairs({'_weapon_text','_reserve_text','_inactive_ammo_text',
                         '_equipment_text','_cables_text','_projectile_text'}) do
        assert(shown(card[key])~=hidden, 'peer gear '..key)
    end
    if hidden then
        for _,key in ipairs({'_projectile_icon','_deployable_icon','_cables_icon','_recharge_fill'}) do
            assert(not shown(card[key]), key)
        end
    else
        assert(card._weapon_text:text()=='007' and card._inactive_ammo_text:text()=='012/083')
    end
    for _,i in ipairs({2,6,9,12}) do
        assert(targets[i]:alpha()==(hidden and .7 or 0), 'gear lease '..i)
    end
    assert(targets[16]:alpha()==0,'released the revive count')
end
peer_check(false)
paints=0
local original=card.update
function card:update(...) paints=paints+1;return original(self,...) end
'''


def gear_sources():
    return dispatcher() + methods('managers/hudmanagerpd2.lua',
                                  'HUDManager:hide_local_player_gear', 'HUDManager:show_local_player_gear',
                                  'HUDManager:hide_player_gear', 'HUDManager:show_player_gear') + '\n'


def peer(stock=False, extra=''):
    # Install originals before runtime, without changing the existing crew fixture.
    source = gear_sources() if stock else PORTABLE + r'''
        local post=Hooks.PostHook
        function Hooks:PostHook(cls,name,id,fn)
            if name~='hide_player_gear' and name~='show_player_gear'
                and name~='set_disabled' and name~='set_enabled'
                and name~='set_freeflight_disabled' and name~='set_freeflight_enabled' then
                return post(self,cls,name,id,fn)
            end
            local original=cls[name]
            cls[name]=function(...) original(...);fn(...) end
        end
    '''
    base = crew._crew_lua
    with patch.object(crew, '_crew_lua', lambda: base(source + GEAR + extra)):
        vm = crew.online_runtime()
    vm.execute(REMOTE)
    return vm


RETURN = r'''
local rt, check = RT or R, local_check or peer_check
local idx = RT and HUDManager.PLAYER_PANEL or 2
local root = assert(rt._root_panel)
local function verify(hidden)
    assert(rt._root_panel==root and root:visible(), 'HUD not restored')
    if RT then
        assert(hp:alpha()==0 and ar:alpha()==0 and bg:alpha()==0, 'local radials escaped')
    end
    check(hidden)
end
verify(false)
local function cycle(hide, t, tick)
    mgr:set_disabled(); mgr:set_freeflight_disabled()
    assert(not root:visible() and rt._disabled and rt._freeflight)
    if hide then mgr:hide_player_gear(idx) else mgr:show_player_gear(idx) end
    if tick then rt:update(mgr, t, .08) end
    if flight_first then mgr:set_freeflight_enabled() else mgr:set_enabled() end
    assert(not root:visible(), 'other gate is still closed')
    if flight_first then mgr:set_enabled() else mgr:set_freeflight_enabled() end
    verify(hide)
    rt:update(mgr, t+.005, .005);verify(hide)
end
cycle(true,1,false);stock(false,1)
cycle(false,1.005,false);stock(true,2)
cycle(true,1.09,true);stock(false,3)
cycle(false,1.18,true);stock(true,4)
'''


class Gear(unittest.TestCase):
    def test_only_the_peer_present_at_hide_can_inherit_it_on_first_collection(self):
        for before in ('same', 'retired', 'incoming', 'both'):
            with self.subTest(before=before):
                v = peer()
                v.globals().order = before
                v.execute('''
                    local session=managers.network:session()
                    local old=session:peer(2)
                    local record=managers.criminals:characters()[2]
                    local token=card._presented_actor.occupant_token
                    local function replace()
                        local new=getmetatable(old):new(2,'New',5,0,record.unit)
                        session:_register_peer(new)
                        assert(session:peer(2)==new and current==mgr._teammate_panels[2] and current._peer_id==2)
                    end
                    if order=='same' or order=='retired' then
                        record.taken=false;R:update(mgr,1.56,.56)
                        assert(not A._crew_by_peer_id[2] and not card.root:visible())
                        record.taken=true
                        mgr:hide_player_gear(2)
                        if order=='retired' then replace() end
                    else
                        if order=='both' then mgr:hide_player_gear(2);peer_check(true) end
                        replace();mgr:hide_player_gear(2)
                    end
                    local n=order=='both' and 2 or 1
                    stock(false,n)
                    local function check(hidden)
                        assert(C:_verify_render() and C._root:visible() and card.root:visible())
                        assert(card._name_text:visible() and card._name_text:text()==(order=='same' and 'AlPhA' or 'New'))
                        assert(card._presented_actor.occupant_token~=token)
                        assert(card._weapon_text:visible()~=hidden,'wrong owner of civilian hide')
                        assert(card._cables_text:visible()~=hidden and card._projectile_text:visible()~=hidden)
                        if order~='same' and not hidden then assert(card._weapon_text:text()=='---') end
                    end
                    R:update(mgr,2.1,(order=='both' or order=='incoming') and 1.1 or .54)
                    check(order~='retired');R:update(mgr,2.105,.005);check(order~='retired')
                    mgr:show_player_gear(2);stock(true,n+1);check(false)
                    mgr:hide_player_gear(2);stock(false,n+2);check(true)
                    mgr:show_player_gear(2);stock(true,n+3);check(false)
                ''')

    def test_rebuild_keeps_the_decision_on_first_eligible_presentation(self):
        for remote in (False, True):
            with self.subTest(remote=remote):
                v = peer() if remote else combat(True, extra=PORTABLE + GEAR)
                v.execute(('' if remote else LOCAL) + '''
                    local rt=RT or R
                    local slot=RT and HUDManager.PLAYER_PANEL or 2
                    local old=rt._root_panel
                    mgr:hide_player_gear(slot);(local_check or peer_check)(true)
                    rt:rebuild(mgr)
                    assert(rt._mounted and rt._root_panel and rt._root_panel~=old)
                    rt:update(mgr,1.08,.08);stock(false,1)
                    if RT then
                        assert(shown(P._root) and not shown(W._root) and not shown(E._root))
                    else
                        card=C._cards[2]
                        assert(C:_verify_render() and card.root:visible() and card._name_text:visible())
                        assert(not card._weapon_text:visible() and not card._cables_text:visible())
                    end
                    mgr:show_player_gear(slot);stock(true,2)
                    if RT then
                        assert(shown(W._cards[2]._clip_text) and shown(E._rows[4]._value))
                    else
                        assert(card._weapon_text:visible() and card._weapon_text:text()=='007')
                    end
                ''')

    def test_return_in_both_orders_never_shows_the_old_loadout(self):
        for remote in (False, True):
            for flight_first in (True, False):
                with self.subTest(remote=remote, flight_first=flight_first):
                    vm = peer() if remote else combat(True, extra=PORTABLE + GEAR)
                    vm.globals().flight_first = flight_first
                    vm.execute(('' if remote else LOCAL) + RETURN)

    def test_normal_return_covers_native_vitals_before_next_update(self):
        for remote in (False, True):
            with self.subTest(remote=remote):
                vm = peer() if remote else combat(True, extra=PORTABLE + GEAR)
                vm.execute(('' if remote else LOCAL) + '''
                    local rt = RT or R
                    local function covered()
                        if RT then return hp:alpha()==0 and ar:alpha()==0 end
                        return targets[16]:alpha()==0 and targets[2]:alpha()==0
                    end
                    assert(covered())
                    mgr:set_disabled();rt:update(mgr,1.08,.08)
                    assert(not rt._root_panel:visible() and not covered())
                    mgr:set_enabled();assert(covered(), 'stock duplicate on resume')
                    local n=paints
                    mgr:set_enabled();mgr:set_freeflight_enabled()
                    assert(paints==n and covered())
                ''')

    def test_local_hide_keeps_vitals_and_respects_refresh_then_show(self):
        vm = combat(True, extra=PORTABLE + GEAR)
        vm.execute(LOCAL + '''
            mgr:hide_local_player_gear();stock(false,1);local_check(true)
            RT:update(mgr,1.005,.005);local_check(true)
            RT:update(mgr,1.080,.075);local_check(true)
            RT:refresh_settings(mgr);local_check(true)
            mgr:show_local_player_gear();stock(true,2);local_check(false)
            RT:update(mgr,1.085,.005);local_check(false)
            mgr:hide_local_player_gear();stock(false,3);local_check(true)
            mgr:show_local_player_gear();stock(true,4);local_check(false)
        ''')

    def test_peer_hidden_gear_never_certifies_and_repeated_calls_do_not_repaint(self):
        peer().execute('''
            mgr:hide_player_gear(2);stock(false,1);peer_check(true)
            local n=paints
            for i=1,120 do mgr:hide_player_gear(2) end
            stock(false,121);assert(paints==n);peer_check(true)
            R:update(mgr,1.01,.01);peer_check(true)
            R:update(mgr,1.07,.06);peer_check(true)
            card._cables_text:set_visible(true);assert(not card:verify(),'missing visibility check')
            R:update(mgr,1.13,.06);peer_check(true)
            mgr:show_player_gear(2);stock(true,122);peer_check(false)
            n=paints
            for i=1,120 do mgr:show_player_gear(2) end
            stock(true,242);assert(paints==n);peer_check(false)
        ''')


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class NativeGear(unittest.TestCase):
    def test_hiding_a_charging_projectile_releases_the_radial_and_resumes_current_ratio(self):
        import test_hud_crew_header_buff_lag as lag
        from test_hud_crew_transient import mounted
        base = lag._crew_lua
        with patch.object(lag, '_crew_lua', lambda: base(gear_sources() + GEAR)):
            v = mounted()
        v.execute('''
            mgr=managers.hud;attach_gear(entry);start()
            local bar=card._recharge_fill
            local width=bar:w()
            assert(card._projectile_icon:visible() and width>0 and bar:visible() and not radial:visible())
            local function hidden()
                assert(C._root:visible() and card.root:visible() and card._name_text:visible())
                assert(not bar:visible() and not card._projectile_icon:visible() and not card._projectile_text:visible())
                assert(radial:visible() and not entry._grenades_panel:visible())
                assert(ghost:visible() and ghost:alpha()==.73)
            end
            mgr:hide_player_gear(2);stock(false,1);hidden()
            update(2.16);hidden();update(2.26);hidden()
            radial:set_color(Color(.5,.65,1,1));mgr:show_player_gear(2);stock(true,2)
            assert(card._projectile_icon:visible() and bar==card._recharge_fill and bar:visible())
            assert(math.abs(bar:w()/width-.65/.4)<.001 and not radial:visible())
            mgr:hide_player_gear(2);hidden()
            radial:set_color(Color(.5,0,1,1));update(2.27);hidden()
            mgr:show_player_gear(2);stock(true,4)
            assert(card._projectile_icon:visible() and not bar:visible() and radial:visible() and ghost:alpha()==.73)
        ''')

    def test_real_visibility_writers_restore_once(self):
        writes = methods('managers/hudmanager.lua', 'HUDManager:set_disabled', 'HUDManager:set_enabled',
                         'HUDManager:set_freeflight_disabled', 'HUDManager:set_freeflight_enabled')
        for remote in (False, True):
            with self.subTest(remote=remote):
                vm = peer(True, writes) if remote else combat(True, extra=gear_sources() + GEAR + writes)
                vm.execute(('' if remote else LOCAL) + '''
                    Global=Global or {};HUDManager.HIDEABLE_HUDS={main=true}
                    local seen={}
                    local function view(name)
                        return {hide=function() seen[name]=(seen[name] or 0)+1 end,
                            show=function() seen[name]=(seen[name] or 0)+10 end}
                    end
                    mgr._visible_huds_states={main=true};mgr._component_map={main={panel=view('main')}}
                    for _,id in ipairs({'_saferect','_workspace','_mid_saferect','_fullscreen_workspace'}) do
                        mgr[id]=view(id)
                    end
                ''' + RETURN + '''
                    local n=0
                    for _,v in pairs(seen) do assert(v==44);n=n+1 end
                    assert(n==5 and not Global.hud_disabled and not mgr._disabled)
                ''')

    def test_ingame_civilian_retains_viewport_and_gameplay_decisions(self):
        vm = combat(True, extra=gear_sources() + GEAR + 'IngameCivilianState={}')
        vm.execute(methods('states/ingamecivilian.lua', 'IngameCivilianState:at_enter', 'IngameCivilianState:at_exit'))
        vm.execute(LOCAL + '''
            PlayerBase={PLAYER_INFO_HUD=1,PLAYER_INFO_HUD_FULLSCREEN=2}
            local calls={}
            function mgr:show(i) calls[#calls+1]=i end
            function mgr:hide(i) calls[#calls+1]=-i end
            function pm:players() return {player_unit} end
            function player_unit:camera() return self end
            function player_unit:viewport() return self end
            function player_unit:set_active(v) assert(v);calls[#calls+1]=3 end
            function player_unit:base() return self end
            function player_unit:set_enabled(v) calls[#calls+1]=v and 4 or -4 end
            function cd:set_invulnerable(v) calls[#calls+1]=v and 5 or -5 end
            IngameCivilianState:at_enter();stock(false,1);local_check(true)
            IngameCivilianState:at_exit();stock(true,2);local_check(false)
            assert(table.concat(calls,',')=='3,1,2,4,5,-4,-5,-1,-2')
        ''')

    def test_husk_civilian_not_mask_off(self):
        vm = peer(True)
        vm.execute('HuskPlayerMovement={}\n' + methods('units/beings/player/huskplayermovement.lua',
                                                     'HuskPlayerMovement:update'))
        vm.execute('''
            local function noop() end
            local unit={}
            local movement=setmetatable({_unit=unit,_auto_firing=0,_peer_weapon_spawned=true,
                _arm_animator={update=noop},_upd_stance=noop,_calculate_m_pose=noop,
                _upd_move_standard=noop,_upd_attention_standard=noop,
                _has_finished_loading=function() return true end}, {__index=HuskPlayerMovement})
            local original=managers.criminals.character_data_by_unit
            function managers.criminals:character_data_by_unit(u)
                if u==unit then return {panel_id=2} end
                return original(self,u)
            end
            for i,state in ipairs({'mask_off','civilian','civilian','standard','civilian','mask_off'}) do
                movement._state=state
                movement:update(unit,1+i*.01,.01)
                stock(state~='civilian',i);peer_check(state=='civilian')
            end
        ''')
