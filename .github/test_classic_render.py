"""Classic HUD: run the real manifest and inspect the resulting owned tree."""
import json
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime

from test_buff_order_aggregates import LUA_STUBS


ROOT = Path(__file__).resolve().parents[1]

# The shared stubs omit RGB. A colorless double aliases every gradient cache key.
COLORS = r"""
local color={};color.__index=color
local function rgba(r,g,b,a)return setmetatable({r=r,g=g,b=b,a=a or 1},color) end
function color:with_alpha(a)return rgba(self.r,self.g,self.b,a) end
Color=setmetatable({white=rgba(1,1,1),black=rgba(0,0,0),red=rgba(1,0,0)}, {__call=function(_,r,g,b,a)if a then return rgba(g,b,a,r)end;return rgba(r,g,b)end})
"""

PANELS = r"""
kh, hooks = kyohud, Hooks.callbacks
assert(kh == Kyosh1roHUD and hooks.KH_InitHUD and hooks.KH_UpdateHUD)
clock = 100
local timer = {time=function() return clock end}
TimerManager.game = function() return timer end
Application.time = function() return clock + 900 end
PlayerBase = {PLAYER_INFO_HUD_PD2=1, PLAYER_INFO_HUD_FULLSCREEN_PD2=2}
tweak_data.menu = {}
kh.settings = {enable_buffs=true, enable_killfeed=true, opacity=.9, icon_size=32}
game_state_machine = {last_queued_state_name=function() return 'menu_main' end}
function alive(p) return p and not p.dead end
local node = {}
node.__index = node
function node:w() assert(alive(self)); return self.width end
function node:h() assert(alive(self)); return self.height end
function node:child(name)
    assert(alive(self))
    for _, child in ipairs(self.kids) do if child.name==name then return child end end
end
function retire(p)
    assert(alive(p) and not p.foreign)
    p.dead=true
    for _, k in ipairs(p.kids) do retire(k) end
end
function node:remove(p)
    assert(alive(self) and alive(p) and p.parent==self)
    if p.foreign then violations=violations+1; error('foreign remove') end
    for i, k in ipairs(self.kids) do
        if p==k then table.remove(self.kids,i); retire(p); return end
    end
    error('wrong parent')
end
function node:clear()
    if self.foreign then violations=violations+1; error('foreign clear') end
    assert(alive(self)); clears=clears+1
    for _, k in ipairs(self.kids) do retire(k) end
    self.kids={}
end
function node:set_position(x,y) assert(alive(self)); self.x,self.y=x,y end
function node:set_alpha(v) assert(alive(self)); self.alpha=v; setters=setters+1 end
function node:set_color(v) assert(alive(self)); self.color=v; setters=setters+1 end
function node:set_rotation(v) assert(alive(self)); self.rotation=v; setters=setters+1 end
function node:set_text(v) assert(alive(self)); self.label=v; setters=setters+1 end
function node:text_rect() return 0,0,#self.label*7,16 end
for _, kind in ipairs({'panel','text','bitmap','rect','gradient','polygon','polyline'}) do
    node[kind]=function(self,p)
        if self.foreign and kind~='panel' then violations=violations+1 end
        assert(alive(self) and self.kind=='panel' and (not self.foreign or kind=='panel'))
        if kind=='panel' and reject and reject(p.name) then return nil end
        if kind~='panel' then builds=builds+1 end
        local child=setmetatable({kind=kind,kids={},parent=self,name=p.name,label=p.text,
            x=p.x or 0,y=p.y or 0,width=p.w or self.width,height=p.h or self.height,
            alpha=p.alpha or 1,color=p.color,texture=p.texture,rotation=p.rotation,
            rect=p.texture_rect,layer=p.layer,font=p.font,font_size=p.font_size,
            gradient_points=p.gradient_points,triangles=p.triangles},node)
        if p.points then child.points={unpack(p.points)} end
        self.kids[#self.kids+1]=child
        return child
    end
end
function host()
    return setmetatable({kind='panel',kids={},width=1280,height=720,foreign=true},node)
end
function leaves(kind,root,out)
    root,out=root or native,out or {}
    for _,p in ipairs(root.kids) do
        assert(alive(p))
        if p.kind=='panel' then leaves(kind,p,out)
        elseif not kind or p.kind==kind then out[#out+1]=p end
    end
    return out
end
function label(s)
    for _,p in ipairs(leaves('text')) do if p.label==s then return p end end
end
native, hud = host(), {}
function hud:script(id) if id==1 then return {panel=native} end end
managers.hud=hud
function reset_counts() draws,clears,builds,setters,layouts=0,0,0,0,0 end
violations=0; reset_counts()
local draw,layout=kh.draw,kh.compute_buff_row_layout
function kh:draw() draws=draws+1; return draw(self) end
function kh.compute_buff_row_layout(...) layouts=layouts+1; return layout(...) end
function init() hooks.KH_InitHUD(hud); assert(kh._gameinfo_bridge_active) end
function tick(t,dt) clock=t; hooks.KH_UpdateHUD(hud,t,dt or .05) end
function sequence() for i=1,120 do tick(100+i/60,1/60) end end
"""


def runtime():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = ROOT.as_posix() + '/'
    lua.execute(LUA_STUBS)
    lua.execute(COLORS)
    lua.globals().RequiredScript = 'lib/managers/hudmanagerpd2'
    for entry in json.loads((ROOT / 'mod.txt').read_bytes())['hooks']:
        if entry['hook_id'] == lua.globals().RequiredScript:
            lua.eval('dofile')((ROOT / entry['script_path']).as_posix())
    lua.execute(PANELS)
    return lua


def combat(fault=''):
    from test_hud_r12_marks import install
    vm = runtime()
    install(vm, fault)
    vm.execute(r"""
        local mt=getmetatable(native)
        local make=mt.bitmap
        local configs={}
        local polygon=mt.polygon
        attempted,bitmap_attempts=0,0
        function mt:polygon(o) attempted=attempted+1;return polygon(self,o) end
        function mt:bitmap(o)
            if o.texture~=target then return make(self,o) end
            bitmap_attempts=bitmap_attempts+1
            assert(not configs[o]); configs[o]=true
            if fault=='factory' then error('refused') end
            if fault=='nil' then return end
            local p=make(self,o)
            function p:texture_name() return fault=='binding' and 'wrong' or self.texture end
            function p:texture_width() return fault=='size' and 128 or 512 end
            function p:texture_height() return 256 end
            function p:texture_rect() return unpack(self.rect) end
            assert(p.rect[1]>=0 and p.rect[2]>=0 and p.rect[1]+p.rect[3]<=512 and p.rect[2]+p.rect[4]<=256)
            return p
        end
        function marks(root)
            assert(attempted==0,'procedural combat mark')
            local out={}
            for _,p in ipairs(leaves('bitmap',root)) do
                if p.texture==target then out[#out+1]=p end
            end
            return out
        end
    """)
    return vm


class ClassicRenderTests(unittest.TestCase):
    def test_autonomous_recovery_and_straight_fallback_for_each_binding_fault(self):
        for fault in ('', 'missing', 'db', 'factory', 'nil', 'binding', 'size'):
            with self.subTest(fault=fault):
                combat(fault).execute(r"""
                    kh.settings.combat_style=2
                    kh.settings.killfeed_size=5
                    init()
                    for i=1,3 do kh:add_kill('Guard'..i,5,true) end
                    tick(100.2)
                    assert(not RT._mounted and not kh.settings.enable_hud_foundation)
                    local view=kh._heist_score_view
                    local row=kh._killfeed_row
                    local banner=kh._feed_banner_view
                    assert(view and row and banner and row.count==3 and label('Guard1') and label('+15'))
                    if fault=='' then
                        assert(#marks(view.panel)==3 and #marks(row.panel)==7 and #marks(banner.panel)==15)
                        local a,b=0,0
                        for _,q in ipairs(marks(banner.panel)) do
                            if q.rect[2]==114 or q.rect[2]==170 then
                                if q.x<banner.title.x then assert(q.rect[1]==380);a=a+1
                                else assert(q.rect[1]==416);b=b+1 end
                            end
                        end
                        assert(a==6 and b==6)
                        local first=marks(view.panel)[1]
                        local card=marks(row.panel)[2]
                        local arrow=marks(banner.panel)[4]
                        first.texture_width=function() return 0 end
                        card.texture='foreign'
                        arrow.texture_height=function() return 1 end
                        tick(100.3)
                        assert(not alive(first) and not alive(arrow) and not alive(card))
                        assert(#marks(view.panel)==3 and #marks(kh._killfeed_row.panel)==7)
                        assert(#marks(kh._feed_banner_view.panel)==15)
                    else
                        assert(#marks()==0 and #leaves('polygon')==0)
                        assert(#leaves('rect',view.panel)>=3 and #leaves('rect',row.panel)>=7)
                        assert(#leaves('rect',banner.panel)>=15 and banner.title.label~='')
                    end
                    local before=queries
                    reset_counts();tick(100.4);tick(100.5)
                    assert(queries==before and builds==0 and violations==0)
                    assert(kh._heist_score_total==15 and label('Guard1') and label('+15'))
                """)

    def test_flat_host_without_remove_clears_its_surface_on_rebind(self):
        runtime().execute(r"""
            local make=native.panel; native.child=function() end; native.remove=false
            function native:panel(p)
                local surface=make(self,p); surface.panel=false; return surface
            end
            init(); kh:add_kill('Guard',25,true); tick(100)
            local old=native; native=host(); tick(100.1)
            assert(#leaves(nil,old)==0 and label('Guard') and kh._combat_root and violations==0)
        """)

    def test_returning_an_unrelated_indexed_panel_never_confers_ownership(self):
        runtime().execute(r"""
            local other=native:panel({name='other'})
            other.foreign=true
            native.panel=function() return other end
            assert(not kh:ensure_panel(true) and not kh._panel and not kh._combat_root)
            assert(#other.kids==0 and violations==0)
        """)

    def test_transient_and_slot_refuse_unrelated_handles(self):
        runtime().execute(r"""
            init(); local root=kh._combat_root
            local other=root:panel({name='other'}); other.foreign=true
            root.panel=function() return other end
            kh:add_buff('a',{texture='a'},nil,nil,true,false,'new')
            kh:_record_heist_score(8); tick(100)
            assert(#other.kids==0 and violations==0 and label('new').parent==kh._panel)
            assert(label('+8').parent==kh._panel and #leaves()==15)
            root.panel=nil; tick(100.1)
            assert(#other.kids==0 and #leaves(nil,kh._panel)==0 and #leaves()==15)
        """)

    def test_mid_build_failure_leaves_one_complete_copy_then_recovers(self):
        runtime().execute(r"""
            init(); local root=kh._combat_root; local create=root.panel
            function root:panel(params)
                local child=create(self,params)
                child.bitmap=function() error('bitmap refused') end
                child.text=function() return nil end
                return child
            end
            kh:add_buff('a',{texture='a'},nil,nil,true,false,'new'); kh:_record_heist_score(8)
            tick(100); assert(#leaves()==15 and #leaves(nil,kh._panel)==15 and #root.kids==1)
            root.panel=nil; tick(100.1)
            assert(label('new') and label('+8') and #leaves()==15 and #leaves(nil,kh._panel)==0)
        """)

    def test_tab_visibility_contract_preserves_score_buffs_and_live_cards(self):
        for retained in (True, False):
            with self.subTest(retained=retained):
                vm = runtime()
                vm.globals().retained = retained
                vm.execute("""
                    if not retained then getmetatable(native).set_position=nil end
                    init(); assert((kh._combat_root~=nil)==retained)
                    kh:add_buff('a',{texture='a'},nil,nil,true,false,'+10%')
                    kh:_record_heist_score(125); kh:add_kill('Guard',5,false); tick(100.2)
                    assert(label('Guard') and label('+10%') and label('+130'))
                    local saved,first=kh.settings.enable_killfeed,kh._kills[1]
                    local open=true
                    function kh:team_tab_hides_cards() return open end
                    kh:draw(); assert(not kh._killfeed_row and not label('Guard'))
                    kh:add_kill('Second',5,false); tick(100.3)
                    assert(not label('Guard') and not label('Second') and label('+10%') and label('+135'))
                    open=false; kh:draw()
                    assert(kh._kills[1]==first and kh.settings.enable_killfeed==saved)
                    assert(label('Guard') and label('Second') and label('+10%') and label('+135'))
                """)

    def test_perimeter_reuses_only_fixed_vertices_and_matches_every_segment(self):
        runtime().execute(r"""
            init(); kh:add_buff('timed',{texture='a'},10,nil,false,false,'bonus')
            tick(100); local first=leaves('polyline')[2]; local start=first.points[1]
            local make,allocations=Vector3,0
            function Vector3(...) allocations=allocations+1; return make(...) end
            sequence(); assert(draws==41 and allocations<=40, 'vectors '..allocations)
            assert(start==leaves('polyline')[2].points[1])
            kh.settings.buff_position_x=12; tick(102.1)
            local line=leaves('polyline')[2]; local moved=line.points[1]
            assert(moved~=start and line.x+moved[1]<first.x+start[1])
            local slot,lines={},{}
            local p={polyline=function(_,params)
                local world={}
                for j,v in ipairs(params.points) do world[j]={params.x+v[1],params.y+v[2]} end
                lines[params.layer]=world
            end}
            for i=1,200 do
                local ratio=i/200
                kh.DrawTimedBuffProgress(p,5,10,40,60,ratio,Color.white,.9,99,slot)
                local pts=lines[100]; local distance=0
                assert(pts[1][1]==25 and pts[1][2]==10 and #pts==#lines[99])
                for j=2,#pts do
                    local x,y=pts[j][1],pts[j][2]
                    assert(x>=5 and x<=45 and y>=10 and y<=70)
                    local dx,dy=x-pts[j-1][1],y-pts[j-1][2]
                    assert(dx*dy==0); distance=distance+math.abs(dx)+math.abs(dy)
                end
                assert(math.abs(distance-i)<1e-8)
            end
        """)

    def test_score_facets_keep_signed_total_separate_from_record(self):
        combat().execute(r"""
            managers.localization={text=function(_,id)
                return id=='ky_hud_score_total' and 'SCORE TOTAL' or 'RECORD'
            end}
            init(); kh:_record_heist_score(128764.5); kh._heist_score_best_streak=2460
            tick(100.1)
            local function check(text, tint)
                local plates=marks()
                assert(#plates==3 and #leaves('gradient')==0, 'missing score facets')
                local left, right, seam=unpack(plates)
                local title, value=assert(label('SCORE TOTAL')), assert(label(text))
                assert(value.color==tint and seam.color==tint)
                assert(title.font_size<value.font_size and value.font_size>20)
                assert(title.x>=left.x+7)
                assert(value.x>=seam.x+seam.width)
                assert(value.x+value.width<=right.x+right.width-7+.001)
                for _,p in ipairs(plates) do
                    assert(p.texture==target and #p.rect==4 and p.rect[3]>0 and p.alpha>0)
                    assert(p.x>=6 and p.x+p.width<=native.width-6+.001)
                end
                return seam.x
            end
            local seam=check('+128764.5',kh.KILLFEED_SCORE_COLOR)
            local record=assert(label('+2460'))
            assert(label('RECORD') and record.x+record.width<=seam)
            kh.settings.show_best_streak=false; kh:_record_heist_score(-128765)
            tick(100.2); check('-0.5',kh.KILLFEED_SCORE_PENALTY_COLOR)
            assert(not label('RECORD') and not label('+2460'))
        """)

    def test_combat_style_switch_repaints_without_changing_scores(self):
        combat().execute(r"""
            init(); kh:_record_heist_score(-25); kh._heist_score_best_streak=350
            kh.settings.combat_style=2; tick(100.1)
            local first=assert(label('-25')); assert(#marks()==3)
            kh.settings.combat_style=1; tick(100.2)
            local old=assert(label('-25'))
            assert(not alive(first) and old.font_size==20 and old.color==kh.KILLFEED_SCORE_PENALTY_COLOR)
            assert(#leaves('gradient')==3 and #marks()==0 and label('+350'))
            reset_counts(); tick(100.3); assert(label('-25')==old and builds==0)
            kh.settings.combat_style=2; tick(100.4)
            assert(not alive(old) and #marks()==3 and #leaves('gradient')==0)
            assert(label('+350') and label('-25').font_size==22 and violations==0)
        """)

    def test_score_is_retained_and_invalidation_preserves_heist(self):
        runtime().execute(r"""
            init(); tick(100); assert(#leaves()==0)
            kh:_record_heist_score(125); tick(100.1)
            local total=assert(label('+125')); assert(label('BEST') and #leaves()==8)
            reset_counts(); sequence(); assert(draws==40 and builds==0 and clears==0 and total==label('+125'))
            kh:_record_heist_score(-140); tick(102.1)
            local neg=assert(label('-15')); assert(neg.color==kh.KILLFEED_SCORE_PENALTY_COLOR)
            assert(not label('+125') and #leaves()==8)
            neg.parent:remove(neg); tick(102.2); assert(label('-15') and #leaves()==8)
            kh.settings.show_best_streak=false; tick(102.3); assert(not label('BEST') and #leaves()==6)
            kh.settings.show_total_score=false; tick(102.4); assert(#leaves()==0)
            kh.settings.show_best_streak=true; kh.settings.show_total_score=true
            kh.settings.score_position_x=10; kh.settings.opacity=.6; tick(102.5)
            local moved=assert(label('-15')); assert(moved.x<300 and moved.alpha==.6 and #leaves()==8)
            kh._heist_score_best_streak=275; tick(102.6); assert(label('+275') and label('-15'))
            kh:ResetWeaponStreaks(); tick(102.7); assert(label('+275') and label('-15'))
            kh.settings.enable_killfeed=false; tick(102.8); assert(#leaves()==0)
            kh.settings.enable_killfeed=true; tick(102.9); assert(label('-15') and #leaves()==8)
            kh:ResetHeistCombatState(); assert(#leaves()==0 and not kh._heist_score_recorded)
        """)

    def test_new_localization_and_score_fallback(self):
        runtime().execute(r"""
            managers.localization={text=function(self,id) return id=='ky_hud_score_total' and 'Total' or 'Best' end}
            init(); kh:_record_heist_score(8); reject=function() return true end
            tick(100); assert(label('Best') and label('+8').parent==kh._panel)
            reject=nil; tick(100.1); assert(label('Total') and label('+8').parent~=kh._panel)
            assert(#leaves()==8 and #leaves(nil,kh._panel)==0)
            managers.localization={text=function(self,id) return id=='ky_hud_score_total' and 'Somme' or 'Record' end}
            tick(100.2); assert(label('Somme') and label('Record') and not label('Total'))
            managers.localization.text=function() return 'Rechargé' end
            kh.settings.language=3; tick(100.3); assert(label('Rechargé') and not label('Record'))
            native.width=90; tick(100.4); assert(label('+8') and #leaves()==8)
            for _,p in ipairs(leaves('text')) do assert(p.x>=0 and p.x+p.width<=90) end
        """)

    def test_idle_cells_have_no_builds_and_in_place_changes_are_local(self):
        runtime().execute(r"""
            init()
            for i=1,5 do kh:add_buff('b'..i,{texture='t'..i,rect={0,0,8,8}},nil,nil,true,false,'v'..i) end
            tick(100); local first=assert(label('v1')); local second=assert(label('v2'))
            assert(#leaves('bitmap')==5 and #leaves('gradient')==20)
            reset_counts(); sequence()
            assert(draws==40 and builds==0 and clears==0 and setters==0, 'rebuilt '..builds)
            assert(first==label('v1') and second==label('v2'))
            local b=kh._buffs.b2
            b.value_text='new'; b.stack_text='x3'; b.icon.rect[1]=7; b.icon.rotation=45
            tick(102.1); assert(first==label('v1') and not label('v2') and label('new') and label('x3'))
            local icon=assert(leaves('bitmap')[2]); assert(icon.rect[1]==7 and icon.rotation==45)
            b.icon.rect[1]=9; tick(102.2); assert(leaves('bitmap')[2]~=icon)
            b.icon.texture='alt'; b.stack_text=nil; b.label_text='top'; b.color=Color.black
            tick(102.3); icon=leaves('bitmap')[2]
            assert(icon.texture=='alt' and icon.color==Color.black and label('top') and not label('x3'))
            kh.settings.opacity=.4; kh.settings.icon_size=40; kh:RefreshHUD()
            assert(label('new').alpha==.4 and leaves('bitmap')[2].width==40)
            tweak_data.menu.pd2_small_font='other'; tick(102.4); assert(label('v1').font=='other')
            kh.settings.enable_buffs=false; tick(102.5); assert(#leaves()==0)
            kh.settings.enable_buffs=true; tick(102.6); assert(#leaves('bitmap')==5)
            kh:ResetHeistCombatState(); assert(#leaves()==0)
        """)

    def test_buff_frame_stays_dark_under_the_clock_without_retinting_the_icon(self):
        runtime().execute(r"""
            local node=getmetatable(native)
            function node:set_points(points) self.points={unpack(points)} end
            function node:set_gradient_points(points) self.gradient_points=points end
            init(); kh:add_buff('timed',{texture='a'},20,nil,false,true)
            tick(100)
            local icon=assert(leaves('bitmap')[1]); local tint=icon.color
            local halo,stroke=unpack(leaves('polyline'))
            local fill=leaves('gradient')[1].gradient_points
            assert(fill[2].a>.4 and fill[2].a<fill[4].a and fill[4].a<fill[6].a)
            assert(leaves('gradient')[2].gradient_points[6].a<fill[2].a)
            assert(halo.color==Color.black and stroke.color==tint)
            for _,at in ipairs({115,118}) do
                tick(at)
                assert(leaves('bitmap')[1]==icon and icon.color==tint)
                assert(leaves('polyline')[1]==halo and halo.color==Color.black)
                assert(leaves('polyline')[2]==stroke and stroke.color==label(at==115 and '5.0' or '2.0').color)
                assert(stroke.color~=tint and math.abs(halo.alpha-stroke.alpha*.38)<1e-8)
            end
        """)

    def test_buff_shadows_follow_split_values_labels_and_timer_in_both_styles(self):
        for style in (1, 2):
            lua = runtime()
            lua.globals().style = style
            lua.execute(r"""
                init(); kh.settings.combat_style=style
                kh:add_buff('timed',{texture='a'},20,nil,false,false,'+15%|-10%','x2')
                local buff=kh._buffs.timed
                buff.value_text_split=true; buff.label_text='Boost+'
                local function pair(s)
                    local face,shadow
                    for _,leaf in ipairs(leaves('text')) do
                        if leaf.label==s then
                            if leaf.layer==102 then assert(not face); face=leaf
                            else assert(not shadow); shadow=leaf end
                        end
                    end
                    assert(face and shadow and shadow.color==Color.black, s)
                    assert(shadow.layer<face.layer and shadow.x==face.x and shadow.y==face.y+1)
                    assert(shadow.alpha==face.alpha and shadow.font_size==face.font_size)
                    return shadow
                end
                tick(100); local clock=pair('20.0')
                pair('+15%'); pair('|'); pair('-10%'); pair('Boost+')
                assert(#leaves('text')==11 and label('x2'))
                tick(118); assert(pair('2.0')==clock and not label('20.0'))
                pair('Boost+'); pair('-10%')
                tick(120); assert(not alive(clock) and #leaves()==0)
            """)

    def test_live_timer_keeps_face_and_changes_perimeter_and_alpha(self):
        runtime().execute(r"""
            init(); kh:add_buff('timed',{texture='a'},10,nil,false,false,'bonus','x2')
            tick(100); local icon=assert(leaves('bitmap')[1]); local text=assert(label('10.0'))
            local line=assert(leaves('polyline')[2]); local points=line.points
            local opacity=icon.alpha; reset_counts(); tick(100.01,.01)
            assert(draws==0 and icon.alpha==opacity)
            tick(100.04,.04); local path=leaves('polyline')[2].points
            assert(icon==leaves('bitmap')[1] and text==label('10.0') and icon.alpha<opacity)
            assert(path[#path][1]~=points[#points][1] and #leaves('polyline')==2)
            tick(100.1); assert(text==label('9.9') and text.label=='9.9')
            assert(icon.alpha==label('bonus').alpha and icon.alpha==label('x2').alpha)
            assert(math.abs(leaves('rect')[1].alpha-icon.alpha*.78)<1e-8)
            tick(109.3); assert(label('0.7')==text and text.color~=Color.white)
            assert(#leaves('polyline')==2 and #leaves('bitmap')==1)
            tick(110); assert(#leaves()==0 and not alive(icon) and not alive(text))
        """)

    def test_buff_contrast_keeps_thin_animated_edges_and_label_footprint(self):
        runtime().execute(r"""
            init(); kh:add_buff('sixth_sense',{texture='sense'},nil,nil,true,false,'25%')
            local b=kh._buffs.sixth_sense
            b.label_text='HP+'; b.label_placement=kh.BUFF_LABEL_TIMER
            tick(100)
            local hp=assert(label('HP+')); local icon=leaves('bitmap')[1]
            local frame=leaves('gradient')[1]; local fill=frame.gradient_points
            assert(hp.font_size>=11 and hp.font_size<=hp.height and math.abs(hp.width-frame.width)<1)
            assert(fill[2].a>.65 and fill[6].a>.75 and fill[6].a<=1)
            for i,edge in ipairs(leaves('rect')) do
                assert((i<=2 and edge.height==1) or (i>2 and edge.width==1))
            end
            for i,name in ipairs({'Dodge','Esquive','M.Dgts+'}) do
                b.label_text=name; tick(100+i*.1)
                local next_label=assert(label(name)); local next_icon=leaves('bitmap')[1]
                local _,_,ink=next_label:text_rect()
                assert(next_label.y==hp.y and next_label.width>=ink)
                assert(math.abs(next_label.x+next_label.width/2-hp.x-hp.width/2)<.001)
                if ink+2<=hp.width then assert(next_label.x==hp.x and next_label.width==hp.width) end
                assert(next_icon.x==icon.x and next_icon.y==icon.y and next_icon.width==icon.width)
                assert(next_label.font_size>=11 and next_label.font_size<=next_label.height)
            end
            kh.settings.opacity=.1; kh:RefreshHUD()
            assert(leaves('gradient')[1].gradient_points[6].a<.1)
        """)

    def test_frame_animation_does_not_rebuild_the_icon(self):
        runtime().execute(r"""
            init(); kh:add_buff('sixth_sense',{texture='sense'},nil,nil,true,false,'value')
            tick(100); local bmp=assert(leaves('bitmap')[1]); local a=leaves('rect')[1].color
            tick(100.3); assert(a.r~=leaves('rect')[1].color.r and bmp==leaves('bitmap')[1])
            assert(#leaves('rect')==4 and #leaves('gradient')==4)
        """)

    def test_dead_primitive_and_refused_slot_recover_without_duplicates(self):
        runtime().execute(r"""
            init(); kh:add_buff('a',{texture='a'},nil,nil,true,false,'value'); tick(100)
            local txt=assert(label('value')); txt.parent:remove(txt); tick(100.1)
            local bmp=assert(leaves('bitmap')[1]); assert(label('value') and #leaves('text')==2)
            assert(leaves('text')[2].color==Color.black and leaves('text')[2].label=='value')
            assert(bmp.parent~=kh._panel); local owner=bmp.parent
            owner.parent:remove(owner); reject=function() return true end
            tick(100.2); assert(label('value').parent==kh._panel and #leaves('bitmap')==1)
            reject=nil; tick(100.3); assert(label('value').parent~=kh._panel and #leaves('bitmap')==1)
            assert(#leaves(nil,kh._panel)==0 and #leaves('gradient')==4)
        """)

    def test_overflow_is_retained_and_unwinds_on_resize(self):
        runtime().execute(r"""
            native.width=174; init()
            for i=1,20 do kh:add_buff('i'..i,{texture='t'..i},nil,nil,true,false,'v'..i) end
            tick(100); local plus=assert(label('+15')); reset_counts(); tick(100.1)
            assert(plus==label('+15') and builds==0 and #leaves('bitmap')==5)
            native.width=1920; tick(100.2)
            assert(not alive(plus) and #leaves('bitmap')==20 and not label('+15'))
            kh:DebugSimulate(4); tick(100.3); assert(#leaves()>0)
            kh:DebugClear(); assert(#leaves()==0 and violations==0)
        """)

    def test_idle_clears_and_layout_are_independent_of_draw_cadence(self):
        runtime().execute(r"""
            init(); reset_counts(); sequence()
            assert(draws==40 and #leaves()==0)
            assert(clears==0 and layouts==0, 'idle work: '..clears..' clears, '..layouts..' layouts')
            kh.settings.enable_buffs=false; kh.settings.enable_killfeed=false
            tick(102.05); assert(clears==0 and draws==41)
        """)

    def test_retained_feed_clears_only_the_transient_intro(self):
        runtime().execute(r"""
            init(); kh:add_kill('Guard',25,true); kh.settings.show_total_score=false
            kh:_start_special_banner(clock,{label='Alert'},false)
            tick(100); assert(#leaves(nil,kh._panel)>0)
            tick(100.2); assert(#leaves(nil,kh._panel)==0 and label('Alert'))
            local card=assert(label('Guard')); reset_counts(); tick(100.3)
            assert(clears==0 and label('Guard')==card and draws==1)
            tick(106); assert(not label('Guard') and not label('Alert') and #leaves()==0)
        """)

    def test_layout_cache_tracks_real_inputs_at_constant_count(self):
        runtime().execute(r"""
            init(); kh:add_buff('a',{texture='a'},nil,nil,true,false,'+10%')
            kh.settings.buff_position_y=0; tick(100); local top=assert(label('+10%')).y
            tick(100.1); assert(layouts==1)
            kh._buffs.a.label_text='extra'; tick(100.2)
            assert(layouts==2 and label('extra') and leaves('bitmap')[1].y>top+17)
            kh._buffs.a.label_text=nil; tick(100.3); assert(label('+10%').y==top and layouts==3)
            kh.settings.buff_position_x=10; tick(100.4); assert(label('+10%').x<200 and layouts==4)
        """)

    def test_foreign_names_are_never_adopted_or_removed(self):
        runtime().execute(r"""
            local a=native:panel({name='kyohud_buff_panel'})
            local b=native:panel({name='kyosh1ro_buff_panel'})
            a.foreign,b.foreign=true,true
            init(); tick(100); init(); tick(100.1)
            assert(violations==0 and alive(a) and alive(b))
            assert(kh._panel~=a and kh._panel~=b and #a.kids==0 and #b.kids==0)
            native:remove(kh._combat_root); tick(100.2)
            assert(alive(kh._panel) and violations==0)
        """)

    def test_root_refusal_is_not_success_and_recovers(self):
        runtime().execute(r"""
            local make=native.panel
            for _,refuse in ipairs({function() end,function() error('refused') end,
                    function(self) return self end}) do
                native.panel=refuse
                assert(not kh:ensure_panel(true) and not kh._panel and #native.kids==0)
            end
            native.panel=make; init(); tick(100)
            assert(alive(kh._panel) and kh._panel~=native and violations==0)
        """)

    def test_transient_refusal_preserves_parent_and_state_through_rebind(self):
        runtime().execute(r"""
            reject=function(name) return name=='kyohud_transient' end
            init(); kh:add_kill('Guard',25,true); tick(100)
            local old=native
            assert(label('Guard') and not kh._combat_root)
            native=host(); native.width=960; tick(100.1)
            assert(#leaves(nil,old)==0 and label('Guard') and kh._panel:w()==960)
            reject=nil; native.width=800; tick(100.2)
            assert(kh._combat_root and kh._panel:w()==800 and label('Guard'))
            local r=kh._combat_root; r:remove(kh._panel); tick(100.3)
            assert(not alive(r) and label('Guard') and #kh._kills==1 and kh._heist_score_total==25)
            assert(violations==0 and #native.kids==1)
        """)

    def test_immediate_only_host_without_child_index(self):
        runtime().execute(r"""
            local make=native.panel
            native.child=function() end
            function native:panel(p)
                local surface=make(self,p); surface.panel=false; return surface
            end
            init(); kh:add_kill('Guard',25,true); tick(100)
            assert(label('Guard') and not kh._combat_root and #native.kids==1)
            local old=kh._panel; native.width=720; tick(100.1)
            assert(not alive(old) and #native.kids==1 and kh._panel:w()==720 and label('Guard'))
        """)
