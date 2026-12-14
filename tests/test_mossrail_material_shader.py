"""Material lab E2E with real software GLSL compile, draw and compute readback."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'fixtures/shader-materials/surface.json'
TARGETS = ('gles', 'desktop')
BASE_PIXELS = {'warm': [120, 80, 40, 255], 'cool': [20, 144, 60, 255]}
EDITED_PIXELS = {'warm': [240, 40, 80, 255], 'cool': [40, 72, 120, 255]}
BASE_COMPUTE = [7, 10, 34, 187]


def cli(workspace, recipe, *args):
    return subprocess.run([ROOT / 'mossrail', '--workspace', workspace, 'material', 'build',
                           '--recipe', recipe, *args], capture_output=True, timeout=55)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def node(tree, name):
    """Locate the declared graph node without depending on object member ordering."""
    if isinstance(tree, dict):
        if tree.get('id') == name:
            yield tree
        for value in tree.values():
            yield from node(value, name)
    elif isinstance(tree, list):
        for value in tree:
            yield from node(value, name)


class MaterialShader(unittest.TestCase):
    def result(self, process):
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        report = json.loads(process.stdout)
        self.assertEqual(report['schema'], 'mossrail.material-report/v1')
        return report

    def readback(self, active, pixels):
        self.assertEqual(set(active['targets']), set(TARGETS))
        for target in active['targets'].values():
            self.assertEqual(target['compute']['values'], BASE_COMPUTE)
            self.assertEqual({id_: row['rgba'] for id_, row in target['instances'].items()}, pixels)

    def test_real_targets_bind_material_draw_and_compute(self):
        before = digest(FIXTURE.read_bytes())
        report = self.result(cli(ROOT, FIXTURE.relative_to(ROOT)))
        targets = report['active']['targets']
        self.readback(report['active'], BASE_PIXELS)
        self.assertRegex(report['revision'], r'^[0-9a-f]{64}$')
        self.assertEqual(set(targets['gles']['instances']), set(targets['desktop']['instances']))
        for name in TARGETS:
            target = targets[name]
            self.assertTrue(target['compute']['values'])
            self.assertEqual(target['compute']['values'], targets['gles']['compute']['values'])
            self.assertGreaterEqual(len(target['instances']), 2)
            pixels = []
            for id_, row in target['instances'].items():
                self.assertEqual(len(row['rgba']), 4)
                self.assertTrue(all(type(v) is int and 0 <= v <= 255 for v in row['rgba']))
                self.assertEqual(row['rgba'], targets['gles']['instances'][id_]['rgba'])
                self.assertEqual(row['active_bindings'],{'Material':True,'tex':True})
                adjacent={'warm':[60,20,80,255],'cool':[10,36,120,255]}
                self.assertEqual(row['adjacent_rgba'],adjacent[id_])
                pixels.append(tuple(row['rgba']))
            self.assertGreater(len(set(pixels)), 1)
        self.assertEqual(digest(FIXTURE.read_bytes()), before)

    def test_source_matches_active_revision_and_target_dialect(self):
        report = self.result(cli(ROOT, FIXTURE.relative_to(ROOT)))
        for target in TARGETS:
            for stage in ('vertex', 'fragment'):
                with self.subTest(target=target, stage=stage):
                    name = f'{target}-{stage}'
                    result = cli(ROOT, FIXTURE.relative_to(ROOT), '--source', name)
                    self.assertEqual(result.returncode, 0, result.stderr.decode())
                    self.assertEqual(result.stdout.decode(), report['active']['sources'][name])
                    header = result.stdout.decode().splitlines()[0]
                    self.assertTrue(header.startswith('#version '))
                    self.assertEqual(header.endswith(' es'), target == 'gles')
                    self.assertNotIn('file://', result.stdout.decode())


    def test_invalid_reload_retains_last_good_and_valid_reload_changes_pixels(self):
        with tempfile.TemporaryDirectory(prefix='mr-material-') as name:
            root = Path(name)
            original = json.loads(FIXTURE.read_bytes())
            valid_edit = copy.deepcopy(original)
            broken_edit = copy.deepcopy(original)
            target, = node(valid_edit, 'filter')
            target['value'] = [1, 0.5, 1, 1]
            valid_edit['graph']['nodes'].append({
                'id': 'old_filter', 'op': 'color', 'args': [], 'value': [0.5, 1, 0.5, 1]})
            checker, = node(valid_edit, 'lib-filter')
            checker['args'][1] = 'old_filter'
            target, = node(broken_edit, 'output')
            target['args'][1] = 'missing_node'
            cycle = copy.deepcopy(original)
            target, = node(cycle, 'output')
            target['args'][1] = 'output'
            for filename, recipe in [('base.json', original), ('bad.json', broken_edit),
                                     ('cycle.json', cycle), ('next.json', valid_edit)]:
                (root / filename).write_text(json.dumps(recipe))
            before = {f.name: digest(f.read_bytes()) for f in root.iterdir()}
            baseline = self.result(cli(root, 'base.json'))
            rejected = self.result(cli(root, 'base.json', '--reload', 'bad.json'))
            self.assertEqual(rejected['revision'], baseline['revision'])
            self.assertEqual(rejected['active'], baseline['active'])
            attempt = rejected['history'][-1]
            self.assertFalse(attempt['accepted'])
            self.assertEqual(attempt['diagnostic']['code'], 'MR_SHADER_GRAPH')
            if 'revision' in attempt:
                self.assertEqual(attempt['revision'], baseline['revision'])
            updated = self.result(cli(root, 'base.json', '--reload', 'bad.json', '--reload', 'next.json'))
            self.assertNotEqual(updated['revision'], baseline['revision'])
            self.assertEqual(updated['history'][-2]['accepted'], False)
            self.assertEqual(updated['history'][-1]['accepted'], True)
            self.readback(updated['active'], EDITED_PIXELS)
            for target in updated['active']['targets'].values():
                self.assertEqual({id_: row['adjacent_rgba'] for id_, row in target['instances'].items()},
                                 BASE_PIXELS)
            for filename in ('bad.json', 'cycle.json'):
                for opts in ((), ('--source', 'gles-fragment')):
                    initial_failure = cli(root, filename, *opts)
                    self.assertNotEqual(initial_failure.returncode, 0)
                    self.assertEqual(initial_failure.stdout, b'')
                    diagnostic = json.loads(initial_failure.stderr)['diagnostics'][0]
                    self.assertEqual(diagnostic['code'], 'MR_SHADER_GRAPH')
            self.assertEqual({f.name: digest(f.read_bytes()) for f in root.iterdir()}, before)


if __name__ == '__main__':
    unittest.main()
