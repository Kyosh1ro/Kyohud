"""Signal contracts. Only a qualified stock witness can establish a loss."""
from dataclasses import dataclass
from typing import Callable


LABELS = {
    'verified': 'Vérifié hors moteur', 'native': 'Natif conservé',
    'loss': 'Perte confirmée', 'intentional': 'Divergence volontaire documentée',
    'in_game': 'À valider en jeu', 'uncovered': 'Non couvert',
}


@dataclass(frozen=True)
class Scenario:
    block: str
    role: str
    condition: str
    clock: str
    withdrawal: str
    fallback: str
    reproduce: str


@dataclass(frozen=True)
class Signal:
    id: str
    title: str
    impact: str
    scenario: Scenario
    sources: tuple[str, ...]
    route: str
    primitive: str
    expected: str
    points: tuple[str, ...]
    probe: Callable | None
    witness: str
    success: str = 'verified'


def validate(signals):
    ids = set()
    for signal in signals:
        manual = signal.success in ('uncovered', 'in_game')
        if (not signal.id or signal.id in ids or not signal.sources or not signal.expected
                or not signal.primitive or not signal.route or not signal.title
                or not all(vars(signal.scenario).values()) or signal.impact not in ('P1', 'P2', 'P3')
                or signal.success not in LABELS or signal.success == 'loss'
                or len(signal.points) != len(set(signal.points))
                or (manual and (signal.probe or signal.witness or signal.points))
                or (not manual and not (callable(signal.probe) and signal.points and signal.witness))):
            raise ValueError(f'Contrat incomplet ou identifiant en double : {signal.id}')
        ids.add(signal.id)
    if not ids:
        raise ValueError('Catalogue vide')


def equivalent(value, expected):
    # Lua booleans are distinct from numbers even inside RPC argument lists.
    if isinstance(expected, list):
        return (isinstance(value, list) and len(value) == len(expected)
                and all(equivalent(a, b) for a, b in zip(value, expected)))
    if isinstance(expected, dict):
        return (isinstance(value, dict) and value.keys() == expected.keys()
                and all(equivalent(value[k], v) for k, v in expected.items()))
    return isinstance(value, bool) == isinstance(expected, bool) and value == expected


class InvalidMeasurement(ValueError):
    """The probe cannot interpret a required reading, not an observed HUD loss."""


class Evidence:
    def __init__(self):
        self.values = {}
        self.issues = []
        self.checks = 0

    def observe(self, key, value):
        if key in self.values:
            raise ValueError(f'Mesure en double : {key}')
        self.values[key] = value

    def expect(self, key, value, expected):
        self.observe(key, value)
        self.checks += 1
        if not equivalent(value, expected):
            if isinstance(expected, bool) and isinstance(value, bool):
                self.issues.append(f'{key} : ' + ('présent au lieu d’absent' if value else 'absent au lieu de présent'))
            else:
                self.issues.append(f'{key} : {value!r} au lieu de {expected!r}')


def evaluate(signal, stock, mod):
    result = {'status': 'uncovered', 'issues': [], 'observations': {}}
    if signal.probe is None:
        result['status'] = signal.success
        return result
    for arm, trace in [('vanilla', stock), ('kyohud', mod)]:
        missing = [key for key in signal.points if key not in trace]
        if missing:
            result['issues'] = [f'{arm} : observations absentes : {", ".join(missing)}']
            return result
        sample = Evidence()
        try:
            signal.probe(sample, {k: trace[k] for k in signal.points}, arm == 'kyohud')
        except (KeyError, InvalidMeasurement) as error:
            result['issues'] = [f'{arm} : mesure manquante ou invalide : {error}']
            return result
        if not sample.checks:
            result['issues'] = [f'{arm} : aucune mesure']
            return result
        result['observations'][arm] = sample.values
        if sample.issues:
            result['issues'] = [f'{arm} · {issue}' for issue in sample.issues]
            if arm == 'kyohud':
                result['status'] = 'loss'
            return result
    result['status'] = signal.success
    return result
