#!/usr/bin/env python3
"""Actual native art-direction CLI, pinned original pixels and staged overrides."""
import argparse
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
ENGINE = ROOT / "build/engine"
PROFILE = Path("fixtures/art-direction/clareira.json")
SCENE = Path("demos/scene-visual/clareira.json")
ART_MANIFEST = Path("fixtures/art-consistency/clareira.json")
REFERENCE = Path("docs/evidence/scene-visual-clareira.png")
INPUTS = (PROFILE, SCENE, ART_MANIFEST, REFERENCE)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ArtDirectionCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-art-direction-test-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.inputs = {path: digest(ROOT / path) for path in INPUTS}

    def tearDown(self):
        self.assertEqual({path: digest(ROOT / path) for path in INPUTS}, self.inputs)

    def call(self, preset, out, *, expected=0, hard=False, workspace=ROOT):
        args = [str(ROOT / "mossrail"), "--workspace", str(workspace), "--engine", str(ENGINE),
                "art-direction", "render", "--profile", PROFILE.as_posix(), "--preset", preset,
                "--out", str(out), *(["--require-match"] if hard else [])]
        proc = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        if expected == 2:
            self.assertFalse(proc.stdout)
            return json.loads(proc.stderr)["diagnostics"][0]
        self.assertFalse(proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["schema"], "mossrail.art-direction-report/v1")
        self.assertEqual(report["preset"], preset)
        self.assertEqual(report["profile_sha256"], digest(workspace / PROFILE))
        self.assertEqual(report["scene_sha256"], digest(workspace / SCENE))
        if expected == 0:
            self.assertEqual(json.loads((out / "report.json").read_bytes()), report)
            self.assertEqual(report["comparison"]["candidate"]["sha256"], digest(out / "frame.png"))
        return report

    def test_baseline_gate_matches_golden_at_exact_native_rgba(self):
        out = self.home / "baseline"
        report = self.call("baseline", out, hard=True)
        self.assertIs(report["passed"], True)
        self.assertIs(report["source_art"]["ok"], True)
        self.assertEqual({row["sprite"] for row in report["source_art"]["assets"]},
                         {"Fundo original", "Onça", "Batedora"})
        comparison = report["comparison"]
        self.assertEqual(comparison["reference"]["sha256"], self.inputs[REFERENCE])
        self.assertEqual(comparison["max_diff_ppm"], 0)
        self.assertEqual((comparison["changed_pixels"], comparison["diff_ppm"], comparison["bbox"]),
                         (0, 0, None))
        self.assertEqual(report["grade"]["changed_pixels"], 0)
        self.assertEqual(report["native"]["rendering"], "native_cpu_rgba_nearest")
        self.assertEqual(report["native"]["time_ms"], 600)
        with Image.open(ROOT / REFERENCE) as old, Image.open(out / "frame.png") as new:
            self.assertEqual(old.size, (480, 270))
            self.assertEqual(new.size, (480, 270))
            self.assertEqual(new.convert("RGBA").tobytes(), old.convert("RGBA").tobytes())

    def test_late_light_goes_through_all_overrides_and_hard_gate_publishes_nothing(self):
        rejected = self.home / "refused"
        hard = self.call("late-light", rejected, expected=3, hard=True)
        self.assertIs(hard["passed"], False)
        self.assertFalse(rejected.exists())
        self.assertEqual(list(self.home.iterdir()), [])
        out = self.home / "alternate"
        report = self.call("late-light", out)
        self.assertIs(report["passed"], False)
        self.assertEqual(report["comparison"], hard["comparison"])
        review = report["comparison"]
        self.assertEqual(review["reason"], "over_budget")
        self.assertEqual(review["max_diff_ppm"], 0)
        self.assertGreater(review["changed_pixels"], 0)
        self.assertGreater(review["diff_ppm"], 0)
        self.assertEqual(review["candidate"]["size"], [480, 270])
        self.assertEqual(report["layout"]["camera"], {"x": 242, "y": 134, "width": 480, "height": 270})
        self.assertEqual(report["layout"]["node_scales"]["Batedora"]["ratio"], [1.06, 1.04])
        self.assertGreater(report["layout"]["node_scales"]["Batedora"]["motion_keys_scaled"], 0)
        self.assertEqual(report["native"]["time_ms"], 1000)
        self.assertEqual(len(report["materials"]), 1)
        mat = report["materials"][0]
        self.assertEqual((mat["role"], mat["sprite"]), ("cool-shadow", "Batedora"))
        self.assertEqual(mat["matched_swatches"], {"#1D162A": 115})
        self.assertEqual(mat["changed_pixels"], 115)
        self.assertGreater(report["grade"]["changed_pixels"], 0)

    def test_diagnostic_emitter_draws_authored_texture_instances_in_the_native_pass(self):
        report = self.call("emitter-probe", self.home / "emitted")
        self.assertIs(report["passed"], False)
        self.assertGreater(report["comparison"]["changed_pixels"], 0)
        particles = report["layout"]["particles"]
        self.assertEqual(particles["mode"], "authored-sprite")
        self.assertEqual(particles["node"], "Batedora")
        self.assertEqual(particles["instance_count"], 3)
        self.assertEqual(len(set(particles["instance_ids"])), 3)
        native_layers = {row["id"]: row for row in report["native"]["layers"]}
        self.assertIn("Batedora", native_layers)
        self.assertTrue(all(native_layers[name]["intersects_view"] for name in particles["instance_ids"]))

    def test_false_reference_pin_fails_closed_and_does_not_publish(self):
        workspace = self.home / "fixture"
        for path in INPUTS:
            target = workspace / path
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / path, target)
        config = json.loads((workspace / PROFILE).read_bytes())
        config["references"][0]["sha256"] = "0" * 64
        (workspace / PROFILE).write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        no_out = self.home / "unwritten"
        diagnostic = self.call("baseline", no_out, workspace=workspace, expected=2, hard=True)
        self.assertEqual(diagnostic["code"], "MR_ART_DIRECTION_REFERENCE")
        self.assertFalse(no_out.exists())
        self.assertEqual(list(self.home.iterdir()), [workspace])


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("engine", nargs="?")
    args, rest = options.parse_known_args()
    if args.engine is not None:
        ENGINE = Path(args.engine).resolve()
    unittest.main(argv=[sys.argv[0], *rest])
