"""Mossrail static scene archive contract and publication regression tests."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
CLI = TOOLS / "scene_bundle.py"
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location("scene_bundle_cli", CLI)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def write(self, path, data):
        target = self.tmp / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data))
        return target

    def run_tool(self, scene, out="scene.zip", root=None):
        result = subprocess.run([sys.executable, "-B", str(CLI), "--root", str(root or self.tmp),
                                 "--scene", scene, "--out", str(self.tmp / out)], check=False,
                                timeout=6, capture_output=True)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertEqual(report["schema"], "mossrail.scene-bundle/v1")
        self.assertEqual(result.returncode, 0 if report["ok"] else 1)
        return report

    def test_real_reproducible_bundle_and_receipt(self):
        scene = "fixtures/workshop/kiln.scene.json"
        report = self.run_tool(scene, "first.zip", ROOT)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report, self.run_tool(scene, "second.zip", ROOT))
        archive = (self.tmp / "first.zip").read_bytes()
        self.assertEqual(archive, (self.tmp / "second.zip").read_bytes())
        self.assertEqual(report["sha256"], hashlib.sha256(archive).hexdigest())
        self.assertEqual(report["bytes"], len(archive))
        with zipfile.ZipFile(self.tmp / "first.zip") as z:
            self.assertIsNone(z.testzip())
            meta = json.loads(z.read(bundle.MANIFEST))
            names = z.namelist()
            self.assertEqual(names, [bundle.MANIFEST] + sorted(n for n in names if n != bundle.MANIFEST))
            self.assertEqual(meta["scene"], scene)
            self.assertEqual(len(meta["files"]), report["files"])
            for row in meta["files"]:
                payload = z.read(row["path"])
                self.assertEqual(payload, (ROOT / row["path"]).read_bytes())
                self.assertEqual(len(payload), row["bytes"])
                self.assertEqual(hashlib.sha256(payload).hexdigest(), row["sha256"])
                self.assertEqual(z.getinfo(row["path"]).date_time, (1980, 1, 1, 0, 0, 0))

    def test_no_overwrite_and_no_partial_on_missing_asset(self):
        self.write("test.json", {"version": 1, "ticks": 1})
        out = self.tmp / "scene.zip"
        out.write_bytes(b"keep me")
        report = self.run_tool("test.json")
        self.assertEqual(report["error"]["code"], "MR_BUNDLE_EXISTS")
        self.assertEqual(out.read_bytes(), b"keep me")
        self.write("test.json", {"version": 1, "ticks": 1, "layers": [{"asset": "missing.json"}]})
        report = self.run_tool("test.json", "uncreated.zip")
        self.assertEqual(report["error"]["code"], "MR_BUNDLE_AUDIT")
        self.assertEqual(report["error"]["findings"][0]["code"], "MR_DEP_MISSING")
        self.assertFalse((self.tmp / "uncreated.zip").exists())
        self.assertFalse(list(self.tmp.glob(".mossrail-bundle-*")))

    def test_replay_refuses_incomplete_closure(self):
        self.write("test.json", {"version": 1, "ticks": 3, "replay": {"project": "play"}})
        self.write("play/project.json", {"version": 1})
        report = self.run_tool("test.json")
        self.assertEqual(report["error"]["code"], "MR_BUNDLE_UNSUPPORTED")
        self.assertFalse((self.tmp / "scene.zip").exists())

    def test_same_size_mutation_between_passes(self):
        stage = self.write("test.json", {"version": 1, "ticks": 1})
        with bundle.project_root(self.tmp) as fd:
            description = bundle.manifest(fd, "test.json", "scene")
            stage.write_bytes(stage.read_bytes().replace(b"ticks\": 1", b"ticks\": 2"))
            with self.assertRaises(bundle.InventoryError) as ctx:
                bundle.archive_to(fd, fd, "scene.zip", description)
            self.assertEqual(ctx.exception.code, "MR_BUNDLE_CHANGED")
        self.assertFalse((self.tmp / "scene.zip").exists())
        self.assertFalse(list(self.tmp.glob(".mossrail-bundle-*")))

    def test_output_link_is_never_replaced_or_followed(self):
        self.write("test.json", {"version": 1, "ticks": 1})
        (self.tmp / "scene.zip").symlink_to("would-not-exist.zip")
        report = self.run_tool("test.json")
        self.assertEqual(report["error"]["code"], "MR_BUNDLE_EXISTS")
        self.assertFalse((self.tmp / "would-not-exist.zip").exists())


if __name__ == "__main__":
    unittest.main()
