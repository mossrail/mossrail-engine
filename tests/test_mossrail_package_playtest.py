"""Pinned local HTML rebuild and exclusive output for the playtest package."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/portable_runtime"))
import package_playtest as subject


class PackagePlaytest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.base = root / "base"
        self.base.mkdir()
        self.out = root / "playtest.html"
        self.installed = root / "installed"
        self.installed.mkdir()
        for name in ("player.html", "player.js"):
            (self.installed / name).write_bytes((subject.HERE / name).read_bytes())
        for name in subject.MODULES:
            (self.installed / name).write_text("/* installed:" + name + " */")
        patcher = patch.object(subject, "HERE", self.installed)
        patcher.start()
        self.addCleanup(patcher.stop)
        wasm = b"\x00asm\x01\x00\x00\x00"
        self.original = (b'<p>Wrapper not republished.</p><script id="oficina-wasm" '
                         b'type="application/octet-stream">' + base64.b64encode(wasm) + b'</script>')
        self.wasm_sha = hashlib.sha256(wasm).hexdigest()
        self.source = self.base / "index.html"
        self.source.write_bytes(self.original)
        self.identity = self.base / "IDENTIDADE.json"
        self.identity.write_text(json.dumps({"index_sha256": hashlib.sha256(self.original).hexdigest(),
                                             "wasm_sha256": self.wasm_sha, "seed": 42}))

    def test_installed_scripts_before_player_and_exact_wasm(self):
        report = subject.package(self.base, self.out)
        content = self.out.read_text()
        self.assertEqual(report, {"ok": True, "index_sha256": hashlib.sha256(self.out.read_bytes()).hexdigest(),
                                  "wasm_sha256": self.wasm_sha})
        self.assertNotIn("Wrapper not republished", content)
        self.assertIn("default-src 'none'", content)
        self.assertIn('name="mossrail-seed" content="42"', content)
        order = [content.index("installed:" + name) for name in subject.MODULES]
        self.assertEqual(order, sorted(order))
        self.assertLess(order[-1], content.index("async function boot"))
        with self.assertRaises(FileExistsError):
            subject.package(self.base, self.out)
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual(self.out.read_text(), content)

    def test_tamper_and_script_marker_fail_before_output(self):
        self.source.write_bytes(self.original + b"<!-- changed -->")
        with self.assertRaisesRegex(ValueError, "hash"):
            subject.package(self.base, self.out)
        self.assertFalse(self.out.exists())
        self.source.write_bytes(self.original)
        (self.installed / subject.MODULES[0]).write_text("/* </ScRiPt accident */")
        with self.assertRaisesRegex(ValueError, "closing script"):
            subject.package(self.base, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
