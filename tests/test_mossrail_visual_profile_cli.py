"""Verify real profile preview and revision-pinned nonmutating edits."""

import hashlib
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
PLAN = ROOT / "fixtures/visual-profile/animation.json"
SCENE = ROOT / "demos/scene-visual/clareira.json"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


class VisualProfile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / PLAN.name
        self.source = PLAN.read_bytes()
        self.plan.write_bytes(self.source)
        doc = json.loads(self.source)
        self.scene = self.root / doc["scene"]
        self.scene.parent.mkdir(parents=True)
        self.scene_raw = SCENE.read_bytes()
        self.scene.write_bytes(self.scene_raw)

    def cli(self, *opts, code=0):
        before = {p for p in self.root.rglob("*")}
        proc = subprocess.run(
            [ROOT / "mossrail", "--workspace", self.root, "--engine", ENGINE,
             "visual-script", *opts], cwd=self.root, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=35,
        )
        self.assertEqual(before, {p for p in self.root.rglob("*")})
        self.assertEqual(self.source, self.plan.read_bytes())
        self.assertEqual(self.scene_raw, self.scene.read_bytes())
        self.assertEqual(code, proc.returncode, (proc.stdout, proc.stderr))
        return json.loads(proc.stdout or proc.stderr)

    def render(self, path, name, tick):
        outputs = self.root / name
        proc = subprocess.run(
            [ENGINE, "scene-visual", "render", path, "--out", outputs, "--time-ms", str(tick)],
            cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
        )
        self.assertEqual(0, proc.returncode, proc.stderr)
        raw = (outputs / "frame.png").read_bytes()
        return {"sha256": sha(raw), "bytes": len(raw), "time_ms": tick}

    def test_graph_profile_changes_actual_native_frames(self):
        result = self.cli("profile", "--plan", self.plan.name)
        self.assertEqual(result, self.cli("profile", "--plan", self.plan.name))
        self.assertEqual("mossrail.visual-profile-report/v1", result["schema"])
        self.assertEqual(sha(self.source), result["profile_sha256"])
        self.assertEqual(sha(self.scene_raw), result["scene_sha256"])
        rows = result["samples"]
        self.assertEqual([0, 2400], [row["time_ms"] for row in rows])
        self.assertEqual([137, 161], [row["outputs"]["x"] for row in rows])
        preview = result["artifact"]["preview"]
        self.assertTrue(preview["different"])
        self.assertEqual("Onça", result["artifact"]["target"])
        self.assertEqual(self.render(self.scene, "before", 0), preview["initial"])
        authored = json.loads(self.scene_raw)
        authored["visual"]["motion"] = result["artifact"]["motion"]
        modified = self.root / "motion.json"
        modified.write_bytes(encode(authored))
        self.assertEqual(self.render(modified, "later", preview["later"]["time_ms"]), preview["later"])
        self.assertNotEqual(self.render(self.scene, "unmodified", preview["later"]["time_ms"])["sha256"],
                            preview["later"]["sha256"])

    def test_profile_edit_stale_or_type_change_denied_and_reviewable_diff(self):
        args = ("profile-edit", "--plan", self.plan.name, "--node", "origin")
        edited = self.cli(*args, "--value", "140", "--expected-sha", sha(self.source))
        self.assertEqual("mossrail.visual-profile-edit/v1", edited["schema"])
        self.assertTrue(edited["changed"])
        self.assertEqual(sha(encode(edited["candidate"])), edited["candidate_sha256"])
        updated = self.root / "candidate.json"
        updated.write_bytes(encode(edited["candidate"]))
        delta = self.cli("profile-diff", "--before", self.plan.name, "--after", updated.name)
        self.assertEqual([{"path": "node/origin", "status": "changed"}], delta["changes"])
        changed = self.cli("profile", "--plan", updated.name)
        self.assertEqual([140, 164], [row["outputs"]["x"] for row in changed["samples"]])
        self.assertIn("MR_PROFILE_CONFLICT", json.dumps(self.cli(
            *args, "--value", "140", "--expected-sha", "0" * 64, code=2)))
        self.assertIn("MR_PROFILE_SCHEMA", json.dumps(self.cli(
            *args, "--value", "true", "--expected-sha", sha(self.source), code=2)))

    def test_cyclic_graph_is_rejected(self):
        bad = json.loads(self.source)
        for node in bad["graph"]["nodes"]:
            if node["id"] == "position_x":
                node["args"][0] = "position_x"
        candidate = self.root / "cycle.json"
        candidate.write_bytes(encode(bad))
        error = self.cli("profile", "--plan", candidate.name, code=2)
        self.assertRegex(json.dumps(error), r"MR_(VISUAL_)?PROFILE_[A-Z_]+")
        self.assertRegex(json.dumps(error).lower(), "cycl")


if __name__ == "__main__":
    unittest.main()
