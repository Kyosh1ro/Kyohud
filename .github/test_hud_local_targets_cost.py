"""Local H5 allocations and exposure under the real runtime."""
import unittest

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

    def test_builtin_exposure_reuses_empty_rows_and_rechecks_after_nested_reads(self):
        _local_runtime().execute(r'''
            local p=kyohud.hud.player._root
            local parent=p:parent()
            local original=parent.visible
            local exposed
            for i=1,100 do
                local name,fn=debug.getupvalue(R._coordinate_h5_native_duplicates,i)
                if name=='h5_root_exposed' then exposed=fn;break end
            end
            assert(exposed)
            local passes,rows={},{}
            local function watch()
                if debug.getinfo(2,'f').func~=exposed then return end
                local _,root=debug.getlocal(2,1)
                local _,memo=debug.getlocal(2,2)
                if root==p and memo then passes[#passes+1]=memo end
            end
            local reads,mode=0,'open'
            parent.visible=function(self)
                reads=reads+1
                local memo=passes[#passes]
                rows[memo[p]]=true
                if mode=='nested' then
                    mode='open'
                    R:_coordinate_h5_native_duplicates()
                    inner_held=_LOCAL_NAME:alpha()==0
                    return false
                end
                if mode=='error' then error('unreadable') end
                return original(self)
            end
            local function step()
                local enabled=jit.status();jit.off();jit.flush()
                debug.sethook(watch,'c')
                local ok,msg=pcall(R._coordinate_h5_native_duplicates,R)
                debug.sethook();if enabled then jit.on() end;assert(ok,msg)
            end
            step();step()
            assert(reads==2 and #passes==2 and _LOCAL_NAME:alpha()==0)
            assert(passes[1]==passes[2],'fresh H5 workspace')
            local n=0
            for row in pairs(rows) do n=n+1;assert(next(row)==nil) end
            assert(n==1 and not passes[1][p] and not passes[1][parent])
            mode='nested';step()
            assert(reads==4 and #passes==4 and passes[3]~=passes[4])
            assert(inner_held and _LOCAL_NAME:alpha()==.7)
            mode='open';step();assert(reads==5 and _LOCAL_NAME:alpha()==0)
            mode='error';step();assert(reads==6 and _LOCAL_NAME:alpha()==.7)
            mode='open';step();assert(reads==7 and _LOCAL_NAME:alpha()==0)
            for row in pairs(rows) do assert(next(row)==nil) end
            R:_release_all_h5();assert(not R._h5_exposure_scratch)
        ''')

    def test_exposure_memo_is_compact_and_does_not_survive_writes(self):
        _local_runtime().execute(r'''
            local coord=R._coordinate_h5_native_duplicates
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
                local name,fn=debug.getupvalue(R._coordinate_h5_native_duplicates,i)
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