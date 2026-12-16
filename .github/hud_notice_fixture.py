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


def scene(hosts, chunks, *, mod, contexts, fault=None, before_mod=None):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = downed.ROOT.as_posix() + '/'
    lua.execute(downed.STUBS + downed.ROSTER_SETUP)
    for path in (downed.FIXTURE / 'host.lua', *(HERE / name for name in hosts)):
        lua.execute(downed.read(path), chunks is not None, name='@' + path.name)
    lua.execute('s=scene; hud=s.hud')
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
