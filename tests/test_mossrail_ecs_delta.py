"""Native ECS roundtrip and generation-aware optimistic delta validation."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_ecs_delta import apply, delta, select


def fixture():
    base = {"version": 1, "slots": [[1, True], [1, True]],
            "types": {"Body": {"fields": {"x": "number"}, "rows": [[0, {"x": 3}], [1, {"x": 5}]]},
                      "Flag": {"fields": {}, "rows": [[1, {}]]}}}
    current = {"version": 1, "slots": [[2, True], [2, False], [1, True]],
               "types": {"Body": {"fields": {"x": "number"}, "rows": [[0, {"x": 3}]]},
                         "Flag": {"fields": {}, "rows": []},
                         "Name": {"fields": {"title": "string"}, "rows": [[2, {"title": "Onça"}]]}}}
    return base, current


class Delta(unittest.TestCase):
    def test_minimal_typed_patch_with_reused_identity(self):
        base, current = fixture()
        before = deepcopy(base)
        change = delta(base, current)
        self.assertNotIn("world", change)
        self.assertEqual(change["slots"], [[0, 2, True], [1, 2, False], [2, 1, True]])
        self.assertEqual(change["types"]["Body"]["upserts"], [[0, 2, {"x": 3}]])
        self.assertEqual(change["types"]["Body"]["deletes"], [[1, 1]])
        self.assertEqual(change["types"]["Name"]["fields"], {"title": "string"})
        cloned = apply(base, change)
        self.assertEqual(cloned, current)
        self.assertEqual(base, before)
        self.assertEqual(select(cloned, ["Name"])["slots"], current["slots"])
        self.assertEqual(set(select(cloned, ["Name"])["types"]), {"Name"})
        self.assertEqual(delta(cloned, current)["types"], {})

    def test_stale_results_tampering_and_nonfinite_are_rejected(self):
        base, current = fixture()
        patch = delta(base, current)
        operations = [
            (current, patch, "BASE"),
            (base, {**patch, "result_sha256": "9" * 64}, "CHECKSUM"),
        ]
        bad_generation = deepcopy(patch)
        bad_generation["types"]["Body"]["upserts"][0][1] = 1
        operations.append((base, bad_generation, "TRANSITION"))
        missing_reused_row = deepcopy(patch)
        missing_reused_row["types"]["Body"]["upserts"].clear()
        operations.append((base, missing_reused_row, "TRANSITION"))
        for snapshot, receipt, error in operations:
            with self.subTest(error=error), self.assertRaises(Fault) as caught:
                apply(snapshot, receipt)
            self.assertEqual(caught.exception.data["code"], "MR_ECS_DELTA_" + error)
        for bad in (float("nan"), float("inf"), True):
            copy = deepcopy(current)
            copy["types"]["Body"]["rows"][0][1]["x"] = bad
            with self.assertRaises(Fault):
                delta(base, copy)
        # Numerically equal but differently typed number bytes remain distinct.
        differently_typed = deepcopy(base)
        differently_typed["types"]["Body"]["rows"][0][1]["x"] = 3.0
        self.assertEqual(delta(base, differently_typed)["types"]["Body"]["upserts"], [[0, 1, {"x": 3.0}]])

    @unittest.skipUnless(ENGINE.exists(), "requires prebuilt native Mossrail engine")
    def test_replicated_world_consumed_by_native_engine(self):
        base, current = fixture()
        replica = apply(base, delta(base, current))
        with tempfile.TemporaryDirectory() as d:
            batch = Path(d) / "batch.json"
            batch.write_text(json.dumps({"version": 1, "world": replica, "ops": [
                {"op": "alive", "entity": {"slot": 0, "generation": 1}},
                {"op": "alive", "entity": {"slot": 0, "generation": 2}},
            ]}))
            proc = subprocess.run([str(ENGINE), "ecs", "apply", str(batch)], capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        native = json.loads(proc.stdout)
        self.assertEqual(native["world"], current)
        self.assertEqual([row["alive"] for row in native["results"]], [False, True])


if __name__ == "__main__":
    unittest.main()
