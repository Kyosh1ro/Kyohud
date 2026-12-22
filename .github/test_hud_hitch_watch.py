"""H5 lease indices, single-pass receipts and fresh visibility reads."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime


class H5PassIsolation(unittest.TestCase):
    def test_visible_lease_index_checks_owner_generation_and_replacement(self):
        from test_hud_perk_transitions import LocalActivities
        lua = LocalActivities.runtime('tag_team')
        lua.execute('''
            actions.tag_team={arg={{},player_unit}};publish(6,6)
            local r,nv=kyohud.hud.runtime,kyohud.hud.native_visibility
            local key='local_p_hacker_active'
            local g=r._h5_groups[key];local leaf=g.targets[1]
            local function held() return r:_h5_group_holds_visible(key,leaf) end
            assert(held())
            local raw,scans=ipairs,0
            ipairs=function(t) if t==nv._entries then scans=scans+1 end;return raw(t) end
            assert(held());ipairs=raw;assert(scans==0,'lease registry scan')
            local i,e=nv:_find_entry(leaf,'visible')
            e.generation=e.generation+1;assert(not held());e.generation=g.generation
            e.old_value=false;assert(not held());e.old_value=true
            nv._entries[i]={object=leaf,property='visible',owner='other',generation=g.generation,
                old_value=true,applied_value=false}
            assert(not held());nv._entries[i]=e;assert(held())
        ''')

    def test_h5_receipts_are_flat_and_cannot_cross_passes(self):
        _local_runtime().execute('''
            local hud=kyohud.hud;local r=hud.runtime
            local first=r:_coordinate_h5_native_duplicates()
            assert(first[hud.player]==nil,'per-module receipt table')
            local second=r:_coordinate_h5_native_duplicates()
            assert(first~=second and first[1]==hud.player and first[2]==hud.player._root)
        ''')

    def test_boolean_visibility_promotes_without_losing_false(self):
        _local_runtime().execute('''
            local read
            local enabled=jit.status()
            jit.off();jit.flush()
            debug.sethook(function()
                local info=debug.getinfo(2,'nf')
                if info.name=='_pass_read' then read=info.func end
            end,'c')
            kyohud.hud.runtime:_apply_native_priority(1)
            debug.sethook();if enabled then jit.on() end
            assert(read)
            local n,cache=0,{}
            local p={visible=function() n=n+1;return false end,alpha=function() return .5 end}
            local status,v=read(cache,p,'visible');assert(v==false and cache[p]==false,'visibility table')
            local _,a=read(cache,p,'alpha');assert(a==.5)
            local s,b=read(cache,p,'visible');assert(s==status and b==false and n==1)
            p.visible=function() return true end
            local _,fresh=read({},p,'visible');assert(fresh==true)
            p.x=function() error('unreadable') end
            p.parent=function() return nil end
            for key,expected in pairs({x='error',parent='ok',y='missing'}) do
                local code,value=read(cache,p,key);assert(code==expected and value==nil)
                p[key]=function() return 7 end
                code,value=read(cache,p,key);assert(code==expected and value==nil)
                local ok,v=read({},p,key);assert(ok=='ok' and v==7)
            end
        ''')

    def test_cooldown_reads_do_not_copy_activity_snapshot(self):
        from test_hud_perk_transitions import LocalActivities
        for projectile in ('tag_team', 'copr_ability'):
            with self.subTest(projectile=projectile):
                lua = LocalActivities.runtime(projectile)
                lua.execute('''
                    actions.tag_team={arg={{},player_unit}}
                    pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
                    _R:update(_m,10,.05); _R:update(_m,15,.05)
                    publish(6,6); covered(...,6,6)
                    local reads, timed, fresh = 0, _E._timed_snapshot, _E._fresh_cooldown
                    local timers = 0
                    _E._timed_snapshot=function(...) reads=reads+1;return timed(...) end
                    _E._fresh_cooldown=function(...) timers=timers+1;return fresh(...) end
                    _R:_coordinate_h5_native_duplicates()
                    assert(timers>0 and reads==0, 'unused activity copies: '..reads)
                    assert(_E:get_snapshot().activity.active and reads==1)
                    _R:update(_m,15.01,.01); covered(...,6,6)
                ''', projectile)
