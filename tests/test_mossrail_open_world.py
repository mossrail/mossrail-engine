"""Open world streaming via the official local CLI, with authored numeric terrain."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def basic_plan():
    return {'schema': 'mossrail.open-world/v1', 'seed': 42, 'region_cells': 8, 'radius': 1,
            'budget': 9, 'terrain': {'sea_level': 0, 'amplitude': 6, 'road': [[-24, 6], [24, 6]],
                                     'river_z': -4, 'lake': {'x': 12, 'z': 12, 'radius': 3},
                                     'cave_ppm': 0},
            'camera': [[7, 1], [8, 1], [32, 32], [8, 1], [-1, 1], [0, 1]],
            'edits': [{'frame': 1, 'x': 8, 'z': 1, 'height': 14, 'material': 'clay'}],
            'weather': [{'tick': 0, 'kind': 'clear', 'intensity': 0},
                        {'tick': 3, 'kind': 'rain', 'intensity': 500}],
            'day_ticks': 12, 'season_ticks': 8}


class WorldStream(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-open-world-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def execute(self, model, *args):
        plan = self.root / 'plan.json'
        plan.write_text(json.dumps(model))
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'world-stream',
                                 'run', '--plan', plan.name, *args], capture_output=True, timeout=35)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        return result

    def report(self, model, *args):
        process = self.execute(model, *args)
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        report = json.loads(process.stdout)
        self.assertEqual(report['schema'], 'mossrail.open-world-report/v1')
        return report

    def fail_typed(self, model, *args):
        failure = self.execute(model, *args)
        self.assertNotEqual(failure.returncode, 0)
        self.assertEqual(failure.stdout, b'')
        diagnostic = json.loads(failure.stderr)['diagnostics'][0]
        self.assertTrue(diagnostic['code'].startswith(('MR_OPEN_WORLD', 'MR_REGION_')), diagnostic)
        return diagnostic['code']

    def test_world_plan_is_deterministic_and_uses_floor_division(self):
        model = basic_plan()
        report = self.report(model)
        self.assertEqual(self.execute(model).stdout, self.execute(model).stdout)
        frames = report['frames']
        self.assertEqual([row['center'] for row in frames],
                         [[0, 0], [1, 0], [4, 4], [1, 0], [-1, 0], [0, 0]])
        for row in frames:
            active = [tuple(value['region']) for value in row['active']]
            self.assertEqual(len(active), len(set(active)))
            self.assertLessEqual(len(active), model['budget'])
            self.assertIn(tuple(row['center']), active)
        self.assertTrue(frames[2]['unloaded'])
        self.assertTrue(frames[2]['loaded'])
        self.assertTrue(frames[1]['reused'])
        stats = report['stats']
        for field, records in [('loads', 'loaded'), ('evictions', 'unloaded'), ('reuses', 'reused')]:
            self.assertEqual(stats[field], sum(len(frame[records]) for frame in frames))
        self.assertEqual(stats['max_active'], 9)
        self.assertEqual(stats['misses'], 0)
        invalidated = [entry for entry in frames[1]['unloaded'] if entry['reason'] == 'invalidated']
        self.assertEqual({tuple(entry['region']) for entry in invalidated}, {(0, 0), (1, 0)})
        self.assertEqual(stats['invalidations'], 2)

    def test_seam_edit_persists_across_lod_unload_and_checkpoints(self):
        plan = basic_plan()
        report = self.report(plan)
        frames = report['frames']

        def by_region(frame):
            return {tuple(row['region']): row for row in frame['active']}

        def terrain(entry, x, z):
            match, = [s for s in entry['payload']['samples'] if (s['x'], s['z']) == (x, z)]
            return match

        before, edited, distant, returned, left, right = map(by_region, frames)
        self.assertNotIn((1, 0), distant)
        self.assertNotIn((0, 0), distant)
        self.assertNotEqual(terrain(before[(0, 0)], 8, 1)['height'], 14)
        for world in (edited, returned):
            a, b = world[(0, 0)], world[(1, 0)]
            self.assertEqual(terrain(a, 8, 1), terrain(b, 8, 1))
            sample = terrain(a, 8, 1)
            self.assertEqual((sample['height'], sample['material']), (14, 'clay'))
            self.assertEqual(sample['layers'][-1]['material'], 'clay')
            self.assertNotEqual(a['lod'], b['lod'])
            self.assertLess(len(a['payload']['mesh']['triangles']), len(b['payload']['mesh']['triangles']))
            boundaries = []
            for region in (a, b):
                mesh = region['payload']['mesh']
                border = [mesh['vertices'][index] for index in mesh['border']]
                boundaries.append(sorted(p for p in border if p[0] == 8))
            self.assertEqual(boundaries[0], boundaries[1])
            self.assertIn([8, 14, 1], boundaries[0])
            self.assertEqual(len(boundaries[0]), 9)
            for z in range(9):
                self.assertEqual(terrain(a, 8, z), terrain(b, 8, z))
        for z in range(9):
            self.assertEqual(terrain(left[(-1, 0)], 0, z), terrain(right[(0, 0)], 0, z))
        self.assertEqual(edited[(1, 0)]['payload'], returned[(1, 0)]['payload'])
        self.assertNotEqual(frames[1]['environment'], frames[3]['environment'])
        vegetation = [(e['instances'], returned[k]['instances']) for k,e in edited.items()
                      if k in returned and e['instances']]
        self.assertTrue(vegetation)
        self.assertTrue(any(a != b for a,b in vegetation))
        for a,b in vegetation:
            self.assertEqual([p['id'] for p in a], [p['id'] for p in b])

        save = self.execute(plan, '--format', 'checkpoint')
        self.assertEqual(save.returncode, 0, save.stderr.decode())
        self.assertEqual(json.loads(save.stdout), report['checkpoint'])
        checkpoint = self.root / 'world-checkpoint.json'
        checkpoint.write_bytes(save.stdout)
        resumed_plan = {**plan, 'camera': [[8, 1], [7, 1]], 'edits': [],
                        'weather': [plan['weather'][0]]}
        restored = self.report(resumed_plan, '--restore', checkpoint.name)
        restore_region = by_region(restored['frames'][0])
        self.assertEqual(restored['world_sha256'], report['world_sha256'])
        restored_point = terrain(restore_region[(1, 0)], 8, 1)
        self.assertEqual((restored_point['height'], restored_point['material']), (14, 'clay'))
        self.assertEqual(terrain(restore_region[(0, 0)], 8, 1), terrain(restore_region[(1, 0)], 8, 1))
        self.assertEqual(self.fail_typed({**resumed_plan, 'seed': plan['seed']+1}, '--restore',
                                         checkpoint.name), 'MR_REGION_STATE_BASE')
        tampered = json.loads(save.stdout)
        tampered['patches'][0]['height'] = 15
        checkpoint.write_text(json.dumps(tampered))
        self.assertEqual(self.fail_typed(resumed_plan, '--restore', checkpoint.name),
                         'MR_REGION_STATE_CHECKSUM')

    def test_road_lake_and_cave_opening_share_generated_spatial_data(self):
        model = basic_plan()
        model['terrain']['cave_ppm'] = 1_000_000
        model['camera'] = [[8, 8]]
        model['edits'] = []
        frames = self.report(model)['frames']
        tiles = {tuple(e['region']): e['payload'] for e in frames[0]['active']}

        def at(tile, x, z):
            point, = [p for p in tiles[tile]['samples'] if (p['x'], p['z']) == (x, z)]
            return point

        road = at((0, 0), 4, 6)
        self.assertEqual((road['road'], road['material'], road['water']), (True, 'road', None))
        lake = at((1, 1), 12, 12)
        self.assertEqual((lake['biome'], lake['water'], lake['height']), ('lake', 0, -2))
        opening = at((0, 0), 5, 2)
        self.assertTrue(opening['opening'])
        self.assertEqual(opening['cave'], [opening['height'] - 8, opening['height']])
        self.assertGreater(tiles[(0, 0)]['mesh']['holes'], 0)
        self.assertEqual(tiles[(0, 0)]['mesh']['cell_step'], 1)
        self.assertLess(len(tiles[(0, 0)]['mesh']['triangles']), 8*8*2)

    def test_invalid_edit_leaves_no_output(self):
        plan = basic_plan()
        plan['edits'][0]['frame'] = 500
        self.fail_typed(plan)


if __name__ == '__main__':
    unittest.main()
