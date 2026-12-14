import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from mossrail_document import Fault, Workspace
from mossrail_optimize_quality import run


def spec():
    return {'width': 224, 'height': 128, 'target_us': 16000, 'downgrade_after': 2,
            'upgrade_after': 3, 'headroom_ppm': 750000, 'presets': [
                {'id': 'low', 'scale_ppm': 750000, 'particle_limit': 24, 'ui_interval': 3},
                {'id': 'high', 'scale_ppm': 1000000, 'particle_limit': 80, 'ui_interval': 1}],
            'frames': [{'frame_us': us, 'particles': 60, 'ui_dirty': i == 3}
                       for i, us in enumerate([18000, 19000, 18000, 16500, 8000, 9000, 10000, 12000])],
            'minimum': 'low', 'initial': 'high'}


class Adaptation(unittest.TestCase):
    def test_hysteresis_and_dirty_widget(self):
        doc = spec()
        copy_before = copy.deepcopy(doc)
        r = run(None, doc)
        self.assertEqual([(t['observed_at'], t['applies_at']) for t in r['transitions']], [(1, 2), (6, 7)])
        self.assertEqual(r['saved'], {'pixels': 62720, 'particles': 180, 'ui_updates': 3})
        self.assertEqual(r['frames'][3]['adaptive']['ui_updates'], 1)
        self.assertEqual(r, run(None, doc))
        self.assertEqual(doc, copy_before)

    def test_floor_and_invalid_input(self):
        doc = spec()
        doc['minimum'] = 'high'
        self.assertEqual(run(None, doc)['transitions'], [])
        doc['presets'][0]['particle_limit'] = 81
        with self.assertRaises(Fault):
            run(None, doc)

    def test_real_post_render_buffers(self):
        doc = dict(spec(), scene='fixtures/render2d/workshop.json')
        with Workspace(ROOT, ROOT / 'build/engine', read_only=True) as workspace:
            evidence = run(workspace, doc)['pixel_evidence']['frames']
        first, reduced, recovered = evidence
        self.assertEqual(first['changed_present_pixels'], 0)
        self.assertEqual(reduced['adaptive']['size'], [168, 96])
        self.assertEqual(reduced['baseline']['rgba_buffer_bytes'], 114688)
        self.assertEqual(reduced['adaptive']['rgba_buffer_bytes'], 64512)
        self.assertGreater(reduced['changed_present_pixels'], 0)
        self.assertEqual(recovered['changed_present_pixels'], 0)

    def test_direct_reduced_sprite_target(self):
        sprite = ROOT / 'fixtures/workshop/courier-front.png'
        from hashlib import sha256
        graph = {'schema': 'mossrail.render2d/v1', 'present': 'probe', 'sprites': {
            'courier': {'path': 'fixtures/workshop/courier-front.png', 'sha256': sha256(sprite.read_bytes()).hexdigest()}},
            'passes': [{'id': 'probe', 'size': [224, 128], 'clear': [12, 20, 25, 255],
                        'commands': [{'sprite': 'courier', 'at': [24, 12]}]}]}
        with Workspace(ROOT, ROOT / 'build/engine', read_only=True) as workspace:
            read = workspace.read
            workspace.read = lambda path, *args: (json.dumps(graph).encode(), None) if path == 'probe.json' else read(path, *args)
            evidence = run(workspace, dict(spec(), scene='probe.json'))['pixel_evidence']
        self.assertTrue(evidence['direct'])
        first, reduced, _ = evidence['frames']
        self.assertEqual(first['baseline']['rgba_sha256'], first['native_rgba_sha256'])
        self.assertEqual(reduced['baseline']['direct_raster_pixels'], 224*128 + 36*36)
        self.assertEqual(reduced['adaptive']['direct_raster_pixels'], 168*96 + 27*27)


if __name__ == '__main__':
    unittest.main()
