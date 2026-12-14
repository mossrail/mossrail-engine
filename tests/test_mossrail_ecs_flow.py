"""End-to-end deterministic ECS flow using the actual reflected native ECS."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / 'build/engine'
PLAN = ROOT / 'fixtures/ecs-flow/workshop.json'


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical_sha(value, *, ascii_only=False):
    return sha(json.dumps(value, ensure_ascii=ascii_only, sort_keys=True,
                          allow_nan=False, separators=(',', ':')).encode())


class ECSFlow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-ecs-flow-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / 'plan.json'

    def run_plan(self, spec):
        raw = json_bytes(spec)
        self.plan.write_bytes(raw)
        before = {f.name: f.read_bytes() for f in self.root.iterdir()}
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, '--engine', ENGINE,
                                 'ecs-flow', 'run', '--plan', self.plan.name], capture_output=True, timeout=35)
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.root.iterdir()})
        return result

    def report(self, spec):
        result = self.run_plan(spec)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stderr, b'')
        report = json.loads(result.stdout)
        self.assertEqual(report['schema'], 'mossrail.ecs-flow-report/v1')
        return report

    def fixture(self):
        return json.loads(PLAN.read_bytes())

    def native(self, world, ops):
        path = self.root / 'direct.json'
        payload = {'version': 1, 'ops': ops}
        if world is not None:
            payload['world'] = world
        path.write_bytes(json_bytes(payload))
        return subprocess.run([ENGINE, 'ecs', 'apply', path], capture_output=True, timeout=20)

    def test_actual_native_world_roundtrip_and_query(self):
        spec = self.fixture()
        first = self.run_plan(spec)
        self.assertEqual(first.returncode, 0, first.stderr.decode())
        self.assertEqual(first.stdout, self.run_plan(spec).stdout)
        report = json.loads(first.stdout)
        world = report['world']
        queries = [{'op': 'query', 'all': [name], 'select': [name]} for name in world['types']]
        native = self.native(world, queries)
        self.assertEqual(native.returncode, 0, native.stdout.decode())
        oracle = json.loads(native.stdout)
        self.assertEqual(oracle['world'], world)
        for name, receipt in zip(world['types'], oracle['results']):
            expected = [
                {'entity': {'slot': slot, 'generation': world['slots'][slot][0]},
                 'components': {name: value}}
                for slot, value in world['types'][name]['rows']
            ]
            self.assertEqual(receipt['rows'], expected)

    def test_parallel_disjoint_writes_conflict_and_selective_delta(self):
        spec = self.fixture()
        spec['select'] = ['Position']
        result = self.report(spec)
        movers = {sys['action']['type']: sys for sys in spec['systems'] if sys['action']['kind'] == 'add'}
        advance, recharge = movers['Position']['id'], movers['Charge']['id']
        inspect, = (sys['id'] for sys in spec['systems'] if sys['action']['kind'] == 'inspect')
        steps = result['steps']
        self.assertEqual([step['tick'] for step in steps], list(range(3)))
        for i, step in enumerate(steps, 1):
            self.assertIn(sorted([advance, recharge]), step['waves'])
            observed = step['queries'][inspect]['rows']
            readings = {r['entity']['slot']: r['components'] for r in observed}
            self.assertEqual(readings[0]['Position']['x'], 10 + 3*i)
            self.assertEqual(readings[1]['Charge']['value'], 2 + 2*i)
            self.assertEqual(step['queries'][inspect]['count'], len(observed))
            self.assertEqual(step['queries'][inspect]['digest'], canonical_sha(observed))
        self.assertEqual(result['resources'], spec['resources'])

        projected = result['projected']
        world = result['world']
        self.assertEqual(projected['slots'], world['slots'])
        self.assertEqual(projected['types'], {name: world['types'][name] for name in spec['select']})
        self.assertLess(len(projected['types']), len(world['types']))
        oracle = self.native(projected, [{'op': 'query', 'limit': 0}])
        self.assertEqual(oracle.returncode, 0)
        self.assertEqual(json.loads(oracle.stdout)['world'], projected)

        replay = result['replication']
        self.assertTrue(replay['verified'])
        initial_native = self.native(None, spec['initial'])
        self.assertEqual(initial_native.returncode, 0)
        base = json.loads(initial_native.stdout)['world']
        self.assertEqual(replay['before_sha256'], canonical_sha(base))
        self.assertEqual(replay['after_sha256'], canonical_sha(world))
        delta = replay['delta']
        self.assertEqual(delta['base_sha256'], canonical_sha(base, ascii_only=True))
        self.assertEqual(delta['result_sha256'], canonical_sha(world, ascii_only=True))
        reconstructed = copy.deepcopy(base)
        for index, generation, alive in delta['slots']:
            before = [generation, alive]
            if index == len(reconstructed['slots']):
                reconstructed['slots'].append(before)
            else:
                reconstructed['slots'][index] = before
        for name, changes in delta['types'].items():
            old = reconstructed['types'].get(name, {'fields': changes.get('fields'), 'rows': []})
            rows = dict(old['rows'])
            for index, generation in changes['deletes']:
                self.assertEqual(base['slots'][index][0], generation)
                del rows[index]
            for index, generation, data in changes['upserts']:
                self.assertEqual(reconstructed['slots'][index], [generation, True])
                rows[index] = data
            reconstructed['types'][name] = {**old, 'rows': [list(row) for row in sorted(rows.items())]}
        self.assertEqual(reconstructed, world)

        changed = copy.deepcopy(spec)
        conflict = copy.deepcopy(movers['Position'])
        conflict.update(id='conflicting-writer', after=[])
        conflict['action']['amount'] = 1
        changed['systems'].append(conflict)
        doubled = self.report(changed)
        for step in doubled['steps']:
            first = next(i for i, wave in enumerate(step['waves']) if advance in wave)
            other = next(i for i, wave in enumerate(step['waves']) if conflict['id'] in wave)
            self.assertNotEqual(first, other)
        self.assertEqual(doubled['world']['types']['Position']['rows'][0][1]['x'], 22)

    def test_destroyed_generation_is_not_reused_as_old_handle(self):
        result = self.report(self.fixture())
        world = result['world']
        self.assertEqual(world['slots'][:3], [[1, True], [1, True], [2, False]])
        old = {'slot': 2, 'generation': 1}
        operations = [{'op': 'spawn', 'as': 'replacement'}, {'op': 'alive', 'entity': old},
                      {'op': 'alive', 'entity': 'replacement'},
                      {'op': 'get', 'entity': 'replacement', 'type': 'Position'}]
        run = self.native(world, operations)
        self.assertEqual(run.returncode, 0, run.stdout.decode())
        spawn, stale, live, cleared = json.loads(run.stdout)['results']
        self.assertEqual(spawn['entity'], {'slot': 2, 'generation': 2})
        self.assertFalse(stale['alive'])
        self.assertTrue(live['alive'])
        self.assertIsNone(cleared['data'])
        denied = self.native(world, [{'op': 'get', 'entity': old, 'type': 'Position'}])
        self.assertEqual(denied.returncode, 2)
        self.assertEqual(json.loads(denied.stdout)['code'], 'MR_ECS_STALE_ENTITY')

    def test_waves_resources_observers_and_selective_replica(self):
        spec=self.fixture()
        spec['select']=['Position']
        out=self.report(spec)
        self.assertEqual([s['waves'] for s in out['steps']],
                         [[['advance','recharge'],['observe'],['cleanup']]]*3)
        self.assertEqual(out['world']['types']['Position']['rows'],[[0,{'x':19}]])
        self.assertEqual(out['world']['types']['Charge']['rows'],[[1,{'value':8}]])
        self.assertEqual(out['projected']['slots'],out['world']['slots'])
        self.assertEqual(set(out['projected']['types']),{'Position'})
        self.assertEqual(out['resources'],{'rate':3})
        self.assertTrue(out['replication']['verified'])
        self.assertEqual(out['steps'][-1]['world_sha256'],out['replication']['after_sha256'])
        died=[e for e in out['events'] if e['kind']=='destroy']
        self.assertEqual([(e['tick'],e['entity']) for e in died],[(0,{'slot':2,'generation':1})])
        writes=[e for e in out['events'] if e['kind']=='fields_changed']
        self.assertEqual(len(writes),6)
        self.assertTrue(all(e['wave']==0 for e in writes))
        self.assertEqual(out['archetypes']['live_count'],2)

    def test_write_conflict_is_serial_and_spawn_recycles_actual_slot(self):
        spec=self.fixture()
        spec['ticks']=1
        query={'all':['Position'],'none':['Temporary'],'select':['Position']}
        spec['systems'].append({'id':'writeAgain','after':[],'query':query,
                                'action':{'kind':'add','type':'Position','field':'x','amount':1}})
        spec['systems'].append({'id':'reuse','after':['cleanup','writeAgain'],
                                 'query':{'all':[],'none':[],'select':[]},
                                 'action':{'kind':'spawn','rows':{'Position':{'x':77}},'count':1}})
        out=self.report(spec)
        waves=out['steps'][0]['waves']
        self.assertNotEqual(next(i for i,w in enumerate(waves) if 'advance' in w),
                            next(i for i,w in enumerate(waves) if 'writeAgain' in w))
        self.assertEqual(waves[-1],['reuse'])
        self.assertEqual(out['world']['slots'][2],[2,True])
        self.assertEqual(out['world']['types']['Position']['rows'],[[0,{'x':14}],[2,{'x':77}]])
        self.assertTrue(any(e['kind']=='spawn' and e['entity']=={'slot':2,'generation':2} for e in out['events']))

    def test_native_parent_resolution_and_semantic_edges(self):
        transform={'x':'number','y':'number','rotation_degrees':'number','sx':'number','sy':'number'}
        def row(x,y): return {'x':x,'y':y,'rotation_degrees':0,'sx':1,'sy':1}
        spec={'schema':'mossrail.ecs-flow/v1','ticks':1,'resources':{},'select':['Transform2D','WorldAffine2D','Parent'],
              'initial':[{'op':'define','type':'Transform2D','fields':transform},
                         {'op':'define','type':'Parent','fields':{'generation':'integer','slot':'integer'}},
                         {'op':'spawn','as':'root'},{'op':'spawn','as':'child'},
                         {'op':'set','entity':'root','type':'Transform2D','data':row(10,10)},
                         {'op':'set','entity':'child','type':'Transform2D','data':row(3,4)},
                         {'op':'set','entity':'child','type':'Parent','data':{'slot':0,'generation':1}}],
              'systems':[{'id':'resolve','after':[],'query':{'all':[],'none':[],'select':[]},
                          'action':{'kind':'resolve'}}]}
        result=self.report(spec)
        rows=dict(result['world']['types']['WorldAffine2D']['rows'])
        self.assertEqual([rows[1]['tx'],rows[1]['ty']],[13,14])
        edge=result['archetypes']['dependencies'][0]
        self.assertTrue(edge['resolved'])
        self.assertEqual(edge['parent'],{'slot':0,'generation':1})
        self.assertTrue(any(e['kind']=='schema_changed' and e['component']=='WorldAffine2D' for e in result['events']))
        self.assertTrue(result['replication']['verified'])

    def test_cycle_rejected_before_simulation(self):
        spec = self.fixture()
        systems = spec['systems']
        left, right = copy.deepcopy(systems[:2])
        left['after'] = [right['id']]
        right['after'] = [left['id']]
        spec['systems'] = [left, right, *systems[2:]]
        result = self.run_plan(spec)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'')
        diagnostics = json.loads(result.stderr)['diagnostics']
        self.assertTrue(diagnostics[0]['code'].startswith('MR_ECS'), diagnostics)


if __name__ == '__main__':
    unittest.main()
