"""End-to-end offline lighting bake with analytical direct and indirect probes."""
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'fixtures/lighting/studio.json'


class LightingCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-lighting-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.scene = self.root / 'scene.json'

    def fixture(self):
        return json.loads(FIXTURE.read_bytes())

    def bake(self, model, *args):
        raw = json.dumps(model).encode()
        self.scene.write_bytes(raw)
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'lighting',
                                 'bake', '--scene', self.scene.name, *args],
                                capture_output=True, timeout=45)
        self.assertEqual(self.scene.read_bytes(), raw)
        self.assertEqual(list(self.root.iterdir()), [self.scene])
        return result

    def report(self, model):
        process = self.bake(model)
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        report = json.loads(process.stdout)
        self.assertEqual(report['schema'], 'mossrail.lighting-report/v1')
        return report

    def near(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for got, want in zip(actual, expected):
            self.assertTrue(math.isclose(got, want, abs_tol=1e-7, rel_tol=1e-7), (actual, expected))

    def test_deterministic_bake_and_lightmap_export(self):
        model = self.fixture()
        report = self.report(model)
        self.assertEqual(self.bake(model).stdout, self.bake(model).stdout)
        self.assertEqual(len(report['samples']), len(model['samples']))
        self.assertGreater(report['rays_used'], 0)
        output = self.bake(model, '--format', 'lightmap')
        self.assertEqual(output.returncode, 0, output.stderr.decode())
        lightmap = json.loads(output.stdout)
        self.assertEqual(lightmap['schema'], 'mossrail.lightmap/v1')
        self.assertEqual(lightmap, report['lightmap'])
        self.assertEqual(lightmap['source_sha256'], hashlib.sha256(self.scene.read_bytes()).hexdigest())
        self.assertEqual(lightmap['receivers'], [
            {k: sample[k] for k in ('id', 'pos', 'linear_rgb', 'pixel')}
            for sample in report['samples']
        ])

    def test_point_and_area_shadow_and_spot_cutoff(self):
        model = self.fixture()
        self.assertEqual(model['tick'], 0)
        ids = {tuple(probe['pos']): probe['id'] for probe in model['samples']}
        shadow, clear = ids[(0, 0, 0)], ids[(0, 4, 0)]
        lamp = next(light for light in model['lights'] if light['kind'] == 'point')
        area = next(light for light in model['lights'] if light['kind'] == 'area')
        spot = next(light for light in model['lights'] if light['kind'] == 'spot')
        report = self.report(model)
        rows = {row['id']: row for row in report['samples']}
        a, b = (rows[key]['direct']['lights'] for key in (shadow, clear))
        self.assertEqual(a[lamp['id']]['visibility'], 0)
        self.assertEqual(a[lamp['id']]['blocked_rays'], 1)
        self.near(a[lamp['id']]['rgb'], [0, 0, 0])
        self.assertEqual(b[lamp['id']]['visibility'], 1)
        self.assertEqual(a[area['id']]['rays'], 9)
        self.assertGreater(a[area['id']]['blocked_rays'], 0)
        self.assertLess(a[area['id']]['blocked_rays'], 9)
        self.assertAlmostEqual(a[area['id']]['visibility'],
                               (9 - a[area['id']]['blocked_rays']) / 9)
        self.assertEqual(a[spot['id']]['rgb'], [0, 0, 0])
        self.assertEqual(b[spot['id']]['rgb'], [0, 0, 0])

        # At tick 1 the lamp aligns with clear's normal at distance exactly 10.
        tick1 = {**model, 'tick': 1}
        updated = {row['id']: row for row in self.report(tick1)['samples']}
        self.assertEqual(updated[shadow]['direct']['lights'][lamp['id']]['visibility'], 1)
        source = next(row for row in model['samples'] if row['id'] == clear)
        energy = lamp['power'] * (1 - 10 / lamp['range']) ** 2
        want = [x * y * energy for x, y in zip(source['albedo'], lamp['color'])]
        self.near(updated[clear]['direct']['lights'][lamp['id']]['rgb'], want)

    def test_emissive_reflection_fog_and_adaptive_exposure(self):
        model = self.fixture()
        model['camera'] = {'pos': [2, 0, 0]}
        model['lights'] = []
        sample = {'id': 'probe', 'pos': [0, 0, 0], 'normal': [1, 0, 0], 'albedo': [1, 1, 1],
                  'emissive': [.6, .4, .2], 'roughness': 0}
        model['samples'] = [sample]
        model['boxes'] = [{'id': 'emitter', 'lo': [5, -1, -1], 'hi': [6, 1, 1],
                           'albedo': [0, 0, 0], 'emissive': [2, 1, .5]}]
        model['ambient']['strength'] = 0
        model['fog'].update(density=0, color=[0, 0, 0])
        fogged = copy.deepcopy(model)
        fogged['fog']['density'] = .4
        manual = self.report(model)
        projected = manual['samples'][0]
        self.assertEqual(projected['indirect']['reflection_hit'], 'emitter')
        self.near(projected['indirect']['reflection'], [2, 1, .5])
        self.assertEqual(projected['indirect']['bounces'], 1)
        self.assertAlmostEqual(projected['indirect']['ao'], 6 / 7)
        hit_distance = projected['indirect']['shadow_contact']
        self.assertAlmostEqual(hit_distance, 5, places=4)
        self.near(projected['indirect']['rgb'], [v / (7 * (1 + hit_distance * .25))
                                                for v in (2, 1, .5)])
        averaged = self.report(fogged)['samples'][0]
        self.assertEqual(averaged['direct'], projected['direct'])
        self.near(averaged['unfogged_rgb'], projected['unfogged_rgb'])
        self.assertTrue(all(0 < a < b for a, b in zip(averaged['linear_rgb'], projected['linear_rgb'])))

        addressed = copy.deepcopy(model)
        addressed['exposure'] = {'mode': 'auto', 'value': 1, 'target': .15}
        result = self.report(addressed)
        self.assertGreater(result['mean_luminance'], .15)
        self.assertLess(result['exposure'], 1)
        self.near(result['samples'][0]['linear_rgb'], projected['linear_rgb'])

    def test_depth_reflection_and_directional_depth_atlas(self):
        model=self.fixture()
        model['camera']={'pos':[0,5,0]}
        model['samples']=[{'id':'floorprobe','pos':[0,0,0],'normal':[0,1,0],
                           'albedo':[1,1,1],'emissive':[0,0,0],'roughness':0}]
        model['boxes']=[{'id':'ceiling','lo':[-3,2,-3],'hi':[3,4,3],
                         'albedo':[0,0,0],'emissive':[2,1,0]}]
        model['lights']=[{**model['lights'][-1],'dir':[0,-1,0]}]
        out=self.report(model)
        first=out['samples'][0]
        self.assertEqual(first['screen_reflection']['id'],'ceiling')
        self.assertEqual(first['screen_reflection']['rgb'],[2,1,0])
        self.assertEqual(first['indirect']['reflection_hit'],'ceiling')
        self.assertEqual(first['direct']['lights']['sun']['visibility'],0)
        cascades=out['directional_shadow_atlas']
        self.assertEqual([c['world_texel'] for c in cascades],[2,8])
        self.assertTrue(any(p is not None for row in cascades[0]['depth'] for p in row))
        self.assertTrue(any(p is None for row in cascades[1]['depth'] for p in row))

    def test_panorama_and_day_night_modulate_unoccluded_probe(self):
        model=self.fixture()
        model['camera']={'pos':[0,5,0]}
        model['samples']=[{'id':'demo','pos':[0,0,0],'normal':[0,1,0],
                           'albedo':[1,1,1],'emissive':[0,0,0],'roughness':0}]
        model['lights']=[];model['boxes']=[]
        model['ambient'].update(strength=1,hour=12,panorama={'width':2,'height':2,'rgb':[[1,0,0]]*2+[[0,0,1]]*2})
        model['fog']['density']=0
        day=self.report(model)
        self.assertEqual(day['ambient_source'],'panorama')
        self.near(day['samples'][0]['indirect']['reflection'],[1,0,0])
        model['ambient']['hour']=0
        night=self.report(model)
        self.near(night['samples'][0]['indirect']['reflection'],[.15,0,0])
        self.assertEqual(night['samples'][0]['indirect']['ao'],1)

    def test_directional_cascades_have_exact_depth_and_ray_accounting(self):
        model = self.fixture()
        sun = next(row for row in model['lights'] if row['kind'] == 'directional')
        model['lights'] = [{**sun, 'dir': [0, -1, 0]}]
        model['boxes'] = [{'id': 'plane', 'lo': [-64, -1, -64], 'hi': [64, 0, 64],
                           'albedo': [1, 1, 1], 'emissive': [0, 0, 0]}]
        report = self.report(model)
        atlas = report['directional_shadow_atlas']
        self.assertEqual([row['world_texel'] for row in atlas], [2, 8])
        self.assertEqual([row['resolution'] for row in atlas], [[8, 8], [8, 8]])
        self.assertEqual([row['depth'] for row in atlas], [[[132] * 8 for _ in range(8)]] * 2)
        self.assertEqual(report['screen_depth']['height_samples'], [[0] * 8 for _ in range(8)])
        launched = sum(s['direct']['shadow_rays'] + s['indirect']['rays'] for s in report['samples'])
        self.assertEqual(report['rays_used'], 128 + 64 + launched)

    def test_invalid_ray_budget_is_typed(self):
        model = self.fixture()
        for budget, code in [(0, 'MR_LIGHTING_SCHEMA'), (63, 'MR_LIGHTING_BUDGET')]:
            with self.subTest(budget=budget):
                model['ray_budget'] = budget
                invalid = self.bake(model)
                self.assertNotEqual(invalid.returncode, 0)
                self.assertEqual(invalid.stdout, b'')
                fault = json.loads(invalid.stderr)['diagnostics'][0]
                self.assertEqual(fault['code'], code)


if __name__ == '__main__':
    unittest.main()
