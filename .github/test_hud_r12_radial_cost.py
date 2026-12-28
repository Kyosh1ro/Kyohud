"""One current ancestry proof per radial branch, never one per frame or lease."""
import unittest

import test_hud_kingpin_terminal_contract as kingpin
import test_hud_perk_transitions as transitions
from test_hud_player import _lua
from test_hud_player_copr_replacement import COPR_PRELIM, SETUP
from test_hud_player_reserve_replacement import RESERVE_PRELIM


# The last read can move an earlier child without taking it outside the HUD.
# Retain the original getter and require recovery on the very same objects.
CHECK_LINKS = r'''
local function check_links(proof, last, key, nodes)
    local read = assert(last[key])
    for i, node in ipairs(nodes) do
        local parent = assert(node:parent())
        assert(proof(), 'positive '..i)
        last[key] = function(self, ...)
            node._parent = panel_double
            return read(self, ...)
        end
        local accepted = proof()
        assert(node:parent() == panel_double, 'missing read '..i)
        last[key], node._parent = read, parent
        assert(not accepted, 'stale link '..i)
        assert(proof(), 'recovery '..i)
    end
end
local function check_cost(proof, slot, root, max_slot, max_root)
    local a, b, sa, sb = 0, 0, slot.parent, root.parent
    function slot:parent() a=a+1; return sa(self) end
    function root:parent() b=b+1; return sb(self) end
    for i=1,2 do
        a, b = 0, 0
        assert(proof())
        assert(a > 0 and a <= max_slot and b > 0 and b <= max_root, 'parents: '..a..'/'..b)
    end
    slot.parent, root.parent = sa, sb
end
local function check_depth(proof, node, edges)
    local parent, prev = node:parent(), node:parent()
    assert(parent == RT._parent_panel)
    for i=1,16-edges do
        prev = prev:panel({name='level'..i})
        prev:set_visible(true); prev:set_alpha(1)
        node._parent = prev
        assert((not not proof()) == (i+edges+1 <= 16), 'invalid depth '..i)
    end
    node._parent = parent
    assert(proof())
end
'''

LEECH = COPR_PRELIM + CHECK_LINKS + r'''
local chain, sent, overlay, notches = mount_copr(true, .2)
RT:update(mgr, 1, .1)
assert(leases_exact(notches) and P:verify() and P._root:visible())
local function native() return RT:_copr_native_chain(mgr, #notches) end
local function proof() return RT:_copr_source_state(mgr, assert(native())) end
'''

RESERVE = RESERVE_PRELIM + CHECK_LINKS + r'''
local chain, sent, rip, bg = mount_reserve()
RT:update(mgr, 1, .1)
assert(reserve_is_exact(rip,bg) and P:verify() and P._root:visible())
local function native() return RT:_reserve_native_chain(mgr) end
local function proof() return native() and RT:_reserve_source_state(mgr) end
'''


class RadialProofTests(unittest.TestCase):
    def run_scene(self, script):
        vm, ok = _lua(setup=SETUP)
        self.assertTrue(ok)
        vm.execute(script)

    def test_leech_rechecks_exact_links_after_the_census(self):
        self.run_scene(LEECH + r'''
            check_links(native, overlay, 'children',
                {notches[1], notches[5], overlay, chain.radial, chain.player})
            assert(leases_exact(notches) and alphas_are(notches,0))
        ''')

    def test_leech_checks_the_shared_suffix_with_the_deepest_budget(self):
        self.run_scene(LEECH + r'''
            check_depth(native, chain.entry, 4)
            check_depth(proof, RT._root_panel, 4)
            check_cost(proof, chain.entry, P._root, 3, 4)
        ''')

    def test_leech_reuses_only_requests_for_the_same_held_population(self):
        self.run_scene(LEECH + r'''
            local nv = kyohud.hud.native_visibility
            local acquire, calls, requests, first = nv.acquire, 0
            local held = RT._copr_binding
            function nv:acquire(owner, generation, list)
                if list[1] and list[1].id == notches[1] then
                    calls = calls + 1
                    assert(#list == #notches)
                    for i,p in ipairs(notches) do
                        assert(list[i].id == p and list[i].property == 'alpha' and list[i].value == 0)
                    end
                    if not requests then requests, first = list, list[1]
                    elseif calls == 2 then assert(list == requests and list[1] == first, 'rebuilt requests')
                    else assert(list ~= requests and list[1] ~= first, 'reused retired requests') end
                end
                return acquire(self, owner, generation, list)
            end
            RT:update(mgr, 1.01, .01); RT:update(mgr, 1.02, .01)
            assert(calls == 2 and RT._copr_binding == held and leases_exact(notches))
            local old = notches
            overlay:clear(); notches = add_notches(overlay, chain)
            assert(old[1] ~= notches[1])
            RT:update(mgr, 1.2, .18)
            assert(calls == 3 and RT._copr_binding ~= held and leases_exact(notches))
            assert(lease_count(old) == 0 and P._root:visible() and P:verify())
        ''')

    def test_reserve_rechecks_exact_links_after_both_reads(self):
        self.run_scene(RESERVE + r'''
            check_links(native, bg, 'visible', {rip, bg, chain.radial, chain.player})
            local g = P._gauge
            check_links(proof, g._stored_health_fill, 'visible',
                {g._stored_health_bg, g._stored_health_fill, g.root, P._root})
            assert(reserve_is_exact(rip,bg))
        ''')

    def test_reserve_checks_the_shared_suffix_with_the_deepest_budget(self):
        self.run_scene(RESERVE + r'''
            check_depth(native, chain.entry, 3)
            check_depth(proof, RT._root_panel, 3)
            check_cost(proof, chain.entry, P._root, 2, 4)
        ''')

    def test_ability_and_terminal_hold_reject_a_moved_pair(self):
        for terminal in (False, True):
            with self.subTest(terminal=terminal):
                if terminal:
                    lua = kingpin.kingpin_lua()
                    for chunk in (kingpin.SETUP, kingpin.KINGPIN_ACTIVATE, kingpin.NEAR_TERMINAL, kingpin.EXPIRE):
                        lua.execute(chunk)
                    lua.execute('''
                        assert(_expiry_effect_inactive and _expiry_ability_entries==2)
                        function proof() return _R:_terminal_proof(_R._hacker_active_binding) end
                    ''')
                else:
                    lua = transitions.LocalActivities.runtime('copr_ability')
                    lua.execute('''
                        pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
                        publish(6); covered('copr_ability',6,6)
                        function proof() return _R:_hacker_active_chain() end
                    ''')
                lua.execute(CHECK_LINKS + r'''
                    local player = _ability_health_parent:parent()
                    check_links(proof, _ability_parent, 'alpha',
                        {_ability_meter, _ability_icon, _ability_parent, _ability_health_parent, player})
                    assert(_ability_sentinel:visible() and not _ability_icon:visible() and not _ability_meter:visible())
                ''')
