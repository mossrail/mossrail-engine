"""End-to-end native timing capture, profiler formats, and budget gates."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
DEMO = ROOT / 'demos/portable/ronda-neon'
N = 12


class RuntimeProfiler(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-profiler-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / 'game'
        shutil.copytree(DEMO, self.project)
        migrated = self.command(self.project, 'project', 'migrate', '--id', 'profiler-test')
        self.assertEqual(migrated.returncode, 0, migrated.stderr.decode())
        full = json.loads((self.project / 'input.json').read_bytes())
        self.input = self.root / 'short-input.json'
        self.input.write_text(json.dumps({'events': [row for row in full['events'] if row['frame'] < N]}))

    @staticmethod
    def command(workspace, *args):
        return subprocess.run([ROOT / 'mossrail', '--workspace', workspace, '--engine', ENGINE, *args],
                              capture_output=True, timeout=75)

    def capture(self, *args, mode='headless', frames=N):
        return self.command(self.root, 'profiler', 'capture', '--project', 'game',
                            '--input', self.input.name, '--frames', str(frames),
                            '--mode', mode, *args)

    def native(self, name, *args):
        out = self.root / name
        result = subprocess.run([ENGINE, '--project', self.project, '--input', self.project / 'input.json',
                                 '--headless', '1', '--ecs', '1', '--frames', str(N), '--out', out, *args],
                                capture_output=True, timeout=35)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return out

    def report(self, process, returncode=0):
        self.assertEqual(process.returncode, returncode, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        doc = json.loads(process.stdout)
        self.assertEqual(doc['schema'], 'mossrail.profiler-report/v1')
        return doc

    def test_native_profile_is_opt_in_and_does_not_change_replay_bytes(self):
        before = self.native('plain')
        measured = self.native('measured', '--profile', '1')
        self.assertFalse((before / 'profile.json').exists())
        for name in ('telemetry.json', 'world.ecs.json'):
            self.assertEqual((before / name).read_bytes(), (measured / name).read_bytes())
        profile = json.loads((measured / 'profile.json').read_bytes())
        self.assertEqual(profile['schema'], 'mossrail.runtime-profile/v1')
        events = profile['events']
        parents = {e['tick']: e for e in events if e['phase'] == 'frame'}
        self.assertEqual(set(parents), set(range(N)))
        phases = Counter(e['phase'] for e in events)
        for phase in ('frame', 'step', 'physics_input'):
            self.assertEqual(phases[phase], N)
        self.assertEqual(phases['render'], 0)
        self.assertEqual(phases['audio_mix'], 0)
        self.assertTrue(any(e['duration_ns'] > 0 for e in events))
        for event in events:
            self.assertIsInstance(event['thread'], (str, int))
            self.assertGreaterEqual(event['duration_ns'], 0)
            self.assertGreaterEqual(event['start_ns'], 0)
            if event['tick'] < 0:
                continue
            parent = parents[event['tick']]
            self.assertGreaterEqual(event['start_ns'], parent['start_ns'])
            self.assertLessEqual(event['start_ns'] + event['duration_ns'],
                                 parent['start_ns'] + parent['duration_ns'])

    def test_json_report_and_absolute_budget_gate(self):
        digest = hashlib.sha256(self.input.read_bytes()).hexdigest()
        result = self.report(self.capture())
        self.assertIsNone(result['gpu'])
        self.assertEqual(hashlib.sha256(self.input.read_bytes()).hexdigest(), digest)
        profile = result['profile']
        self.assertEqual(profile['frames']['count'], N)
        self.assertEqual(profile['frames']['pacing']['count'], N - 1)
        self.assertGreater(profile['frames']['p95_ns'], 0)
        self.assertGreaterEqual(profile['frames']['max_ns'], profile['frames']['p95_ns'])
        self.assertEqual(profile['phases']['physics_input']['count'], N)
        self.assertEqual(profile['phases']['frame']['count'], N)
        self.assertNotIn('audio_mix', profile['phases'])
        self.assertEqual(len([row for row in profile['trace']['traceEvents'] if row['name'] == 'frame']), N)
        self.assertEqual(profile['flame_unit'], 'ns')
        exclusive = Counter()
        for row in profile['folded'].splitlines():
            label, count = row.rsplit(' ', 1)
            exclusive[label.split(';')[-1]] += int(count)
        self.assertTrue(any('frame;step;physics_input' in line for line in profile['folded'].splitlines()))
        self.assertEqual(exclusive, Counter({phase: stats['self_ns']
                                             for phase, stats in profile['phases'].items()}))
        resources = result['process']
        self.assertGreater(resources['wall_ns'], 0)
        self.assertGreater(resources['max_rss_bytes'], 0)
        self.assertGreater(resources['cpu_user_ns'] + resources['cpu_system_ns'], 0)
        gated = self.report(self.capture('--max-p95-ns', '0'), returncode=3)
        self.assertEqual(result['workload'], gated['workload'])
        self.assertFalse(gated['profile']['budget']['passed'])

    def test_chrome_and_folded_outputs_parse_as_real_samples(self):
        chrome = self.capture('--format', 'chrome')
        self.assertEqual(chrome.returncode, 0, chrome.stderr.decode())
        rows = json.loads(chrome.stdout)['traceEvents']
        frames = [r for r in rows if r['name'] == 'frame' and r['ph'] == 'X']
        self.assertEqual(len(frames), N)
        self.assertTrue(all(r['ts'] >= 0 and r['dur'] >= 0 for r in frames))
        self.assertTrue(all(r['tid'] == frames[0]['tid'] for r in frames))
        folded = self.capture('--format', 'folded')
        self.assertEqual(folded.returncode, 0, folded.stderr.decode())
        stack = [line.rsplit(' ', 1) for line in folded.stdout.decode().splitlines() if line]
        self.assertTrue(stack)
        self.assertTrue(any('frame' in label and int(value) > 0 for label, value in stack))
        self.assertTrue(all(int(value) >= 0 for _, value in stack))

    def test_offscreen_gpu_probe_only_when_requested(self):
        result = self.report(self.capture('--gpu', mode='offscreen'))
        gpu = result['gpu']
        self.assertTrue(gpu['backend'])
        self.assertTrue(gpu['workload_verified'])
        self.assertIsNone(gpu['hardware_gpu_ns'])
        self.assertIsNone(gpu['vram_bytes'])
        self.assertEqual(gpu['clock'], 'GL_TIME_ELAPSED')
        self.assertTrue(gpu['elapsed_ns'] and all(value > 0 for value in gpu['elapsed_ns']))
        self.assertEqual(result['profile']['phases']['render']['count'], N)
        self.assertEqual(result['profile']['phases']['audio_mix']['count'], N)

    def test_baseline_is_bound_to_identical_workload_and_mode(self):
        first = self.capture()
        baseline = self.report(first)
        (self.root / 'baseline.json').write_bytes(first.stdout)
        second = self.report(self.capture('--baseline', 'baseline.json'))
        self.assertEqual(second['workload'], baseline['workload'])
        self.assertEqual(second['profile']['budget']['prior_p95_ns'], baseline['profile']['frames']['p95_ns'])
        comparison = self.capture('--baseline', 'baseline.json', '--max-regression-ppm', '0')
        gated = self.report(comparison, returncode=comparison.returncode)['profile']
        prior = baseline['profile']['frames']['p95_ns']
        observed = ((gated['frames']['p95_ns'] - prior) * 1_000_000 + prior - 1) // prior
        self.assertEqual(gated['budget']['regression_ppm'], observed)
        self.assertEqual(gated['budget']['checks'], [
            {'id': 'max_regression_ppm', 'limit': 0, 'observed': observed, 'passed': observed <= 0}
        ])
        self.assertEqual(comparison.returncode, 0 if observed <= 0 else 3)
        for variant in ({'frames': N+1}, {'mode': 'offscreen'}):
            with self.subTest(variant=variant):
                mismatched = self.capture('--baseline', 'baseline.json', **variant)
                self.assertNotEqual(mismatched.returncode, 0)
                self.assertEqual(mismatched.stdout, b'')
                diagnostic = json.loads(mismatched.stderr)['diagnostics'][0]['code']
                self.assertTrue(diagnostic.startswith('MR_PROFIL'), diagnostic)


if __name__ == '__main__':
    unittest.main()
