"""Leech: native notch visibility is not the raw current health ratio."""
import unittest

from test_hud_player import _lua
from test_hud_player_copr_replacement import COPR_PRELIM, SETUP


BOOT = r'''
function HUDManager:set_copr_indicator(enabled, ratio)
    stock_calls = (stock_calls or 0) + 1
    stock_transition(enabled, ratio)
end
'''

SCENE = r'''
local chain, sent, overlay, notches = mount_copr(true, .2)
local function draw(red)
    for i, leaf in ipairs(notches) do
        leaf:set_visible(1 - (i-1)/#notches <= red + .01)
    end
end
function stock_transition(enabled, ratio)
    overlay:clear(); overlay:set_visible(enabled)
    _KY_copr_active, _KY_copr_ratio = enabled, ratio
    if enabled then notches = add_notches(overlay, chain) end
end
local function signal(enabled, ratio)
    mgr:set_copr_indicator(enabled, ratio)
    local fired = 0
    for _, hook in ipairs(Hooks._all) do
        if hook.method=='set_copr_indicator' and hook.kind=='post' then
            hook.fn(mgr, enabled, ratio); fired = fired + 1
        end
    end
    assert(fired==1)
end
RT:update(mgr, 1, .1)
assert(leases_exact(notches) and P:verify() and P._root:visible())
local gauge, root = P._gauge, P._root
local function expect(red, hp)
    assert(P._root==root and root:visible() and P:verify())
    assert(leases_exact(notches) and alphas_are(notches,0))
    assert(gauge.health_text:text()==hp..'%', gauge.health_text:text())
    for i,leaf in ipairs(notches) do
        local visible = 1 - (i-1)/#notches <= red + .01
        assert(leaf:visible()==visible)
        local mark = gauge._copr_markers[i]
        assert(mark:visible()==visible,'stale marker '..i..' at '..red)
        assert(not visible or (mark:alpha()>0 and mark:w()>0 and mark:h()>0))
    end
end
expect(.6, 60)
'''


class Leech(unittest.TestCase):
    def run_scene(self, script):
        vm, ok = _lua(setup=SETUP+BOOT)
        self.assertTrue(ok)
        prelim = COPR_PRELIM.replace('for i = 0, NOTCH_COUNT - 1 do\n        local notch =',
                                    'for i = 0, math.ceil(1/_KY_copr_ratio) - 1 do\n        local notch =')
        self.assertNotEqual(prelim, COPR_PRELIM)
        vm.execute(prelim+SCENE+script)

    def test_interpolated_notches_change_without_changing_live_health(self):
        self.run_scene(r'''
            cd._health = 80; sync_native(chain)
            local retained = gauge._copr_markers[2]
            for i,red in ipairs({.6,.69,.789,.79,.80}) do
                draw(red); RT:update(mgr,1+i*.014,.014); expect(red,80)
                assert(retained==gauge._copr_markers[2])
            end
        ''')

    def test_non_divisor_initial_damage_and_heal_thresholds(self):
        self.run_scene(r'''
            _KY_copr_ratio=.3; cd._health=78; sync_native(chain)
            overlay:clear(); notches=add_notches(overlay,chain)
            draw(.78); RT:update(mgr,1.1,.1); expect(.78,78)
            -- HUDTeammate:set_health snaps the target to .6, not .75.
            draw(.6); RT:update(mgr,1.11,.01); expect(.6,78)
            draw(.74); RT:update(mgr,1.12,.01); expect(.74,78)
            draw(.739); RT:update(mgr,1.2,.08); expect(.739,78)
        ''')

    def test_republish_and_withdraw_between_presentations(self):
        self.run_scene(r'''
            local old = notches
            signal(false)
            assert(stock_calls==1 and not overlay:visible())
            assert(lease_count(old)==0 and alphas_are(old,NOTCH_ALPHA),'stale leases')
            assert(marker_map(gauge,{false,false,false,false,false}) and P:verify())
            signal(true,.2); assert(stock_calls==2 and notches[1]~=old[1]); expect(.6,60)
            RT:update(mgr,1.01,.01); expect(.6,60)
        ''')

    HANDLES = r'''
        -- Separate Diesel handles can compare equal without hashing alike.
        local backing = setmetatable({}, {__mode='k'})
        local function equal(a,b) return backing[a] == backing[b] end
        local function wrap(node)
            if not node then return end
            local u = newproxy(true)
            backing[u]=node
            local mt=getmetatable(u)
            mt.__eq=equal
            mt.__index=function(_,k)
                local v=node[k]
                if type(v)=='function' then return function(_,...) return v(node,...) end end
                return v
            end
            return u
        end
    '''

    def test_ability_requires_both_leaves_even_with_aliased_handles(self):
        from test_hud_perk_transitions import LocalActivities
        LocalActivities.runtime('copr_ability').execute(self.HANDLES + r'''
            local child=_ability_parent.child
            local meter=wrap(_ability_meter)
            local duplicate=false
            function _ability_parent:child(k)
                if k=='ability_meter' then return meter end
                return child(self,k)
            end
            function _ability_parent:children()
                return {wrap(_ability_meter),duplicate and wrap(_ability_meter) or _ability_icon}
            end
            pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
            publish(6);covered('copr_ability',6,6)
            assert(_R:_hacker_active_chain())
            duplicate=true
            local both=_ability_parent:children()
            assert(both[1]==both[2] and not rawequal(both[1],both[2]))
            assert(not _R:_hacker_active_chain(),'installed chain accepted duplicate instead of icon')
            _R:update(_m,2.01,.01)
            assert(_ability_meter:visible() and _ability_icon:visible())
            duplicate=false;_R:update(_m,2.6,.59);covered('copr_ability',6,6)
            publish(0);fallback()
        ''')

    def test_notch_handles_can_change_without_changing_the_native_objects(self):
        self.run_scene(self.HANDLES + r'''
            local duplicate=false
            function overlay:child(k) return wrap(notches[tonumber(k)+1]) end
            function overlay:children()
                local out={}
                for i=#notches,1,-1 do out[#out+1]=wrap(notches[duplicate and i==1 and 2 or i]) end
                return out
            end
            local a,b=overlay:child('0'),overlay:children()[5]
            assert(a==b and not rawequal(a,b) and a~=overlay:child('1'))
            local function covered()
                assert(root:visible() and P:verify(), 'distinct handles hid the local HUD')
                assert(alphas_are(notches,0) and leases_exact(RT._copr_binding.leaves))
                assert(container_intact(overlay,chain.radial) and gauge.health_text:text()=='60%')
                return RT._copr_binding.lease_gen
            end
            RT:update(mgr,1.1,.1);local generation=covered()
            draw(.4);RT:update(mgr,1.11,.01);assert(covered()==generation)
            assert(marker_map(gauge,{false,false,false,true,true}))
            duplicate=true;RT:update(mgr,1.12,.01)
            assert(not root:visible() and alphas_are(notches,NOTCH_ALPHA),'aliased duplicate passed census')
            duplicate=false;RT:update(mgr,1.7,.58);covered()
            RT:unmount();assert(alphas_are(notches,NOTCH_ALPHA))
        ''')

    def test_priority_rechecks_the_current_notch_population(self):
        self.run_scene(r'''
            local old=overlay:child('0')
            local replacement=overlay:polygon({name='0',layer=0,triangles={Vector3(0,0,0),Vector3(5,0,0),Vector3(2,5,0)}})
            replacement:set_shape(0,0,chain.pw,chain.ph);replacement:set_alpha(NOTCH_ALPHA)
            replacement:set_visible(false)
            assert(overlay:child('0')==replacement and replacement~=old)
            RT:_apply_native_priority(1.01)
            assert(not root:visible(),'new population inherited a stale lease')
            assert(near(replacement:alpha(),NOTCH_ALPHA,0.0001))
            RT:update(mgr,1.7,.69);notches[1]=replacement;expect(.6,60)
            assert(near(old:alpha(),NOTCH_ALPHA,0.0001))
        ''')

    def test_priority_rejects_a_changed_tail_even_when_zero_is_still_held(self):
        for index in (4, 5):
            with self.subTest(index=index):
                self.run_scene('local index = ' + str(index) + r'''
                    local last = notches[5]
                    local name = tostring(index)
                    local p = overlay:polygon({name=name, layer=0,
                        triangles={Vector3(0,0,0),Vector3(5,0,0),Vector3(2,5,0)}})
                    p:set_shape(0,0,chain.pw,chain.ph); p:set_visible(true); p:set_alpha(NOTCH_ALPHA)
                    assert(overlay:child('0')==notches[1] and overlay:child(name)==p and last~=p)
                    assert(last:parent()==overlay and last:alpha()==0)
                    RT:_apply_native_priority(1.01)
                    assert(not root:visible(), 'a different tail inherited the original lease')
                    assert(p:alpha()==NOTCH_ALPHA and p:visible())
                    if index==4 then notches[5]=p else overlay:remove(p) end
                    RT:update(mgr,1.7,.69); expect(.6,60)
                    if index==4 then assert(last:alpha()==NOTCH_ALPHA) end
                ''')

    def test_crew_priority_requires_the_entire_held_numeric_run(self):
        import test_hud_crew_deck_collection as crew

        for change in ('alias', 'replace', 'append', 'remove'):
            with self.subTest(change=change):
                vm = crew._runtime()
                vm.globals().change = change
                vm.execute(crew.SETUP + self.HANDLES + r'''
                    local root = C._root
                    copr:set_shape(0,0,50,50); copr:set_visible(true); copr:set_alpha(1)
                    local extra = leaf(copr,'1',.5,.4)
                    local original = copr.child
                    if change=='alias' then
                        local fixed = {wrap(notch),wrap(extra)}
                        function copr:child(k) return fixed[tonumber(k)+1] end
                    end
                    update(1.5); update(1.6)
                    local function covered()
                        assert(C._root==root and root:visible() and card:verify_deck())
                        assert(card._deck_copr_fill:visible() and card._deck_copr_text:text()=='2/2')
                        assert(notch:alpha()==0 and extra:alpha()==0 and copr:alpha()==1)
                    end
                    covered()
                    if change=='alias' then
                        local old = copr:child('0')
                        function copr:child(k) return wrap(original(self,k)) end
                        assert(copr:child('0')==old and not rawequal(copr:child('0'),old))
                        R:_apply_native_priority(1.61)
                        assert(root:visible(), 'an alias is still the held leaf')
                        update(2.2); covered()
                        return
                    end
                    local foreign
                    if change=='remove' then copr:remove(extra)
                    else foreign=leaf(copr,change=='append' and '2' or '1',0,.4) end
                    assert(copr:child('0')==notch and notch:alpha()==0)
                    R:_apply_native_priority(1.61)
                    assert(not root:visible(), 'a partial crew lease hid the native obstacle')
                    if foreign then assert(foreign:alpha()==0); copr:remove(foreign) end
                    if change~='append' then extra=leaf(copr,'1',.5,.4) end
                    update(2.2); update(2.3); covered()
                ''')

    def test_inconsistent_population_or_failed_marker_yields(self):
        self.run_scene(r'''
            notches[4]:set_visible(false)
            RT:update(mgr,1.01,.01)
            assert(lease_count(notches)==0 and alphas_are(notches,NOTCH_ALPHA),'inconsistent notch')
            draw(.6); RT:update(mgr,1.6,.59); expect(.6,60)
            local mark=gauge._copr_markers[3]; local setter=mark.set_visible
            mark.set_visible=function() end
            draw(.4); RT:update(mgr,1.61,.01); assert(lease_count(notches)==0)
            mark.set_visible=setter
            RT:update(mgr,2.2,.59); expect(.4,60); assert(gauge._copr_markers[3]==mark)
        ''')
