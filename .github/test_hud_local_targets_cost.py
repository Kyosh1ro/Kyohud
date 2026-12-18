"""Local H5 allocations and attribution under the real runtime."""
import unittest

from test_hud_hitch_watch import watching
from test_hud_local_h5_lifecycle import _local_runtime


class LocalTargetsCost(unittest.TestCase):
    def test_same_pass_source_only_and_fresh_targets(self):
        _local_runtime().execute(r'''
            local acquire=R._h5_acquire_group
            local sources,targets={},{}
            R._h5_acquire_group=function(self,key,list,source,property)
                if key=='local_p_p' or key=='local_p_w' then
                    assert(source.manager==self._manager and source.root_gen==self._generation)
                    assert(source.entry_panel==self._h5_groups[key].entry_panel)
                    sources[key]=source;targets[key]=list
                end
                return acquire(self,key,list,source,property)
            end
            local function tick(t)
                R:update(managers.hud,t,.008)
                assert(sources.local_p_p and sources.local_p_w,'missing active groups')
                assert(sources.local_p_p==sources.local_p_w,'duplicate source descriptor')
                assert(not R._h5_groups.local_p_w.local_radial_writer)
                assert(#targets.local_p_p==10 and #targets.local_p_w==6)
            end
            tick(1.2)
            local previous,lists=sources,targets
            sources,targets={},{}
            tick(1.208)
            for k,source in pairs(previous) do
                assert(source~=sources[k] and lists[k]~=targets[k])
                for i,leaf in ipairs(lists[k]) do assert(leaf==targets[k][i]) end
            end
        ''')

    def test_exposure_memo_is_compact_and_does_not_survive_writes(self):
        _local_runtime().execute(r'''
            local coord=R._coordinate_h5_native_duplicates_unprofiled
            local memo,previous
            for i=1,100 do
                local name,fn=debug.getupvalue(coord,i)
                if name=='h5_root_exposed' then
                    debug.setupvalue(coord,i,function(root,reads)
                        assert(reads and reads.exposure_only,'full geometry cache')
                        assert(not memo or memo==reads)
                        memo=reads
                        return fn(root,reads)
                    end)
                    break
                end
            end
            local function run(expected)
                R:_coordinate_h5_native_duplicates()
                assert(memo and memo~=previous)
                previous,memo=memo,nil
                assert((R._h5_groups.local_p_p~=nil)==expected)
                assert((R._h5_groups.local_p_w~=nil)==expected)
            end
            local parent=kyohud.hud.player._root:parent()
            local alpha=parent:alpha()
            run(true);parent:set_alpha(0);run(false);parent:set_alpha(alpha);run(true)
        ''')

    def test_invisible_product_stops_before_parent_and_keeps_liveness_guard(self):
        _local_runtime().execute(r'''
            local exposed
            for i=1,100 do
                local name,fn=debug.getupvalue(R._coordinate_h5_native_duplicates_unprofiled,i)
                if name=='h5_root_exposed' then exposed=fn;break end
            end
            local parents,alphas=0,0
            local node={_alive=true, visible=function() return true end,
                alpha=function() alphas=alphas+1;return 0 end,
                parent=function() parents=parents+1 end}
            local function check() return exposed(node,{exposure_only=true}) end
            assert(not check() and alphas==1 and parents==0,'unnecessary parent traversal')
            local original=alive
            alive=function(p) if p==node then return node._alive end;return original(p) end
            node.visible=function() node._alive=false;return true end
            assert(not check() and alphas==1,'read alpha after loss')
            node._alive=true;node.visible=function() return true end
            node.alpha=function() return 1 end
            node.parent=function() error('unreadable') end
            assert(not check())
            node.parent=function() return nil end
            assert(check())
        ''')

    def test_local_phases_in_both_reports(self):
        watching().execute(r'''
            tick(155);tick(155.008);tick(165)
            assert(p.phases.h5_player_targets.count==2 and p.phases.h5_weapon_targets.count==2)
            for i=1,2 do
                local msg=log_texts[i]
                for _,name in ipairs({'h5_player_targets','h5_weapon_targets',
                        'h5_equipment_targets','player_native_acquire','h5_proof'}) do
                    assert(msg:find('peak_'..name..'=',1,true),name)
                end
            end
            assert(#log_texts[2]<1600)
        ''')