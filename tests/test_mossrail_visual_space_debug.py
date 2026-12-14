"""Exercise actual native 3D color, z, surface normal, and overdraw buffers."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
COUNT = 320 * 180
FIXTURE = {
    "version": 1, "ticks": 160, "sky": 0,
    "palette": ["#8cb4b2", "#85635e", "#aa8666", "#d9ba89", "#517b74", "#6c9c78",
                "#9eac80", "#b26663", "#d88c72", "#f0aa87"],
    "materials": {"wood": [1, 2, 3], "floor": [4, 5, 6], "player": [7, 8, 9]},
    "camera": {"projection": "perspective", "distance": 6},
    "player": {"at": [0, 0, 0], "material": "player"},
    "boxes": [{"id": "floor", "min": [-8, -.5, -8], "max": [8, 0, 8], "material": "floor"},
              {"id": "ledge", "min": [-4, 0, 2], "max": [4, .55, 2.65], "material": "wood"},
              {"id": "column", "min": [2, 0, 4], "max": [3, 2, 5], "material": "wood"}],
}


class SpaceDebug(unittest.TestCase):
    def render(self, world, **extra):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "world.json"
            path.write_text(json.dumps(world))
            result = subprocess.run([str(ENGINE), "workshop", "session3d", "--in", str(path)],
                                    input=json.dumps({"action": "idle", **extra}) + "\n",
                                    text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        handshake, row = map(json.loads, result.stdout.splitlines())
        self.assertEqual(handshake["size"], [320, 180])
        return row

    def test_buffers_match_actual_color_coverage_and_legacy_frame(self):
        for projection in ("orthographic", "perspective"):
            with self.subTest(projection=projection):
                world = {**FIXTURE, "camera": {**FIXTURE["camera"], "projection": projection, "yaw": 24}}
                plain = self.render(world)
                extended = self.render(world, debug=True)
                debug = extended.pop("debug_buffers")
                self.assertEqual(plain, extended)
                self.assertEqual(debug["size"], [320, 180])
                self.assertGreater(debug["depth_min"], 0)
                self.assertGreater(debug["depth_max"], debug["depth_min"])
                colors = base64.b64decode(extended["indexed_frame"], validate=True)
                depth, normal, overdraw = [base64.b64decode(debug[key], validate=True) for key in
                                           ("depth_u8", "normal_rgb8", "overdraw_u8")]
                self.assertEqual((len(depth), len(normal), len(overdraw)), (COUNT, COUNT * 3, COUNT))
                if projection == "perspective":
                    self.assertGreater(depth.count(0), 0)
                self.assertGreater(depth.count(1), 0)
                self.assertGreater(depth.count(255), 0)
                self.assertGreater(len(set(depth)), 30)
                self.assertGreater(max(overdraw), 1)
                normals = set()
                for i, color in enumerate(colors):
                    n = tuple(normal[i * 3:i * 3 + 3])
                    if color == 0:
                        self.assertEqual((depth[i], overdraw[i], n), (0, 0, (0, 0, 0)))
                    else:
                        self.assertGreater(depth[i], 0)
                        self.assertGreater(overdraw[i], 0)
                        normals.add(n)
                self.assertIn((128, 255, 128), normals)  # floor upward world normal
                self.assertGreaterEqual(len(normals), 3)
                self.assertTrue(all(sum(c in (0, 255) for c in n) == 1 for n in normals))

    def test_optional_debug_only_and_type_rejection(self):
        plain = self.render(FIXTURE, frame=False, debug=False)
        self.assertNotIn("debug_buffers", plain)
        self.assertNotIn("indexed_frame", plain)
        just_buffers = self.render(FIXTURE, frame=False, debug=True)
        self.assertEqual(just_buffers.pop("debug_buffers"), self.render(FIXTURE, debug=True)["debug_buffers"])
        self.assertEqual(just_buffers, plain)
        invalid = self.render(FIXTURE, debug="true")
        self.assertFalse(invalid["ok"])
        self.assertEqual(invalid["next_tick"], 0)


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop()).resolve()
    unittest.main()
