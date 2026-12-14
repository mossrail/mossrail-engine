"""Integrate the local balance-model CLI, not the gameplay runtime."""
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'fixtures' / 'balance-lab'
BASE = FIXTURE / 'baseline.json'
CANDIDATE = FIXTURE / 'candidate.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def simulate(*opts, spec=BASE, trials=128, workspace=ROOT):
    return subprocess.run([ROOT / 'mossrail', '--workspace', workspace, 'balance', 'run',
                           '--spec', spec.relative_to(workspace), '--seed', '42',
                           '--trials', str(trials), *opts],
                          timeout=30, capture_output=True)


def candidate_opts():
    return ('--candidate', CANDIDATE.relative_to(ROOT))


class BalanceLab(unittest.TestCase):
    def report(self, run):
        self.assertEqual(run.returncode, 0, run.stderr.decode())
        self.assertEqual(run.stderr, b'')
        report = json.loads(run.stdout)
        self.assertEqual(report['schema'], 'mossrail.balance-report/v1')
        return report

    def test_repeatable_paired_report_and_unchanged_inputs(self):
        before = [sha(p) for p in (BASE, CANDIDATE)]
        baseline = self.report(simulate())
        run = simulate(*candidate_opts())
        paired = self.report(run)
        self.assertEqual(run.stdout, simulate(*candidate_opts()).stdout)
        self.assertEqual(before, [sha(p) for p in (BASE, CANDIDATE)])
        self.assertEqual((paired['seed'], paired['trials']), (42, 128))
        self.assertIsNone(baseline['comparison'])
        self.assertEqual(baseline['strategies'], paired['strategies'])
        self.assertEqual(set(paired['comparison']['strategies']), set(paired['strategies']))
        self.assertTrue(any(row['win_ppm'] != 0 for row in
                            paired['comparison']['strategies'].values()))

    def test_distributions_wallet_crafting_and_pareto(self):
        report = self.report(simulate())
        rows = report['strategies']
        self.assertGreaterEqual(len(rows), 2)
        front = set(report['pareto']['front'])
        self.assertTrue(front and front <= rows.keys())
        def vector(row):
            return row['win_ppm'], row['reached_ppm'], row['wallet']['p50']
        dominance = {
            name: sorted(other for other, value in rows.items()
                         if all(x >= y for x, y in zip(vector(value), vector(row)))
                         and vector(value) != vector(row))
            for name, row in rows.items()
        }
        self.assertEqual(dominance, report['pareto']['dominated_by'])
        self.assertEqual(front, {name for name, by in dominance.items() if not by})
        self.assertTrue(any(row['crafted']['sum'] > 0 for row in rows.values()))
        self.assertTrue(any(row['loot'] for row in rows.values()))
        for row in rows.values():
            with self.subTest(row=row):
                self.assertIn(row['win_ppm'], range(1_000_001))
                self.assertIn(row['reached_ppm'], range(1_000_001))
                self.assertGreaterEqual(row['wallet']['p50'], 0)
                self.assertGreaterEqual(row['ticks']['p95'], row['turns']['p95'])
                goal = row['goal_round']
                self.assertIn(goal['unreached_count'], range(129))
                if goal['unreached_count'] == 128:
                    self.assertIsNone(goal['p95'])
                else:
                    self.assertGreaterEqual(goal['p95'], 1)

    def test_controlled_outcome_loot_independence_and_xp_censoring(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = root / 'model.json'
            model = json.loads(BASE.read_bytes())
            model['progression'] = {'rank_xp': [0, 3], 'win_xp': [1, 0],
                                    'loss_xp': [0, 0], 'round_limit': 3}
            model['combat']['base'].update(enemy_hit_ppm=0, turn_limit=2)
            for power, hit_ppm in zip(model['combat']['powers'], [1_000_000, 0]):
                power.update(damage_formula=[48, 0], hit_curve=[[1, hit_ppm]])
            model['combat']['powers'].append({
                'id': 'slow', 'damage_formula': [24, 0],
                'hit_curve': [[1, 1_000_000]], 'guard_formula': [0, 0]})
            model['strategies'].append({**model['strategies'][0], 'id': 'slow', 'power': 'slow'})
            spec.write_text(json.dumps(model))
            run = simulate(spec=spec, workspace=root)
            report = self.report(run)
            win = report['strategies']['assalto']
            loss = report['strategies']['vigilia']
            self.assertEqual((win['win_ppm'], win['reached_ppm']), (1_000_000, 1_000_000))
            self.assertEqual((loss['win_ppm'], loss['reached_ppm']), (0, 0))
            self.assertEqual(win['goal_round']['p95'], 3)
            self.assertEqual(loss['goal_round']['unreached_count'], 128)
            self.assertIsNone(loss['goal_round']['p95'])
            slow = report['strategies']['slow']
            self.assertEqual(slow['win_ppm'], 1_000_000)
            self.assertGreater(slow['turns']['p95'], win['turns']['p95'])
            self.assertEqual(win['loot'], slow['loot'])
            self.assertEqual(sum(win['loot'].values()), 3 * 128)
            self.assertEqual(sum(loss['loot'].values()), 0)
            gate = simulate('--require-pass', spec=spec, workspace=root)
            self.assertEqual(gate.returncode, 3, gate.stderr.decode())
            self.assertEqual(gate.stdout, run.stdout)
            self.assertFalse(report['passed'])

    def test_mismatched_strategy_ids_and_invalid_numeric_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base, candidate = root / 'base.json', root / 'candidate.json'
            model = json.loads(BASE.read_bytes())
            base.write_bytes(BASE.read_bytes())

            def reject(path, obj, *args, trials=128):
                path.write_text(json.dumps(obj))
                result = simulate(*args, spec=base, workspace=root, trials=trials)
                self.assertNotEqual(result.returncode, 0, result.stdout.decode())
                self.assertEqual(result.stdout, b'')
                return json.loads(result.stderr)['diagnostics'][0]['code']

            model['strategies'][0]['id'] = 'other'
            self.assertEqual(reject(candidate, model, '--candidate', candidate.name), 'MR_BALANCE_PAIR')
            model = json.loads(BASE.read_bytes())
            model['economy']['starting_money'] = 1_000_000_001
            self.assertEqual(reject(base, model), 'MR_BALANCE_MARKET')
            model['economy']['starting_money'] = 0
            model['progression']['round_limit'] = 64
            self.assertEqual(reject(base, model, trials=4096), 'MR_BALANCE_BUDGET')

    def test_csv_has_strategy_data_and_boundaries_reject(self):
        run = simulate(*candidate_opts(), '--format', 'csv')
        self.assertEqual(run.returncode, 0, run.stderr.decode())
        rows = {(row['experiment'], row['strategy']): row
                for row in csv.DictReader(io.StringIO(run.stdout.decode()))}
        report = self.report(simulate(*candidate_opts()))
        self.assertEqual(set(rows), {(label, strategy)
                                    for label in ('baseline', 'candidate', 'delta')
                                    for strategy in report['strategies']})
        for name, baseline in report['strategies'].items():
            candidate = report['candidate']['strategies'][name]
            delta = report['comparison']['strategies'][name]
            self.assertEqual(int(rows['baseline', name]['win_ppm']), baseline['win_ppm'])
            self.assertEqual(int(rows['candidate', name]['win_ppm']), candidate['win_ppm'])
            self.assertEqual(int(rows['delta', name]['win_ppm']), candidate['win_ppm'] - baseline['win_ppm'])
            self.assertEqual(int(rows['delta', name]['crafted_sum']), delta['crafted_sum'])
            self.assertEqual(json.loads(rows['delta', name]['loot']), delta['loot'])
        for count in (0, 4097):
            with self.subTest(count=count):
                failure = simulate(trials=count)
                self.assertNotEqual(failure.returncode, 0)
                self.assertEqual(failure.stdout, b'')


if __name__ == '__main__':
    unittest.main()
