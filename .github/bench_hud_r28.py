"""R2.8: real SuperBLT dispatcher + PD2 relays, Diesel doubles. No game I/O.

Set BLT28 to req/core/Hooks.lua and KYOHUD_PD2_LUA to the reference tree.
Run from the root with a fresh PYTHONPYCACHEPREFIX and -B. Each ZIP must
contain lua/hud/{assault,layout,native_visibility,runtime}.lua. The working
copy is always included. Counts and heap samples are outside the timers.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time
from unittest.mock import patch
import zipfile

from test_hud_assault_r28 import scene, stock_dispatch, STOCK_SURFACE, render


CASES = {
    'standard': ('besiege', True, None),
    'raid': ('safehouse', True, 3),
    'holdout': ('skirmish', False, 9),
    'vip': ('besiege', False, None),
    'shield': ('besiege', False, None),
    'wave_edges': ('safehouse', False, 3),
    'vip_edges': ('besiege', True, None),
    'mixed': ('skirmish', False, 9),
}
LOOP = r'''
    G._teams={law1={}}
    RT:mount(H)
    function first()
        start(2)
        if scenario=='vip' or scenario=='shield' then
            UnitNetworkHandler:sync_assault_endless(true)
            UnitNetworkHandler:sync_damage_reduction_buff(.1)
        end
        tick(1/120)
    end
    function replay(n)
        for i=1,n do
            if scenario=='shield' then
                UnitNetworkHandler:sync_damage_reduction_buff(i%2==1 and .25 or .1)
            elseif scenario=='wave_edges' then
                if i%2==1 then finish(2) else start(2) end
            elseif scenario=='vip_edges' then
                vip(i%2==1,i%2==1)
            elseif scenario=='mixed' then
                local k=i%24
                if k==1 then vip(true,false)
                elseif k==3 then UnitNetworkHandler:sync_damage_reduction_buff(.25)
                elseif k==12 then UnitNetworkHandler:sync_damage_reduction_buff(-1);vip(false,false)
                elseif k==16 then finish(2)
                elseif k==20 then start(2) end
            end
            tick(1/120)
        end
    end
    function check()
        assert(C._wave_number==2 and music=='assault' and A._state.active)
        assert(B:visible()==(scenario=='vip' or scenario=='shield'))
        if scenario=='standard' or scenario=='vip_edges' then
            assert(visible() and #NV._entries==14)
        elseif control then
            assert(not visible() and #NV._entries==0)
        elseif total then covered(2)
        else
            assert(visible() and A._title_run_base:find('ÉLIMINEZ LE VIP',1,true))
            if final then assert(A._vip_line:visible() and A._vip_line:text():find('10%',1,true)) end
        end
    end
    function heap(n)
        collectgarbage('stop')
        local base=collectgarbage('count');replay(n)
        local bytes=(collectgarbage('count')-base)*1024
        collectgarbage('restart');return bytes/n
    end
    function observe(n)
        local count={writes=0,measure=0,wave=0,poll=0,full=0,light=0,shown=0,vip=0}
        local function spy(p,key,bucket)
            local old=p[key]
            if type(old)=='function' then p[key]=function(...)
                count[bucket]=count[bucket]+1; return old(...)
            end end
        end
        spy(A,'_refresh_counters','poll');spy(A,'_verify_render','full');spy(A,'_verify_render_light','light')
        local function observe_prim(p)
            for _,key in ipairs({'set_visible','set_shape','set_text','set_font_size','set_image','set_texture_rect','set_color','set_x','set_alpha','set_layer'}) do
                spy(p,key,'writes')
                if p==A._wave_icon or p==A._wave_bg or p==A._wave_text then spy(p,key,'wave') end
            end
            spy(p,'text_rect','measure')
        end
        for _,p in pairs(A._root_panel._children) do observe_prim(p) end
        for _,p in pairs(A._title_panel._children) do observe_prim(p) end
        for _,p in pairs(A._ticker_panel._children) do observe_prim(p) end
        local frame=tick
        tick=function(dt)
            frame(dt)
            if visible() then
                count.shown=count.shown+1
                if A._title_run_base:find('ÉLIMINEZ LE VIP',1,true) then count.vip=count.vip+1 end
            end
        end
        replay(n);return count
    end
'''


def sources(archive):
    paths = (render.ASSAULT_PATH, render.NATIVE_VIS_PATH, render.LAYOUT_PATH, render.RUNTIME_PATH)
    if archive is None:
        return {p: p.read_bytes() for p in paths}
    with zipfile.ZipFile(archive) as z:
        return {p: z.read(p.relative_to(render.ROOT).as_posix()) for p in paths}


def sample(chunks, stock, case, control, final, n, observe):
    loaded = set()

    def read(path):
        loaded.add(path)
        return chunks[path].decode('utf-8-sig')

    with patch.object(render, '_read', read):
        vm = scene(*CASES[case], before_load=stock)
    assert loaded == set(chunks)
    g = vm.globals()
    g.scenario, g.control = case, control
    g.final = final
    vm.execute(STOCK_SURFACE + LOOP)
    first = g.first
    start = time.perf_counter_ns()
    first()
    first_us = (time.perf_counter_ns() - start) / 1000
    g.check()
    g.replay(240)
    g.check()
    replay = g.replay
    cpu = time.process_time_ns()
    wall = time.perf_counter_ns()
    replay(n)
    wall = (time.perf_counter_ns() - wall) / n / 1000
    cpu = (time.process_time_ns() - cpu) / n / 1000
    g.check()
    heap = g.heap(240)
    g.check()
    assert all(math.isfinite(x) and x >= 0 for x in (wall, cpu, heap, first_us)) and wall > 0
    row = dict(first_us=first_us, wall_us=wall, cpu_us=cpu, heap_bytes=heap)
    if observe:
        counts = dict(g.observe(240))
        g.check()
        assert 0 < counts['poll'] < 240 and counts['writes'] > 0
        if not control:
            assert counts['shown'] == 240 and counts['light'] > 0 and counts['full'] > 0
            assert counts['vip'] == {'vip': 240, 'shield': 240, 'vip_edges': 120, 'mixed': 110}.get(case, 0)
        row['counts_240'] = counts
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--before', required=True, type=Path)
    ap.add_argument('--initial', type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--rounds', type=int, default=6)
    ap.add_argument('--frames', type=int, default=2400)
    args = ap.parse_args()
    assert not args.out.exists() and args.rounds >= 2 and args.frames > 0 and args.frames % 24 == 0
    assert sys.dont_write_bytecode and sys.pycache_prefix and not Path(sys.pycache_prefix).exists()
    stock = stock_dispatch(Path(os.environ['BLT28']), Path(os.environ['KYOHUD_PD2_LUA']))
    builds = {'before': sources(args.before)}
    if args.initial:
        builds['initial'] = sources(args.initial)
    builds['work'] = sources(None)
    hashes = {k: {p.name: hashlib.sha256(v).hexdigest() for p, v in b.items()} for k, b in builds.items()}
    print(sys.pycache_prefix, hashes['work']['assault.lua'])
    results = {}
    for case in CASES:
        rows = results[case] = {k: [] for k in builds}
        for i in range(args.rounds):
            order = list(builds)
            k = i % len(order)
            order = order[k:] + order[:k]
            if i // len(builds) % 2:
                order.reverse()
            for version in order:
                rows[version].append(sample(builds[version], stock, case, version == 'before', version == 'work', args.frames, not i))
        for key, data in rows.items():
            assert len(data) == args.rounds
            medians = [round(statistics.median(d[m] for d in data), 2) for m in ('wall_us', 'cpu_us', 'heap_bytes')]
            print(case, key, medians, data[0]['counts_240'], flush=True)
    assert sources(None) == builds['work']
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(dict(results=results, hashes=hashes, frames=args.frames, rounds=args.rounds), f, indent=2)


if __name__ == '__main__':
    main()
