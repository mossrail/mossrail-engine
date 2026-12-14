#!/usr/bin/env python3
"""Exercise the pixel-diff gate with real Mossrail native renders."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "docs/evidence/scene-visual-clareira.png"
SCENE = ROOT / "demos/scene-visual/clareira.json"
ENGINE = ROOT / "build/engine"
CLI = ROOT / "tools/mossrail_visual_diff.py"


class VisualDiff(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def cli(self, candidate, code, *args):
        p = subprocess.run([sys.executable, str(CLI), "--root", str(self.work),
                            "--reference", "base.png", "--candidate", candidate, *args],
                           capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        self.assertFalse(p.stderr, p.stderr)
        return json.loads(p.stdout)

    def render(self, scene, name, ms=600):
        p = subprocess.run([str(ENGINE), "scene-visual", "render", str(scene),
                            "--out", str(self.work / name), "--time-ms", str(ms)],
                           capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(p.stdout)["time_ms"], ms)
        return f"{name}/frame.png"

    def image(self, name, size, pixels):
        with Image.new("RGBA", size) as im:
            im.putdata(pixels)
            im.save(self.work / name)

    def test_real_golden_and_timestamp_regression(self):
        shutil.copyfile(GOLDEN, self.work / "base.png")
        original = hashlib.sha256(GOLDEN.read_bytes()).hexdigest()
        exact = self.render(SCENE, "exact")
        pass_report = self.cli(exact, 0, "--expected-size", "480", "270")
        self.assertEqual(pass_report["metrics"]["over_tolerance_pixels"], 0)
        self.assertIsNone(pass_report["metrics"]["over_tolerance_bounds"])
        self.assertEqual(pass_report["reference"]["sha256"], original)
        start = self.render(SCENE, "start", ms=0)
        report = self.cli(start, 1)
        m = report["metrics"]
        self.assertEqual(m["over_tolerance_bounds"], [105, 110, 376, 181])
        self.assertEqual(m["over_tolerance_pixels"], 4808)
        self.assertEqual(m["over_tolerance_ppm_ceiling"], 37099)
        self.assertEqual(m["max_abs_delta"]["a"], 0)
        self.assertEqual(m["first_over_tolerance_pixel"]["x"], 350)
        self.assertEqual(m["first_over_tolerance_pixel"]["y"], 110)
        self.assertEqual({e["code"] for e in report["diagnostics"]},
                         {"MR_DIFF_PIXEL_BUDGET", "MR_DIFF_RATIO_BUDGET"})
        self.cli(start, 1, "--max-pixels", "4808", "--max-ppm", "37098")
        self.cli(start, 0, "--max-pixels", "4808", "--max-ppm", "37099")
        self.assertEqual(hashlib.sha256(GOLDEN.read_bytes()).hexdigest(), original)

    def test_real_camera_resolution_change_has_no_resampled_metrics(self):
        shutil.copyfile(GOLDEN, self.work / "base.png")
        doc = json.loads(SCENE.read_text())
        doc["visual"]["camera"]["width"] = 478
        scene = self.work / "camera.json"
        scene.write_text(json.dumps(doc))
        r = self.cli(self.render(scene, "cropped"), 1, "--expected-size", "480", "270")
        self.assertIsNone(r["metrics"])
        self.assertEqual(r["candidate"]["size"], [478, 270])
        self.assertEqual([e["code"] for e in r["diagnostics"]],
                         ["MR_DIFF_RESOLUTION", "MR_DIFF_DIMENSIONS"])

    def test_rgba_thresholds_and_hidden_color_policy(self):
        self.image("base.png", (3, 1), [(1, 2, 3, 0), (10, 20, 30, 100), (20, 20, 30, 200)])
        self.image("other.png", (3, 1), [(4, 5, 6, 0), (11, 21, 31, 104), (20, 23, 30, 200)])
        args = ["--rgba-tolerance", "1", "3", "3", "4"]
        r = self.cli("other.png", 1, *args)
        self.assertEqual(r["metrics"]["over_tolerance_bounds"], [0, 0, 1, 1])
        visible = self.cli("other.png", 0, *args, "--alpha-mode", "visible")["metrics"]
        self.assertEqual(visible["over_tolerance_pixels"], 0)
        self.assertEqual(visible["different_pixels"], 2)
        r = self.cli("other.png", 1, "--rgba-tolerance", "3", "3", "3", "3")
        self.assertEqual(r["metrics"]["over_tolerance_by_channel"], {"r": 0, "g": 0, "b": 0, "a": 1})
        self.assertEqual(r["metrics"]["over_tolerance_bounds"], [1, 0, 2, 1])

    def test_rejects_bad_png_paths_and_policy(self):
        shutil.copyfile(GOLDEN, self.work / "base.png")
        (self.work / "fake.png").write_bytes(b"not PNG")
        (self.work / "link.png").symlink_to(GOLDEN)
        for name, code in (("fake.png", "MR_DIFF_FORMAT"), ("link.png", "MR_ASSET_NOT_PLAIN_FILE"),
                           ("../escape.png", "MR_ASSET_PATH")):
            self.assertEqual(self.cli(name, 2)["diagnostics"][0]["code"], code)
        self.assertEqual(self.cli("base.png", 2, "--rgba-tolerance", "0", "0", "0", "256")
                         ["diagnostics"][0]["code"], "MR_DIFF_POLICY")


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
