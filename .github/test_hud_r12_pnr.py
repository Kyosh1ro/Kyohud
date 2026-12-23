"""Standard escape: verify the two readable fields, transitions and original handoff."""
import json
from pathlib import Path
import unittest

from test_hud_alerts_presentation import _fresh_lua


ROOT = Path(__file__).resolve().parents[1]
SETUP = r'''
    H, RT, A, NV = managers.hud, kyohud.hud.runtime, kyohud.hud.alerts, kyohud.hud.native_visibility
    S, C, clock = managers.groupai:state(), H._hud_assault_corner, 1
    kyohud.settings.enable_alerts=true
    kyohud.settings.enable_assault=false
    function update(dt)
        clock=clock+dt; RT:update(H,clock,dt)
    end
    function feed(t, inside)
        S._point_of_no_return_timer=t; S._is_inside_point_of_no_return=inside
        H:feed_point_of_no_return_timer(t, inside)
    end
    function start(t, inside, id)
        S._point_of_no_return_timer=t; S._is_inside_point_of_no_return=inside
        S._point_of_no_return_id=91; S._point_of_no_return_tweak_id=id or 'noreturn'
        H:show_point_of_no_return_timer(id or 'noreturn'); feed(t,inside)
    end
    function held()
        local count=0
        for _,entry in ipairs(NV._entries) do if entry.owner=='alerts' then count=count+1 end end
        return count
    end
    function stock()
        assert(held()==0 and not (A._root_panel and A._root_panel:visible()),'duplicate')
        assert(_na.pnr_text:visible() and _na.pnr_timer:visible() and _na.icon_noreturnbox:visible())
        assert(_na.pnr_bg:visible() and not _na.pnr_rb:visible() and _na.pnr_third_party:visible())
    end
    function read(stamp, expected)
        local root=A._root_panel
        assert(root and root:visible() and root:alpha()==1 and root:parent()==RT._root_panel and RT._root_panel:visible())
        assert(A:blocks_assault(H) and held()==8 and not _na.pnr_text:visible() and not _na.pnr_timer:visible())
        local title, timer = root:child('pnr_title'),root:child('pnr_timer')
        assert(title:text()==expected, 'wrong action: '..title:text())
        assert(timer:text()==stamp and timer:text()==_na.pnr_timer:text(),timer:text()..' vs '..stamp)
        assert(title:x()+title:w()<timer:x() and timer:x()+timer:w()<=root:w())
        for _,p in ipairs({timer,title}) do
            local c=p:color(); local _,_,w,h=p:text_rect()
            assert(p:visible() and p:parent()==root and p:alpha()==1 and p:layer()==1)
            assert(c.a==1 and c.r==1 and c.g==1 and c.b==1,'text must stay white')
            assert(w>0 and w<=p:w()+.5 and h>0 and h<=p:h()+.5,'clipped text')
        end
        assert(timer:font_size()>title:font_size() and not root:child('pnr_status'))
        local bg=root:child('pnr_bg'):color()
        assert(bg.r<.65 and bg.r>.25 and bg.g<.2 and bg.b<.25,'dark red plate')
        local accent=root:child('pnr_accent')
        assert(accent and accent:visible() and accent:parent()==root and accent:w()>0,'missing accent')
        assert(accent:x()>=0 and accent:x()+accent:w()<title:x() and accent:h()==title:h())
        assert(accent:alpha()>=.24 and accent:alpha()<=1 and A:_verify_render())
        assert(_na.pnr_third_party:visible() and _na.noreturn_bg_box:visible())
        return accent:alpha()
    end
    RT:mount(H)
'''


def boot(lang='english'):
    vm, ok = _fresh_lua()
    assert ok
    original = json.loads((ROOT / 'loc' / (lang + '.json')).read_text(encoding='utf-8-sig'))
    vm.globals().catalog = vm.table_from(original)
    vm.execute('''local native=managers.localization.text
        function managers.localization:text(k,...) return catalog[k] or native(self,k,...) end''')
    vm.execute(SETUP)
    return vm


class PointOfNoReturn(unittest.TestCase):
    def test_inherited_visibility_and_source_loss_between_polls(self):
        for fault,repair in (
                ('parent:set_alpha(0)', 'assert(parent:alpha()==0);parent:set_alpha(1)'),
                ('parent:set_visible(false)', 'assert(not parent:visible());parent:set_visible(true)'),
                ('S._is_inside_point_of_no_return=nil', 'feed(9,false)'),
                ('S._point_of_no_return_timer=8', 'feed(9,false)'),
                ('timer.color=function() return Color(0,1,1,1) end', 'timer.color=old'),
                ('timer.text_rect=function() return 0,0,timer:w()+5,12 end', 'timer.text_rect=metrics'),
                ("parent._children['kyohud_alerts_panel']=nil", "parent._children['kyohud_alerts_panel']=root")):
            with self.subTest(fault=fault):
                vm=boot()
                vm.execute(r'''
                    start(9,false);update(.01);read('00:09','ESCAPE NOW!')
                    local root,timer,parent=A._root_panel,A._timer_prim,RT._root_panel
                    local old,metrics=timer.color,timer.text_rect
                    ''' + fault + r'''
                    update(.001);stock()
                    ''' + repair + r'''
                    update(.51);read('00:09','ESCAPE NOW!')
                    feed(8,true);update(.001);read('00:08','STAY IN THE ZONE')
                    assert(root==A._root_panel and timer==A._timer_prim)
                ''')

    def test_original_producer_sync_beeps_and_explicit_terminal_after_overshoot(self):
        from hud_notice_fixture import game_chunks
        chunks=game_chunks({
            'lib/managers/group_ai_states/groupaistatebase': '''GroupAIStateBase:_update_point_of_no_return
                GroupAIStateBase:sync_point_of_no_return_timer GroupAIStateBase:set_is_inside_point_of_no_return
                GroupAIStateBase:get_point_of_no_return_timer''',
            'lib/managers/hudmanagerpd2': 'HUDManager:flash_point_of_no_return_timer',
            'lib/managers/hud/hudassaultcorner': '''HUDAssaultCorner:feed_point_of_no_return_timer
                HUDAssaultCorner:flash_point_of_no_return_timer''',
        }, ())
        for server in (False,True):
            with self.subTest(server=server):
                vm=boot()
                vm.globals().server=server
                vm.execute('GroupAIStateBase=GroupAIState')
                for name,src in chunks:
                    vm.execute(src,name='@'+name)
                vm.execute(r'''
                    local inside,beeps,removals,sends,flashes=false,0,0,0,0
                    setup={has_queued_exec=function() return false end}
                    S._is_server=server;S._peers_inside_point_of_no_return={}
                    local shape={is_inside=function() return inside end}
                    S._point_of_no_return_areas={{_shapes={shape}}}
                    local actor={movement=function() return {m_pos=function() return {} end} end}
                    managers.criminals={local_character_name=function() return 'a' end,
                        character_unit_by_name=function() return actor end}
                    managers.network={get_local_peer_id_safe=function() return 1 end,
                        send_to_host=function(_,op,v) assert(op=='is_inside_point_of_no_return' and v==inside);sends=sends+1 end}
                    managers.mission={scripts=function() return {{element=function(_,id)
                        assert(id==91);return {_values={elements={}}} end}} end}
                    managers.platform={presence=function() return 'Idle' end}
                    H._sound_source={post_event=function(_,event)
                        assert(event=='last_10_seconds_beep');beeps=beeps+1 end}
                    function H:remove_updator(k) assert(k=='point_of_no_return');removals=removals+1 end
                    math.round=math.round or function(n) return math.floor(n+.5) end
                    math.lerp=math.lerp or function(x,y,t) return x+(y-x)*t end
                    tweak_data.hud_corner={noreturn_size=24}
                    function _na.pnr_timer:animate(fn)
                        flashes=flashes+1;local co=coroutine.create(fn);assert(coroutine.resume(co,self))
                        assert(coroutine.resume(co,.25));assert(coroutine.resume(co,.25));assert(coroutine.status(co)=='dead')
                    end
                    start(65.9,false);update(.01);read('01:05','ESCAPE NOW!')
                    S:sync_point_of_no_return_timer(3,81);update(.001);read('01:05','ESCAPE NOW!')
                    S:sync_point_of_no_return_timer(11,91);update(.001);read('00:11','ESCAPE NOW!')
                    assert(beeps==0 and flashes==1)
                    inside=true;S:_update_point_of_no_return(200,.2);update(.001);read('00:10','STAY IN THE ZONE')
                    assert(beeps==1 and flashes==2 and (server and S._peers_inside_point_of_no_return[1] or sends==1))
                    S:_update_point_of_no_return(201,0);update(.01);read('00:10','STAY IN THE ZONE')
                    inside=false;S:_update_point_of_no_return(202,11);update(.001)
                    assert(S._point_of_no_return_timer<0 and S._failed_point_of_no_return and removals==1)
                    assert(beeps==2 and flashes==3 and sends==(server and 0 or 2))
                    read('00:00','POINT OF NO RETURN');update(.51);read('00:00','POINT OF NO RETURN')
                    S._point_of_no_return_timer=-3;update(.001);stock()
                    H:hide_point_of_no_return_timer();update(.51);assert(not A:blocks_assault(H) and beeps==2)
                ''')

    def test_action_changes_without_timer_change_and_exact_seconds(self):
        for lang, outside, inside, ended in (
            ('french','ÉVACUEZ !','RESTEZ DANS LA ZONE','POINT DE NON-RETOUR'),
            ('english','ESCAPE NOW!','STAY IN THE ZONE','POINT OF NO RETURN'),
        ):
            with self.subTest(lang=lang):
                vm=boot(lang)
                vm.globals().escape,vm.globals().stay,vm.globals().ended=outside,inside,ended
                vm.execute(r'''
                    start(65.9,false);update(.01)
                    local t,n,root,p=A._timer_prim,A._title_prim,A._root_panel,_panel_id
                    for _,v in ipairs({{65.9,'01:05'},{60.9,'01:00'},{60,'01:00'},{59.9,'00:59'},
                            {31,'00:31'},{30,'00:30'},{29,'00:29'},{11,'00:11'},{10,'00:10'},
                            {9,'00:09'},{1,'00:01'},{.7,'00:00'},{0,'00:00'}}) do
                        for _,inside in ipairs({false,true,false,true,true}) do
                            feed(v[1],inside);update(.004)
                            read(v[2],v[1]==0 and ended or (inside and stay or escape))
                            assert(root==A._root_panel and t==A._timer_prim and n==A._title_prim and p==_panel_id)
                        end
                    end
                    local alpha=read('00:00',ended);update(17);assert(read('00:00',ended)==alpha)
                    H:hide_point_of_no_return_timer();stock();update(.001);stock()
                    assert(not A:blocks_assault(H))
                ''')

    def test_pulse_is_accent_only_bounded_and_not_a_second_clock(self):
        vm=boot()
        vm.execute(r'''
            start(31,false);update(.01)
            local root=A._root_panel; local accent=root:child('pnr_accent')
            assert(accent,'missing accent during standard alert')
            local calm=read('00:31','ESCAPE NOW!'); update(.24);assert(read('00:31','ESCAPE NOW!')==calm)
            local timer,title=A._timer_prim,A._title_prim
            local writes, releases, created = 0,0,_panel_id
            local release=A._release_native
            function A:_release_native(...) releases=releases+1;return release(self,...) end
            for _,p in ipairs({title,timer,A._pnr_bg,A._pnr_time_bg}) do
                for _,k in ipairs({'set_text','set_alpha','set_color','set_font_size','set_shape','set_visible','set_layer'}) do
                    local old=p[k];p[k]=function(...) writes=writes+1;return old(...) end
                end
            end
            local function cycle(time,stamp,period)
                feed(time,false);update(0);local low=read(stamp,'ESCAPE NOW!');writes=0
                local up,down=0,0;local prior=low;local high=low
                for i=1,36 do
                    feed(time,false);update(period/36)
                    local value=read(stamp,'ESCAPE NOW!')
                    if i==1 then assert(value>low,'frozen between polls') end
                    if value>prior then up=up+1 elseif value<prior then down=down+1 end
                    assert(A._root_panel==root and root:child('pnr_accent')==accent)
                    high=math.max(high,value);prior=value
                end
                assert(math.abs(prior-low)<.002 and up==18 and down==18,'wrong cycle or duplicated dt')
                assert(writes==0 and releases==0 and _panel_id==created,'animation rebuild or flash')
                update(period*.25);local paused=read(stamp,'ESCAPE NOW!');update(0)
                assert(read(stamp,'ESCAPE NOW!')==paused);update(period*3)
                assert(math.abs(read(stamp,'ESCAPE NOW!')-paused)<.002,'timer drift on jump')
                feed(time,true);update(.01);local safe=read(stamp,'STAY IN THE ZONE')
                update(.26);assert(read(stamp,'STAY IN THE ZONE')==safe)
                return high-low
            end
            local first=cycle(30,'00:30',1.5);local last=cycle(10,'00:10',1)
            assert(first>.15 and last>first and last<.76)
            feed(9,false);H:flash_point_of_no_return_timer(true);update(.05)
            assert(C._last_flash_beep==true);read('00:09','ESCAPE NOW!')
            feed(0,false);update(0);local off=read('00:00','POINT OF NO RETURN')
            update(.13);assert(read('00:00','POINT OF NO RETURN')==off)
        ''')

    def test_specials_stay_native_and_unknown_sources_cannot_carry_a_lease(self):
        vm=boot()
        vm.execute(r'''
            start(9,false);update(.01);assert(held()==8)
            local nd=C._noreturn_data
            local function lose(t,k,value)
                local prev=t[k];t[k]=value;update(.001);stock()
                t[k]=prev;update(.6);assert(held()==8)
            end
            lose(nd,'text_id','hud_assault_point_no_vlad_in')
            lose(nd,'icon_texture','unrelated');lose(nd,'icon_texture_rect',{0,0,24,24})
            lose(tweak_data.point_of_no_returns.noreturn,'text_id','other')
            lose(S,'_point_of_no_return_tweak_id','go_loud');lose(S,'_point_of_no_return_id',901)
            local source=managers.groupai.state
            lose(managers.groupai,'state',function() return nil end)
            lose(managers.groupai,'state',function() return {} end)
            lose(H,'_hud_assault_corner',setmetatable({},{__index=C}))
            for _,v in ipairs({0/0,math.huge,-.1,false}) do lose(S,'_point_of_no_return_timer',v) end
            lose(S,'_point_of_no_return_timer',nil)
            for _,id in ipairs({'rescue_vlad','go_loud','destroy_pipeline','reposition_locomotive','oil_rig_will_explode'}) do
                local text=id=='rescue_vlad' and 'hud_assault_point_no_vlad_in' or 'hud_assault_pnr_'..id:gsub('go_loud','goloud')..'_in'
                tweak_data.point_of_no_returns[id]={scale_box=true,text_id=text,texture=nd.icon_texture,texture_rect={0,0,32,32}}
                catalog[text]='SPECIFIC '..id
                start(9,false,id);update(.01);stock()
                assert(_na.pnr_text:text()==('SPECIFIC '..id):upper() and _na.pnr_timer:text()=='00:09')
                assert(A:blocks_assault(H));H:hide_point_of_no_return_timer()
            end
        ''')

    def test_real_render_loss_and_recovery_without_cached_label_or_timer(self):
        vm=boot()
        vm.execute(r'''
            start(65,false);update(.01);assert(held()==8)
            local root,t,l=A._root_panel,A._timer_prim,A._title_prim
            local write=t.set_text;t.set_text=function() end
            feed(9,true);update(.01);stock();assert(_na.pnr_timer:text()=='00:09')
            t.set_text=write;update(.6);read('00:09','STAY IN THE ZONE')
            local label=l.set_text;l.set_text=function() end;feed(9,false);update(.01);stock()
            l.set_text=label;update(.6);read('00:09','ESCAPE NOW!')
            local strip=root:child('pnr_accent');local old=strip.set_alpha
            strip.set_alpha=function() end;update(.21);stock()
            strip.set_alpha=old;update(.6);read('00:09','ESCAPE NOW!')
            root:set_alpha(0);update(.01);stock();root:set_alpha(1);update(.6)
            assert(A._timer_prim==t and A._title_prim==l);read('00:09','ESCAPE NOW!')
            kyohud.settings.enable_alerts=false;RT:refresh_settings(H);stock()
            feed(8,true);kyohud.settings.enable_alerts=true;RT:refresh_settings(H);read('00:08','STAY IN THE ZONE')
            RT:rebuild(H);read('00:08','STAY IN THE ZONE')
        ''')

    def test_both_languages_all_scales_wide_minutes_and_fallbacks(self):
        for lang in ('french','english'):
            vm=boot(lang)
            vm.globals().expected='RESTEZ DANS LA ZONE' if lang=='french' else 'STAY IN THE ZONE'
            vm.execute(r'''
                start(6099.9,true)
                for _,dim in ipairs({{1280,720},{1920,1080},{2560,1440},{3440,1440},{1280,720}}) do
                    for _,scale in ipairs({.95,1,1.05}) do
                        kyohud.settings.hud_scale=scale;_init_fp._w,_init_fp._h=unpack(dim)
                        RT:rebuild(H);update(.05);read('101:39',expected)
                    end
                end
                for _,bad in ipairs({'   ','ERROR: missing','LOC:missing','ky_hud_pnr_inside'}) do
                    catalog.ky_hud_pnr_inside=bad;RT:rebuild(H);update(.51);read('101:39','STAY IN THE ZONE')
                end
            ''')


if __name__ == '__main__':
    unittest.main()
