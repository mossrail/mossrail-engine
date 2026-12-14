"""Verify compact wire pages over the actual native scene resolver."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Workspace, Fault, encode
from mossrail_compact_query import query

ENGINE = ROOT / "build/engine"
REQUIRE_CLI = False
CLI = ROOT / "mossrail"
FIELDS = ["id", "parent", "world", "has_sprite", "has_motion", "collider2d", "collider2d_world"]


class CompactQuery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scene = self.root / "scene.json"
        self.nodes = [
            {"id": f"Coluna-{i:03}-" + "ç"*24, "parent": None,
             "local": {"position": [i*7, i*13]}, "collider2d": {"box": [2, 3, 7, 8]}}
            for i in range(70)
        ]
        self.write()

    def write(self):
        self.scene.write_bytes(encode({"version": 1, "nodes": self.nodes}))

    def open(self):
        return Workspace(self.root, ENGINE, read_only=True)

    def assert_code(self, code, *args, **kwargs):
        with self.assertRaises(Fault) as caught:
            query(*args, **kwargs)
        self.assertEqual(caught.exception.data["code"], code, caught.exception.data)

    def test_wire_rows_and_stable_pagination_without_filter_drift(self):
        with self.open() as w:
            normal = w.query("scene.json", fields=FIELDS, limit=100)
            reduced = query(w, "scene.json", fields=FIELDS, limit=100, max_bytes=65536)
            self.assertLess(len(encode(reduced)), len(encode(normal))*0.8)
            contract = dict(fields=FIELDS, limit=10, max_bytes=960, contains="coluna")
            a = query(w, "scene.json", **contract)
            self.assertEqual(a, query(w, "scene.json", **contract))
            rows, offsets, cursor = [], set(), None
            while True:
                page = query(w, "scene.json", **contract, cursor=cursor)
                self.assertLessEqual(len(encode(page)), 960)
                self.assertEqual(page["revision"], normal["revision"])
                self.assertEqual(page["fields"], FIELDS)
                self.assertEqual(page["total"], len(self.nodes))
                rows += [dict(zip(page["fields"], values)) for values in page["rows"]]
                cursor = page["next_cursor"]
                if cursor is None:
                    break
                self.assertNotIn(cursor, offsets)
                offsets.add(cursor)
            self.assertGreater(len(offsets), 7)  # byte budget cuts pages sooner than row limit alone
            self.assertEqual(rows, normal["rows"])
        self.assertFalse((self.root / ".mossrail").exists())

    def test_cursor_denies_filter_path_budget_tampering_and_scene_edit(self):
        with self.open() as w:
            a = query(w, "scene.json", fields=FIELDS, limit=2)
            token = a["next_cursor"]
            for change in [{"contains": "x"}, {"roots": True}, {"has": "sprite"},
                           {"limit": 3}, {"fields": list(reversed(FIELDS))}, {"max_bytes": 8191}]:
                kwargs = {"fields": FIELDS, "limit": 2, **change}
                self.assert_code("MR_QUERY_CURSOR", w, "scene.json", cursor=token, **kwargs)
            shutil.copyfile(self.scene, self.root / "other.json")
            self.assert_code("MR_QUERY_CURSOR", w, "other.json", fields=FIELDS, limit=2, cursor=token)
            bad = token[:-1] + ("A" if token[-1] != "A" else "B")
            self.assert_code("MR_QUERY_CURSOR", w, "scene.json", fields=FIELDS, limit=2, cursor=bad)
            next_ = query(w, "scene.json", fields=FIELDS, limit=2, cursor=token)
            self.assertEqual(next_["rows"][0][0], self.nodes[2]["id"])
            self.nodes[0]["local"]["position"][0] += 1
            self.write()
            self.assert_code("MR_CONFLICT", w, "scene.json", fields=FIELDS, limit=2, cursor=token)

    def test_invalid_limit_allowlist_and_unicode_filter_equivalence(self):
        shutil.copyfile(ROOT / "demos/scene-visual/clareira.json", self.scene)
        with self.open() as w:
            a = query(w, "scene.json", limit=1, contains="A")
            b = query(w, "scene.json", limit=1, contains="a", cursor=a["next_cursor"])
            self.assertNotEqual(a["rows"], b["rows"])
            self.assert_code("MR_FIELDS", w, "scene.json", fields=["asset_data"])
            self.assert_code("MR_QUERY_BUDGET", w, "scene.json", max_bytes=1)
            self.assert_code("MR_ARGUMENT", w, "scene.json", limit=True)

    def test_official_cli_when_integrated(self):
        cap = subprocess.run([str(CLI), "--help"], capture_output=True, check=True, text=True, timeout=20)
        if "context" not in cap.stdout:
            if REQUIRE_CLI:
                self.fail("Official compact context route not integrated.")
            self.skipTest("Dispatcher integration pending.")
        cmd = [str(CLI), "--workspace", str(self.root), "--engine", str(ENGINE), "context", "query", "scene.json",
               "--fields", "id,parent,world", "--limit", "2", "--max-bytes", "1024"]
        a = subprocess.run(cmd, capture_output=True, check=True, timeout=20)
        r = json.loads(a.stdout)
        self.assertEqual(len(r["rows"]), 2)
        self.assertLessEqual(len(a.stdout), 1024)
        b = subprocess.run(cmd+["--cursor", r["next_cursor"]], capture_output=True, check=True, timeout=20)
        self.assertEqual(json.loads(b.stdout)["rows"][0][0], self.nodes[2]["id"])
        self.assertFalse((self.root / ".mossrail").exists())


if __name__ == "__main__":
    if "--require-cli" in sys.argv:
        sys.argv.remove("--require-cli")
        REQUIRE_CLI = True
    else:
        REQUIRE_CLI = False
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
