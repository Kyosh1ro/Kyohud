"""Remote perk synchronization must re-read every source, even on limited frames."""
import unittest

from test_hud_crew_perkdeck_cost import _active


class CrewSyncCost(unittest.TestCase):
    def test_event_allocation_and_live_drift(self):
        lua = _active()
        lua.execute('''
            local leaf=deck_radial:child('radial_absorb_shield_active')
            local function sync() R:_sync_crew_perkdeck(managers.hud,nil) end
            jit.off()
            for i=1,20 do sync() end
            local old=R._crew_perkdeck[2]
            collectgarbage('stop')
            local start=collectgarbage('count')
            for i=1,256 do sync() end
            local bytes=(collectgarbage('count')-start)*4
            collectgarbage('restart')
            assert(old~=R._crew_perkdeck[2] and old.leaves[1]==leaf)
            assert(leaf:alpha()==0 and shown:visible() and card:verify_deck())
            leaf:set_visible(false);sync()
            assert(not R._crew_perkdeck[2] and not shown:visible() and leaf:alpha()==1)
            leaf:set_visible(true);sync()
            assert(R._crew_perkdeck[2].leased and shown:visible() and leaf:alpha()==0)
            assert(bytes<1050,'bytes/event: '..bytes)
        ''')

    def test_nested_sync_and_wrapped_acquisition_keep_private_inputs(self):
        lua = _active()
        lua.execute('''
            local scratch=assert(R._crew_deck_scratch)
            local raw=R._h5_acquire_group
            local captured
            R._h5_acquire_group=function(self,key,targets,source,...)
                if key=='crew_deck_2' and not captured then
                    captured=source
                    assert(not self._crew_deck_scratch)
                    self:_sync_crew_perkdeck(managers.hud,nil)
                    assert(self._crew_deck_scratch~=scratch)
                end
                return raw(self,key,targets,source,...)
            end
            R:_sync_crew_perkdeck(managers.hud,nil)
            R._h5_acquire_group=raw
            R:_sync_crew_perkdeck(managers.hud,nil)
            assert(captured.manager==managers.hud and captured.entry_panel==R._crew_perkdeck[2].entry_panel)
            assert(R._crew_deck_scratch==scratch and not next(scratch.claimed) and not next(scratch.seen))
            assert(not scratch.source.entry_panel and not scratch.source.manager and not scratch.source.root_gen)
            assert(card:verify_deck() and R._crew_perkdeck[2].leased)
            R:_release_crew_perkdeck();assert(not R._crew_deck_scratch)
        ''')