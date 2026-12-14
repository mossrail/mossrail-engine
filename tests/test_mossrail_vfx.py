"""E2E bounded fantasy VFX graph, swept collision, event bridge and Mesa probe."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ARENA = ROOT / 'fixtures/arena-combat/orchard.json'
GRAPH = ROOT / 'fixtures/vfx-graph/impact.json'


class VfxCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-vfx-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.graph = self.root / 'graph.json'
        self.arena = self.root / 'arena.json'
        shutil.copyfile(GRAPH, self.graph)
        shutil.copyfile(ARENA, self.arena)

    def command(self, *args):
        return subprocess.run([ROOT / 'mossrail', '--workspace', self.root, *args],
                              capture_output=True, timeout=40)

    def vfx(self, *args):
        raw = self.graph.read_bytes()
        snapshot = {f.name: f.read_bytes() for f in self.root.iterdir()}
        result = self.command('vfx', 'run', '--graph', self.graph.name, *args)
        self.assertEqual(raw, self.graph.read_bytes())
        self.assertEqual(snapshot, {f.name: f.read_bytes() for f in self.root.iterdir()})
        return result

    def report(self, *opts):
        result = self.vfx(*opts)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stderr, b'')
        report = json.loads(result.stdout)
        self.assertEqual(report['schema'], 'mossrail.vfx-report/v1')
        return report

    def test_sweep_hit_reflect_and_bounded_children_and_lod(self):
        result = self.report()
        self.assertIsNone(result['gpu'])
        self.assertEqual(self.vfx().stdout, self.vfx().stdout)
        frames = result['frames']
        self.assertEqual([row['tick'] for row in frames], list(range(20)))
        born = next(row for row in frames[0]['particles'] if row['emitter'] == 'sparks')
        self.assertEqual(born['pos'], [0, 0, 0])
        self.assertEqual(born['velocity'], [30, 0, 0])
        first = [row for row in frames[1]['particles'] if row['emitter'] == 'sparks']
        self.assertTrue(first)
        self.assertEqual(first[0]['pos'], [10, 0, 0])
        self.assertEqual(first[0]['velocity'], [-15, 0, 0])
        self.assertEqual((born['flipbook_frame'], born['scale'], born['light']), (0, 1024, 128))
        self.assertEqual((first[0]['flipbook_frame'], first[0]['scale'], first[0]['light']), (0, 819, 102))
        self.assertEqual(first[0]['trail'], [[0, 0, 0], [10, 0, 0]])
        self.assertEqual(first[0]['ribbon'], [
            {'left': [0, 0, 13], 'right': [0, 0, -13]},
            {'left': [10, 0, 13], 'right': [10, 0, -13]},
        ])
        second = next(p for p in frames[2]['particles'] if p['emitter'] == 'sparks')
        self.assertEqual(second['flipbook_frame'], 1)
        weather = [p for p in frames[0]['particles'] if p['emitter'] == 'weather']
        self.assertEqual(len(weather), 3)
        for particle in weather:
            x, y, z = particle['pos']
            self.assertTrue(x in (200, 204) or y in (20, 22) or z in (0, 2))
        self.assertEqual(frames[0]['culled'], 3)
        contact = next(c for c in frames[1]['collisions'] if c['emitter'] == 'sparks')
        self.assertEqual((contact['time'], contact['axis'], contact['normal']), ([1, 3], 0, [-1, 0, 0]))
        dust = next(p for p in frames[1]['particles'] if p['emitter'] == 'dust')
        self.assertEqual(dust['pos'], [10, 0, 0])
        for name in ('spawned', 'dropped', 'culled'):
            self.assertEqual(result['totals'][name], sum(row[name] for row in frames))
        self.assertEqual(result['totals']['collisions'], sum(len(row['collisions']) for row in frames))
        self.assertEqual(result['totals']['peak_live'], max(row['live'] for row in frames))
        self.assertTrue(all(row['live'] <= 8 for row in frames))
        self.assertTrue(any(row['dropped'] > 0 for row in frames))
        self.assertTrue(any(row['culled'] > 0 for row in frames))
        self.assertFalse(any(p['emitter'] == 'flash' for row in frames for p in row['particles']))

    def test_arena_cue_fires_at_actual_presented_tick(self):
        arena = self.command('arena', 'run', '--scenario', self.arena.name)
        self.assertEqual(arena.returncode, 0, arena.stderr.decode())
        source = json.loads(arena.stdout)
        timeline = {row['tick']: row['display_tick'] for row in source['timeline']}
        from collections import Counter
        wanted = Counter(timeline[c['tick']] for c in source['feedback']['cues']
                         if c['particle'] == 'impact_flash' and timeline[c['tick']] < 20)
        self.assertEqual(wanted, Counter({11: 1, 15: 2}))
        export = self.command('arena', 'run', '--scenario', self.arena.name, '--format', 'feedback-track')
        self.assertEqual(export.returncode, 0, export.stderr.decode())
        track = self.root / 'track.json'
        track.write_bytes(export.stdout)
        graph = json.loads(self.graph.read_bytes())
        flash, = (e for e in graph['emitters'] if e['id'] == 'flash')
        graph['emitters'] = [flash]
        self.graph.write_text(json.dumps(graph))
        report = self.report('--track', track.name)
        born = {}
        for row in report['frames']:
            for particle in row['particles']:
                if particle['emitter'] == 'flash':
                    born.setdefault(particle['id'], row['tick'])
        self.assertEqual(Counter(born.values()), {tick: n * flash['count'] for tick, n in wanted.items()})

    def test_death_sub_emitter_uses_parent_last_position(self):
        graph = json.loads(self.graph.read_bytes())
        parent = next(e for e in graph['emitters'] if e['id'] == 'sparks')
        child = next(e for e in graph['emitters'] if e['id'] == 'dust')
        parent.update(count=1, life=3)
        child['trigger']['on'] = 'death'
        graph['emitters'] = [parent, child]
        self.graph.write_text(json.dumps(graph))
        timeline = self.report()['frames']
        self.assertFalse(any(p['emitter'] == 'dust' for row in timeline[:3] for p in row['particles']))
        last_parent, = timeline[2]['particles']
        newborn, = timeline[3]['particles']
        self.assertEqual(newborn['emitter'], 'dust')
        self.assertEqual(newborn['pos'], last_parent['pos'])

    def test_sub_cycle_is_typed_and_does_not_write(self):
        graph = json.loads(self.graph.read_bytes())
        parent = next(e for e in graph['emitters'] if e['id'] == 'sparks')
        parent['trigger'] = {'kind': 'sub', 'parent': 'dust', 'on': 'death'}
        self.graph.write_text(json.dumps(graph))
        output = self.vfx()
        self.assertNotEqual(output.returncode, 0)
        self.assertEqual(output.stdout, b'')
        fault = json.loads(output.stderr)['diagnostics'][0]
        self.assertEqual(fault['code'], 'MR_VFX_GRAPH')
        self.assertIn('cyclic', fault['message'])

    def test_optional_mesa_probe_agrees_with_cpu(self):
        cpu = self.report()
        accelerated_probe = self.report('--gpu')
        self.assertEqual(cpu['frames'], accelerated_probe['frames'])
        probe = accelerated_probe['gpu']
        self.assertTrue(probe['backend'])
        self.assertTrue(probe['verified'])
        self.assertTrue(probe['cases'])


def check_presets():
    import sys
    sys.path.insert(0,str(ROOT/'tools'))
    from mossrail_vfx import template,validate
    names=('fire','smoke','water','dust','magic','impact','weather')
    rows=[validate(template(k))[k] for k in names]
    assert len({(tuple(r['velocity']),r['life'],r['light'],r['density']) for r in rows})==len(names)


if __name__ == '__main__':
    check_presets()
    unittest.main()
