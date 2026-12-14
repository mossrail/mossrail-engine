"""Verify one deliberate protected authoring sequence on a disposable scene."""

import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_architecture_transactions import REPORT, SPEC, run
from mossrail_document import Fault, Workspace


class ArchitectureTransactions(unittest.TestCase):
    def test_pinned_review_edit_graph_validation_and_rollback(self):
        engine = Path(os.environ.get("MOSSRAIL_TEST_ENGINE", ROOT / "build/engine"))
        with Workspace(ROOT, engine, read_only=True) as workspace:
            report = run(workspace, {"schema": SPEC})
        self.assertEqual(report["schema"], REPORT)
        self.assertTrue(report["passed"])
        self.assertFalse(report["review"]["wrote"])
        self.assertEqual(report["review"]["candidate"], report["edit"]["after"])
        self.assertEqual(report["invalid"]["diagnostic"], "MR_BOUND_ENGINE")
        self.assertTrue(report["invalid"]["scene_and_journal_unchanged"])
        self.assertEqual(report["diff"]["counts"], {"added": 0, "removed": 0, "changed": 1})
        self.assertEqual(report["destructive_denied"]["remove"], "MR_POLICY_APPROVAL")
        self.assertEqual(report["destructive_denied"]["revert"], "MR_POLICY_APPROVAL")
        self.assertTrue(report["rollback"]["restored_exact_bytes"])
        self.assertEqual(report["rollback"]["after"], report["base_revision"])
        self.assertEqual(report["journal"]["snapshots_verified"], 2)
        self.assertEqual(report["journal"]["actors"], ["scene-author", "local-owner"])
        raw = json.dumps(report)
        self.assertNotIn("rooms/", raw)
        self.assertNotIn('"transaction":', raw)

    def test_cannot_supply_custom_commands(self):
        with self.assertRaises(Fault):
            run(None, {"schema": SPEC, "operations": []})


if __name__ == "__main__":
    unittest.main()
