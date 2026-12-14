"""Pixel-exact authored-art round trips and actual local mesh processing."""
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / 'fixtures/workshop/courier-front.png'
SLICES = [
    {'id': 'left', 'x': 0, 'y': 0, 'w': 18, 'h': 36, 'duration': 83},
    {'id': 'right', 'x': 18, 'y': 0, 'w': 18, 'h': 36, 'duration': 127},
    {'id': 'detail', 'x': 8, 'y': 8, 'w': 13, 'h': 20, 'duration': 91},
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class ArtWorkflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-art-workflow-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sheet = self.root / 'sheet.png'
        shutil.copyfile(SHEET, self.sheet)
        self.plan = {'schema': 'mossrail.sprite-workflow/v1', 'sha256': sha(self.sheet.read_bytes()),
                     'origin': 'authored', 'author': 'Mossrail', 'license': 'Local test fixture',
                     'columns': 2, 'slices': [r.copy() for r in SLICES]}
        self.crops = {}
        with Image.open(self.sheet) as source:
            rgba = source.convert('RGBA')
            for row in SLICES:
                x, y, w, h = (row[k] for k in ('x', 'y', 'w', 'h'))
                self.crops[row['id']] = rgba.crop((x, y, x+w, y+h))

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value))
        return path

    def command(self, *args):
        files = {f.name: sha(f.read_bytes()) for f in self.root.iterdir()}
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'art-workflow', *args],
                                capture_output=True, timeout=120)
        self.assertEqual(files, {f.name: sha(f.read_bytes()) for f in self.root.iterdir()})
        return result

    def sprites(self, format=None):
        plan = self.write('plan.json', self.plan)
        args = ['sprites', '--sheet', self.sheet.name, '--plan', plan.name]
        if format is not None:
            args += ['--format', format]
        return self.command(*args)

    def good(self, response):
        self.assertEqual(response.returncode, 0, response.stderr.decode())
        self.assertEqual(response.stderr, b'')
        return response.stdout

    def test_png_atlas_roundtrips_approved_alpha_pixels(self):
        doc = json.loads(self.good(self.sprites()))
        self.assertEqual(doc['schema'], 'mossrail.sprite-workflow-report/v1')
        png = self.good(self.sprites('png'))
        self.assertEqual(sha(png), doc['png_sha256'])
        self.assertEqual(png, self.good(self.sprites('png')))
        self.assertTrue(doc['verification']['exact'])
        self.assertEqual(doc['provenance'], {key: self.plan[key] for key in
                                            ('sha256', 'origin', 'author', 'license')})
        for frame in doc['verification']['frames']:
            crop = self.crops[frame['id']]
            bounds = list(crop.getchannel('A').getbbox())
            self.assertEqual(frame['rgba_sha256'], sha(crop.tobytes()))
            self.assertEqual(frame['alpha_bounds'], bounds)
            self.assertEqual(doc['collider_bounds'][frame['id']], bounds)
        with Image.open(io.BytesIO(png)) as atlas:
            self.assertEqual(atlas.mode, 'RGBA')
            self.assertEqual(atlas.size, (36, 72))
            for i, row in enumerate(SLICES):
                x, y = (i % 2) * 18, (i // 2) * 36
                expected = self.crops[row['id']]
                sampled = atlas.crop((x, y, x+row['w'], y+row['h']))
                self.assertEqual(sampled.tobytes(), expected.tobytes())
            self.assertEqual(atlas.getpixel((35, 71)), (0, 0, 0, 0))
        self.assertEqual(self.sheet.read_bytes(), SHEET.read_bytes())

    def test_ora_contains_exact_layers_and_cli_reimports(self):
        report = json.loads(self.good(self.sprites()))
        ora = self.good(self.sprites('ora'))
        self.assertEqual(sha(ora), report['ora_sha256'])
        self.assertEqual(ora, self.good(self.sprites('ora')))
        path = self.root / 'approved.ora'
        path.write_bytes(ora)
        info = json.loads(self.good(self.command('inspect-ora', '--file', path.name)))
        self.assertEqual((info['width'], info['height']), (36, 72))
        by_name = {row['name']: row for row in info['layers']}
        self.assertEqual(set(by_name), set(self.crops))
        with zipfile.ZipFile(io.BytesIO(ora)) as archive:
            self.assertEqual(archive.read('mimetype'), b'image/openraster')
            import xml.etree.ElementTree as ET
            stack = ET.fromstring(archive.read('stack.xml')).find('stack')
            for i, name in enumerate(row['id'] for row in SLICES):
                layer = next(node for node in stack if node.get('name') == name)
                raw = archive.read(layer.get('src'))
                expected = self.crops[name]
                with Image.open(io.BytesIO(raw)) as decoded:
                    self.assertEqual(decoded.convert('RGBA').tobytes(), expected.tobytes())
                self.assertEqual((by_name[name]['x'], by_name[name]['y']), ((i%2)*18, (i//2)*36))
                self.assertEqual(by_name[name]['sha256'], sha(raw))
                self.assertEqual(by_name[name]['bytes'], len(raw))
                self.assertEqual(self.good(self.command('inspect-ora', '--file', path.name,
                                                        '--layer', name)), raw)

    def test_aseprite_index_has_exact_crop_metadata_and_import(self):
        report = json.loads(self.good(self.sprites()))
        external = json.loads(self.good(self.sprites('aseprite')))
        self.assertEqual(external, report['aseprite'])
        index = self.write('atlas.json', external)
        image = self.root / 'atlas.png'
        image.write_bytes(self.good(self.sprites('png')))
        info = json.loads(self.good(self.command('inspect-aseprite', '--file', index.name,
                                                 '--sheet', image.name)))
        self.assertEqual(info['schema'], 'mossrail.aseprite-atlas-report/v1')
        self.assertEqual(info['sheet_sha256'], report['png_sha256'])
        records = []
        for i, row in enumerate(SLICES):
            records.append({**row, 'x': (i % 2) * 18, 'y': (i // 2) * 36})
        self.assertEqual(info['records'], records)

    def test_real_blender_csg_surface_and_lod(self):
        if not Path('/usr/bin/blender').is_file():
            self.skipTest('Local trusted Blender binary genuinely unavailable')
        model = dict(base=[4, 4, 4], cutter=[2, 2, 2], cut_at=[1.5, 0, 0],
                     lod=.5, bake_texels=8)
        path = self.write('mesh.json', model)
        studio = self.root / 'studio.json'
        shutil.copyfile(ROOT / 'fixtures/lighting/studio.json', studio)
        generated = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'lighting',
                                    'bake', '--scene', studio.name, '--format', 'lightmap'],
                                   capture_output=True, timeout=30)
        baked = self.good(generated)
        probes = json.loads(baked)['receivers']
        lighting = self.root / 'bake.json'
        lighting.write_bytes(baked)
        report = json.loads(self.good(self.command('mesh', '--recipe', path.name,
                                                   '--texture', self.sheet.name, '--lightmap', lighting.name)))
        self.assertEqual(report['texture_sha256'], sha(self.sheet.read_bytes()))
        self.assertEqual(report['lightmap_sha256'], sha(baked))
        with Image.open(self.sheet) as source:
            texture = source.convert('RGBA')
        high, low = report['high'], report['lod']
        self.assertLess(len(low['triangles']), len(high['triangles']))
        vertices = high['positions']
        signed_volume = 0
        for indices in high['triangles']:
            a, b, c = [vertices[index] for index in indices]
            cross = [b[1]*c[2]-b[2]*c[1], b[2]*c[0]-b[0]*c[2], b[0]*c[1]-b[1]*c[0]]
            signed_volume += sum(x*y for x,y in zip(a, cross)) / 6
        self.assertAlmostEqual(abs(signed_volume), 58.0, places=5)
        self.assertTrue(any(math.isclose(point[0], .5) for point in vertices))
        self.assertEqual(report['backend'], 'blender-background')
        self.assertAlmostEqual(report['base_volume'], 64)
        self.assertAlmostEqual(report['result_volume'], 58)
        self.assertAlmostEqual(report['removed_volume'], 6)
        for mesh in (high, low):
            self.assertEqual(len(mesh['triangles']), len(mesh['corners']))
            for corners in mesh['corners']:
                self.assertEqual(len(corners), 3)
                for corner in corners:
                    self.assertEqual(len(corner['uv']), 2)
                    self.assertTrue(all(0 <= v <= 1 for v in corner['uv']))
                    normal, tangent = corner['normal'], corner['tangent']
                    self.assertAlmostEqual(math.hypot(*normal), 1, places=5)
                    self.assertAlmostEqual(math.hypot(*tangent), 1, places=5)
                    self.assertAlmostEqual(sum(x*y for x, y in zip(normal, tangent)), 0, places=5)
                    self.assertIn(corner['sign'], (-1, 1))
        self.assertEqual(len(report['baked']), model['bake_texels'])
        for sample in report['baked']:
            i = sample['triangle']
            self.assertAlmostEqual(sum(sample['weights']), 1)
            self.assertTrue(all(weight > 0 for weight in sample['weights']))
            u, v = sample['uv']
            x = min(texture.width - 1, max(0, int(u * texture.width)))
            y = min(texture.height - 1, max(0, int((1 - v) * texture.height)))
            self.assertEqual(sample['texture_rgba'], list(texture.getpixel((x, y))))
            nearest = min(probes, key=lambda r: (math.dist(r['pos'], sample['position']), r['id']))
            self.assertEqual(sample['light_probe'], nearest['id'])
            self.assertEqual(sample['baked_linear_rgb'], nearest['linear_rgb'])
            fields = {'position': [vertices[node] for node in high['triangles'][i]],
                      'uv': [corner['uv'] for corner in high['corners'][i]],
                      'normal': [corner['normal'] for corner in high['corners'][i]]}
            for name, points in fields.items():
                expected = [sum(w*x for w, x in zip(sample['weights'], axis)) for axis in zip(*points)]
                for got, want in zip(sample[name], expected):
                    self.assertAlmostEqual(got, want, places=6)


    def test_stale_sha_and_out_of_bounds_crop_are_rejected(self):
        self.plan['sha256'] = '0' * 64
        stale = self.sprites('png')
        self.assertNotEqual(stale.returncode, 0)
        self.assertEqual(stale.stdout, b'')
        self.assertEqual(json.loads(stale.stderr)['diagnostics'][0]['code'], 'MR_ART_SOURCE_PIN')
        self.plan['sha256'] = sha(self.sheet.read_bytes())
        self.plan['slices'][2]['w'] = 99
        bad = self.sprites()
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, b'')
        self.assertEqual(json.loads(bad.stderr)['diagnostics'][0]['code'], 'MR_ART_ATLAS')


if __name__ == '__main__':
    unittest.main()
