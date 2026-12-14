"""Check clustered Forward+ assignment, exact CPU/GPU masks and bounded input."""

from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_render3d_forward_plus import build


CAMERA = {"near": 1, "far": 9, "fov_y": 90, "aspect": 1}
GRID = [2, 2, 2]
LIGHTS = [
    {"id": "near-left", "position": [-2, 1, 3], "radius": .1},
    {"id": "far-right", "position": [4, -4, 8], "radius": .1},
    {"id": "outside", "position": [60, 20, 6], "radius": .2},
    {"id": "edge", "position": [0, 0, 5], "radius": .25},
]


class ForwardPlus(unittest.TestCase):
    def test_known_split_tangent_and_compact_lists(self):
        raw = build(CAMERA, GRID, LIGHTS)
        self.assertEqual(raw, build(CAMERA, GRID, list(reversed(LIGHTS))))
        self.assertEqual(raw["stats"], {"clusters": 8, "lights": 4, "tested_pairs": 32,
                                        "assigned_pairs": 10, "culled_pairs": 22})
        for cell in raw["clusters"]:
            i = cell["index"]
            left, right = raw["offsets"][i:i+2]
            decoded = [raw["light_ids"][j] for j in raw["light_indices"][left:right]]
            self.assertEqual(decoded, cell["lights"])
            self.assertIn("edge", decoded)
            self.assertNotIn("outside", decoded)
        self.assertEqual(raw["clusters"][0]["lights"], ["edge", "near-left"])
        self.assertEqual(raw["clusters"][7]["lights"], ["edge", "far-right"])

    def test_mesa_computes_all_four_words_equal_to_cpu(self):
        rand = random.Random(15)
        lights = [{"id": f"p{i:03d}", "position": [rand.randint(-9, 9), rand.randint(-9, 9),
                                                     rand.randint(-2, 12)], "radius": .25+i%5}
                  for i in range(128)]
        # Force a real reference in word 4 regardless of the random draws.
        lights[-1]["position"] = [0, 0, 5]
        cpu = build(CAMERA, [4, 3, 4], lights)
        try:
            gpu = build(CAMERA, [4, 3, 4], lights, gpu=True)
        except Fault as exc:
            if exc.data["code"] in ("MR_SHADER_COMPUTE_BACKEND", "MR_SHADER_COMPUTE_CONTEXT"):
                self.skipTest("Optional local Mesa EGL compute backend unavailable")
            raise
        proof = gpu.pop("compute")
        self.assertTrue(proof["verified"])
        self.assertEqual(proof["dispatch_groups"], 3)
        self.assertEqual(gpu, {k:v for k,v in cpu.items() if k != "compute"})
        self.assertIn(127, gpu["light_indices"])
        self.assertGreater(gpu["stats"]["culled_pairs"], gpu["stats"]["assigned_pairs"])

    def test_empty_lists_and_typed_rejections(self):
        self.assertEqual(build(CAMERA, GRID, [])["offsets"], [0]*9)
        for camera, grid, lights in (
            ({**CAMERA, "far": 1}, GRID, LIGHTS),
            (CAMERA, [True, 1, 1], LIGHTS),
            (CAMERA, [32, 32, 16], LIGHTS),
            (CAMERA, GRID, LIGHTS*2),
            (CAMERA, GRID, [{**LIGHTS[0], "radius": float("nan")}]),
        ):
            with self.assertRaises(Fault):
                build(camera, grid, lights)


if __name__ == "__main__":
    unittest.main()
