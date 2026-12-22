"""R11.5: live remote sources, stable leases and retained presentation."""
import unittest

from test_hud_crew_perkdeck import _runtime
from test_hud_crew_perkdeck_cost import _active


NATIVE = r"""
local function add(parent,name)
    local p=parent:bitmap({name=name})
    p:set_visible(true); p:set_alpha(.82)
    return p
end
shield=add(deck_radial,'radial_shield')
for _,k in ipairs({'name','name_bg','callsign','callsign_bg'}) do add(deck_entry,k) end
for _,k in ipairs({'deployable_equipment_panel','cable_ties_panel'}) do
    local group=deck_player:panel({name=k})
    add(group,'bg'); add(group,'amount'); add(group,'equipment'); add(group,'cable_ties')
end
R:update(managers.hud,1.3,.05); R:update(managers.hud,1.4,.05)
assert(shield:alpha()==0 and R._h5_groups.crew_2 and C:_verify_render())
"""


class CrewRuntimeTests(unittest.TestCase):
    def test_idle_sources_and_live_reacquisition(self):
        _runtime().execute(NATIVE + r"""
        local leaf=deck_radial:bitmap({name='radial_custom'})
        leaf:set_color(Color(1,.4,1,1)); leaf:set_visible(true); leaf:set_alpha(0)
        local color,reads=leaf.color,0
        leaf.color=function(...) reads=reads+1; return color(...) end
        local function sync() R:_sync_crew_perkdeck(managers.hud,nil) end
        sync(); sync(); assert(reads==0,'unleased transparent shader reads '..reads)
        local scratch=R._crew_deck_scratch.empty_leaves
        assert(scratch and not next(scratch))
        leaf:set_alpha(.7); sync()
        local binding=assert(R._crew_perkdeck[2])
        assert(reads==1 and leaf:alpha()==0 and binding.data.dodge.ratio==.4)
        leaf:set_color(Color(0,.6,1,1)); sync()
        assert(reads==2 and R._crew_perkdeck[2].data.dodge.ratio==.6)
        assert(binding.data.dodge.ratio==.4 and binding.leaves[1]==leaf)
        leaf:set_visible(false); sync();sync()
        assert(reads==2 and math.abs(leaf:alpha()-.7)<.001 and not R._crew_perkdeck[2])
        assert(binding.leaves[1]==leaf and R._crew_deck_scratch.empty_leaves~=binding.leaves)
        """)

    def test_h5_stable_readback_and_roster(self):
        _runtime().execute(NATIVE + r"""
        local group=assert(R._h5_groups.crew_2)
        local generation, alpha, reads = group.generation, shield.alpha, 0
        shield.alpha=function(...) reads=reads+1;return alpha(...) end
        R:update(managers.hud,1.41,.01)
        assert(reads>0 and not C._update_ran_now)
        assert(R._h5_groups.crew_2==group and group.generation==generation)
        assert(group.entry_panel==deck_entry and not group._release_pending)
        shield.alpha=function() error('drift') end
        R:_sync_local_backdrop(1.42)
        assert(not R._h5_groups.crew_2 or R._h5_groups.crew_2._release_pending)
        shield.alpha=alpha
        -- Pending releases drain on the scheduled recovery pass, not a backdrop event.
        R:update(managers.hud,3,.05); R:update(managers.hud,3.01,.01)
        assert(R._h5_groups.crew_2~=group and shield:alpha()==0)
        managers.hud._teammate_panels[2]._peer_id=99
        R:_sync_local_backdrop(3.02)
        assert(not R._h5_groups.crew_2 and math.abs(shield:alpha()-.82)<.001)
        """)

    def test_only_the_displaced_card_reflows(self):
        _active().execute(r"""
        local snap, calls=A:get_crew_snapshot(), {0,0,0}
        assert(#C._cards==3 and snap[1].ai and not snap[2].ai and snap[3].ai)
        for i,c in ipairs(C._cards) do
            local raw=c.update
            c.update=function(...) calls[i]=calls[i]+1;return raw(...) end
        end
        local offset=assert(card._bottom_offset)
        card._bottom_offset=nil
        C:_present_cards(snap,1.5)
        assert(C:_verify_render() and card:verify_deck())
        assert(card._bottom_offset==offset and table.concat(calls,',')=='1,2,1')
        C:_present_cards(A:get_crew_snapshot(),1.6)
        assert(table.concat(calls,',')=='2,3,2' and C:_verify_render() and card:verify_deck())
        """)

    def test_renewal_refuses_external_writes_and_live_registry_changes(self):
        _runtime().execute(NATIVE + r"""
        local nv=kyohud.hud.native_visibility
        local group=R._h5_groups.crew_2
        assert(#group.requests>2)
        local a,b=group.requests[1].id,group.requests[2].id
        local function renew() return nv:acquire(group.owner,group.generation,group.requests) end
        local read=a.alpha
        a.alpha=function(self) b:set_alpha(.31);return read(self) end
        assert(not renew() and math.abs(b:alpha()-.31)<.001)
        b:set_alpha(0);a.alpha=read;assert(renew())
        local custom=nv._read_value
        nv._read_value=function(self,obj,...)
            if obj==b then return nil,true end
            return custom(self,obj,...)
        end
        assert(not renew()); nv._read_value=custom
        local rec=nv:_get_entry_index().alpha[b]
        a.alpha=function(self) rec.generation=-1;return read(self) end
        assert(not renew()); a.alpha=read; rec.generation=group.generation
        assert(renew())
        """)

    def test_alert_fit_reuses_only_unchanged_live_bounds(self):
        _active().execute(r"""
        local actor=A:get_crew_snapshot()[2]
        local p=card._alert_text
        local w,h,reads=p.w,p.h,0
        p.w=function(...) reads=reads+1;return w(...) end
        p.h=function(...) reads=reads+1;return h(...) end
        assert(card:update(actor,2))
        assert(reads==2,'duplicate alert bounds: '..reads)
        assert(card:verify())
        local set=p.set_shape
        set(p,p:x(),p:y(),w(p)+8,h(p))
        p.set_shape=function() end
        assert(card:update(actor,2.1) and not card:verify())
        assert(card._cache.alert.pw==w(p))
        p.set_shape=set
        assert(card:update(actor,2.2) and card:verify() and card._alert_text==p)
        """)

    def test_failed_card_normalization_repairs_later_leaves(self):
        _active().execute(r"""
        local actor=A:get_crew_snapshot()[2]
        local raw=card._name_text.alpha
        local reads=0
        card._name_text.alpha=function() reads=reads+1; error('detached') end
        card._downs_label:set_alpha(.25)
        assert(not card:update(actor,2))
        assert(reads==1 and not card._exp and not card.root:visible() and card._downs_label:alpha()==1)
        card._name_text.alpha=raw
        assert(card:update(actor,2.1) and card:verify())
        """)
