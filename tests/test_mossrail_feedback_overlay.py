#!/usr/bin/env python3
"""Measured overlays using actual native telemetry and aligned screenshots."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_feedback_overlay import lighting_overlay, overlays


class FeedbackOverlays(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-overlays-")))

    def capture(self):
        demo = ROOT / "demos/portable/ronda-neon"
        native = self.root / "native"
        subprocess.run([ENGINE,"--project",demo,"--input",demo/"input.json","--frames","31",
                        "--visual-frame","30","--out",native,"--scale","1","--capture","1"],
                       check=True,capture_output=True,timeout=20)
        frame = json.loads((native/"telemetry.json").read_bytes())["frames"][-1]
        probe = json.loads((native/"visual.json").read_bytes())
        return frame, probe, native/"screenshot.png"

    def test_actual_aabb_coverage_camera_and_route_projections_are_separate(self):
        frame, probe, png = self.capture()
        original = png.read_bytes()
        out = self.root / "overlays"
        report = overlays(frame, probe, png, out, route=[[-10000,70],[10000,70]])
        self.assertEqual(png.read_bytes(), original)
        self.assertEqual(report["source_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(report["camera_offset"], [0,30])
        self.assertEqual(report["resolution"], probe["resolution"])
        geometry = report["geometry"]
        measured = next(row for row in frame["entities"] if row["id"] == "player")
        projected = next(row for row in geometry["colliders"] if row["id"] == "player")
        self.assertEqual(projected["world_aabb"], measured["aabb"])
        x,y,w,h = measured["aabb"]
        self.assertEqual(projected["screen_aabb"], [x,y-30,w,h])
        self.assertEqual(geometry["coverage"], probe["entities"])
        self.assertEqual(geometry["navigation"]["screen_points"], [[-10000,40],[10000,40]])
        artifacts = []
        for name in report["files"].values():
            with Image.open(out/name) as annotated:
                self.assertEqual(list(annotated.size), probe["resolution"])
                artifacts.append(annotated.convert("RGBA").tobytes())
        with Image.open(png) as base:
            self.assertTrue(all(row != base.convert("RGBA").tobytes() for row in artifacts))
        self.assertEqual(len(set(artifacts)), 3)

    def test_mismatching_geometry_does_not_write_a_report_and_route_is_never_invented(self):
        frame, probe, png = self.capture()
        for field, value in (("frame", 29), ("camera_offset", [0,0]), ("resolution", [1,1])):
            wrong = deepcopy(probe)
            wrong[field] = value
            with self.assertRaises(Fault) as got:
                overlays(frame, wrong, png, self.root/"wrong")
            self.assertEqual(got.exception.data["code"], "MR_FEEDBACK_SCHEMA")
            self.assertFalse((self.root/"wrong").exists())
        report = overlays(frame, probe, png, self.root/"no-route")
        self.assertIsNone(report["geometry"]["navigation"])
        self.assertNotIn("navigation", report["files"])

    def test_aligned_pair_diff_witness_exact_rgba_and_rejects_resize(self):
        a, b, diff = self.root/"a.png", self.root/"b.png", self.root/"delta"
        image = Image.new("RGBA", (2,1), (0,0,0,255))
        image.save(a)
        image.putpixel((1,0),(123,1,2,255))
        image.save(b)
        report = lighting_overlay(a,b,diff)
        self.assertEqual((report["changed_pixels"], report["max_abs_delta"], report["bounds"]),
                         (1,123,[1,0,2,1]))
        with Image.open(diff/report["file"]) as annotated:
            self.assertEqual(annotated.getpixel((0,0)), (0,0,0,255))
            self.assertEqual(annotated.getpixel((1,0)), (255,132,0,255))
        Image.new("RGBA", (1,1)).save(b)
        with self.assertRaises(Fault):
            lighting_overlay(a,b,self.root/"mismatch")
        self.assertFalse((self.root/"mismatch").exists())


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
