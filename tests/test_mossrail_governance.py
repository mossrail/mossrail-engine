"""Read-only CLI governance with benign local files and fixed probes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(os.environ.get('MOSSRAIL_TEST_ENGINE',ROOT/'build/engine')).resolve()
def cli(*args,root=ROOT,ok=True):
    p=subprocess.run([ROOT/'mossrail','--workspace',root,'--engine',ENGINE,'governance','verify',*args],
                     cwd=ROOT,capture_output=True,timeout=60)
    if ok: assert p.returncode==0,(args,p.stderr)
    return p
class Governance(unittest.TestCase):
    def test_01_read_only_governance_full_baseline(self):
        p=ROOT/'fixtures/governance/review.json';before=p.read_bytes()
        r=json.loads(cli('--plan','fixtures/governance/review.json').stdout)['checks']
        d={v['id']:v for v in r['access']['decisions']}
        self.assertEqual(d['same-edit-read-only']['decision'],'MR_POLICY_READ_ONLY')
        self.assertTrue(d['independent-removal-approval']['approval_required'])
        self.assertFalse(d['different-project']['scope_allowed'])
        self.assertEqual(r['access']['executed_requests'],0)
        self.assertEqual(r['access']['approvals_issued'],0)
        self.assertEqual(r['import']['file_count'],2)
        self.assertEqual(r['import']['trust'],'untrusted-project-data')
        self.assertEqual(r['storage']['projected'],{'files':2,'bytes':564})
        self.assertEqual(r['storage']['stage_probe']['bytes_written'],92)
        self.assertTrue(r['limits']['isolation']['address_space_limit_applied'])
        self.assertEqual(r['limits']['observed_kernel_limits']['file_bytes'],[4096,4096])
        self.assertTrue(all(q['journal']['commits']==1 and q['stale_retry']=='MR_CONFLICT' and not q['review']['wrote']
                            for q in r['concurrency']['rounds']))
        self.assertEqual(p.read_bytes(),before)
        print('GOVERNANCE',len(d),'IMPORT',r['import']['file_count'],'STAGED',92,'RACES',len(r['concurrency']['rounds']))
    def test_02_quota_denies_before_staging_and_exact_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=b'known project data'
            p=root/'asset.txt'
            p.write_bytes(source)
            pin=sha256(source).hexdigest()
            s={'schema':'mossrail.governance-plan/v1','checks':{'storage':{
               'project':'ronda','existing':[],'incoming':[{'path':'asset.txt','sha256':pin}],
               'max_bytes':len(source)-1,'max_files':0,'stage_probe':True}}}
            plan=root/'plan.json';plan.write_text(json.dumps(s))
            p=cli('--plan','plan.json',root=root)
            measured=json.loads(p.stdout)['checks']['storage']
            self.assertEqual(measured['violations'],['bytes','files'])
            self.assertEqual(measured['stage_probe'],{'admitted':False,'files_written':0,'bytes_written':0,'temporary_verified':False})
            self.assertEqual(sorted(x.name for x in root.iterdir()),['asset.txt','plan.json'])
            self.assertEqual((root/'asset.txt').read_bytes(),source)
            s['checks']['storage']['existing']=[{'path':'asset.txt','sha256':pin}]
            plan.write_text(json.dumps(s))
            rejected=cli('--plan','plan.json',root=root,ok=False)
            self.assertNotEqual(rejected.returncode,0)
            self.assertIn(b'MR_GOVERNANCE_STORAGE_OVERLAP',rejected.stderr)

if __name__=='__main__':
    unittest.main(verbosity=2)
