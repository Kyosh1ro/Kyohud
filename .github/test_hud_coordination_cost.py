import unittest

from test_hud_assault_verify_reads import MOUNT_WARM, _lua_with_assault_state
from test_hud_local_h5_lifecycle import _local_runtime
from test_hud_player_reserve_replacement import RESERVE_PRELIM, SETUP, _lua
from test_hud_residual_probe import INSTALL_REPORT_LOG, _rearm_with_sentinel


class CoordinationCost(unittest.TestCase):
    def test_reserve_keeps_requests_not_proofs(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok)
        lua.execute(RESERVE_PRELIM + r'''
            local chain, sent, rip, bg = mount_reserve()
            RT:update(mgr, 1, .1)
            assert(reserve_is_exact(rip, bg))
            local acquire, calls, seen = NV.acquire, 0, {}
            NV.acquire = function(self, owner, generation, requests)
                if owner == RESERVE_OWNER then
                    calls = calls + 1
                    seen[requests] = true
                end
                return acquire(self, owner, generation, requests)
            end
            for i=1,10 do RT:update(mgr, 1+i*.008, .008) end
            assert(calls == 10 and reserve_is_exact(rip, bg))
            assert(not next(seen, (next(seen))), 'rebuilt requests')
            bg:set_alpha(.42)
            RT:update(mgr, 1.09, .01)
            assert(reserve_count()==0 and near(bg:alpha(), .42) and near(rip:alpha(), .63))
        ''')

    def test_missing_first_gauge_leaf_cannot_skip_both_checks(self):
        lua, ok = _lua(setup=SETUP)
        self.assertTrue(ok)
        lua.execute(RESERVE_PRELIM + r'''
            local chain, sent, rip, bg = mount_reserve()
            RT:update(mgr, 1, .1)
            assert(reserve_is_exact(rip, bg) and RT:_reserve_source_state(mgr))
            local gauge=P._gauge
            local old=gauge._stored_health_bg
            gauge._stored_health_bg=nil
            assert(not RT:_reserve_source_state(mgr), 'nil first leaf accepted')
            gauge._stored_health_bg=old
            assert(RT:_reserve_source_state(mgr))
        ''')

    def test_light_panels_reject_bad_parent_and_recover(self):
        lua, ok = _lua_with_assault_state()
        self.assertTrue(ok)
        lua.execute(MOUNT_WARM + r'''
            assert(A:_verify_render_light())
            local p=A._ticker_panel
            local parent, visible, reads=p.parent,p.visible,0
            p.parent=function() error('detached') end
            p.visible=function(...) reads=reads+1;return visible(...) end
            assert(not A:_verify_render_light() and reads==0)
            p.parent=parent
            assert(A:_verify_render_light() and reads>0)
        ''')

    def test_idle_crew_uses_stable_protected_hide(self):
        lua = _local_runtime()
        lua.execute(r'''
            local c=kyohud.hud.crew
            local root=c._cards[1].root
            local raw, setter, readers, count=pcall,root.set_visible,{},0
            root.set_visible=function(self,v)
                if v==false then count=count+1 end
                return setter(self,v)
            end
            pcall=function(fn,...)
                local before=count
                local ok,v=raw(fn,...)
                if count>before then readers[fn]=true end
                return ok,v
            end
            for i=1,3 do c:_present_cards({},i) end
            pcall=raw
            assert(count==3 and not root:visible())
            assert(not next(readers,(next(readers))), 'new hide closure')
        ''')

    def test_mission_checks_reuse_functions_not_readbacks(self):
        from test_hud_mission import _lua as mission_runtime
        from test_hud_mission_phase_probe import INSTALL_DISPATCH, MOUNT_CERTIFY
        lua, ok = mission_runtime()
        self.assertTrue(ok)
        lua.execute(INSTALL_DISPATCH)
        lua.execute(MOUNT_CERTIFY)
        lua.execute(r'''
            local m=kyohud.hud.mission
            _dispatch_feed(125)
            assert(m._native_acquired and m:_verify_render())
            local raw, seen, extra, calls=pcall,{},0,0
            local second=false
            pcall=function(fn,...)
                calls=calls+1
                if second and not seen[fn] then extra=extra+1 end
                seen[fn]=true
                return raw(fn,...)
            end
            for i=1,2 do
                m:_check_native_leaf()
                m:_sync_inks()
                assert(m:_verify_backgrounds() and m:_verify_labels())
                second=true
            end
            pcall=raw
            assert(calls>0 and extra==0,'new protected readers: '..extra)
            local p=m._bags_label_prim
            local rect=p.text_rect
            p.text_rect=function() error('unreadable') end
            assert(not m:_verify_labels())
            p.text_rect=rect
            local x,y,w,h=p:x(),p:y(),p:w(),p:h()
            p:set_shape(x+4,y,w,h)
            assert(not m:_verify_labels())
            p:set_shape(x,y,w,h); assert(m:_verify_render())
            _dispatch_feed(126)
            assert(m._timer_prim:text()=='02:06' and m._native_acquired)
        ''')

    def test_crew_paint_reuses_code_not_receipts(self):
        lua = _local_runtime()
        lua.execute(r'''
            local card=kyohud.hud.crew._cards[1]
            local actor=kyohud.hud.actors:get_crew_snapshot()[1]
            local raw, seen, extra, second=pcall,{},0,false
            pcall=function(fn,...)
                if debug.getinfo(fn,'u').nups>7 then
                    if second and not seen[fn] then extra=extra+1 end
                    seen[fn]=true
                end
                return raw(fn,...)
            end
            assert(card:update(actor,3))
            local first=card._exp
            second=true
            assert(card:update(actor,3.05))
            pcall=raw
            assert(card._exp~=first and card:verify())
            assert(next(seen) and extra==0,'new paint closures: '..extra)
        ''')

    def test_solo_crew_walks_once_and_releases_on_hidden_ancestor(self):
        from test_hud_crew_remote_deck_writers import remote_deck_runtime
        lua = remote_deck_runtime()
        lua.execute(r'''
            local rt=kyohud.hud.runtime
            local root=kyohud.hud.crew._root:parent()
            local raw, calls=alive,0
            alive=function(p) if p==root then calls=calls+1 end;return raw(p) end
            rt:_coordinate_h5_native_duplicates()
            alive=raw
            assert(rt._h5_groups.crew_2 and calls==1, 'ancestor validations: '..calls)
            local alpha=root:alpha()
            root:set_alpha(0)
            rt:_coordinate_h5_native_duplicates()
            assert(not (rt._h5_groups and rt._h5_groups.crew_2))
            root:set_alpha(alpha)
            rt:_coordinate_h5_native_duplicates()
            assert(rt._h5_groups.crew_2)
        ''')

    def test_crew_verification_rejects_drift_then_recovers(self):
        lua = _local_runtime()
        lua.execute(r'''
            local card=kyohud.hud.crew._cards[1]
            assert(card:verify())
            local p=card._name_text
            local text=p:text()
            p:set_text('wrong');assert(not card:verify())
            p:set_text(text);assert(card:verify())
        ''')

    def test_peak_includes_reserve_crew_and_assault_checks(self):
        lua = _local_runtime()
        lua.execute(INSTALL_REPORT_LOG)
        _rearm_with_sentinel(lua)
        lua.execute(r'''
            local rt, now=kyohud.hud.runtime,0
            os.clock=function() now=now+.001;return now end
            rt:update(managers.hud,10,.05);rt:update(managers.hud,15,.05)
            rt:update(managers.hud,36,.05)
            for _,name in ipairs({'reserve','crew_card_present','crew_card_verify',
                'assault_verify_light','assault_verify_full','perk_native_txn',
                'crew_roster','crew_snapshot','mission_verify','mission_labels_verify',
                'mission_layout','mission_sync','objectives_anim','recovery_mount'}) do
                assert(log_texts[1]:find('peak_'..name..'=',1,true),name)
            end
        ''')
