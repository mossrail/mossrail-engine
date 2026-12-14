"""Pixel projection and alpha-exact offline color/nearest operations."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_render2d_camera import postprocess, project


class Camera(unittest.TestCase):
    def test_lazy_defaults_fractional_parallax_and_snap(self):
        self.assertEqual(project(4, 8, {}), (4, 8))
        self.assertEqual(project(-.5, .5, None), (0, 1))
        self.assertEqual(project(12.25, -1.25, {"x": 3.5, "y": 3.5, "zoom": 2}, .5, False),
                         (21., -6.))
        self.assertEqual(project(12.25, -1.25, {"x": 4.25, "y": 3., "zoom": 3}, 0, True), (37, -4))

    def test_palette_grade_alpha_and_nearest_exact_pixels(self):
        im = Image.new("RGBA", (3, 1))
        original = [(200, 101, 50, 255), (8, 9, 10, 0), (140, 140, 140, 80)]
        im.putdata(original)
        result = postprocess(im, [
            {"kind": "grade", "light_rgb": [0, 255, 255], "light_strength_ppm": 500_000,
             "saturation_pct": 100, "contrast_pct": 100},
            {"kind": "palette", "colors": [[94, 90, 40], [90, 150, 130]]},
            {"kind": "scale", "factor": 2}])
        self.assertEqual(result.size, (6, 2))
        expected = [(94, 90, 40, 255)]*2 + [(8, 9, 10, 0)]*2 + [(90, 150, 130, 80)]*2
        self.assertEqual([result.getpixel((i, y)) for y in range(2) for i in range(6)], expected*2)
        self.assertEqual([im.getpixel((i, 0)) for i in range(3)], original)

    def test_typed_and_size_bounds(self):
        for camera, parallax, snap in (({"zoom": True}, 1, True), ({"x": float("nan")}, 1, True),
                                       ({"zoom": 1.5}, 1, True), ({}, float("inf"), True), ({}, 1, 1)):
            with self.assertRaises(Fault):
                project(0, 0, camera, parallax, snap)
        with self.assertRaises(Fault):
            postprocess(Image.new("RGBA", (1024, 1)), [{"kind": "scale", "factor": 8}])
        with self.assertRaises(Fault):
            postprocess(Image.new("RGBA", (1, 1)), [{"kind": "palette", "colors": [[False, 0, 0]]}])


if __name__ == "__main__":
    unittest.main()
