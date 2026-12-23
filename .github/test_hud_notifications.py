"""R7.1: portable presentation seams and optional unmodified game producers."""
import json
from pathlib import Path
import unittest

import test_hud_central_notices_native as central
import test_hud_challenge_popups_native as challenges
import hud_notice_fixture as fixture

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = 'lib/managers/hudmanagerpd2'
SCRIPT = 'lua/hud/notifications.lua'


def install(lua):
    lua.execute('''
        function Hooks:GetFunction(c,k) return c[k] end
        function Hooks:OverrideFunction(c,k,f) c[k]=f end
        if not HUDAssaultCorner then
            HUDAssaultCorner={}
            function HUDAssaultCorner:_popup_wave(text,color) self.original,self.original_color=text,color end
            function HUDAssaultCorner:_start_assault() self._assault=true end
            function HUDAssaultCorner:_end_assault() self._assault=false end
            function HUDAssaultCorner:should_display_waves() return true end
            function HUDAssaultCorner:get_completed_waves_string() return 'VAGUE 2/3' end
            function HUDAssaultCorner:wave_popup_string_start() return 'DÉBUT' end
            function HUDAssaultCorner:wave_popup_string_end() return 'FIN' end
        end
        local function wrap(c,k,f,pre)
            local old=c[k]; c[k]=function(...)
                if pre then f(...) end
                old(...)
                if not pre then f(...) end
            end
        end
        function Hooks:PostHook(c,k,id,f) wrap(c,k,f,false) end
        function Hooks:PreHook(c,k,id,f) wrap(c,k,f,true) end
    ''', name='@lib/managers/hud/hudassaultcorner.lua')
    lua.execute('''
        rt=kyohud.hud.runtime; root=assert(rt._root_panel)
    ''')
    paths = [h['script_path'] for h in json.loads((ROOT / 'mod.txt').read_text())['hooks']
             if h['hook_id'] == CONTEXT]
    assert paths.count(SCRIPT) == 1 and paths.index(SCRIPT) > paths.index('lua/hud/runtime.lua')
    for context in ('unknown', CONTEXT, CONTEXT):
        lua.globals().RequiredScript = context
        lua.execute((ROOT / SCRIPT).read_text(), name='@' + SCRIPT)
        if context == 'unknown':
            assert not lua.eval('kyohud.hud.notifications')


def portable():
    lua = central.boot(True, None, (1920, 1080), 1, None)
    lua.execute('''
        HUDPresenter={}
        function HUDPresenter:_animate_present_information(panel,p) self.stock=p end
        hud._hud_presenter=setmetatable({_bg_box=n.box,_hud_panel=s.player.panel},{__index=HUDPresenter})
        function announce(seconds)
            n.present:animate(function(panel)
                hud._hud_presenter:_animate_present_information(panel,{seconds=seconds,has_title=true,
                    done_cb=function() finished=(finished or 0)+1 end})
            end)
        end
    ''', name='@lib/managers/hud/hudpresenter.lua')
    install(lua)
    return lua


class Notifications(unittest.TestCase):
    def test_presentation_and_fallback(self):
        lua = portable()
        lua.execute('''
            announce(1); n.ticks(2)
            assert(notice_gui.count_in(root,n.body:text())==1 and not n.present:visible())
            assert(not finished); n.ticks(16); assert(finished==1 and not root:child('kyohud_announce'))
            kyohud.settings.enable_hud_foundation=false; announce(2)
            assert(hud._hud_presenter.stock.seconds==2 and not root:child('kyohud_announce'))
        ''')

    def test_game_fifo_and_hint(self):
        chunks = fixture.game_chunks(central.METHODS, central.FULL)
        lua = central.boot(True, chunks, (1280, 720), 1, None)
        for path, src in chunks:
            if path in ('lib/managers/hud/hudpresenter', 'lib/managers/hud/hudhint'):
                lua.execute(src, name='@' + path)
        install(lua)
        lua.execute('''
            n.action('gate'); n.action('done'); managers.hint:show_hint('press',-1); n.ticks(5)
            assert(not n.present:visible() and not n.hint:visible())
            assert(notice_gui.count_in(root,n.body:text())==1 and #n.sound==2)
            assert(notice_gui.count_in(root,'ACTIVEZ LE PANNEAU AVEC [F]')==1)
            hud:show_hint({text='Dallas',time=-1}); n.ticks(3)
            assert(notice_gui.count_in(root,'DALLAS')==1 and notice_gui.count_in(root,'ACTIVEZ LE PANNEAU AVEC [F]')==0)
            n.until_deferred(); assert(#n.sound==2); n.end_frame(); n.ticks(4)
            assert(#n.sound==3 and n.sound[3]=='done' and #n.voice==1)
            hud:stop_hint(); n.ticks(4); assert(not root:child('kyohud_hint'))
            n.ticks(42); assert(not n.msg_owner._presenting)
            hud:present_mid_text({text='Ransom',time=2}); n.ticks(3)
            assert(notice_gui.count_in(root,'RANSOM')==1 and not root:child('kyohud_announce'):child('title'))
        ''')

    def test_silent_detach_refusal_is_retried_without_adopting_another_panel(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute("""
            announce(5);n.ticks(2);local msg,edges=continuous()
            local old=target_panel;local real=old.remove
            old.remove=function() end
            target_panel=new_target('replacement');n.tick()
            assert(old:child(edge_name)==edges and not edges:visible())
            old.remove=real;n.tick();assert(continuous()==msg)
            assert(not old:child(edge_name),'abandoned owned sibling')
            local page=target_panel;local edge=page:child(edge_name)
            page.remove=function() end;n.ticks(45)
            assert(finished==1 and not edge:visible() and not root:child('kyohud_announce'))
            page.remove=real;n.tick();assert(not page:child(edge_name),'orphan after close')
            local foreign=page:panel({name=edge_name});foreign:set_alpha(.26)
            rt:destroy(hud);assert(page:child(edge_name)==foreign and foreign:alpha()==.26)
        """)

    def test_unreadable_title_or_body_yields_the_remaining_time(self):
        for fault in ('p:set_x(msg:w())', 'p:set_layer(0)',
                      'p.text_rect=function() return 0,0,p:w()+1,p:h() end',
                      'p.color=function() return Color(0,1,1,1) end',
                      'p.text_rect=function() return 0,0,0/0,15 end',
                      'p:set_color(Color(1,0,0,0))'):
            with self.subTest(fault=fault):
                lua = portable()
                fixture.notice_spaces(lua)
                lua.execute("""
                    announce(5);n.ticks(2);local msg,edges=continuous()
                    local p=assert(msg:child('body'))
                    """ + fault + """
                    n.tick();assert(not alive(edges) and not alive(msg),'bad ink accepted')
                    local handoff=hud._hud_presenter.stock
                    assert(handoff and handoff.seconds>0 and handoff.seconds<5 and not finished)
                """)

    def test_teardown_does_not_dispatch_queued_message(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute("""
            announce(5);n.ticks(2);continuous();rt:destroy(hud);rt:destroy(hud)
            notice_gui.advance(.25)
            assert(not target_panel:child(edge_name) and not finished,'stale completion callback')
        """)

    def test_announce_starts_in_phase_and_never_orphans_its_edges(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute("""
            announce(5);local m,e=continuous();local first=m:alpha()
            notice_gui.advance(.015);local msg,edges=continuous()
            assert(first<=msg:alpha() and msg==m and e==edges,'flashed before fade-in')
            rt:refresh_settings(hud);assert(continuous()==m)
            kyohud.settings.enable_hud_foundation=false;rt:refresh_settings(hud)
            assert(not target_panel:child(edge_name) and not alive(e))
            notice_gui.advance(.04);assert(hud._hud_presenter.stock.seconds<5 and not finished)
            rt:destroy(hud);rt:destroy(hud);assert(not target_panel:child(edge_name))
        """)

    def test_loss_and_destroy(self):
        lua = portable()
        lua.execute("""
            announce(5); n.ticks(2)
            local v=assert(root:child('kyohud_announce')); v:child('body'):set_visible(false)
            n.tick(); assert(hud._hud_presenter.stock and hud._hud_presenter.stock.seconds<5)
            assert(not root:child('kyohud_announce'))
            announce(4); n.tick(); assert(kyohud.hud.notifications.announce)
            rt:destroy(hud); assert(not kyohud.hud.notifications.announce)
        """)

    def test_game_help_roles(self):
        chunks = fixture.game_chunks(central.METHODS, central.FULL)
        lua = central.boot(True, chunks, (1920, 1080), 1, None)
        for path, src in chunks:
            if path == 'lib/managers/hud/hudhint':
                lua.execute(src, name='@' + path)
        install(lua)
        lua.execute('TradeManager={}')
        for path, src in fixture.game_chunks({
                'lib/managers/trademanager': 'TradeManager:sync_teammate_helped_hint',
                'lib/network/handlers/unitnetworkhandler': 'UnitNetworkHandler:sync_teammate_helped_hint'}, ()):
            lua.execute(src, name='@' + path)
        lua.execute("""
            managers.trade=TradeManager
            local function unit(name)
                return {base=function() return {nick_name=function() return name end} end}
            end
            local recipient,helper=unit('Dallas'),unit('Chains [AI]')
            function managers.criminals:local_character_name() return 'local' end
            local text=managers.localization.text
            function managers.localization:text(k,params)
                if params and params.HELPER then return k..' '..params.HELPER..' / '..params.TEAMMATE end
                return text(self,k,params)
            end
            local rpc=setmetatable({_gamestate_filter={any_ingame=true},_verify_gamestate=function() return true end,
                _verify_character_and_sender=function(u,sender) return u==recipient and sender=='host' end,
                _verify_character=function(u) return u==helper end},{__index=UnitNetworkHandler})
            for i,role in ipairs({'you_were','you','teammate'}) do
                function managers.criminals:character_unit_by_name() return ({recipient,helper,unit('Wolf')})[i] end
                for code,suffix in ipairs({'revived','helpedup','rescued'}) do
                    local id=role..'_'..suffix
                    managers.hint:_parse_hint({id=id,text_id=id})
                    if i==2 then managers.trade:sync_teammate_helped_hint(recipient,helper,code)
                    else rpc:sync_teammate_helped_hint(code,recipient,helper,'host') end
                    notice_gui.advance(.2)
                    assert(notice_gui.count_in(root,id:upper()..' CHAINS [AI] / DALLAS')==1)
                end
            end
        """)

    def test_wave_modes(self):
        lua = portable()
        lua.execute("""
            kyohud.settings.enable_assault=true
            corner=setmetatable({_hud_panel=s.player.panel,_wave_number=2,_max_waves=3},{__index=HUDAssaultCorner})
            hud._hud_assault_corner=corner
            mode='skirmish'; level='holdout'
            managers.job={current_level_data=function() return {group_ai_state=mode} end,
                current_level_id=function() return level end,current_level_wave_count=function() return 3 end}
            managers.skirmish={is_skirmish=function() return mode=='skirmish' end}
            corner:_popup_wave('HOLDOUT'); n.ticks(2)
            assert(not corner.original and notice_gui.count_in(root,'HOLDOUT')==1)
            local wave=assert(root:child('kyohud_wave'))
            assert(wave:x()>=460 and wave:right()<=1460 and wave:center_x()==960)
            -- This portable root is already in safe units (no screen offset).
            assert(math.abs(wave:center_y()/root:h()-.17)<.0001)
            assert(wave:bottom()<root:h()*.23)
            n.ticks(26); assert(not root:child('kyohud_wave'))
            mode='besiege'; corner:_popup_wave('OTHER'); assert(corner.original=='OTHER')
            corner:_start_assault(); corner:_end_assault(); assert(not root:child('kyohud_wave'))
            kyohud.hud.mission._root_panel=root:panel({name='test_mission',x=40,w=500,h=50})
            kyohud.hud.assault._root_panel=root:panel({name='test_assault',x=1300,w=500,h=50})
            mode='safehouse'; level='chill_combat'; corner:_start_assault(); n.ticks(3)
            local first=assert(root:child('kyohud_wave')); assert(notice_gui.count_in(first,'DÉBUT')==1)
            assert(first:x()>540 and first:right()<1300)
            corner:_start_assault(); assert(first==root:child('kyohud_wave'))
            corner:_end_assault(); n.ticks(3); assert(notice_gui.count_in(root,'FIN')==1)
            n.ticks(26); corner:_end_assault(); assert(not root:child('kyohud_wave'))
        """)

    def test_constant_alpha_loss_replacement_and_fallback(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute("""
            announce(5);n.ticks(2)
            local msg,edges=continuous();local body=msg:child('body')
            for _,name in ipairs({'left','right','both'}) do
                if name=='both' then target_panel:remove(edges) else edges:remove(edges:child(name)) end
                n.tick();local m,e=continuous();assert(m==msg and m:child('body')==body);edges=e
            end
            local next_parent=new_target('replacement');target_panel=next_parent
            n.tick();assert(continuous()==msg and not original_target:child(edge_name))
            target_panel=nil;n.tick();assert(partial()==msg and not next_parent:child(edge_name))
            target_panel=original_target;n.tick();assert(continuous()==msg)
            n.ticks(40);assert(finished==1 and not original_target:child(edge_name))
            assert(not hud._hud_presenter.stock and not root:child('kyohud_announce'))
        """)

    def test_only_qualified_clipped_paths_and_no_foreign_mutations(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute("""
            local link=new_target('intermediate',nil,-15,-9)
            target_panel=new_target('nested',link,-2,-1)
            target_panel:set_w(full:panel():w()+17);target_panel:set_h(full:panel():h()+10)
            local player=s.player.panel;local top=safe:panel()
            local via=top:panel({name='bridge',x=-5,y=-.25,w=top:w()+12,h=top:h()+1})
            top._children[player:name()]=nil;player._parent=via;via._children[player:name()]=player
            player:set_position(5,.25)
            announce(6);n.ticks(2);local msg,edges=continuous()
            link:set_w(link:w()-1);n.tick();assert(partial()==msg and not target_panel:child(edge_name))
            link:set_w(link:w()+1);n.tick();assert(continuous()==msg)
            local prev=target_panel;target_panel=new_target('unrelated',safe:panel());n.tick()
            assert(partial()==msg and not prev:child(edge_name) and not target_panel:child(edge_name))
            local other=original_target:panel({name=edge_name});other:set_alpha(.28)
            target_panel=original_target;n.tick();assert(partial()==msg)
            assert(original_target:child(edge_name)==other and other:alpha()==.28 and not next(other:children()))
            original_target:remove(other);n.tick();assert(continuous()==msg)
            local convert=managers.gui_data.convert_pos_float
            managers.gui_data.convert_pos_float=function() return 0/0,math.huge end;n.tick()
            assert(partial()==msg and not target_panel:child(edge_name))
            managers.gui_data.convert_pos_float=convert;n.tick();assert(continuous()==msg)
            target_panel:set_alpha(.6);n.tick();assert(partial()==msg and not target_panel:child(edge_name))
            target_panel:set_alpha(1);n.tick();assert(continuous()==msg)
            rt:destroy(hud);assert(not target_panel:child(edge_name))
        """)

    def test_no_single_and_double_margins_and_return_during_fade(self):
        lua = portable()
        fixture.notice_spaces(lua)
        lua.execute("""
            target_panel=nil;announce(1);notice_gui.advance(.03);local msg=partial();near(msg:alpha(),.25)
            target_panel=original_target;notice_gui.advance(.03);assert(continuous()==msg);near(msg:alpha(),.5)
            for _,x in ipairs({0,80,40,0}) do
                safe.mapping.x=x;notice_gui.advance(.1);assert(continuous()==msg)
            end
            full:panel():set_w(safe:panel():w());notice_gui.advance(.1);assert(continuous()==msg)
            full:panel():set_w(safe:panel():w()+80);safe.mapping.x=40
            for i=1,9 do notice_gui.advance(.1);assert(continuous()==msg) end
            assert(msg:alpha()<1);target_panel=nil;notice_gui.advance(.01);assert(partial()==msg)
            target_panel=original_target;notice_gui.advance(.01);assert(continuous()==msg and msg:alpha()<1)
            assert(not finished);notice_gui.advance(.2)
            assert(finished==1 and not target_panel:child(edge_name) and not root:child('kyohud_announce'))
        """)

    def test_full_bleed_preserves_safe_text(self):
        chunks = fixture.game_chunks(challenges.METHODS, challenges.FULL)
        for size in ((1920, 1080), (2560, 1080), (1280, 720)):
            with self.subTest(size=size):
                lua = challenges.boot(True, chunks, size, 1)
                for path, src in chunks:
                    if path == 'lib/managers/hud/hudpresenter':
                        lua.execute(src, name='@' + path)
                install(lua)
                lua.globals().screen_width = size[0]
                lua.execute("""
                    local full=hud:workspace('workspace')
                    local parent=full:panel():panel({name='full',w=full:panel():w(),h=full:panel():h()})
                    local script=hud.script
                    local key=assert(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2)
                    function hud:script(id,...)
                        if id==key then return {panel=parent} end
                        return script(self,id,...)
                    end
                    hud:present_mid_text({title='Objectif',text='Protégez',time=2}); a.steps(2)
                    local msg=assert(root:child('kyohud_announce'))
                    local e=math.min(root:w()/1280,root:h()/900)
                    local x=math.max(root:w()*.052,(root:w()-1440*e)/2)
                    assert(msg:child('body'):x()==x and msg:child('title'):x()==x)
                    assert(math.abs(msg:center_y()-root:h()*.326)<.01)
                    local edges=assert(parent:child('kyohud_notice_edges'))
                    local l,t=managers.gui_data:convert_pos_float(a.safe,full,msg:world_position())
                    local r,b=managers.gui_data:convert_pos_float(a.safe,full,msg:right(),msg:bottom())
                    assert(l>0 and r<parent:w() and edges:x()==0 and edges:right()==parent:w())
                    assert(math.abs(edges:y()-t)<.01 and math.abs(edges:bottom()-b)<.01)
                    assert(math.abs(edges:child('left'):right()-l)<.01 and edges:child('left'):x()==0)
                    assert(math.abs(edges:child('right'):x()-r)<.01 and edges:child('right'):right()==parent:w())
                    assert(math.abs(edges:w()*full.mapping.scale-screen_width)<.01)
                    a.steps(17); assert(edges:alpha()==msg:alpha() and edges:alpha()<1)
                    a.steps(6); assert(not parent:child('kyohud_notice_edges'))
                    hud:present_mid_text({text='Second'}); a.steps(2)
                    assert(parent:child('kyohud_notice_edges')); rt:destroy(hud)
                    assert(not parent:child('kyohud_notice_edges'))
                """)

    def test_game_challenge_fifo(self):
        chunks = fixture.game_chunks(challenges.METHODS, challenges.FULL)
        lua = challenges.boot(True, chunks, (1920, 1080), 1)
        for path, src in chunks:
            if path == 'lib/managers/hud/hudchallengenotification':
                lua.execute(src, name='@' + path)
        install(lua)
        lua.execute("""
            hud:custom_ingame_popup_text('Signal','Annonce brute','archive_icon')
            hud:achievement_milestone_popup('first'); a.steps(4)
            assert(a.obj._panel:name()=='kyohud_challenge' and a.count('ANNONCE BRUTE')==1)
            assert(a.opened==1 and #HudChallengeNotification.default_queue==2)
            a.steps(18); assert(a.opened==2 and a.closed==1)
            assert(a.count('3x Pièces')==1 and a.count('Masque')==1)
            a.steps(24); assert(a.closed==2 and not a.live and #HudChallengeNotification.default_queue==0)
        """)
