"""Shared loader for notice replays. Only the scenarios' manifest contexts run."""
import json
import os
import re
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime

from test_hud_crew import ROSTER_SETUP, STUBS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIXTURE = HERE / 'local_downed_native'


def read(path):
    return path.read_text(encoding='utf-8-sig')


def definitions(path, symbols):
    if not path.is_file():
        raise unittest.SkipTest(f'PAYDAY 2 source unavailable: {path}')
    src = read(path)
    for symbol in symbols:
        match = re.search(rf'^function {re.escape(symbol)}\([^\n]*\).*?^end$', src, re.M | re.S)
        if not match:
            raise AssertionError(f'missing native {symbol} in {path}')
        yield symbol, match[0]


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
        chunks.append((module, read(Path(checkout) / (module + '.lua'))))
    return chunks


def scene(hosts, chunks, *, mod, contexts, fault=None, before_mod=None):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().ModPath = ROOT.as_posix() + '/'
    lua.execute(STUBS + ROSTER_SETUP)
    for path in (FIXTURE / 'host.lua', *(HERE / name for name in hosts)):
        lua.execute(read(path), chunks is not None, name='@' + path.name)
    lua.execute('s=scene; hud=s.hud')
    if chunks is None:
        lua.execute(read(FIXTURE / 'portable.lua'), name='@portable/gui')
    else:
        for name, src in chunks:
            lua.execute(src, name='@pd2/' + name)
    if before_mod is not None:
        before_mod(lua)  # Establish the role and native workspaces before any mod observes them.
    if mod:
        hooks = json.loads(read(ROOT / 'mod.txt'))['hooks']
        for context in dict.fromkeys(contexts):
            lua.globals().RequiredScript = context
            for hook in hooks:
                if hook['hook_id'] == context:
                    path = hook['script_path']
                    lua.globals().s.writer = path
                    lua.execute(read(ROOT / path), name='@' + path)
        lua.globals().s.writer = None
        lua.execute('kyohud.settings.enable_hud_foundation=true; kyohud.settings.enable_player=true; kyohud.settings.enable_crew=true')
        if fault:
            lua.execute(fault, name='@notice/injected_fault')
    else:
        lua.execute('assert(#Hooks._all==0 and not kyohud.hud.runtime and not kyohud._panel)')
    lua.execute('s.bind_hooks()')
    return lua
