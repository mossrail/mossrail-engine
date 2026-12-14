#!/usr/bin/env python3
"""Real design CLI against Ronda Neon, plus a separate native route oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
DEMO = Path("demos/portable/ronda-neon")
SPEC = DEMO / "game-design.json"
PROJECT = DEMO / "project.json"
TEST = Path("tests/test_mossrail_design_demo.py")
SEED = 100
TRIALS = 256


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RondaDesign(unittest.TestCase):
    def analyze(self, workspace=ROOT, *flags, expected=0):
        proc = subprocess.run([
            str(ROOT / "mossrail"), "--workspace", str(workspace), "design", "analyze",
            "--spec", SPEC.as_posix(), "--seed", str(SEED), "--trials", str(TRIALS), *flags,
        ], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, b"")
        return json.loads(proc.stdout)

    def test_real_cli_design_is_reproducible_and_reports_distribution_gates(self):
        result = self.analyze(ROOT, "--require-pass")
        self.assertEqual(result, self.analyze(ROOT, "--require-pass"))
        self.assertEqual(result["schema"], "mossrail.game-design-report/v1")
        self.assertEqual((result["seed"], result["trials"]), (SEED, TRIALS))
        self.assertEqual(result["source_sha256"], sha256(ROOT / SPEC))
        self.assertTrue(result["passed"])
        self.assertEqual([row["id"] for row in result["difficulty"]], ["accessible", "standard", "challenge"])
        accessible, standard, challenge = result["difficulty"]
        self.assertGreater(challenge["losses"], 0)
        self.assertGreater(challenge["wins"], 0)
        self.assertGreater(challenge["metrics"]["seconds_p95"], accessible["metrics"]["seconds_p95"])
        self.assertLess(accessible["metrics"]["reward_p95"], standard["metrics"]["reward_p95"])
        self.assertLess(standard["metrics"]["reward_p95"], challenge["metrics"]["reward_p95"])

        design = json.loads((ROOT / SPEC).read_bytes())
        gates = {row["id"]:row for row in design["restrictions"]}
        self.assertEqual(set(gates), {"shop-reserve", "win-rate", "reward-ceiling",
                                      "combat-turn-window", "combat-time-window"})
        for preset in result["difficulty"]:
            with self.subTest(difficulty=preset["id"]):
                self.assertTrue(preset["passed"])
                self.assertEqual(preset["wins"] + preset["losses"], TRIALS)
                self.assertEqual(preset["metrics"]["win_ppm"], preset["wins"] * 1_000_000 // TRIALS)
                self.assertEqual({row["id"] for row in preset["restrictions"]}, set(gates))
                for row in preset["restrictions"]:
                    gate = gates[row["id"]]
                    actual = preset["metrics"][gate["metric"]]
                    self.assertEqual(row["actual"], actual)
                    self.assertTrue(row["passed"])
                    self.assertGreaterEqual(actual, gate["min"])
                    self.assertLessEqual(actual, gate["max"])
                for values in preset["tables"].values():
                    histogram = values["distribution"]
                    self.assertEqual(sum(n for _, n in histogram), TRIALS)
                    self.assertEqual([k for k, _ in histogram], sorted({k for k, _ in histogram}))
                    self.assertLessEqual(values["min"], values["p50"])
                    self.assertLessEqual(values["p50"], values["p95"])
                    self.assertLessEqual(values["p95"], values["max"])
        self.assertEqual({row["objective"] for row in result["trace"]}, {"approach", "listen", "finish-route"})
        for row in result["trace"]:
            self.assertEqual(row["implementation"], {"path":PROJECT.as_posix(), "sha256":sha256(ROOT / PROJECT)})
            self.assertEqual(row["test"], {"path":TEST.as_posix(), "sha256":sha256(ROOT / TEST)})

    def test_infeasible_gate_is_reported_not_mistaken_for_bad_schema(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-design-demo-gates-") as tmp:
            workspace = Path(tmp)
            for target in (SPEC, PROJECT, TEST):
                (workspace / target).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / target, workspace / target)
            design = json.loads((workspace / SPEC).read_bytes())
            gate = next(item for item in design["restrictions"] if item["metric"] == "seconds_p95")
            gate.update(min=99, max=100)
            (workspace / SPEC).write_text(json.dumps(design, ensure_ascii=False), encoding="utf-8")
            failed = self.analyze(workspace, "--require-pass", expected=3)
            self.assertFalse(failed["passed"])
            for preset in failed["difficulty"]:
                failed_gates = [row["id"] for row in preset["restrictions"] if not row["passed"]]
                self.assertEqual(failed_gates, ["combat-time-window"])

    def test_native_replay_of_traced_route_reaches_exit(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-design-demo-replay-") as tmp:
            out = Path(tmp) / "native"
            proc = subprocess.run([
                str(ENGINE), "--project", str(ROOT / PROJECT), "--input", str(ROOT / DEMO / "input.json"),
                "--headless", "1", "--frames", "200", "--out", str(out),
            ], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(proc.stderr, b"")
            telemetry = json.loads((out / "telemetry.json").read_bytes())
        self.assertEqual(telemetry["frame_count"], 200)
        self.assertIs(telemetry["visual_diagnostics"], False)
        frames = telemetry["frames"]
        self.assertEqual([row["frame"] for row in frames], list(range(200)))

        def player_x(frame):
            return next(row["pivot"][0] for row in frame["entities"] if row["id"] == "player")

        self.assertGreater(player_x(frames[18]), player_x(frames[0]))
        self.assertIn({"type":"interact", "actor":"keeper"}, frames[19]["events"])
        self.assertEqual(frames[20]["dialogue"]["actor"], "keeper")
        self.assertGreater(frames[20]["dialogue"]["visible_chars"], 0)
        self.assertEqual(next(row["frame"] for row in frames if row["goal"]), 178)
        self.assertIn({"type":"goal"}, frames[178]["events"])
        self.assertTrue(frames[-1]["goal"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("engine", nargs="?")
    args, remaining = parser.parse_known_args()
    if args.engine is not None:
        ENGINE = Path(args.engine).resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
