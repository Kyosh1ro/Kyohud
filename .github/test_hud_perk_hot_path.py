"""Read budgets on real perk updates, including deferred frames and recovery."""
import unittest

import test_hud_crew_perkdeck as crew
import test_hud_perk_transitions as perks


class PerkHotPathTests(unittest.TestCase):
    def test_idle_crew_deck_proves_hidden_leaves_once_per_pass(self):
        lua = crew._runtime()
        lua.execute(r'''
        local mgr = managers.hud
        R:update(mgr, 1.3, .05); R:update(mgr, 1.4, .05)
        local card = C._cards[2]
        local p = card._deck_hacker_fill
        assert(card._deck_hidden and not p:visible() and C._root:visible())
        local reads, visible, full = 0, p.visible, 0
        p.visible = function(...) reads = reads + 1; return visible(...) end
        for i = 1, 30 do
            reads = 0
            R:update(mgr, 1.4 + i * .008, .008)
            if C._update_ran_now then full = full + 1 end
            -- Full frames additionally render the body and verify the whole card.
            assert(reads == (C._update_ran_now and 3 or 1), 'hidden reads: '..reads)
        end
        assert(full > 0 and full < 30 and C._root:visible())
        reads = 0; R:_sync_crew_perkdeck(mgr, nil); assert(reads == 1)
        p.visible = visible
        local render = card._render_perkdeck
        card._render_perkdeck = function(self)
            local ok, proof = render(self)
            p:set_visible(true)
            return ok, proof
        end
        local component = kyohud.hud.crew_card
        assert(not component._render_and_verify_deck(card), 'forwarded stale proof')
        card._render_perkdeck = nil
        assert(component._render_and_verify_deck(card) and not p:visible())
        ''')

    def test_all_live_checks_every_handle_in_one_protected_pass(self):
        lua = crew._runtime()
        lua.execute(r'''
        R:update(managers.hud,1.3,.05); R:update(managers.hud,1.4,.05)
        local card=C._cards[2]
        local old, protect = alive, pcall
        local checked, calls, guards = {},0,0
        alive=function(p)
            if not checked[p] then checked[p]=true; calls=calls+1 end
            return old(p)
        end
        pcall=function(...) guards=guards+1; return protect(...) end
        local valid=card:_all_live()
        pcall=protect; alive=old
        assert(valid and calls==59 and checked[card._tile] and checked[card._alert_text] and checked[card.root] and checked[card._deck_damage_right])
        assert(guards==1, 'nested protection: '..guards)
        for _,fail in ipairs({card._health_text,card._deck_dodge,card._deck_damage_right,card._tile,card._alert_text}) do
            alive=function(p) if p==fail then error('unreadable') end;return old(p) end
            assert(not card:_all_live())
            if fail==card._deck_dodge or fail==card._deck_damage_right then assert(not card:verify_deck()) end
            alive=function(p) if p==fail then return 1 end;return old(p) end
            assert(not card:_all_live())
            alive=old; assert(card:_all_live() and card:verify_deck())
        end
        ''')

    def test_live_row_geometry_is_read_once_including_text_fit(self):
        lua = perks.LocalActivities.runtime('tag_team')
        lua.execute(r'''
        actions.tag_team={arg={{},player_unit}}
        publish(9,12); covered('tag_team',9,12)
        for _,id in ipairs({4,6}) do
            local row = _E._rows[id]
            local p = row._value
            local x,y,w,h = p:x(),p:y(),p:w(),p:h()
            local shapes, dimensions, fits = 0,0,0
            local measure = p.text_rect
            p.text_rect = function(...) fits=fits+1; return measure(...) end
            for _,key in ipairs({'x','y','w','h'}) do
                local get = p[key]
                p[key] = function(...) dimensions=dimensions+1; return get(...) end
            end
            p.shape = function() shapes=shapes+1; return x,y,w,h end
            assert(row:verify())
            assert(shapes==1 and dimensions==0 and fits==1, 'duplicate cell geometry')
            p.shape = function() return x,y,w end
            assert(not row:verify(), 'short tuple')
            p.shape = function() return x,y,w,0/0 end
            assert(not row:verify(), 'non-finite height')
            p.shape = function() error('unreadable') end
            assert(not row:verify(), 'throwing shape')
            p.shape = nil; dimensions=0; fits=0
            assert(row:verify() and dimensions==4 and fits==1, 'scalar fallback')
            p.text_rect = function() return 0,0,w+3,h end
            assert(not row:verify(), 'overflow')
            p.text_rect = measure
        end
        covered('tag_team',9,12)
        ''')

    def test_throttled_activity_measures_once_per_independent_check(self):
        for projectile in ('tag_team', 'copr_ability'):
            with self.subTest(projectile=projectile):
                lua = perks.LocalActivities.runtime(projectile)
                lua.execute(r'''
                local id = ...
                actions.tag_team={arg={{},player_unit}}
                pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
                publish(6,6); covered(id,6,6)
                local row = _E._rows[6]
                local p = row._value
                local measure, reads = p.text_rect, 0
                p.text_rect = function(...) reads=reads+1; return measure(...) end
                _game_clock:set_time(1000.25)
                assert(_E:_throttle_hacker_activity())
                -- Module preflight, row render, fresh post-render module proof.
                assert(reads==3, 'throttle label fits: '..reads)
                assert(math.abs(row._progress - 5.75/6)<.001 and p:text()=='6s')
                local original = row.render
                row.render = function(self,...)
                    local receipt = original(self,...)
                    p:set_shape(p:x()+12,p:y(),p:w(),p:h())
                    return receipt
                end
                assert(not _E:_throttle_hacker_activity(), 'interposed render cannot certify drift')
                row.render = nil
                ''', projectile)

    def test_interposed_preflight_and_fresh_source_cannot_pass_stale_proof(self):
        lua = perks.LocalActivities.runtime('tag_team')
        lua.execute(r'''
        actions.tag_team={arg={{},player_unit}}
        publish(6,6); covered('tag_team',6,6)
        local check, rows = _E.verify, _E._rows
        local p=rows[6]._track
        _E.verify=function(self,...)
            local ok,receipt=check(self,...)
            p:set_visible(false)
            return ok,receipt
        end
        assert(not _E:_throttle_hacker_activity() and not p:visible())
        p:set_visible(true)
        _E.verify=function(self,...)
            local ok,receipt=check(self,...)
            self._rows=nil
            return ok,receipt
        end
        assert(not _E:_throttle_hacker_activity())
        _E._rows=rows; _E.verify=check
        assert(_E:_throttle_hacker_activity())
        local render,source=rows[6].render,_E._radial_activity_source
        rows[6].render=function(self,...)
            render(self,...)
            _E._radial_activity_source=function() return nil end
        end
        assert(not _E:_throttle_hacker_activity() and not _E._hacker_activity_ok)
        rows[6].render=nil; _E._radial_activity_source=source
        assert(_E:_throttle_hacker_activity()); covered('tag_team',6,6)
        ''')

    def test_post_priority_walks_once_and_rechecks_after_each_mutation(self):
        lua = perks.LocalActivities.runtime('tag_team')
        lua.execute(r'''
        actions.tag_team={arg={{},player_unit}}
        publish(6,6); covered('tag_team',6,6)
        local root = _E._root:parent():parent()
        local parent, visible, alpha = root.parent, root.visible, root.alpha
        local n,v,a = 0,0,0
        root.parent = function(p) n=n+1; return parent(p) end
        root.visible = function(p) v=v+1; return visible(p) end
        root.alpha = function(p) a=a+1; return alpha(p) end
        for i=1,3 do
            n,v,a = 0,0,0
            _R:_hacker_active_post_priority(nil)
            assert(n==1 and v==1 and a==1, 'ancestor reads: '..n..'/'..v..'/'..a)
            assert(not _ability_meter:visible() and not _ability_icon:visible())
        end
        root.visible,root.alpha = visible,alpha
        local node, path = root, {}
        for i=1,5 do
            local up = {_alive=true, visible=function() return true end,
                alpha=function() return 1 end, parent=function() end}
            node.parent = function() return up end
            node, path[i] = up,up
        end
        -- Two parents to the HUD anchor, four more in the depth budget.
        path[5].alpha = function() return 0 end
        _R:_hacker_active_post_priority(nil); covered('tag_team',6,6)
        local t=10
        for _,failure in ipairs({'hidden','throw','nan','overflow','underflow'}) do
            if failure=='hidden' then path[4].visible=function() return false end
            elseif failure=='throw' then path[3].parent=function() error('parent') end
            elseif failure=='nan' then path[4].alpha=function() return 0/0 end
            else
                local a=failure=='overflow' and 1e240 or 1e-240
                path[3].alpha=function() return a end; path[4].alpha=path[3].alpha
            end
            _R:_hacker_active_post_priority(nil)
            assert(_ability_meter:visible() and _ability_icon:visible() and _ability_sentinel:visible(), failure)
            path[4].visible=function() return true end
            path[3].parent=function() return path[4] end
            path[3].alpha=function() return 1 end; path[4].alpha=path[3].alpha
            t=t+.1; _R:update(_m,t,.1); covered('tag_team',6,6)
        end
        root.parent = parent
        ''')

    def test_timer_does_not_rewrite_visible_tracks_but_repairs_drift(self):
        lua = perks.LocalActivities.runtime('tag_team')
        lua.execute(r'''
        actions.tag_team={arg={{},player_unit}}
        publish(6,6); covered('tag_team',6,6)
        local row=_E._rows[6]
        local writes=0
        for _,p in ipairs({row._fill,row._track}) do
            local set=p.set_visible
            p.set_visible=function(...) writes=writes+1; return set(...) end
        end
        local w=row._fill:w()
        for i=1,5 do
            _game_clock:set_time(1000+i*.1)
            assert(_E:_throttle_hacker_activity() and row._fill:w()<w)
            w=row._fill:w()
        end
        assert(writes==0, 'redundant visibility writes: '..writes)
        row._track:set_visible(false); writes=0
        -- Preflight rejects drift before writing. Only the renderer may repair it.
        assert(not _E:_throttle_hacker_activity() and writes==0)
        local function paint()
            return kyohud.hud.equipment_component.render_timer(row,_E._texts.active,'6s',row._progress)
        end
        assert(paint() and row._track:visible() and writes==1)
        row._fill:set_visible(false); row._fill.set_visible=function() end
        assert(not paint(), 'silent setter failure')
        row._fill.set_visible=nil
        assert(paint() and row._fill:visible() and _E:_throttle_hacker_activity())
        ''')

    def test_layout_tuple_rejects_bad_reads_without_changing_tolerance(self):
        lua = perks.LocalActivities.runtime('tag_team')
        lua.execute(r'''
        actions.tag_team={arg={{},player_unit}}
        publish(6,6); covered('tag_team',6,6)
        local p=_E._root
        local x,y,w,h=p:x(),p:y(),p:w(),p:h()
        local n=0
        p.shape=function() n=n+1;return x+.04,y,w,h end
        assert(_E:verify() and n==1, 'one shape read with certification tolerance')
        p.shape=function() return x+.06,y,w,h end; assert(not _E:verify())
        p.shape=function() return x,y,w end; assert(not _E:verify())
        p.shape=function() error('shape') end; assert(not _E:verify())
        p.shape=nil; covered('tag_team',6,6); assert(_E:verify())
        ''')

    def test_flash_protection_reuses_reader_not_result(self):
        lua = perks.LocalActivities.runtime('copr_ability')
        lua.execute(r'''
        pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
        publish(6,6); covered('copr_ability',6,6)
        local row=_E._rows[4]
        assert(row:render_grenade_flash(.8,.9,true) and row:verify())
        local flash=row._grenade_flash
        local alpha=flash.alpha
        local n,distinct,readers=0,0,{}
        local original=pcall
        pcall=function(fn,...)
            if not readers[fn] then readers[fn]=true; distinct=distinct+1 end
            return original(fn,...)
        end
        flash.alpha=function(p) n=n+1;return alpha(p) end
        assert(row:_verify_grenade_flash()); local first=distinct
        for i=1,5 do assert(row:_verify_grenade_flash()) end
        pcall=original
        assert(n==6 and distinct==first, 'flash reads/functions: '..n..'/'..distinct)
        flash.alpha=function() error('unreadable') end; assert(not row:verify())
        flash.alpha=alpha; assert(row:verify())
        row:_hide_grenade_flash(); assert(row:verify())
        flash:set_visible(true); assert(not row:verify())
        ''')

    def test_probe_counts_actual_timer_work_not_just_throttle_entry(self):
        import test_hud_residual_probe as probe
        for projectile in ('tag_team', 'copr_ability'):
            with self.subTest(projectile=projectile):
                lua = perks.LocalActivities.runtime(projectile)
                lua.execute(probe.INSTALL_CLOCK_AND_LOG_COUNTERS)
                probe._rearm_with_sentinel(lua)
                lua.execute(r'''
                actions.tag_team={arg={{},player_unit}}
                pm._temporary_upgrades.temporary.copr_ability={expire_time=81}
                _R:update(_m,10,.05); _R:update(_m,15,.05)
                local probe=_R._residual_probe
                local phase=probe.phases.perk_timer
                assert(probe.active and phase, 'missing timer phase')
                _R:update(_m,15.005,.005); assert(phase.count==0)
                publish(6,6); covered(...,6,6)
                _R:update(_m,15.01,.005); assert(phase.count==1); covered(...,6,6)
                _R:update(_m,15.1,.09); assert(phase.count==1)
                _R:update(_m,35.1,.05)
                assert(probe.done and table.concat(log_texts):find('perk_timer 1 ',1,true))
                local reads=clock_reads
                _R:update(_m,35.11,.01); assert(clock_reads==reads and phase.count==1)
                ''', projectile)
