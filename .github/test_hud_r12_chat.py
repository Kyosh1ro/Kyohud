"""Desktop heist chat: use the game's receivers, layout, keyboard and clocks."""
import os
import unittest
from itertools import product

import test_hud_text_chat_native as stock
from test_hud_r12_overlay_options import populated_menu
from test_hud_r12_side_effects import dispatcher


def boot(size=(1920, 1080), scale=1, client=False, *, wide=True, before='', mod=True):
    methods = dict(stock.METHODS)
    methods[stock.PD2] += ' HUDManager:start_access_camera HUDManager:stop_access_camera'
    chunks = [(name, "assert(loadstring([===[" + src + "]===], '@" + name + ".lua'))()"
               if name == 'lib/managers/hud/hudchat' else src)
              for name, src in stock.fixture.game_chunks(methods, stock.FULL)]
    if mod:
        chunks.append(('blt', dispatcher() + """
            s.bind_hooks=function() end
            LogLevel={ERROR=1}; BLT={Log=function(_,lvl,msg) if msg:lower():find('chat') then error(msg) end end}
            original_layout=HUDChat._layout_output_panel
            -- Preserve attribution in the native-write detector under real BLT dispatch.
            for _,kind in ipairs({'PreHook','PostHook'}) do
                local install=Hooks[kind]
                Hooks[kind]=function(self,class,key,id,fn)
                    if class~=HUDChat then return install(self,class,key,id,fn) end
                    return install(self,class,key,id,function(...)
                        local old=s.writer; s.writer=id; fn(...); s.writer=old
                    end)
                end
            end
        """ + before))
    return stock.boot(mod, chunks, size, scale, client,
                      'kyohud.settings.enable_wide_chat=true' if wide else None)


def crowded_combat(vm, style, icon, n, *, objectives):
    g = vm.globals()
    g.style, g.icon, g.n, g.with_objectives = style, icon, n, objectives
    vm.execute("""
        local P=getmetatable(panel_double).__index
        function P:polyline(cfg)
            local stroke=self:rect(cfg)
            stroke._kind='polyline'; stroke:set_points(cfg.points)
            return stroke
        end
        function P:set_points(points) self.points={unpack(points)} end
        local kh,g=kyohud,notice_gui
        local a,o=kh.settings,kh.hud.objectives
        if with_objectives then
            -- The left flank must leave the mission and the two
            -- previous objective titles readable above chat.
            a.enable_mission=true; a.enable_objectives=true; a.objectives_visible_limit=3
            local current={id='loot',text='Prenez tous les sacs de diamants et retournez au fourgon'}
            managers.objectives={get_active_objectives=function() return {loot=current} end}
            r:refresh_settings(hud)
            o:_add_to_completion_history({id='card',text='Fouillez le bureau et trouvez la carte de sécurité'})
            o:_add_to_completion_history({id='vault',text='Déverrouillez le coffre avec la carte du directeur'})
            r:refresh_settings(hud)
        end
        a.killfeed_size=5; a.combat_style=style; a.icon_size=icon
        a.score_position_x=65; a.score_position_y=100
        for i=1,4 do c.combat_event() end
        for i=1,n do kh:add_buff('a'..(10+i),{texture='a'..i},60,nil,false,false,'v'..i) end
        if n==13 then kh._buffs.a11.label_text='HP+' end
        kh:_start_special_banner(s.time,{label='ALERT',multikill_style=true},false)
        kh:_start_medal_card(s.time,{label='AWARD',icon={texture='mark',rect={0,0,20,20}}},false)
        c.step(.25)
    """)


def dialogue_scene(size, scale, client):
    """Run chat, suspicion and interaction on the subtitle host's two native clocks."""
    from unittest.mock import patch
    import test_hud_r12_subtitles as subs
    from test_hud_r12_detection import bind_hold, interaction_sources

    scene = stock.fixture.scene
    methods = dict(stock.METHODS)
    methods[stock.HUD] = 'HUDManager:add_chatinput_changed_callback'
    methods['core/lib/utils/coremath'] = 'math.lerp'
    extra = stock.fixture.game_chunks(methods, [key for key in stock.FULL if key not in subs.native.FULL])
    chat = [(key, "assert(loadstring([===[" + src + "]===], '@" + key + ".lua'))()"
             if key == 'lib/managers/hud/hudchat' else src) for key, src in extra]

    def combined(hosts, chunks, *, before_mod, **kwargs):
        def configure(vm):
            before_mod(vm)
            g = vm.globals()
            g.first, g.message, g.long = stock.FIRST, stock.LOCAL, stock.LONG
            vm.execute("""
                InputUtils=CoreInput.InputUtils; over=CoreEvent.over; wait=CoreEvent.wait
                GuiDataManager=CoreGuiDataManager.GuiDataManager; CallbackEventHandler=CoreEvent.CallbackEventHandler
                managers.menu.active_menu=function() return false end
            """)
            g.c.setup(*size, client)

        i = hosts.index('subtitle_gui.lua')
        assert chunks[-1][0] == 'test/route'
        kwargs['fault'] = 'kyohud.settings.enable_wide_chat=true'
        return scene(hosts[:i] + ('text_chat_host.lua',) + hosts[i:], chunks[:-1] + chat + chunks[-1:],
                     before_mod=configure, **kwargs)

    route = dispatcher() + """
        s.bind_hooks=function() end
        -- This partial host has no unrelated perk writers.
        LogLevel={ERROR=1}; BLT={Log=function(_,level,msg)
            local m=msg:lower()
            if m:find('chat') or m:find('suspicion') or m:find('subtitle') or m:find('fadeworkspace')
                or m:find('show_text') or m:find('interaction_bar') then error(msg) end
        end}
    """ + interaction_sources()
    with patch.object(stock.fixture, 'scene', combined):
        vm = bind_hold(subs.dial_scene(size, scale, client=client, extra=route))
    vm.execute("""
        c.mount(); u.frame(.062,0); assert(kyohud.hud.chat.owner==c.chat)
        function c.step(dt,ad) u.frame(dt,ad or 0); setup:end_frame(s.time,dt) end
    """)
    return vm


FOOTER_CHECK = """
    function c.check_footer(measure)
        -- Only these predicates describe an observed loss. Let reader errors escape.
        local valid=true
        local function check(ok,reason)
            if not ok then
                assert(measure==true,reason)
                valid=false
            end
        end
        local kh,g=kyohud,notice_gui
        local crew,player=kh.hud.crew,kh.hud.player
        -- Individual card roots still return visible() when the group yields.
        check(g.visible(crew._root) and crew._render_verified and not crew._conflict,'crew lost')
        for i=1,3 do
            local card=crew._cards[i]
            check(g.visible(card.root) and c.ink(card._name_text) and c.ink(card._hp_bg),'hidden teammate '..i)
        end
        check(g.visible(player._root) and player._render_verified,'player lost')
        local score,p=kh._heist_score_view,kh._fixed_score
        local root=kh._combat_root
        local left=crew._root:world_x()+crew._root:w()
        local layout=kh.hud.layout.local_player(root:w(),root:h(),kh.settings.hud_scale)
        local right=math.min(player._root:world_x(),root:world_x()+layout.x-layout.downs_column)
        check(g.visible(score.panel) and score.top+score.height==root:h()-6,'score lost or displaced')
        check(math.abs(score.left+score.width/2-root:w()*.65)<.001,'horizontal anchor moved')
        local texts={}
        c.walk(score.panel,function(leaf)
            local b=c.ink(leaf); if not b then return end
            check(b[1]>left and b[3]<right,'score crosses an occupied footer')
            check(b[1]>=root:world_x()+p.left-.001 and b[3]<=root:world_x()+p.right+.001
                and b[2]>=root:world_y()+p.top-.001 and b[4]<=root:world_y()+p.bottom+.001,'unreserved score')
            if leaf._kind=='text' then
                local _,_,w,h=leaf:text_rect()
                check(w<=leaf:w()+.001 and h<=leaf:h()+.001,'clipped '..leaf:text())
                for _,prev in ipairs(texts) do check(not c.intersects(b,prev),'overlapping score text') end
                texts[#texts+1]=b
            end
        end)
        check(#texts==(kh.settings.show_best_streak==false and 2 or 4),'score text missing')
        check(not crew:_combat_conflict(),'pending crew fallback')
        return valid
    end
"""


def capture_scene(capture, *, dialogue=False):
    """Use named mod chunks, never relax the profiler's source checks."""
    from unittest.mock import patch
    from test_kyodebug_focus import load
    base = stock.fixture.downed
    read = base.read

    def named(p):
        src = read(p)
        if p.suffix == '.lua' and (base.ROOT / 'lua') in p.parents:
            return f"assert(loadstring([====[{src}]====],'@mods/kyodev/{p.relative_to(base.ROOT).as_posix()}'))()"
        return src

    with patch.object(base, 'read', named):
        vm = dialogue_scene((1920, 1080), 1.05, True) if dialogue else boot(wide=False)
    vm.execute("""
        -- Bypass just the fixture's draw counter so the observer
        -- sees the real producer, not an anonymous Python chunk.
        local key,render=debug.getupvalue(kyohud.render_killfeed,1)
        assert(key=='render' and debug.getinfo(render,'S').source=='@mods/kyodev/lua/ky_killfeed_render.lua')
        kyohud.render_killfeed=render
        lines={}; function log(x) lines[#lines+1]=x end
        clocks=0; os.clock=function() clocks=clocks+1; return clocks*.001 end
    """)
    if capture:
        load(vm, 'chat')
    return vm


class ChatMenu(unittest.TestCase):
    def test_wide_chat_requires_foundation_and_preserves_explicit_choices(self):
        vm = populated_menu()
        self.assertIs(vm.eval('kyohud.settings.enable_wide_chat'), False)
        vm.execute("""
            local item=assert(controls.ky_enable_wide_chat)
            assert(not item:enabled() and item:value()=='off')
            choose('ky_enable_hud_foundation','on')
            choose('ky_enable_wide_chat','on'); kyohud.Load()
            assert(kyohud.settings.enable_wide_chat==true)
            choose('ky_enable_wide_chat','off'); kyohud.Load()
            assert(kyohud.settings.enable_wide_chat==false)
            choose('ky_enable_wide_chat','on'); choose('ky_reset_defaults')
            assert(item:value()=='off' and not item:enabled() and kyohud.settings.enable_wide_chat==false)
        """)


@unittest.skipUnless(os.getenv('BLT28') and os.getenv('KYOHUD_PD2_LUA'), 'SuperBLT and PAYDAY 2 sources')
class WideChat(unittest.TestCase):
    def test_fewer_wrapped_rows_without_changing_draft_delivery_camera_or_fade(self):
        for size, scale, client in product(((1024, 768), (1920, 1080), (3440, 1440)), (.95, 1.05), (False, True)):
            with self.subTest(size=size, scale=scale, client=client):
                for steps in (stock.FOCUS, stock.FADE):
                    native, active = (boot(size, scale, client, mod=mod) for mod in (False, True))
                    for phase, action in steps:
                        states = []
                        for vm in (native, active):
                            vm.execute(action, name='@heist/' + phase)
                            states.append(dict(vm.globals().c.snapshot().items()))
                        old, now = states
                        self.assertEqual(native.eval('c.output():w()'), 300)
                        self.assertEqual(active.eval('c.output():w()'), 380)
                        active.execute("""
                            assert(c.chat._output_width==300 and c.chat._input_panel:w()==500)
                            assert(hud._hud_chat_access._panel:child('output_panel'):w()==300)
                            assert(c.output():child('scroll_panel'):w()==380 and c.output():right()<=c.chat._panel:w())
                            assert(Hooks:GetFunction(HUDChat,'_layout_output_panel')==original_layout)
                            assert(#c.foreign==0 and #s.mod_writes==0)
                            assert(notice_gui.count_in(notice_gui.combat(),'Patrouille')==1)
                        """)
                        if phase in ('peer_during_draft', 'both'):
                            self.assertLess(now['last_rows'], old['last_rows'])
                            self.assertLess(now['output_h'], old['output_h'])
                        for key in ('last_rows', 'last_h', 'output_h'):
                            now.pop(key); old.pop(key)
                        self.assertEqual(now, old, phase)

    def test_hot_switch_reflows_the_same_lines_and_preserves_a_connected_editor(self):
        vm = boot(wide=False)
        for phase, action in stock.FOCUS[:5]:
            vm.execute(action, name='@heist/' + phase)
        vm.execute("""
            local kh,o=kyohud,c.output()
            local r=kh.hud.runtime
            local edit=c.chat._input_panel:child('input_text')
            local original,icon=c.chat._lines[2][1],c.chat._lines[2][2]
            local snap=c.snapshot()
            assert(snap.draft==message and snap.keyboard and snap.last_rows==5 and o:w()==300)
            local function change(key,on,width,rows)
                kh.settings[key]=on; r:refresh_settings(hud)
                local state=c.snapshot()
                assert(c.output()==o and o:w()==width and state.last_rows==rows,'stale message layout')
                assert(c.chat._lines[2][1]==original and c.chat._lines[2][2]==icon)
                assert(state.history==snap.history and state.wire=='' and state.receivers==2)
                assert(state.draft==message and state.selection==snap.selection and state.keyboard and state.focus)
                assert(c.chat._input_panel:child('input_text')==edit and c.chat._input_panel:w()==500)
                assert(c.chat._output_width==300 and #c.foreign==0)
            end
            change('enable_wide_chat',true,380,4)
            local n=#c.native
            change('enable_wide_chat',true,380,4); assert(#c.native==n,'unnecessary relayout')
            change('enable_wide_chat',false,300,5)
            change('enable_wide_chat',true,380,4)
            change('enable_hud_foundation',false,300,5)
            change('enable_hud_foundation',true,380,4)
            c.key('enter'); c.step(.25); assert(not c.snapshot().keyboard and #c.wire==1)
        """)

    def test_off_and_foreign_writer_leave_every_native_call_alone(self):
        for before in ('', 'function HUDChat:_layout_output_panel(...) return original_layout(self,...) end'):
            with self.subTest(before=before):
                native, active = boot(mod=False), boot(wide=bool(before), before=before)
                for phase, action in stock.FOCUS:
                    for vm in (native, active):
                        vm.execute(action, name='@heist/' + phase)
                    self.assertEqual(dict(native.globals().c.snapshot()), dict(active.globals().c.snapshot()))
                self.assertEqual(list(native.globals().c.native.values()), list(active.globals().c.native.values()))
                active.execute('assert(#c.foreign==0 and #s.mod_writes==0)')

    def test_native_error_cannot_leak_the_width_or_replay_a_delivery(self):
        boot().execute("""
            c.receive(long); c.step(.25); assert(c.output():w()==380,'not active')
            local line=c.chat._lines[1][1]
            local text_rect,calls=line.text_rect,0
            line.text_rect=function() calls=calls+1; error('native metrics') end
            local ok,err=pcall(c.chat._layout_output_panel,c.chat)
            assert(not ok and tostring(err):find('native metrics') and calls==1)
            assert(c.chat._output_width==300 and #c.chat._lines==1)
            line.text_rect=text_rect; c.receive(first); c.step(.25)
            assert(c.output():w()==380 and #c.chat._lines==2 and #c.wire==0 and #c.foreign==0)
            c.snapshot()
        """)

    def test_scrolled_history_never_opens_a_blank_strip_on_widening(self):
        boot(wide=False).execute("""
            for i=1,5 do c.receive(long) end; c.step(.25)
            assert(managers.menu:toggle_chatinput()); c.step(.25); c.key('up'); c.step(.01)
            local out=c.output(); local scroll=out:child('scroll_panel')
            local top=scroll:top(); local before=c.snapshot()
            assert(before.down and before.up and scroll:bottom()>out:h())
            kyohud.settings.enable_wide_chat=true; kyohud.hud.runtime:refresh_settings(hud)
            assert(scroll:bottom()>=out:h(),'blank strip below the last message')
            assert(scroll:top()==top and c.snapshot().shown==before.shown,'moved the reader')
            c.receive('Fin'); c.step(.01); assert(scroll:top()==top and c.snapshot().down)
            c.key('esc'); c.step(.25)
            assert(out:w()==380 and scroll:bottom()==out:h() and #c.chat._lines==6)
            assert(c.snapshot().shown:find('Fin') and #c.foreign==0)
        """)

    def test_native_scrolling_camera_handoff_and_rebuilt_receiver(self):
        for client in (False, True):
            with self.subTest(client=client):
                native, active = (boot((1024, 768), client=client, mod=mod) for mod in (False, True))
                for action in ("for i=1,12 do c.receive(('Balise %02d'):format(i)) end; c.step(.25)",
                               'assert(managers.menu:toggle_chatinput()); c.step(.25)',
                               "c.key('up'); c.key('up'); c.step(.125)",
                               "c.key('down'); c.key('down'); c.step(.125)"):
                    for vm in (native, active):
                        vm.execute(action)
                    self.assertEqual(dict(native.globals().c.snapshot()), dict(active.globals().c.snapshot()))
                active.execute("""
                    local old=c.chat; local access=hud._hud_chat_access
                    local aux=access._panel:child('output_panel')
                    hud._hud_access_camera={start=function(self) self.active=true end,
                        stop=function(self) self.active=false end}
                    c.type_text('Brouillon'); hud:start_access_camera(); c.step(.25)
                    assert(hud._hud_chat==access and not old:input_focus() and not old._ws.keyboard)
                    c.receive(long); c.step(.25)
                    assert(aux:w()==300 and #access._lines==13 and access._lines[13][1]:number_of_lines()==5)
                    hud:stop_access_camera(); c.step(.125)
                    local t=c.snapshot(); assert(t.draft=='' and t.history==t.access_history and t.last_rows==4)
                    assert(c.output():w()==380 and t.receivers==2 and t.extra==0 and t.wire=='')
                    hud:_create_hud_chat(); c.chat=hud._hud_chat
                    assert(old~=c.chat and rawget(old,'_layout_output_panel')==nil)
                    c.receive(long); c.step(.125); t=c.snapshot()
                    assert(t.last_rows==4 and t.receivers==2 and #c.chat._lines==1 and #old._lines==13)
                    assert(t.history==t.access_history and #c.foreign==0 and #s.mod_writes==0)
                """)

    def test_long_history_and_draft_clear_all_five_cards_starting_on_a_short_tick(self):
        for size, style in product(((1024, 768), (1280, 1024), (1920, 1080), (3440, 1440)), (1, 2)):
            with self.subTest(size=size, style=style):
                vm=boot(size, .95 if style==1 else 1.05, client=style==1)
                vm.globals().style=style
                vm.execute("""
                    local kh,g=kyohud,notice_gui
                    kh.settings.combat_style=style; kh.settings.killfeed_size=5; kh.settings.killfeed_mode=1
                    kh.settings.score_position_x=65; kh.settings.score_position_y=100
                    for i=1,4 do c.combat_event() end; c.step(.25)
                    local row=kh._killfeed_row
                    local x,y,total=row.score:world_x(),row.panel:world_y(),kh._heist_score_total
                    local function view()
                        local a=c.snapshot()
                        assert(a.extra==0 and a.receivers==2 and #c.foreign==0)
                        assert(#kh._kills==5 and g.count_in(g.combat(),'Patrouille')==5)
                        assert(g.visible(kh._killfeed_row.score) and kh._killfeed_row.score:world_x()==x)
                        local score=kh._heist_score_view
                        assert(kh._fixed_score.bottom==kh._placement.h-(style==1 and 7 or 6))
                        assert(score.top+score.height==kh._placement.h-6 and g.visible(score.panel))
                        return a
                    end
                    assert(view().history=='')
                    for i=1,3 do c.receive(long) end; c.step(.001)
                    assert(view().output_alpha>0 and c.output():w()==380 and c.output():h()==210)
                    assert(kh._killfeed_row==row and row.panel:world_y()~=y)
                    c.step(.249); view(); assert(managers.menu:toggle_chatinput()); c.step(.001)
                    c.type_text(('prêt '):rep(9)); assert(view().draft==('prêt '):rep(9))
                    c.step(.249); c.key('up'); c.step(.001); assert(view().down)
                    c.key('esc'); c.step(.001); assert(view().input_alpha>0)
                    c.step(.25); assert(view().input_alpha==0 and kh._heist_score_total==total and #c.wire==0)
                    c.step(9.75); for i=1,5 do c.combat_event() end
                    c.step(.25); assert(view().output_alpha>0)
                    c.step(.75); assert(view().output_alpha==0 and kh._killfeed_row.panel:world_y()==y,'stale offset')
                    assert(managers.menu:toggle_chatinput()); c.step(.001); assert(view().output_alpha>0)
                """)

    def test_chat_does_not_move_dialogue_or_fixed_buffs(self):
        vm=dialogue_scene((1920,1080),1,True)
        crowded_combat(vm,1,32,6,objectives=True)
        vm.execute("""
            local k=kyohud
            c.step(.06);local prompt=mask();c.step(.001)
            local timer=k._buff_views[1].timer;local y=timer:world_y()
            u.drama:play_subtitle('long',5);c.step(.003,.16)
            local page=sm.__player.__previous_subtitle;local box=check(page:string())
            local function normal()
                local a=k._subtitle_bounds
                assert(a.t>bar():bottom() and a.b<y and timer:world_y()==y)
                assert(check(page:string())==box)
            end
            local top=box:world_y()
            normal();c.receive(long);c.step(.001);normal()
            assert(box:world_y()==top)
            assert(managers.menu:toggle_chatinput());c.step(.001);normal()
            assert(box:world_y()==top)
            c.key('esc');c.step(.25);c.step(9.75);c.step(1);normal()
            settings.enable_wide_chat=false;r:refresh_settings(hud);c.step(.06)
            assert(not k.hud.chat.owner);normal()
            c.receive(long);c.step(.001);normal();assert(box:world_y()==top)
            c.step(10);c.step(1);normal()
        """)

    def test_visible_chat_clears_the_current_dialogue_page_until_its_last_fade(self):
        for size, client in (((1920, 1080), True), ((3440, 1440), False), ((1024, 768), False)):
            with self.subTest(size=size, client=client):
                vm = dialogue_scene(size, 1.05, client)
                vm.execute("""
                    settings.enable_killfeed=false; settings.enable_buffs=false; c.step(6)
                    u.drama:play_subtitle('long',5); c.step(.003,.16)
                    local player=sm.__player; local page=player.__previous_subtitle; local text=page:string()
                    local panel=check(text); local x,y=panel:world_x(),panel:world_y()
                    local label=panel:child('caption'); local size=label:font_size(); local alpha=panel:alpha()
                    local function clear()
                        assert(check(text)==panel and sm.__player==player and player.__previous_subtitle==page)
                        assert(label:font_size()==size and panel:alpha()==alpha and panel:world_x()==x)
                        assert(panel:world_y()==y and y>u.ws:panel():h()*.5,'dialogue left its lower lane')
                        local ws,sa=u.ws,hud._saferect
                        local l=(ws.x+panel:world_x()*ws.scale-sa.x)/sa.scale
                        local t=(ws.y+panel:world_y()*ws.scale-sa.y)/sa.scale
                        local rect={l,t,l+panel:w()*ws.scale/sa.scale,t+panel:h()*ws.scale/sa.scale}
                        local bounds=assert(kyohud._subtitle_bounds)
                        assert(math.abs(bounds.t-t)<.01 and math.abs(bounds.b-rect[4])<.01,'stale projection')
                        local cx,cy=s.player.panel:w()/2,s.player.panel:h()/2
                        assert(not c.intersects(rect,{cx-64,cy-64,cx+64,cy+64}),'page over reticle')
                        for _,p in ipairs({c.output(),c.chat._input_panel}) do
                            local a,b=p:world_x(),p:world_y()
                            if notice_gui.visible(p) then
                                assert(not c.intersects(rect,{a,b,a+p:w(),b+p:h()}),'page over '..p:name())
                            end
                        end
                        return c.snapshot()
                    end
                    for i=1,3 do c.receive(long) end; c.step(.001)
                    assert(clear().output_alpha>0 and c.output():w()==380)
                    assert(managers.menu:toggle_chatinput()); c.step(.001); clear()
                    c.step(.249); c.type_text(('prêt '):rep(9)); c.step(.001)
                    assert(clear().draft==('prêt '):rep(9))
                    c.key('esc'); c.step(.001); assert(clear().input_alpha>0)
                    c.step(.25); assert(clear().input_alpha==0)
                    c.step(9.75); assert(clear().output_alpha>0)
                    c.step(1); assert(clear().output_alpha==0 and panel:world_y()==y,'page did not return')
                    settings.subtitle_offset=30; r:refresh_settings(hud); c.step(.001)
                    local custom=panel:world_y()
                    for i=1,3 do c.receive(long) end; c.step(.001)
                    assert(panel:world_y()==custom and custom>u.ws:panel():h()*.5,'custom page jumped')
                    assert(#c.foreign==0 and #c.wire==0 and #u.foreign==0)
                """)

    def test_pinned_score_measures_fractional_ink_and_reuses_it_until_the_opening_changes(self):
        vm = dialogue_scene((1920, 1080), 1, client=False)
        vm.execute(FOOTER_CHECK)
        vm.execute("""
            local kh=kyohud
            kh.settings.show_best_streak=false
            local P=getmetatable(panel_double).__index
            local natural=P.text_rect
            probes=0
            function P:text_rect()
                if self._kind=='text' and self:text()=='SCORE TOTAL' then
                    if not notice_gui.visible(self) then probes=probes+1 end
                    return 0,0,103.75,28.125
                end
                return natural(self)
            end
        """)
        crowded_combat(vm, 2, 32, 0, objectives=False)
        vm.execute("""
            local kh=kyohud
            local function stable()
                c.check_footer()
                local v=kh._heist_score_view
                local first,n=assert(v[1]),probes
                for i=1,3 do c.step(.06); c.check_footer() end
                assert(probes==n and first==v[1],'retained score rebuilt')
                return v.width,v.height
            end
            local w,h=stable()
            assert(probes>0)
            local s=kh.settings
            s.hud_scale=1.05; r:refresh_settings(hud); c.step(.55)
            stable()
            s.hud_scale=1; r:refresh_settings(hud); c.step(.55)
            local back_w,back_h=stable()
            assert(w==back_w and h==back_h and s.score_position_x==65 and s.score_position_y==100)
        """)

    def test_pinned_total_without_record_survives_an_opening_narrower_than_padding(self):
        # Saved scales between menu steps are valid. At these X anchors the
        # symmetric opening exists but cannot fit even the frame padding.
        for scale, anchor, style in ((1.01, 55, 1), (1.03, 56, 2)):
            with self.subTest(scale=scale, anchor=anchor, style=style):
                vm = dialogue_scene((1920, 1080), scale, client=style == 1)
                vm.execute(FOOTER_CHECK)
                crowded_combat(vm, style, 32, 0, objectives=False)
                vm.globals().anchor = anchor
                vm.execute("""
                    local k,g=kyohud,notice_gui
                    c.check_footer()
                    local crew=k.hud.crew._root
                    k.settings.score_position_x=anchor
                    k.settings.show_best_streak=false
                    c.step(.06)
                    local v=assert(k._heist_score_view)
                    assert(v.budget>=0 and v.budget<8 and v.best==false)
                    local first=assert(v[1])
                    c.step(.55)
                    assert(v==k._heist_score_view and first==v[1] and g.visible(v.panel))
                    assert(math.abs(v.left+v.width/2-v.w*anchor/100)<.001 and v.top+v.height==v.h-6)
                    assert(g.count_in(v.panel,'+25')==1 and g.count_in(v.panel,'SCORE TOTAL')==1)
                    k.settings.score_position_x=65
                    c.step(.06); c.step(.55); c.check_footer()
                    assert(k.hud.crew._root==crew and k.settings.show_best_streak==false)
                    k.settings.show_best_streak=true; c.step(.06); c.check_footer()
                """)

    def test_pinned_score_growth_keeps_three_teammates_visible_across_recovery_polls(self):
        from test_hud_r12_languages import LANGUAGES, catalog
        for scale, style, icon, n in ((1, 2, 32, 0), (1.05, 1, 40, 13), (1.05, 2, 40, 13)):
            with self.subTest(scale=scale, style=style):
                vm = dialogue_scene((1920, 1080), scale, client=style == 1)
                vm.execute(FOOTER_CHECK)
                vm.execute("""
                    local kh=kyohud
                    kh.settings.show_best_streak=false
                    local original=managers.localization.text
                    function managers.localization:text(key,...) return labels[key] or original(self,key,...) end
                    function growth(total,best)
                        local g=notice_gui
                        kh.settings.show_best_streak=best~=false
                        kh._heist_score_total,kh._heist_score_best_streak=total,best or 0
                        c.step(.06); c.check_footer()
                        local view=kh._heist_score_view
                        local function check()
                            local panel=view.panel
                            assert(g.count_in(panel,labels.ky_hud_score_total)==1)
                            assert(g.count_in(panel,total>0 and '+'..total or tostring(total))==1)
                            assert(g.count_in(panel,labels.ky_hud_score_best_short)==(best and 1 or 0))
                            if best then assert(g.count_in(panel,'+'..best)==1) end
                        end
                        check()
                        local first=assert(view[1]); local crew=kh.hud.crew._root
                        c.step(.55); c.check_footer(); check()
                        assert(kh._heist_score_view==view and view[1]==first and kh.hud.crew._root==crew)
                        assert(kh.settings.score_position_x==65 and kh.settings.score_position_y==100)
                    end
                """)
                vm.globals().labels = vm.table_from(catalog('russian'))
                vm.globals().kyohud.settings.language = LANGUAGES.index('russian') + 2
                crowded_combat(vm, style, icon, n, objectives=False)
                for language in LANGUAGES:
                    with self.subTest(language=language):
                        vm.globals().labels = vm.table_from(catalog(language))
                        vm.globals().kyohud.settings.language = LANGUAGES.index(language) + 2
                        vm.execute('growth(25,false); growth(123456,false); growth(-123456,987654); growth(25,false)')

    def test_long_total_and_record_leave_the_centered_cards_clear_of_chat_until_fade(self):
        from test_hud_r12_languages import LANGUAGES, catalog
        for style, tall in ((2, False), (1, True), (2, True)):
            with self.subTest(style=style, tall=tall):
                vm = dialogue_scene((1920, 1080), 1.05, client=style == 1)
                vm.globals().labels = vm.table_from(catalog('spanish'))
                vm.globals().kyohud.settings.killfeed_mode = 1
                vm.globals().kyohud.settings.language = LANGUAGES.index('spanish') + 2
                vm.globals().tall = tall
                vm.execute(FOOTER_CHECK)
                vm.execute("""
                    local loc,P=managers.localization,getmetatable(panel_double).__index
                    local original,natural=loc.text,P.text_rect
                    function loc:text(key,...) return labels[key] or original(self,key,...) end
                    kyohud.settings.show_best_streak=true
                    function P:text_rect()
                        if tall and self._kind=='text' then
                            local t=self:text()
                            if t==labels.ky_hud_score_total then return 0,0,133.7,18.75 end
                            if t==labels.ky_hud_score_best_short then return 0,0,91.25,17.625 end
                            if t=='-1234567' then return 0,0,103.1,26.35 end
                            if t=='+'..9876543 then return 0,0,82.2,21.5 end
                        end
                        return natural(self)
                    end
                """)
                crowded_combat(vm, style, 40, 13, objectives=True)
                vm.execute("""
                    local k,g=kyohud,notice_gui
                    local row,v,cell=k._killfeed_row,k._heist_score_view,k._buff_views[1].panel
                    local x,y=cell:world_x(),cell:world_y()
                    local left,top,height=row.score:world_x(),row.panel:world_y(),v.height
                    -- Keep the same combat surfaces through the native chat fade.
                    for _,kill in ipairs(k._kills) do kill.t_end=s.time+30 end
                    k._special_kill_banner.t_end=s.time+30; k._medal_card.t_end=s.time+30
                    local function verify()
                        c.check_footer()
                        assert(row==k._killfeed_row and row.score:world_x()==left)
                        assert(g.count_in(row.panel,'Patrouille')==5 and g.count_in(row.score,'+25')==1)
                        assert(g.count_in(g.combat(),'ALERT')>0 and g.count_in(g.combat(),'AWARD')>0)
                        assert(g.count_in(v.panel,labels.ky_hud_score_total)==1)
                        assert(g.count_in(v.panel,labels.ky_hud_score_best_short)==1)
                        if k._heist_score_total<0 then
                            assert(g.count_in(v.panel,'-1234567')==1 and g.count_in(v.panel,'+'..9876543)==1)
                        else assert(g.count_in(v.panel,'+25')==2) end
                        local f=k._fixed_score
                        c.walk(row.panel,function(leaf)
                            assert(not c.intersects(c.ink(leaf),{f.left,f.top,f.right,f.bottom}),'card over score')
                        end)
                        local state=c.snapshot(); assert(state.extra==0 and #c.wire==0)
                        return state
                    end
                    verify(); k._heist_score_total=-1234567; k._heist_score_best_streak=9876543
                    c.step(.06); verify(); local prompt=hold(); hud:set_interaction_bar_width(.2,3); c.step(.001)
                    for i=1,3 do c.receive(long) end; c.step(.001); verify()
                    assert(managers.menu:toggle_chatinput()); c.step(.25); c.type_text(('prêt '):rep(9))
                    c.step(.001); assert(verify().draft==('prêt '):rep(9))
                    hud:set_suspicion(.8); u.drama:play_subtitle('long',5); c.step(.003,.16); verify()
                    assert(g.visible(prompt) and g.visible(bar()) and k._subtitle_bounds)
                    c.step(.06); verify(); k._heist_score_total=25; k._heist_score_best_streak=25
                    c.step(.06); verify(); assert(v.height==height)
                    c.key('esc'); c.step(.25); hud:hide_interaction_bar(false); hud:remove_interact()
                    u.toggle(false); c.step(.06); verify(); c.step(9.75); assert(verify().output_alpha>0)
                    c.step(1); assert(verify().output_alpha==0 and row.panel:world_y()==top)
                    assert(cell==k._buff_views[1].panel and cell:world_x()==x and cell:world_y()==y)
                """)

    def test_full_history_keeps_the_timed_row_cards_and_notices_readable_together(self):
        from test_hud_r12_detection import bind_hold, interaction_sources
        configurations = (((1920, 1080), 1, 32, 6), ((1024, 768), 2, 40, 10),
                          ((1024, 768), 1, 40, 6), ((1280, 800), 1, 40, 13),
                          ((1920, 1080), 1, 40, 13), ((1920, 1080), 2, 32, 24),
                          ((1920, 1080), 1, 40, 24), ((3440, 1440), 2, 40, 50))
        modes = ((False, False, 3), (True, False, 3), (False, True, 3), (True, True, 3),
                 (False, True, 1), (True, True, 1))
        for (size, style, icon, n), (held, dialogue, lines), mode in product(configurations, modes, (1, 2)):
            with self.subTest(size=size, style=style, icon=icon, count=n, held=held, dialogue=dialogue,
                              lines=lines, mode=mode):
                if dialogue:
                    vm = dialogue_scene(size, 1.05, client=style == 1)
                else:
                    vm = boot(size, 1.05, client=style == 1, before=interaction_sources() if held else '')
                    if held:
                        vm.execute('settings=kyohud.settings; r=kyohud.hud.runtime')
                        bind_hold(vm)
                vm.globals().held, vm.globals().dialogue = held, dialogue
                vm.globals().lines = lines
                vm.globals().kyohud.settings.killfeed_mode = mode
                crowded_combat(vm, style, icon, n, objectives=held or dialogue)
                vm.execute(FOOTER_CHECK)
                vm.execute("""
                    local kh,g=kyohud,notice_gui
                    local o=kh.hud.objectives
                    local score,views=kh._heist_score_view,kh._buff_views
                    local dynamic=kh.settings.killfeed_mode==2
                    local row=assert(kh._dynamic_feed or kh._killfeed_row)
                    local total=n==50 and 44 or n
                    local first=views[1].panel
                    local x,y=first:world_x(),first:world_y()
                    local last=views[total].panel
                    local end_x,end_y=last:world_x(),last:world_y()
                    local page_check, page, box, meter = check
                    local function check()
                        c.check_footer()
                        local t=c.snapshot()
                        assert(t.extra==0 and t.receivers==2 and #c.foreign==0 and #c.wire==0)
                        assert(kh._heist_score_total==25)
                        if dynamic then
                            assert(row==kh._dynamic_feed and not kh._killfeed_row)
                            assert(g.count_in(row.panel,'Patrouille')==1 and g.count_in(row.panel,'+25')==1)
                            assert(g.count_in(row.panel,'×5')==1 and c.ink(row.fill))
                        else
                            assert(row==kh._killfeed_row and not kh._dynamic_feed)
                            assert(g.count_in(row.panel,'Patrouille')==5 and g.count_in(row.score,'+25')==1)
                        end
                        assert(g.count_in(g.combat(),'ALERT')>0 and g.count_in(g.combat(),'AWARD')>0)
                        assert(score==kh._heist_score_view and g.visible(score.panel))
                        assert(score.top+score.height==kh._placement.h-6 and views[1].panel==first)
                        assert(views[total].panel==last)
                        if n==13 then assert(g.count_in(first,'HP+')>0) end
                        if held or dialogue then
                            for i=1,3 do
                                local slot=assert(o._slot_prims[i]); local plate=assert(c.ink(slot.bg))
                                assert(c.ink(slot.text))
                                c.walk(g.combat(),function(leaf)
                                    assert(not c.intersects(c.ink(leaf),plate),leaf:name()..' over objective '..i)
                                end)
                            end
                        end
                        local prev
                        for i=1,total do
                            local cell=views[i]; local line=views.timed[i][6]
                            assert(g.count_in(cell.panel,'v'..i)>0 and g.visible(cell.timer))
                            local b=assert(c.ink(line)); local timer=c.ink(cell.timer)
                            assert(#line.points>1 and b[1]>=0 and b[3]<=kh._placement.w)
                            assert(timer[1]>=b[1] and timer[3]<=b[3] and timer[2]>b[2],'detached timer')
                            assert(not prev or b[2]>prev[4] or b[2]==prev[2] and b[1]>prev[1],'buff order')
                            prev=b
                        end
                        if n>total then assert(g.count_in(views[total+1].panel,'+'..(n-total))>0) end
                        local p=kh._placement
                        if page then
                            assert(page_check(page:string())==box and sm.__player.__previous_subtitle==page)
                            local a=assert(kh._subtitle_bounds); local sub={a.l,a.t,a.r,a.b}
                            assert(g.visible(meter) and meter:child('value'):text()=='80%','lost meter')
                            assert(not hud._hud_suspicion._suspicion_panel:visible())
                            assert(table.concat(sounds,',')=='hud_suspicion_start')
                            local m={meter:x(),meter:y(),meter:right(),meter:bottom()}
                            assert(not c.intersects(sub,m),'page over meter')
                            for i=1,3 do assert(not c.intersects(sub,c.ink(o._slot_prims[i].bg)),'page over objective') end
                            for i=1,p.count do
                                local q=p[i]; local b={q.left,q.top,q.right,q.bottom}
                                if q.kind=='buffs' then
                                    assert(q.top>a.t+28*(kh._subtitle_lane.b-kh._subtitle_lane.t)/52)
                                elseif q.kind~='caption' and q.kind~='chat' then
                                    assert(not c.intersects(sub,b),'page over '..q.kind)
                                end
                                assert(not c.intersects(m,b),'meter over '..q.kind)
                            end
                        end
                        for i=1,p.count do
                            local b=p[i]
                            if b.kind=='buffs' or b.kind=='cards' or b.kind=='banner' or b.kind=='medal' or b.kind=='impact' then
                                for j=1,p.count do
                                    local other=p[j]
                                    local allowed=b.kind=='buffs' and p.fixed_buffs
                                        and (other.kind=='chat' or other.kind=='caption')
                                    assert(i==j or allowed or not c.intersects({b.left,b.top,b.right,b.bottom},
                                        {other.left,other.top,other.right,other.bottom}),b.kind..' over '..other.kind)
                                end
                            end
                        end
                        return t
                    end
                    check()
                    if held then
                        local prompt=hold(); hud:set_interaction_bar_width(1,3); c.step(.001)
                        assert(g.visible(prompt) and g.visible(bar()) and not hud._hud_interaction._interact_circle)
                        check()
                    end
                    for i=1,lines do c.receive(long) end; c.step(.001); check()
                    assert(managers.menu:toggle_chatinput()); c.step(.001); check()
                    c.step(.249); c.type_text(('prêt '):rep(9)); assert(check().draft==('prêt '):rep(9))
                    if dialogue then
                        hud:set_suspicion(.8); c.step(.001)
                        u.drama:play_subtitle('long',5); c.step(.003,.16)
                        page=sm.__player.__previous_subtitle; box=page_check(page:string())
                        meter=assert(r._root_panel:child('kyohud_suspicion'))
                        check(); c.step(.06); check()
                    end
                    c.key('esc'); c.step(.001); check(); c.step(.25); check()
                    if held then
                        assert(g.visible(bar()) and not hud._hud_interaction._interact_circle)
                        hud:hide_interaction_bar(false); hud:remove_interact(); c.step(.001); check()
                        assert(not g.visible(bar()))
                    end
                    if dialogue then
                        page=nil; u.toggle(false); c.step(.001); check()
                        assert(not kh._subtitle_bounds and shown()=='')
                    end
                    c.step(9.75); assert(c.snapshot().output_alpha>0)
                    c.step(1); assert(c.snapshot().output_alpha==0)
                    c.check_footer()
                    assert(views[1].panel==first and first:world_x()==x and first:world_y()==y,'stale buff shift')
                    assert(views[total].panel==last and last:world_x()==end_x and last:world_y()==end_y,'stale last flank')
                """)

    def test_compact_stack_leaves_the_reading_clear_before_chat(self):
        vm = dialogue_scene((3440, 1440), 1.05, client=False)
        vm.globals().kyohud.settings.enable_suspicion = True
        vm.globals().kyohud.settings.circle_radius = 220
        crowded_combat(vm, 2, 40, 50, objectives=True)
        vm.execute("""
            u.drama:play_subtitle('long',5); c.step(.003,.16)
            hud:set_suspicion(.8); c.step(.001)
            local meter=assert(r._root_panel:child('kyohud_suspicion'))
            assert(not hud._hud_suspicion._eye_animation and notice_gui.visible(meter))
            assert(meter:child('value'):text()=='80%')
            local area={meter:x(),meter:y(),meter:right(),meter:bottom()}
            c.walk(notice_gui.combat(),function(leaf)
                assert(not c.intersects(c.ink(leaf),area),leaf:name()..' over reading')
            end)
            assert(table.concat(sounds,',')=='hud_suspicion_start')
        """)

    def test_chat_does_not_cover_or_take_over_an_animated_native_dial(self):
        cases = (((1920, 1080), 1, 40, 24, True), ((1280, 800), 1, 40, 13, True),
                 ((1920, 1080), 2, 32, 13, True), ((3440, 1440), 2, 40, 50, True),
                 ((1920, 1080), 1, 40, 13, False))
        for size, style, icon, n, meter in cases:
            with self.subTest(size=size, style=style, icon=icon, count=n, meter=meter):
                vm = dialogue_scene(size, 1.05, client=style == 1)
                vm.globals().kyohud.settings.enable_suspicion = meter
                vm.globals().kyohud.settings.killfeed_mode = 1
                # Keep the crowded high-medal case at its original radius.
                if style == 2 and n == 50:
                    vm.globals().kyohud.settings.circle_radius = 280
                crowded_combat(vm, style, icon, n, objectives=True)
                vm.execute("""
                    local kh,g=kyohud,notice_gui
                    local d=hud._hud_suspicion; local f=d._suspicion_panel
                    local left,right=f:child('suspicion_left'),f:child('suspicion_right')
                    local eye=d._misc_panel:child('hud_stealth_eye')
                    -- This order starts the original coroutine before chat clears
                    -- a lane. A later draw must neither steal it nor replay audio.
                    u.drama:play_subtitle('long',5); c.step(.003,.16)
                    local page=sm.__player.__previous_subtitle; local box=check(page:string())
                    local room = kh.settings.enable_suspicion
                    if room then
                        -- The fixed meter now fits even above the full row.
                        -- Start the native cycle with the module off, then enable
                        -- it mid-cycle: the stock animation must retain ownership.
                        local m=kh.hud.suspicion
                        assert(kh:suspicion_top(r._parent_panel,r._root_panel:w(),r._root_panel:h(),
                            m.max_width,m.max_height),'no room for hybrid meter')
                        kh.settings.enable_suspicion=false
                    end
                    hud:set_suspicion(.8); c.step(.001)
                    local animation=assert(d._eye_animation)
                    if room then
                        kh.settings.enable_suspicion=true; r:refresh_settings(hud)
                    end
                    local prompt=hold(); hud:set_interaction_bar_width(1,3); c.step(.001)
                    local function clear(value)
                        c.snapshot()
                        assert(g.visible(prompt) and g.visible(bar()) and not hud._hud_interaction._interact_circle)
                        assert(not g.visible(r._root_panel:child('kyohud_suspicion')) and not kh.hud.suspicion.active)
                        assert(d._eye_animation==animation and d._suspicion_value==value)
                        assert(table.concat(sounds,',')=='hud_suspicion_start')
                        assert(page==sm.__player.__previous_subtitle and check(page:string())==box)
                        local a=kh._subtitle_bounds; local sub={a.l,a.t,a.r,a.b}
                        local _,_,w,h=prompt:text_rect(); local x,y=prompt:center_x()-w/2,prompt:center_y()-h/2
                        local function protected(leaf)
                            local rect=assert(c.ink(leaf))
                            assert(not c.intersects({x,y,x+w,y+h},rect) and not c.intersects(sub,rect))
                            c.walk(g.combat(),function(q)
                                assert(not c.intersects(c.ink(q),rect),q:name()..' over '..leaf:name())
                            end)
                        end
                        protected(left); protected(right); protected(eye)
                        for i=1,3 do protected(kh.hud.objectives._slot_prims[i].bg) end
                        assert(g.count_in(kh._killfeed_row.panel,'Patrouille')==5)
                        assert(g.count_in(g.combat(),'ALERT')>0 and g.count_in(g.combat(),'AWARD')>0)
                        assert(g.count_in(kh._buff_views[1].panel,'v1')>0)
                    end
                    c.receive(long); c.step(.001); clear(.8)
                    c.receive(long); c.receive(long); c.step(.001); clear(.8)
                    assert(managers.menu:toggle_chatinput()); c.step(.25); clear(.8)
                    local l,r0=left:color().r,right:color().r
                    hud:set_suspicion(.42); c.step(.06); c.step(.06); clear(.42)
                    assert(left:color().r<l and right:color().r<r0)
                    c.key('esc'); c.step(.25); clear(.42)
                    hud:hide_interaction_bar(false); hud:remove_interact(); u.toggle(false); c.step(.001)
                    assert(d._eye_animation==animation and g.visible(f) and not g.visible(bar()))
                    -- The dial outlives the hold. Its outer rim still limits
                    -- the right-hand buff rows after the page disappears.
                    c.snapshot(); local protected_ring=assert(c.ink(right))
                    c.walk(g.combat(),function(leaf)
                        assert(not c.intersects(c.ink(leaf),protected_ring),'over native dial on release')
                    end)
                    c.step(.06); c.snapshot(); assert(d._eye_animation==animation)
                    hud:set_suspicion(false); for i=1,30 do c.step(.1) end
                    assert(not d._eye_animation and not g.visible(f))
                    c.step(9); assert(c.snapshot().output_alpha>0)
                    c.step(1); assert(c.snapshot().output_alpha==0)
                    if not kh.settings.enable_suspicion then
                        kh.settings.enable_suspicion=true; r:refresh_settings(hud)
                    end
                    hud:set_suspicion(.4); c.step(.02)
                    local q=r._root_panel:child('kyohud_suspicion')
                    assert(g.visible(q) and q:child('value'):text()=='40%' and not g.visible(f))
                    assert(table.concat(sounds,',')=='hud_suspicion_start,hud_suspicion_start')
                """)

    def test_failed_option_reflow_relinquishes_the_receiver_without_blocking_hud_teardown(self):
        for wide in (False, True):
            with self.subTest(wide=wide):
                vm = boot(wide=wide)
                vm.execute("""
                    local kh=kyohud; local rt,m=kh.hud.runtime,kh.hud.chat
                    c.receive(long); c.step(.25)
                    local line=c.chat._lines[1][1]; local metric=line.text_rect
                    local before=c.snapshot(); local wide=kh.settings.enable_wide_chat
                    assert(rt._mounted and (m.owner==c.chat)==wide)
                    local calls=0
                    line.text_rect=function() calls=calls+1; error('lost metric') end
                    if wide then kh.settings.enable_hud_foundation=false else kh.settings.enable_wide_chat=true end
                    local ok=pcall(rt.refresh_settings,rt,hud)
                    assert(calls>0 and ok,'optional chat reflow interrupted the HUD')
                    assert(not m.owner and not m.view and not m.output and not rawget(c.chat,'_layout_output_panel'))
                    assert(not wide or not rt._mounted,'stuck HUD')
                    line.text_rect=metric
                    c.receive(first); c.step(.125)
                    assert(c.chat._output_width==300 and c.output():w()==300 and #c.chat._lines==2)
                    assert(c.chat._lines[1][1]==line and c.snapshot().history:sub(1,#before.history)==before.history)
                    assert(#c.foreign==0 and #c.wire==0)
                    kh.settings.enable_hud_foundation=true; rt:refresh_settings(hud)
                    assert(m.owner==c.chat and c.output():w()==380 and c.snapshot().receivers==2)
                """)

    def test_chat_capture_tracks_the_live_page_and_meter_on_deferred_frames(self):
        import re
        from test_kyodebug_focus import perf

        states = []
        for capture in (False, True):
            vm = capture_scene(capture, dialogue=True)
            vm.execute(FOOTER_CHECK)
            vm.globals().kyohud.settings.killfeed_mode = 1
            crowded_combat(vm, 1, 40, 13, objectives=True)
            states.append(vm.execute("""
                local kh,g=kyohud,notice_gui
                local chat,subs,dial=kh.hud.chat,kh.hud.subtitles,kh.hud.suspicion
                local prompt=hold(); hud:set_interaction_bar_width(1,3); c.step(.001)
                for i=1,3 do c.receive(long) end; c.step(.001)
                assert(clocks==0 and #lines==0)
                local old={subs.step,subs.publish,kh.chat_caption_y,kh.suspicion_top,dial.paint,kh.ClassicOffset,chat.reserve}
                local crew,draw,measure=kh.hud.crew,kh.DrawHeistScoreWidget,kh.MeasureCombatInk
                local bounds,settle=crew.get_buff_exclusions,crew._settle_combat_layout
                assert(managers.menu:toggle_chatinput()); c.step(.25)
                c.type_text('Brouillon privé');hud:set_suspicion(.8); c.step(.001)
                u.drama:play_subtitle('long',5); c.step(.003,.16)
                local player=sm.__player; local page=player.__previous_subtitle; local box=check(page:string())
                local function snapshot()
                    local state=c.snapshot();local meter=r._root_panel:child('kyohud_suspicion')
                    assert(state.draft=='Brouillon privé' and state.keyboard and state.receivers==2 and #c.foreign==0)
                    assert(g.visible(prompt) and g.visible(bar()) and g.visible(meter) and meter:child('value'):text()=='80%')
                    assert(g.count_in(kh._killfeed_row.panel,'Patrouille')==5 and g.count_in(kh._buff_views[13].panel,'v13')>0)
                    assert(sm.__player==player and player.__previous_subtitle==page and check(page:string())==box)
                    assert(table.concat(sounds,',')=='hud_suspicion_start')
                    return table.concat({box:y(),meter:y(),kh._killfeed_row.panel:world_y(),kh._buff_views[13].timer:world_y()},':')
                end
                local start=snapshot();local stamp=kh._placement.t
                c.check_footer()
                for i=1,5 do c.step(.001);assert(kh._placement.t==stamp and snapshot()==start,'deferred') end
                c.step(.06);assert(kh._placement.t>stamp and snapshot()==start,'due')
                kh._heist_score_total=-123456; c.step(.06); c.check_footer()
                assert(g.count_in(kh._heist_score_view.panel,'-123456')==1)
                local first=kh._heist_score_view[1]; c.step(.55); c.check_footer()
                assert(first==kh._heist_score_view[1])
                c.key('esc');c.step(.25);hud:hide_interaction_bar(false);hud:remove_interact();c.step(.001)
                assert(not g.visible(bar()) and check(page:string())==box)
                u.toggle(false);c.step(.001)
                assert(shown()=='' and #c.wire==0 and not kh._subtitle_bounds)
                c.step(21,6); assert(old[7]==chat.reserve)
                assert(kh.DrawHeistScoreWidget==draw and kh.MeasureCombatInk==measure)
                assert(crew.get_buff_exclusions==bounds and crew._settle_combat_layout==settle)
                assert(old[1]==subs.step and old[2]==subs.publish and old[3]==kh.chat_caption_y)
                assert(old[4]==kh.suspicion_top and old[5]==dial.paint and old[6]==kh.ClassicOffset)
                local stop=clocks;c.step(.06);assert(clocks==stop)
                return start
            """))
            report = perf(vm)
            if not capture:
                self.assertEqual(report, '')
        self.assertEqual(states[0], states[1])
        self.assertEqual(report.count('PERF SUMMARY'), 1)
        self.assertIn('triggers=chat stop=elapsed', report)
        phases = {name: int(n) for name, n in re.findall(r'phase=(\w+) n=(\d+)', report)}
        for name in ('chat_dialogue', 'subtitle_page', 'subtitle_layout', 'subtitle_lane', 'chat_caption', 'subtitle_step', 'suspicion_paint', 'suspicion_place',
                     'chat_reserve', 'combat_offset', 'killfeed', 'score_draw', 'score_ink', 'crew_bounds', 'crew_conflict', 'buff_clearance'):
            self.assertGreater(phases.get(name, 0), 0, name)
        self.assertIn('crew_settle', phases)
        self.assertEqual(phases['crew_settle'], 0)
        # The five short updates still check the page and follow suspicion.
        self.assertGreaterEqual(phases['chat_caption'], 7)
        self.assertGreaterEqual(phases['suspicion_place'], 7)
        self.assertLessEqual(len(report.splitlines()), 50)
        for private in (stock.LONG, 'Brouillon privé', 'Patrouille', 'Éclaireur'):
            self.assertNotIn(private, report)

    def test_chat_capture_observes_layout_and_short_frames_without_reading_messages(self):
        from test_kyodebug_focus import perf
        states = []
        for capture in (False, True):
            vm = capture_scene(capture)
            vm.execute("""
                local kh=kyohud; local m=kh.hud.chat
                kh.settings.killfeed_mode=1  -- measure the horizontal row intro
                c.step(25); assert(managers.menu:toggle_chatinput()); c.step(.25); c.key('esc'); c.step(.25)
                kh.settings.enable_wide_chat=true; kh.hud.runtime:refresh_settings(hud)
                assert(m.owner==c.chat); c.receive(first); c.step(.25); hud:set_chat_focus(false)
                assert(clocks==0 and #lines==0 and c.output():w()==380)
                saved={m.layout,m.reserve,m.refresh,m.release,kh.render_killfeed,kh.animate_killfeed,kh.RequestFeedLayout}
                assert(managers.menu:toggle_chatinput()); c.step(.001)
                c.type_text('Confidentiel'); c.receive(long); c.step(.001)
                c.combat_event(); c.step(.06); c.step(.001); c.step(.125)
                local t=c.snapshot(); assert(t.draft=='Confidentiel' and t.last_rows==4 and t.receivers==2)
                assert(t.keyboard and #c.foreign==0 and #c.wire==0 and t.extra==0)
            """)
            states.append(dict(vm.globals().c.snapshot()))
            vm.execute("""
                local kh=kyohud; local m=kh.hud.chat
                c.key('enter'); c.step(.25); assert(#c.wire==1)
                kh.hud.runtime:refresh_settings(hud); c.step(21)
                assert(saved[1]==m.layout and saved[2]==m.reserve and saved[3]==m.refresh and saved[4]==m.release)
                assert(saved[5]==kh.render_killfeed and saved[6]==kh.animate_killfeed and saved[7]==kh.RequestFeedLayout)
                local stop=clocks
                assert(managers.menu:toggle_chatinput()); c.step(.25); c.receive(first); c.step(.125)
                c.key('esc'); c.step(.25); assert(clocks==stop and #c.wire==1)
            """)
            states.append(dict(vm.globals().c.snapshot()))
            if not capture:
                self.assertEqual(perf(vm), '')
        self.assertEqual(states[:2], states[2:])
        report = perf(vm)
        self.assertEqual(report.count('PERF SUMMARY'), 1)
        self.assertIn('trigger=chat', report)
        self.assertIn('stop=elapsed', report)
        for phase in ('chat_layout', 'chat_reserve', 'chat_refresh', 'feed_request', 'killfeed', 'feed_motion'):
            self.assertRegex(report, 'phase=' + phase + r' n=[1-9]')
        for value in (stock.FIRST, stock.LONG, 'Confidentiel', 'Éclaireur'):
            self.assertNotIn(value, report)
