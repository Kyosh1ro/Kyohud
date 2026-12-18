"""Live verification costs: no inter-frame proofs or skipped native checks."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_hitch_watch import watching
from test_hud_player_reserve_replacement import _lua, SETUP, RESERVE_PRELIM


class CoordinationCosts(unittest.TestCase):
    def test_player_geometry_single_guard_and_fresh_reads(self):
        _local_runtime().execute("""
            local p=kyohud.hud.player
            local root=p._root
            local raw,scope,first,reads=pcall,0,nil,0
            pcall=function(f,...) scope=scope+1;return raw(f,...) end
            for _,key in ipairs({'x','y','w','h'}) do
                local fn=root[key]
                root[key]=function(self)
                    reads=reads+1
                    first=first or scope
                    if first~=scope then split=true end
                    return fn(self)
                end
            end
            assert(p:verify());pcall=raw
            assert(reads==4 and not split,'geometry guards: '..reads..'/'..tostring(split))
            local get=root.w
            root.w=function() error('detached') end
            assert(not p:verify());root.w=get;assert(p:verify())
            root.w=function() return 0/0 end
            assert(not p:verify());root.w=get;assert(p:verify())
        """)

    def test_reserve_reads_live_under_one_guard_per_leaf(self):
        vm, ok = _lua(setup=SETUP)
        self.assertTrue(ok)
        vm.execute(RESERVE_PRELIM + """
            local chain,s,rip,bg=mount_reserve()
            RT:update(mgr,1,.1);assert(rip:alpha()==0 and bg:alpha()==0)
            local raw,scope,reads,first=pcall,0,0,nil
            pcall=function(f,...) scope=scope+1;return raw(f,...) end
            for _,key in ipairs({'x','y','w','h','alpha','visible'}) do
                local fn=rip[key]
                rip[key]=function(self)
                    reads=reads+1;first=first or scope
                    if first~=scope then split=true end
                    return fn(self)
                end
            end
            assert(RT:_reserve_native_chain(mgr));pcall=raw
            assert(reads==6 and not split,'leaf guards: '..reads..'/'..tostring(split))
            local get=rip.w;rip.w=function() error('detached') end
            RT:update(mgr,1.008,.008)
            assert(rip:alpha()==.63 and bg:alpha()==.81)
            rip.w=get;RT:update(mgr,1.1,.092)
            assert(rip:alpha()==0 and bg:alpha()==0)
        """)

    def test_watch_splits_reserve_and_keeps_total(self):
        watching().execute("""
            tick(155);tick(155.008);tick(165)
            local ph=p.phases
            for _,key in ipairs({'reserve_sync','reserve_post'}) do
                assert(ph[key] and ph[key].count>0,key)
                for i=1,2 do assert(log_texts[i]:find('peak_'..key..'=',1,true),key) end
            end
            assert(ph.reserve.count==ph.reserve_sync.count+ph.reserve_post.count)
            assert(#log_texts[2]<1600)
        """)

    def test_damage_edges_read_each_channel_once_and_yield_on_fault(self):
        from test_hud_native_damage_feedback import _SETUP
        _local_runtime().execute(_SETUP + """
            local e=_EDGES[1];local get=e.color
            local reads,colors=0,0
            e.color=function(self)
                colors=colors+1
                local actual=get(self)
                return setmetatable({},{__index=function(_,k)
                    reads=reads+1;return actual[k]
                end})
            end
            R:update(mgr,1.208,.008)
            assert(not _DMG:visible() and colors>0)
            assert(reads==3*colors,'channel reads: '..reads..'/'..colors)
            e.color=function() return setmetatable({},{__index=function() error('lost') end}) end
            R:update(mgr,1.216,.008)
            assert(_DMG:visible() and not _FBROOT:visible())
            e.color=get;R:update(mgr,1.224,.008)
            assert(not _DMG:visible() and _FBROOT:visible())
        """)

    def test_card_fit_does_not_reread_just_observed_box(self):
        _local_runtime().execute("""
            local hud=kyohud.hud
            local card,actor=hud.crew._cards[1],hud.actors:get_crew_snapshot()[1]
            assert(card:update(actor,3) and card:verify())
            local reads=0
            for _,label in ipairs({card._name_text,card._health_text,card._armor_text,
                    card._equipment_text,card._cables_text,card._projectile_text}) do
                for _,key in ipairs({'w','h'}) do
                    local get=label[key]
                    label[key]=function(self)
                        if debug.getinfo(2,'f').func==card._fit then reads=reads+1 end
                        return get(self)
                    end
                end
            end
            assert(card:update(actor,3.1) and card:verify())
            assert(reads==0,'extra fit reads: '..reads)
            local label=card._name_text
            label:set_shape(label:x(),label:y(),1,label:h());assert(not card:verify())
            assert(card:update(actor,3.2) and card:verify() and label:w()>1)
        """)

    def test_objective_rows_selected_once_per_live_proof(self):
        from test_hud_objectives_visibility import _lua_native_ready
        vm, ok = _lua_native_ready()
        self.assertTrue(ok)
        vm.execute("""
            local o=kyohud.hud.objectives
            local select,reads=o.select_visible,0
            o.select_visible=function(...) reads=reads+1;return select(...) end
            assert(o:_verify_render());assert(reads==1,'selection calls: '..reads)
            local label=o._slot_prims[1].text
            local original=label.text
            label.text=function() error('detached') end
            assert(not o:_verify_render() and reads==1);label.text=original
            assert(o:_verify_render() and reads==2)
        """)

    def test_general_capture_includes_objective_proof(self):
        from test_hud_objectives_visibility import _lua_native_ready
        from test_hud_residual_probe import _rearm_with_sentinel
        vm, ok = _lua_native_ready()
        self.assertTrue(ok)
        vm.execute("""
            managers.player=managers.player or {}
            managers.player.player_unit=function() return {_alive=true} end
        """)
        _rearm_with_sentinel(vm)
        vm.execute("""
            local r=kyohud.hud.runtime
            r:_residual_tick(2);r:_residual_tick(7.1)
            assert(r._residual_probe.active)
            local o=kyohud.hud.objectives
            assert(o:_verify_render())
            local phase=r._residual_probe.phases.objective_verify
            assert(phase and phase.count==1,'missing objective proof')
        """)

    def test_h5_only_reuses_empty_key_storage_across_nested_passes(self):
        _local_runtime().execute("""
            local sync=R._sync_damage_feedback
            local outer,inside,nested
            R._sync_damage_feedback=function(self,ok,shown,m,entry,keys)
                assert(not next(keys),'stale handled group')
                if inside then
                    nested=keys;assert(nested~=outer)
                elseif not outer then
                    outer=keys;inside=true
                    self:_coordinate_h5_native_duplicates()
                    inside=false;assert(not next(outer))
                else
                    assert(keys==outer,'new scratch')
                end
                return sync(self,ok,shown,m,entry,keys)
            end
            R:_coordinate_h5_native_duplicates()
            assert(outer and nested and not next(outer) and not next(nested),'retained groups')
            R:_coordinate_h5_native_duplicates()
            assert(R._h5_groups.local_p_p and R._h5_groups.local_p_w)
            R:_release_all_h5();assert(not R._h5_handled_scratch)
        """)

    def test_callable_tables_do_not_qualify_as_engine_methods(self):
        vm, ok = _lua(setup=SETUP)
        self.assertTrue(ok)
        vm.execute(RESERVE_PRELIM + """
            local chain,s,rip,bg=mount_reserve()
            RT:update(mgr,1,.1);assert(P:verify() and rip:alpha()==0)
            local w=rip.w
            rip.w=setmetatable({},{__call=function(_,self) return w(self) end})
            assert(not RT:_reserve_native_chain(mgr),'invalid native method')
            rip.w=w
            local root=P._root;local x=root.x
            root.x=setmetatable({},{__call=function(_,self) return x(self) end})
            assert(not P:verify(),'invalid owned method')
            root.x=x;assert(P:verify())
        """)
