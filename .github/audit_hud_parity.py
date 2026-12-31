"""Parité R13 hors moteur. Sortie 0 : aucune perte mesurée ; 1 : perte ; 2 : audit incomplet."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import unittest

from hud_parity.interaction import SIGNALS, validate_frame
from hud_parity.model import LABELS, evaluate, validate
from hud_parity.report import SCHEMA, compare, markdown, snapshot


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / '.hermes' / 'reports' / 'hud-parity'
WITNESS = 'test_hud_parity.InteractionReplay.'
LIMITS = [
    'Deux exécutions LuaJIT distinctes, sans et avec le sous-ensemble déclaré de lib/managers/hudmanagerpd2. '
    'Les autres blocs, les autres mods et le chargement complet du jeu ne sont pas audités.',
    'PlayerStandard sur bureau, joueur local, perceuse et sac de soins. Ni pairs distants, IA, pager, '
    'masque, sortie de véhicule, réanimation ni autre état joueur ne sont simulés.',
    'Doubles Diesel 1280 × 720, textes français de test et métriques simulées. Les mesures portent sur les '
    'primitives, pas sur les pixels, le contraste réel, les polices, les autres langues ou le coût en jeu.',
    'Les appels sonores et réseau ne prouvent ni leur réception ni le résultat de la pose ou de la réparation.',
    'P1 : information principale ou effet de jeu ; P2 : repère complémentaire ; P3 : complément ou variante.',
]


def witnesses(names):
    """Only a real unittest success counts. Skip, setup failure and subtest failure do not."""
    from test_hud_parity import InteractionReplay

    results = {WITNESS + name: 'non exécuté' for name in names}

    class Recorder(unittest.TestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            results[test.id()] = 'ok'

    suite = unittest.TestSuite(InteractionReplay(name) for name in sorted(names))
    result = Recorder()
    suite.run(result)
    for test, _ in result.skipped:
        results[test.id()] = 'ignoré'
    for test, _ in result.failures + result.errors:
        name = test.id()
        if name in results:
            results[name] = 'échec'
    return results


def collect(report):
    missing = [key for key in ('KYOHUD_PD2_LUA', 'BLT28') if not os.getenv(key)]
    if missing:
        raise ValueError('Variables requises : ' + ', '.join(missing))
    import lupa
    from lupa.luajit21 import LuaError, LuaRuntime
    from hud_parity.replay import CONTEXT, MODULES, RUNTIME_FILES, SCENES, Reference, git, replay, runtime_digest

    ref = Reference(Path(os.environ['KYOHUD_PD2_LUA']), Path(os.environ['BLT28']))
    context = report['context']
    context.update(kyohud=git(ROOT, 'rev-parse', 'HEAD'), pd2=ref.revision,
                   hooks_sha256=ref.hooks_hash, engine=LuaRuntime().eval('jit.version'), lupa=lupa.__version__,
                   required_script=CONTEXT, modules=list(MODULES), scenes=len(SCENES),
                   runtime_sha256=runtime_digest(),
                   modified=git(ROOT, 'status', '--porcelain', '--', *RUNTIME_FILES).splitlines())
    for signal, row in zip(SIGNALS, report['signals']):
        row['sources'] = [dict(ref.location(key), revision=ref.revision) for key in signal.sources]
    try:
        stock, mod = replay(ref, False), replay(ref, True)
    except LuaError as error:
        raise ValueError('Échec du rejeu LuaJIT : ' + str(error).splitlines()[0]) from error
    context['relays'] = ref.owners[True]
    report['samples'] = {'vanilla': stock, 'kyohud': mod}
    context['points'] = len(stock)
    expected = {point for signal in SIGNALS for point in signal.points}
    for arm, trace in report['samples'].items():
        mismatch = expected.symmetric_difference(trace)
        if mismatch:
            raise ValueError(f"{arm} : points absents du rejeu ou du catalogue : {', '.join(sorted(mismatch))}")
        for point, frame in trace.items():
            validate_frame(arm, point, frame)
    report['tests'] = witnesses({s.witness for s in SIGNALS if s.witness})
    if runtime_digest() != context['runtime_sha256']:
        raise ValueError('Sources KyoHUD modifiées pendant les mesures')
    for signal, row in zip(SIGNALS, report['signals']):
        row.update(evaluate(signal, stock, mod))
        proven = report['tests'].get(row['witness']) == 'ok'
        if signal.witness and not proven:
            row['issues'].append('Témoin non validé : ' + signal.witness)
            row['status'] = 'uncovered'
        if signal.probe and (row['status'] == 'uncovered' or not proven):
            report['errors'].append(signal.id + ' : ' + '; '.join(row['issues']))


def audit():
    rows = [dict(id=s.id, title=s.title, impact=s.impact, scenario=asdict(s.scenario),
                 sources=[{'symbol': name} for name in s.sources], route=s.route, primitive=s.primitive,
                 expected=s.expected, points=list(s.points), witness=WITNESS + s.witness if s.witness else '',
                 status='uncovered',
                 issues=[], observations={}) for s in SIGNALS]
    report = dict(schema=SCHEMA, context={}, signals=rows, errors=[], tests={}, limits=LIMITS, samples={})
    try:
        validate(SIGNALS)
        collect(report)
    except (ImportError, OSError, ValueError, RuntimeError, AssertionError, KeyError) as error:
        report['errors'].append(f'{type(error).__name__} : {error}')
    report['counts'] = {key: sum(r['status'] == key for r in rows) for key in LABELS}
    return report


def exit_code(report):
    return 2 if report['errors'] else int(bool(report['counts']['loss']))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='Répertoire des rapports locaux')
    parser.add_argument('--compare', type=Path, help='Rapport JSON ou référence compacte à comparer')
    parser.add_argument('--snapshot', type=Path, help='Créer une référence compacte (nouveau fichier uniquement)')
    args = parser.parse_args(argv)
    try:
        outputs = [args.output / name for name in ('report.json', 'report.md')]
        if any(p.is_symlink() or (p.exists() and p.stat().st_nlink > 1) for p in outputs):
            raise ValueError('Sortie liée à un autre fichier : choisir un répertoire distinct.')
        destinations = {p.resolve() for p in outputs}
        if (args.compare and args.compare.resolve() in destinations) or (
                args.snapshot and (args.snapshot.exists() or args.snapshot.resolve() in destinations)):
            raise ValueError('Référence protégée : choisir un autre fichier ou répertoire de sortie.')
    except (OSError, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    report = audit()
    if args.compare and not report['errors']:
        try:
            report['comparison'] = compare(report, json.loads(args.compare.read_text('utf-8-sig')))
            manual = ('uncovered', 'in_game')
            for name, change in report['comparison']['changes'].items():
                before, after = change['before'], change['after']
                if after is None or (before and before not in manual and after in manual):
                    report['errors'].append(f'Comparaison : couverture perdue pour {name}')
        except (ValueError, OSError) as error:
            report['errors'].append('Comparaison : ' + str(error))
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                          sort_keys=True, allow_nan=False) + '\n', 'utf-8')
        (args.output / 'report.md').write_text(markdown(report), 'utf-8')
        if args.snapshot and not report['errors']:
            data = json.dumps(snapshot(report), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
            with args.snapshot.open('x', encoding='utf-8', newline='\n') as target:
                target.write(data + '\n')
    except (ValueError, OSError) as error:
        print('Rapport non écrit :', error, file=sys.stderr)
        return 2
    for error in report['errors']:
        print(error, file=sys.stderr)
    print(args.output / 'report.md')
    if 'comparison' in report:
        print('Signaux modifiés, ajoutés ou retirés :', len(report['comparison']['changes']))
    if not report['errors']:
        print(' · '.join(f'{LABELS[key]} : {n}' for key, n in report['counts'].items()))
    for row in sorted(report['signals'], key=lambda item: (item['impact'], item['id'])):
        if row['status'] == 'loss':
            print(row['impact'], row['id'], ' / '.join(row['issues']))
    return exit_code(report)


if __name__ == '__main__':
    sys.exit(main())
