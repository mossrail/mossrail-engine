"""3D animation flow through the official CLI and native pose/skin kernels."""
import base64
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
IDENTITY = [0, 0, 0, 1]
SKELETON = [
    {'id': 'root'},
    {'id': 'mid', 'parent': 'root', 'rest': {'translation': [2, 0, 0]}},
    {'id': 'tip', 'parent': 'mid', 'rest': {'translation': [2, 0, 0]}},
]
VERTICES = [
    {'position': [0, 0, 0], 'weights': [['root', 1]]},
    {'position': [2, 0, 0], 'weights': [['mid', 1]]},
    {'position': [4, 1, 0], 'weights': [['tip', 1]]},
]
TRIANGLES = [[0, 1, 2]]


def clip(tracks=()):
    return {'version': 1, 'duration': 2, 'loop': False, 'joints': copy.deepcopy(SKELETON),
            'tracks': list(tracks)}


def track(joint, channel, *keys):
    return {'joint': joint, channel: {'keys': list(keys)}}


class Anim3D(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='mr-anim3d-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.clips = {
            'a': clip(),
            'b': clip([track('root', 'translation', [0, [8, 0, 0]], [2, [8, 0, 0]])]),
            'layer': clip([
                track('mid', 'rotation', [0, [0, 0, 1, 0]]),
                track('root', 'translation', [0, [99, 0, 0]]),
            ]),
        }
        for key, value in self.clips.items():
            self.write(key + '.json', value)
        self.plan = {'schema': 'mossrail.anim3d-flow/v1', 'fps': 8, 'ticks': 8,
                     'clips': {key: key + '.json' for key in self.clips},
                     'segments': [{'at': 0, 'clip': 'a', 'blend': 0}],
                     'layers': [], 'events': [], 'constraints': [], 'root_joint': 'root', 'mesh': None}

    def write(self, filename, value):
        path = self.root / filename
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    def flow(self, plan):
        filename = self.write('plan.json', plan).name
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, '--engine', ENGINE,
                                 'animation3d', 'run', '--plan', filename], capture_output=True, timeout=35)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        return result

    def report(self, plan):
        process = self.flow(plan)
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        return json.loads(process.stdout)

    def native(self, doc, verb, time='0'):
        path = self.write('native.json', doc)
        args = [ENGINE, 'pose3d', verb, '--in', path, '--time', time]
        if verb == 'sample':
            args.append('--json')
        result = subprocess.run(args, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return json.loads(result.stdout)['samples'][0]

    def close(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for a, b in zip(actual, expected):
            self.assertTrue(math.isclose(a, b, abs_tol=1e-6, rel_tol=1e-6), (actual, expected))

    def test_exact_native_pose_and_weighted_skin(self):
        self.plan['segments'] = [{'at': 0, 'clip': 'b', 'blend': 0}]
        self.plan['mesh'] = {'vertices': VERTICES, 'triangles': TRIANGLES, 'morphs': []}
        report = self.report(self.plan)
        self.assertEqual([row['tick'] for row in report['frames']], list(range(8)))
        expected = self.native({'version': 1, 'clip': self.clips['b'],
                                'vertices': VERTICES, 'triangles': TRIANGLES}, 'skin')['vertices']
        pose = self.native(self.clips['b'], 'sample')['local']
        for frame in report['frames']:
            self.assertEqual(frame['clip'], 'b')
            self.close(frame['local']['root']['translation'], pose[0]['translation'])
            for point, oracle in zip(frame['vertices'], expected):
                self.close(point, oracle)

    def test_overlay_is_masked_and_morph_moves_real_skinned_vertex(self):
        candidate = copy.deepcopy(self.plan)
        candidate['layers'] = [{'clip': 'layer', 'weight_ppm': 500_000,
                                'mode': 'overlay', 'mask': ['mid']}]
        candidate['mesh'] = {'vertices': VERTICES, 'triangles': TRIANGLES, 'morphs': [
            {'id': 'pulse', 'deltas': [[0, 0, 2], [0, 0, 0], [0, 0, 0]],
             'weights': [[0, 0], [2, 1_000_000], [4, 0]]},
        ]}
        actual = self.report(candidate)['frames']
        standalone = clip([track('mid', 'rotation',
                                 [0, [0, 0, math.sqrt(0.5), math.sqrt(0.5)]])])
        expected = self.native({'version': 1, 'clip': standalone,
                                'vertices': VERTICES, 'triangles': TRIANGLES}, 'skin')['vertices']
        self.assertEqual(len(actual[0]['vertices']), len(expected))
        for frame in actual:
            self.close(frame['local']['root']['translation'], [0, 0, 0])
            self.close(frame['local']['mid']['rotation'], [0, 0, math.sqrt(0.5), math.sqrt(0.5)])
            self.close(frame['local']['tip']['rotation'], IDENTITY)
        for row, oracle in zip(actual[0]['vertices'], expected):
            self.close(row, oracle)
        self.close(actual[2]['vertices'][0], [0, 0, 2])
        for row, oracle in zip(actual[2]['vertices'][1:], expected[1:]):
            self.close(row, oracle)
        self.close(actual[4]['vertices'][0], [0, 0, 0])

    def test_two_bone_ik_moves_tip_to_requested_target(self):
        self.plan['constraints'] = [{'kind': 'two-bone', 'root': 'root', 'mid': 'mid', 'end': 'tip',
                                    'target': [2, 2, 0], 'pole': [0, 1, 0]}]
        self.plan['mesh'] = {'vertices': [
            {'position': [0, 0, 0], 'weights': [['root', 1]]},
            {'position': [2, 0, 0], 'weights': [['mid', 1]]},
            {'position': [4, 0, 0], 'weights': [['tip', 1]]},
        ], 'triangles': TRIANGLES, 'morphs': []}
        for frame in self.report(self.plan)['frames']:
            self.assertTrue(frame['ik'])
            root, mid, tip = frame['vertices']
            self.close(tip, [2, 2, 0])
            self.assertAlmostEqual(math.dist(root, mid), 2, places=6)
            self.assertAlmostEqual(math.dist(mid, tip), 2, places=6)

    def test_blend_extracts_root_delta_and_sparse_native_notifies(self):
        self.plan['segments'].append({'at': 2, 'clip': 'b', 'blend': 4})
        self.plan['events'] = [{'clip': 'a', 'tick': 1, 'intent': 'plant'},
                               {'clip': 'b', 'tick': 2, 'intent': 'impact'}]
        result = self.report(self.plan)
        self.assertEqual(result['schema'], 'mossrail.anim3d-flow-report/v1')
        self.assertEqual(result['stream']['schema'], 'mossrail.anim3d-stream/v1')
        self.assertTrue(result['validation']['stream_roundtrip'])
        decoded = []
        for block in result['stream']['blocks']:
            raw = zlib.decompress(base64.b64decode(block['b64'], validate=True))
            self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest()), (block['bytes'], block['sha256']))
            self.assertEqual(block['first'], len(decoded))
            frames = json.loads(raw)
            self.assertEqual(block['count'], len(frames))
            decoded.extend(frames)
        self.assertEqual(decoded, result['frames'])
        self.assertFalse(result['validation']['native_skin'])
        self.assertEqual(self.flow(self.plan).stdout, self.flow(self.plan).stdout)
        frames = result['frames']
        self.assertEqual([row['blend_ppm'] for row in frames], [
            1_000_000, 1_000_000, 250_000, 500_000, 750_000, 1_000_000, 1_000_000, 1_000_000])
        tx = [row['local']['root']['translation'][0] for row in frames]
        self.assertEqual((tx[0], tx[1], tx[3], tx[5], tx[-1]), (0, 0, 4, 8, 8))
        self.assertTrue(tx[1] < tx[2] < tx[3] < tx[4] < tx[5])
        self.assertEqual([frame['root_motion'] for frame in frames],
                         [[0, 0, 0]] + [[new-old, 0, 0] for old, new in zip(tx, tx[1:])])
        self.assertEqual([(row['tick'], row['events']) for row in frames if row['events']],
                         [(1, ['plant']), (4, ['impact'])])
        for row, x in zip(frames, tx):
            self.close(row['world']['tip'][12:15], [x + 4, 0, 0])

    def test_motion_match_retargets_named_bones_and_rest_deltas(self):
        foreign = {'version': 1, 'duration': 2, 'loop': False, 'joints': [
            {'id': 'pelvis', 'rest': {'translation': [1, 0, 0]}},
            {'id': 'swing', 'parent': 'pelvis', 'rest': {'translation': [3, 0, 0]}},
            {'id': 'toe', 'parent': 'swing', 'rest': {'translation': [5, 0, 0]}},
        ], 'tracks': [track('pelvis', 'translation', [0, [3, 0, 0]]),
                      track('swing', 'translation', [0, [4, 0, 0]])]}
        self.write('foreign.json', foreign)
        self.plan['clips']['foreign'] = 'foreign.json'
        self.plan['retarget'] = {'foreign': {'mapping': {'root': 'pelvis', 'mid': 'swing', 'tip': 'toe'},
                                               'scale': 2}}
        self.plan['motion_profiles'] = {'a': [0, 0], 'b': [0, 3], 'foreign': [9, 7]}
        self.plan['segments'].append({'at': 3, 'clip': {'desired': [8, 8]}, 'blend': 0})
        result = self.report(self.plan)
        before, selected = result['frames'][2:4]
        self.assertEqual((before['clip'], selected['clip']), ('a', 'foreign'))
        self.close(selected['local']['root']['translation'], [4, 0, 0])
        self.close(selected['local']['mid']['translation'], [4, 0, 0])
        self.close(selected['local']['tip']['translation'], [2, 0, 0])
        self.close(selected['world']['tip'][12:15], [10, 0, 0])
        self.close(selected['root_motion'], [4, 0, 0])

    def test_captured_take_lip_cue_and_crowd_phases(self):
        full=lambda p: {'translation':p,'rotation':IDENTITY,'scale':[1,1,1]}
        take={'schema':'mossrail.anim3d-take/v1','fps':8,'joints':SKELETON,'frames':[
            {'root':full([i,0,0]),'mid':full([2,0,0]),'tip':full([2,0,0])} for i in range(8)]}
        self.write('take.json',take)
        captured=subprocess.run([ROOT/'mossrail','--engine',ENGINE,'--workspace',self.root,'animation3d',
                                'import-samples','--motion','take.json'],capture_output=True,timeout=15)
        self.assertEqual(captured.returncode,0,captured.stderr.decode())
        baked=json.loads(captured.stdout)
        self.close(self.native(baked,'sample','0.5')['local'][0]['translation'],[4,0,0])
        self.write('take-clip.json',baked)
        self.plan['clips']={'take':'take-clip.json'}
        self.plan['segments']=[{'at':0,'clip':'take','blend':0}]
        self.plan['mesh']={'vertices':VERTICES,'triangles':TRIANGLES,'morphs':[
            {'id':'visemeA','deltas':[[0,2,0],[0,0,0],[0,0,0]],'weights':[[0,0]]}]}
        self.plan['speech']=[{'morph':'visemeA','at':1,'peak':3,'end':5,'weight_ppm':750000}]
        self.plan['crowd']=[{'id':'second','phase':2,'origin':[10,0,0]}]
        out=self.report(self.plan)
        self.assertEqual([f['morph_weights']['visemeA'] for f in out['frames']],[0,0,375000,750000,375000,0,0,0])
        self.close(out['frames'][3]['vertices'][0],[3,1.5,0])
        self.assertEqual(out['crowd'][0]['poses'][0],{'tick':0,'source_frame':2,'root_position':[12,0,0]})
        sys.path.insert(0,str(ROOT/'tools'))
        from mossrail_anim3d_stream import pack,unpack
        from mossrail_document import Fault
        bits=pack(out['frames'],3)
        self.assertEqual(unpack(bits,2,4),out['frames'][2:6])
        broken=copy.deepcopy(bits);broken['blocks'][0]['sha256']='f'*64
        with self.assertRaises(Fault):
            unpack(broken,2,1)
        self.assertEqual(unpack(broken,3,2),out['frames'][3:5])

    def test_ragdoll_floor_and_native_world(self):
        self.plan['clips']={'float':'float.json'}
        self.write('float.json',clip([track('root','translation',[0,[0,3,0]])]))
        self.plan['segments']=[{'at':0,'clip':'float','blend':0}]
        self.plan['ticks']=12
        self.plan['ragdoll']={'root':'root','mid':'mid','end':'tip','ground_y':0,'gravity':0.3,'weight_ppm':1000000}
        result=self.report(self.plan)
        frames=result['frames']
        self.assertGreater(frames[0]['ragdoll']['solver_points'][2][1],2)
        self.assertAlmostEqual(min(f['ragdoll']['solver_points'][2][1] for f in frames),0,places=8)
        self.assertTrue(all(p[1]>=0 for f in frames for p in f['ragdoll']['solver_points'][1:]))
        for f in frames:
            self.close(f['world']['tip'][12:15],f['ragdoll']['pose_points'][2])
        self.write('stream.json',result['stream'])
        proc=subprocess.run([ROOT/'mossrail','--workspace',self.root,'animation3d','stream-read','--file','stream.json',
                             '--first','5','--count','5'],capture_output=True,check=True)
        self.assertEqual(json.loads(proc.stdout)['frames'],frames[5:10])

    def test_bad_paths_and_non_increasing_segments_rejected(self):
        wrong_path = copy.deepcopy(self.plan)
        wrong_path['clips']['a'] = 'missing.json'
        duplicate = copy.deepcopy(self.plan)
        duplicate['segments'].append({'at': 0, 'clip': 'b', 'blend': 0})
        for plan in (wrong_path, duplicate):
            refused = self.flow(plan)
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(refused.stdout, b'')
            self.assertTrue(json.loads(refused.stderr)['diagnostics'])


if __name__ == '__main__':
    unittest.main()
