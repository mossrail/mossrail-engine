"""Native save/resume acceptance and observation mismatch diagnostics."""
from pathlib import Path
import hashlib
import json
import subprocess
import tempfile
import sys
import unittest

import native_checkpoints as native

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_gameplay_save_gate import evaluate


class SaveGate(unittest.TestCase):
    def test_real_native_checkpoint_and_divergence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "project"
            script = native.ROOT / "fixtures/platformer-input.json"
            tail = native.segment(script, 25, root / "tail.json")

            def run(*args):
                result = subprocess.run([str(ENGINE), *map(str, args)], capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)

            run("--new", project, "--template", "platformer")
            common = ("--project", project, "--headless", 1, "--ecs", 1)
            slot = ("--save-root", root / "slot", "--save-slot", "test")
            run(*common, "--frames", 40, "--input", script, "--out", root / "continuous")
            run(*common, "--frames", 25, "--input", script, "--out", root / "first", *slot)
            run(*common, "--frames", 15, "--input", tail, "--out", root / "resumed", *slot, "--resume", 1)
            resumed = root / "resumed/telemetry.json"
            latest_ecs = root / "resumed/world.ecs.json"
            frames = native.read_json(root / "continuous/telemetry.json")["frames"]
            check = {"kind": "save_equivalence", "id": "my-checkpoint", "start_frame": 25,
                     "resumed": "resumed/telemetry.json", "continuous_ecs": "continuous/world.ecs.json",
                     "resumed_ecs": "resumed/world.ecs.json"}
            match = evaluate(root, check, frames)
            self.assertTrue(match["passed"])
            self.assertEqual(match["evidence"]["compared_frames"], 15)
            self.assertEqual(match["evidence"]["resumed_sha256"], hashlib.sha256(resumed.read_bytes()).hexdigest())
            latest_ecs.write_bytes(latest_ecs.read_bytes() + b" ")
            different_bytes = evaluate(root, check, frames)
            self.assertFalse(different_bytes["passed"])
            self.assertIsNone(different_bytes["evidence"]["first_mismatching_frame"])
            doc = native.read_json(resumed)
            doc["frames"][4]["different"] = True
            resumed.write_text(json.dumps(doc))
            self.assertEqual(evaluate(root, check, frames)["evidence"]["first_mismatching_frame"], 29)
            doc["frames"][4]["frame"] += 1
            resumed.write_text(json.dumps(doc))
            self.denied(root, check, frames)
            (root / "alias.json").symlink_to(resumed)
            self.denied(root, {**check, "resumed": "alias.json"}, frames)
            self.denied(root, {**check, "resumed": "../outside.json"}, frames)
            self.denied(root, check, [])

    def denied(self, root, check, frames):
        with self.assertRaises(Fault) as caught:
            evaluate(root, check, frames)
        self.assertEqual(caught.exception.data["code"], "MR_GAMEPLAY_REFERENCE")


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop()).resolve()
    unittest.main()
