"""Run the actual Mossrail controller course command on bounded geometry."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def solid(id_, lo, hi, velocity=(0, 0, 0)):
    return dict(id=id_, lo=lo, hi=hi, velocity=list(velocity))


def zone(id_, lo, hi, kind):
    return dict(id=id_, lo=lo, hi=hi, kind=kind)


def step(repeat=1, *, buttons=(), **values):
    return dict(repeat=repeat, buttons=list(buttons), **values)


FLOOR = solid('floor', [-1000, -100, -1000], [1000, 0, 1000])


def course(inputs, *, start=(0, 0, 0), mode='side', solids=(FLOOR,), ramps=(), zones=()):
    return dict(schema='mossrail.controller-course/v1', mode=mode, start=list(start),
                world=dict(solids=list(solids), ramps=list(ramps), zones=list(zones)), inputs=inputs)


class ControllerCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-controller-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, model):
        source = self.root / 'course.json'
        source.write_text(json.dumps(model))
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'controller',
                                 'run', '--course', source.name], capture_output=True, timeout=15)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
        self.assertEqual(list(self.root.iterdir()), [source])
        return result

    def frames(self, model):
        process = self.cli(model)
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        report = json.loads(process.stdout)
        self.assertEqual(report['schema'], 'mossrail.controller-report/v1')
        self.assertEqual(report['mode'], model['mode'])
        frames = report['frames']
        self.assertEqual(len(frames), sum(row['repeat'] for row in model['inputs']))
        return frames

    def test_fast_motion_is_swept_and_replay_deterministic(self):
        wall = solid('wall', [100, -25, -90], [104, 150, 90])
        model = course([step(), step(knockback=[500, 0, 0])], solids=[FLOOR, wall])
        rows = self.frames(model)
        self.assertTrue(rows[0]['grounded'])
        self.assertEqual(rows[1]['pos'], [84, 0, 0])
        self.assertEqual(rows[1]['velocity'][0], 0)
        self.assertEqual((rows[1]['contacts']['x']['id'], rows[1]['contacts']['x']['normal']),
                         ('wall', -1))
        self.assertEqual(self.cli(model).stdout, self.cli(model).stdout)
        reverse = course([step(), step(knockback=[-500, 0, 0])], start=(150, 0, 0),
                         solids=[FLOOR, wall])
        rows = self.frames(reverse)
        self.assertEqual(rows[1]['pos'], [120, 0, 0])
        self.assertEqual(rows[1]['contacts']['x']['normal'], 1)

    def test_floor_ceiling_sweep_and_landing(self):
        ceiling = solid('ceiling', [-80, 85, -80], [80, 91, 80])
        model = course([step(), step(buttons=['jump']), step(14)], solids=[FLOOR, ceiling])
        rows = self.frames(model)
        self.assertTrue(rows[0]['grounded'])
        self.assertEqual(rows[1]['action'], 'jump')
        self.assertTrue(any(row['pos'][1] > 0 for row in rows))
        self.assertEqual(max(row['pos'][1] for row in rows), 25)
        self.assertEqual(rows[-1]['pos'][1], 0)
        self.assertTrue(rows[-1]['grounded'])

    def test_flight_camera_and_volume_actions(self):
        model = course([step(7, x=1, y=1, z=1)], mode='flight', solids=())
        rows = self.frames(model)
        self.assertEqual(rows[-1]['action'], 'flight')
        self.assertFalse(rows[-1]['grounded'])
        self.assertTrue(all(v > 0 for v in rows[-1]['pos']))
        self.assertEqual(len(set(rows[-1]['pos'])), 1)
        self.assertNotEqual(rows[-1]['camera'], self.frames(course([step()]))[0]['camera'])
        volumes = [
            zone('pool', [-50, -10, -50], [50, 120, 50], 'water'),
            zone('shaft', [150, 0, -50], [250, 120, 50], 'ladder'),
        ]
        swimmers = self.frames(course([step(3, y=1)], zones=volumes))
        climbers = self.frames(course([step(3, y=1, buttons=['climb'])],
                                      start=(200, 0, 0), zones=volumes))
        self.assertEqual(swimmers[-1]['action'], 'swim')
        self.assertEqual(climbers[-1]['action'], 'climb')
        self.assertGreater(swimmers[-1]['pos'][1], 0)
        self.assertGreater(climbers[-1]['pos'][1], 0)

    def test_coyote_and_buffer_windows_observed_against_no_input(self):
        platform = solid('platform', [-90, -30, -50], [40, 0, 50])
        opening = [step(), step(root_motion=[75, 0, 0])]
        neutral = self.frames(course([*opening, step(10)], solids=[platform]))
        leaving = next(i for i, row in enumerate(neutral) if not row['grounded'])
        self.assertGreaterEqual(leaving, 1)
        coyote = self.frames(course([*opening, step(buttons=['jump']), step(3)], solids=[platform]))
        self.assertEqual(coyote[2]['action'], 'coyote_jump')
        self.assertGreater(coyote[2]['pos'][1], neutral[2]['pos'][1])
        expired = self.frames(course([*opening, step(10), step(buttons=['jump'])], solids=[platform]))
        self.assertNotIn(expired[-1]['action'], ('jump', 'coyote_jump'))
        self.assertLess(expired[-1]['pos'][1], expired[-2]['pos'][1])

        dropping = self.frames(course([step(24)], start=(0, 115, 0)))
        first_landing = next(i for i, row in enumerate(dropping) if row['grounded'])
        self.assertGreater(first_landing, 1)
        buffered = self.frames(course([step(first_landing-1), step(buttons=['jump']), step(6)],
                                       start=(0, 115, 0)))
        self.assertLess(buffered[first_landing-1]['velocity'][1], 0)
        bounced = next(i for i, row in enumerate(buffered[first_landing:], first_landing)
                       if row['action'] == 'jump')
        self.assertLessEqual(bounced, first_landing+2)
        self.assertGreater(buffered[bounced]['pos'][1], 0)
        self.assertEqual(dropping[bounced]['pos'][1], 0)

    def test_support_tracks_ramp_and_moving_platform(self):
        pallet = solid('pallet', [-64, -8, -64], [64, 0, 64], velocity=(2, 0, 0))
        carried = self.frames(course([step(12)], solids=[pallet]))
        self.assertEqual([row['pos'] for row in carried], [[2*i, 0, 0] for i in range(1, 13)])
        self.assertTrue(all(row['grounded'] and row['contacts']['y']['id'] == 'pallet'
                            for row in carried))
        ramp = dict(id='pitch', lo=[0, 0, -60], hi=[200, 40, 60], axis='x', rise='positive')
        uphill = self.frames(course([step(6, x=1)], ramps=[ramp]))
        for row in uphill:
            x, y, z = row['pos']
            self.assertEqual(y, x * 40 // 200)
            self.assertEqual(z, 0)
            self.assertEqual(row['contacts']['y']['id'], 'pitch')

    def test_wall_jump_slide_and_grapple_are_resolved_moves(self):
        wall = solid('tall', [100, -10, -100], [135, 300, 100])
        rows = self.frames(course([step(4, x=1),step(x=1,buttons=['jump'])],
                                  start=(84, 100, 0),solids=(FLOOR,wall)))
        self.assertTrue(all(row['pos'][0]==84 for row in rows[:-1]))
        self.assertEqual(rows[-2]['action'],'wall_slide')
        self.assertEqual(rows[-1]['action'],'wall_jump')
        self.assertLess(rows[-1]['pos'][0],84)
        self.assertGreater(rows[-1]['pos'][1],rows[-2]['pos'][1])
        volumes=(zone('anchor',[-10,-10,-10],[82,130,10],'grapple'),)
        rows=self.frames(course([step(buttons=['grab'])],zones=volumes))
        self.assertEqual(rows[0]['action'],'grapple')
        self.assertGreater(rows[0]['pos'][0],0)
        self.assertGreater(rows[0]['pos'][1],0)

    def test_mantle_vault_stairs_crouch_and_dash(self):
        ledge=solid('ledge',[100,0,-80],[230,70,80])
        for move in ('mantle','vault'):
            rows=self.frames(course([step(x=1,buttons=[move])],start=(84,0,0),solids=(FLOOR,ledge)))
            first=rows[0]
            self.assertEqual(first['action'],move)
            self.assertGreater(first['pos'][0],100)
            self.assertGreaterEqual(first['pos'][1],70)
            self.assertEqual(first['grounded'],move=='mantle')
        stair=solid('step',[100,0,-50],[140,12,50])
        ready=self.frames(course([step(root_motion=[50,0,0])],start=(84,0,0),solids=(FLOOR,stair)))
        self.assertEqual(ready[0]['action'],'step')
        self.assertEqual(ready[0]['pos'],[134,12,0])
        beam=solid('beam',[100,40,-50],[160,94,50])
        rows=self.frames(course([step(x=1),step(2,x=1,buttons=['crouch'],root_motion=[22,0,0]),step()],
                                start=(84,0,0),solids=(FLOOR,beam)))
        self.assertEqual(rows[0]['pos'][0],84)
        self.assertGreater(rows[-1]['pos'][0],100)
        self.assertEqual(rows[-1]['shape_height'],36)
        speed=self.frames(course([step(5,x=1,buttons=['run']),step(x=1,buttons=['slide']),
                                  step(3,x=1,buttons=['dash'])]))
        self.assertEqual(speed[4]['action'],'run')
        self.assertEqual(speed[5]['action'],'slide')
        self.assertEqual(speed[6]['action'],'dash')
        self.assertEqual(speed[6]['pos'][0]-speed[5]['pos'][0],64)
        self.assertNotEqual(speed[7]['action'],'dash')

    def test_camera_presets_and_three_dimensional_wall_axis(self):
        directions=set()
        for mode in ('side','top','isometric','first_person','third_person','flight'):
            row=self.frames(course([step(x=1,z=1)],mode=mode))[0]
            self.assertTrue(all(type(v) is int for v in row['camera']['position']))
            directions.add(tuple(row['camera']['direction']))
        # Some cameras have the same heading but independently authored eye offsets.
        self.assertGreaterEqual(len(directions),5)
        wall=solid('zWall',[-80,0,100],[80,300,140])
        rows=self.frames(course([step(2,z=1),step(z=1,buttons=['jump'])],
                                mode='third_person',start=(0,120,84),solids=(FLOOR,wall)))
        self.assertEqual(rows[-1]['action'],'wall_jump')
        self.assertEqual(rows[-1]['pos'][0],0)
        self.assertLess(rows[-1]['pos'][2],84)

    def test_invalid_input_and_world_are_typed(self):
        maximum_repeat = course([step(301)])
        bad_axis = course([step(x=2)])
        unknown_button = course([step(buttons=['not-an-action'])])
        bad_world = course([step()], solids=[FLOOR, copy.deepcopy(FLOOR)])
        for model in (maximum_repeat, bad_axis, unknown_button, bad_world):
            with self.subTest(model=model):
                result = self.cli(model)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b'')
                diagnostic = json.loads(result.stderr)['diagnostics'][0]
                self.assertTrue(diagnostic['code'].startswith('MR_CONTROLLER_'), diagnostic)


if __name__ == '__main__':
    unittest.main()
