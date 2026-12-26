"""Per-pass isolation in the actual HUD runtime."""
import unittest

from test_hud_local_h5_lifecycle import _local_runtime


class PriorityPass(unittest.TestCase):
    def test_priority_reuses_only_empty_workspaces_including_short_frames(self):
        _local_runtime().execute(r'''
            local r,h=kyohud.hud.runtime,kyohud.hud
            local inspect,slot
            for i=1,100 do
                local k,f=debug.getupvalue(r._apply_native_priority,i)
                if k=='inspect_priority' then inspect,slot=f,i;break end
            end
            assert(inspect)
            local first,second,outer,inner,visits,reads=nil,nil,nil,nil,0,0
            local p=panel_double:panel({name='priority_scratch'})
            p:set_shape(0,0,200,80);p:set_visible(true)
            local text=p:text({name='msg',text='TEST',font='f'})
            local root=h.crew._root
            text:set_shape(root:x(),root:y(),100,40);text:set_visible(false)
            mgr._hud_interaction={_hud_panel=p,_child_name_text='msg'}
            local visible=text.visible
            local nested=false
            text.visible=function(self)
                reads=reads+1
                if nested then
                    nested=false
                    r:_apply_native_priority(nil)
                    assert(root:visible(),'inner call reused the outer verdict')
                    return true
                end
                return visible(self)
            end
            debug.setupvalue(r._apply_native_priority,slot,function(s)
                visits=visits+1
                assert(s.runtime==r and s.manager==mgr and s.crew_root==root)
                assert(not s.hide_local and not s.hide_crew and next(s.reads)==nil)
                if visits==1 then first=s elseif visits==2 then second=s
                elseif visits==3 then outer=s elseif visits==4 then inner=s end
                inspect(s)
            end)
            r:update(mgr,10,.06);assert(h.crew._update_ran_now)
            r:update(mgr,10.008,.008);assert(not h.crew._update_ran_now)
            assert(reads==2 and visits==2 and first and second and root:visible())
            assert(first==second,'new priority context on a short frame')
            nested=true;r:_apply_native_priority(nil)
            assert(reads==4 and inner~=outer and not root:visible())
            for _,s in ipairs({inner,outer}) do
                for k,v in pairs(s) do
                    assert(k=='reads' and next(v)==nil,'retained decision, bound or HUD object: '..k)
                end
            end
            debug.setupvalue(r._apply_native_priority,slot,inspect)
            r:update(mgr,10.09,.082)
            assert(root:visible() and root==h.crew._root and reads==5)
            r:unmount();assert(not r._priority_scratch)
        ''')

    def test_priority_reuses_functions_but_not_lookups_between_calls(self):
        lua = _local_runtime()
        lua.execute(r'''
        local rt = kyohud.hud.runtime
        local root = kyohud.hud.crew._root
        local seen, distinct, hits = {}, 0, 0
        local function observe()
            local info = debug.getinfo(2, "nf")
            if info.name == "known_child" then
                hits = hits + 1
                if not seen[info.func] then seen[info.func]=true; distinct=distinct+1 end
            end
        end
        for i=1,5 do
            local before=hits
            debug.sethook(observe, "c")
            rt:_apply_native_priority(i)
            debug.sethook()
            assert(hits>before and root:visible())
        end
        assert(distinct==1, "child readers created: "..distinct)
        ''')

    def test_two_native_leaves_check_each_owned_region_once_per_leaf(self):
        from test_hud_e_native_replacement import _radial_runtime

        lua = _radial_runtime()
        lua.execute('''
            local hud = kyohud.hud
            local w, e = assert(hud.weapons._root), assert(hud.equipment._root)
            local function shown()
                return hud.player._root:visible() and w:visible() and e:visible() and hud.crew._root:visible()
            end
            assert(shown())
            local a = rad:bitmap({name='radial_rip'})
            local b = rad:bitmap({name='radial_absorb_shield_active'})
            a:set_shape(5, 5, 5, 5); a:set_visible(true)
            b:set_shape(12, 5, 5, 5); b:set_visible(true)
            local hits, enabled = 0, jit.status()
            jit.off(); jit.flush()
            debug.sethook(function()
                if debug.getinfo(2, 'n').name == '_aabb_overlap' then hits = hits + 1 end
            end, 'c')
            R:_apply_native_priority(2)
            debug.sethook()
            if enabled then jit.on() end
            assert(shown())
            observed = hits
            b:set_shape(w:x() + 1, w:y() + 1, 5, 5)
            R:_apply_native_priority(2.01)
            assert(not w:visible() and not e:visible() and b:visible() and hud.crew._root:visible())
            b:set_visible(false); R:update(m, 2.2, .19)
            assert(shown() and w == hud.weapons._root and e == hud.equipment._root)
        ''')
        # Crew, player union, weapons and equipment; both leaves are disjoint.
        self.assertEqual(lua.globals().observed, 8)

    def test_nested_priority_cannot_reuse_hidden_leaf_or_overwrite_outer_decision(self):
        lua = _local_runtime()
        lua.execute(r'''
        local rt, mgr = kyohud.hud.runtime, managers.hud
        local root = kyohud.hud.crew._root
        local p = panel_double:panel({name='priority_nested'})
        p:set_shape(0,0,200,80); p:set_visible(true)
        local leaf=p:text({name='prompt',text='X',font='f'})
        leaf:set_shape(root:x(),root:y(),120,60); leaf:set_visible(true)
        mgr._hud_interaction={_hud_panel=p,_child_name_text='prompt'}
        local visible, calls=leaf.visible,0
        leaf.visible=function(self)
            calls=calls+1
            if calls==1 then
                rt:_apply_native_priority(1,true)
                assert(root:visible(), 'inner pass must see hidden prompt')
                return true
            end
            return false
        end
        rt:_apply_native_priority(1)
        assert(calls==2 and not root:visible(), 'outer pass must yield')
        leaf.visible=visible; leaf:set_visible(false)
        rt:update(mgr,2,.1)
        assert(root:visible() and p:child('prompt')==leaf and not leaf:visible())
        ''')

    def test_throttled_update_preserves_roots_without_full_presentation(self):
        _local_runtime().execute('''
            local h=kyohud.hud
            local rt, mgr, p, c = h.runtime, managers.hud, h.player, h.crew
            local player, crew = assert(p._root), assert(c._root)
            rt:update(mgr,10,.05); rt:update(mgr,15,.05)
            assert(p._update_ran_now and c._update_ran_now)
            rt:update(mgr,15.008,.008)
            assert(not p._update_ran_now and not c._update_ran_now)
            assert(p._root==player and c._root==crew and p:verify() and c:_verify_render())
            rt:update(mgr,15.1,.092)
            assert(p._update_ran_now and c._update_ran_now)
            assert(p._root==player and c._root==crew and p:verify() and c:_verify_render())
        ''')
