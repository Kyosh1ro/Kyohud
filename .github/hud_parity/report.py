"""Portable evidence and comparisons. Neither format contains game source code."""
import hashlib
import json
import re

from .interaction import validate_frame
from .model import LABELS


SCHEMA = 1


def hex_id(value, size):
    return isinstance(value, str) and len(value) == size and re.fullmatch('[0-9a-f]+', value)


def validate_sample(arm, point, frame):
    # Reject the reading before it enters the report: a non-finite value
    # would prevent even the incomplete audit from being written as JSON.
    try:
        json.dumps(frame, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{arm} · {point} : mesure non sérialisable : {error}') from error


def sample_digest(samples, points):
    frames = {arm: {point: samples[arm][point] for point in points} for arm in ('vanilla', 'kyohud')}
    return hashlib.sha256(json.dumps(frames, sort_keys=True, allow_nan=False).encode()).hexdigest()


def evidence_digest(report, row):
    """Reject partial full reports instead of silently turning them into baselines."""
    name = row['id']
    sources = row.get('sources')
    fields = ('observations', 'issues', 'expected', 'primitive', 'points', 'route', 'scenario', 'witness')
    if (not all(key in row for key in fields) or not isinstance(sources, list) or not sources
            or not isinstance(row['issues'], list) or bool(row['issues']) != (row['status'] == 'loss')
            or not isinstance(row['points'], list) or not isinstance(row['witness'], str)
            or not isinstance(row['observations'], dict) or not isinstance(row['scenario'], dict)
            or not row['scenario'].get('block') or not all(isinstance(row[k], str) and row[k].strip()
                                                          for k in ('expected', 'primitive', 'route'))):
        raise ValueError(f'Contrat ou mesures incomplets : {name}')
    for source in sources:
        lines = source.get('lines') if isinstance(source, dict) else None
        if (not isinstance(lines, list) or len(lines) != 2 or not all(type(n) is int for n in lines)
                or not 1 <= lines[0] <= lines[1] or not source.get('file') or not source.get('symbol')
                or source.get('revision') != report['context']['pd2']):
            raise ValueError(f'Source non qualifiée : {name}')
    if row['status'] in ('in_game', 'uncovered'):
        if row['points'] or row['witness'] or row['observations']:
            raise ValueError(f'Signal manuel incohérent : {name}')
    else:
        tests = report.get('tests')
        if not isinstance(tests, dict) or not row['witness'] or tests.get(row['witness']) != 'ok':
            raise ValueError(f'Témoin non validé : {name}')
        for arm in ('vanilla', 'kyohud'):
            observations = row['observations'].get(arm)
            samples = report['samples'].get(arm)
            if (not isinstance(observations, dict) or not observations or not isinstance(samples, dict)
                    or not row['points'] or not all(isinstance(p, str) and isinstance(samples.get(p), dict)
                                                    and samples[p] for p in row['points'])):
                raise ValueError(f'Mesures {arm} absentes : {name}')
            if row['scenario']['block'] == 'Interaction':
                for point in row['points']:
                    validate_frame(arm, point, samples[point])
        if (report['context'].get('scope') == 'R13' or 'samples_sha256' in row) and row['scenario']['block'] != 'Interaction':
            if sample_digest(report['samples'], row['points']) != row.get('samples_sha256'):
                raise ValueError(f'Mesures brutes modifiées : {name}')
            fields += ('samples_sha256',)
    # Keep method identity, not incidental line shifts in unrelated code.
    evidence = {k: row[k] for k in fields}
    evidence['sources'] = [(src['file'], src['symbol']) for src in sources]
    raw = json.dumps(evidence, sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def snapshot(report):
    """Keep a small, deterministic baseline, not a second copy of the replay."""
    if (not isinstance(report, dict) or type(report.get('schema')) is not int or report['schema'] != SCHEMA
            or report.get('errors') != [] or not isinstance(report.get('context'), dict)
            or not isinstance(report.get('signals'), list) or not report['signals']):
        raise ValueError('Référence incomplète, en erreur ou de format incompatible')
    for field, size in (('kyohud', 40), ('pd2', 40), ('hooks_sha256', 64), ('runtime_sha256', 64)):
        if not hex_id(report['context'].get(field), size):
            raise ValueError(f'Référence sans provenance valide : {field}')
    full = 'samples' in report
    if full and not isinstance(report['samples'], dict):
        raise ValueError('Observations brutes absentes')
    entries = {}
    for row in report['signals']:
        if (not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id']
                or row['id'] in entries or not isinstance(row.get('status'), str) or row['status'] not in LABELS
                or row.get('impact') not in ('P1', 'P2', 'P3')):
            raise ValueError('Référence : signal invalide ou dupliqué')
        if full:
            digest = evidence_digest(report, row)
        elif set(row) == {'id', 'status', 'impact', 'digest'} and hex_id(row['digest'], 64):
            digest = row['digest']
        else:
            raise ValueError(f"Référence sans mesures : {row['id']}")
        entries[row['id']] = {k: row[k] for k in ('id', 'impact', 'status')} | {'digest': digest}
    return {'schema': SCHEMA, 'context': report['context'], 'errors': [],
            'signals': [entries[name] for name in sorted(entries)]}


def compare(report, prior):
    current, old = snapshot(report), snapshot(prior)
    for field in ('pd2', 'hooks_sha256'):
        if current['context'].get(field) != old['context'].get(field):
            raise ValueError(f'Comparaison non qualifiée : {field} différent ou absent')
    a, b = ({row['id']: row for row in data['signals']} for data in (old, current))
    changes = {}
    for name in sorted(a.keys() | b.keys()):
        before, after = a.get(name, {}), b.get(name, {})
        if before != after:
            changes[name] = {'before': before.get('status'), 'after': after.get('status'),
                             'impact_before': before.get('impact'), 'impact_after': after.get('impact'),
                             'evidence_changed': before.get('digest') != after.get('digest')}
    return {'reference': old['context'], 'changes': changes}


def visible_output(frame):
    parts = []
    for label in (frame['prompt'], frame['warning']):
        if label['visible']:
            rgb = label.get('rgb')
            color = 'rouge' if rgb == [1, .3, .3] else 'blanc' if rgb == [1, 1, 1] else str(rgb)
            parts.append(f"{label.get('text', '')} ({color})" if label['readable'] else 'texte illisible')
    circle = frame.get('circle')
    if circle and circle['readable']:
        parts.append('`' + circle.get('texture', '?').split('/')[-1] + '`')
    for key, name in (('fill', 'remplissage'), ('track', 'piste')):
        item = frame[key]
        if item['readable']:
            parts.append(f"{name} RVB {item.get('rgb')}")
    return ' · '.join(parts).replace('|', r'\|') or 'aucun signal lisible'


def placement_detail(samples):
    points = ('deploy.valid', 'deploy.invalid', 'deploy.restored',
              'tap_bad.before', 'tap_good.at', 'tap_bad.at', 'tap_bad.after')
    if not all(key in samples.get(arm, {}) for arm in ('vanilla', 'kyohud') for key in points):
        return []
    out = ['## Pose du sac de soins : ce qui reste après le dernier appel', '',
           'Consignes de test. À progression égale, le repère de la jauge est la texture du cercle ou '
           'la teinte de la piste et du remplissage. Ni le chrono ni l’icône du geste ne le remplacent.', '',
           '| Point | Pose | Temps écoulé | Vanilla | KyoHUD |', '|---|---|---|---|---|']
    for key in points:
        v, k = (samples[arm][key] for arm in ('vanilla', 'kyohud'))
        data = v['received']
        valid = 'valide' if data.get('valid') is True else 'interdite' if data.get('valid') is False else '?'
        t = data.get('current')
        time = f'{t:.2f} s'.replace('.', ',') if isinstance(t, (int, float)) else '?'
        out.append(f'| `{key}` | {valid} | {time} | {visible_output(v)} | {visible_output(k)} |')
    out.extend(['', 'Au seuil du mode `tap`, le jeu publie la validité, la largeur puis la nouvelle consigne. '
                'Ce dernier appel peut effacer le rouge avant la prochaine mise à jour. '
                'Un pas logique ne permet pas de déduire une durée visible à l’écran.', ''])
    return out


def markdown(report):
    context = report['context']
    rows = sorted(report['signals'], key=lambda row: (row['impact'], row['id']))
    title = 'campagne R13' if context.get('scope') == 'R13' else 'interactions locales'
    out = ['# Parité du HUD — ' + title, '']
    if report['errors']:
        out.extend(['**Audit incomplet. Aucune conclusion globale possible.**', ''])
        out.extend('- ' + message for message in report['errors'])
    else:
        out.extend([f"KyoHUD `{context['kyohud']}` · PAYDAY 2 `{context['pd2']}`", '',
                    f"{context['engine']} · Lupa {context['lupa']} · {context['scenes']} scénarios · "
                    f"{context['points']} observations par configuration · {len(report['tests'])} tests témoins.",
                    '', ' | '.join(f"{label} : {report['counts'][key]}" for key, label in LABELS.items())])
        if context['modified']:
            out.extend(['', '**Modifications locales sur les entrées KyoHUD :** ' + ', '.join(context['modified'])])
    out.extend(['', '## Écarts par impact', ''])
    losses = [row for row in rows if row['status'] == 'loss']
    if not losses:
        out.append('Bilan indisponible.' if report['errors'] else 'Aucune perte établie sur les signaux éprouvés.')
    for row in losses:
        out.extend([f"### {row['impact']} · {row['title']} (`{row['id']}`)", '', row['expected'], ''])
        out.extend('- ' + issue for issue in row['issues'])
        out.extend(['', '**Reproduire :** ' + row['scenario']['reproduce'], ''])
    if not report['errors']:
        out.extend(placement_detail(report['samples']))
    if 'comparison' in report:
        delta = report['comparison']
        out.extend(['', f"## Comparaison avec `{delta['reference']['kyohud']}`", ''])
        if not delta['changes']:
            out.append('Aucun changement de statut, d’impact ou de mesure.')
        for name, item in delta['changes'].items():
            sides = [f"{item['impact_' + side]} · {LABELS[item[side]]}" if item[side] else 'absent'
                     for side in ('before', 'after')]
            detail = ' (mesure ou contrat modifié)' if item['evidence_changed'] and all(
                item[k] for k in ('before', 'after')) else ''
            out.append(f"- `{name}` : {' → '.join(sides)}{detail}")
    out.extend(['', '## Portée et limites', ''])
    out.extend('- ' + note for note in report['limits'])
    out.extend(['', '## Catalogue', '', '| Impact | Signal | Information | Statut |', '|---|---|---|---|'])
    for row in rows:
        out.append(f"| {row['impact']} | `{row['id']}` | {row['title']} | {LABELS[row['status']]} |")
    out.extend(['', '## Conditions de reproduction', ''])
    scenarios = []
    for row in rows:
        scenario = row['scenario']
        if scenario not in scenarios:
            scenarios.append(scenario)
            out.extend([f"### S{len(scenarios)} · {scenario['block']} · {scenario['role']}", '',
                        scenario['condition'] + ' ' + scenario['reproduce'], '',
                        '- Horloge : ' + scenario['clock'], '- Retrait : ' + scenario['withdrawal'],
                        '- Repli : ' + scenario['fallback'], ''])
    if 'relays' in context:
        out.extend(['## Relais HUDManager actifs avec KyoHUD', '',
                    f"Sous-ensemble du contexte `{context['required_script']}`, après chargement et observation.", ''])
        for name, src in sorted(context['relays'].items()):
            out.append(f"- `{name}` → `{src['file']}:{src['line']}`")
        out.append('')
    out.extend(['## Chemins et preuves', '',
                'Les mesures par signal sont dans `report.json` → `signals[].observations`. '
                'Les primitives et les entrées avant comparaison sont dans `samples`.', ''])
    sources = {}
    for row in rows:
        refs = []
        for src in row['sources']:
            symbol = src['symbol']
            if symbol not in sources:
                sources[symbol] = len(sources) + 1, src
            refs.append('V' + str(sources[symbol][0]))
        out.extend([f"### `{row['id']}` · S{scenarios.index(row['scenario']) + 1}", '', row['expected'], '',
                    f"- Vanilla : {', '.join(refs)}.", f"- KyoHUD : {row['route']} → {row['primitive']}."])
        if row['witness']:
            out.append(f"- Témoin : `{row['witness']}` — {report['tests'].get(row['witness'], 'non exécuté')}.")
            out.append('- Points : ' + ', '.join(f'`{key}`' for key in row['points']) + '.')
        if row['issues']:
            out.extend('- ' + issue for issue in row['issues'])
        out.append('')
    out.extend(['## Index des sources vanilla', ''])
    for number, src in sources.values():
        where = 'référence non qualifiée'
        if 'lines' in src:
            start, end = src['lines']
            where = f"`{src['file']}:{start}–{end}`"
        out.append(f"- V{number} · `{src['symbol']}` — {where}")
    return '\n'.join(out) + '\n'
