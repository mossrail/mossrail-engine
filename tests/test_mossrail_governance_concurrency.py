"""Positive managed scene CAS contention with a disposable harmless fixture."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault, Workspace
from mossrail_governance_concurrency import REPORT, SPEC, POSITIONS, run


class GovernanceConcurrency(unittest.TestCase):
    def test_two_independent_managed_actors_and_nonmutating_review(self):
        with Workspace(ROOT, ROOT / "build/engine", read_only=True) as root:
            report = run(root, {"schema": SPEC, "rounds": 2})
        self.assertEqual(report["schema"], REPORT)
        self.assertTrue(report["passed"])
        for row in report["rounds"]:
            winner = row["winner"]
            self.assertEqual(row["winning_position"], POSITIONS[winner])
            committed, = [lane for lane in row["lanes"] if lane["outcome"] == "committed"]
            refused, = [lane for lane in row["lanes"] if lane["outcome"] == "refused"]
            self.assertEqual(committed["actor"], winner)
            self.assertNotEqual(refused["actor"], winner)
            self.assertIn(refused["diagnostic"], ("MR_BUSY", "MR_CONFLICT"))
            self.assertEqual(row["stale_retry"], "MR_CONFLICT")
            self.assertNotEqual(row["base_revision"], row["final_revision"])
            self.assertEqual(row["journal"], {"commits": 1, "snapshots_verified": 1,
                                              "pending": False, "tip_matches": True})
            self.assertFalse(row["review"]["wrote"])

    def test_only_fixed_bounded_fixture(self):
        for bad in ({"schema": SPEC, "rounds": True}, {"schema": SPEC, "rounds": 5},
                    {"schema": SPEC, "rounds": 1, "ops": []}):
            with self.assertRaises(Fault):
                run(None, bad)


if __name__ == "__main__":
    unittest.main()
