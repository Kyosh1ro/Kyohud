"""Combat A: actual score bursts, sight presentation and Classic handoffs."""
import os
import unittest

from test_combat_series import scene


DISPLAY = r'''
    local mt=getmetatable(native)
    function mt:set_image(t,...)
        assert(alive(self) and self.kind=='bitmap');self.texture=t
        self.rect=select('#',...)>0 and {...} or nil;setters=setters+1
    end
    local db=DB.has
    function DB:has(kind,path)
        if path=='guis/textures/pd2/cn_miniskull' then return not no_skull end
        return db(self,kind,path)
    end
    kh.settings.killfeed_mode=2
    function current()
        local d=assert(kh._dynamic_feed,'missing dynamic presentation')
        assert(alive(d.panel) and kh._combat_root:child(d.panel.name)==d.panel)
        assert(not kh._killfeed_row and not kh._combat_root:child('kyohud_cards'))
        assert(select(3,world(d.title))>0)
        return d
    end
    function check(total,number,name,gain)
        local d=current()
        assert(d.total.label==total and rgb(d.total)=='FFA01E',d.total.label..' vs '..total)
        assert(d.title.label==name and d.gain.label==gain,d.title.label..' vs '..name)
        assert(top(d.total)+d.total.height<=top(d.track) and top(d.track)+d.track.height<=top(d.title))
        assert(world(d.title)+d.title.width<=world(d.gain) and rgb(d.fill)=='FFA01E')
        if number>=2 then
            assert(d.counter.label=='×'..number,d.counter.label)
            assert(select(3,world(d.counter))>0 and world(d.total)+d.total.width<=world(d.badge))
            assert(rgb(d.rim)==rgb(d.gain) or tonumber(gain)<0)
        else
            assert(not d.badge or select(3,world(d.badge))==0)
        end
        return d
    end
'''


def display():
    vm = scene()
    vm.execute(DISPLAY)
    return vm


def detection_scene(size):
    from test_hud_r12_detection import scene as meter_scene

    vm = meter_scene(size=size)
    vm.execute('''
        local ui=getmetatable(panel_double).__index
        function ui:gradient(cfg) return self:rect(cfg) end
        function ui:set_w(n) self:set_shape(self:x(),self:y(),n,self:h()) end
        kh=kyohud
        settings.enable_killfeed=true;settings.icon_size=40;settings.killfeed_size=3
        settings.combat_style=2;settings.killfeed_mode=2;settings.hud_scale=1.05
        for i=1,3 do kh:add_kill('Guard',4,true) end
        s.frame(.3)
        assert(kh._dynamic_feed and kh._feed_banner_view and kh._feed_medal_view)
    ''')
    return vm


class DynamicKillfeed(unittest.TestCase):
    def test_combat_pulses_reach_their_peak_with_diesel_angles(self):
        vm = display()
        vm.execute(r'''
            -- PAYDAY 2 HUD animations use degrees, not standard Lua radians.
            local sin=math.sin
            math.sin=function(degrees) return sin(math.rad(degrees)) end
            series(4);tick(100.07)
            local v=assert(kh._feed_banner_view)
            close(v.flash.alpha,.15)
            local d=check('+16',4,'Guard','+4')
            tick(100.10,.03)
            assert(d.total.font_size==d.peak_size,'score did not pulse')
            close(d.by-d.badge.y,4*d.scale)
            tick(100.25);assert(v.flash.alpha==0 and d.by==d.badge.y)
            local x=world(v.title)
            series(2);tick(100.35)
            assert(kh._feed_banner_view==v and world(v.title)>x+1,'no rebound')
            tick(100.37,.02);close(v.flash.alpha,.34)
            tick(100.51);close(world(v.title),x);close(v.flash.alpha,0)
            assert(not kh._notice_motion and d.total.font_size<d.peak_size)
        ''')

    def test_only_a_supported_mounted_meter_reserves_the_sight_lanes(self):
        for size in ((1198,674),(320,180),(90,72)):
            with self.subTest(size=size):
                vm = detection_scene(size)
                vm.execute('''
                    local function position()
                        local p=assert(kh._dynamic_feed).panel
                        local b=assert(kh._feed_banner_view)
                        return p:x(),b.title:x()+b.panel:x()
                    end
                    local x,left=position()
                    local function toggle(base,enabled)
                        settings.enable_hud_foundation=base;settings.enable_suspicion=enabled
                        r:refresh_settings(hud);s.frame(.08)
                        return position()
                    end
                    local bare,bare_left=toggle(true,false)
                    local off,off_left=toggle(false,true)
                    assert(off==bare and off_left==bare_left,'unmounted meter displaced combat')
                    local restored,restored_left=toggle(true,true)
                    assert(restored==x and restored_left==left)
                    if r._parent_panel:w()>=340 then
                        assert(x>bare and left<bare_left,'missing reservation for a live meter')
                    else
                        assert(x==bare and left==bare_left,'unsupported meter displaced combat')
                    end
                ''')

    def test_narrow_sight_lanes_clear_a_late_meter_without_clipping_the_badge(self):
        for size in ((340,270),(480,270),(531,300),(640,360)):
            with self.subTest(size=size):
                detection_scene(size).execute('''
                    local d=kh._dynamic_feed
                    local x,y=d.panel:x(),d.panel:y()
                    local w,h=r._parent_panel:w(),r._parent_panel:h()
                    assert(d.counter:text()=='×3' and d.total:text()=='+12' and d.title:text()=='Guard')
                    assert(x>w/2 and x+d.panel:w()<=w and y>=0 and y+d.panel:h()<=h)
                    assert(d.badge:x()+d.badge:w()<=d.panel:w()+.001,'multiplier outside Impact')
                    assert(d.track:x()+d.track:w()<=d.panel:w()+.001,'track outside Impact')
                    assert(d.line:x()+d.gain:x()+d.gain:w()<=d.panel:w()+.001)
                    hud:set_suspicion(.8)
                    local q=check('80%',.8,'orange')
                    local function clear(l,t,width,height)
                        assert(l>=0 and t>=0 and l+width<=w and t+height<=h)
                        assert(l+width<=q:x() or q:x()+q:w()<=l or t+height<=q:y() or q:bottom()<=t,
                            'combat overlaps the meter')
                    end
                    for _,dt in ipairs({.001,.08}) do
                        s.frame(dt)
                        assert(q==check('80%',.8,'orange') and d==kh._dynamic_feed)
                        assert(d.panel:x()==x and d.panel:y()==y and d.panel:visible())
                        clear(x,y,d.panel:w(),d.panel:h())
                        for _,v in ipairs({assert(kh._feed_banner_view),assert(kh._feed_medal_view)}) do
                            assert(v.panel:visible() and v.title:text()~='' and v.x+v.w<w/2)
                            clear(v.x,v.y,v.w,v.h)
                        end
                    end
                ''')

    def test_real_burst_not_combo_or_capacity(self):
        display().execute(r'''
            kh:add_kill('Fbi swat',4,true);tick(100.28)
            local d=check('+4',1,'Fbi swat','+4')
            assert(d.title.color==Color.white and d.gain.color==kh.HUD_ACCENT_COLOR)
            local score,title,fill=d.total,d.title,d.fill
            close(world(d.track),1105);close(top(d.track),603);close(d.track.width,178)
            assert(d.track.height<=4 and world(d.title)>960+64)
            tick(102.5);close(fill.width,d.track.width*.5)
            kh:add_kill('BLACKOUT',28,true,nil,nil,nil,{headshot=true})
            tick(102.5);check('+32',2,'BLACKOUT','+28');close(fill.width,d.track.width)
            assert(d.skull.texture=='guis/textures/pd2/cn_miniskull' and d.skull.rect[3]==12)
            local icon=assert(kh._kills[1].headshot_icon)
            assert(bitmap(icon.texture) and world(d.pictogram)+d.pictogram.width<=world(title))
            tick(105.75);assert(kh._kill_combo.count==0 and not kh._feed_banner_view)
            kh:add_kill('Fbi swat',4,true);tick(105.8)
            assert(check('+36',3,'Fbi swat','+4')==d and kh._kill_combo.count==1)
            assert(not d.pictogram or select(3,world(d.pictogram))==0)
            assert(#kh._kills==1 and score==d.total and title==d.title and fill==d.fill)
            local t=kh._kills[1].t_end
            tick(t-.17);local _,_,a=world(title);assert(a>0 and a<.9 and fill.width>0)
            tick(t-.15,.02);assert(select(3,world(title))<a)
            tick(t);assert(not alive(d.panel) and not kh._dynamic_feed and #kh._kills==0)
            assert(kh._heist_score_total==36 and kh._heist_score_best_streak==36)
            kh:add_kill('Guard',1,true);tick(t+.1);check('+1',1,'Guard','+1')
        ''')

    def test_actions_renew_the_score_but_only_eliminations_count(self):
        display().execute(r'''
            kh:AddActionEntry('pager_answered','Radio',5,{texture='pager'})
            tick(100.1);check('+5',0,'Radio','+5')
            kh:add_kill('Civilian',-25,false);tick(100.25)
            local d=check('-20',1,'Civilian','-25')
            assert(d.gain.color==kh.RENDER_CACHES.killfeed_negative_score_color)
            kh:add_kill('SWAT',1,true,nil,nil,nil,nil,'sentry')
            tick(100.4);check('-19',2,'SWAT','+1')
            assert(d.pictogram.texture==kh.SentryIconDescriptor().texture and d.gain.color==Color.white)
            assert(kh._kill_combo.count==0 and not next(kh._weapon_streaks))
            tick(104.7);kh:AddActionEntry('pager_answered','Radio',5,{texture='pager'})
            tick(104.7);check('-14',2,'Radio','+5');close(d.fill.width,d.track.width)
            assert(d.pictogram.texture=='pager' and d.title.color==kh.STEALTH_KILLFEED_COLOR)
            -- No intervening draw: expire at the producer, including an action-first burst.
            clock=kh._kills[1].t_end;kh:AddActionEntry('pager_answered','Radio',5,{texture='pager'})
            tick(clock+.1);check('+5',0,'Radio','+5')
            kh:add_kill('Guard',-5,false);tick(clock+.1);check('0',1,'Guard','-5')
            kh:add_kill('Cop',0,true);tick(clock+.1);check('0',2,'Cop','0')
            clock=kh._kills[1].t_end;kh:add_kill('Solo',2,false);tick(clock+.2)
            check('+2',1,'Solo','+2');assert(kh._heist_score_total==-12)
        ''')

    def test_many_same_frame_deaths_one_impulse_one_bank_and_no_idle_animation(self):
        display().execute(r'''
            local anim=kh.animate_dynamic_feed
            local samples=0
            function kh:animate_dynamic_feed() samples=samples+1;return anim(self) end
            tick(100,.01);assert(samples==0)
            for i=1,36 do kh:add_kill('Fbi swat',4,false) end
            tick(100,.05);local d=check('+144',36,'Fbi swat','+4')
            assert(#kh._kills==1 and not kh._feed_banner_view and kh._heist_score_total==144)
            local size,x,y=d.total.font_size,world(d.title),top(d.counter)
            local badge,skull=d.badge,d.skull
            assert(d.line.x>0);reset_counts();tick(100.09,.01)
            assert(draws==0 and samples==1 and d.total.font_size>size and world(d.title)<x)
            assert(top(d.counter)<y and builds==0)
            tick(100.25);close(d.line.x,0);close(top(d.counter),y);close(d.total.font_size,size)
            local width=d.fill.width;reset_counts();tick(100.27,.02)
            assert(setters==1 and d.fill.width<width and draws==0 and builds==0)
            local measure=getmetatable(native).text_rect
            local mt=getmetatable(native)
            function mt:text_rect() error('steady remeasure') end
            tick(100.35);assert(d==current() and builds==0 and samples==2)
            mt.text_rect=measure
            for i=1,70 do kh:add_kill('Fbi swat',4,false) end
            tick(100.35,.05);assert(check('+424',106,'Fbi swat','+4')==d)
            assert(d.badge==badge and d.skull==skull and builds==0)
            close(d.fill.width,d.track.width)
            tick(105.4);local old=samples;tick(105.41,.01)
            assert(samples==old and not alive(d.panel) and kh._killfeed_kills==0)
        ''')

    def test_only_changed_impact_text_is_remeasured(self):
        display().execute(r'''
            series(4);tick(100.3)
            local d=check('+16',4,'Guard','+4')
            local banner=assert(kh._feed_banner_view)
            local calls={}
            local function observe(node,key)
                for _,method in ipairs({'set_text','set_font_size','text_rect','set_shape'}) do
                    local f,name=assert(node[method]),key..'.'..method
                    node[method]=function(p,...)
                        calls[name]=(calls[name] or 0)+1
                        return f(p,...)
                    end
                end
            end
            observe(d.title,'name');observe(d.gain,'gain');observe(d.total,'total')
            observe(d.counter,'counter');observe(banner.title,'banner')
            local function hit(name,score)
                calls={};kh:add_kill(name,score,true);tick(clock+.3)
                assert(current()==d and kh._feed_banner_view==banner)
            end
            hit('Scout',4)
            assert(not calls['gain.set_text'] and not calls['gain.text_rect'],'unchanged gain refitted')
            assert(calls['name.set_text']==1 and calls['name.text_rect']==1)
            assert(not calls['total.set_shape'] and not calls['name.set_shape'] and not calls['gain.set_shape'])
            assert(not calls['name.set_font_size'] and not calls['gain.set_font_size'])
            assert(not calls['counter.set_font_size'] and not calls['banner.set_font_size'])
            check('+20',5,'Scout','+4')
            hit('Scout',5)
            assert(not calls['name.set_text'] and not calls['name.text_rect'],'unchanged name refitted')
            assert(calls['gain.set_text']==1 and calls['gain.text_rect']==1)
            assert(not calls['gain.set_shape'] and not calls['name.set_shape'])
            check('+25',6,'Scout','+5')
            -- The same name must shrink and recover when the gain needs more room.
            local long=('W'):rep(22)
            hit(long,5);local normal,x=d.title.font_size,world(d.gain)
            hit(long,1234567);assert(d.title.font_size<normal and world(d.gain)<x)
            assert(not calls['name.set_text'] and calls['name.text_rect'])
            local _,_,width=d.title:text_rect();assert(width<=d.title.width)
            hit(long,5);assert(d.title.font_size==normal and world(d.gain)==x)
            assert(d.gain.font_size==d.name_size and not calls['name.set_text'])
            check('+1234602',9,long,'+5')
            assert(violations==0)
        ''')

    def test_switch_tab_mask_and_reset_do_not_replay_or_drop_score(self):
        display().execute(r'''
            kh.settings.killfeed_size=3;kh.settings.killfeed_mode=1
            for i=1,6 do kh:add_kill('Guard '..i,2,false) end
            announcements();tick(100.3)
            local row=assert(kh._killfeed_row);assert(not kh._dynamic_feed and #kh._kills==3)
            assert(world(label('Guard 4'))<world(label('Guard 5')) and world(label('Guard 5'))<world(label('Guard 6')))
            local medal=kh._medal_card;local stop=medal.t_end;local title=kh._feed_medal_view.title
            kh.settings.killfeed_mode=2;tick(100.4);local d=check('+12',6,'Guard 6','+2')
            assert(not alive(row.panel) and not label('Guard 4') and not label('Guard 5'))
            assert(kh._feed_medal_view.title==title and top(d.title)>540)
            assert(d.line.x==0 and d.fill.width<d.track.width)
            function kh:team_tab_hides_cards()return true end
            tick(100.5);assert(not alive(d.panel) and not kh._dynamic_feed and not label('Guard 6'))
            assert(kh._feed_medal_view.title==title and medal.t_end==stop)
            kh.team_tab_hides_cards=nil;kh.settings.enable_killfeed=false
            kh:add_kill('Masked',5,false);tick(100.6)
            assert(not label('Masked') and not kh._feed_medal_view and not kh._dynamic_feed)
            kh.settings.enable_killfeed=true;tick(100.8)
            d=check('+17',7,'Masked','+5');assert(medal==kh._medal_card and medal.t_end==stop)
            kh.settings.killfeed_mode=1;tick(100.9)
            assert(not alive(d.panel) and label('Masked') and label('+17') and not kh._dynamic_feed)
            kh.settings.killfeed_mode=2;kh.settings.combat_style=1;tick(101.1)
            d=check('+17',7,'Masked','+5');assert(label('Award'))
            kh:DebugClear();assert(current()==d and kh._killfeed_kills==7)
            kh:ResetHeistCombatState();assert(not alive(d.panel) and kh._killfeed_kills==0)
            assert(kh._heist_score_total==0 and kh._killfeed_score_total==0 and violations==0)
        ''')

    def test_real_options_callbacks_switch_the_live_view_without_an_update_tick(self):
        from test_hud_mission_acceptance import _KY_OPTS_STUBS
        from test_settings_persistence import OPTIONS_CHUNK

        vm = display()
        vm.execute(_KY_OPTS_STUBS)
        vm.execute("RequiredScript='lib/managers/menumanager'")
        vm.execute(OPTIONS_CHUNK)
        vm.execute(r'''
            local function change(name,v)
                MenuCallbackHandler[name](nil,{value=function() return v end})
            end
            for i=1,6 do kh:add_kill('Guard '..i,2,false) end
            tick(100.2)
            local first=check('+12',6,'Guard 6','+2')
            change('KY_SetKillfeedMode','1')
            local row=assert(kh._killfeed_row)
            assert(not alive(first.panel) and label('Guard 6') and label('+12'))
            change('KY_ToggleKillfeed','off');assert(not alive(row.panel) and not label('Guard 6'))
            kh:add_kill('Hidden',8,false)
            change('KY_ToggleKillfeed','on');assert(label('Hidden') and kh._killfeed_row)
            change('KY_SetKillfeedMode','2');check('+20',7,'Hidden','+8')
            assert(#kh._kills==1 and kh._heist_score_total==20 and violations==0)
        ''')

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA'), 'PAYDAY 2 sources')
    def test_statistics_screen_hides_the_dynamic_view_until_release(self):
        from test_hud_team_tab import CARDS, SIZES, boot, edge, game, prepare

        vm = boot(SIZES[0], game(), True, None, True, mode=2)
        prepare(vm)
        vm.execute(r'''
            local d=assert(kyohud._dynamic_feed)
            assert(notice_gui.count_in(d.panel,'Renfort')==1 and notice_gui.count_in(d.panel,'×3')==1)
        ''')
        edge(vm, 'press')
        vm.globals().check_board(*CARDS)
        vm.execute(r'''
            assert(not kyohud._dynamic_feed and not kyohud._killfeed_row)
            kyohud:add_kill('Relève',5,false); tab.frame(.12)
            assert(not kyohud._dynamic_feed and kyohud._killfeed_score_total==20)
        ''')
        vm.globals().check_board(*CARDS, 'Relève')
        edge(vm, 'release')
        vm.execute(r'''
            local d=assert(kyohud._dynamic_feed)
            assert(notice_gui.count_in(d.panel,'Relève')==1 and notice_gui.count_in(d.panel,'×4')==1)
            assert(notice_gui.count_in(d.panel,'+20')==1 and not kyohud._killfeed_row)
        ''')

    def test_preview_follows_real_menu_guard_and_survives_without_expiry(self):
        display().execute(r'''
            local old=game_state_machine.last_queued_state_name
            function game_state_machine:last_queued_state_name()return 'ingame_standard' end
            log=function() end
            kh:DebugSimulate(0);assert(not kh._debug_preview_active and #kh._kills==0)
            game_state_machine.last_queued_state_name=old
            kh:DebugSimulate(0);tick(100.3)
            local d=current();assert(d.counter.label=='×3' and #kh._kills==1 and kh._kill_combo.count==4)
            assert(d.title.label==kh._kills[1].display_text and d.total.label==kh.format_kill_score(kh._killfeed_score_total))
            tick(111);assert(current()==d and not d.moving and d.fill.width==d.track.width)
            kh:DebugClear();assert(not alive(d.panel) and not kh._dynamic_feed and not kh._debug_preview_active)
            assert(not label('×3') and kh._killfeed_kills==0 and kh._heist_score_total==0)
        ''')

    def test_latest_icon_colors_stealth_case_and_utf8_fit(self):
        display().execute(r'''
            no_skull=true
            kh:add_kill('Fbi swat',4,true,nil,nil,nil,{stealth=true});tick(100.3)
            local d=check('+4',1,'STEALTH Fbi swat','+4');assert(d.title.color==kh.STEALTH_KILLFEED_COLOR)
            kh:add_kill('Medic',28,true,nil,'medic',nil,{headshot=true});tick(100.55)
            local entry=kh._kills[1];assert(entry.display_text and entry.display_text~=entry.name)
            check('+32',2,entry.display_text,'+28');local icon=d.pictogram
            assert(d.skull.kind=='rect' and d.rim.color==kh.SPECIAL_ENEMY_DEFINITIONS.medic.color)
            assert(d.title.color==d.rim.color and d.pictogram.color==d.rim.color)
            kh:AddActionEntry('a','Radio',1,{texture='pager',rect={3,4,50,51},rotation=90});tick(100.6)
            assert(d.pictogram==icon and icon.texture=='pager' and icon.rect[2]==4 and icon.rotation==90)
            kh:add_kill('Cop',1,false);tick(100.7);assert(select(3,world(icon))==0)
            kh:AddActionEntry('b','Équipe',1,{texture='phone'});tick(100.8)
            assert(icon==d.pictogram and icon.texture=='phone' and not rawget(icon,'rect') and icon.rotation==0)
            assert(select(3,world(icon))>0)
            local long='Unité à bouclier 隊長 — capitaine de police'
            kh:add_kill(long,99999,false);tick(101)
            assert(d.title.label==long and d.gain.label=='+99999')
            for _,p in ipairs({d.title,d.gain,d.total,d.counter}) do
                local _,_,w,h=p:text_rect();assert(w<=p.width and h<=p.height,p.label)
                assert(world(p)+p.width<=native.width and select(3,world(p))>0)
            end
            assert(world(d.title)+d.title.width<=world(d.gain))
            kh:add_kill('Cop',1,false);tick(101.2);assert(d.title.font_size==d.name_size)
        ''')

    def test_textureless_skull_fades_with_the_counter_even_without_a_child_panel(self):
        for flat in (False, True):
            with self.subTest(flat=flat):
                vm=display()
                vm.globals().flat=flat
                vm.execute(r'''
                    no_skull=true
                    reject=function(name) return flat and name=='multiplier' end
                    series(2);tick(100.2)
                    local function skull_at(opacity)
                        local counter=assert(label('×2'))
                        local x,y,a=world(counter);close(a,opacity)
                        local n=0
                        for _,part in ipairs(leaves('rect',counter.parent)) do
                            local l,t,alpha=world(part)
                            if l<x and l>=x-counter.width and t>=y and t+part.height<=y+counter.height then
                                n=n+1;close(alpha,a)
                            end
                        end
                        assert(n==5,'missing fallback skull pieces: '..n)
                        assert((kh._dynamic_feed==nil)==flat and violations==0)
                    end
                    skull_at(.9);tick(104.84);skull_at(.45)
                    tick(105.01);assert(not label('×2') and not kh._dynamic_feed and violations==0)
                ''')

    def test_refused_retarget_never_caches_old_text_texture_or_geometry(self):
        for part, setter in (('total', 'set_text'), ('counter', 'set_text'), ('title', 'set_shape'),
                             ('gain', 'set_text'), ('rim', 'set_color'), ('pictogram', 'set_image'),
                             ('pictogram', 'set_rotation'), ('pictogram', 'set_alpha'),
                             ('title', 'set_font_size')):
            with self.subTest(part=part, setter=setter):
                vm = display()
                vm.globals().part, vm.globals().refuse = part, setter
                vm.execute(r'''
                    series(1);kh:add_kill('Guard',4,true,nil,nil,nil,{headshot=true});tick(100.3)
                    local old=check('+8',2,'Guard','+4');local attempts=0
                    local subject=assert(old[part]);assert(alive(subject) and subject[refuse])
                    subject[refuse]=function() attempts=attempts+1;return false end
                    local radio=refuse=='set_image' or refuse=='set_rotation'
                    if radio then
                        kh:AddActionEntry('a','Radio',28,{texture='radio',rotation=90})
                    elseif refuse=='set_font_size' then
                        kh:add_kill('Very long name for an ordinary enemy',28,true)
                    else
                        kh:add_kill('Medic',28,true,nil,'medic')
                    end
                    local last=kh._kills[#kh._kills];local name=last.display_text or last.name
                    tick(100.36)
                    assert(attempts==1,'expected one '..refuse..', got '..attempts)
                    assert(not alive(old.panel),'cached rejected '..refuse)
                    local n=0
                    for _,q in ipairs(leaves('text')) do
                        if q.label==name then n=n+1;assert(select(3,world(q))>0) end
                    end
                    assert(n==1 and label('+36') and label('+28') and label(radio and '×2' or '×3'))
                    if radio then assert(bitmap('radio').rotation==90) end
                    tick(100.7)
                    local new=check('+36',radio and 2 or 3,name,'+28')
                    assert(kh._killfeed_kills==new.count and kh._killfeed_score_total==36 and violations==0)
                ''')

    def test_refused_child_repaints_once_and_native_or_foreign_panels_survive(self):
        display().execute(r'''
            reject=function(name)return name=='multiplier' end
            series(2);tick(100.2)
            local function single()
                local n=0
                for _,p in ipairs(leaves('text')) do
                    if p.label=='Guard' then n=n+1;assert(select(3,world(p))>0) end
                end
                assert(n==1 and violations==0)
            end
            assert(not kh._dynamic_feed and label('×2') and label('+8'));single()
            reject=nil;tick(100.3);local d=check('+8',2,'Guard','+4');single()
            function d.fill:set_w()return false end
            tick(100.4);assert(not alive(d.panel) and label('×2'));single()
            tick(100.5);d=current();single()
            local root=d.root;local remove=root.remove
            function root:remove(p)if p~=d.panel then return remove(self,p) end end
            local clear=d.panel.clear;function d.panel:clear() return false end
            kh.settings.killfeed_mode=1;tick(100.6);assert(not kh._killfeed_row);single()
            d.panel.clear=clear;tick(100.7);assert(kh._killfeed_row and not alive(d.title));single()
            root.remove=remove;tick(100.8);assert(not alive(d.panel))
            local foreign=root:panel({name='kyohud_impact'});foreign.foreign=true
            kh.settings.killfeed_mode=2;tick(100.9);single()
            assert(not kh._dynamic_feed and root:child('kyohud_impact')==foreign)
            kh.settings.enable_killfeed=false;tick(101);assert(not label('Guard') and alive(foreign))
            assert(violations==0)
        ''')

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
    def test_game_host_client_and_sentry_each_count_a_unit_once(self):
        from test_hud_r12_scored_routes import fight
        for host in (True, False):
            with self.subTest(host=host):
                vm = fight(host)
                vm.execute(r'''
                    local mt=getmetatable(native)
                    function mt:set_font_size(v) self.font_size=v end
                    function mt:set_shape(x,y,w,h)self.x,self.y,self.width,self.height=x,y,w,h end
                    function mt:set_w(w)self.width=w end
                    kh.settings.killfeed_mode=2;kh.settings.killfeed_size=1
                    local function fire(d)
                        if server then d:die({attacker_unit=player,weapon_unit=gun,variant='bullet'})
                        else pm:on_killshot(d._unit,'bullet',false) end
                    end
                    local cop=victim('cop');fire(cop);fire(cop);step(.06)
                    local v=assert(kh._dynamic_feed);check_feed('Cop',1,false)
                    assert(not v.badge and kh._kill_combo.count==1)
                    local owner={};local turret={sentry_gun=true,get_owner=function()return owner end}
                    local attack={attacker_unit={base=function()return turret end},variant='bullet'}
                    victim('cop'):die(attack);step(.06);assert(not v.badge and kh._killfeed_kills==1)
                    owner=player;local second=victim('cop');second:die(attack);second:die(attack);step(.06)
                    visible(assert(label('×2')));visible(assert(label('+2')))
                    assert(v==kh._dynamic_feed and v.pictogram.texture=='test/equipment_sentry')
                    assert(kh._kill_combo.count==1 and kh._sentry_kill_count==1 and kh._heist_kill_count==2)
                    local d=victim('civilian');d._call_listeners=ignore;d._unregister_from_enemy_manager=ignore
                    function d._unit:interaction()return {set_active=ignore}end
                    pm.on_damage_dealt=ignore
                    for _,kind in ipairs({'hurt','death','death'})do
                        d:_on_damage_received({result={type=kind},attacker_unit=player,variant='bullet'})
                    end
                    step(.06);visible(assert(label('×3')));visible(assert(label('-23')))
                    visible(assert(label('Civilian')));visible(assert(label('-25')))
                    assert(kh._killfeed_kills==3 and kh._kill_combo.count==1 and kh._heist_score_total==-23)
                    assert(#kh._kills==1 and not kh._killfeed_row and violations==0)
                    step(5.1);assert(not kh._dynamic_feed and not label('×3') and not label('Civilian'))
                ''')

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
    def test_hybrid_medal_leaves_a_live_meter_lane_in_both_modes_before_chat(self):
        from test_hud_r12_chat import dialogue_scene
        for mode in (1, 2):
            for late in (False, True):
                with self.subTest(mode=mode, late=late):
                    vm = dialogue_scene((1920, 1080), 1.05, client=True)
                    vm.globals().mode, vm.globals().late = mode, late
                    vm.execute(r'''
                        local k,g=kyohud,notice_gui
                        k.settings.killfeed_mode=mode;k.settings.combat_style=2;k.settings.circle_radius=219
                        c.step(6);k:ResetHeistCombatState();c.step(.06)
                        local prompt=hold();hud:set_interaction_bar_width(1,3)
                        local function read()
                            hud:set_suspicion(.8)
                            return assert(r._root_panel:child('kyohud_suspicion'),'no room for late reading')
                        end
                        local q
                        if not late then q=read() end
                        k:add_kill('Start',4,true);c.step(.24)
                        assert(g.visible(k._feed_medal_view.title) and not k._feed_banner_view)
                        if late then q=read() end
                        local function clear()
                            assert(g.visible(q) and not hud._hud_suspicion._eye_animation,'lost reading to medal')
                            assert(q:child('value'):text()=='80%' and q:bottom()<prompt:y())
                            assert(g.visible(prompt) and g.visible(bar()) and g.visible(k._feed_medal_view.title))
                            local area={q:x(),q:y(),q:right(),q:bottom()}
                            c.walk(g.combat(),function(leaf)
                                assert(not c.intersects(c.ink(leaf),area),'combat overlaps reading')
                            end)
                        end
                        clear();c.step(.001);clear()
                        k:add_kill('Second',28,true);c.step(.06);clear()
                        assert(g.visible(k._feed_banner_view.title))
                        k.settings.killfeed_mode=3-mode;k:RefreshHUD();c.step(.001);clear()
                        assert(k._killfeed_score_total==32 and table.concat(sounds,',')=='hud_suspicion_start')
                    ''')

    @unittest.skipUnless(os.getenv('KYOHUD_PD2_LUA') and os.getenv('BLT28'), 'PAYDAY 2 and SuperBLT sources')
    def test_a_subtitle_during_a_hold_keeps_buffs_and_combat_fixed(self):
        from test_hud_r12_chat import crowded_combat, dialogue_scene
        for mode in (1, 2):
            for icon, count, radius in ((32, 6, 250), (40, 13, 291), (40, 22, 128)):
                with self.subTest(mode=mode, icon=icon, count=count, radius=radius):
                    vm = dialogue_scene((1920, 1080), 1.05, client=mode == 2)
                    settings = vm.globals().kyohud.settings
                    settings.killfeed_mode, settings.circle_radius = mode, radius
                    crowded_combat(vm, 2, icon, count, objectives=True)
                    vm.execute(r"""
                        local k,g=kyohud,notice_gui
                        local prompt=hold();hud:set_interaction_bar_width(1,3);hud:set_suspicion(.8);c.step(.06)
                        local meter=assert(r._root_panel:child('kyohud_suspicion'))
                        local b,m,d=k._feed_banner_view,k._feed_medal_view,k._dynamic_feed
                        local first=k._buff_views[1].panel
                        local initial=k._buff_views[1].timer:world_y()
                        local bx,by,mx,my=b.x,b.y,m.x,m.y
                        local dx,dy=d and d.x,d and d.y
                        local function check_all(page)
                            local p=k._placement
                            assert((k._subtitle_bounds~=nil)==page and (shown()~='')==page)
                            assert(g.visible(prompt) and g.visible(bar()) and g.visible(meter))
                            assert(meter:child('value'):text()=='80%' and table.concat(sounds,',')=='hud_suspicion_start')
                            assert(k._feed_banner_view==b and g.visible(b.title) and b.x==bx and b.y==by,'banner moved')
                            assert(k._feed_medal_view==m and g.visible(m.title) and m.x==mx and m.y==my,'medal moved')
                            if k.settings.killfeed_mode==2 then
                                assert(d==k._dynamic_feed and g.visible(d.track) and d.x==dx and d.y==dy,'Impact moved')
                            else
                                assert(g.visible(k._killfeed_row.panel) and not d)
                            end
                            assert(first==k._buff_views[1].panel)
                            local combat={}
                            for _,view in ipairs({b,m,d or k._killfeed_row}) do
                                c.walk(view.panel,function(leaf)
                                    local ink=c.ink(leaf);if ink then combat[#combat+1]=ink end
                                end)
                            end
                            local function clear(leaf)
                                local v=c.ink(leaf)
                                if not v then return end
                                for _,z in ipairs(combat) do assert(not c.intersects(v,z),'buff ink over combat') end
                            end
                            local prev
                            for i=1,n do
                                local cell=k._buff_views[i]
                                local line=assert(c.ink(k._buff_views.timed[i][6]))
                                assert(g.count_in(cell.panel,'v'..i)>0 and g.visible(cell.timer))
                                assert(not prev or line[2]>prev[4] or line[2]==prev[2] and line[1]>prev[1],'buff order')
                                c.walk(cell.panel,clear);clear(k._buff_views.timed[i][6])
                                prev=line
                            end
                            local q={meter:x(),meter:y(),meter:right(),meter:bottom()}
                            for i=1,p.count do
                                local a=p[i]
                                if a.kind=='buffs' then
                                    local rect={a.left,a.top,a.right,a.bottom}
                                    assert(a.left>=0 and a.right<=p.w and not c.intersects(rect,q))
                                    for j=1,3 do assert(not c.intersects(rect,c.ink(k.hud.objectives._slot_prims[j].bg))) end
                                    for j=1,p.count do
                                        local z=p[j]
                                        local edge=z.kind=='caption' and z.top+28*(z.bottom-z.top)/52 or z.bottom
                                        assert(p.fixed_buffs and k._buff_views[1].timer:world_y()==initial)
                                        assert(j==i or not c.intersects(rect,{z.left,z.top,z.right,edge}),'buff over '..z.kind)
                                    end
                                end
                            end
                        end
                        check_all(false);u.drama:play_subtitle('long',5);c.step(.003,.16);check_all(true)
                        local built=_alloc_count();c.step(.06);check_all(true);assert(_alloc_count()==built)
                        u.toggle(false);c.step(.001);check_all(false)
                    """)

    def test_sight_anchors_survive_buffs_and_yield_to_only_the_obstructed_lane(self):
        display().execute(r'''
            series(5);tick(100.3)
            local d,b,m=current(),assert(kh._feed_banner_view),assert(kh._feed_medal_view)
            local bx,by=world(b.title);local mx,my=world(m.title);local dx,dy=world(d.track)
            local function anchors()
                close(world(b.title),bx);close(top(b.title),by);close(world(m.title),mx);close(top(m.title),my)
                close(world(d.track),dx);close(top(d.track),dy)
            end
            kh.settings.enable_buffs=true;kh.settings.buff_position_y=56
            for i=1,14 do kh:add_buff('a'..i,{texture='a'..i},10,nil,false,false,'v'..i) end
            caption.value='Two lines';caption.ink_w=1120;caption.height=820
            tick(100.4);anchors();local icon=assert(label('v5'))
            assert(top(icon)+icon.height<=by or top(icon)>my+m.h)
            -- A right-side interaction must move Impact, not the left pair.
            local root=element(0,0,1920,1080,safe.root)
            local text=element(dx-20,dy-40,320,84,root);text.value='Interagir';text.ink_w=300;text.ink_h=60
            root.kids.interact_text=text;hud._hud_interaction={_hud_panel=root}
            tick(100.5);assert(current()==d and top(d.track)~=dy)
            assert(top(d.gain)+d.gain.height<=dy-28 or top(d.total)>=dy+32)
            close(top(b.title),by);close(top(m.title),my)
            text.shown=false;tick(100.6);anchors();assert(violations==0)
        ''')

    def test_resize_tiny_surfaces_and_long_titles_never_cross_screen_edges(self):
        display().execute(r'''
            kh.settings.icon_size=40;kh.settings.circle_radius=291
            series(2);kh:add_kill(('Éclaireur '):rep(6),-1234567,false)
            for i,wh in ipairs({{90,72},{174,140},{320,180},{640,360},{1198,674},{3440,1440}}) do
                native.width,native.height=unpack(wh);tick(100+i*.08)
                local v=current();assert(v.counter.label=='×3' and v.total.label=='-1234559')
                for _,p in ipairs(leaves(nil,v.panel)) do
                    local x,y=world(p)
                    assert(p.width>=0 and p.height>=0 and x>=-.001 and y>=-.001 and
                        x+p.width<=native.width+.001 and y+p.height<=native.height+.001,
                        p.kind..' '..x..','..y..' '..p.width..'x'..p.height)
                end
            end
            assert(violations==0)
        ''')
