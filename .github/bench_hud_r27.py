"""Reproducible R2.7 LuaJIT-double bench (not Diesel/FPS).

Run from the repository root with uv --offline run --with lupa python -B
.github/bench_hud_r27.py --before <incoming-tree.zip> --out <results.json>.
Timers use Python process_time_ns around Lua loops, without getter observers.
The immutable incoming archive includes the user's uncommitted R2.6 pass.
Pass --hooks <req/core/Hooks.lua> for the installed death dispatcher. Each
sample checks its concrete output outside the timed/heap observation window.
"""
import argparse
import contextlib
import json
from pathlib import Path
import statistics
import sys
import time
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.github'))
import test_hud_team_tab_kills as kills
from test_hud_crew_progress import progress_runtime, ARRIVAL


@contextlib.contextmanager
def version(archive):
    if archive is None:
        yield
        return
    original = Path.read_text
    with zipfile.ZipFile(archive) as z:
        def read(p, *args, **kwargs):
            try:
                rel = p.resolve().relative_to(ROOT).as_posix()
            except ValueError:
                return original(p, *args, **kwargs)
            if p.suffix == '.lua':
                # Only this newly introduced hook is absent in the control.
                if rel == 'lua/hud/team_tab_kills.lua' and rel not in z.namelist():
                    return ''
                return z.read(rel).decode('utf-8-sig')
            return original(p, *args, **kwargs)
        with patch.object(Path, 'read_text', read):
            yield


def install_dispatcher(path):
    # Read before version() redirects the mod chunks to the incoming archive.
    source = path.read_text('utf-8-sig')
    install = kills.install

    def dispatch(vm):
        vm.execute('saved_hooks=Hooks;Hooks={};function EnemyManager:on_enemy_died() stock_calls=stock_calls+1 end')
        vm.execute(source, name='@SuperBLT/Hooks.lua')
        install(vm)
        vm.execute('Hooks=saved_hooks;saved_hooks=nil')

    return dispatch


def event_case(local=False):
    vm = kills.runtime()
    vm.globals().local_kill = local
    vm.execute('''
        me._unit=make_unit('player')
        local attacker=local_kill and me._unit or remote_unit
        function run(n)
            for i=1,n do local u=make_unit(i%5==0 and 'shield' or 'swat');death(u,attacker) end
        end
        function verify(n)
            assert(stock_calls==n and #sent==0);data:open(hud)
            local r=data:rows(hud)[2]
            if not local_kill and kyohud.team_tab_kills then assert(r.kills==n and r.specials==math.floor(n/5))
            else assert(not r.kills and not r.specials) end
            return r.kills or -1
        end
    ''')
    return vm


def crew_case(action):
    vm = progress_runtime(ARRIVAL)
    vm.execute('''
        -- Three cards, two humans and one bot. The TAB bench below uses
        -- three human allies, both with and without combat events.
        arrive(); frame(1.2)
        bench_t=2
        for i=1,24 do bench_t=bench_t+1/120;frame(bench_t) end
        function run(n)
            for i=1,n do bench_t=bench_t+1/120;frame(bench_t) end
        end
        function verify() return C:_verify_render() and C._root:visible() end
    ''')
    if action == 'interactions':
        vm.execute('''progress(true,false,1000);mgr:teammate_progress(3,1,true,'lockpick',1000,false)
            frame(2.3);bench_t=2.3
            function verify()
                return C:_verify_render() and starts==0 and other_starts==0 and world.calls==2
                    and card._interaction_text:visible() and C._cards[3]._interaction_text:visible()
            end''')
    return vm


def tab_case(action):
    from hud_r27_fixture import tab_runtime
    vm = tab_runtime()
    vm.execute('''
        -- Let the regular roster poll replace both bots before the first press.
        tab.frame(.6);tab.frame(.06)
        death(make_unit('shield'),remote_unit)
        function bench_crew_ok()
            local c=kyohud.hud.crew
            for i=1,3 do
                local row=c._native_coverage[i]
                assert(row.valid and not row.ai and row.armor and c._cards[i]._armor_fill:visible())
            end
            return c and c._root:visible() and c:_verify_render()
        end
        function verify()
            assert(bench_crew_ok() and #sent==0 and observe().visible)
            local text=tab_count(2,'kills')
            assert(text==(kyohud.team_tab_kills and tostring(stock_calls) or '—'),tostring(text))
            return text
        end
    ''')
    if action != 'open':
        vm.execute("tab_edge('press');tab.frame(.26)")
    body = {
        'open': "tab_edge('press')",
        'hold': 'tab.frame(1/120)',
        'counter': "death(make_unit('swat'),remote_unit);tab.frame(.26)",
        'reopen': "tab_edge('release');tab_edge('press')",
        'closed': 'tab.frame(1/120)',
        'burst': "for j=1,8 do death(make_unit('swat'),remote_unit) end;tab.frame(1/120)",
        'assault': "if i%12==1 then death(make_unit('shield'),remote_unit);hud:set_teammate_armor(2,{current=(i%24==1 and .3 or .6),total=1}) end;tab.frame(1/120)",
    }[action]
    if action in ('closed', 'burst', 'assault'):
        vm.globals().scenario = action
        vm.execute('''tab_edge('release');local opened=verify
            function verify(n)
                assert(not observe().found and #sent==0)
                local events=scenario=='burst' and n*8 or scenario=='assault' and math.ceil(n/12) or 0
                assert(stock_calls==1+events);tab_edge('press');return opened()
            end''')
    vm.execute('function run(n) for i=1,n do ' + body + ' end end')
    return vm


def state_case(action):
    from test_hud_crew_transient import mounted
    vm = mounted()
    vm.execute("condition('mugshot_downed','Down','24');update(2.3);bench_t=2.3")
    if action == 'cycles':
        vm.execute('''function run(n)
            for i=1,n do
                condition('mugshot_downed','Down','24');bench_t=bench_t+.06;update(bench_t)
                condition('mugshot_normal','');bench_t=bench_t+.06;update(bench_t)
            end
        end''')
    else:
        vm.execute('function run(n) for i=1,n do bench_t=bench_t+1/120;update(bench_t) end end')
    vm.globals().cycles = action == 'cycles'
    vm.execute('''function verify()
        return C:_verify_render() and C._root:visible() and card._condition_icon:visible()==not cycles
            and icon:alpha()==(cycles and .83 or 0) and clock:alpha()==(cycles and .76 or 0)
    end''')
    return vm


def impact_case():
    from test_hud_crew_remote_deck_writers import remote_deck_runtime
    vm = remote_deck_runtime()
    vm.execute('''bench_t=1.3;bench_i=0
        function run(n)
            for i=1,n do
                if i%60==1 then _crew_entry:_damage_taken() end
                _KY_step_animations(1/120)
                bench_t=bench_t+1/120;R:update(managers.hud,bench_t,1/120)
            end
        end
        function verify()
            return C:_verify_render() and C._root:visible() and _KY_ANIM_ERROR==nil
                and C._cards[2]._deck_damage_top:visible() and _crew_damage:alpha()==0
        end
    ''')
    return vm


def arrival_case():
    vm = progress_runtime(ARRIVAL)
    vm.execute('''progress(true);frame(1.2)
        function run(n)
            assert(n==1);arrive();incoming(true);frame(1.21);frame(1.26)
        end
        function verify()
            return starts==0 and other_starts==0 and card._interaction_text:visible()
                and C._cards[3]._interaction_text:visible() and C:_verify_render()
        end
    ''')
    return vm


def replacement_case():
    vm = crew_case('interactions')
    vm.execute('''
        local token=C._native_coverage[3].occupant_token
        function run(n) assert(n==1);arrive();frame(2.31);frame(2.37) end
        function verify()
            return C:_verify_render() and C._native_coverage[3].occupant_token~=token
                and card._interaction_text:visible() and not C._cards[3]._interaction_text:visible()
                and starts==0 and other_starts==0 and world.calls==2
        end
    ''')
    return vm


def sample(factory, n, warm=120):
    vm = factory()
    run = vm.globals().run
    if warm: run(warm)
    start = time.process_time_ns()
    wall = time.perf_counter_ns()
    run(n)
    elapsed = time.perf_counter_ns() - wall
    cpu = time.process_time_ns() - start
    output = vm.globals().verify(n + warm)
    assert output is not False and output is not None, 'scenario output not certified'
    return {'cpu_us_each': cpu / n / 1000, 'wall_us_each': elapsed / n / 1000, 'output': output}


def heap_sample(factory, n, warm):
    # Separate from timing. Stop only the fixture collector, never force a GC;
    # this is scoped Lua heap growth, not Diesel bytes or GC pause duration.
    vm = factory()
    run = vm.globals().run
    if warm: run(warm)
    count = min(n, 512)
    vm.execute('collectgarbage("stop")')
    try:
        start = vm.eval('collectgarbage("count")')
        run(count)
        size = (vm.eval('collectgarbage("count")') - start) * 1024 / count
    finally:
        vm.execute('collectgarbage("restart")')
    output = vm.globals().verify(count + warm)
    assert output is not False and output is not None, 'heap path did not retain the required output'
    return size


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--before', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--repeats', type=int, default=7)
    p.add_argument('--hooks', type=Path, help='optional installed SuperBLT Hooks.lua, read only')
    p.add_argument('--only', help='comma-separated scenario names')
    args = p.parse_args()
    cases = {'closed_death': (event_case, 1000000, 10000),
             'closed_local': (lambda: event_case(True), 500000, 10000),
             'crew_idle_120hz': (lambda: crew_case('idle'), 2400, 240),
             'crew_interactions_120hz': (lambda: crew_case('interactions'), 2400, 240),
             'tab_closed_120hz': (lambda: tab_case('closed'), 1200, 240),
             'tab_assault_120hz': (lambda: tab_case('assault'), 1200, 240),
             'tab_closed_burst_120hz': (lambda: tab_case('burst'), 1200, 240),
             'tab_first_open': (lambda: tab_case('open'), 1, 0),
             'tab_hold_120hz': (lambda: tab_case('hold'), 1200, 240),
             'tab_counter': (lambda: tab_case('counter'), 600, 60),
             'tab_reopen': (lambda: tab_case('reopen'), 100, 10),
             'crew_downed_120hz': (lambda: state_case('stable'), 1200, 240),
             'crew_down_revive': (lambda: state_case('cycles'), 300, 30),
             'crew_impact_120hz': (impact_case, 1200, 240),
             'crew_arrival_interactions': (arrival_case, 1, 0),
             'crew_replacement': (replacement_case, 1, 0)}
    if args.only:
        wanted = args.only.split(',')
        assert set(wanted) <= cases.keys(), 'unknown scenario'
        cases = {k: cases[k] for k in wanted}
    if args.hooks:
        with patch.object(kills, 'install', install_dispatcher(args.hooks)):
            return compare(args, cases)
    compare(args, cases)


def compare(args, cases):
    result = {}
    for key, (factory, n, warm) in cases.items():
        samples = {'before': [], 'after': []}
        for rep in range(args.repeats):
            for label in (('before', 'after') if rep % 2 == 0 else ('after', 'before')):
                with version(args.before if label == 'before' else None):
                    samples[label].append(sample(factory, n, warm))
        for label, values in samples.items():
            with version(args.before if label == 'before' else None):
                values[0]['heap_bytes_each'] = heap_sample(factory, n, warm)
            a = [v['wall_us_each'] for v in values]
            cpu = [v['cpu_us_each'] for v in values]
            print(key, label, 'elapsed us/step median/range:', round(statistics.median(a), 3),
                  [round(min(a), 3), round(max(a), 3)], 'CPU median', round(statistics.median(cpu), 3),
                  'outputs', [v['output'] for v in values], flush=True)
        result[key] = samples
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
