"""Prove the bridge consumes real native pose matrices and skinned vertices."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_anim3d_native import sample, skin
from mossrail_document import Fault


class AnimNative(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.clip = json.loads((ROOT / "demos/pose3d/arm.json").read_bytes())

    def test_native_arm_pose_and_negative_wrapping(self):
        data = sample(ENGINE, self.clip, [0, .5, 1, 2, -.5], self.root)
        self.assertEqual(data["matrix"], "column-major")
        self.assertEqual([r["time"] for r in data["samples"]], [0, .5, 1, 0, 1.5])
        self.assertEqual(data["samples"][0]["world"][0][12:15], [2, 1, 0])
        for actual, expected in zip(data["samples"][2]["world"][0][12:15], [4, 3, 0]):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_native_skin_deforms_and_keeps_topology(self):
        positions = [[2, 1, 0], [2, 1, 1], [2, 2, 0]]
        mesh = {"version": 1, "clip": self.clip,
                "vertices": [{"position": p, "weights": [["hand", 1]]} for p in positions],
                "triangles": [[0, 1, 2]]}
        data = skin(ENGINE, mesh, [0, .5], self.root)
        self.assertEqual(data["method"], "linear-blend-cpu")
        self.assertEqual(data["triangles"], [[0, 1, 2]])
        for v, intended in zip(data["samples"][0]["vertices"], positions):
            for actual, expected in zip(v, intended):
                self.assertAlmostEqual(actual, expected)
        self.assertNotEqual(data["samples"][0]["vertices"], data["samples"][1]["vertices"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_time_and_native_error_are_typed(self):
        for times in ([], [float("nan")], [10.01], [0] * 121):
            with self.assertRaises(Fault) as error:
                sample(ENGINE, self.clip, times, self.root)
            self.assertEqual(error.exception.data["code"], "MR_ANIM3D_NATIVE_TIMES")
        with self.assertRaises(Fault) as error:
            sample(ENGINE, {"version": 999}, [0], self.root)
        self.assertEqual(error.exception.data["code"], "MR_ANIM3D_NATIVE_RESULT")
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
