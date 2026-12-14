"""Swept camera obstruction with finite geometry and deterministic ties."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_camera_geometry import clip_camera
from mossrail_document import Fault


def box(name, low, high, **attrs):
    return {"id": name, "min": low, "max": high, **attrs}


class Camera(unittest.TestCase):
    def test_first_hit_with_radius_expansion(self):
        target, wanted = [0, 0, 0], [0, 0, 20]
        edge = box("near", [0.3, -1, 6], [1, 1, 7])
        farther = box("far", [-1, -1, 10], [1, 1, 11])
        corrected, hit = clip_camera(target, wanted, [farther, edge], .4)
        self.assertEqual(hit, "near")
        self.assertAlmostEqual(corrected[2], 5.5999)
        self.assertEqual(clip_camera(target, wanted, [edge], .2), (wanted, None))
        self.assertEqual(clip_camera(target, wanted, [{**edge, "solid": False}], .4), (wanted, None))

    def test_tie_inside_and_negative_direction(self):
        near = box("z", [-1, -1, -5], [1, 1, -3])
        same = {**near, "id": "a"}
        p, key = clip_camera([0, 0, 0], [0, 0, -10], [near, same], .5)
        self.assertEqual(key, "a")
        self.assertAlmostEqual(p[2], -2.4999)
        self.assertEqual(clip_camera([0, 0, -2.6], [0, 0, 0], [near], .5), ([0, 0, -2.6], "z"))
        self.assertEqual(clip_camera([0, 0, 0], [0, 0, 0], [near], .5), ([0, 0, 0], None))

    def test_invalid_nonfinite_and_obstacle_budget(self):
        for arguments in (([float("nan"), 0, 0], [0, 0, 1], [], 0),
                          ([0, 0, 0], [0, 0, 1], [], float("inf")),
                          ([0, 0, 0], [0, 0, 1], [{}] * 257, 0),
                          ([0, 0, 0], [0, 0, 1], [box("z", [2, 0, 0], [1, 1, 1])], 0)):
            with self.assertRaises(Fault) as err:
                clip_camera(*arguments)
            self.assertEqual(err.exception.data["code"], "MR_CAMERA_GEOMETRY")


if __name__ == "__main__":
    unittest.main()
