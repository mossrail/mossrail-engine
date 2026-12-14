"""End-to-end CLI gates for the bounded authoring dependency graph."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "tools" / "scene_dependencies.py"


class Dependencies(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def fixture(self, name, data):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        return target

    def run_cli(self, *extra, scene="stage.json", root=None):
        result = subprocess.run([sys.executable, "-B", str(CLI), "--root", str(root or self.root),
                                 "--scene", scene, *extra], check=False, capture_output=True, timeout=5)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertEqual(report["schema"], "mossrail.scene-dependencies/v1")
        self.assertEqual(result.returncode, 0 if report["ok"] else 1)
        return report, result.stdout

    def test_real_fixtures(self):
        for name, edges in (("kiln", 19), ("mill", 11)):
            report, raw = self.run_cli(scene=f"fixtures/workshop/{name}.scene.json", root=ROOT)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["summary"]["edges"], edges)
            self.assertEqual(raw, self.run_cli(scene=f"fixtures/workshop/{name}.scene.json", root=ROOT)[1])
            for n in report["nodes"]:
                self.assertEqual(n["sha256"], hashlib.sha256((ROOT / n["path"]).read_bytes()).hexdigest())
        report, _ = self.run_cli("--kind", "studio", scene="cover.scene.json", root=ROOT)
        self.assertIn({"source": "cover.scene.json", "pointer": "/base", "kind": "image-png",
                       "target": "fixtures/art-studio/orchard.original.png"}, report["edges"])

    def test_transitive_resolution_and_prefab(self):
        self.fixture("level/stage.json", {"version": 1, "ticks": 1, "font": "fonts/text.json",
            "prefabs": {"a/~b": "models/carrier.json"}, "actors": [{"prefab": "a/~b"}],
            "replay": {"project": "play"}})
        self.fixture("level/models/carrier.json", {"rig": "rigs/child.json"})
        self.fixture("level/rigs/child.json", {"version": 1, "extends": "base.json"})
        self.fixture("level/rigs/base.json", {"version": 1, "assets": {"hero": "hero.json"}})
        self.fixture("level/rigs/hero.json", {"version": 2, "frames": []})
        self.fixture("level/play/project.toml", b"version = 1")
        self.fixture("level/fonts/text.json", {"version": 1, "atlas": "glyphs.png"})
        self.fixture("level/fonts/glyphs.png", (ROOT / "fixtures/workshop/letras.png").read_bytes())
        report, _ = self.run_cli(scene="level/stage.json")
        self.assertTrue(report["ok"], report)
        for ptr, target in (("/prefabs/a~1~0b", "level/models/carrier.json"),
                            ("/rig", "level/rigs/child.json"),
                            ("/atlas", "level/fonts/glyphs.png"),
                            ("/replay/project", "level/play/project.toml")):
            self.assertIn((ptr, target), [(e["pointer"], e["target"]) for e in report["edges"]])
        e = next(e for e in report["edges"] if e["pointer"] == "/rig")
        self.assertEqual(e["source"], "level/models/carrier.json")
        self.assertEqual(e["resolved_from"], "level/stage.json")

    def test_missing_cycle_conflicts_and_invalid_content(self):
        self.fixture("stage.json", {"version": 1, "ticks": 1, "font": "Rig.json",
            "actors": [{"rig": "Rig.json"}, {"rig": "rig.json"}],
            "layers": [{"asset": "missing.json"}, {"asset": "dup.json"}],
            "prefabs": {"a": {"extends": "b"}, "b": {"extends": "a"}}})
        self.fixture("Rig.json", {"version": 1, "extends": "rig.json"})
        self.fixture("rig.json", {"version": 1, "extends": "Rig.json"})
        self.fixture("dup.json", b'{"version":1,"version":2,"frames":[]}')
        report, _ = self.run_cli()
        self.assertTrue({"MR_DEP_CASE_CONFLICT", "MR_DEP_CYCLE", "MR_DEP_ROLE_CONFLICT",
                         "MR_DEP_MISSING", "MR_DEP_DOCUMENT"}.issubset(
                             {e["code"] for e in report["errors"]}))

    def test_read_boundary(self):
        plain = self.fixture("plain.json", {"frames": [], "version": 1})
        self.fixture("stage.json", {"version": 1, "ticks": 1, "layers": [
            {"asset": x} for x in ("one.json", "two.json", "three.json", "dir/other.json",
                                   "../out.json", "https://example.com/a.json", "secrets.json")]})
        (self.root / "one.json").symlink_to(plain)
        os.link(plain, self.root / "two.json")
        os.mkfifo(self.root / "three.json")
        (self.root / "dir").symlink_to(self.root, target_is_directory=True)
        report, _ = self.run_cli()
        by_pointer = {e["pointer"]: e["code"] for e in report["errors"]}
        self.assertEqual([by_pointer[f"/layers/{i}/asset"] for i in range(7)],
                         ["MR_ASSET_NOT_PLAIN_FILE"] * 3 + ["MR_DEP_UNSAFE", "MR_ASSET_PATH",
                                                            "MR_ASSET_PATH", "MR_DEP_PRIVATE"])
        self.assertEqual([n["path"] for n in report["nodes"]], ["stage.json"])

    def test_budgets_and_summary(self):
        self.fixture("stage.json", {"version": 1, "ticks": 1,
                                   "layers": [{"asset": x} for x in ("a.json", "b.json")]})
        self.fixture("a.json", {"version": 1, "frames": []})
        self.fixture("b.json", {"version": 1, "frames": []})
        for label in ("--max-nodes", "--max-edges", "--max-bytes"):
            report, _ = self.run_cli(label, "1")
            self.assertTrue(report["summary"]["truncated"])
            self.assertIn("MR_DEP_LIMIT", {e["code"] for e in report["errors"]})
        report, _ = self.run_cli("--summary")
        self.assertNotIn("nodes", report)
        self.assertEqual(report["summary"]["nodes"], 3)


if __name__ == "__main__":
    unittest.main()
