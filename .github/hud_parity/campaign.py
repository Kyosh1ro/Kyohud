"""Opt-in R13 coverage. Replays produce evidence; a passing test alone never does."""
from dataclasses import asdict
import hashlib
import os
from pathlib import Path

from lupa.luajit21 import LuaError

from . import player, custody, crew, mission, objectives, assault, detection, pager, zones, combat, lifecycle, handoff
from .model import evaluate, validate
from .replay import git
from .report import sample_digest, validate_sample
from .witnesses import qualify, run as witnesses


ROOT = Path(__file__).resolve().parents[2]
DOMAINS = (player, custody, crew, mission, objectives, assault, detection, pager, zones, combat, lifecycle, handoff)
LIMITS = [
    'R13.1 garde ses propres limites : le détail des relais HUDManager ci-dessous concerne uniquement les interactions locales.',
    'Autres scènes : sous-ensembles de Lua du jeu et du manifeste, doublures Diesel. Chaque ligne ne vaut que pour les acteurs et instants cités.',
    'Les contrôles complémentaires sont des régressions nommées, pas de nouveaux signaux A/B. Ni les pixels, ni le réseau réel, ni les performances en jeu ne sont mesurés.',
    'P1 : information principale ou effet de jeu ; P2 : repère complémentaire ; P3 : complément ou variante.',
]


def fingerprint():
    digest = hashlib.sha256()
    files = [ROOT / 'mod.txt']
    for folder, pattern in (('lua', '*.lua'), ('loc', '*.json'), ('menu', '*.json')):
        files.extend(sorted((ROOT / folder).rglob(pattern)))
    for path in files:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b'\0')
        digest.update(path.read_text(encoding='utf-8-sig').encode() + b'\0')
    return digest.hexdigest()


def check_sources(ref):
    if (git(ref.checkout, 'rev-parse', 'HEAD') != ref.revision or
            git(ref.checkout, 'status', '--porcelain', '--', 'lib', 'core') or
            Path(os.environ['BLT28']).read_text(encoding='utf-8-sig') != ref.hooks):
        raise ValueError('Référence PAYDAY 2 ou SuperBLT modifiée pendant la campagne')


def locate(ref, paths, symbol):
    path = paths.get(symbol) or paths[symbol.partition(':')[0]]
    ref.method(path, symbol)
    return dict(ref.location(symbol), revision=ref.revision)


def extend(report, ref):
    check_sources(ref)
    context = report['context']
    context.update(scope='R13', runtime_sha256=fingerprint(),
                   modified=git(ROOT, 'status', '--porcelain', '--', 'lua', 'mod.txt', 'menu', 'loc').splitlines())
    report['limits'] = LIMITS.copy()
    samples = report['samples']
    signals = [s for module in DOMAINS for s in module.SIGNALS]
    validate(signals)
    if {s.id for s in signals}.intersection(row['id'] for row in report['signals']):
        raise ValueError('Identifiant R13.1 réutilisé')
    # Never publish a provisional verdict if a later domain aborts before
    # the campaign witnesses run. R13.1 has already qualified its own rows.
    rows = []
    for module in DOMAINS:
        expected = {key for signal in module.SIGNALS for key in signal.points}
        if expected.intersection(samples['vanilla']):
            raise ValueError(f'{module.__name__} : point de mesure réutilisé')
        for arm in ('vanilla', 'kyohud'):
            try:
                trace = module.replay(ref, arm == 'kyohud')
            except LuaError as error:
                raise ValueError(f'{module.__name__} · {arm} : échec du rejeu LuaJIT : {error}') from error
            if (not isinstance(trace, dict) or set(trace) != expected
                    or any(not isinstance(f, dict) or not f for f in trace.values())):
                raise ValueError(f'{module.__name__} · {arm} : trace incomplète ou hors catalogue')
            for point, frame in trace.items():
                validate_sample(arm, point, frame)
            samples[arm].update(trace)
        context['scenes'] += len({s.scenario for s in module.SIGNALS if s.probe})
        report['limits'].extend(getattr(module, 'LIMITS', ()))
        for signal in module.SIGNALS:
            row = asdict(signal)
            del row['probe'], row['success']
            row['points'] = list(signal.points)
            row['sources'] = [locate(ref, module.PATHS, symbol) for symbol in signal.sources]
            row.update(evaluate(signal, samples['vanilla'], samples['kyohud']))
            if signal.probe:
                row['samples_sha256'] = sample_digest(samples, signal.points)
            rows.append(row)
    context['points'] = len(samples['vanilla'])
    paths = sorted({src['file'] for row in report['signals'] + rows for src in row['sources']})
    git(ref.checkout, 'ls-files', '--error-unmatch', '--', *paths)
    results = witnesses(s.witness for s in signals if s.witness)
    check_sources(ref)
    if fingerprint() != context['runtime_sha256'] or git(ROOT, 'rev-parse', 'HEAD') != context['kyohud']:
        raise ValueError('Sources KyoHUD modifiées pendant les mesures')
    qualify(report, rows, results)
    report['signals'].extend(rows)
