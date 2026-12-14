"""Exercise real Mossrail source indexing and hostile filesystem fixtures offline."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from asset_inventory import InventoryError
from mossrail_project_index import IndexErrorReport, ProjectIndex


class ProjectIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.scenes = self.root / "scenes"
        self.scenes.mkdir()
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.write_scene()
        self.project = {"version": 1, "genre": "platformer", "collision_scene": "scenes/level.json",
                        "player": {"id": "courier", "sprite": "hero", "dialogue": "DO NOT LEAK INLINE CONTENT"},
                        "sprites": {"hero": "assets/hero.png"}, "sfx": {"jump": "assets/jump.json"}}
        self.write("project.json", self.project)
        (self.assets / "hero.png").write_bytes(b"pixels")
        self.index = ProjectIndex(self.root)
        self.sources = ["project.json", "scenes/level.json"]

    def write(self, n, d):
        (self.root / n).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def write_scene(self, *, parent="Chão", notes=None):
        self.write("scenes/level.json",
                   {"version": 1, "nodes": [
                       {"id": "Chão", "collider2d": {"box": [1, 1, 1, 1], "notes": notes}},
                       {"id": "Onça", "parent": parent}],
                    "visual": {"sprites": {"Onça": {"data": "DO NOT LEAK INLINE CONTENT"}}}})

    def test_semantic_filters_and_pagination(self):
        r = self.index.refresh(self.sources)
        self.assertEqual(r["sources"], 2)
        self.assertEqual(r["diagnostics"], 1)  # jump.json is not present.
        actor = self.index.query(kind="actor", property_name="sprite", role="uses-sprite")["rows"][0]
        self.assertEqual(actor["references"][0]["target"], "sprite:/project.json/hero")
        child = self.index.query(contains="ONÇA", target="node:/scenes~1level.json/Chão")["rows"]
        self.assertEqual([j["pointer"] for j in child[0]["references"]], ["/nodes/1/parent"])
        scene = self.index.query(kind="scene", incoming="project.json")["rows"][0]
        self.assertEqual(scene["references"][0]["role"], "collision_scene")
        asset = self.index.query(kind="asset", incoming="sprite:/project.json/hero")["rows"][0]
        self.assertEqual(asset["meta"], {"bytes": 6, "category": "image"})
        page = self.index.query(limit=2)
        next_page = self.index.query(limit=2, offset=page["next_offset"], expected_revision=r["revision"])
        self.assertFalse({j["id"] for j in page["rows"]} & {j["id"] for j in next_page["rows"]})
        self.assertNotIn("DO NOT LEAK", json.dumps(self.index.query()))

    def test_incremental_and_isolated_snapshots(self):
        first = self.index.refresh(self.sources)
        warm = self.index.refresh(self.sources[::-1])
        self.assertFalse(warm["changed"])
        self.assertEqual(warm["reused_sources"], 2)
        self.assertEqual(warm["revision"], first["revision"])
        self.write_scene(parent="Unresolved")
        changed = self.index.refresh(self.sources)
        self.assertTrue(changed["changed"])
        self.assertEqual(changed["reused_sources"], 1)
        with self.assertRaisesRegex(IndexErrorReport, "revision changed"):
            self.index.query(expected_revision=first["revision"])
        snapshot = self.index.query(kind="node")
        snapshot["rows"][0]["meta"]["properties"].clear()
        self.assertTrue(self.index.query(kind="node")["rows"][0]["meta"]["properties"])
        self.assertEqual(self.index.diagnostics()["total"], 2)

    def test_missing_and_cycle_and_change_without_reparse(self):
        self.write_scene(parent="Onça")
        initial = self.index.refresh(self.sources)
        codes = {row["code"] for row in self.index.diagnostics()["rows"]}
        self.assertEqual(codes, {"MR_INDEX_PARENT_CYCLE", "MR_INDEX_DANGLING"})
        (self.assets / "jump.json").write_text("{}")
        updated = self.index.refresh(self.sources)
        self.assertNotEqual(updated["revision"], initial["revision"])
        self.assertEqual(updated["reused_sources"], 2)
        self.assertEqual(updated["diagnostics"], 1)

    def test_reject_unsafe_files_without_reading_them(self):
        self.project["loot"] = "assets/secrets.json"
        self.project["map"] = "../out.png"
        self.write("project.json", self.project)
        (self.assets / "hero.png").unlink()
        (self.assets / "hero.png").symlink_to("/etc/passwd")
        self.index.refresh(self.sources)
        codes = [entry["code"] for entry in self.index.diagnostics()["rows"]]
        self.assertEqual(codes.count("MR_INDEX_REF_PATH"), 2)
        self.assertEqual(codes.count("MR_INDEX_DANGLING"), 2)
        self.assertFalse(self.index.query(kind="asset")["rows"])
        (self.root / "alias.json").symlink_to("/etc/passwd")
        with self.assertRaises(InventoryError):
            self.index.refresh(["alias.json"])
        os.link(self.root / "project.json", self.root / "hardlink.json")
        with self.assertRaises(InventoryError):
            self.index.refresh(["hardlink.json"])
        self.assertTrue(self.index.query(kind="project")["rows"])  # failed refresh does not replace snapshot.

    def test_real_canonical_scenes_and_cli(self):
        exe = [sys.executable, str(ROOT / "tools/mossrail_project_index.py"),
               str(ROOT), "--source", "demos/scene-visual/clareira.json",
               "--source", "demos/portable/ronda-neon/project.json"]
        result = subprocess.run([*exe, "--kind", "node", "--contains", "onça"],
                                check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["rows"][0]["name"], "Onça")
        result = subprocess.run([*exe, "--source", ".mossprompt.json"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertTrue(json.loads(result.stderr)["error"]["code"])

    def test_max_source_size_and_duplicate_json(self):
        with self.assertRaises(IndexErrorReport):
            self.index.refresh(["project.json", "project.json"])
        target = self.root / "too-big.json"
        with target.open("wb") as file:
            file.truncate((8 * 1024 * 1024) + 1)
        with self.assertRaisesRegex(IndexErrorReport, "budget"):
            self.index.refresh(["too-big.json"])
        (self.root / "duplicate.json").write_text('{"version":1,"version":2}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            self.index.refresh(["duplicate.json"])


if __name__ == "__main__":
    unittest.main()
