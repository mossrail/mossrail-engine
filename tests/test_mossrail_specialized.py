"""End-to-end agent interface; exercise the entry point, not mocked descriptors."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(os.environ.get('MOSSRAIL_TEST_ENGINE',ROOT/'build'/'engine')).resolve()
KNOWN=set(('animation-editor animation-graph shader material vfx ui dialogue quest behavior-tree '
           'terrain tilemap navigation input audio-mixer cinematic-sequencer frame-debugger '
           'render-graph-viewer physics-debugger network-debugger profiler memory-profiler '
           'build-package localization data-table asset-dependencies').split())

def cli(*args,root=ROOT,ok=True):
    p=subprocess.run([ROOT/'mossrail','--workspace',root,'--engine',ENGINE,'specialized',*args],
                     cwd=ROOT,capture_output=True,timeout=70,
                     env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','MESA_SHADER_CACHE_DISABLE':'true'})
    if ok: assert p.returncode==0,(args,p.stderr[:2000])
    return p

def result(p):
    return json.loads(p.stdout)

def live(job,folder,ok=True):
    (folder/'job.json').write_text(json.dumps(job))
    return cli('run',job['tool'],'--job','job.json',root=folder,ok=ok)

class Specialist(unittest.TestCase):
    def test_all_25_real_tool_receipts(self):
        cat=result(cli('catalog'))
        ids={e['id'] for e in cat['tools']}
        self.assertEqual(ids,KNOWN);self.assertEqual(len(cat['tools']),25)
        def run(tool):
            r=result(cli('run',tool,'--sample'))
            assert r['schema']=='mossrail.specialized-receipt/v1' and r['tool']==tool,r
            for row in r['input_pins'].values():
                if 'sha256' in row:
                    assert sha256((ROOT/row['path']).read_bytes()).hexdigest()==row['sha256'], row
            return tool,r['result']
        with ThreadPoolExecutor(max_workers=3) as pool:r=dict(pool.map(run,sorted(ids)))
        self.assertEqual(len(r['animation-editor']['frames']),6)
        self.assertTrue(r['animation-graph']['validation']['native_skin'])
        self.assertFalse(r['shader']['history'][0]['accepted'])
        self.assertTrue(r['material']['history'][0]['accepted'])
        self.assertGreater(r['vfx']['totals']['collisions'],0)
        self.assertGreater(r['ui']['bytes'],20000)
        talk=next(v for v in r['dialogue']['instances'].values() if v['kind']=='dialog')
        self.assertEqual(talk['state']['last_choice'],{'dialog':'edge','choice':'ok'})
        self.assertEqual(r['quest']['instances']['parcel']['state']['quests']['delivery']['status'],'complete')
        self.assertEqual(r['behavior-tree']['goal']['first_tick'],6)
        self.assertGreater(r['terrain']['stats']['evictions'],0)
        self.assertTrue(r['tilemap']['replay_goal_gate'])
        self.assertEqual(r['navigation']['checks'][0]['witness']['cost_milli_tiles'],10000)
        self.assertEqual(len(r['input']['frames']),42)
        self.assertEqual(r['audio-mixer']['frames'],192000)
        self.assertFalse(r['audio-mixer']['output_written'])
        self.assertEqual(r['cinematic-sequencer']['timeline']['duration_ms'],1250)
        self.assertGreater(r['frame-debugger']['commands'],0)
        graph=r['render-graph-viewer']
        self.assertTrue(any(e['kind']=='render-target' and e['from']=='courtyard' and e['to']=='presentation' for e in graph['edges']))
        self.assertEqual(graph['passes'][-1]['rgba_sha256'],r['frame-debugger']['passes']['presentation']['rgba_sha256'])
        self.assertEqual(r['physics-debugger']['results'][-1]['id'],3)
        self.assertFalse(r['network-debugger']['real_network'])
        self.assertEqual(sum(l['lost'] for l in r['network-debugger']['lanes'].values()),5)
        self.assertGreater(len(r['profiler']['phases']),3)
        self.assertGreater(r['memory-profiler']['process']['max_rss_bytes'],0)
        self.assertIsNotNone(r['build-package']['plan'])
        self.assertTrue(r['localization']['roundtrip_equal'])
        self.assertEqual(len(r['data-table']['rows']),2)
        self.assertEqual(r['asset-dependencies']['summary']['edges'],25)
        print('WORKFLOWS',len(r),'SHADERS',r['shader']['history'][0]['accepted'],r['material']['history'][0]['accepted'],
            'MIX',r['audio-mixer']['frames'],'PACKET_LOSS',5,'ASSET_EDGES',25)

    def test_edit_preview_stale_pin_shell_and_traversal_rejected(self):
        cat={x['id']:x for x in result(cli('catalog'))['tools']}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            p=root/'balance.json';b=(ROOT/'fixtures/balance-lab/baseline.json').read_bytes();p.write_bytes(b)
            job=cat['data-table']['job']
            job['parameters'].update(path='balance.json',edit={'id':'assalto','column':'auto_buy','value':True},
                                     expected_revision=sha256(b).hexdigest())
            receipt=result(live(job,root))
            self.assertFalse(receipt['result']['preview']['before'])
            self.assertTrue(receipt['result']['preview']['after'])
            self.assertEqual(p.read_bytes(),b)
            job['parameters']['expected_revision']='a'*64
            q=live(job,root,ok=False);self.assertNotEqual(q.returncode,0)
            self.assertIn(b'MR_SPECIALIZED_TABLE_CONFLICT',q.stderr)
            for path in ('../balance.json','--allow-write','/etc/passwd'):
                job['parameters']['path']=path
                self.assertNotEqual(live(job,root,ok=False).returncode,0)
            for badkey in ('argv','backend','shell'):
                mutant=dict(job,**{badkey: 'not allowed'})
                self.assertNotEqual(live(mutant,root,ok=False).returncode,0)
            link=root/'link.json';link.symlink_to(p)
            job['parameters']['path']='link.json'
            self.assertNotEqual(live(job,root,ok=False).returncode,0)

    def test_virtual_parameter_change_and_raw_html(self):
        cat={x['id']:x for x in result(cli('catalog'))['tools']}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'plan.json').write_bytes((ROOT/'fixtures/sim-gameplay/ronda.json').read_bytes())
            job=cat['network-debugger']['job']
            job['parameters'].update(plan='plan.json',latency=0,jitter=0,loss_ppm=0)
            output=result(live(job,root))['result']
            self.assertEqual(sum(q['lost'] for q in output['lanes'].values()),0)
            self.assertFalse(output['real_network'])
            job['parameters']['latency']=61
            self.assertNotEqual(live(job,root,ok=False).returncode,0)
        response=cli('run','ui','--sample','--raw')
        self.assertTrue(response.stdout.lower().startswith(b'<!doctype html>'))
        self.assertEqual(sha256(response.stdout).hexdigest(),result(cli('run','ui','--sample'))['result_sha256'])

if __name__=='__main__':
    unittest.main(verbosity=2)
