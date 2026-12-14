"""Exercise a fixed native probe under measured Linux resource ceilings."""
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault
from mossrail_governance_limits import run, wait


def request():
    return {'operation':'physics-query','samples':9,'limits':{'cpu_seconds':1,
            'address_space_mib':64,'open_files':16,'file_bytes':4096,'deadline_ms':5000}}


@unittest.skipUnless(sys.platform=='linux' and Path('/usr/bin/prlimit').is_file(),'Linux resource limits')
class GovernanceLimits(unittest.TestCase):
    def test_native_work_and_exact_kernel_receipt(self):
        r=run(SimpleNamespace(engine=ROOT/'build/engine'),request())
        self.assertEqual(r['samples'],9)
        self.assertEqual(r['observed_kernel_limits'],{'cpu_seconds':[1,1],
                         'address_space_bytes':[2**26]*2,'open_files':[16,16],
                         'file_bytes':[4096,4096],'core_bytes':[0,0]})
        self.assertLessEqual(r['measurements']['output_bytes'],4096)
        self.assertGreater(r['measurements']['wall_ns'],0)
        self.assertGreater(r['measurements']['max_rss_bytes'],0)
        self.assertFalse(r['isolation']['rss_limit_applied'])
        self.assertFalse(r['isolation']['cgroups'])

    def test_reject_operations_paths_and_invalid_boolean(self):
        for patch in ({'operation':'anything-else'},{'program':'sleep'},{'samples':True}):
            with self.assertRaisesRegex(Fault,'fixed physics-query'):
                run(None,{**request(),**patch})
        spec=request()
        spec['limits']['open_files']=0
        with self.assertRaisesRegex(Fault,'ceilings'):
            run(None,spec)

    def test_parent_wall_deadline_reaps_fixed_wait_fixture(self):
        with self.assertRaises(Fault) as seen:
            wait(['/usr/bin/sleep','2'],ROOT,subprocess.DEVNULL,100)
        self.assertEqual(seen.exception.data['code'],'MR_GOVERNANCE_TIMEOUT')


if __name__=='__main__':
    unittest.main()
