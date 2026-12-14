"""Execute the fixed independent component, asset and simulation jobs."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault, Workspace
from mossrail_foundation_parallel import SPEC, run


class FoundationParallel(unittest.TestCase):
    def test_actual_commands_match_by_value(self):
        engine = Path(os.environ.get("MOSSRAIL_TEST_ENGINE", ROOT / "build/engine"))
        with Workspace(ROOT, engine, read_only=True) as workspace:
            report = run(workspace, {"schema": SPEC})
        self.assertTrue(report["serial_parallel_identical"])
        self.assertEqual(report["workers"], 3)
        entries = {row["id"]: row for row in report["jobs"]}
        self.assertEqual(set(entries), {"components", "asset", "simulation", "validation"})
        self.assertTrue(all(row["isolated"] for row in entries.values()))
        self.assertEqual(entries["components"]["facts"]["camera_target"], [23, 0, 12])
        self.assertEqual(entries["asset"]["facts"]["derivatives"], ["png", "thumb.png"])
        self.assertEqual(entries["simulation"]["facts"]["goal_tick"], 6)
        self.assertEqual(entries["validation"]["exit"], 2)
        self.assertEqual(entries["validation"]["facts"]["diagnostic"], "MR_COMPONENT_PLAN")

    def test_rejects_external_job_configuration(self):
        with self.assertRaises(Fault):
            run(None, {"schema": SPEC, "jobs": []})


if __name__ == "__main__":
    unittest.main()
