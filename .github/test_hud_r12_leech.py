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
