"""Analytic physical intervals and an independent known camera/depth oracle."""
from pathlib import Path
from math import exp
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_render3d_volume import compose

ID = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
PERSPECTIVE = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1.2, -1, 0, 0, -2.2, 0)
INFINITE = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, -1, 0, 0, -2, 0)


def vol(name, lo, hi, density, tint):
    return {"id": name, "min": lo, "max": hi, "extinction": density, "scatter": tint}


def pixel(rgba=(2, 4, 8, 1), depth=1):
    return {"size": [1, 1], "rows": "bottom-up", "rgba16f_le": struct.pack("<4e", *rgba), "depth": [depth]}


class Volume(unittest.TestCase):
    def colors(self, frame, rgba):
        actual = struct.unpack("<4e", frame["rgba16f_le"])
        quantized = struct.unpack("<4e", struct.pack("<4e", *rgba))
        self.assertEqual(actual, quantized)

    def test_beer_lambert_HDR_and_opacity(self):
        frame = pixel((2, 4, 8, 0.25))
        v = vol("fog", (-1, -1, -0.5), (1, 1, 0.5), 2, (16, 0, 2))
        composed, report = compose(frame, ID, [v])
        t = exp(-2)
        self.colors(composed, (2*t+16*(1-t), 4*t, 8*t+2*(1-t), 1-.75*t))
        self.assertEqual(report["affected_pixels"], 1)
        self.assertAlmostEqual(report["mean_affected_transmission"], t)
        self.colors(frame, (2, 4, 8, 0.25))

    def test_piecewise_overlap_and_input_order_invariance(self):
        frame = pixel((0, 0, 0, 1))
        a = vol("a", (-1,-1,-0.75), (1,1,0.25), 1, (1,0,0))
        b = vol("b", (-1,-1,-0.25), (1,1,0.75), 3, (0,0,2))
        output, report = compose(frame, ID, [a, b])
        ta, tab, tb = exp(-0.5), exp(-2), exp(-1.5)
        self.colors(output, (1-ta + ta*(1-tab)/4, 0,
                             ta*(1-tab)*1.5 + ta*tab*(1-tb)*2, 1))
        self.assertEqual((output, report), compose(frame, ID, [b, a]))
        self.assertAlmostEqual(report["mean_affected_transmission"], exp(-4))

    def test_perspective_depth_and_infinite_far_camera(self):
        v = vol("fog", (-1,-1,-5), (1,1,-3), 1, (0,0,0))
        # For near 1 and far 11, world z=-4 projects to ndc=0.65 and depth=0.825.
        out, report = compose(pixel(depth=0.825), PERSPECTIVE, [v])
        self.colors(out, (2*exp(-1), 4*exp(-1), 8*exp(-1), 1))
        self.assertEqual(report["depth_limited_pixels"], 1)
        # Opaque surface at z=-2: no visible fog.
        front = pixel(depth=0.55)
        out, report = compose(front, PERSPECTIVE, [v])
        self.assertEqual(out, front)
        self.assertEqual(report["affected_pixels"], 0)
        self.assertEqual(report["depth_limited_pixels"], 1)
        out, report = compose(pixel(), INFINITE, [v])
        self.colors(out, (2*exp(-2), 4*exp(-2), 8*exp(-2), 1))

    def test_world_placement_and_bottom_up_packed_depth(self):
        v = vol("fog", (-1.1,-0.8,-0.5), (-0.9,-0.2,0.5), 1, (0,0,0))
        img = {"size": [1,2], "rows":"bottom-up", "rgba16f_le": struct.pack("<8e", *([2,4,8,1]*2)),
               "depth": struct.pack("<2f", 1, 1)}
        # Clip x = world x + 1: center sample looks through world x=-1.
        eye = (*ID[:-4], 1, 0, 0, 1)
        out, report = compose(img, eye, [v])
        self.assertEqual(report["affected_pixels"], 1)
        self.assertEqual(out["rgba16f_le"], struct.pack("<8e", 2*exp(-1),4*exp(-1),8*exp(-1),1,2,4,8,1))
        self.assertEqual(compose(img, ID, [v])[0], img)

    def test_reject_bad_inputs_without_touching_original(self):
        frame = pixel()
        v = vol("v", (-1,-1,-1), (1,1,1), 1, (1,1,1))
        for bad_frame, camera, volumes in (({**frame,"depth":[float("nan")]}, ID, [v]),
                                          ({**frame,"rows":"top-down"}, ID, [v]),
                                          (frame, (0,)*16, [v]),
                                          (frame, ID, [v,v]),
                                          (frame, ID, [{**v,"extinction": -1}])):
            with self.assertRaises(Fault) as err:
                compose(bad_frame, camera, volumes)
            self.assertEqual(err.exception.data["code"], "MR_RENDER3D_VOLUME")
        self.assertEqual(compose(frame, ID, [{**v, "extinction":0}])[0], frame)


if __name__ == "__main__":
    unittest.main()
