"""Bounded follow-up windows and allocation contracts on the real runtime."""
import unittest

import test_hud_residual_probe as probe
from test_hud_local_h5_lifecycle import _local_runtime


def watching():
    lua = _local_runtime()
    lua.execute(probe.INSTALL_CLOCK_AND_LOG_COUNTERS)
    lua.execute(probe.SENTINEL_INSTALL.replace('local handle = {',
                'local handle = {read=function(_,n) assert(n==16); return "watch\\r\\n" end,'))
    try:
        lua.execute(probe.RUNTIME_PATH.read_text(encoding='utf-8-sig'))
    finally:
        lua.execute(probe.SENTINEL_RESTORE)
    lua.execute('''
        rt=kyohud.hud.runtime; p=rt._residual_probe
        function tick(t) rt:update(managers.hud,t,.008) end
        tick(10); tick(15); tick(35)
        assert(p.done and not p.active and #log_texts==1)
    ''')
    return lua


class HitchWatch(unittest.TestCase):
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

    def test_watch_deadline_loss_and_abort_are_terminal(self):
        watching().execute('tick(3635);tick(3756);assert(not p.watch and p.done)')
        watching().execute('managers.player.player_unit=function() end;tick(155);assert(not p.watch and p.done)')
        watching().execute('tick(155);tick(154);tick(300);assert(p.aborted and not p.watch and p.done)')

    def test_idle_trigger_reset_and_same_window_peak(self):
        watching().execute('''
            local n=clock_reads
            tick(36); tick(64.99); tick(65)
            assert(n==clock_reads and not p.active)
            local now=1; os.clock=function() return now end
            local raw=rt._coordinate_player
            rt._coordinate_player=function(...) now=now+.007;return raw(...) end
            tick(65.05)
            assert(p.active and p.phases.runtime.count==1, 'missed gap')
            tick(65.06); tick(75.06)
            local msg=log_texts[2]
            assert(#log_texts==2 and #msg<1600 and msg:find('trigger=gap'))
            assert(msg:find('frames=2 ') and msg:find('peak_player=7.000',1,true))
            assert(msg:find('peak_harmony_priority=') and msg:find('peak_harmony_duplicates='))
            assert(p.done and not p.active)
        ''')

    def test_periodic_budget_and_stop_on_backward_time(self):
        watching().execute('''
            local t=35
            for i=1,24 do
                t=t+120; tick(t); assert(p.active, 'periodic')
                t=t+10; tick(t); assert(not p.active and #log_texts==i+1)
                assert(log_texts[i+1]:find('trigger=periodic'))
            end
            local n=clock_reads; tick(t+121);assert(clock_reads==n and #log_texts==25)
        ''')
        watching().execute('tick(34);tick(160);assert(not p.active and #log_texts==1)')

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
            debug.sethook(function()
                local info=debug.getinfo(2,'nf')
                if info.name=='_pass_read' then read=info.func end
            end,'c')
            kyohud.hud.runtime:_apply_native_priority(1)
            debug.sethook();assert(read)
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
