"""Shared loader for notice replays. Only the scenarios' manifest contexts run."""
import json
import os
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime

import test_hud_local_downed_native as downed
from test_hud_local_custody_native import definitions

HERE = Path(__file__).resolve().parent


def game_chunks(methods, full):
    checkout = os.environ.get('KYOHUD_PD2_LUA')
    if not checkout:
        raise unittest.SkipTest('set KYOHUD_PD2_LUA for the original PAYDAY 2 callbacks')
    chunks = []
    for module, symbols in methods.items():
        path = Path(checkout) / (module + '.lua')
        if not path.is_file():
            raise AssertionError(f'missing configured PAYDAY 2 source: {path}')
        chunks.extend(definitions(path, symbols.split()))
    for module in full:  # Keep file-local state, in particular HUDBGBox's animation speed.
        chunks.append((module, downed.read(Path(checkout) / (module + '.lua'))))
    return chunks


def notice_colors(lua):
    # Diesel returns the inherited alpha in color(), but alpha() stays local.
    # Only model the two fading surfaces here, never mutate shared tint tables.
    lua.execute("""
        local P=getmetatable(panel_double).__index
        local color=P.color
        function P:color()
            local c=color(self)
            local parent=self:parent()
            if c and parent and (parent:name()=='kyohud_announce' or parent:name()=='kyohud_notice_edges') then
                return Color(c.a*parent:alpha(),c.r,c.g,c.b)
            end
            return c
        end
    """, name='@notice/opacity')


def scene(hosts, chunks, *, mod, contexts, fault=None, before_mod=None):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = downed.ROOT.as_posix() + '/'
    lua.execute(downed.STUBS + downed.ROSTER_SETUP)
    for path in (downed.FIXTURE / 'host.lua', *(HERE / name for name in hosts)):
        lua.execute(downed.read(path), chunks is not None, name='@' + path.name)
    lua.execute('s=scene; hud=s.hud')
    if 'hud_notice_gui.lua' in hosts:
        notice_colors(lua)
    if chunks is None:
        lua.execute(downed.read(downed.FIXTURE / 'portable.lua'), name='@portable/gui')
    else:
        for name, src in chunks:
            lua.execute(src, name='@pd2/' + name)
    if before_mod is not None:
        before_mod(lua)  # Establish the role and native workspaces before any mod observes them.
    if mod:
        hooks = json.loads(downed.read(downed.ROOT / 'mod.txt'))['hooks']
        for context in dict.fromkeys(contexts):
            lua.globals().RequiredScript = context
            for hook in hooks:
                if hook['hook_id'] == context:
                    path = hook['script_path']
                    lua.globals().s.writer = path
                    lua.execute(downed.read(downed.ROOT / path), name='@' + path)
        lua.globals().s.writer = None
        lua.execute('kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true; kyohud.settings.enable_crew=true')
        # Observe a completed combat render, not a clear: retained frames need no clear.
        lua.execute('''
            local render=kyohud.render_killfeed
            function kyohud:render_killfeed(canvas,...)
                render(self,canvas,...)
                local root=self._combat_root or canvas
                if s.writer=='KH_UpdateHUD' and canvas==self._panel and notice_gui.visible(canvas)
                    and root:parent()==s.player.panel and s.player.panel:child('kyohud_buff_panel')==root
                    and (root==canvas or canvas:parent()==root) then notice_gui.draws=notice_gui.draws+1 end
            end
        ''')
        if fault:
            lua.execute(fault, name='@notice/injected_fault')
    else:
        lua.execute('assert(#Hooks._all==0 and not kyohud.hud.runtime and not kyohud._panel)')
    lua.execute('s.bind_hooks()')
    return lua


def notice_spaces(lua):
    """Independent screen-space oracle for the two concurrently drawn HUD scripts.

    Use the original workspaces when loaded, otherwise supply two scaled screens.
    Gradients have no dependable stop getter: record their constructor instead.
    """
    lua.execute(r"""
        local P=getmetatable(panel_double).__index
        local gradient=P.gradient
        function P:gradient(cfg)
            local p=gradient(self,cfg); p._points=cfg.gradient_points; return p
        end
        P.world_position=P.world_position or notice_gui.origin
        local function screen(key,w,h,x,y,scale)
            local panel=panel_double:new(key);panel:set_shape(0,0,w,h)
            return {key=function() return key end,panel=function() return panel end,
                mapping={x=x,y=y,scale=scale}}
        end
        if not a then
            local w,h=root:w(),root:h()
            safe=screen('safe',w,h,40,30,1);full=screen('full',w+80,h+60,0,0,1)
            local player=s.player.panel;player._parent=safe:panel();safe:panel()._children[player:name()]=player
            function hud:workspace(id) return ({saferect=safe,workspace=full})[id] end
            managers.gui_data={_workspace_configuration={safe={workspace_object='screen'},full={workspace_object='screen'}}}
            function managers.gui_data:convert_pos_float(from,to,x,y)
                local f,t=from.mapping,to.mapping
                return (f.x+x*f.scale-t.x)/t.scale,(f.y+y*f.scale-t.y)/t.scale
            end
        else
            safe,full=hud:workspace('saferect'),hud:workspace('workspace')
        end
        local script,key=hud.script,assert(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN_PD2)
        function hud:script(id,...)
            if id==key then if target_panel then return {panel=target_panel} end; return end
            return script(self,id,...)
        end
        function new_target(id,parent,x,y)
            local p=full:panel(); x,y=x or 0,y or 0
            return (parent or p):panel({name=id,x=x,y=y,w=p:w()-x,h=p:h()-y})
        end
        target_panel=new_target('page'); original_target=target_panel
        edge_name='kyohud_notice_edges'
        function near(x,y) assert(math.abs(x-y)<.005, tostring(x)..' ~= '..tostring(y)) end
        function inspect_message()
            local msg=assert(rt._root_panel:child('kyohud_announce'),'safe message lost')
            assert(notice_gui.visible(msg) and not n.present:visible())
            local bg
            for _,p in pairs(msg:children()) do if p._kind=='gradient' then assert(not bg);bg=p end end
            assert(bg and notice_gui.visible(bg) and bg:layer()==0 and bg._points[1]==0 and bg._points[5]==1)
            near(bg._points[2].a,.86);near(bg._points[6].a,.31);near(bg:alpha(),1)
            near(bg:y(),0);near(bg:h(),msg:h());near(msg:center_y(),rt._root_panel:h()*.326)
            local e=math.min(rt._root_panel:w()/1280,rt._root_panel:h()/900)
            for i,name in ipairs({'body','title'}) do
                local text=msg:child(name);local value=(i==1 and n.body or n.title):text()
                if value=='' then assert(not text) else
                    assert(notice_gui.visible(text) and text:text()==value and text:layer()>bg:layer())
                    local _,_,w,h=text:text_rect()
                    near(text:x(),math.max(msg:w()*.052,(msg:w()-1440*e)/2))
                    assert(w>0 and w<=text:w()+.5 and h>0 and h<=text:h()+.5)
                    assert(text:x()>=bg:x() and text:right()<=bg:right()+.01 and text:bottom()<=bg:bottom()+.01)
                end
            end
            return msg,bg
        end
        function partial()
            local msg,bg=inspect_message()
            near(bg:x(),msg:w()-bg:right());assert(bg:x()>0,'broken safe bar, not bounded')
            return msg
        end
        function continuous()
            local msg,bg=inspect_message()
            local sm,fm=safe.mapping,full.mapping
            local width=full:panel():w()*fm.scale
            local x,y=notice_gui.origin(bg)
            local l,t=sm.x+x*sm.scale,sm.y+y*sm.scale
            local r,b=l+bg:w()*sm.scale,t+bg:h()*sm.scale
            near(bg:x(),0);near(bg:w(),msg:w())
            local edges=target_panel:child(edge_name)
            if l<.005 and width-r<.005 then assert(not edges);return msg end
            assert(edges and notice_gui.visible(edges),'missing live margins')
            near(edges:alpha(),msg:alpha());assert(edges:parent()==target_panel)
            local ex,ey=notice_gui.origin(edges);near(ex*fm.scale+fm.x,0);near(ey*fm.scale+fm.y,t)
            near(edges:w()*fm.scale,width);near(edges:h()*fm.scale,b-t)
            local function edge(name,a,z,ink)
                local p=edges:child(name)
                if z-a<.005 then assert(not p,'spurious side');return end
                assert(p and notice_gui.visible(p) and p:parent()==edges,'lost '..name)
                local u,v=notice_gui.origin(p);near(u*fm.scale+fm.x,a);near(v*fm.scale+fm.y,t)
                near(p:w()*fm.scale,z-a);near(p:h()*fm.scale,b-t)
                local c=p:color();near(c.r,ink.r);near(c.g,ink.g);near(c.b,ink.b)
                near(p:alpha(),ink.a);near(c.a,ink.a*msg:alpha())
            end
            edge('left',0,l,bg._points[2]);edge('right',r,width,bg._points[6])
            return msg,edges
        end
    """, name='@notice/workspaces')
