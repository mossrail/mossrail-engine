"""End-to-end validation and no-replace extraction gates for Mossrail scene bundles."""
import hashlib
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))
from scene_bundle import MANIFEST, VERSION, encode, entry

CLI = [sys.executable, "-B", str(TOOLS / "scene_bundle_verify.py")]


class VerifyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.path = self.tmp / "archive.zip"
        self.extracted = self.tmp / "release"

    def make_fixture(self, members=None, change=None, flags=None):
        members = members or [("scene.json", b'{"version":1,"ticks":1}')]
        spec = {"schema": VERSION, "scene": "scene.json", "kind": "scene", "files": [
            {"path": name, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
            for name, payload in members]}
        if change:
            change(spec)
        with zipfile.ZipFile(self.path, "w", allowZip64=False) as z:
            z.writestr(entry(MANIFEST), encode(spec))
            for name, payload in members:
                target = entry(name)
                if flags:
                    flags(target)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr(target, payload)

    def run_tool(self, extract=False):
        args = CLI + ["--in", str(self.path)]
        if extract:
            args += ["--extract", str(self.extracted)]
        done = subprocess.run(args, capture_output=True, timeout=6, check=False)
        self.assertEqual(done.stderr, b"")
        out = json.loads(done.stdout)
        self.assertEqual(done.returncode, 0 if out["ok"] else 1)
        return out

    def test_real_bundle_verifies_and_extracts(self):
        subprocess.run([sys.executable, "-B", str(TOOLS / "scene_bundle.py"), "--root", str(ROOT),
                        "--scene", "fixtures/workshop/kiln.scene.json", "--out", str(self.path)],
                       capture_output=True, timeout=6, check=True)
        self.assertTrue(self.run_tool()["ok"])
        self.assertFalse(self.extracted.exists())
        report = self.run_tool(extract=True)
        self.assertTrue(report["ok"], report)
        self.assertTrue(report["extracted"])
        self.assertEqual(report["files"], 20)
        with zipfile.ZipFile(self.path) as z:
            for name in z.namelist():
                self.assertEqual((self.extracted / name).read_bytes(), z.read(name))
        self.assertFalse(list(self.tmp.glob(".mossrail-unpack-*")))

    def test_sha_failure_never_promotes_directory(self):
        self.make_fixture(change=lambda d: d["files"][0].update(sha256="0" * 64))
        report = self.run_tool(extract=True)
        self.assertEqual(report["error"]["code"], "MR_BUNDLE_DIGEST")
        self.assertFalse(self.extracted.exists())
        self.assertFalse(list(self.tmp.glob(".mossrail-unpack-*")))

    def test_names_duplicates_and_directory_conflicts(self):
        for paths, code in (
            (["../escape", "scene.json"], "MR_ASSET_PATH"),
            (["/absolute", "scene.json"], "MR_ASSET_PATH"),
            (["scene.json", "scene.json"], "MR_BUNDLE_CONFLICT"),
            (["A/a", "a/b", "scene.json"], "MR_BUNDLE_CONFLICT"),
            (["a", "a/b", "scene.json"], "MR_BUNDLE_CONFLICT"),
        ):
            with self.subTest(paths=paths):
                self.make_fixture([(name, b"test") for name in paths])
                self.assertEqual(self.run_tool(extract=True)["error"]["code"], code)
                self.assertFalse(self.extracted.exists())

    def test_link_and_compression_are_refused(self):
        for modifier in (
            lambda x: setattr(x, "external_attr", (stat.S_IFLNK | 0o777) << 16),
            lambda x: setattr(x, "compress_type", zipfile.ZIP_DEFLATED),
        ):
            self.make_fixture(flags=modifier)
            self.assertEqual(self.run_tool()["error"]["code"], "MR_BUNDLE_FORMAT")

    def test_unlisted_member_and_invalid_zip_directory(self):
        self.make_fixture(change=lambda d: d["files"].clear())
        self.assertEqual(self.run_tool()["error"]["code"], "MR_BUNDLE_MANIFEST")
        self.make_fixture()
        raw = bytearray(self.path.read_bytes())
        struct.pack_into("<HH", raw, len(raw) - 22 + 8, 65535, 65535)
        self.path.write_bytes(raw)
        self.assertEqual(self.run_tool()["error"]["code"], "MR_BUNDLE_LIMIT")

    def test_existing_directory_file_or_link_remain(self):
        self.make_fixture()
        self.extracted.mkdir()
        self.assertEqual(self.run_tool(extract=True)["error"]["code"], "MR_BUNDLE_EXISTS")
        self.assertTrue(self.extracted.is_dir())
        self.extracted.rmdir()
        self.extracted.write_text("keep me")
        self.assertEqual(self.run_tool(extract=True)["error"]["code"], "MR_BUNDLE_EXISTS")
        self.assertEqual(self.extracted.read_text(), "keep me")
        self.extracted.unlink()
        self.extracted.symlink_to("never-created")
        self.assertEqual(self.run_tool(extract=True)["error"]["code"], "MR_BUNDLE_EXISTS")
        self.assertFalse((self.tmp / "never-created").exists())


if __name__ == "__main__":
    unittest.main()
