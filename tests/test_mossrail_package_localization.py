"""Pinned packaging of reviewed, bounded, local-only translations and media."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/portable_runtime"))
import package_localization as subject


class PackageLocalization(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / "base"
        self.base.mkdir()
        self.out = self.root / "new.html"
        self.source = self.root / "catalog.json"
        self.media = self.root / "media"
        self.media.mkdir()
        trusted = self.root / "tools/portable_runtime"
        trusted.mkdir(parents=True)
        (trusted.parent / "game-systems-web-runtime.js").write_text("// trusted locale runtime")
        for name in ("player.html", "player.js"):
            (trusted / name).write_bytes((subject.HERE / name).read_bytes())
        for name in subject.MODULES:
            (trusted / name).write_text("/* installed:" + name + " */")
        patcher = patch.object(subject, "HERE", trusted)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.wasm = b"\x00asm\x01\x00\x00\x00"
        self.original = (b'<p>untrusted input wrapper</p><script id="oficina-wasm" '
                         b'type="application/octet-stream">' + base64.b64encode(self.wasm) + b'</script>')
        (self.base / "index.html").write_bytes(self.original)
        (self.base / "IDENTIDADE.json").write_text(json.dumps({"index_sha256": subject.sha(self.original),
                                                               "wasm_sha256": subject.sha(self.wasm)}))
        raw = BytesIO()
        with wave.open(raw, "wb") as output:
            output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            output.writeframes(b"\x00" * 24)
        self.wav = raw.getvalue()
        (self.media / "phrase.wav").write_bytes(self.wav)
        (self.media / "unreferenced.wav").write_bytes(self.wav)
        self.doc = {"version": 1, "fallback": "en", "locales": {
            "en": {"label": "Literal </script> note", "count": {"one": "{count}", "other": "{count}"}},
            "ar": {"label": "اختبار"}}, "assets": {"ar": {"voice": "phrase.wav"}}}
        self.write_catalog()

    def write_catalog(self):
        self.source.write_text(json.dumps(self.doc), encoding="utf-8")

    def package(self):
        return subject.package(self.base, self.source, self.media, self.out)

    def test_exact_wasm_and_referenced_media(self):
        report = self.package()
        self.assertTrue(report["ok"])
        self.assertEqual(report["wasm_sha256"], subject.sha(self.wasm))
        self.assertEqual(report["catalog_sha256"], subject.sha(self.source.read_bytes()))
        self.assertEqual(report["media"], {"phrase.wav": subject.sha(self.wav)})
        self.assertEqual(report["media_bytes"], len(self.wav))
        html = self.out.read_text()
        self.assertNotIn("Literal </script>", html)
        self.assertNotIn("untrusted input wrapper", html)
        self.assertNotIn("unreferenced.wav", html)
        self.assertIn(r"\u003c/script>", html)
        self.assertLess(html.index("MossrailLocalizationData"), html.index("localization-media.js"))
        self.assertLess(html.index("localization-boot.js"), html.index("async function boot"))
        self.assertEqual((self.base / "index.html").read_bytes(), self.original)
        with self.assertRaises(FileExistsError):
            self.package()

    def test_format_path_and_pin_fail_before_output(self):
        pcm = self.media / "phrase.wav"
        pcm.write_bytes(b"arbitrary non-audio data")
        with self.assertRaises(ValueError):
            self.package()
        pcm.unlink()
        pcm.symlink_to(self.media / "unreferenced.wav")
        with self.assertRaises((OSError, subject.InventoryError)):
            self.package()
        self.doc["assets"]["ar"]["voice"] = "../phrase.wav"
        self.write_catalog()
        with self.assertRaises((ValueError, subject.InventoryError)):
            self.package()
        (self.base / "index.html").write_bytes(self.original + b"<!-- altered -->")
        with self.assertRaisesRegex(ValueError, "hash"):
            self.package()
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
