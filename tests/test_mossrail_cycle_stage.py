#!/usr/bin/env python3
"""Verify private portable staging, native replay, and bounded source selection."""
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
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_cycle_stage import stage
from mossrail_document import Fault, Workspace

DEMO = "demos/portable/ronda-neon"


def recipe(**extra):
    return {
        "source": DEMO, "before_goal":[250,40], "after_goal":[245,90],
        "dialogue":{"actor":"keeper","text":"THE EAST GATE IS OPEN. KEEP GOING."}, **extra,
    }


class CycleStage(unittest.TestCase):
    def test_existing_assets_bytes_and_exact_changes_in_two_native_replays(self):
        project = ROOT / DEMO
        snapshot = {p.relative_to(project):p.read_bytes() for p in project.rglob("*") if p.is_file()}
        with tempfile.TemporaryDirectory(prefix="mossrail-cycle-stage-") as tmp, Workspace(ROOT, ENGINE) as ws:
            proof = stage(ws, recipe(), tmp)
            inventory = {row["path"]:row for row in proof["inventory"]}
            self.assertIn("project.json", inventory)
            self.assertIn("input.json", inventory)
            self.assertNotIn("game-design.json", inventory)
            expected_goals = {"before":False, "after":True}
            for key, value in expected_goals.items():
                run = Path(tmp) / ("run-" + key)
                folder = proof[key]
                staged = {p.relative_to(folder).as_posix():p.read_bytes()
                          for p in folder.rglob("*") if p.is_file()}
                self.assertEqual(staged.keys(), inventory.keys())
                for name, body in staged.items():
                    if name == "project.json":
                        self.assertEqual(hashlib.sha256(body).hexdigest(), proof[f"{key}_project_sha256"])
                    else:
                        self.assertEqual(body, snapshot[Path(name)])
                        self.assertEqual(inventory[name]["sha256"], hashlib.sha256(body).hexdigest())
                manifest = json.loads(staged["project.json"])
                expected = json.loads(snapshot[Path("project.json")])
                expected["goal"] = recipe()[key + "_goal"]
                if key == "after":
                    expected["actors"][0]["dialogue"] = recipe()["dialogue"]["text"]
                self.assertEqual(manifest, expected)
                subprocess.run([ENGINE, "--project", folder, "--frames", "200", "--input",
                                folder/"input.json", "--out", run, "--scale", "1", "--capture", "1"],
                               check=True, capture_output=True, timeout=15)
                telemetry = json.loads((run/"telemetry.json").read_bytes())
                self.assertEqual(len(telemetry["frames"]), 200)
                self.assertIs(telemetry["frames"][-1]["goal"], value)
            self.assertTrue(proof["changes"]["dialogue_changed"])
        self.assertEqual({name:(project/name).read_bytes() for name in snapshot}, snapshot)

    def test_extra_or_symlink_dependency_denied_without_output(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-cycle-deny-") as tmp:
            home = Path(tmp)
            seed = shutil.copytree(ROOT / DEMO, home / "seed")
            out = home / "stage"
            out.mkdir()
            with Workspace(home, ENGINE) as ws:
                (seed/"sprites/key.pem").write_bytes(b"inert")
                with self.assertRaises(Fault) as denied:
                    stage(ws, recipe(source="seed"), out)
                self.assertEqual(denied.exception.data["code"], "MR_CYCLE_STAGE")
                (seed/"sprites/key.pem").unlink()
                (seed/"sprites/link.json").symlink_to(seed/"sprites/street.json")
                with self.assertRaises(Fault) as denied:
                    stage(ws, recipe(source="seed"), out)
                self.assertEqual(denied.exception.data["code"], "MR_CYCLE_STAGE")
                self.assertEqual(list(out.iterdir()), [])

    def test_rejects_existing_destinations_and_invalid_recipe(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-cycle-collision-") as tmp, Workspace(ROOT, ENGINE) as ws:
            out = Path(tmp)
            (out/"before").mkdir()
            before = out/"before"/"canary.txt"
            before.write_text("existing", encoding="utf-8")
            for data, code in (
                (recipe(), "MR_CYCLE_STAGE"),
                (recipe(source="../portable/ronda-neon"), "MR_PATH"),
                (recipe(before_goal=[True,0]), "MR_CYCLE_SCHEMA"),
                (recipe(dialogue={"actor":"missing","text":"note"}), "MR_CYCLE_STAGE"),
            ):
                with self.subTest(code=code), self.assertRaises(Fault) as denied:
                    stage(ws, data, out)
                self.assertEqual(denied.exception.data["code"], code)
                self.assertEqual(before.read_text(), "existing")
                self.assertFalse((out/"after").exists())


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
