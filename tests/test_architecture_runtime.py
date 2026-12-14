from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_architecture_runtime import run
from mossrail_document import Fault


class ArchitectureRuntime(unittest.TestCase):
    host=SimpleNamespace(engine=ROOT/'build/engine')

    def check_core(self, report):
        self.assertEqual([x['operation'] for x in report['diagnostics']],['inspect','validate'])
        for receipt in report['diagnostics']:
            self.assertEqual(receipt['success_exit'],0)
            self.assertEqual(receipt['missing_exit'],4)
            self.assertEqual(receipt['diagnostic'],{'code':'MR_IO','severity':'error','stream':'stderr'})
        core=report['performance']
        self.assertEqual(core['workload']['mode'],'headless')
        self.assertEqual(core['frame_times']['count'],4)
        self.assertIs(type(core['frame_times']['p95_ns']),int)
        self.assertGreater(core['frame_times']['p95_ns'],0)
        self.assertFalse(report['external_network_used'])

    def test_real_core_without_optional_provider(self):
        with patch('mossrail_profiler.software_timer',side_effect=AssertionError('optional must not launch')):
            report=run(self.host,{'frames':4,'optional':'disabled'})
        self.check_core(report)
        self.assertEqual(report['optional']['status'],'disabled')
        self.assertIsNone(report['optional']['measurement'])

    def test_typed_optional_failure_does_not_invalidate_real_core(self):
        # Inject only local provider availability; CLI and native timings remain real.
        with patch('mossrail_profiler.software_timer',
                   side_effect=Fault('MR_SHADER_COMPUTE_BACKEND','Local provider unavailable.')):
            report=run(self.host,{'frames':4,'optional':'auto'})
        self.check_core(report)
        self.assertEqual(report['optional']['status'],'unavailable')
        self.assertEqual(report['optional']['diagnostic_code'],'MR_SHADER_COMPUTE_BACKEND')
        self.assertIsNone(report['optional']['measurement'])

    def test_unapproved_spec_is_rejected_before_any_backend(self):
        for spec in ({'frames':0,'optional':'disabled'},{'frames':True,'optional':'auto'},
                     {'frames':4,'optional':'shell'}):
            with self.assertRaises(Fault):
                run(None,spec)


if __name__=='__main__':
    unittest.main()
