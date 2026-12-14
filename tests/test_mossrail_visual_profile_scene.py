#!/usr/bin/env python3
"""Render staged numeric animation and grade outputs with the real native pipeline."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
SCENE = ROOT / "demos/scene-visual/clareira.json"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_art_direction_grade import apply
from mossrail_document import Fault
from mossrail_visual_profile_scene import apply_animation, material_rules


def sample(time, x=137, y=180, rotation=0, sx=1, sy=1):
    return {"time_ms":time,"outputs":{"x":x,"y":y,"rotation":rotation,"scale_x":sx,"scale_y":sy}}


class ProfileScene(unittest.TestCase):
    def native(self, scene, time, out):
        result = subprocess.run([ENGINE, "scene-visual", "render", scene, "--out", out,
                                 "--time-ms", str(time)], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads((out/"render.json").read_bytes())

    def test_existing_clareira_track_is_staged_and_changes_native_pixels_at_same_time(self):
        original = SCENE.read_bytes()
        scene = json.loads(original)
        before = deepcopy(scene)
        poses = [sample(0), sample(1200, x=156), sample(2400,x=171,rotation=8,sx=1.2,sy=0.9)]
        staged = apply_animation(scene, "Onça", poses)
        self.assertEqual(scene, before)
        self.assertEqual(staged["visual"]["motion"]["tracks"]["Batedora"],
                         before["visual"]["motion"]["tracks"]["Batedora"])
        self.assertEqual(staged["visual"]["motion"]["tracks"]["Onça"][-1],
                         {"t":2.4,"local":{"position":[171,180],"rotation_degrees":8,"scale":[1.2,0.9]}})
        with tempfile.TemporaryDirectory(prefix="mossrail-profile-") as t:
            root = Path(t)
            changed = root/"staged.json"
            changed.write_text(json.dumps(staged,ensure_ascii=False),encoding="utf-8")
            a = self.native(SCENE, 2400, root/"base")
            b = self.native(changed, 2400, root/"profile")
            self.assertEqual(a["sample_seconds"], b["sample_seconds"])
            self.assertEqual(a["layers"], b["layers"])
            report = material_rules({"strength_ppm":500000,"saturation_pct":125,"contrast_pct":105,
                                     "r":255,"g":180,"b":220})
            after = root/"profile/frame.png"
            with Image.open(root/"base/frame.png") as orig, Image.open(after) as moved:
                self.assertEqual(orig.size, moved.size)
                self.assertNotEqual(orig.convert("RGBA").tobytes(), moved.convert("RGBA").tobytes())
                pixels = moved.convert("RGBA").tobytes()
            apply(after, report)
            with Image.open(after) as graded:
                changed_rgba = graded.convert("RGBA").tobytes()
                self.assertNotEqual(changed_rgba, pixels)
                self.assertEqual(changed_rgba[3::4], pixels[3::4])
        self.assertEqual(SCENE.read_bytes(), original)

    def test_invalid_samples_and_overlapping_duration_fail_without_mutation(self):
        scene = json.loads(SCENE.read_bytes())
        before = deepcopy(scene)
        for target, rows in (
            ("absent", [sample(0),sample(2400)]), ("Onça", [sample(0),sample(600)]),
            ("Onça", [sample(5),sample(2400)]), ("Onça", [sample(0),sample(2400),sample(2400)]),
            ("Onça", [sample(0),sample(2400,x=float("nan"))]), ("Onça", [sample(0),sample(2400,sx=True)]),
        ):
            with self.subTest(target=target), self.assertRaises(Fault) as got:
                apply_animation(scene, target, rows)
            self.assertEqual(got.exception.data["code"], "MR_PROFILE_SCENE")
            self.assertEqual(scene, before)

    def test_material_grade_contract_is_exact(self):
        raw = {"strength_ppm":0,"saturation_pct":100,"contrast_pct":100,"r":255,"g":255,"b":255}
        self.assertEqual(material_rules(raw), {"light_rgb":[255,255,255],"light_strength_ppm":0,
                                               "saturation_pct":100,"contrast_pct":100})
        for edit in ({"r":256},{"r":True},{"saturation_pct":200.1},{"unknown":0}):
            with self.assertRaises(Fault):
                material_rules({**raw,**edit})


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
