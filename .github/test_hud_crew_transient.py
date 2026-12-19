"""Remote status, recharge and buff clearance through the real crew/H5 loop."""
import unittest
from pathlib import Path

from test_hud_crew_header_buff_lag import _session
from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel


SETUP = r'''
local m = managers.hud
entry = m._teammate_panels[2]
entry._id, entry._main_player = 2, false
card = C._cards[2]
local p = entry._panel
local player = p:child('player')
entry._player_panel = player
DB = {has=function() return true end}
Idstring = function(x) return x end
atlas = 'guis/textures/hud_icons'
tweak_data.hud_icons = {get_icon_data=function(_, id)
    if id == 'mugshot_downed' then return atlas, {240,464,48,48} end
    if id == 'mugshot_in_custody' then return atlas, {192,464,48,48} end
    return 'test/'..id, {0,0,32,32}
end}
icon = p:bitmap({name='condition_icon'}); icon:set_visible(false); icon:set_alpha(.83)
entry._condition_icon = icon
clock = p:text({name='condition_timer'}); clock:set_visible(false); clock:set_alpha(.76)
function condition(id, text, count)
    if id ~= 'mugshot_normal' then
        local tex, rect = tweak_data.hud_icons:get_icon_data(id)
        icon:set_image(tex, unpack(rect))
    end
    icon:set_visible(id ~= 'mugshot_normal')
    clock:set_visible(count ~= nil)
    if count then clock:set_text(count); entry._timer=tonumber(count) end
    m:set_teammate_condition(2,id,text)
end
local g=player:panel({name='grenades_panel'})
entry._grenades_panel=g
for _,k in ipairs({'bg','grenades_icon','amount'}) do g:bitmap({name=k}):set_shape(0,0,12,12) end
radial=g:bitmap({name='grenades_radial'}); radial:set_shape(0,0,21,21)
radial:set_image('guis/textures/pd2/hud_cooldown_timer',0,0,32,32)
ghost=g:bitmap({name='grenades_radial_ghost'}); ghost:set_alpha(.73)
HUDTeammate={set_grenade_cooldown=function(self,data)
    if self==entry then radial:set_color(Color(.5,0,1,1)) end
end}
-- The native flash captures the child before its first yield. Model the
-- engine variant where setting Color also replaces the text's alpha.
local set_color=clock.set_color
function clock:set_color(c) set_color(self,c); self:set_alpha(c.a) end
function HUDTeammate:_animate_timer_flash()
    local leaf=self._panel:child('condition_timer')
    local t=0
    while t<.5 do
        t=t+coroutine.yield()
        local n=1-math.sin(math.rad(t*180))
        leaf:set_color(Color(1,.8*n,.2*n))
        leaf:set_font_size(30+20*n)
    end
    leaf:set_font_size(30)
end
function flash()
    local step=coroutine.wrap(HUDTeammate._animate_timer_flash)
    step(entry)
    return step
end
local installed={}
function Hooks:PostHook(class,name,id,cb)
    if not class[name] then return end
    assert(not installed[id], id); installed[id]=true
    local fn=class[name]
    class[name]=function(s,...) fn(s,...); cb(s,...) end
end
RequiredScript='lib/managers/hud/hudteammate'
function update(t)
    local dt=t-_now; _now=t; kyohud:draw(); R:update(m,t,dt)
end
function start()
    HUDTeammate.set_grenade_cooldown(entry,{duration=10,end_time=12})
    radial:set_color(Color(.5,.4,1,1))
    update(2.15)
end
'''


def mounted():
    lua = _session(1198, 673.875)
    lua.execute(SETUP)
    src = (Path(__file__).resolve().parents[1] / 'lua/hud/perk_native_writes.lua').read_text(encoding='utf-8-sig')
    lua.execute(src)
    lua.execute(src)
    return lua


class CrewTransientTests(unittest.TestCase):
    def test_sibling_clearance_ignores_only_ancestors_above_verified_hud(self):
        lua = _session(1198, 673.875)
        lua.execute('''
        local workspace={visible=function() return true end, alpha=function() return 1 end,
            parent=function() return nil end} -- no panel coordinates
        panel_double.parent=function() return workspace end
        kyohud.settings.buff_position_y=98
        managers.hud:set_teammate_condition(2,'mugshot_downed','Down')
        local hidden,leaks=_run_frames(120,215)
        assert(hidden==0 and leaks==0,'buff collision restored native crew')
        local p=kyohud._panel
        local band=C:get_buff_exclusions(p).band
        assert(band.valid and _buff_frame_y+34 < band.y and kyohud.settings.buff_position_y==98)
        local parent=p.parent
        p.parent=function() return nil end
        assert(not C:get_buff_exclusions(p),'unrelated roots must not share coordinates')
        p.parent=parent
        panel_double.parent=function() error('unverifiable visibility') end
        hidden,leaks=_run_frames(216,236)
        assert(hidden==0 and leaks>0,'layout must not bypass ancestor visibility checks')
        ''')

    def test_retained_cell_and_transient_canvas_share_the_crew_origin(self):
        lua = _session(1198, 673.875)
        lua.execute("""
        local root, cell = assert(kyohud._combat_root), assert(kyohud._buff_views[1].panel)
        local band = C:get_buff_exclusions(root).band
        assert(band.valid and not C:_combat_conflict(), 'empty canvas is not an obstacle')
        local leaf = cell:rect({name='retained_obstacle',visible=true})
        leaf:set_shape(band.x+1-cell:x(),band.y+2-cell:y(),20,10)
        assert(C:_combat_conflict(),'retained cell ignored')
        cell:set_visible(false); assert(not C:_combat_conflict()); cell:set_visible(true)
        leaf:set_alpha(0); assert(not C:_combat_conflict())
        local canvas=kyohud._panel
        local transient=canvas:rect({name='transient_obstacle',visible=true})
        transient:set_shape(band.x+1-canvas:x(),band.y+2-canvas:y(),20,10)
        assert(C:_combat_conflict(),'transient canvas ignored')
        transient:set_visible(false); assert(not C:_combat_conflict())
        """)

    def test_offset_siblings_use_the_same_space_for_layout_and_obstacles(self):
        lua = _session(1198, 673.875)
        lua.execute('''
        local r, p=C._parent_panel, kyohud._panel
        r:set_shape(0,20,r:w(),r:h())
        kyohud.settings.buff_position_y=98;kyohud:draw()
        local band=C:get_buff_exclusions(p).band
        assert(_buff_frame_y+34 < band.y and not C:_combat_conflict(),'coordinate mismatch')
        p:rect({name='obstacle',x=band.x+1,y=band.y+2,w=20,h=10,visible=true})
        assert(C:_combat_conflict(),'real obstacle ignored')
        ''')

    def test_active_percentage_does_not_cover_equipment_or_the_state_column(self):
        mounted().execute('''
        local health=entry._player_panel:panel({name='radial_health_panel'})
        entry._radial_health_panel=health;health:set_shape(0,0,52,52)
        local active=health:panel({name='radial_ability'})
        active:set_shape(0,0,52,52);active:set_visible(true)
        local meter=active:bitmap({name='ability_meter'});meter:set_shape(0,0,52,52)
        meter:set_color(Color(1,.6,1,1))
        start()
        local function check()
            local label=card._deck_hacker_text
            assert(label:visible() and label:text()=='60%' and card._deck_hacker_fill:visible())
            assert(card._recharge_fill:visible() and not radial:visible())
            assert(label:x()+label:w() <= card._deployable_icon:x(),'activation overlaps equipment')
            assert(label:y()>=card._name_text:y()+card._name_text:h()-.01)
            assert(label:y()+label:h()<=card._ar_bg:y()+.01)
        end
        check();condition('mugshot_downed','Down','24');update(2.3);check()
        local writes,hidden_reads=0,0
        for key,p in pairs(card) do
            if key:match('^_deck_') and type(p)=='table' and p.visible then
                for _,name in ipairs({'set_visible','set_shape','set_color','set_alpha','set_font_size','set_text'}) do
                    local fn=p[name]
                    if fn then p[name]=function(...) writes=writes+1;return fn(...) end end
                end
                if not p:visible() then
                    for _,name in ipairs({'x','color','text_rect'}) do
                        local fn=p[name]
                        if fn then p[name]=function(...) hidden_reads=hidden_reads+1;return fn(...) end end
                    end
                end
            end
        end
        local fill,label=card._deck_hacker_fill,card._deck_hacker_text
        local width=fill:w()
        meter:set_color(Color(1,.54,1,1));update(2.31)
        assert(not C._update_ran_now and fill:w()<width and label:text()=='54%' and card:verify_deck())
        assert(writes==2 and hidden_reads==0,'changed percentage: '..writes..' writes, '..hidden_reads..' hidden reads')
        fill:set_alpha(0);card._deck_dodge:set_visible(true);assert(not card:verify_deck())
        meter:set_color(Color(1,.48,1,1));update(2.42)
        assert(fill:alpha()==.9 and not card._deck_dodge:visible() and label:text()=='48%')
        assert(card:verify_deck() and R._h5_groups.crew_deck_2 and C:_verify_render())
        ''')

    def test_recharge_is_independent_of_active_meter_and_reversible(self):
        mounted().execute('''
        start()
        assert(card._projectile_icon:visible() and card._projectile_text:text()=='1','lost late icon')
        assert(not radial:visible(),'remote radial escaped')
        local bar=card._recharge_fill
        assert(bar:visible() and bar:w()>0 and bar:y()>=card._projectile_icon:y()+card._projectile_icon:h())
        assert(not card._deck_hacker_fill:visible() and not C._cards[3]._recharge_fill:visible())
        local width=bar:w(); local writes=0
        for _,name in ipairs({'set_visible','set_shape','set_w','set_color','set_alpha'}) do
            local fn=bar[name]; bar[name]=function(self,...) writes=writes+1;return fn(self,...) end
        end
        update(2.16); update(2.17); update(2.25)
        assert(writes==0,'stable recharge rewrites')
        radial:set_color(Color(.5,.65,1,1)); update(2.26)
        assert(bar:w()>width and not radial:visible())
        assert(ghost:alpha()==.73 and ghost:visible() and entry._grenades_panel:visible())
        radial:set_color(Color(.5,0,1,1)); update(2.27)
        assert(radial:visible() and not bar:visible())
        ''')

    def test_wrong_owner_and_foreign_radial_cannot_be_covered(self):
        mounted().execute('''
        start();assert(not radial:visible())
        entry._peer_id=8;update(2.16)
        assert(radial:visible() and not card._recharge_fill:visible())
        entry._peer_id=2;radial.parent=function()return panel_double end;update(2.3)
        assert(radial:visible() and not card._recharge_fill:visible())
        ''')

    def test_two_remote_recharges_stop_independently_with_distinct_peer_and_slot(self):
        mounted().execute('''
        local m=managers.hud
        local peers=managers.network:session()
        local sender=peers:peer(2)
        peers._peers[8]=setmetatable({_id=8,_level=10,_rank=1,_name='Other'},getmetatable(sender))
        local other=m._teammate_panels[3]
        other._peer_id, other._id, other._ai, other._main_player=8,3,false,false
        for _,rec in ipairs(managers.criminals:characters()) do
            if rec.data.panel_id==3 then rec.data.ai=false;rec.peer_id=8 end
        end
        A:refresh_crew(m,2);managers.player:set_synced_grenades(8,'smoke_screen_grenade',1)
        m:set_teammate_health(3,{current=.7,total=1});m:set_teammate_armor(3,{current=.8,total=1})
        other._player_panel=other._panel:child('player')
        other._grenades_panel=other._player_panel:panel({name='grenades_panel'})
        local second=other._grenades_panel:bitmap({name='grenades_radial'})
        second:set_image('guis/textures/pd2/hud_cooldown_timer',0,0,32,32)
        second:set_shape(0,0,21,21);second:set_color(Color(.5,0,1,1))
        update(2.1);start()
        local a,b=card._recharge_fill,C._cards[3]._recharge_fill
        assert(not radial:visible() and a:visible() and second:visible() and not b:visible())
        HUDTeammate.set_grenade_cooldown(other,{end_time=8,duration=8})
        second:set_color(Color(.5,.8,1,1));update(2.16)
        assert(not radial:visible() and not second:visible() and b:w()>a:w())
        HUDTeammate.set_grenade_cooldown(entry,nil);update(2.17)
        assert(radial:visible() and not a:visible() and b:visible() and not second:visible())
        local peer=peers._peers[8]
        peers._peers[8]=setmetatable({_id=8,_name='Replacement'},getmetatable(peer))
        update(2.18);assert(second:visible() and not b:visible())
        ''')

    def test_recharge_is_not_held_on_unverified_content_or_failed_acquisition(self):
        for failure in ("card._projectile_text:set_text('')", "card._projectile_icon:set_visible(false)",
                        "radial:set_image('foreign',0,0,32,32)", "card._recharge_fill:set_alpha(0)",
                        "entry._grenades_panel.parent=function()return panel_double end"):
            with self.subTest(failure=failure):
                mounted().execute('''start();assert(not radial:visible())
                '''+failure+'''
                update(2.16);assert(not C._update_ran_now)
                assert(radial:visible() and not card._recharge_fill:visible() and ghost:visible())
                ''')
        mounted().execute('''
        local write=radial.set_visible;radial.set_visible=function()end
        start();assert(radial:visible() and not card._recharge_fill:visible())
        radial.set_visible=write;update(2.16);assert(not radial:visible() and card._recharge_fill:visible())
        R:destroy(managers.hud);assert(radial:visible())
        ''')

    def test_new_recharge_leaf_releases_the_old_one_before_painting(self):
        mounted().execute('''
        start();assert(not radial:visible())
        local old=radial
        radial=entry._grenades_panel:bitmap({name='grenades_radial'})
        radial:set_image('guis/textures/pd2/hud_cooldown_timer',0,0,32,32);radial:set_shape(0,0,21,21)
        HUDTeammate.set_grenade_cooldown(entry,{duration=10,end_time=12})
        radial:set_color(Color(.5,.4,1,1));update(2.16)
        assert(old:visible() and not radial:visible() and card._recharge_fill:visible(),'lost bar')
        ''')

    def test_live_clock_changes_and_stops_without_a_new_card_pass(self):
        mounted().execute('''
        condition('mugshot_downed','À terre','10');update(2.2)
        local lease=assert(R._h5_groups.crew_clock_2)
        local measured=0;local measure=card._status_text.text_rect
        card._status_text.text_rect=function(self,...) measured=measured+1;return measure(self,...) end
        clock:set_text('09');entry._timer=9;local step=flash();step(.02)
        assert(clock:color().g>0 and clock:font_size()>30 and clock:alpha()==0,'first flash exposed')
        update(2.21)
        assert(not C._update_ran_now and card._status_text:text():find('09'),'stale seconds')
        assert(clock:visible() and clock:alpha()==0 and R._h5_groups.crew_clock_2==lease)
        measured=0;entry._timer_paused=1;step(.2);update(2.22);step(.28);update(2.23)
        assert(clock:font_size()==30 and clock:color().g==0 and card._status_text:text():find('09'))
        assert(measured==0 and clock:alpha()==0 and R._h5_groups.crew_clock_2==lease,'flash churn')
        entry._timer_paused=0
        clock:set_visible(false);update(2.24)
        assert(card._status_text:text()=='À terre' and not clock:visible() and clock:alpha()==1)
        assert(icon:alpha()==0 and C:_verify_render())
        ''')

    def test_flash_never_claims_an_unowned_replaced_or_externally_changed_clock(self):
        for change in ("clock:set_alpha(.42)", "R:_h5_release_group('crew_clock_2')",
                       "entry._peer_id=8", "kyohud.settings.enable_crew=false",
                       "entry._panel:text({name='condition_timer'})", "card._status_text:set_text('drift')"):
            with self.subTest(change=change):
                mounted().execute('''
                condition('mugshot_downed','Down','10');update(2.2)
                local step=flash();step(.05);assert(clock:alpha()==0 and clock:font_size()>30)
                ''' + change + '''
                local before=clock:color().g
                step(.1);assert(clock:alpha()==1 and clock:color().g<before,'unexpected remask')
                ''')

    def test_flash_colour_alone_is_not_proof_of_a_native_write(self):
        mounted().execute('''
        condition('mugshot_downed','Down','09');update(2.2);assert(clock:alpha()==0)
        clock:set_color(Color(1,0,0));update(2.21)
        assert(clock:alpha()==1 and not R._h5_groups.crew_clock_2,'foreign red was hidden')
        update(2.22);update(2.3)
        assert(clock:alpha()==1 and card._status_text:text()=='Down','reclaimed conflicting timer')
        clock:set_visible(false);update(2.31)
        condition('mugshot_downed','Down','24');update(2.4)
        assert(clock:alpha()==0 and card._status_text:text():find('24'))
        ''')

    def test_refused_clock_handoff_only_removes_the_duplicate_seconds(self):
        mounted().execute('''
        condition('mugshot_downed','Down','10')
        local set=clock.set_alpha
        local function refuse(self,a) if a~=0 then set(self,a) end end
        clock.set_alpha=refuse;update(2.2);update(2.21)
        assert(clock:alpha()==.76 and card._status_text:text()=='Down' and card:verify(),'double timer')
        clock.set_alpha=set;update(2.3)
        assert(clock:alpha()==0 and card._status_text:text():find('10'))
        local step=flash();clock.set_alpha=refuse;step(.1)
        assert(clock:alpha()==1 and card._status_text:text()=='Down' and card:verify(),'lost card')
        assert(icon:alpha()==0 and not R._h5_groups.crew_clock_2 and R._h5_groups.crew_2)
        clock.set_alpha=set;update(2.4);step(.1)
        assert(clock:alpha()==0 and card._status_text:text():find('10') and card:verify())
        ''')

    def test_clock_leaf_replacement_is_not_a_reuse_of_the_old_lease(self):
        mounted().execute('''
        condition('mugshot_downed','Down','24');update(2.2)
        assert(clock:alpha()==0)
        local old=clock
        clock=entry._panel:text({name='condition_timer'})
        clock:set_visible(true);clock:set_text('24');clock:set_alpha(.61)
        update(2.3);assert(old:alpha()==.76 and clock:alpha()==0,'stale lease')
        condition('mugshot_normal','');update(2.4);assert(clock:alpha()==.61)
        ''')

    def test_first_downed_frame_does_not_share_border_opacity_with_other_cards(self):
        mounted().execute('''
        local function borders(downed)
            for _,other in ipairs(C._cards) do
                local active=downed and other==card
                for _,field in ipairs({'_down_top','_down_bottom','_down_left','_down_right'}) do
                    local edge=other[field]
                    assert(edge:visible()==active and edge:alpha()==(active and .3 or 1),field)
                end
            end
            assert(C._root:visible() and C:_verify_render())
        end
        borders(false)
        condition('mugshot_downed','Down','24');update(2.2);borders(true)
        card._down_left:set_alpha(0)
        assert(not card:verify() and card._down_top:alpha()==.3)
        update(2.3);borders(true)
        condition('mugshot_normal','');update(2.4);borders(false)
        ''')

    def test_late_heart_atlas_resolves_once_and_binds_only_on_human_cards(self):
        mounted().execute('''
        local path='guis/dlcs/chico/textures/pd2/specialization/icons_atlas'
        assert(not card._downs_icon:visible() and card._downs_label:visible())
        local reads,bindings=0,0
        local has=DB.has
        function DB:has(kind,id)
            if id==path then reads=reads+1 end
            return has(self,kind,id)
        end
        for _,ally in ipairs(C._cards) do
            local p=ally._downs_icon
            local bind=p.set_image
            function p:set_image(...) bindings=bindings+1;return bind(self,...) end
        end
        update(2.2);update(2.21);update(2.3);update(2.7)
        assert(card._downs_icon:visible() and not card._downs_label:visible() and C:_verify_render())
        assert(not C._cards[1]._downs_icon:visible() and not C._cards[3]._downs_icon:visible())
        assert(reads==1 and bindings==1,'heart atlas reads/binds: '..reads..'/'..bindings)
        ''')

    def test_single_precision_readback_does_not_repaint_stable_geometry(self):
        mounted().execute('''
        local sample=require('ffi').new('float[1]')
        local writes=0
        for _,p in ipairs({card.root,card._rank_text,card._name_text,card._weapon_text,
                card._status_text,card._recharge_fill,card._down_top}) do
            for _,key in ipairs({'x','y','w','h','font_size','alpha'}) do
                local get=p[key]
                p[key]=function(self) sample[0]=get(self); return tonumber(sample[0]) end
            end
            for _,key in ipairs({'set_shape','set_font_size','set_alpha'}) do
                local set=p[key]
                p[key]=function(...) writes=writes+1;return set(...) end
            end
        end
        start();condition('mugshot_downed','Down','24');update(2.3);update(2.4)
        writes=0;update(2.41);update(2.51)
        assert(writes==0 and card:verify(),'float readback rewrites: '..writes)
        local p=card._rank_text
        local x,sz=p:x(),p:font_size()
        p:set_shape(x+.01,p:y(),p:w(),p:h());p:set_font_size(sz+.01)
        update(2.62);assert(p:x()==x and p:font_size()==sz and card:verify(),'real drift ignored')
        ''')

    def test_stable_header_writes_only_the_downed_pulse_and_repairs_drift(self):
        mounted().execute('''
        start();condition('mugshot_downed','À terre','24');update(2.3)
        local writes,pulses=0,0
        for _,field in ipairs({'_name_text','_peer_dot','_rank_text','_ar_bg','_armor_fill',
            '_hp_bg','_health_fill','_health_text','_armor_text','_backdrop',
            '_weapon_text','_reserve_text','_inactive_ammo_text',
            '_interaction_text','_status_text','_state_bg','_interaction_fill',
            '_condition_icon','_down_top','_down_bottom','_down_left','_down_right','_recharge_fill',
            '_projectile_text','_projectile_icon','_downs_icon','_downs_text','_downs_label'}) do
            local p=card[field]
            for _,name in ipairs({'set_visible','set_shape','set_w','set_color','set_alpha',
                'set_text','set_font_size','set_image'}) do
                local fn=p[name]
                if fn then p[name]=function(self,...)
                    if field=='_condition_icon' and name=='set_alpha' then pulses=pulses+1
                    else writes=writes+1 end
                    return fn(self,...)
                end end
            end
        end
        update(2.31);update(2.41)
        assert(writes==0 and pulses==1,'redundant setters: '..writes)
        card._state_bg:set_alpha(0);card._downs_icon:set_color(Color(1,0,0,0))
        card._projectile_text:set_visible(false);card._status_text:set_text('drift')
        card._reserve_text:set_text('drift');card._weapon_text:set_shape(0,0,2,2)
        assert(not card:verify());update(2.52)
        assert(card:verify() and card._status_text:text():find('24') and icon:alpha()==0)
        assert(card._reserve_text:text()=='/060' and card._weapon_text:text()=='007')
        condition('mugshot_in_custody','Jail');update(2.63);writes,pulses=0,0;update(2.74)
        assert(writes==0 and pulses==0 and card:verify())
        ''')

    def test_probe_includes_only_active_work_and_both_cadences(self):
        vm=mounted()
        vm.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        vm.execute('update(2.05);assert(clock_reads==0)')
        _rearm_with_sentinel(vm)
        vm.execute('''
        update(2.1);update(7.2)
        HUDTeammate.set_grenade_cooldown(entry,{duration=10,end_time=16})
        radial:set_color(Color(.5,.4,1,1));condition('mugshot_downed','Down','10')
        update(7.3);local step=flash();step(.02);update(7.31);step(.48);radial:set_color(Color(.5,0,1,1))
        condition('mugshot_normal','');update(7.32);update(27.4)
        local before=clock_reads;update(27.5)
        assert(R._residual_probe.done and #log_texts==1 and before==clock_reads)
        ''')
        log=vm.eval('log_texts[1]')
        for name,count in (('crew_recharge_event',1),('crew_state_read',1),('crew_transient_present',1),
                           ('crew_clock_flash',2),('crew_transient_throttled',2),('crew_transient_release',2)):
            self.assertIn(f'; {name} {count} ',log)
        self.assertRegex(log,r'; crew_buff_clearance [1-9]')

    def test_state_column_clock_pause_custody_and_recovery(self):
        mounted().execute('''
        start();local original=card._projectile_icon:y();local name_y=card.root:y()+card._name_text:y()
        condition('mugshot_downed','Down','24');update(2.3)
        assert(icon:alpha()==0 and clock:alpha()==0 and clock:visible(),'uncovered timer or icon')
        assert(card._status_text:text():find('24') and card._condition_icon:visible())
        local ci=card._condition_icon
        assert(ci:x()+ci:w()<=card._hp_bg:x() and ci:y()>=card._backdrop:y())
        assert(card._projectile_icon:y()==original+card._backdrop:y())
        assert(card._recharge_fill:y()>card._projectile_icon:y() and not radial:visible())
        assert(card._downs_text:y()==card._weapon_text:y() and card._downs_text:text()=='3')
        assert(math.abs(card.root:y()+card._name_text:y()-name_y)<.01)
        entry._timer_paused=1;update(3.2);assert(card._status_text:text():find('24'))
        entry._timer_paused=0;entry._timer=9;clock:set_text('09');update(3.3)
        assert(card._status_text:text():find('09') and clock:visible() and clock:alpha()==0)
        condition('mugshot_in_custody','Jail');update(3.5)
        assert(icon:alpha()==0 and clock:alpha()==.76 and not clock:visible())
        assert(card._condition_icon==ci and ci:visible() and card._condition_ic.rx==192)
        assert(card._status_text:text()=='Jail' and C:_verify_render())
        condition('mugshot_normal','');update(3.6)
        assert(icon:alpha()==.83 and not ci:visible() and card._projectile_icon:y()==original)
        kyohud.settings.enable_crew=false;update(3.7);assert(radial:visible())
        ''')

    def test_custody_only_replaces_totals_and_revives_it_can_display(self):
        mounted().execute('''
        local player=entry._player_panel
        local w=player:child('weapons_panel')
        local one=w:child('secondary_weapon_panel'):child('ammo_total')
        local two=w:child('primary_weapon_panel'):child('ammo_total')
        local rev=player:child('revive_panel'):child('revive_amount')
        one:set_text('067');two:set_text('095');rev:set_text('0x')
        kyohud.hud.actors._store[2].downs=nil
        condition('mugshot_in_custody','Jail');update(2.2)
        assert(card._downs_text:text()=='0' and rev:alpha()==0,'lost native revive fallback')
        local text=card._inactive_ammo_text
        assert(text:visible() and text:text():find('067') and text:text():find('095'))
        assert(one:alpha()==0 and two:alpha()==0)
        two:set_text('?');update(2.21);assert(two:alpha()==.7,'uncertain amount masked')
        update(2.3);assert(not text:visible() and one:alpha()==.7)
        ''')

    def test_foreign_or_missing_content_releases_state_during_throttle(self):
        mounted().execute('''
        condition('mugshot_downed','Down','24');update(2.2)
        assert(clock:alpha()==0 and icon:alpha()==0)
        card._condition_icon:set_visible(false);update(2.21)
        assert(icon:alpha()==.83 and clock:alpha()==.76 and clock:visible())
        update(2.3);assert(icon:alpha()==0)
        clock.parent=function()return panel_double end;update(2.31)
        assert(clock:alpha()==.76)
        condition('mugshot_cuffed','Cuffed');update(2.32);assert(icon:alpha()==.83)
        ''')
