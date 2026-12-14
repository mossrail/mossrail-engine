"""Analytical direct lighting and real hard/fractional box shadow checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_light_direct import direct

SAMPLE = {"id": "shade", "pos": [0, 0, 0], "normal": [0, 1, 0], "albedo": [.5, .75, 1.],
          "roughness": .4, "emissive": [0, 0, 0]}


def light(kind="point", **extra):
    return {"id": "test", "kind": kind, "pos": [0, 4, 0], "dir": [0, -1, 0], "power": 4.,
            "color": [1., .5, .25], "range": 8., "inner": .9, "outer": .7, "size": 0.,
            "velocity": [0, 0, 0], **extra}


def box(lo, hi, name="block"):
    return {"id": name, "lo": lo, "hi": hi, "albedo": [1, 1, 1], "emissive": [0, 0, 0]}


class Direct(unittest.TestCase):
    def test_analytic_distance_albedo_and_motion(self):
        observed = direct(SAMPLE, [light()], [], 0)
        self.assertEqual(observed["rgb"], [.5, .375, .25])
        self.assertEqual(observed["shadow_rays"], 1)
        moving = direct(SAMPLE, [light(velocity=[0, 2, 0])], [], 1)
        self.assertEqual(moving["rgb"], [.125, .09375, .0625])
        self.assertEqual(direct(SAMPLE, [light(velocity=[0, 4, 0])], [], 1)["shadow_rays"], 0)

    def test_hard_shadow_spot_and_directional_range(self):
        wall = box([-1, 1.9, -1], [1, 2.1, 1])
        hard = direct(SAMPLE, [light("spot")], [wall], 0)
        self.assertEqual(hard["rgb"], [0., 0., 0.])
        self.assertEqual(hard["lights"]["test"]["unshadowed"], [.5, .375, .25])
        self.assertEqual(hard["lights"]["test"]["visibility"], 0.)
        self.assertEqual(hard["lights"]["test"]["blocked_rays"], 1)
        outside = direct(SAMPLE, [light("spot", dir=[1, 0, 0])], [], 0)
        self.assertEqual(outside["shadow_rays"], 0)
        # A directional ray stops at its explicit range.
        far_wall = box([-1, 9, -1], [1, 10, 1])
        directional = direct(SAMPLE, [light("directional", pos=[500, 500, 500])], [far_wall], 0)
        self.assertEqual(directional["rgb"], [2., 1.5, 1.])
        self.assertEqual(directional["lights"]["test"]["visibility"], 1.)

    def test_steady_area_partial_visibility(self):
        post = box([.4, 1.9, -2], [1.4, 2.1, 2])
        cfg = light("area", size=6.)
        report = direct(SAMPLE, [cfg], [post], 0)
        row = report["lights"]["test"]
        self.assertEqual(report["shadow_rays"], 9)
        self.assertEqual(row["blocked_rays"], 3)
        self.assertAlmostEqual(row["visibility"], 2/3)
        self.assertTrue(all(0 < value < full for value, full in zip(row["rgb"], row["unshadowed"])))
        self.assertEqual(direct(SAMPLE, [cfg], [post], 0), report)


if __name__ == "__main__":
    unittest.main()
