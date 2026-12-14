"""Conservative HZB against an independent CPU triangle raster, no GUI."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_render3d_occlusion import select

ID = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
PERSPECTIVE = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1.2, -1, 0, 0, -2.2, 0)
W, H = 47, 33


def raster(width, height, panels):
    # Orthographic clip-space triangles; sample pixel centers and depth-test.
    depth = [1.0] * (width * height)
    for x0, y0, x1, y1, z in panels:
        a, b, c, d = (x0, y0), (x1, y0), (x1, y1), (x0, y1)
        for tri in ((a, b, c), (a, c, d)):
            def inside(point):
                return all((v[0] - u[0]) * (point[1] - u[1]) -
                           (v[1] - u[1]) * (point[0] - u[0]) >= 0
                           for u, v in zip(tri, (*tri[1:], tri[0])))
            for y in range(height):
                for x in range(width):
                    pt = ((2 * x + 1) / width - 1, (2 * y + 1) / height - 1)
                    if inside(pt):
                        index = y * width + x
                        depth[index] = min(depth[index], (z + 1) / 2)
    return depth


def box(name, low, high):
    return {"id": name, "min": low, "max": high}


def test_run(depth, boxes, *, camera=ID, depth_camera=None, depth_frame=3, frame=3):
    return select(depth, W, H, camera, boxes, depth_camera=camera if depth_camera is None else depth_camera,
                  depth_frame=depth_frame, frame=frame)


class Occlusion(unittest.TestCase):
    def test_triangle_raster_wall_and_depth_threshold(self):
        depth = raster(W, H, [(-1, -1, 1, 1, -0.3)])
        self.assertEqual(set(depth), {0.35})
        rows = [box("behind", (-0.25, -0.25, 0.2), (0.25, 0.25, 0.4)),
                box("front", (-0.25, -0.25, -0.8), (0.25, 0.25, -0.7)),
                box("coplanar", (-0.25, -0.25, -0.3), (0.25, 0.25, -0.2))]
        r = test_run(depth, rows)
        self.assertEqual(r["occluded"], ["behind"])
        self.assertEqual(r["visible"], ["front", "coplanar"])
        self.assertEqual(r["levels"], [[47,33],[24,17],[12,9],[6,5],[3,3],[2,2],[1,1]])
        self.assertEqual(r["passes"], ["hzb_max_reduce", "conservative_select"])
        self.assertLess(r["decisions"][0]["farthest"], r["decisions"][0]["nearest"])

    def test_current_aperture_disoccludes_stale_camera_keeps(self):
        wall = raster(W, H, [(-1, -1, 1, 1, -0.3)])
        slit = raster(W, H, [(-1,-1,-0.04,1,-0.3), (0.04,-1,1,1,-0.3)])
        rows = [box("behind", (-0.10, -0.10, 0.30), (0.10, 0.10, 0.50))]
        self.assertIn(1.0, slit)
        self.assertEqual(test_run(wall, rows)["occluded"], ["behind"])
        self.assertEqual(test_run(slit, rows, frame=4, depth_frame=4)["visible"], ["behind"])
        for info in ({"frame": 4}, {"depth_camera": (*ID[:-4], 0.1, 0, 0, 1)}):
            old = test_run(wall, rows, **info)
            self.assertEqual(old["visible"], ["behind"])
            self.assertEqual(old["levels"], [])
            self.assertEqual(old["decisions"][0]["reason"], "stale-depth-or-camera")

    def test_perspective_near_eye_and_partial_viewport(self):
        depth = raster(W, H, [(-1, -1, 1, 1, -0.3)])
        rows = [box("near",(-.1,-.1,-1.5),(.1,.1,-.8)),
                box("cross-eye",(-.1,-.1,-.3),(.1,.1,.3)),
                box("behind",(-.3,-.3,-4),(.3,.3,-3)),
                box("edge",(2.8,-.1,-3.5),(4,.1,-3))]
        r = test_run(depth, rows, camera=PERSPECTIVE)
        self.assertEqual(r["occluded"], ["behind", "edge"])
        self.assertEqual(r["visible"], ["near", "cross-eye"])
        self.assertEqual(r["decisions"][0]["reason"], "near-or-eye")
        self.assertEqual(r["decisions"][3]["rect"][2], W)

    def test_exhaustive_full_resolution_oracle_for_every_culled_candidate(self):
        depth = raster(W, H, [(-1, -1, -0.12, 1, -0.7),
                              (-0.20,-1, 1, -0.1, -0.5),
                              (0.13, 0.08, 1, 1, -0.2)])
        rng = random.Random(35)
        rows = []
        for i in range(250):
            x, y, z = (rng.uniform(-0.9, 0.9) for _ in range(3))
            rows.append(box(str(i), (x, y, z), (x + 0.1, y + 0.1, z + 0.04)))
        r = test_run(depth, rows)
        self.assertTrue(r["occluded"])
        self.assertTrue(r["visible"])
        self.assertEqual(r, test_run(depth, rows))
        for result in r["decisions"]:
            if result["id"] not in r["occluded"]:
                continue
            x0, y0, x1, y1 = result["rect"]
            self.assertTrue(all(depth[y * W + x] + 1e-5 < result["nearest"]
                                for y in range(y0, y1) for x in range(x0, x1)), result)

    def test_bad_depth_is_rejected_not_interpreted_as_opaque(self):
        ras = [0.25] * (W * H)
        for value in (-0.1, 1.01, float("nan"), True):
            with self.assertRaises(Fault):
                test_run([value, *ras[1:]], [])


if __name__ == "__main__":
    unittest.main()
