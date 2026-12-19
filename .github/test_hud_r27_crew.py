"""R2.7: actual ally damage strokes stay on the armor track."""
import unittest
from test_hud_crew_perkdeck import _runtime
from test_hud_crew_progress import progress_runtime, ARRIVAL


class CrewR27Tests(unittest.TestCase):
    def test_damage_frames_only_the_current_armor_track(self):
        vm = _runtime()
        vm.execute(r'''
            local leaf=deck_radial:bitmap({name='damage_indicator'})
            leaf:set_shape(0,0,40,40);leaf:set_alpha(.7);leaf:set_visible(true)
            C:update(managers.hud,1.2,.05);R:update(managers.hud,1.3,.05)
            local card=C._cards[2]
            assert(card:verify() and card:verify_deck() and card._deck_damage_top:visible(),'positive fixture')
            local g=card._exp.ar_bg_geo
            local top,bottom,left,right=card._deck_damage_top,card._deck_damage_bottom,card._deck_damage_left,card._deck_damage_right
            assert(math.abs(top:x()-g.x)<.01 and math.abs(top:y()-g.y)<.01 and math.abs(top:w()-g.w)<.01,
                'damage must follow armor, not the whole card')
            assert(math.abs(bottom:y()+bottom:h()-g.y-g.h)<.01)
            assert(math.abs(left:x()-g.x)<.01 and math.abs(left:h()-g.h)<.01)
            assert(math.abs(right:x()+right:w()-g.x-g.w)<.01 and math.abs(right:h()-g.h)<.01)
            assert(top:h()<=card._exp.hp_bg_geo.y-g.y+.01,'stroke may not cover health')
            for i=1,3 do if i~=2 then assert(not C._cards[i]._deck_damage_top:visible(),'another ally flashed') end end
            assert(not card._down_top:visible(),'downed border is independent')
        ''')

    def test_idle_crew_does_not_rewalk_incoming_armor_for_inactive_damage(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / 'lua/hud/runtime.lua').read_text('utf-8-sig')
        line = next(i for i, s in enumerate(source.splitlines(), 1) if 'if incoming[i].position == pos' in s)
        vm = progress_runtime(ARRIVAL)
        vm.globals().guard_line = line
        vm.execute(r'''
            arrive();frame(1.2)
            local target=R._sync_crew_perkdeck
            local enabled=jit.status();jit.off();jit.flush()
            visits,calls=0,0
            debug.sethook(function(_,line)
                local f=debug.getinfo(2,'f').func
                if f==target then
                    calls=calls+1
                    if line==guard_line then visits=visits+1 end
                end
            end,'l')
            frame(1.3)
            debug.sethook();if enabled then jit.on() end
            assert(calls>0 and C:_verify_render(),'the real collector must execute')
        ''')
        self.assertEqual(vm.eval('visits'), 0, 'idle cards must not scan incoming armor reserved for an active damage proof')

    def test_unknown_armor_restores_native_damage_and_recovers_on_a_real_event(self):
        vm = _runtime()
        vm.execute(r'''
            local leaf=deck_radial:bitmap({name='damage_indicator'})
            leaf:set_shape(0,0,40,40);leaf:set_alpha(.7);leaf:set_visible(true)
            C:update(managers.hud,1.2,.05);R:update(managers.hud,1.3,.05)
            local card=C._cards[2]
            assert(card._deck_damage_top:visible() and leaf:alpha()==0)
            local replacement={}
            managers.network:session():peer(2)._unit=replacement
            managers.criminals:characters()[2].unit=replacement
            A:refresh_crew(managers.hud,1.35)
            C:update(managers.hud,1.4,.05);R:update(managers.hud,1.5,.05)
            assert(not card._exp.armor_known and not card._deck_damage_top:visible())
            assert(leaf:alpha()==.7,'unknown armor must not authorize masking native damage')
            managers.hud:set_teammate_armor(2,{current=0,total=50})
            C:update(managers.hud,1.6,.05);R:update(managers.hud,1.7,.05)
            assert(card._exp.armor_known and card._deck_damage_top:visible() and leaf:alpha()==0)
            assert(card:verify_deck() and C:_verify_render())
        ''')

    def test_two_states_yield_independently_and_cuffed_is_not_downed(self):
        from test_hud_crew_transient import mounted
        vm = mounted()
        vm.execute(r'''
            local m=managers.hud
            local net=managers.network:session()
            local u={}
            local p=getmetatable(net:peer(2)):new(4,'Other',10,1,u)
            net:_register_peer(p)
            local other=m._teammate_panels[3]
            other._peer_id,other._id,other._ai,other._main_player=4,3,false,false
            local rec=managers.criminals:characters()[4]
            rec.peer_id,rec.unit,rec.data.ai=4,u,false
            local oi=other._panel:bitmap({name='condition_icon'});other._condition_icon=oi
            oi:set_alpha(.63)
            local ot=other._panel:text({name='condition_timer'});ot:set_visible(false)
            A:refresh_crew(m,2)
            m:set_teammate_health(3,{current=.7,total=1});m:set_teammate_armor(3,{current=.8,total=1})
            oi:set_image(atlas,192,464,48,48);oi:set_visible(true)
            m:set_teammate_condition(3,'mugshot_in_custody','Jail')
            condition('mugshot_downed','Down','24');update(2.2)
            local second=C._cards[3]
            assert(card._condition_icon:visible() and second._condition_icon:visible())
            assert(icon:alpha()==0 and oi:alpha()==0 and second._condition_ic.rx==192)
            icon:set_image('foreign/condition',0,0,32,32);update(2.21)
            assert(not card._condition_icon:visible() and icon:alpha()==.83)
            assert(second._condition_icon:visible() and oi:alpha()==0,'another peer lost its icon lease')
            condition('mugshot_cuffed','Cuffed');update(2.3)
            assert(icon:alpha()==0 and card._status_text:visible() and card._exp.condition=='mugshot_cuffed','cuffed must replace only the matched icon, not show downed')
            condition('mugshot_normal','');update(2.4)
            assert(not card._condition_icon:visible() and second._condition_icon:visible())
            m:set_teammate_condition(3,'mugshot_normal','');oi:set_visible(false);update(2.5)
            assert(not second._condition_icon:visible() and oi:alpha()==.63)
        ''')

    def test_refused_icon_mask_yields_our_icon_and_seconds_then_recovers(self):
        from test_hud_crew_transient import mounted
        vm = mounted()
        vm.execute(r'''
            local set=icon.set_alpha
            icon.set_alpha=function(self,a) if a~=0 then return set(self,a) end end
            condition('mugshot_downed','Down','24');update(2.2)
            assert(icon:alpha()==.83 and clock:alpha()==.76 and clock:visible())
            assert(not card._condition_icon:visible() and not card._status_text:text():find('24'))
            assert(card.root:visible() and not (R._h5_groups and R._h5_groups.crew_clock_2))
            icon.set_alpha=set;update(2.3)
            assert(card._condition_icon:visible() and icon:alpha()==0 and clock:alpha()==0)
            assert(C:_verify_render())
        ''')

    def test_native_icon_mismatch_yields_only_our_icon_and_seconds(self):
        from test_hud_crew_transient import mounted
        vm = mounted()
        vm.execute(r'''
            condition('mugshot_downed','Down','24');update(2.2)
            assert(card._condition_icon:visible() and icon:alpha()==0 and clock:alpha()==0)
            icon:set_image('foreign/condition',288,464,48,48)
            update(2.21);assert(not C._update_ran_now)
            assert(icon:alpha()==.83 and clock:alpha()==.76,'uncertain native state must be restored')
            assert(not card._condition_icon:visible(),'uncertain coverage must never draw both icons')
            assert(not card._status_text:text():find('24') and card.root:visible())
            update(2.3);assert(not card._condition_icon:visible())
            icon:set_image(atlas,240,464,48,48);update(2.4)
            assert(card._condition_icon:visible() and icon:alpha()==0 and clock:alpha()==0)
            assert(card:verify() and C:_verify_render())
        ''')

    def test_present_and_verify_reuse_readers_but_not_live_results(self):
        vm = progress_runtime(ARRIVAL)
        vm.execute(r'''
            arrive();frame(1.2);progress(true);incoming(true);frame(1.21)
            local raw,active=pcall,nil
            local present,verify=C._present_cards,C._verify_render
            local readers={};reads,functions,full=0,0,0
            local function restore(prev,...) active=prev;return ... end
            pcall=function(fn,...)
                local prev=active
                local caller=debug.getinfo(2,'f').func
                active=(caller==present or caller==verify) and fn
                return restore(prev,raw(fn,...))
            end
            local function observe(p,k)
                local f=p[k]
                p[k]=function(self,...)
                    if active then reads=reads+1;readers[active]=true end
                    return f(self,...)
                end
            end
            for i=1,3 do observe(C._cards[i]._backdrop,'h') end
            observe(C._root,'x')
            for i=1,36 do frame(1.21+i/120);if C._update_ran_now then full=full+1 end end
            pcall=raw
            for _ in pairs(readers) do functions=functions+1 end
            assert(full>1 and full<36 and card._interaction_text:visible() and C:_verify_render())
            incoming(false);frame(1.55)
            assert(not C._cards[3]._interaction_text:visible() and other_starts==0)
            local p=card._backdrop;local read=p.h
            p.h=function() error('lost height') end;frame(1.61)
            assert(not card.root:visible() and starts==1 and other_starts==0)
            p.h=read;frame(1.71);assert(C:_verify_render() and card.root:visible())
            local x=C._root.x;C._root.x=function() error('lost x') end
            assert(not C:_verify_render());C._root.x=x;assert(C:_verify_render())
        ''')
        self.assertEqual(vm.eval('reads'), 4 * vm.eval('full'))
        self.assertEqual(vm.eval('functions'), 2)

    def test_live_child_reads_share_a_protected_function_not_a_result(self):
        from test_hud_crew_transient import mounted
        vm = mounted()
        vm.execute(r'''
            condition('mugshot_downed','Down','24');update(2.2)
            local raw,active,readers=pcall,nil,{}
            local function restore(previous,...) active=previous;return ... end
            pcall=function(fn,...) local prev=active;active=fn;return restore(prev,raw(fn,...)) end
            local parent=entry._panel
            local lookup=parent.child
            reads,functions,full,light=0,0,0,0
            function parent:child(name)
                if name=='name_bg' then
                    reads=reads+1;readers[active]=true
                end
                return lookup(self,name)
            end
            for i=1,12 do
                update(2.2+i/120)
                if C._update_ran_now then full=full+1 else light=light+1 end
            end
            pcall=raw
            for _ in pairs(readers) do functions=functions+1 end
            assert(full>0 and light>0 and card._condition_icon:visible() and icon:alpha()==0)
            function parent:child(name)
                if name=='name_bg' then error('unavailable child') end
                return lookup(self,name)
            end
            update(2.31);parent.child=lookup;update(2.4)
            assert(C:_verify_render() and icon:alpha()==0)
        ''')
        self.assertEqual(vm.execute('return reads,functions'), (12, 1))

    def test_yield_rechecks_hidden_icon_once_even_between_presentations(self):
        from test_hud_crew_transient import mounted
        vm = mounted()
        vm.execute(r'''
            condition('mugshot_downed','Down','24');update(2.2)
            icon:set_image('foreign/condition',0,0,32,32);update(2.21)
            local p=card._condition_icon
            assert(not p:visible() and icon:alpha()==.83)
            local read=p.visible;reads=0
            function p:visible() reads=reads+1;return read(self) end
            update(2.22);p.visible=read
            assert(not C._update_ran_now and not p:visible())
            p:set_visible(true);update(2.23);assert(not p:visible() and icon:alpha()==.83)
        ''')
        self.assertEqual(vm.eval('reads'), 1)

    def test_lost_native_identity_cannot_repaint_a_second_icon(self):
        from test_hud_crew_transient import mounted
        for field in ('_condition_icon', '_panel', '_peer_id', '_id'):
            with self.subTest(field=field):
                vm = mounted()
                vm.globals().field = field
                vm.execute(r'''
                    condition('mugshot_downed','Down','24');update(2.2)
                    assert(icon:alpha()==0 and clock:alpha()==0 and card._condition_icon:visible())
                    local original=entry[field];entry[field]=nil
                    for _,time in ipairs({2.21,2.3}) do
                        update(time);assert(C._update_ran_now==(time==2.3))
                        assert(icon:alpha()==.83 and clock:alpha()==.76 and card.root:visible())
                        assert(not card._condition_icon:visible() and not card._status_text:text():find('24'),
                            'duplicate after losing '..field..' at '..time)
                    end
                    entry[field]=original;condition('mugshot_downed','Down','20');update(2.4)
                    assert(icon:alpha()==0 and clock:alpha()==0 and card._condition_icon:visible())
                    assert(card._status_text:text():find('20') and C:_verify_render())
                ''')

    def test_existing_progress_survives_another_join_without_native_republication(self):
        vm = progress_runtime(ARRIVAL)
        vm.execute(r'''
            progress(true);frame(1.2)
            local token=card._actor_token
            arrive()
            -- Native callsign publication during the add does not restart this
            -- existing action. No synthetic second progress message is sent.
            frame(1.21);assert(not C._update_ran_now)
            frame(1.26)
            assert(card._interaction_text:visible() and starts==0 and world.calls==1)
            incoming(true);frame(1.27)
            assert(card._interaction_text:visible() and C._cards[3]._interaction_text:visible())
            assert(starts==0 and other_starts==0 and world.calls==2)
            progress(false,true);frame(1.28)
            assert(not card._interaction_text:visible() and C._cards[3]._interaction_text:visible())
            incoming(false);frame(1.29)
            assert(not C._progress_routes and not native:visible() and not other:visible())
        ''')


if __name__ == '__main__':
    unittest.main()
