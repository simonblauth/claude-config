import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / 'skills' / 'autonomous-research-loop' / 'scripts' / 'ledger.py'


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / 'ledger.json'

    def run_ledger(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)

    def ok(self, *args):
        result = self.run_ledger(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def status(self):
        return json.loads(self.ok('status', self.path))

    def test_a_new_ledger_has_its_whole_limit_left(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        self.assertEqual(self.status(), {'limit': 100.0, 'unit': 'EUR', 'spent': 0.0, 'reserved': 0.0,
                                         'left': 100.0, 'open': []})

    def test_init_refuses_to_replace_a_ledger(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        self.ok('reserve', self.path, 30, '--label', 'unit 1')
        result = self.run_ledger('init', self.path, '--limit', 1000, '--unit', 'EUR')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.status()['limit'], 100.0)
        self.assertEqual(self.status()['reserved'], 30.0)

    def test_a_reservation_holds_its_amount_until_it_is_settled(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        entry = self.ok('reserve', self.path, 30, '--label', 'unit 1')
        status = self.status()
        self.assertEqual((status['reserved'], status['left']), (30.0, 70.0))
        self.assertEqual(status['open'], [{'id': entry, 'label': 'unit 1', 'reserved': 30.0}])
        self.ok('settle', self.path, entry, 12.5)
        status = self.status()
        self.assertEqual((status['spent'], status['reserved'], status['left']), (12.5, 0.0, 87.5))
        self.assertEqual(status['open'], [])

    def test_a_reservation_past_the_limit_is_refused_and_not_recorded(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        self.ok('reserve', self.path, 60, '--label', 'unit 1')
        result = self.run_ledger('reserve', self.path, 41, '--label', 'unit 2')
        self.assertEqual(result.returncode, 1)
        self.assertIn('40', result.stderr)
        self.assertEqual(self.status()['reserved'], 60.0)
        self.ok('reserve', self.path, 40, '--label', 'unit 2')

    def test_spending_past_a_reservation_counts_in_full(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        entry = self.ok('reserve', self.path, 60, '--label', 'unit 1')
        self.ok('settle', self.path, entry, 110)
        self.assertEqual(self.status()['left'], -10.0)
        self.assertEqual(self.run_ledger('reserve', self.path, 1, '--label', 'unit 2').returncode, 1)

    def test_a_run_that_never_started_settles_at_nothing(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        entry = self.ok('reserve', self.path, 60, '--label', 'unit 1')
        self.ok('settle', self.path, entry, 0)
        status = self.status()
        self.assertEqual((status['spent'], status['reserved'], status['left'], status['open']), (0.0, 0.0, 100.0, []))

    def test_an_entry_settles_once(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        entry = self.ok('reserve', self.path, 60, '--label', 'unit 1')
        self.ok('settle', self.path, entry, 10)
        self.assertEqual(self.run_ledger('settle', self.path, entry, 0).returncode, 2)
        self.assertEqual(self.run_ledger('settle', self.path, 'nope', 0).returncode, 2)
        self.assertEqual(self.status()['spent'], 10.0)

    def test_amounts_must_be_real_numbers(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        for amount in ('0', '-5', 'nan', 'inf'):
            self.assertEqual(self.run_ledger('reserve', self.path, amount, '--label', 'x').returncode, 2, amount)
        entry = self.ok('reserve', self.path, 10, '--label', 'unit 1')
        for amount in ('-1', 'nan'):
            self.assertEqual(self.run_ledger('settle', self.path, entry, amount).returncode, 2, amount)
        self.assertEqual(self.status()['reserved'], 10.0)

    def test_without_a_ledger_nothing_is_reserved(self):
        result = self.run_ledger('reserve', self.path, 1, '--label', 'x')
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.path.exists())

    def test_an_amount_that_exactly_fits_is_reserved(self):
        for limit, first, second in ((10, '9.9', '0.1'), ('0.3', '0.1', '0.2')):
            path = Path(self.dir.name) / f'exact-{limit}.json'
            self.ok('init', path, '--limit', limit, '--unit', 'EUR')
            self.ok('reserve', path, first, '--label', 'a')
            self.ok('reserve', path, second, '--label', 'b')
            self.assertEqual(json.loads(self.ok('status', path))['left'], 0.0)
            self.assertEqual(self.run_ledger('reserve', path, '0.01', '--label', 'c').returncode, 1)

    def test_a_ledger_that_cannot_be_read_is_not_a_spent_budget(self):
        broken = ('{"limit": 100, "unit": "EUR", "entries": [],}', '{"limit": 100, "unit": "EUR"}',
                  '{"limit": "a lot", "unit": "EUR", "entries": []}', '[]',
                  '{"limit": 100, "unit": "EUR", "entries": [{"id": "r1"}]}',
                  '{"limit": 100, "unit": "EUR", "entries": {}}', '{"limit": 100, "unit": "EUR", "entries": ""}',
                  '{"limit": 1' + '0' * 400 + ', "unit": "EUR", "entries": []}',
                  '{"limit": 100, "unit": "EUR", "entries": [3]}')
        for text in broken:
            self.path.write_text(text)
            for command in (('reserve', self.path, 5, '--label', 'x'), ('status', self.path),
                            ('settle', self.path, 'r1', 1)):
                result = self.run_ledger(*command)
                self.assertEqual(result.returncode, 2, (text, command, result.stderr))
                self.assertNotIn('Traceback', result.stderr)
            self.assertEqual(self.path.read_text(), text)

    def test_a_ledger_whose_folder_takes_no_lock_is_not_a_spent_budget(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        self.path.parent.chmod(0o500)
        self.addCleanup(self.path.parent.chmod, 0o700)
        result = self.run_ledger('reserve', self.path, 5, '--label', 'x')
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_reservations_from_several_sessions_never_pass_the_limit(self):
        self.ok('init', self.path, '--limit', 100, '--unit', 'EUR')
        runs = [subprocess.Popen([sys.executable, str(SCRIPT), 'reserve', str(self.path), '30', '--label', f'r{i}'],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in range(8)]
        codes = sorted(run.wait() for run in runs)
        for run in runs:
            run.stdout.close()
            run.stderr.close()
        self.assertEqual(codes, [0, 0, 0, 1, 1, 1, 1, 1])
        status = self.status()
        self.assertEqual(status['reserved'], 90.0)
        self.assertEqual(len({entry['id'] for entry in status['open']}), 3)


if __name__ == '__main__':
    unittest.main()
