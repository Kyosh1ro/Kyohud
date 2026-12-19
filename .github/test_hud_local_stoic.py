"""Local vitals, delayed damage and loadout at actual publication boundaries."""
import json
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime
from test_hud_crew import STUBS, ROSTER_SETUP
from test_hud_final_integration import (
    NATIVE_INVENTORY_WEAPON_FIXTURE, NATIVE_EQUIPMENT_FIXTURE,
    NATIVE_CONSUMABLES_FIXTURE, EVENTS,
)
from test_hud_revised_e_composition import SETUP
from test_hud_player_delayed_trace import PREAMBLE

ROOT = Path(__file__).resolve().parents[1]
HUD = 'lib/managers/hudmanagerpd2'
TEAM = 'lib/managers/hud/hudteammate'
MODULES = {'layout', 'native_visibility', 'runtime', 'perk_native_writes', 'actors',
           'gauge', 'player', 'weapon', 'weapons', 'equipment'}

SOURCE = r'''
player_unit.inventory = function() return inventory end
managers.player.player_unit = function() return player_unit end
mgr, pm, slot = managers.hud, managers.player, HUDManager.PLAYER_PANEL
cd = {hp=100, ar=0, cap=0, debt=0, _unit=player_unit,
    get_real_health=function(self) return self.hp end, _max_health=function() return 100 end,
    get_real_armor=function(self) return self.ar end, _max_armor=function(self) return self.cap end,
    get_revives=function() return 4 end, remaining_delayed_damage=function(self) return self.debt end}
player_unit.character_damage = function() return cd end
pm.conversion=100
function pm:has_category_upgrade(cat, key)
    return cat=='player' and key=='armor_to_health_conversion' and self.conversion~=nil
end
function pm:upgrade_value(cat, key)
    if key=='armor_to_health_conversion' then return self.conversion end
end
function pm:has_activate_temporary_upgrade() return false end
tweak_data.gui={stats_present_multiplier=10}
HUDTeammate={}
entry=setmetatable(mgr._teammate_panels[slot], {__index=HUDTeammate})
entry._id,entry._main_player=slot,true
entry._armor_data={current=0,total=0}
entry._health_data={current=100,total=100}
entry._panel=panel_double:panel({name='slot'})
entry._player_panel=entry._panel:panel({name='player'})
radial=entry._player_panel:panel({name='radial_health_panel'})
entry._radial_health_panel=radial
delayed=radial:panel({name='radial_delayed_damage'})
function bitmap(parent,name,alpha,red)
    local p=parent:bitmap({name=name})
    p:set_shape(0,0,64,64); p:set_visible(true)
    p:set_color(Color(1,red,1,1)); p:set_alpha(alpha)
    return p
end
bg=bitmap(radial,'radial_bg',.8,1)
hp=bitmap(radial,'radial_health',.7,1)
ar=bitmap(radial,'radial_shield',.6,0)
da=bitmap(delayed,'radial_delayed_damage_armor',.65,0)
dh=bitmap(delayed,'radial_delayed_damage_health',.85,0)
da:set_visible(false); dh:set_visible(false)
indicator=bitmap(radial,'damage_indicator',0,1)
entry._panel:set_shape(1640,1000,64,64)
for _,p in ipairs({entry._panel,entry._player_panel,radial,delayed}) do
    p:set_visible(true); p:set_alpha(1); p:set_shape(p:x(),p:y(),64,64)
end
function shown(p)
    while p do
        if not alive(p) or not p:visible() or p:alpha()<=0 then return false end
        p=p:parent()
    end
    return true
end
function check_block(value,flask)
    local g=P._gauge
    assert(shown(g.health_text) and g.health_text:text()==value, 'health '..g.health_text:text())
    for i,ammo in ipairs({'006/026','025/095'}) do
        local c=W._cards[i]
        assert(shown(c._clip_text) and shown(c._reserve_text))
        assert(c._clip_text:text()..'/'..c._reserve_text:text()==ammo)
    end
    assert(shown(E._rows[4]._value) and E._rows[4]._value:text()==(flask or '1'), E._rows[4]._value:text())
    assert(RT._local_backdrop_verified and shown(RT._local_bg_panel))
    assert(P:verify() and W:verify() and E:verify())
end
'''


WRITERS = r'''
-- A deliberately small dispatcher: real actor PostHooks follow the relay.
function Hooks:PostHook(cls, name, id, callback)
    local original=cls[name]
    if not original then return end
    cls[name]=function(receiver,...)
        original(receiver,...)
        callback(receiver,...)
    end
end
function HUDManager:set_teammate_health(i,d) self._teammate_panels[i]:set_health(d) end
function HUDManager:set_player_health(d) self:set_teammate_health(self.PLAYER_PANEL,d) end
function HUDManager:set_teammate_armor(i,d) self._teammate_panels[i]:set_armor(d) end
function HUDManager:set_player_armor(d) self:set_teammate_armor(self.PLAYER_PANEL,d) end
function HUDManager:set_teammate_delayed_damage(i,d) self._teammate_panels[i]:set_delayed_damage(d) end
function HUDTeammate:set_delayed_damage(amount)
    self._delayed_damage=amount
    self:update_delayed_damage()
    if self._main_player then managers.network:session():send_to_peers('sync_delayed_damage_hud',amount) end
end
function HUDTeammate:update_delayed_damage()
    local r=self._radial_health_panel
    local a,h=r:child('radial_shield'),r:child('radial_health')
    local panel=r:child('radial_delayed_damage')
    local x,y=panel:child('radial_delayed_damage_armor'),panel:child('radial_delayed_damage_health')
    local d=self._delayed_damage or 0
    local part=math.min(self._armor_data.current,d)
    local ax=part>0 and part/self._armor_data.total or 0
    local hy=math.min(self._health_data.current,d-part)/self._health_data.total
    x:set_visible(ax>0); y:set_visible(hy>0)
    x:set_color(Color(1,ax,1-a:color().r,0)); y:set_color(Color(1,hy,1-h:color().r,0))
end
function HUDTeammate:set_armor(data)
    self._armor_data=data
    self._radial_health_panel:child('radial_shield'):set_color(Color(1,data.total>0 and data.current/data.total or 0,1,1))
    self:update_delayed_damage()
end
function HUDTeammate:set_health(data)
    local old=self._health_data.current
    self._health_data=data
    local p=self._radial_health_panel:child('radial_health')
    p:stop()
    local function step(v)
        p:set_color(Color(1,v,1,1)); self:update_delayed_damage()
    end
    if data.current<old then self:_damage_taken(); step(data.current/data.total)
    else p:animate(function()
        local start=p:color().r
        over(.2,function(f) step(math.lerp(start,data.current/data.total,f)) end)
    end) end
end
function HUDTeammate:_damage_taken()
    local p=self._radial_health_panel:child('damage_indicator')
    p:stop(); p:animate(callback(self,self,'_animate_damage_taken'))
end
function HUDTeammate:_animate_damage_taken(p)
    local t=3; p:set_alpha(1)
    while t>0 do t=t-coroutine.yield(); p:set_alpha(t/3) end
    p:set_alpha(0)
end
'''

DRIVER = r'''
sent={}
managers.network:session().send_to_peers=function(_,key,amount)
    assert(key=='sync_delayed_damage_hud'); sent[#sent+1]=amount
end
function callback(_,obj,key) return function(...) return obj[key](obj,...) end end
function math.lerp(a,b,f) return a+(b-a)*f end
function math.clamp(x,a,b) return math.max(a,math.min(b,x)) end
function over(duration,fn)
    local elapsed=0
    repeat elapsed=elapsed+coroutine.yield(); fn(math.min(1,elapsed/duration)) until elapsed>=duration
end
function resume(p,...)
    local ok,err=coroutine.resume(p.job,...); assert(ok,err)
    if coroutine.status(p.job)=='dead' then p.job=nil end
end
for _,p in ipairs({hp,indicator}) do
    function p:stop() self.job=nil end
    function p:animate(fn,...) self.job=coroutine.create(fn); resume(self,self,...) end
end
for _,p in ipairs({hp,ar,da,dh}) do
    local set=p.set_color
    p.colors=0
    function p:set_color(c)
        self.colors=self.colors+1
        set(self,c)
        if (self==da or self==dh) and debt_coupled or (self==hp or self==ar) and base_coupled then
            self._alpha=c.a
        end
    end
end
function debt(d)
    cd.debt=d; mgr:set_teammate_delayed_damage(slot,d)
    assert(sent[#sent]==d and entry._delayed_damage==d and entry._radial_health_panel==radial)
end
function health(v)
    cd.hp=v; mgr:set_player_health({current=v,total=100})
    assert(entry._health_data.current==v and entry._radial_health_panel==radial)
end
function armor(v)
    cd.ar=v; mgr:set_player_armor({current=v,total=cd.cap,no_hint=true})
    assert(entry._armor_data.current==v and entry._radial_health_panel==radial)
end
function check_debt(value)
    local b=RT._delayed_binding
    assert(b and b.leased and not b.release_pending,'debt not held')
    for _,leaf in ipairs({da,dh}) do
        assert(leaf:alpha()==0 and NV:_begin_native_color('kyohud_delayed_replacement',b.lease_gen,leaf),
            'lost debt alpha '..leaf:alpha())
    end
    local a=math.min(cd.ar,value)
    assert(da:visible()==(a>0) and dh:visible()==(value>a))
    assert(G._delayed_armor:visible()==(a>0))
    assert(G._health_effects.delayed_damage.amount==value)
    local w=0
    for _,p in ipairs(G._delayed_health) do if p:visible() then w=w+p:w() end end
    assert((w>0)==(value>a and cd.hp>0),'wrong debt interval')
end
'''

ARMORED = '''pm.conversion=nil; cd.cap=25; cd.ar=5; entry._armor_data={current=5,total=25}
ar:set_color(Color(1,.2,1,1))'''


def load_context(lua, context):
    lua.globals().RequiredScript = context
    for hook in json.loads((ROOT / 'mod.txt').read_text(encoding='utf-8-sig'))['hooks']:
        path = ROOT / hook['script_path']
        if hook['hook_id'] == context and path.stem in MODULES:
            lua.execute(path.read_text(encoding='utf-8-sig'), name='@' + hook['script_path'])


def mounted(before='', native=''):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = ROOT.as_posix() + '/'
    for chunk in (STUBS, ROSTER_SETUP, NATIVE_INVENTORY_WEAPON_FIXTURE,
                  NATIVE_EQUIPMENT_FIXTURE, NATIVE_CONSUMABLES_FIXTURE, EVENTS, SOURCE, native, before):
        lua.execute(chunk)
    for context in (TEAM, 'lib/managers/playermanager', 'lib/units/beings/player/playerinventory', HUD):
        load_context(lua, context)
    lua.execute(SETUP.replace("'frag',2,2", "'damage_control',1,1").replace(
        "'frag',{throwable=true}", "'damage_control',{ability=true,base_cooldown=10}"))
    lua.execute('NV=kyohud.hud.native_visibility; G=P._gauge; check_block("100%")')
    return lua


def combat(armored=False, coupled=True, extra=''):
    return mounted(PREAMBLE + (ARMORED if armored else '') + DRIVER +
                   '\ndebt_coupled=' + str(coupled).lower() + '\n' + extra, WRITERS)


class LocalDebtTests(unittest.TestCase):
    def test_idle_without_a_lease_skips_debt_work_not_live_transitions(self):
        for armored in (True, False):
            with self.subTest(armored=armored):
                lua = combat(armored=armored, extra='base_coupled=true')
                lua.execute('''
                    RT._stoic_trace_enabled=false
                    debt(0) -- PlayerDamage:init publishes an explicit zero
                    local chain=RT._delayed_native_chain
                    local reads=0
                    function RT:_delayed_native_chain(...)
                        reads=reads+1; return chain(self,...)
                    end
                    RT:update(mgr,1.1,.1); RT:update(mgr,1.101,.001)
                    assert(reads==0 and not RT._delayed_binding,'idle chain reads '..reads)
                    local getter=cd.remaining_delayed_damage
                    cd.remaining_delayed_damage=nil; RT:update(mgr,1.102,.001)
                    assert(reads>0 and not RT._delayed_binding)
                    cd.remaining_delayed_damage=getter; reads=0
                    cd.debt=12 -- live amount changed before its HUD relay
                    RT:update(mgr,1.103,.001); assert(reads>0)
                    debt(12); check_debt(12); check_block('100%')
                    debt(0); assert(not RT._delayed_binding.leased)
                    reads=0; RT:update(mgr,1.2,.1); RT:update(mgr,1.201,.001)
                    assert(reads==0 and not shown(dh) and not shown(da))
                    debt(18); check_debt(18); check_block('100%')
                ''')

    def test_ownership_loss_and_interference_on_first_activation(self):
        for fault in ('entry._main_player=false', 'entry._id=slot-1',
                      'entry._peer_id=999', 'entry._ai=true'):
            with self.subTest(fault=fault):
                lua = combat()
                lua.execute('debt(12); check_debt(12)')
                lua.execute(fault)
                lua.execute('''
                    for _,t in ipairs({1.001,1.1,1.2}) do
                        RT:update(mgr,t,.01)
                        assert(shown(dh) and not RT._delayed_binding.leased)
                    end
                ''')
        lua = combat()
        lua.execute('''
            local set=dh.set_color
            function dh:set_color(c) set(self,c); self:set_alpha(.000001) end
            debt(12); assert(dh:alpha()==.000001 and da:alpha()==1)
            for _,t in ipairs({1.001,1.1,1.2}) do
                RT:update(mgr,t,.01); assert(shown(dh) and not shown(P._root))
            end
        ''')

    def test_last_tick_publishes_health_before_zero_debt(self):
        lua = combat(extra='base_coupled=true')
        lua.execute('''
            debt(1); health(96); RT:update(mgr,1.1,.1); check_debt(1)
            -- PlayerDamage removes the last chunk before damage_simple.
            cd.debt=0; health(95); check_block('95%')
            assert(G._health_effects.delayed_damage.amount==0 and not shown(dh))
            debt(0); assert(not dh:visible() and dh:alpha()==1 and da:alpha()==1)
            check_block('95%'); RT:update(mgr,1.101,.001); check_block('95%')
            RT:update(mgr,1.2,.099); check_block('95%')
        ''')

    def test_loss_yields_both_channels_before_tick_then_recovers(self):
        for fault, repair in (
            ('old=cd.remaining_delayed_damage; cd.remaining_delayed_damage=nil', 'cd.remaining_delayed_damage=old'),
            ('old=da.parent; da.parent=function() return radial end', 'da.parent=old'),
            ('old=da.set_alpha; da.set_alpha=function() end', 'da.set_alpha=old'),
            ('G._delayed_health[4]:set_alpha(.25)', ''),
            ('old=cd._unit; cd._unit={}', 'cd._unit=old'),
        ):
            with self.subTest(fault=fault):
                lua = combat()
                lua.execute('debt(12); RT:update(mgr,1.1,.1); check_debt(12)')
                lua.execute(fault)
                lua.execute('''
                    entry:update_delayed_damage()
                    assert(shown(dh) and not shown(P._root) and not shown(RT._local_bg_panel))
                    assert(shown(hp) and bg:alpha()==.8, 'hidden player must return its base leases now')
                ''')
                if 'remaining_delayed_damage' in fault or 'cd._unit' in fault:
                    lua.execute('''
                        for _,t in ipairs({1.11,1.12,1.2,1.21}) do
                            RT:update(mgr,t,.01); assert(shown(dh) and not shown(P._root))
                        end
                    ''')
                lua.execute(repair)
                lua.execute("RT:update(mgr,1.4,.1); check_debt(12); check_block('100%')")

    def test_restore_failure_retains_the_exact_generation_for_retry(self):
        lua = combat(coupled=False)
        lua.execute('''
            debt(12); check_debt(12)
            local b,gen=RT._delayed_binding,RT._delayed_binding.lease_gen
            local setter=dh.set_alpha; dh.set_alpha=function() end
            debt(0); assert(b.release_pending and b.lease_gen==gen and dh:alpha()==0)
            RT:update(mgr,1.1,.1); assert(b.release_pending and b.lease_gen==gen)
            dh.set_alpha=setter; RT:update(mgr,1.2,.1)
            assert(dh:alpha()==.85 and da:alpha()==.65 and not b.release_pending)
            debt(12); check_debt(12); assert(RT._delayed_binding.lease_gen~=gen)
        ''')

    def test_replaced_leaf_and_foreign_write_inside_setter(self):
        for fault in ('''local child=delayed.child
                         local other=bitmap(delayed,'other',.4,0)
                         function delayed:child(k)
                             if k=='radial_delayed_damage_health' then return other end
                             return child(self,k)
                         end''',
                      '''local set=dh.set_color
                         function dh:set_color(c) set(self,c); self:set_alpha(.000001) end'''):
            with self.subTest(fault=fault):
                lua = combat()
                lua.execute('debt(12); check_debt(12)')
                lua.execute(fault)
                lua.execute('''
                    debt(18); local leaf=delayed:child('radial_delayed_damage_health')
                    -- The unrelated bitmap is not one of the four coupled leaves.
                    assert(leaf:alpha()==(leaf==dh and .000001 or .4) and da:alpha()==1)
                    assert(not RT._delayed_binding.leased)
                    RT:update(mgr,1.1,.1); assert(leaf:alpha()~=0)
                ''')

    def test_external_write_is_not_laundered_by_publication_or_priority(self):
        for action in ('debt(18)', 'RT:_delayed_replacement_post_priority(1.11)',
                       'RT:update(mgr,1.11,.01)'):
            with self.subTest(action=action):
                lua = combat()
                lua.execute('debt(12); RT:update(mgr,1.1,.1); check_debt(12); da:set_alpha(.000001)')
                lua.execute(action)
                lua.execute('''
                    assert(not RT._delayed_binding.leased and dh:alpha()==1)
                    RT:update(mgr,1.2,.1); RT:update(mgr,1.3,.1)
                    assert(dh:alpha()==1 and not shown(P._root))
                ''')

    def test_bounded_writer_probe(self):
        lua = combat()
        lua.execute('''
            local open=io.open
            io.open=function(path)
                if path==ModPath..'KYO_RESIDUAL_PERF' then return {close=function() end} end
            end
            RT:_residual_load(); io.open=open
            local p=RT._residual_probe
            debt(12); assert(p and not p.active)
            p.active=true; debt(18); health(96); RT:update(mgr,1.1,.1)
            local logs={}; log=function(s) logs[#logs+1]=s end
            RT:_residual_finish()
            assert(p.done and table.concat(logs):find('local_debt_write 2 ',1,true),'missing debt phase')
            assert(table.concat(logs):find('local_base_write 1 ',1,true))
            debt(19); assert(p.phases.local_debt_write.count==2)
        ''')

    def test_second_hit_and_tick_never_yield_the_loadout(self):
        for coupled in (False, True):
            for armored in (False, True):
                with self.subTest(coupled=coupled, armored=armored):
                    lua = combat(armored, coupled)
                    lua.execute(r'''
                        assert(not RT._delayed_binding and da:alpha()==.65 and dh:alpha()==.85)
                        debt(12); health(96); RT:update(mgr,1.1,.1)
                        assert(da.colors==2 and dh.colors==2 and hp.colors==1 and #sent==1)
                        check_block('96%'); check_debt(12)
                        local gen=RT._delayed_binding.lease_gen
                        debt(18); health(94); RT:update(mgr,1.2,.1)
                        assert(shown(P._root), KYO_TRACE_TEXT)
                        check_block('94%'); check_debt(18)
                        cd.debt=16.38; health(92.38); debt(16.38)
                        check_debt(16.38); check_block('92%')
                        RT:update(mgr,1.201,.001); check_debt(16.38); check_block('92%')
                        RT:update(mgr,1.3,.099); check_debt(16.38); check_block('92%')
                        assert(gen==RT._delayed_binding.lease_gen and #sent==3)
                        assert(not KYO_TRACE_TEXT:find('FIRSTFAIL',1,true),KYO_TRACE_TEXT)
                    ''')

    def test_first_activation_purge_and_exact_restore_before_update(self):
        for coupled in (False, True):
            with self.subTest(coupled=coupled):
                lua = combat(coupled=coupled)
                lua.execute(r'''
                    debt(12); assert(dh:visible() and dh:color().r==.12 and not da:visible())
                    check_debt(12); check_block('100%')
                    debt(18); check_debt(18); check_block('100%')
                    debt(0); check_block('100%')
                    assert(not dh:visible() and not da:visible() and #sent==3)
                    assert(dh:alpha()==(debt_coupled and 1 or .85) and da:alpha()==(debt_coupled and 1 or .65))
                    assert(not RT._delayed_binding or not RT._delayed_binding.leased)
                    assert(G._health_effects.delayed_damage.amount==0)
                    for _,p in ipairs(G._delayed_health) do assert(not p:visible()) end
                ''')


class LocalRadialTests(unittest.TestCase):
    def test_live_geometry_uses_one_shape_read_and_rejects_bad_tuples(self):
        lua = combat(armored=True, extra='base_coupled=true')
        lua.execute('''
            local p=G.armor_fill
            local x,y,w,h=p.x,p.y,p.w,p.h
            local singles,shapes=0,0
            for _,key in ipairs({'x','y','w','h'}) do
                local get=p[key]
                p[key]=function(self) singles=singles+1; return get(self) end
            end
            local function shape(self)
                shapes=shapes+1
                return x(self),y(self),w(self),h(self)
            end
            p.shape=shape
            assert(P:verify_perk('vitals') and P:verify())
            assert(shapes==2 and singles==0,'geometry calls '..shapes..'/'..singles)
            for i=1,4 do
                function p:shape()
                    local coords={shape(self)}; coords[i]=coords[i]+1; return unpack(coords)
                end
                assert(not P:verify_perk('vitals') and not P:verify())
                p.shape=shape; RT:update(mgr,1+i*.1,.1); assert(P:verify())
            end
            for _,bad in ipairs({function() error('unreadable') end,
                function() return x(p),y(p),w(p) end,
                function() return x(p),y(p),w(p),0/0 end}) do
                p.shape=bad; assert(not P:verify_perk('vitals'))
            end
            p.shape=shape; shapes,singles=0,0
            armor(5); assert(shapes==2 and singles==0 and ar:alpha()==0)
            local set=ar.set_color
            function ar:set_color(c) set(self,c); p.shape=function() return nil end end
            armor(5); assert(shown(ar) and not shown(P._root))
            p.shape=nil; RT:update(mgr,2,.1)
            assert(singles>0 and ar:alpha()==0 and P:verify_perk('vitals'))
        ''')

    def test_interpolation_reuses_forwarders_but_not_armor_evidence(self):
        lua = combat(armored=True, extra='''
            base_coupled=true
            local native=HUDTeammate.set_armor
            local panels,leaves={},{}
            panel_count,leaf_count=0,0
            function HUDTeammate:set_armor(data,...)
                assert(self==entry)
                local p=self._radial_health_panel
                local a=p:child('radial_shield')
                if not panels[p] then panels[p]=true; panel_count=panel_count+1 end
                if not leaves[a] then leaves[a]=true; leaf_count=leaf_count+1 end
                native(self,data,...)
                if fail then error('shield-failure') end
                return 1,nil,3,nil
            end
        ''')
        lua.execute('''
            debt(0)
            for i=1,8 do
                local d={current=5-i*.1,total=25,no_hint=true}
                local function results(...) assert(select('#',...)==4 and select(3,...)==3) end
                results(entry:set_armor(d))
                assert(entry._armor_data==d and entry._radial_health_panel==radial)
                assert(ar:alpha()==0 and ar:color().r==d.current/25 and G.armor_text:text()=='20%')
            end
            assert(panel_count==1 and leaf_count==1,'armor forwarders: '..panel_count..'/'..leaf_count)
            fail=true; local ok,msg=pcall(armor,6)
            assert(not ok and msg:find('shield-failure',1,true) and entry._radial_health_panel==radial)
            fail=false; armor(7); assert(G.armor_text:text()=='28%' and ar:alpha()==0)
            debt(12); armor(8); check_debt(12); assert(G.armor_text:text()=='32%')
            ar:set_alpha(.000001); armor(7)
            assert(not shown(P._root) and shown(ar) and shown(dh))
        ''')

    def test_interpolated_shield_without_debt_verifies_only_live_vitals(self):
        lua = combat(armored=True, extra='base_coupled=true')
        lua.execute('''
            local full,perk,capture=P.verify,P.verify_perk,P._capture_and_render
            local all,part,snap=0,0,0
            function P:verify(...) all=all+1; return full(self,...) end
            function P:verify_perk(kind,...)
                if kind=='vitals' then part=part+1 end
                return perk(self,kind,...)
            end
            function P:_capture_and_render(...) snap=snap+1; return capture(self,...) end
            for i=1,8 do
                mgr:set_player_armor({current=5-i*.1,total=25,no_hint=true})
                assert(ar:alpha()==0 and hp:alpha()==0 and G.armor_text:text()=='20%')
            end
            assert(all==0 and snap==0 and part>=16, 'interpolated armor: full checks '..all)
            local set=ar.set_color
            function ar:set_color(c) set(self,c); G.armor_text:set_text('bad') end
            armor(5); assert(shown(ar) and shown(hp) and not shown(P._root))
        ''')

    def test_unchanged_tween_checks_live_vitals_without_full_recapture(self):
        lua = combat(extra='base_coupled=true')
        lua.execute('''
            debt(12); health(96); health(98); check_debt(12); check_block('98%')
            local full,perk=P.verify,P.verify_perk
            local all,part=0,0
            function P:verify(...) all=all+1; return full(self,...) end
            function P:verify_perk(kind,...)
                if kind=='vitals' then part=part+1 end
                return perk(self,kind,...)
            end
            resume(hp,.05); check_debt(12)
            assert(all==0 and part>=2,'whole player rechecked on unchanged tween: '..all)
            for _,p in ipairs({G.health_text,G.armor_text,G._health_value_bg,G._armor_value_bg,
                G._health_value_frame[1],G._armor_value_frame[4],G.health_segments[2].fill,
                G.markers[2],G._delayed_armor,G._delayed_health[4]}) do
                local a=p:alpha(); p:set_alpha(.123)
                assert(not P:verify_perk('vitals')); p:set_alpha(a); assert(P:verify_perk('vitals'))
            end
            local set=hp.set_color
            function hp:set_color(c) set(self,c); G._delayed_health[4]:set_alpha(.25) end
            resume(hp,.05); assert(shown(hp) and shown(dh) and not shown(P._root))
        ''')

    def test_conflict_during_setter_or_between_publications(self):
        for fault in ('hp:set_alpha(.000001)', 'ar:set_alpha(.000001)', 'bg:set_alpha(.000001)',
                      '''local set=hp.set_color
                         function hp:set_color(c) set(self,c); self:set_alpha(.000001) end
                         health(90)'''):
            with self.subTest(fault=fault):
                lua = combat(extra='base_coupled=true')
                lua.execute(fault)
                lua.execute('''
                    for _,t in ipairs({1.001,1.1,1.2}) do
                        RT:update(mgr,t,.01)
                        assert(not shown(P._root) and shown(hp) and shown(ar) and shown(bg))
                        assert(hp:alpha()==.000001 or ar:alpha()==.000001 or bg:alpha()==.000001)
                    end
                ''')

    def test_slot_replacement_and_unit_loss_on_throttled_frame(self):
        for fault in ('mgr._teammate_panels[slot]=setmetatable({}, {__index=entry})',
                      'cd.get_real_health=nil', 'cd._unit={}', 'pm.player_unit=function() end'):
            with self.subTest(fault=fault):
                lua = combat()
                lua.execute('assert(bg:alpha()==0 and hp:alpha()==0 and ar:alpha()==0)')
                lua.execute(fault)
                lua.execute('RT:update(mgr,1.001,.001); assert(bg:alpha()==.8 and hp:alpha()==.7 and ar:alpha()==.6)')

    def test_raw_color_outside_writer_stays_foreign_even_without_the_panel_alias(self):
        for loss in ('', 'entry._radial_health_panel=nil',
                     'entry._radial_health_panel=nil; entry._main_player=nil; entry._id=nil'):
            with self.subTest(loss=loss):
                lua = combat(armored=True, extra='base_coupled=true')
                lua.execute('''
                    debt(12); RT:update(mgr,1.1,.1); check_debt(12)
                    assert(hp:alpha()==0 and ar:alpha()==0 and shown(P._root))
                    hp:set_color(Color(1,.75,1,1)) -- not a HUDTeammate publication
                    assert(hp:alpha()==1)
                ''')
                lua.execute(loss)
                lua.execute('''
                    for _,t in ipairs({1.101,1.2,1.3}) do
                        RT:update(mgr,t,.01)
                        assert(hp:alpha()==1 and ar:alpha()==.6 and shown(dh) and not shown(P._root),
                            'unmediated color reclaimed at '..t)
                    end
                    entry._radial_health_panel,entry._main_player,entry._id=radial,true,slot
                    RT:update(mgr,1.4,.1)
                    assert(shown(hp) and not shown(P._root))
                ''')

    def test_external_base_write_cannot_be_covered_on_the_next_frame(self):
        lua = combat(extra='base_coupled=true')
        lua.execute('''
            hp:set_alpha(.000001); health(90)
            assert(shown(hp) and not shown(P._root))
            for i=1,3 do RT:update(mgr,1+i*.1,.1); assert(shown(hp) and not shown(P._root)) end
        ''')

    def test_base_leases_during_hit_shield_heal_and_disable(self):
        for coupled in (True, False):
            for armored in (True, False):
                with self.subTest(coupled=coupled, armored=armored):
                    lua = combat(armored, coupled, 'base_coupled=debt_coupled')
                    lua.execute(r'''
                        local group=RT._h5_groups.local_p_p
                        function covered()
                            assert(RT._h5_groups.local_p_p==group)
                            for _,p in ipairs({hp,ar,bg}) do
                                assert(NV:_begin_native_color(group.owner,group.generation,p),'base alpha '..p:alpha())
                            end
                            assert(not indicator:visible() and entry._radial_health_panel==radial)
                        end
                        covered(); health(96); assert(hp:color().r==.96 and indicator.job)
                        covered(); check_block('96%')
                        armor(0); assert(ar:color().r==0); covered()
                        RT:update(mgr,1.005,.005); covered(); check_block('96%')
                        resume(indicator,.3); assert(indicator:alpha()==.9); covered()
                        debt(12); check_debt(12); health(100); assert(hp.job)
                        covered(); check_block('100%')
                        for i=1,4 do
                            resume(hp,.05)
                            assert(math.abs(hp:color().r-(.96+i*.01))<.00001)
                            covered(); check_block('100%'); check_debt(12)
                            RT:update(mgr,1.005+i*.02,.02); covered(); check_debt(12)
                        end
                        assert(not hp.job and hp.colors==5 and ar.colors==1)
                        health(100); assert(hp.job)
                        kyohud.settings.enable_player=false; RT:refresh_settings(mgr)
                        assert(ar:alpha()==(base_coupled and 1 or .6) and hp:alpha()==(base_coupled and 1 or .7))
                        assert(bg:alpha()==.8 and indicator:visible())
                        resume(hp,.2); assert(not hp.job and shown(dh) and shown(hp))
                    ''')

    def test_corruption_during_tween_and_source_loss_yield_before_tick(self):
        for change in ('G.health_text:set_text("bad")', 'cd.get_real_health=nil',
                       'player_unit.character_damage=function() return {} end',
                       'hp.parent=function() return panel_double end', 'hp:set_alpha(.000001)',
                       'hp.set_alpha=function() end'):
            with self.subTest(change=change):
                lua = combat(extra='base_coupled=true')
                lua.execute('health(80); RT:update(mgr,1.1,.1); health(90); assert(hp.job and hp:alpha()==0)')
                lua.execute(change)
                lua.execute('''
                    resume(hp,.1); assert(hp:color().r>.8 and hp:alpha()~=0)
                    assert(not RT._h5_groups.local_p_p and bg:alpha()==.8)
                ''')

    def test_animation_can_start_before_initial_acquisition(self):
        lua = combat(extra='''base_coupled=true
            hp:set_color(Color(1,.5,1,1))''')
        lua.execute('''
            kyohud.settings.enable_player=false; RT:refresh_settings(mgr)
            health(100); assert(hp.job and hp:alpha()~=0)
            kyohud.settings.enable_player=true; RT:refresh_settings(mgr); RT:update(mgr,2,.1)
            assert(hp:alpha()==0); resume(hp,.1); assert(hp:alpha()==0)
            check_block('100%')
        ''')


class LocalLifecycleTests(unittest.TestCase):
    def test_flask_charges_native_recharge_and_acceleration(self):
        lua = combat(extra='base_coupled=true')
        lua.execute('''
            local row=E._rows[4]
            assert(E:get_snapshot().projectile.projectile_id=='damage_control')
            debt(12); health(96); check_block('96%','1'); check_debt(12)
            _game_clock:set_time(1000); pm:_native_set_replenish_timer(1010)
            mgr:set_teammate_grenade_cooldown(slot,{duration=10,end_time=1010})
            RT:update(mgr,1.1,.1); check_block('96%','1')
            pm:_native_set_grenades('damage_control',0,1)
            mgr:set_teammate_grenades_amount(slot,{amount=0}); debt(0)
            RT:update(mgr,1.2,.1); check_block('96%','10s')
            _game_clock:set_time(1002); debt(8); RT:update(mgr,1.3,.1)
            check_block('96%','8s'); check_debt(8)
            pm._timers.replenish_grenades.t=1006
            mgr:set_teammate_grenade_cooldown(slot,{duration=10,end_time=1006})
            RT:update(mgr,1.4,.1); check_block('96%','4s'); check_debt(8)
            assert(shown(row._recharge_reveal) and not E._rows[5]._root:visible())
            _game_clock:set_time(1006); pm:_native_clear_replenish_timer()
            pm:_native_set_grenades('damage_control',1,1); mgr:set_teammate_grenades_amount(slot,{amount=1})
            RT:update(mgr,1.5,.1); check_block('96%','1'); check_debt(8)
            assert(E._rows[4]==row and not row._recharge_reveal:visible())
        ''')

    def test_down_swan_revive_rebuild_and_replacement_unit(self):
        lua = combat(extra='base_coupled=true')
        lua.execute('''
            debt(12);health(80);debt(0);health(0)
            for i,icon in ipairs({'mugshot_swansong','mugshot_downed'}) do
                mgr:set_teammate_condition(slot,icon,'Down')
                RT:update(mgr,1+i*.1,.1); check_block('0%')
                assert(P._condition_text:text()=='Down' and hp:alpha()==0)
            end
            mgr:set_teammate_condition(slot,'mugshot_normal','')
            health(40); resume(hp,.2); RT:update(mgr,1.4,.1);check_block('40%')
            assert(P._condition_text:text()==''); debt(12); check_debt(12)
            local old=P._root
            kyohud.settings.enable_hud_foundation=false; RT:refresh_settings(mgr)
            assert(shown(hp) and shown(dh) and ar:alpha()==.6 and bg:alpha()==.8)
            kyohud.settings.enable_hud_foundation=true; RT:refresh_settings(mgr); RT:update(mgr,2,.1)
            assert(P._root~=old); G=P._gauge; check_debt(12); check_block('40%')
            debt(0); local first=player_unit
            player_unit={_alive=true,inventory=first.inventory,character_damage=first.character_damage}
            local replaced={}; for k,v in pairs(cd) do replaced[k]=v end
            cd=replaced; cd._unit=player_unit; cd.hp=100; cd.cap=25; cd.ar=20; pm.conversion=nil
            entry._armor_data={current=20,total=25}; entry._health_data={current=100,total=100}
            RT:update(mgr,2.1,.1); check_block('100%')
            assert(shown(G.armor_text) and G.armor_text:text()=='80%' and ar:alpha()==0)
        ''')

    def test_install_once_arity_errors_and_real_receiver(self):
        lua = combat(extra='''
            local native=HUDTeammate.update_delayed_damage
            function HUDTeammate:update_delayed_damage(...)
                assert(self==entry); native(self,...)
                if fail then error('native-failure') end
                return 1,nil,3,nil
            end
        ''')
        lua.execute('a=HUDTeammate.set_health; b=HUDTeammate.update_delayed_damage')
        load_context(lua, TEAM)
        lua.execute('''
            assert(a==HUDTeammate.set_health and b==HUDTeammate.update_delayed_damage)
            debt(12);check_debt(12)
            local function args(...) assert(select('#',...)==4); local x,y,z,t=...; assert(x==1 and y==nil and z==3 and t==nil) end
            args(entry:update_delayed_damage()); assert(da.colors==2 and dh.colors==2)
            fail=true; local ok,msg=pcall(health,85)
            assert(not ok and msg:find('native-failure',1,true) and entry._radial_health_panel==radial)
            assert(#sent==1 and shown(dh))
        ''')


class LocalArmorTests(unittest.TestCase):
    def test_dds_cells_and_debt_scale_with_the_reclaimed_width(self):
        lua = combat(extra='''
            local mt=getmetatable(panel_double).__index
            local bitmap=mt.bitmap
            function mt:bitmap(cfg)
                local p=bitmap(self,cfg)
                if cfg.texture=='guis/textures/kyohud/player_cells' then
                    function p:texture_width() return 64 end
                    function p:texture_height() return 128 end
                end
                return p
            end
            -- SETUP installs DB.has just before mounting with the cells already loaded.
            BLT=BLT or {}; BLT.AssetManager={}; blt={}
        ''')
        lua.execute('''
            assert(G._value_surface,'DDS values not mounted')
            local box=G._armor_value_bg
            assert(shown(G._health_value_bg) and not box:visible())
            local width=box.texture_width
            function box:texture_width() return 1 end
            assert(not P:verify_perk('vitals')); box.texture_width=width
            debt(12); check_debt(12); check_block('100%')
            local seg=G.health_segments[4].background
            local w=G._delayed_health[4]:w()
            assert(w>0 and w<seg:w() and P:verify_perk('vitals'))
            debt(0); pm.conversion=nil; cd.cap=25; entry._armor_data.total=25
            RT:update(mgr,1.1,.1); debt(12); check_debt(12)
            assert(G._armor_value_bg==box and shown(box) and G.armor_text:text()=='0%')
            assert(G._delayed_health[4]:w()<w and P:verify_perk('vitals'))
        ''')

    def test_conversion_without_armor_publication_and_return_on_same_primitives(self):
        lua = mounted()
        lua.execute(r'''
            assert(hp:alpha()==0 and G._health.current==100 and G._armor.total==0)
            local text,box,bar,track=G.armor_text,G._armor_value_bg,G.health_fill,G._armor_bg
            local w,x,y=bar:w(),W._root:x(),E._root:y()
            assert(not text:visible() and not box:visible(), 'converted armor still shows '..text:text())
            for _,edge in ipairs(G._armor_value_frame or {}) do assert(not edge:visible()) end
            assert(ar:alpha()==0 and bg:alpha()==0 and hp:alpha()==0)
            assert(track:x()+track:w()<=G.root:w() and bar:w()>0)
            pm.conversion=nil; cd.cap=25; entry._armor_data={current=0,total=25}
            RT:update(mgr,1.1,.1)
            check_block('100%')
            assert(text==G.armor_text and box==G._armor_value_bg and bar==G.health_fill)
            assert(shown(text) and text:text()=='0%' and shown(box) and bar:w()<w)
            assert(ar:alpha()==0 and bg:alpha()==0 and hp:alpha()==0)
            assert(x==W._root:x() and y==E._root:y())
            kyohud.settings.player_value_mode=2
            cd.cap=0; entry._armor_data.total=0; pm.conversion=100
            RT:update(mgr,1.2,.1)
            check_block('1000'); assert(not text:visible() and bar:w()==w)
            box:set_visible(true); assert(not P:verify())
            RT:update(mgr,1.201,.001)
            assert(ar:alpha()==.6 and bg:alpha()==.8)
            RT:update(mgr,1.3,.1); assert(not box:visible() and ar:alpha()==0)
        ''')

    def test_zero_tuple_alone_or_stale_conversion_never_covers_shield(self):
        for change in ('pm.conversion=nil', 'pm.conversion=50', 'cd.get_real_armor=nil',
                       'entry._armor_data.total=25', 'entry._ai=true', 'entry._main_player=false',
                       'player_unit.character_damage=function() return {} end'):
            with self.subTest(change=change):
                lua = mounted()
                lua.execute('assert(ar:alpha()==0 and bg:alpha()==0)')
                lua.execute(change)
                lua.execute('RT:update(mgr,1.001,.001); assert(ar:alpha()==.6 and bg:alpha()==.8)')
                lua.execute('RT:update(mgr,1.1,.1); assert(ar:alpha()==.6 and bg:alpha()==.8)')
                lua.execute('assert(shown(G.armor_text) and G.armor_text:text()=="--")')
