"""Use the real scene.query CLI with audited environment and exact byte reports."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault
from mossrail_foundation_budget import run


@unittest.skipUnless(sys.platform=='linux','Linux seccomp')
class FoundationBudget(unittest.TestCase):
    def test_same_projection_lower_bytes_and_no_parent_secret_inheritance(self):
        marker='not-a-secret-sentinel-9f883442'
        with patch.dict(os.environ,{'MOSSRAIL_TEST_API_TOKEN':marker}):
            report=run(SimpleNamespace(engine=ROOT/'build/engine'),{'nodes':32})
        self.assertTrue(report['equivalent_projection'])
        self.assertEqual(report['rows'],32)
        self.assertGreater(report['saved_canonical_bytes'],0)
        self.assertEqual(report['saved_canonical_bytes'],
                         report['full']['canonical_bytes']-report['compact']['canonical_bytes'])
        self.assertIsNone(report['tokens_measured'])
        proof=report['isolation']
        self.assertTrue(proof['socket_filter_loaded'])
        self.assertFalse(proof['inherited_env'])
        self.assertEqual(proof['allowlisted_env_keys'],['LC_ALL','PATH','PYTHONDONTWRITEBYTECODE'])
        self.assertNotIn(marker,json.dumps(report))
        self.assertNotIn('MOSSRAIL_TEST_API_TOKEN',json.dumps(report))
        for sample in (report['full'],report['compact']):
            self.assertGreater(sample['wall_ns'],0)
            self.assertGreater(sample['max_rss_bytes'],0)
            self.assertEqual(type(sample['cpu_system_ns']),int)

    def test_no_commands_in_scope(self):
        for invalid in ({'nodes':2,'command':'x'}, {'nodes':65}, {'nodes':True}):
            with self.assertRaises(Fault):
                run(None,invalid)


if __name__=='__main__':
    unittest.main()
