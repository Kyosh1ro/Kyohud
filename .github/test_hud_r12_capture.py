"""Exercise KyoDebug windows through HUD publications, not recorder internals."""
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from test_hud_assault_r28 import scene
from test_hud_objectives_animation import _lua_native_ready_animation
import test_hud_perk_transitions as transitions
from test_hud_r12_announcement_readback import objective_vm
from test_hud_r12_bot_clock import bot_clock
from test_hud_r12_peer_vitals import deck, remote_ability
from test_hud_r12_pickups import boot as pickups
from test_hud_r12_player import boot as player
from test_hud_r12_pnr import boot as pnr
from test_hud_r12_side_effects import dispatcher, methods
from test_hud_r12_winters import OBSERVE
from test_kyodebug_focus import boot, load, perf


ROOT = Path(__file__).resolve().parents[1]
EVENTS = {
    'arrival': "event('add_teammate_panel','x','private',false,3)",
    'vitals': "event('set_player_health',{current=9,total=10});event('set_player_health',{current=6,total=10})",
    'ability': "event('activate_teammate_ability_radial',4,3)",
    'peer': "event('activate_teammate_ability_radial',2,3,6)",
    'bag': "event('set_teammate_carry_info',2,'gold',2)",
    'vip': "event('set_buff_enabled','vip',true)",
    'pnr': "event('show_point_of_no_return_timer','noreturn')",
    'reminder': "event('remind_objective','live')",
    'announcement': "event('present_mid_text',{title='private',text='private',time=4})",
}


class CaptureLifetime(unittest.TestCase):
    def test_vitals_summary_keeps_tuples_and_unavailable_samples_distinct(self):
        vm = boot('vitals')
        vm.execute('''
            function h.runtime:_delayed_source_state(dt) cpu=cpu+dt;return nil,'unknown',nil end
            function h.runtime:_delayed_replacement_post_priority() cpu=cpu+.004 end
        ''', name='@mods/kyodev/lua/hud/runtime.lua')
        vm.execute('''
            methods={};function methods:render() cpu=cpu+.001;return false,nil end
            g=setmetatable({}, {__index=methods}); h.player._gauge=g
        ''', name='@mods/kyodev/lua/hud/components/gauge.lua')
        vm.execute('''
            local rt=h.runtime
            local source,post,render=rt._delayed_source_state,rt._delayed_replacement_post_priority,g.render
            frame(1);event('set_player_health',{current=9,total=10})
            assert(rt._delayed_source_state==source and rt._delayed_replacement_post_priority==post and clocks==0)
            event('set_player_health',{current=6,total=10})
            local function check(...) assert(select('#',...)==3 and (...)==nil and select(2,...)=='unknown') end
            check(rt:_delayed_source_state(.002));check(rt:_delayed_source_state(.006))
            check(rt:_delayed_source_state(-.001))
            assert(select('#',rt:_delayed_replacement_post_priority())==0)
            assert(methods.render==render and select('#',g:render())==2)
            local other=function() return 'other' end
            rt._delayed_replacement_post_priority=other
            frame(22)
            assert(rt._delayed_source_state==source and rt._delayed_replacement_post_priority==other)
            assert(g.render==render and not rawget(g,'render'))
            local n=clocks;g:render();check(rt:_delayed_source_state(.1));assert(clocks==n)
        ''')
        output = perf(vm)
        summary, = [line for line in output.splitlines() if ' PERF SUMMARY ' in line]
        self.assertIn('stats=partial', summary)
        self.assertIn('debt_source_n=3 debt_source_valid=2 debt_source_avg_ms=4.000 debt_source_max_ms=6.000', summary)
        self.assertIn('debt_post_n=1 debt_post_valid=1 debt_post_avg_ms=4.000 debt_post_max_ms=4.000', summary)
        self.assertIn('gauge_render_n=1 gauge_render_valid=1 gauge_render_avg_ms=1.000 gauge_render_max_ms=1.000', summary)
        self.assertNotRegex(output, r'phase=(debt_source|debt_post|gauge_render) ')

    def test_off_interrupted_frozen_and_expired_for_each_selection(self):
        for mode, trigger in EVENTS.items():
            for stop, action in (
                ('off', 'frame(510)'), ('destroy', "dispatch('destroy')"),
                ('disabled', 'kyohud.settings.enable_hud_foundation=false;frame(501)'),
                ('time_reset', 'frame(499)'), ('player_lost', 'player.dead=true;frame(501)'),
                ('frame_limit', 'for i=1,1202 do frame(500) end'), ('elapsed', 'frame(520)'),
            ):
                with self.subTest(mode=mode, stop=stop):
                    # No selection file arms the regular profiler, not OFF.
                    vm = boot('off' if stop == 'off' else mode)
                    vm.execute(f'''
                        frame(1);frame(500);assert(reads==0 and clocks==0)
                        {trigger}
                        assert((original_update==h.runtime.update)=={str(stop == 'off').lower()})
                        {action}
                        assert(original_update==h.runtime.update and opens==1 and closes==1)
                        local n,r=clocks,reads
                        player.dead=false;kyohud.settings.enable_hud_foundation=true
                        frame(600);{trigger};frame(621)
                        assert(clocks==n and reads==r and opens==1 and original_update==h.runtime.update)
                    ''')
                    output = perf(vm)
                    if stop == 'off':
                        self.assertEqual(output, '')
                        self.assertTrue(vm.eval('clocks==0 and reads==0'))
                    else:
                        self.assertEqual(output.count('PERF BEGIN'), 1)
                        self.assertEqual(output.count('PERF SUMMARY'), 1)
                        frames = 1200 if stop == 'frame_limit' else 0
                        self.assertIn(f'triggers={mode} stop={stop} frames={frames} ', output)
                        self.assertLessEqual(len(output.splitlines()), 50)
                        self.assertNotIn('private', output)



def crew_absorption():
    vm = deck()
    vm.execute(methods('managers/hudmanagerpd2.lua', 'HUDManager:set_player_health'))
    vm.execute("""
        kyohud.settings.enable_player=true
        assert(h.set_player_health==HUDManager.set_player_health)
        -- Local stock sink; only remote card ink is under test here.
        local slot=h._teammate_panels[HUDManager.PLAYER_PANEL]
        function slot:set_health(data) self._health_data=data end
        sync_deck=R._sync_crew_perkdeck
        function next_frame(i)
            _KY_step_animations(.01);assert(not _KY_ANIM_ERROR,tostring(_KY_ANIM_ERROR))
            pulse(1.20+i/100,.01)
        end
    """)
    return vm


# Independent, already-mounted production slices. Each pair is the trigger and
# the observations across a short tick, an ordinary paint and a handoff.
SCENES = {
    'peer': (remote_ability, 'peer_start crew_deck crew_short crew_check', """
        sec=1.20;net:sync_ability_hud(110.05,10,peer)
    """, """
        progress(1,'100%');local top=c._deck_hacker_text:text()
        for i=1,21 do
            sec=1.20+i*.01;_KY_step_animations(.01);assert(not _KY_ANIM_ERROR);pulse(sec)
            if i<5 then progress(1,'100%') end
        end
        progress(.984,'98%');local label=c._deck_hacker_text:text()
        sec=11.26;_KY_step_animations(9.85);assert(not _KY_ANIM_ERROR);pulse(sec,9.85)
        assert(not panel:visible() and panel:alpha()==.7 and not c._deck_hacker_text:visible())
        return top,label,panel:alpha(),C._root:visible()
    """),
    'absorption': (crew_absorption, 'crew_deck crew_short crew_check', '''
        h:set_player_health({current=9,total=10});h:set_player_health({current=7,total=10})
        assert(h._teammate_panels[4]._health_data.current==7)
        _start_absorb(1)
    ''', '''
        for i=1,80 do next_frame(i) end
        local top=c._deck_absorb_top;ink(top);ink(c._deck_absorb_hp)
        local hp=c._deck_absorb_hp:w()/c._hp_bg:w()
        assert(math.abs(hp-.2)<.0001 and _crew_abs_shield:alpha()==0)
        net:sync_damage_absorption_hud(0,peer)
        local zero=top:visible();next_frame(81);local short=top:visible()
        for i=82,175 do next_frame(i) end
        local residual=top:visible();assert(_crew_abs_shield:color().r>0 and _crew_abs_shield:alpha()==0)
        net:sync_damage_absorption_hud(1,peer);for i=176,255 do next_frame(i) end
        ink(top);assert(top==c._deck_absorb_top and _crew_abs_shield:alpha()==0)
        return hp,zero,short,residual,top:visible()
    '''),
    'arrival': (pickups, 'crew_source crew_present crew_short crew_check', '''
        guest=getmetatable(me):new(4,'Guest',9,0,nil);session:_register_peer(guest)
        ch=managers.criminals:characters()[4]
        ch.taken,ch.peer_id,ch.data.ai,ch.data.panel_id=true,4,false,nil
        ch.data.panel_id=mgr:add_teammate_panel(ch.name,guest:name(),false,4)
    ''', '''
        pulse(1.21);pulse(1.27,.06);local c=C._cards[3]
        local n=c._name_text:text();assert(c.root:visible() and n=='Guest' and ch.data.panel_id==1)
        session:_register_peer(getmetatable(me):new(4,'Next',10,0,nil));pulse(1.34,.07)
        assert(not c.root:visible());pulse(1.85,.51)
        assert(c.root:visible() and c._name_text:text()=='Next')
        return ch.data.panel_id,n,c._name_text:text(),c.root:x(),c.root:y()
    '''),
    'vitals': (player, 'player_capture player_render player_short local_source', '''
        m:set_player_health({current=75,total=100});assert(saved_update==debug_rt.update)
        damage._health=30;m:set_player_health({current=30,total=100})
    ''', '''
        pulse(1.21);local g=P._gauge;local early=g.health_text:text()
        pulse(1.27,.06);local v=g.health_text:text();local w=g.health_segments[1].fill:w()
        assert(P:verify() and v=='30%' and P._root:visible() and g.health_fill:visible())
        assert(w>0 and g.health_segments[2].fill:w()==0)
        damage._health=75;m:set_player_health({current=75,total=100});pulse(1.34,.07)
        local third=g.health_segments[3].fill
        assert(g.health_text:text()=='75%' and third:w()>0 and third:x()+third:w()>w and P:verify())
        return early,v,w,g.health_text:text(),third:x()+third:w()
    '''),
    'ability': (lambda: transitions.LocalActivities.runtime('tag_team'),
                'ability_source equipment_present equipment_short radial native_write native_release layout_loadout', '''
        actions.tag_team={arg={{},player_unit}};publish(12,12)
    ''', '''
        covered('tag_team',12,12);_game_clock:set_time(1004);publish(9,12);covered('tag_team',9,12)
        _game_clock:set_time(1005);pulse(1.21);covered('tag_team',8,12)
        local n=_E._rows[6]._value:text();actions.tag_team={arg={{},player_unit}}
        pulse(1.22);fallback();pulse(1.29,.07);fallback()
        return n,_ability_meter:visible(),_ability_icon:visible(),_ability_parent:alpha()
    '''),
    'bag': (pickups, 'items_crew items_layout bag_crew bag_check crew_short', '''
        give('peer','key',2);pulse(1.26,.06);assert(saved_update==debug_rt.update)
        pm:set_synced_carry(remote,'gold',2)
    ''', '''
        pulse(1.27);pulse(1.34,.07);local item=displayed('peer','key',2);local c=C._cards[2]
        local b=c._carry_badge.root;ink(b);assert(kyohud.hud.carry:peer_badge_certified(c))
        local pos=xpos(b);pm:remove_synced_carry(remote);pulse(1.41,.07)
        assert(not b:visible() and item==displayed('peer','key',2))
        return item:w(),xpos(item),pos,b:visible()
    '''),
    'vip': (lambda: scene('besiege', True, None), 'vip_event vip_caption assault_light assault_full native_release', '''
        team().damage_reduction=.2;vip(true,true)
    ''', '''
        local a=see(20);pulse(1.21);see(20);team().damage_reduction=.35
        H:set_buff_enabled('vip',true);assert(a==see(35));local title=a:text()
        local fn=a.set_text;a:set_text('bad');a.set_text=function() end
        pulse(1.22);assert(not visible() and shield:visible() and #NV._entries==0)
        a.set_text=fn;pulse(1.82,.6);assert(see(35)==a);H:set_buff_enabled('vip',false);see()
        return title,#NV._entries,A._root_panel:y(),A._title_a:text()
    '''),
    'pnr': (pnr, 'pnr_targets pnr_time pnr_check pnr_cover native_release', '''
        start(65.9,false)
    ''', '''
        pulse(1.21);local a=read('01:05','ESCAPE NOW!');feed(65.9,true)
        pulse(1.22);read('01:05','STAY IN THE ZONE');feed(9,false)
        pulse(1.28,.06);local b=read('00:09','ESCAPE NOW!')
        H:hide_point_of_no_return_timer();stock();pulse(1.29);stock();return a,b,held()
    '''),
    'reminder': (lambda: _lua_native_ready_animation()[0], 'reminder_motion objective_check objective_present objective_snapshot', '''
        notices=0
        function HUDManager:present_mid_text(d)
            assert(d.text=='Collect bags' and saved_update==debug_rt.update);notices=notices+1
        end
        function managers.user:get_setting(k) return k=='objective_reminder' end
        managers.objectives:_remind_objetive('collect')
    ''', '''
        local o=kyohud.hud.objectives;local row=o._slot_prims[1];local obj=debug_hud._hud_objectives
        local icon=obj._hud_panel:child('objectives_panel'):child('icon_objectivebox')
        icon:set_y(12);pulse(1.21);local a=row.marker:y();icon:set_y(1);pulse(1.22);local b=row.marker:y()
        obj:_animate_icon_objectivebox(icon);pulse(1.8,.58)
        assert(a>b and row.text:text()=='Collect bags' and o._root_panel:visible())
        assert(obj.reminder_fired=='collect' and notices==1 and not o._reminder)
        return row.text:text(),notices,a,b,row.marker:y()
    '''),
    'announcement': (objective_vm, 'announcement_open announcement_frame announcement_margins', '''
        s.time=1.20  -- Continue mounted()'s HUD clock in the native animation loop.
        om:activate_objective('loot')
    ''', '''
        a.step(.13,.13);local msg=shown('NOUVEL OBJECTIF :')
        local title=msg:child('title'):text()
        om:_remind_objetive('loot');assert(#n.msg_owner._present_queue==1)
        a.steps(37);local reminder=shown('RAPPEL :')
        local body=reminder:child('body'):text();a.steps(40)
        assert(#n.sound==1 and not n.msg_owner._presenting and not root:child('kyohud_announce'))
        return title,body,#n.sound,n.sound[1]
    '''),
    'bot': (lambda: bot_clock(True, False), 'bot_projection bot_signal bot_clock crew_short crew_present', '''
        assert(debug_hud:add_teammate_panel('spanish','guest',false,2)==2);begin()
    ''', '''
        running(.01);pulse(1.21);local a=card._rank_text:text();pulse(1.22);pulse(1.29,.07)
        timer:set_alpha(0);pulse(1.30);local b=card._rank_text:text()
        timer:set_alpha(.76);pulse(1.31);local c=card._rank_text:text()
        return timer:text(),a,b,c
    '''),
}


def mounted(which, active, overlay=None):
    """Use actual file provenance, even in fixtures that execute unnamed chunks."""
    read = Path.read_text
    overlay = overlay or {}

    def named(path, *args, **kwargs):
        text = read(path, *args, **kwargs)
        if path.suffix == '.lua' and path.absolute().is_relative_to(ROOT / 'lua'):
            rel = path.absolute().relative_to(ROOT).as_posix()
            return f"assert(loadstring([=====[{overlay.get(rel, text)}]=====], '@mods/kyodev/{rel}'))()"
        return text

    with patch.object(Path, 'read_text', named):
        vm = SCENES[which][0]()
    if which == 'vip':
        vm.execute(OBSERVE + '\nfunction G:_get_law1_team() return team() end; RT:mount(H);start(2);tick(.51)')
    if which == 'reminder':
        vm.execute(methods('managers/hudmanagerpd2.lua', 'HUDManager:remind_objective'))
        vm.execute(methods('managers/objectivesmanager.lua', 'ObjectivesManager:_remind_objetive'))
    g = vm.globals()
    g.focus_id = {'bot': 'arrival', 'absorption': 'vitals'}.get(which, which)
    g.reference_hooks = dispatcher()

    def source(name):
        rel = name.removeprefix('mods/kyodev/')
        assert rel.startswith('lua/') and '..' not in rel, rel
        return overlay.get(rel, read(ROOT / rel, encoding='utf-8-sig'))

    # Obtain draw from core itself without installing a second HUD or running
    # combat. The focused profiler only checks its source, never times draw.
    g.source = source
    vm.execute('''
        local env=setmetatable({kyohud={},RequiredScript='lib/managers/hudmanagerpd2',HUDManager={},
            ModPath='mods/kyodev/',Hooks={PostHook=function()end}}, {__index=_G})
        function env.dofile(path) setfenv(assert(loadstring(source(path),'@'..path)),env)() end
        env.dofile('mods/kyodev/lua/core.lua');kyohud.draw=assert(env.kyohud.draw)
        debug_hud=managers.hud;debug_rt=kyohud.hud.runtime;saved_update=debug_rt.update
        managers.player=managers.player or {}
        if not managers.player.player_unit then function managers.player:player_unit() return debug_hud end end
        -- The AI scene observes the clock *within* an arrival window. The
        -- separate arrival scene above exercises actual roster publication.
        if not HUDManager.add_teammate_panel and focus_id=='arrival' then
            function HUDManager:add_teammate_panel(name,nick,ai,id) return 2 end
        end
        if focus_id~='vip' then
            function HUDManager:update(t,dt) return debug_rt:update(self,t,dt) end
        end
        assert(debug_hud.update==HUDManager.update)
        function pulse(t,dt) return debug_hud:update(t,dt or .01) end
        lines={};function log(s) lines[#lines+1]=s end
        old_hooks=Hooks;assert(loadstring(reference_hooks))()
    ''')
    if active:
        load(vm, g.focus_id)
    vm.execute('Hooks=old_hooks;pulse(1.20,.06);assert(saved_update==debug_rt.update and #lines==0)')
    return vm


def capture(which, active, overlay=None):
    vm = mounted(which, active, overlay)
    _, phases, trigger, observe = SCENES[which]
    vm.execute(trigger)
    assert vm.eval('saved_update~=debug_rt.update') == active, which
    state = vm.execute(observe)
    vm.execute('pulse(22,.01);assert(saved_update==debug_rt.update);pulse(23,.01)')
    output = perf(vm)
    if active:
        assert output.count('PERF BEGIN') == output.count('PERF SUMMARY') == 1, output
        assert 'stop=elapsed' in output and 'stats=focused' in output and len(output.splitlines()) <= 50, output
        assert not any(n in output for n in ('Guest', 'Next', 'guest', 'BIJOUX', 'NOUVEL OBJECTIF'))
        if which == 'announcement':
            assert 'notice=none ' in output and 'phase=announcement_open n=2 ' in output, output
        for phase in ['runtime', 'priority', *phases.split()]:
            assert re.search(r'phase=' + phase + r' n=[1-9]', output), (which, phase, output)
    else:
        assert not output
    return state, output


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class RealWindow(unittest.TestCase):
    def test_flicker_waits_for_a_real_loss_and_counts_presentable_recovery_once(self):
        from test_hud_e_native_replacement import _radial_runtime

        for capture in (False, True):
            with patch.dict(SCENES, flicker=(_radial_runtime, '', '', '')):
                vm = mounted('flicker', capture)
            vm.execute("""
                local h=kyohud.hud
                local p,w,c=h.player._root,h.weapons._root,h.crew._root
                local leaf=rad:bitmap({name='radial_rip'})
                leaf:set_shape(5,5,5,5);leaf:set_visible(true)
                local function sample(t,dt,visible)
                    pulse(t,dt)
                    assert(p:visible()==visible and w:visible()==visible and c:visible())
                    assert((debug_rt._h5_groups~=nil and debug_rt._h5_groups.local_p_p~=nil)==visible)
                end
                sample(45,.1,true);sample(45.01,.01,true)
                assert(saved_update==debug_rt.update and #lines==0)
                leaf:set_shape(w:x()+1,w:y()+1,5,5)
                sample(45.02,.01,false);sample(45.03,.01,false);sample(45.13,.1,false)
                leaf:set_shape(5,5,5,5);sample(45.14,.01,false);sample(45.24,.1,true);sample(45.35,.11,true)
                assert(p==h.player._root and w==h.weapons._root and c==h.crew._root)
                assert(leaf:visible() and leaf:alpha()==1)
                pulse(66,.1);assert(saved_update==debug_rt.update)
                local n=#lines;leaf:set_shape(w:x()+1,w:y()+1,5,5)
                sample(67,.1,false);sample(68,.1,false);assert(n==#lines)
            """)
            report=perf(vm)
            if not capture:
                self.assertEqual(report,'')
                continue
            self.assertEqual(report.count('PERF SUMMARY'),1)
            self.assertIn('triggers=flicker stop=elapsed',report)
            self.assertIn('player_drops=1 player_returns=1 crew_drops=0 crew_returns=0',report)
            self.assertIn('local_held=1->0',report)
            self.assertRegex(report,r'phase=priority n=[1-9]')
            self.assertRegex(report,r'phase=player_short n=[1-9]')

    def test_flicker_wait_expires_without_a_trigger(self):
        from test_hud_e_native_replacement import _radial_runtime
        with patch.dict(SCENES, flicker=(_radial_runtime, '', '', '')):
            vm=mounted('flicker',True)
        vm.execute("""
            pulse(2,.1);pulse(603,.1)
            local w=kyohud.hud.weapons._root
            local leaf=rad:bitmap({name='radial_rip'})
            leaf:set_shape(w:x()+1,w:y()+1,5,5);leaf:set_visible(true)
            pulse(604,.1);pulse(605,.1)
            assert(not w:visible() and saved_update==debug_rt.update and #lines==0)
        """)

    def test_vitals_records_local_status_handoffs_without_waiting_for_a_full_draw(self):
        samples = []
        for active in (False, True):
            vm = mounted('vitals', active)
            vm.execute(SCENES['vitals'][2])
            samples.append(vm.execute('''
                pulse(1.21,.01);pulse(1.28,.07)
                p.state='bleed_out';damage._downed_timer=4;publish('downed','Down')
                tile('downed','4s');local before=P._downs_text:text()
                p.state='fatal';damage._downed_timer=3;publish('downed','Down')
                local entry=P._downs_text:text();pulse(1.29,.01)
                local short=P._downs_text:text()
                p.state='standard';publish('normal','');pulse(1.36,.07);tile('normal','3')
                pulse(22,.01);local n=#lines;publish('normal','');pulse(23,.01)
                assert(saved_update==debug_rt.update and n==#lines)
                return before,entry,short,P._downs_text:text()
            '''))
            output = perf(vm)
            if active:
                self.assertRegex(output, r'phase_event_n=[1-9]\d* phase_event_valid=[1-9]\d* ')
                self.assertIn('phase=player_short n=', output)
                self.assertLessEqual(len(output.splitlines()), 50)
            else:
                self.assertFalse(output)
        self.assertEqual(samples[0], samples[1])
        self.assertEqual(samples[1], ('4s', '3s', '3s', '3'))

    def test_vitals_times_debt_and_gauge_without_changing_the_lease_or_phase_limit(self):
        from test_hud_local_stoic import combat

        def start():
            return combat(armored=True)

        states = []
        for active in (False, True):
            with patch.dict(SCENES, vitals=(start, *SCENES['vitals'][1:])):
                vm = mounted('vitals', active)
            states.append(vm.execute('''
                local gv,pv,render=G.verify,P.verify,G.render
                local post,source=RT._delayed_replacement_post_priority,RT._delayed_source_state
                assert(not rawget(G,'render'))
                health(99); health(97); debt(12); pulse(1.21,.01)
                check_debt(12); check_block('97%'); assert(not P._update_ran_now)
                local gen=RT._delayed_binding.lease_gen
                debt(17); health(94); pulse(1.29,.08)
                check_debt(17); check_block('94%')
                assert(P._update_ran_now and gv==G.verify and pv==P.verify)
                assert(RT._delayed_binding.lease_gen==gen)
                pulse(1.3,.01); check_debt(17); assert(not P._update_ran_now)
                debt(0); pulse(1.39,.09); assert(da:alpha()==1 and dh:alpha()==1)
                pulse(22,.01); assert(saved_update==RT.update and RT._delayed_source_state==source)
                assert(RT._delayed_replacement_post_priority==post and G.render==render and not rawget(G,'render'))
                local n=#lines; pulse(23,.01); assert(#lines==n)
                return table.concat(sent,','),G.health_text:text(),G.armor_text:text(),da:alpha(),dh:alpha()
            '''))
            output = perf(vm)
            if not active:
                self.assertFalse(output)
                continue
            self.assertIn('phase=player_short n=2 ', output)
            self.assertIn('phase=delayed n=5 ', output)
            self.assertLessEqual(len(output.splitlines()), 50)
            summary, = [line for line in output.splitlines() if ' PERF SUMMARY ' in line]
            self.assertLess(len(summary.encode()), 1024)
            self.assertIn('stats=focused', summary)
            for name, calls in [('debt_source', '[1-9][0-9]*'), ('debt_post', '4'), ('gauge_render', '7')]:
                self.assertRegex(summary, rf'{name}_n=({calls}) {name}_valid=\1 '
                                          rf'{name}_avg_ms=[0-9.]+ {name}_max_ms=[0-9.]+')
        self.assertEqual(states[0], states[1])

    def test_arrival_layout_is_measured_only_inside_the_window(self):
        for active in (False, True):
            vm = mounted('arrival', active)
            vm.execute('saved_layout=kyohud.hud.layout.local_player')
            vm.execute(SCENES['arrival'][2])
            self.assertEqual(vm.eval('saved_layout~=kyohud.hud.layout.local_player'), active)
            vm.execute(SCENES['arrival'][3])
            vm.execute('''
                local p = kyohud.hud.player
                local root, g = p._root, p._gauge
                p:refresh_settings(debug_hud)
                assert(p._root==root and p._gauge==g and root:visible() and p:verify())
                pulse(22,.01);assert(saved_layout==kyohud.hud.layout.local_player)
                local n=#lines; p:refresh_settings(debug_hud); pulse(23,.01); assert(#lines==n)
            ''')
            if active:
                self.assertIn('phase=layout_player n=1 ', perf(vm))
            else:
                self.assertFalse(perf(vm))

    def test_vitals_measures_short_refresh_and_repair_without_wrapping_verifiers(self):
        from test_hud_r12_refresh_cost import _lua, SETUP, RESERVE

        def start():
            vm, loaded = _lua(setup=SETUP)
            self.assertTrue(loaded)
            vm.execute(RESERVE + '''
                state={p=P, g=P._gauge, cd=cd, rip=rip, bg=bg, held=reserve_is_exact,
                       pv=P.verify, gv=P._gauge.verify, repair=P._repair_and_certify}
            ''')
            return vm

        for active in (False, True):
            with patch.dict(SCENES, vitals=(start, *SCENES['vitals'][1:])):
                vm = mounted('vitals', active)
            vm.execute('''
                local s=state; local p,g=s.p,s.g
                local fill,rail=g._stored_health_fill,g._stored_health_bg
                assert(fill:w()==rail:w()/2 and s.held(s.rip,s.bg))
                debug_hud:set_player_health({current=100,total=100})
                debug_hud:set_player_health({current=70,total=100})
                assert(s.pv==p.verify and s.gv==g.verify)
                s.cd._stored_health_amount=40; pulse(1.21,.01)
                assert(not p._update_ran_now and fill:w()==rail:w() and s.held(s.rip,s.bg))
                g.armor_text:set_text('stale'); s.cd._stored_health_amount=0; pulse(1.22,.01)
                assert(not p._update_ran_now and g.armor_text:text()=='100%' and fill:w()==0)
                assert(p:verify() and p._root:visible() and s.held(s.rip,s.bg))
                pulse(1.28,.06); assert(p._update_ran_now and p._gauge==g)
                pulse(22,.01); assert(s.repair==p._repair_and_certify and debug_rt.update==saved_update)
                local n=#lines; pulse(23,.01); assert(#lines==n)
            ''')
            output = perf(vm)
            if active:
                self.assertIn('phase=player_repair n=2 ', output)
                self.assertIn('short_checked=1 short_full=1', output)
                self.assertIn('phase=player_short n=2 ', output)
                self.assertLessEqual(len(output.splitlines()), 50)
            else:
                self.assertFalse(output)

    def test_off_and_focused_views_match_including_handoffs(self):
        for which in EVENTS:
            with self.subTest(which=which):
                normal, _ = capture(which, False)
                measured, _ = capture(which, True)
                self.assertEqual(normal, measured)

    def test_vitals_counts_full_and_channel_reads_without_changing_handoffs(self):
        import test_hud_perk_native_writes as perks

        def start():
            # This fixture also reloads actors after installing both HUD relays.
            # Resolve its module-level constants under mounted()'s named loader.
            with patch.object(perks, 'ACTORS', (ROOT / 'lua/hud/actors.lua').read_text('utf-8-sig')), \
                    patch.object(perks, 'SEAM', (ROOT / 'lua/hud/perk_native_writes.lua').read_text('utf-8-sig')):
                return perks.fixture(native_info_source=True)

        states = []
        for active in (False, True):
            with patch.dict(SCENES, vitals=(start, *SCENES['vitals'][1:])):
                vm = mounted('vitals', active)
            states.append(vm.execute('''
                local a, g = kyohud.hud.actors, _P._gauge
                local get, apply, meter_apply = a.get_actor, g.apply_dodge, g.apply_info_meter
                assert(not rawget(g, 'apply_dodge') and not rawget(g, 'apply_info_meter'))
                debug_hud:set_player_health({current=70,total=100})
                debug_hud:set_player_health({current=60,total=100})
                pulse(1.21,.01); assert(not _P._update_ran_now)
                _KY_INFO_CURRENT, _KY_INFO_TOTAL = .4, .7
                _mgr:set_info_meter(_PP,{current=.4,total=.7,max=1})
                _mgr:set_teammate_custom_radial(_PP,{current=.4,total=1})
                assert(_P:verify() and g._dodge_indicator:visible() and g._info_meter_fill:visible())
                assert(_chain.custom:alpha()==0 and _chain.rim:alpha()==0)
                local w = g._dodge_indicator:w(); assert(w>0)
                pulse(1.28,.07); assert(_P._update_ran_now)
                _mgr:set_teammate_custom_radial(_PP,{current=0,total=1})
                pulse(1.283,.003); assert(not _P._update_ran_now and _P:verify())
                assert(not g._dodge_indicator:visible() and not _chain.custom:visible())
                assert(g._info_meter_fill:visible() and _chain.rim:alpha()==0)
                local meter = g._info_meter_fill:w(); assert(meter>0)
                _mgr:set_teammate_custom_radial(_PP,{current=.51,total=1})
                assert(_chain.custom:alpha()==1 and _chain.custom:visible() and not g._dodge_indicator:visible())
                pulse(1.285,.002); assert(not _P._update_ran_now and _P:verify())
                assert(_chain.custom:alpha()==0 and g._dodge_indicator:visible())
                assert(math.abs(g._dodge_indicator:w()-.51*g._armor_bg:w())<.001)
                pulse(22,.01); assert(a.get_actor==get and debug_rt.update==saved_update)
                assert(g == _P._gauge and g.apply_dodge == apply and g.apply_info_meter == meter_apply)
                assert(not rawget(g, 'apply_dodge') and not rawget(g, 'apply_info_meter'))
                local n=#lines; pulse(23,.01); assert(#lines==n)
                return w, meter, g.health_text:text()
            '''))
            output = perf(vm)
            if active:
                # The restart adds one short sync and two radial source reads,
                # but no managed commit until the previous lease is renewed.
                for name, count in [('player_short', 3), ('actor_snapshot', 2), ('actor_dodge', 7), ('actor_meter', 1),
                                    ('meter_commit', 1), ('dodge_commit', 2), ('meter_apply', 1),
                                    ('dodge_apply', 3), ('dodge_start', 1), ('dodge_clear', 1), ('dodge_idle', 1)]:
                    self.assertIn(f'phase={name} n={count} ', output)
                self.assertLessEqual(len(output.splitlines()), 50)
            else:
                self.assertFalse(output)
        self.assertEqual(states[0], states[1])

    def test_peer_absorption_ends_between_frames_with_and_without_vitals_capture(self):
        for active in (False, True):
            with self.subTest(active=active):
                vm = mounted('absorption', active)
                _, _, trigger, observe = SCENES['absorption']
                vm.execute(trigger)
                self.assertEqual(vm.eval('R._sync_crew_perkdeck~=sync_deck'), active)
                hp, zero, short, residual, returned = vm.execute(observe)
                self.assertAlmostEqual(hp, .2)
                self.assertEqual((zero, short, residual, returned), (False, False, False, True))
                vm.execute('pulse(22,.01);assert(sync_deck==R._sync_crew_perkdeck and saved_update==R.update)')
                output = perf(vm)
                if active:
                    self.assertIn('triggers=vitals stop=elapsed frames=255 ', output)
                    self.assertRegex(output, r'phase=crew_short n=[1-9]')
                    self.assertRegex(output, r'phase=crew_occupant n=[1-9]')
                    # At least one synchronous sync outside the 255 update calls.
                    count = re.search(r'phase=crew_deck n=(\d+)', output)
                    self.assertIsNotNone(count)
                    self.assertGreater(int(count[1]), 255)
                    self.assertLessEqual(len(output.splitlines()), 50)
                else:
                    self.assertFalse(output)

    def test_bot_clock_and_signal_are_measured_without_changing_the_choice_of_timer(self):
        for active in (False, True):
            state, _ = capture('bot', active)
            self.assertEqual(state, ('12', 'DOWN', 'DOWN 12', 'DOWN'))
