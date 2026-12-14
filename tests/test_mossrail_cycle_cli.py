#!/usr/bin/env python3
"""Review, export and play a real production cycle entirely on local files."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RECIPE = "fixtures/production-cycle/ronda-neon.json"
ENGINE = ROOT/"build/engine"
REPORT = "mossrail.production-cycle-report/v1"
ALLOWED = re.compile(r"(?:play\.sh|engine|manifest\.json|project/(?:project|input)\.json|"
                     r"project/(?:music|sfx|sprites)/[A-Za-z0-9][A-Za-z0-9_.-]{0,79})\Z")


def sha(data):
    return hashlib.sha256(data).hexdigest()


class CycleCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-cycle-cli-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.workspace = self.home/"work"
        self.recipe = self.workspace/RECIPE
        self.recipe.parent.mkdir(parents=True)
        shutil.copyfile(ROOT/RECIPE, self.recipe)
        self.details = json.loads(self.recipe.read_bytes())
        source = Path(self.details["source"])
        self.original = self.workspace/source
        self.original.parent.mkdir(parents=True)
        shutil.copytree(ROOT/source, self.original)
        self.argv = [str(ROOT/"mossrail"), "--workspace", str(self.workspace), "--engine", str(ENGINE), "cycle"]

    def snapshot(self):
        return {p.relative_to(self.workspace).as_posix(): (p.stat().st_mode, None if p.is_dir() else sha(p.read_bytes()))
                for p in self.workspace.rglob("*")}

    def call(self, verb, *args):
        start = self.snapshot()
        proc = subprocess.run([*self.argv, verb, "--recipe", RECIPE, *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=75)
        self.assertEqual(self.snapshot(), start, "Cycle CLI changed its source workspace.")
        return proc

    def checked(self, verb, *args):
        p = self.call(verb, *args)
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
        report = json.loads(p.stdout)
        self.assertEqual(report["schema"], REPORT)
        self.assertTrue(report["passed"])
        self.assertEqual(report["recipe_sha256"], sha(self.recipe.read_bytes()))
        for field in ("title", "design", "architecture", "brief"):
            self.assertEqual(report[field], self.details[field])
        return report

    def unpack(self, artifact):
        dest = self.home/"unpacked"
        dest.mkdir()
        names, total = set(), 0
        with tarfile.open(artifact, mode="r:gz") as stream:
            for item in stream:
                relative = PurePosixPath(item.name)
                self.assertTrue(ALLOWED.fullmatch(item.name) and not relative.is_absolute()
                                and ".." not in relative.parts and item.isfile()
                                and item.name not in names and 0 < item.size <= 32*1024*1024,
                                "Unsafe or unexpected member in the generated archive.")
                total += item.size
                self.assertLessEqual(total, 64*1024*1024)
                self.assertLess(len(names), 256)
                names.add(item.name)
                output = dest.joinpath(*relative.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                with stream.extractfile(item) as src, output.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                output.chmod(0o755 if item.name in ("play.sh", "engine") else 0o644)
        manifest = json.loads((dest/"manifest.json").read_bytes())
        self.assertEqual(manifest["entrypoint"], "play.sh")
        records = {entry["path"]: entry for entry in manifest["files"]}
        self.assertEqual(set(records), names-{"manifest.json"})
        for name, entry in records.items():
            raw = (dest/name).read_bytes()
            self.assertEqual((entry["sha256"], entry["size"]), (sha(raw), len(raw)))
        return dest

    def test_review_export_and_play_the_bundled_candidate(self):
        review = self.checked("review")
        self.assertIsNone(review["receipt"])
        identity = ("sha256", "bytes", "file_count", "entrypoint", "frames")
        earlier = tuple(review["package"][k] for k in identity)
        repeated = self.checked("review")["package"]
        self.assertEqual(tuple(repeated[k] for k in identity), earlier)
        self.assertEqual(review["package"]["frames"], self.details["frames"])
        approved = review["package"]["sha256"]
        self.assertRegex(approved, r"^[0-9a-f]{64}$")
        runtime = review["runtime"]
        self.assertTrue(runtime["passed"])
        self.assertIs(runtime["before"]["goal"], False)
        self.assertIsNone(runtime["before"]["first_goal_frame"])
        self.assertIs(runtime["after"]["goal"], True)
        self.assertEqual(runtime["after"]["first_goal_frame"], 178)
        visual = runtime["visual"]
        self.assertEqual(visual["frame"], self.details["visual_frame"])
        self.assertTrue(visual["changed"])
        self.assertNotEqual(visual["before_png"]["sha256"], visual["png"]["sha256"])

        target = self.home/"ronda.tar.gz"
        delivered = self.checked("export", "--approve-sha", approved, "--out", str(target))
        self.assertEqual(tuple(delivered["package"][k] for k in identity), earlier)
        self.assertEqual(delivered["receipt"]["sha256"], approved)
        self.assertEqual(delivered["receipt"]["path"], str(target))
        self.assertIs(delivered["receipt"]["distributed_to_network"], False)
        self.assertEqual((sha(target.read_bytes()), target.stat().st_size),
                         (approved, review["package"]["bytes"]))

        game = self.unpack(target)
        after = json.loads((game/"project/project.json").read_bytes())
        self.assertEqual(after["goal"], self.details["after_goal"])
        keeper = next(a for a in after["actors"] if a["id"] == self.details["dialogue"]["actor"])
        self.assertEqual(keeper["dialogue"], self.details["dialogue"]["text"])
        original = json.loads((self.original/"project.json").read_bytes())
        self.assertNotEqual(next(a for a in original["actors"] if a["id"] == keeper["id"])["dialogue"],
                            keeper["dialogue"])
        run = self.home/"played"
        played = subprocess.run([str(game/"play.sh"), str(run)], cwd=self.home,
                                capture_output=True, text=True, timeout=35)
        self.assertEqual(played.returncode, 0, played.stderr)
        report = json.loads((run/"telemetry.json").read_bytes())
        self.assertEqual(report["frame_count"], self.details["frames"])
        self.assertIs(report["frames"][-1]["goal"], True)

        # Independent before oracle: the same packaged inputs and native
        # engine do not reach the deliberately moved start-of-cycle objective.
        before_project = game/"project/before.json"
        before_project.write_text(json.dumps({**original, "goal": self.details["before_goal"]}), encoding="utf-8")
        output = self.home/"before"
        p = subprocess.run([str(game/"engine"), "--project", str(before_project),
                            "--input", str(game/"project/input.json"), "--frames", str(self.details["frames"]),
                            "--headless", "1", "--out", str(output)], cwd=self.home,
                           capture_output=True, text=True, timeout=35)
        self.assertEqual(p.returncode, 0, p.stderr)
        before_frames = json.loads((output/"telemetry.json").read_bytes())["frames"]
        self.assertFalse(any(row["goal"] for row in before_frames))
        dialogue = report["frames"][self.details["visual_frame"]]["dialogue"]
        self.assertEqual(dialogue["actor"], keeper["id"])
        self.assertGreater(dialogue["visible_chars"], 0)

    def test_wrong_digest_produces_no_delivery(self):
        target = self.home/"not-approved.tar.gz"
        before = set(self.home.iterdir())
        p = self.call("export", "--approve-sha", "0"*64, "--out", str(target))
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertEqual(json.loads(p.stderr)["diagnostics"][0]["code"], "MR_CYCLE_APPROVAL")
        self.assertEqual(set(self.home.iterdir()), before)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
