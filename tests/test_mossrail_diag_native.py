#!/usr/bin/env python3
"""Adapters exercised on real benign native failures and withheld raw text."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_diag_native import MAX_BYTES, convert
from mossrail_document import Fault


class NativeDiagnostics(unittest.TestCase):
    def run_bad(self, *args):
        result = subprocess.run([ENGINE, *args], capture_output=True, text=True, timeout=15)
        self.assertNotEqual(result.returncode, 0, result)
        self.assertTrue(result.stderr)
        return result.stderr

    def normalized(self, domain, stderr, reason):
        result = convert(domain, stderr)
        self.assertEqual(result["code"], "MR_DIAG_" + domain.upper())
        self.assertEqual(result["cause"]["code_origin"], "adapter")
        self.assertEqual(result["cause"]["sha256"], hashlib.sha256(stderr.encode("utf-8")).hexdigest())
        self.assertEqual(result["message"], reason)
        self.assertEqual(result["severity"], "error")
        self.assertTrue(result["suggested_actions"])
        self.assertTrue(all((ROOT / path).is_file() for path in result["documentation"]))
        return result

    def test_native_asset_physics_and_renderer_stderr(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-native-diag-") as temp:
            tmp = Path(temp)
            spec = tmp/"spec.json"
            spec.write_text("{}")
            image = tmp/"input.png"
            image.write_bytes(b"ordinary text")
            output = tmp/"no-output"
            asset = self.run_bad("asset", "import", "--in", image, "--spec", spec, "--out", output, "--json")
            physics = self.run_bad("physics-query", spec)
            render = self.run_bad("scene-visual", "render", spec, "--out", output)
            a = self.normalized("assets", asset, "invalid PNG signature")
            self.normalized("physics", physics, "key 'colliders' not found")
            self.normalized("rendering", render, "Expected scene graph version 1")
            self.assertIn(str(image), asset)
            self.assertNotIn(str(image), json.dumps(a))
            self.assertFalse(output.exists())

    def test_native_audio_reports_channel_line_not_the_untrusted_token_or_path(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-native-diag-audio-") as temp:
            root = Path(temp)
            project = shutil.copytree(ROOT/"demos/portable/ronda-neon", root/"project")
            song = project/"music/pulse1.mml"
            token = "ZEBRA_PRIVATE_AUDIO_MARKER"
            song.write_text(token)
            stderr = self.run_bad("--project", project, "--frames", "1", "--out", root/"never")
            result = self.normalized("audio", stderr, "unknown MML token")
            self.assertEqual(result["location"], {"channel":1,"line":1})
            self.assertIn(token, stderr)
            self.assertNotIn(token, json.dumps(result))
            self.assertNotIn(str(song), json.dumps(result))

    def test_explicit_code_and_severity_are_observed_and_no_raw_record_is_echoed(self):
        raw = '\x1b[31m[MR_RUNTIME_TEST] /home/owner/private\x1b[0m TOKEN=example-secret'
        row = convert("runtime", raw)
        self.assertEqual(row["code"], "MR_RUNTIME_TEST")
        self.assertEqual(row["cause"]["code_origin"], "reported")
        for private in ("example-secret", "/home/owner/private", "TOKEN", "\x1b[31m"):
            self.assertNotIn(private, json.dumps(row))
        nested = {"diagnostics":[{"code":"MR_SCENE_TEST","severity":"warning","pointer":"/nodes",
                                  "message":"Bearer private-example"}]}
        result = convert("rendering", json.dumps(nested))
        self.assertEqual((result["code"], result["severity"], result["location"]),
                         ("MR_SCENE_TEST", "warning", {"pointer":"/nodes"}))
        self.assertNotIn("private-example", json.dumps(result))
        self.assertEqual(convert("runtime", "note includes MR_RUNTIME_TEST")["code"], "MR_DIAG_RUNTIME")

    def test_invalid_domain_or_length_rejected(self):
        for args in (("compiler", "note"), ("runtime", ""), ("runtime", "é"*MAX_BYTES),
                     ("runtime", "\ud800")):
            with self.assertRaises(Fault):
                convert(*args)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
