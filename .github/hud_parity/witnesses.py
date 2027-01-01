"""Run exact witness methods independently of the HUD verdicts they qualify."""
from importlib import import_module
from itertools import groupby
import unittest


def run(names):
    results = dict.fromkeys(names, 'non exécuté')

    class Recorder(unittest.TestResult):
        def startTest(self, test):
            super().startTest(test)
            # No implicit success on a failed subtest or an expected failure.
            results[test.id()] = 'échec'

        def addSuccess(self, test):
            super().addSuccess(test)
            results[test.id()] = 'ok'

    # A class teardown can fail after every addSuccess. Isolate that fixture
    # without revoking evidence from unrelated classes in the same campaign.
    loader = unittest.TestLoader()
    for owner, group in groupby(sorted(results), key=lambda name: name.rpartition('.')[0]):
        # loadTestsFromName also accepts fixtures and calls arbitrary factories.
        # Only run a method discoverable on the named TestCase.
        module, _, cls = owner.rpartition('.')
        if not module:
            continue
        try:
            case = getattr(import_module(module), cls, None)
        except ImportError:
            continue
        if not isinstance(case, type) or not issubclass(case, unittest.TestCase):
            continue
        methods = set(loader.getTestCaseNames(case))
        suite = unittest.TestSuite()
        for name in group:
            method = name.rpartition('.')[2]
            if method in methods:
                test = case(method)
                if test.id() == name:
                    suite.addTest(test)
        ids = {test.id() for test in suite}
        result = Recorder()
        suite.run(result)
        for test, _ in result.skipped:
            if test.id() in ids:
                results[test.id()] = 'ignoré'
        # A subtest is itself a TestCase; a class fixture is not.
        if any(not isinstance(test, unittest.TestCase) for test, _ in result.errors + result.skipped):
            results.update(dict.fromkeys(ids, 'échec hors méthode'))
    return results


def qualify(report, rows, results):
    """Only a positive result for this exact ID can qualify a measured row."""
    if not isinstance(results, dict):
        results = {}
    for row in rows:
        name = row['witness']
        if not name:
            continue
        status = results.get(name, 'non exécuté')
        report['tests'][name] = status
        if status != 'ok':
            row['status'] = 'uncovered'
            row['issues'].append(f'Témoin non validé : {name} ({status})')
        if row['status'] == 'uncovered':
            report['errors'].append(row['id'] + ' : ' + '; '.join(row['issues']))
