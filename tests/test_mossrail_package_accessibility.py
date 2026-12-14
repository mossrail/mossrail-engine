"""Pin checks, exclusive output and inert user text in accessibility packaging."""
import base64
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/portable_runtime"))
import package_accessibility as subject


class PackageAccessibility(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / "base"
        self.base.mkdir()
        self.out = self.root / "new.html"
        self.trusted = self.root / "installed"
        self.trusted.mkdir()
        for name in ("player.html", "player.js"):
            (self.trusted / name).write_bytes((subject.HERE / name).read_bytes())
        for name in subject.MODULES:
            (self.trusted / name).write_text("/* installed:" + name + " */")
        patcher = patch.object(subject, "HERE", self.trusted)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Minimal empty WASM module, only used for the packaging contract.
        self.wasm = b"\x00asm\x01\x00\x00\x00"
        self.original = (b'<p>Untrusted wrapper is not republished.</p><script id="oficina-wasm" '
                         b'type="application/octet-stream">' + base64.b64encode(self.wasm) + b'</script>')
        (self.base / "index.html").write_bytes(self.original)
        self.manifest = {"index_sha256": subject.sha(self.original), "wasm_sha256": subject.sha(self.wasm), "seed": 42}
        self.write_identity()

    def write_identity(self):
        (self.base / "IDENTIDADE.json").write_text(json.dumps(self.manifest))

    def test_exclusive_pack_and_inert_transcript(self):
        source = self.root / "transcripts.json"
        source.write_text(json.dumps({"keeper": "Não exibimos </script> como código."}))
        report = subject.package(self.base, self.out, "<Demo>", transcripts=source)
        raw = self.out.read_bytes()
        self.assertEqual(report["index_sha256"], subject.sha(raw))
        self.assertEqual(report["wasm_sha256"], subject.sha(self.wasm))
        self.assertEqual(report["transcripts_sha256"], subject.sha(source.read_bytes()))
        markup = raw.decode()
        self.assertIn("<title>&lt;Demo&gt;</title>", markup)
        self.assertIn('name="mossrail-seed" content="42"', markup)
        self.assertNotIn("Untrusted wrapper", markup)
        self.assertNotIn("</script> como código", markup)
        self.assertIn(r"\u003c/script>", markup)
        order = [markup.index("installed:" + name) for name in subject.MODULES]
        self.assertEqual(order, sorted(order))
        self.assertLess(markup.index("MossrailA11yTranscripts"), order[-1])
        self.assertLess(order[-1], markup.index("async function boot"))
        self.assertEqual((self.base / "index.html").read_bytes(), self.original)
        with self.assertRaises(FileExistsError):
            subject.package(self.base, self.out)
        self.assertEqual(self.out.read_bytes(), raw)

    def test_fails_closed_before_any_output(self):
        for key in ("index_sha256", "wasm_sha256"):
            old, self.manifest[key] = self.manifest[key], "0" * 64
            self.write_identity()
            with self.assertRaises(ValueError):
                subject.package(self.base, self.out)
            self.assertFalse(self.out.exists())
            self.manifest[key] = old
            self.write_identity()
        source = self.root / "bad-transcript.json"
        source.write_text(json.dumps({"keeper": "two\nlines"}))
        with self.assertRaises(ValueError):
            subject.package(self.base, self.out, transcripts=source)
        self.assertFalse(self.out.exists())
        (self.trusted / subject.MODULES[-1]).write_text("/* unexpected </ScRiPt marker */")
        with self.assertRaises(ValueError):
            subject.package(self.base, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
