"""R11.4: verify live properties on both sides of native writes."""
import unittest

from test_hud_local_stoic import combat
from test_hud_native_damage_feedback import _local_runtime, _SETUP
from test_hud_native_visibility import _lua_with
from test_hud_perk_native_writes import fixture


class RuntimeCostTests(unittest.TestCase):
    def test_tail_release_keeps_other_bindings_not_values(self):
        lua, loaded = _lua_with(None)
        self.assertTrue(loaded)
        lua.execute(r"""
        local a,b,c = _make_obj('a'),_make_obj('b'),_make_obj('c')
        local nv = kyohud.hud.native_visibility:new({[a]={alpha=true},[b]={alpha=true},[c]={visible=true}})
        local one = {{id=a,property='alpha',value=0}}
        local two = {{id=b,property='alpha',value=0},{id=c,property='visible',value=false}}
        assert(nv:acquire('a',1,one) and nv:acquire('bc',2,two))
        local index = nv:_get_entry_index()
        local b_record = index.alpha[b]
        nv:release('bc',2)
        assert(c:visible() and b:alpha()==1 and a:alpha()==0)
        assert(nv:_get_entry_index()==index, 'rebuilt unchanged prefix')
        assert(not index.alpha[b] and not index.visible[c] and not index.positions[b_record])
        a:set_alpha(.31); assert(not nv:acquire('a',1,one))
        a:set_alpha(0); assert(nv:acquire('a',1,one))
        assert(nv:acquire('bc',3,two))
        local set = c.set_visible
        c.set_visible=function() return false end
        nv:release('bc',3)
        assert(not c:visible() and #nv._entries==2 and b:alpha()==1)
        c.set_visible=set
        nv:release('a',1)
        assert(a:alpha()==1 and nv:acquire('bc',3,{two[2]}))
        nv:release('bc',3); assert(c:visible() and #nv._entries==0)
        """)

    def test_full_and_targeted_samples_do_not_hide_drift(self):
        fixture().execute(r"""
        local g = _P._gauge
        for _,kind in ipairs({'maniac','vitals','dodge','absorption'}) do
            assert(g:verify_perk(kind),kind)
        end
        local p = g._info_meter_fill
        for _,key in ipairs({'x','visible','alpha','color'}) do
            local raw, reads = p[key], 0
            p[key] = function(...) reads=reads+1; return raw(...) end
            assert(g:verify() and reads>0,key)
            reads=0
            assert(g:verify_perk('maniac') and reads>0,key)
            p[key] = nil
        end
        local original = p.color
        for _,k in ipairs({'r','g','b'}) do
            for _,bad in ipairs({0/0,math.huge,-math.huge,false}) do
                p.color = function(self)
                    local c=original(self); local fake={r=c.r,g=c.g,b=c.b}
                    fake[k]=bad; return fake
                end
                assert(not g:verify_perk('maniac') and not g:verify(),k)
            end
        end
        p.color=nil
        assert(g:verify_perk('maniac') and g:verify())
        """)

    def test_feedback_and_native_write_boundaries(self):
        lua = _local_runtime()
        lua.execute(_SETUP)
        lua.execute(r"""
        _DMG:set_alpha(.6); R:update(mgr,1.3,.1)
        assert(not _DMG:visible() and _FBROOT:visible())
        for _,edge in ipairs(_EDGES) do assert(math.abs(edge:alpha()-.6*.65)<.001) end
        _DMG:set_alpha(0); R:update(mgr,1.31,.01)
        assert(_DMG:visible()==false and _FBROOT:visible()==false)
        local leaf=P._gauge._info_meter_fill
        local alpha=leaf.alpha
        leaf.alpha=function() return 0/0 end
        R:update(mgr,1.32,.01)
        assert(_DMG:visible() and not _FBROOT:visible())
        leaf.alpha=alpha
        R:update(mgr,1.5,.1)
        assert(not _DMG:visible())
        """)

    def test_both_local_writers_check_vitals_before_and_after(self):
        combat(armored=True).execute(r"""
        local check, sequence = RT._local_vitals_for_write, {}
        RT._local_vitals_for_write=function(self,target,refresh)
            assert(target==entry)
            sequence[#sequence+1]=refresh and 'before' or 'after'
            return check(self,target,refresh)
        end
        health(96); armor(12)
        assert(table.concat(sequence,',')=='before,after,before,after')
        assert(P._gauge._health.current==96 and P._gauge._armor.current==12)
        assert(entry._health_data.current==96 and entry._armor_data.current==12)
        assert(RT._h5_groups.local_p_p and P:verify_perk('vitals'))
        armor(11)
        assert(#sequence==6 and P._gauge._armor.current==11 and entry._armor_data.current==11)
        """)

    def test_release_and_reacquire_actual_h5_group(self):
        fixture().execute(r"""
        local nv=kyohud.hud.native_visibility
        local leaf=_chain.rimbg
        assert(leaf:alpha()==0 and nv:_get_entry_index().alpha[leaf])
        assert(_RT:_h5_release_group('local_p_maniac'))
        assert(not nv:_get_entry_index().alpha[leaf] and leaf:alpha()~=0)
        _RT:_sync_local_maniac(); assert(leaf:alpha()==0)
        local index=nv:_get_entry_index()
        local record=assert(index.alpha[leaf])
        assert(_RT:_h5_release_group('local_p_maniac'))
        assert(nv:_get_entry_index()==index and not index.alpha[leaf] and not index.positions[record])
        assert(leaf:alpha()~=0)
        """)
