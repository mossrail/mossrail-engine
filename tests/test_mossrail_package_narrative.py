"""Narrative package: exact WASM pins, reviewed voice and fallback coverage."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/portable_runtime"))
import package_narrative as subject
import test_mossrail_package_localization as fixtures


class NarrativePackage(unittest.TestCase):
    setUp = fixtures.PackageLocalization.setUp
    write_catalog = fixtures.PackageLocalization.write_catalog

    def stage(self):
        doc = {"version": 1, "initial_locale": "en", "catalog": self.doc,
               "starts": ["main"], "hooks": [],
               "quest": {"version": 1, "id": "demo", "revision": 1, "quests": [
                   {"id": "main", "title": "label", "kind": "main", "start": "step",
                    "codex": "label", "stages": [{"id": "step", "title": "label", "objectives": [
                        {"id": "goal", "text": "label", "event": "goal"}], "next": [{"to": None}]}]}],
                   "dialogues": [{"id": "keeper", "start": "line", "nodes": [
                       {"id": "line", "text": "label", "subtitle": "label", "speaker": "label",
                        "voice": "voice", "choices": [{"id": "ok", "text": "label", "to": None}]}]}]}}
        folder = self.media.parent
        installed = folder / "narrative/portable_runtime"
        installed.mkdir(parents=True, exist_ok=True)
        for name in ("quest-web-runtime.js", "game-systems-web-runtime.js"):
            (installed.parent / name).write_bytes((subject.HERE.parent / name).read_bytes())
        for name in subject.MODULES:
            if name == "narrative-session.js":
                (installed / name).write_bytes((subject.HERE / name).read_bytes())
            else:
                (installed / name).write_text("/* trusted:" + name + " */")
        for name in ("player.html", "player.js"):
            (installed / name).write_bytes((subject.HERE / name).read_bytes())
        return doc, installed

    def test_local_voice_and_safe_bootstrap(self):
        doc, installed = self.stage()
        self.source.write_text(json.dumps(doc))
        with patch.object(subject, "HERE", installed):
            proof = subject.package(self.base, self.source, self.media, self.out)
            self.assertEqual(proof["wasm_sha256"], subject.sha(self.wasm))
            self.assertEqual(proof["profile_sha256"], subject.sha(self.source.read_bytes()))
            self.assertEqual(proof["media_count"], 1)
            self.assertEqual(proof["media"], {"phrase.wav": subject.sha(self.wav)})
            text = self.out.read_text()
            self.assertNotIn("Literal </script>", text)
            self.assertIn(r"\u003c/script>", text)
            self.assertIn("media-src data: blob:", text)
            self.assertLess(text.index("MossrailNarrativeData"), text.index("trusted:narrative-boot.js"))
            self.assertLess(text.index("trusted:narrative-boot.js"), text.index("async function boot"))
            with self.assertRaises(FileExistsError):
                subject.package(self.base, self.source, self.media, self.out)
        self.assertEqual((self.base / "index.html").read_bytes(), self.original)

    def test_runtime_rejects_unknown_start_before_output(self):
        doc, installed = self.stage()
        doc["starts"] = ["private-unreviewed-choice"]
        self.source.write_text(json.dumps(doc))
        with patch.object(subject, "HERE", installed):
            with self.assertRaisesRegex(ValueError, "runtime rejected") as error:
                subject.package(self.base, self.source, self.media, self.out)
        self.assertNotIn("private-unreviewed-choice", str(error.exception))
        self.assertFalse(self.out.exists())

    def test_missing_fallback_or_non_voice_media_fails(self):
        doc, installed = self.stage()
        with patch.object(subject, "HERE", installed):
            doc["quest"]["dialogues"][0]["nodes"][0]["subtitle"] = "missing"
            self.source.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "fallback"):
                subject.package(self.base, self.source, self.media, self.out)
            self.assertFalse(self.out.exists())
            doc["quest"]["dialogues"][0]["nodes"][0]["subtitle"] = "label"
            doc["catalog"]["assets"]["ar"]["voice"] = "not-voice.png"
            self.source.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "WAV"):
                subject.package(self.base, self.source, self.media, self.out)
            self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
