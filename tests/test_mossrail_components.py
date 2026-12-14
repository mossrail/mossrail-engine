"""End-to-end local component composition with revisioned atomic transactions."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else ROOT / 'build/engine'


def operation(id_, action, **args):
    return {'id': id_, 'action': action, 'args': args}


def tx(*ops, expect=None):
    return {'ops': list(ops), **({'expect_revision': expect} if expect is not None else {})}


def plan(instances, *transactions):
    return {'schema': 'mossrail.component-plan/v1', 'instances': instances,
            'transactions': list(transactions)}


def instance(id_, kind, needs=None):
    return {'id': id_, 'kind': kind, **({'needs': needs} if needs is not None else {})}


class Components(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mr-components-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / 'plan.json'

    def cli(self, *args):
        before = {f.name: f.read_bytes() for f in self.root.iterdir()}
        result = subprocess.run([ROOT / 'mossrail', '--workspace', self.root, '--engine', ENGINE, 'components', *args],
                                capture_output=True, timeout=25)
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.root.iterdir()})
        return result

    def run_plan(self, spec, *args):
        self.source.write_text(json.dumps(spec), encoding='utf-8')
        return self.cli('run', '--plan', self.source.name, *args)

    def good(self, result):
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stderr, b'')
        return json.loads(result.stdout)

    def report(self, spec, *args):
        doc = self.good(self.run_plan(spec, *args))
        self.assertEqual(doc['schema'], 'mossrail.component-report/v1')
        return doc

    def receipts(self, report, statuses):
        rows = report['transactions']
        self.assertEqual([row['ok'] for row in rows], statuses)
        for index, row in enumerate(rows):
            if index:
                self.assertEqual(row['revision_before'], rows[index-1]['revision_after'])
                self.assertEqual(row['tick_before'], rows[index-1]['tick_after'])
            if row['ok']:
                self.assertEqual(row['tick_after'], row['tick_before']+1)
                self.assertNotEqual(row['revision_before'], row['revision_after'])
            else:
                self.assertEqual(row['tick_after'], row['tick_before'])
                self.assertEqual(row['revision_before'], row['revision_after'])
                self.assertTrue(row['diagnostic']['code'])
        return rows

    def test_quest_completion_gates_dependency_xp_and_rolls_back_previous_ops(self):
        model = plan(
            [instance('q', 'quest'), instance('p', 'progression', ['q']),
             instance('masked', 'progression')],
            tx(operation('q', 'accept', id='outpost', objectives=['enter', 'signal'])),
            tx(operation('q', 'advance', id='outpost', objective='enter'),
               operation('p', 'grant_xp', amount=125, quest_component='q', quest='outpost')),
            tx(operation('q', 'advance', id='outpost', objective='enter'),
               operation('q', 'advance', id='outpost', objective='signal'),
               operation('q', 'complete', id='outpost'),
               operation('p', 'grant_xp', amount=125, quest_component='q', quest='outpost')),
            tx(operation('p', 'grant_xp', amount=125, quest_component='q', quest='outpost')),
            tx(operation('masked', 'grant_xp', amount=125, quest_component='q', quest='outpost')),
        )
        result = self.report(model)
        rows = self.receipts(result, [True, False, True, False, False])
        self.assertEqual(rows[1]['operation_index'], 1)
        self.assertEqual(rows[4]['diagnostic']['code'], 'MR_COMPONENT_DEPENDENCY')
        self.assertEqual(result['instances']['q']['state']['quests']['outpost']['status'], 'complete')
        self.assertEqual(result['instances']['p']['needs'], ['q'])
        self.assertEqual(result['instances']['p']['state']['xp'], 125)
        self.assertEqual(result['instances']['p']['state']['level'], 2)
        self.assertEqual(result['instances']['masked']['state']['xp'], 0)
        self.assertEqual(self.run_plan(model).stdout, self.run_plan(model).stdout)

    def test_declared_character_camera_dependency_and_undeclared_rollback(self):
        model = plan(
            [instance('runner', 'character'), instance('cam', 'camera', ['runner']),
             instance('unbound', 'camera')],
            tx(operation('runner', 'move', x=12, z=7),
               operation('cam', 'follow', target='runner', mode='third')),
            tx(operation('runner', 'move', x=900, z=900),
               operation('unbound', 'follow', target='runner', mode='third')),
            tx(operation('cam', 'update')),
        )
        result = self.report(model)
        checks = self.receipts(result, [True, False, True])
        self.assertEqual(checks[1]['diagnostic']['code'], 'MR_COMPONENT_DEPENDENCY')
        self.assertEqual(checks[1]['operation_index'], 1)
        states = result['instances']
        self.assertEqual(states['runner']['state']['position'], [12, 0, 7])
        self.assertEqual(states['cam']['state']['target_position'], [12, 0, 7])
        self.assertEqual(states['cam']['state']['eye'], [12, 4, -1])
        self.assertIsNone(states['unbound']['state']['target'])

    def test_explicit_native_binding_projects_real_runtime_to_components(self):
        model = plan([instance('runner', 'character'), instance('cam', 'camera', ['runner'])])
        model['native'] = {'character': 'runner', 'camera': 'cam', 'mode': 'third'}
        refused = self.run_plan(model)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(json.loads(refused.stderr)['diagnostics'][0]['code'], 'MR_COMPONENT_NATIVE')
        result = self.report(model, '--native-check')
        witness = subprocess.run([ENGINE, 'runtime-check'], capture_output=True,
                                 check=True, timeout=20)
        frames = json.loads(witness.stdout)
        x, z = frames[-1]['world']
        self.assertEqual(result['native']['telemetry_sha256'], hashlib.sha256(witness.stdout).hexdigest())
        self.assertEqual(result['native']['sample_count'], len(frames))
        self.assertEqual(result['native']['last_position'], [x, 0, z])
        self.receipts(result, [True] * len(frames))
        self.assertEqual(result['instances']['runner']['state']['position'], [x, 0, z])
        self.assertEqual(result['instances']['cam']['state']['eye'], [x, 4, z-8])

    def test_inventory_and_crafting_are_reusable_and_atomic(self):
        model = plan(
            [instance('pack', 'inventory'), instance('forge', 'crafting')],
            tx(operation('pack', 'add', items={'ore': 3}),
               operation('pack', 'equip', slot='body', item='ore'),
               operation('forge', 'stock', items={'ore': 3}),
               operation('forge', 'define', id='plate', inputs={'ore': 3}, outputs={'bar': 1})),
            tx(operation('forge', 'craft', id='plate'),
               operation('pack', 'remove', items={'ore': 3})),
            tx(operation('forge', 'craft', id='plate')),
        )
        report = self.report(model)
        self.receipts(report, [True, False, True])
        self.assertEqual(report['instances']['pack']['state'],
                         {'stock': {'ore': 3}, 'equipped': {'body': 'ore'}, 'claimed': {}})
        self.assertEqual(report['instances']['forge']['state']['stock'], {'bar': 1})

    def test_gathered_resource_receipt_is_claimed_exactly_once(self):
        model = plan([instance('quarry', 'gathering'), instance('pack', 'inventory', ['quarry'])],
            tx(operation('quarry', 'define', id='ridge', item='ore', remaining=6),
               operation('quarry', 'gather', id='ridge', quantity=4),
               operation('pack', 'claim', source='quarry')),
            tx(operation('pack', 'claim', source='quarry')),
            tx(operation('quarry', 'gather', id='ridge', quantity=2),
               operation('pack', 'claim', source='quarry')),
        )
        report = self.report(model)
        self.receipts(report, [True, False, True])
        self.assertEqual(report['instances']['pack']['state']['stock'], {'ore': 6})
        self.assertEqual(report['instances']['pack']['state']['claimed'], {'quarry': 2})
        self.assertEqual(report['instances']['quarry']['state']['deposits']['ridge']['remaining'], 0)

    def test_local_save_and_peer_receipt_reject_stale_replays(self):
        model = plan(
            [instance('pack', 'inventory'), instance('slot', 'save', ['pack']),
             instance('left', 'multiplayer', ['pack']), instance('right', 'multiplayer', ['left'])],
            tx(operation('pack', 'add', items={'ore': 2}),
               operation('slot', 'write', slot='test', target='pack', expected=0),
               operation('left', 'bind', peer='alice'), operation('right', 'bind', peer='bob'),
               operation('left', 'send', peer='bob', target='pack', expected=0),
               operation('right', 'receive', peer='alice', source='left')),
            tx(operation('pack', 'add', items={'ore': 8}),
               operation('slot', 'write', slot='test', target='pack', expected=0)),
            tx(operation('right', 'receive', peer='alice', source='left')),
            tx(operation('slot', 'read', slot='test')),
        )
        in_process = self.report(model)
        report = self.report(model, '--local-transport')
        self.assertEqual(in_process['checkpoint'], report['checkpoint'])
        self.assertTrue(all('transport' not in row for row in in_process['transactions']))
        receipts = self.receipts(report, [True, False, False, True])
        self.assertEqual(receipts[1]['diagnostic']['code'], 'MR_COMPONENT_SAVE_CONFLICT')
        self.assertEqual(receipts[2]['diagnostic']['code'], 'MR_COMPONENT_PEER_CONFLICT')
        state = report['instances']
        slot = state['slot']['state']['slots']['test']
        peer = state['right']['state']['last_frame']
        self.assertEqual(slot['rev'], 1)
        self.assertEqual(peer['sequence'], 1)
        self.assertEqual(peer['sender'], 'alice')
        self.assertEqual(peer['receiver'], 'bob')
        self.assertEqual(slot['state'], state['pack']['state'])
        self.assertEqual(peer['state'], state['pack']['state'])
        self.assertEqual(peer, state['left']['state']['last_frame'])
        framed = json.dumps(peer, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')
        self.assertEqual(receipts[0]['transport'], [{'source': 'left', 'receiver': 'right',
                                                    'bytes': len(framed)}])
        self.assertNotIn('transport', receipts[2])
        self.assertEqual(state['pack']['state']['stock'], {'ore': 2})

    def test_checkpoint_restore_validates_revision_and_preserves_atomic_state(self):
        config = [instance('s', 'settings')]
        first = plan(config, tx(operation('s', 'set', key='music_volume', value=19)))
        result = self.report(first)
        checkpoint = self.good(self.run_plan(first, '--format', 'checkpoint'))
        self.assertEqual(checkpoint, result['checkpoint'])
        path = self.root / 'checkpoint.json'
        path.write_text(json.dumps(checkpoint))
        last_revision = result['transactions'][-1]['revision_after']
        resume = plan(config,
                      tx(operation('s', 'set', key='music_volume', value=97), expect='0'*64),
                      tx(operation('s', 'set', key='sfx_volume', value=37), expect=last_revision))
        restored = self.report(resume, '--restore', path.name)
        receipts = self.receipts(restored, [False, True])
        self.assertEqual(receipts[0]['revision_before'], last_revision)
        self.assertEqual(receipts[0]['tick_before'], 1)
        self.assertEqual(receipts[0]['diagnostic']['code'], 'MR_COMPONENT_STALE')
        state = restored['instances']['s']['state']
        self.assertEqual((state['music_volume'], state['sfx_volume']), (19, 37))
        tampered = copy.deepcopy(checkpoint)
        tampered['sha256'] = '0'*64
        path.write_text(json.dumps(tampered))
        invalid = self.run_plan(resume, '--restore', path.name)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(invalid.stdout, b'')
        self.assertEqual(json.loads(invalid.stderr)['diagnostics'][0]['code'], 'MR_COMPONENT_SAVE_CHECKSUM')

    def test_catalog_and_dependency_declaration_validation(self):
        catalog = self.good(self.cli('catalog'))
        self.assertEqual(catalog['schema'], 'mossrail.component-catalog/v1')
        keys = set(catalog['components'])
        self.assertTrue({'quest', 'progression', 'settings', 'camera', 'character',
                         'inventory', 'crafting', 'weather', 'save'} <= keys)
        self.assertRegex(catalog['sha256'], r'^[0-9a-f]{64}$')
        self.assertEqual(catalog['components']['inventory']['actions'], sorted(
            catalog['components']['inventory']['actions']))
        spec = plan([instance('one', 'settings', ['two']), instance('two', 'settings', ['one'])])
        adopted = self.report(spec)
        self.assertEqual(adopted['catalog_sha256'], catalog['sha256'])
        self.assertEqual(adopted['instances']['one']['needs'], ['two'])
        self.assertEqual(adopted['instances']['two']['needs'], ['one'])
        for dependency in ('missing', 'one'):
            config = [instance('one', 'settings', [dependency])]
            invalid = self.run_plan(plan(config, tx(operation('one', 'set', key='music_volume', value=19))))
            self.assertNotEqual(invalid.returncode, 0)
            self.assertEqual(invalid.stdout, b'')
            self.assertEqual(json.loads(invalid.stderr)['diagnostics'][0]['code'], 'MR_COMPONENT_PLAN')


if __name__ == '__main__':
    unittest.main()
