"""Exercise exact typed geometry and animation stream restoration."""

from copy import deepcopy
from math import copysign
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault, Workspace
from mossrail_optimize_geometry import canon, pack, run, unpack


class GeometryOptimization(unittest.TestCase):
    def test_exact_decimal_and_ieee_types(self):
        data = {"clips": [[0, -0.0, 0.0, .1], [1, 1.0, 1e-300, .2],
                          [2, 2.0, -1e-300, 3.141592653589793]], "author": "Ateliê"}
        stream = pack(data, 6)
        self.assertEqual(stream, pack(deepcopy(data), 6))
        self.assertGreater(stream["grid_values"], 0)
        self.assertGreater(stream["ieee_values"], 0)
        recovered = unpack(stream)
        self.assertEqual(canon(data), canon(recovered))
        self.assertEqual(copysign(1, recovered["clips"][0][1]), -1)
        self.assertIs(type(recovered["clips"][1][0]), int)
        self.assertIs(type(recovered["clips"][1][1]), float)

    def test_stream_rejects_tampering_and_bounds(self):
        stream = pack([[1, 2, 3], [2, 3, 4]])
        for bad in (
            {**stream, "canonical_sha256": "0" * 64},
            {**stream, "wire_bytes": stream["wire_bytes"] + 1},
            {**stream, "grid_values": stream["grid_values"] + 1},
            {**stream, "data_b64": "?!" + stream["data_b64"][2:]},
        ):
            with self.assertRaises(Fault):
                unpack(bad)
        for bad in (float("inf"), float("nan"), 2**64):
            with self.assertRaises(Fault):
                pack([bad])

    def test_real_mesh_and_animation_receipts(self):
        spec = {"schema": "mossrail.optimize-geometry/v1", "precision": 6,
                "mesh": "fixtures/anim3d-flow/workshop.json",
                "animation": "demos/pose3d/arm.json"}
        with Workspace(ROOT, ROOT / "build/engine", read_only=True) as workspace:
            report = run(workspace, spec)
        self.assertEqual(report["schema"], "mossrail.optimize-geometry-report/v1")
        self.assertGreater(report["mesh"]["triangles"], 0)
        self.assertEqual(report["animation"]["tracks"], 3)
        for key in ("mesh", "animation"):
            row = report[key]
            self.assertTrue(row["exact_roundtrip"])
            self.assertGreater(row["binary_savings_bytes"], 0)
            self.assertGreater(row["envelope_bytes"], row["stream"]["packed_bytes"])


if __name__ == "__main__":
    unittest.main()
