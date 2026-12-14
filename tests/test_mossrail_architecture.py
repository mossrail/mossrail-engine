"""Architectural entrypoint and evidence bounds, including generated artifact read."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Workspace,encode
from mossrail_architecture_inspection import run as inspect
import mossrail_project_index as index

ENGINE=Path(os.environ.get('MOSSRAIL_TEST_ENGINE',ROOT/'build/engine')).resolve()

def cli(*args,root=ROOT,expected=0):
    p=subprocess.run([ROOT/'mossrail','--workspace',root,'--engine',ENGINE,*args],
                     cwd=ROOT,capture_output=True,timeout=70,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
    if expected is not None:
        assert p.returncode==expected, (args,p.returncode,p.stderr[:2000])
    return p

class Rules(unittest.TestCase):
    def test_01_registered_release_surface_live_and_scoped(self):
        r=json.loads(cli('architecture','verify','--plan','fixtures/architecture/release.json').stdout)
        self.assertEqual(r['checks_run'],1)
        self.assertEqual(len(r['rules']),15)
        self.assertEqual([p['id'] for p in r['rules'] if p['receipt_sha256']],[8,15])
        release=r['checks']['release']['result']
        self.assertGreaterEqual(release['verified_usage_routes'],90)
        self.assertEqual(len(release['gates']),2)
        self.assertTrue(all(g['exit']==0 for g in release['gates']))
        print('REGISTERED',release['verified_usage_routes'])

    def test_02_selective_open_trace_for_real_generated_result(self):
        real=cli('optimize','compare','--plan','fixtures/optimization/lab.json','--part','stream').stdout
        self.assertEqual(json.loads(real)['schema'],'mossrail.optimization-report/v1')
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); (folder/'data').mkdir();(folder/'data'/'nested').mkdir()
            (folder/'data'/'nested'/'ignored.txt').write_bytes(b'not part of the selected input')
            (folder/'data'/'ignored.json').write_bytes(b'{"schema":"unselected"}')
            (folder/'data'/'artifact.json').write_bytes(real)
            (folder/'scene.json').write_bytes((ROOT/'fixtures/scene-graph/stage.json').read_bytes())
            params={'sources':['scene.json'],'query':{'kind':'node','contains':'','limit':1,'offset':0},
                    'directory':'data','artifacts':[{'path':'data/artifact.json','sha256':sha256(real).hexdigest(),
                                                   'schema':'mossrail.optimization-report/v1'}]}
            with Workspace(folder,ENGINE,read_only=True) as w:
                read,fd,scan=w.read,index.file_fd,os.scandir
                observed={'content':[],'index':[],'list':[]}
                def track_read(path,*a,**k):
                    observed['content'].append(path)
                    return read(path,*a,**k)
                def track_fd(parent,name,*a,**k):
                    observed['index'].append(name)
                    return fd(parent,name,*a,**k)
                def track_scan(path):
                    observed['list'].append(path)
                    return scan(path)
                with patch.object(w,'read',track_read),patch.object(index,'file_fd',track_fd),patch.object(os,'scandir',track_scan):
                    report=inspect(w,params)
                self.assertEqual(observed['content'],['data/artifact.json'])
                self.assertTrue(observed['index'])
                self.assertEqual(set(observed['index']),{'scene.json'})
                self.assertEqual(len(observed['list']),1)
                self.assertIsInstance(observed['list'][0],int)
                self.assertEqual(report['page']['total'],2)
                self.assertEqual(report['page']['next_offset'],1)
                self.assertEqual(report['artifacts'][0]['bytes'],len(real))
                self.assertEqual(report['read_scope']['recursive_directory_walks'],0)
                digest=report.pop('receipt_sha256')
                self.assertEqual(digest,sha256(encode(report)).hexdigest())
            plan={'schema':'mossrail.architecture-plan/v1','checks':{'inspection':params}}
            (folder/'plan.json').write_text(json.dumps(plan))
            actual=json.loads(cli('architecture','verify','--plan','plan.json',root=folder).stdout)
            self.assertEqual(actual['checks']['inspection']['result']['artifacts'][0]['sha256'],sha256(real).hexdigest())
            print('SELECTIVE',len(observed['content']),len(set(observed['index'])),len(observed['list']))

    def test_03_read_only_checks_refuse_unknown_execution_and_bad_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json'
            for body in [{'schema':'mossrail.architecture-plan/v1','checks':{'program':{'argv':['sh']}}},
                         {'schema':'mossrail.architecture-plan/v1','checks':{'release':{'surface':'production-local','argv':['sh']}}}]:
                p.write_text(json.dumps(body))
                r=cli('architecture','verify','--plan','plan.json',root=Path(d),expected=None)
                self.assertNotEqual(r.returncode,0)
                self.assertIn(b'MR_ARCHITECTURE_PLAN',r.stderr)
    def test_04_compact_multiple_lanes_without_installed_gfx_provider(self):
        plan='fixtures/architecture/headless.json'
        r=json.loads(cli('architecture','verify','--plan',plan).stdout)
        self.assertEqual(set(r['checks']),{'visual','inspection','transactions','runtime'})
        self.assertEqual(r['checks_run'],4)
        self.assertTrue(r['checks']['transactions']['result']['passed'])
        for val in r['checks'].values():
            self.assertEqual(sha256(encode(val['result'])).hexdigest(),val['receipt_sha256'])
        print('HEADLESS',r['checks_run'])
if __name__=='__main__':unittest.main(verbosity=2)
