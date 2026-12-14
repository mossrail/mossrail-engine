"""E2E real native replay lanes from equivalent read-only device plans."""
import copy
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
DEVICES = ('keyboard', 'gamepad', 'mouse', 'touch', 'virtual')


def encode_device(device, keys):
    x = 1000 * (int('right' in keys) - int('left' in keys))
    y = 1000 * (int('down' in keys) - int('up' in keys))
    if device == 'mouse':
        return dict(dx=x, dy=y, primary='interact' in keys, secondary='jump' in keys)
    if device == 'gamepad':
        return dict(x=x, y=y, a='jump' in keys, b='interact' in keys)
    return list(keys)


def sha_files(folder):
    return {str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(folder.rglob('*')) if path.is_file()}


class GameplaySimCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-gameplay-sim-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / 'game'
        shutil.copytree(DEMO, self.project)
        migrated = self.execute(self.project, 'project', 'migrate', '--id', 'gameplay-sim-fixture')
        self.assertEqual(migrated.returncode, 0, migrated.stderr.decode())
        self.source = json.loads((DEMO / 'input.json').read_bytes())['events']
        self.plan = dict(schema='mossrail.gameplay-sim/v1', ticks=200, checkpoint=100, seed=42,
                         network=dict(latency=0, jitter=0, loss_ppm=0),
                         players=[dict(id=device, events=[
                             dict(frame=event['frame'], device=device,
                                  state=encode_device(device, event['keys'])) for event in self.source
                         ]) for device in DEVICES],
                         playback=[dict(op='seek', tick=18), dict(op='step', ticks=1),
                                   dict(op='pause'), dict(op='play', count=2, stride=1, rate='slow'),
                                   dict(op='play', count=2, stride=2, rate='normal'),
                                   dict(op='play', count=2, stride=3, rate='fast'),
                                   dict(op='step', ticks=-1)])

    def execute(self, workspace, *args):
        return subprocess.run([ROOT / 'mossrail', '--workspace', workspace, '--engine', ENGINE, *args],
                              capture_output=True, timeout=120)

    def simulate(self, model):
        plan = self.root / 'plan.json'
        plan.write_text(json.dumps(model))
        before = sha_files(self.root)
        process = self.execute(self.root, 'simulate', 'gameplay', '--plan', 'plan.json',
                               '--project', self.project.name)
        self.assertEqual(before, sha_files(self.root))
        return process

    def report(self, model):
        process = self.simulate(model)
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        result = json.loads(process.stdout)
        self.assertEqual(result['schema'], 'mossrail.gameplay-sim-report/v1')
        self.assertEqual(result['engine_sha256'], hashlib.sha256(ENGINE.read_bytes()).hexdigest())
        return result

    def test_five_devices_replay_identical_isolated_native_worlds(self):
        result = self.report(self.plan)
        lanes = result['lanes']
        self.assertEqual(set(lanes), set(DEVICES))
        canonical = lanes['keyboard']['canonical_events']
        self.assertEqual([row['frame'] for row in canonical], [row['frame'] for row in self.source])
        baseline = lanes['keyboard']['native']
        self.assertEqual(len(baseline['frames']), 200)
        self.assertTrue(baseline['frames'][178]['goal'])
        self.assertFalse(baseline['frames'][177]['goal'])
        expected_ticks = [18, 19, 19, 19, 20, 22, 24, 30, 36, 35]
        self.assertEqual([visit['tick'] for visit in result['playback']], expected_ticks)
        self.assertEqual([visit['rate'] for visit in result['playback']],
                         [None, None, None, 'slow', 'slow', 'normal', 'normal', 'fast', 'fast', None])
        self.assertEqual([visit['from'] for visit in result['playback']], [0, *expected_ticks[:-1]])
        for visit in result['playback']:
            frame = baseline['frames'][visit['tick']]
            wire = (json.dumps(frame, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
            expected = {'sha256': hashlib.sha256(wire).hexdigest(),
                        'events': frame['events'], 'goal': frame['goal']}
            self.assertEqual(visit['snapshots'], {name: expected for name in DEVICES})
        self.assertTrue(any(event['type'] == 'interact' for event in baseline['frames'][19]['events']))
        race = result['race']
        self.assertEqual(race['world_model'], 'independent-worlds')
        self.assertEqual(race['finish_order'], sorted(DEVICES))
        self.assertEqual(race['uncompleted'], [])
        self.assertEqual(race['coordinates_observed'], {name: 200 for name in DEVICES})
        self.assertEqual(len(race['ghost_overlaps']), 200)
        self.assertEqual(race['ghost_overlaps'][178]['lanes'], sorted(DEVICES))
        for name, lane in lanes.items():
            with self.subTest(device=name):
                self.assertEqual(race['lanes'][name]['first_goal_tick'], 178)
                self.assertEqual(lane['canonical_events'], canonical)
                self.assertEqual(lane['controls']['events'], canonical)
                self.assertEqual(lane['network']['delivered'], len(canonical))
                self.assertEqual(lane['network']['lost'], 0)
                self.assertEqual(lane['native']['frames'], baseline['frames'])
                self.assertTrue(lane['native']['checkpoint']['frames_equal'])
                self.assertTrue(lane['native']['checkpoint']['ecs_equal'])

    def test_virtual_packet_loss_and_latency_change_native_replay(self):
        baseline = {**self.plan, 'players': self.plan['players'][:1]}
        perturbed = {**baseline, 'network': dict(latency=7, jitter=2, loss_ppm=300_000)}
        reference = self.report(baseline)['lanes']['keyboard']
        result = self.report(perturbed)
        lane = result['lanes']['keyboard']
        self.assertEqual(lane['canonical_events'], reference['canonical_events'])
        self.assertEqual(lane['controls']['events'][:2],
                         [{'frame': 0, 'keys': []}, {'frame': 8, 'keys': ['right']}])
        receipt = lane['network']
        self.assertEqual((receipt['sent'], receipt['delivered'], receipt['lost']), (9, 7, 2))
        self.assertEqual([row['seq'] for row in receipt['packets'] if row['status'] == 'lost'], [2, 5])
        self.assertNotEqual(lane['native']['frames'][0], reference['native']['frames'][0])
        self.assertTrue(lane['native']['checkpoint']['frames_equal'])
        self.assertTrue(lane['native']['checkpoint']['ecs_equal'])
        self.assertEqual(result, self.report(perturbed))

    def test_bad_device_shape_and_checkpoint_are_rejected_without_writes(self):
        plans = [copy.deepcopy(self.plan), copy.deepcopy(self.plan)]
        plans[0]['players'][0]['events'][0]['state'] = ['not-native-input']
        plans[1]['checkpoint'] = plans[1]['ticks']
        for model in plans:
            process = self.simulate(model)
            self.assertNotEqual(process.returncode, 0)
            self.assertEqual(process.stdout, b'')
            code = json.loads(process.stderr)['diagnostics'][0]['code']
            self.assertTrue(code.startswith('MR_SIM'), code)

    def test_changed_sealed_source_is_not_executed(self):
        asset = self.project / 'project.json'
        with asset.open('ab') as changed:
            changed.write(b'\n')
        model = {**self.plan, 'players': self.plan['players'][:1]}
        process = self.simulate(model)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(process.stdout, b'')
        code = json.loads(process.stderr)['diagnostics'][0]['code']
        self.assertEqual(code, 'MR_SIM_NATIVE')


if __name__ == '__main__':
    unittest.main()
