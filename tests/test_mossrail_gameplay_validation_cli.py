#!/usr/bin/env python3
"""End-to-end gameplay gate on native Ronda Neon and real Linux checkpoints."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from native_checkpoints import segment


ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
DEMO = ROOT / "demos/portable/ronda-neon"
TEMPLATE = ROOT / "fixtures/gameplay-validation/ronda-neon.json"
RULES = ROOT / "fixtures/level-check/ronda-neon.json"
FRAMES = 200
SPLIT = 100
SLOT = "ronda"


def read(file):
    return json.loads(file.read_bytes())


def write(file, obj):
    file.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class RecordedRonda(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-validation-ronda-")
        cls.addClassCleanup(temp.cleanup)
        cls.home = Path(temp.name)
        cls.project = cls.home / "project"
        shutil.copytree(DEMO, cls.project)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="run-", dir=self.home)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        # All named sources are local regular files in the tested workspace.
        shutil.copytree(self.project, self.root / "project")
        self.spec = self.root / "suite.json"
        self.rules = self.root / "level-rules.json"
        shutil.copyfile(TEMPLATE, self.spec)
        shutil.copyfile(RULES, self.rules)
        self.script = self.root / "project/input.json"
        self.tail = segment(self.script, SPLIT, self.root / "continuation-input.json")
        self.run_native(FRAMES, self.script, "continuous")
        self.run_native(SPLIT, self.script, "first", save="checkpoint")
        self.run_native(FRAMES - SPLIT, self.tail, "resumed", save="checkpoint", resume=True)

    def run_native(self, frames, script, output, *, save=None, resume=False):
        if resume:
            self.assertIsNotNone(save)
        args = ["--save-root", str(self.root / save), "--save-slot", SLOT] if save else []
        if resume:
            args += ["--resume", "1"]
        cmd = [str(ENGINE), "--project", str(self.root / "project/project.json"),
               "--headless", "1", "--ecs", "1", "--frames", str(frames),
               "--input", str(script), "--out", str(self.root / output), *args]
        proc = subprocess.run(cmd, cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=25)
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        self.assertEqual(proc.stderr, b"")

    def cli(self, expected=0):
        proc = subprocess.run([
            str(ROOT / "mossrail"), "--workspace", str(self.root), "--engine", str(ENGINE),
            "gameplay", "validate", "--suite", "suite.json", "--require-pass",
        ], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=25)
        self.assertEqual(proc.returncode, expected, (proc.stdout, proc.stderr))
        if expected == 2:
            self.assertFalse(proc.stdout)
            return json.loads(proc.stderr)["diagnostics"][0]
        self.assertFalse(proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["schema"], "mossrail.gameplay-validation-report/v1")
        self.assertEqual(report["source_sha256"], sha(self.spec))
        self.assertEqual(report["telemetry"], {"path": "continuous/telemetry.json",
                                              "sha256": sha(self.root / "continuous/telemetry.json"),
                                              "frames": FRAMES})
        return report

    @staticmethod
    def checks(report):
        return {row["kind"]: row for row in report["checks"]}

    def test_positive_native_route_lifecycle_and_verified_resume(self):
        base_file = self.root / "continuous/telemetry.json"
        baseline = read(base_file)
        initial = read(self.root / "first/telemetry.json")
        resumed = read(self.root / "resumed/telemetry.json")
        self.assertEqual([entry["frame"] for entry in baseline["frames"]], list(range(FRAMES)))
        self.assertEqual(resumed["start_frame"], SPLIT)
        self.assertEqual(resumed["restored_from"], "primary")
        self.assertEqual(initial["frames"] + resumed["frames"], baseline["frames"])
        self.assertEqual((self.root / "resumed/world.ecs.json").read_bytes(),
                         (self.root / "continuous/world.ecs.json").read_bytes())
        reported = self.cli()
        self.assertTrue(reported["passed"])
        self.assertEqual(reported, self.cli())
        checks = self.checks(reported)
        self.assertEqual(set(checks), {"spatial", "lifecycle", "references", "save_equivalence", "invariant"})
        self.assertTrue(all(row["passed"] for row in checks.values()))
        self.assertEqual(checks["spatial"]["evidence"]["out_of_bounds_frames"], 0)
        self.assertEqual(checks["spatial"]["evidence"]["collisions"], 1)
        lifecycle = checks["lifecycle"]["evidence"]
        self.assertEqual((lifecycle["terminal"], lifecycle["goal_frame"]), ("victory", 178))
        self.assertEqual(lifecycle["progress_frames"], [19, 178])
        self.assertEqual(lifecycle["transition_frames"], [{"from_frame":19, "to_frame":178}])
        save = checks["save_equivalence"]["evidence"]
        self.assertEqual((save["start_frame"], save["compared_frames"]), (100, 100))
        self.assertIsNone(save["first_mismatching_frame"])
        self.assertTrue(save["ecs_equal"])
        self.assertEqual(save["resumed_sha256"], sha(self.root / "resumed/telemetry.json"))
        self.assertEqual(save["continuous_ecs_sha256"], save["resumed_ecs_sha256"])
        world = reported["world"]
        self.assertTrue(world["ok"])
        route_costs = [row["witness"]["cost_milli_tiles"] for row in world["checks"] if row["kind"] == "route"]
        self.assertEqual(route_costs, [10000, 14000, 4000])
        self.assertEqual([row["actual"] for row in world["checks"] if row["kind"] == "sight"],
                         ["visible", "occluded"])

    def test_wrong_native_resume_input_and_bad_resume_metadata_reject(self):
        self.run_native(SPLIT, self.script, "first-wrong", save="wrong-checkpoint")
        wrong_input = self.root / "wrong-input.json"
        write(wrong_input, {"events":[]})
        self.run_native(FRAMES - SPLIT, wrong_input, "wrong-resumed",
                        save="wrong-checkpoint", resume=True)
        suite = read(self.spec)
        gate = next(row for row in suite["checks"] if row["kind"] == "save_equivalence")
        gate.update(resumed="wrong-resumed/telemetry.json", resumed_ecs="wrong-resumed/world.ecs.json")
        write(self.spec, suite)
        report = self.cli(expected=3)
        self.assertFalse(report["passed"])
        checks = self.checks(report)
        self.assertEqual([kind for kind, row in checks.items() if not row["passed"]], ["save_equivalence"])
        evidence = checks["save_equivalence"]["evidence"]
        self.assertGreaterEqual(evidence["first_mismatching_frame"], SPLIT)
        self.assertLess(evidence["first_mismatching_frame"], FRAMES)
        self.assertFalse(evidence["ecs_equal"])

        native_result = self.root / gate["resumed"]
        malformed = read(native_result)
        malformed["start_frame"] = SPLIT - 1
        write(native_result, malformed)
        self.assertEqual(self.cli(expected=2)["code"], "MR_GAMEPLAY_REFERENCE")

    def test_static_mission_failure_and_absent_progress_are_distinct(self):
        rules = read(self.rules)
        rules["mission"] = {"facts":["seal"], "goal_requires":["seal"], "doors":[], "actions":[]}
        write(self.rules, rules)
        failed_world = self.cli(expected=3)
        self.assertFalse(failed_world["passed"])
        self.assertTrue(all(row["passed"] for row in failed_world["checks"]))
        self.assertFalse(failed_world["world"]["ok"])
        self.assertEqual(failed_world["world"]["mission"]["status"], "impossible")
        self.assertEqual(failed_world["world"]["mission"]["blockers"]["goal_facts_never_available"], ["seal"])
        shutil.copyfile(RULES, self.rules)

        suite = read(self.spec)
        rule = next(row for row in suite["checks"] if row["kind"] == "lifecycle")
        rule["progress_events"] = ["unobserved-progression", "goal"]
        write(self.spec, suite)
        failed_progress = self.cli(expected=3)
        self.assertFalse(failed_progress["passed"])
        self.assertTrue(failed_progress["world"]["ok"])
        checks = self.checks(failed_progress)
        self.assertEqual([kind for kind, row in checks.items() if not row["passed"]], ["lifecycle"])
        self.assertIn("progress_order", checks["lifecycle"]["evidence"]["issues"])


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("engine", nargs="?")
    args, rest = options.parse_known_args()
    if args.engine is not None:
        ENGINE = Path(args.engine).resolve()
    unittest.main(argv=[sys.argv[0], *rest])
