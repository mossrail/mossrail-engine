#!/usr/bin/env python3
"""Use the real portable visual-script packager without using wrapper code."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "tools/portable_runtime/package_visual_script.py"
DEFAULT_PORTABLE = ROOT.parent / "runtime06-web"
PORTABLE_OVERRIDE = os.environ.get("PORTABLE_BUILD")
TAG = re.compile(rb'<script id="oficina-wasm" type="application/octet-stream">([a-zA-Z0-9+/=]+)</script>')
MARKER = b"mossrail-import-boundary-only-in-foreign-wrapper"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load_fixture():
    selected = Path(PORTABLE_OVERRIDE).resolve() if PORTABLE_OVERRIDE is not None else DEFAULT_PORTABLE
    if PORTABLE_OVERRIDE is not None or selected.is_dir():
        return (selected / "index.html").read_bytes(), json.loads((selected / "IDENTIDADE.json").read_bytes())
    # Packaging-only fallback for a clean source checkout. This is a valid
    # empty WASM module, not a playable native-parity fixture or a portal.
    guest = b"\x00asm\x01\x00\x00\x00"
    wrapper = (b'<!doctype html><html><head><title>Local fixture</title></head><body>'
               b'<script id="oficina-wasm" type="application/octet-stream">' + base64.b64encode(guest) +
               b'</script></body></html>')
    return wrapper, {"index_sha256": sha(wrapper), "wasm_sha256": sha(guest)}


class PortableVisualScriptBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wrapper, cls.identity = load_fixture()
        matches = TAG.findall(cls.wrapper)
        if len(matches) != 1:
            raise AssertionError("Expected a local portable fixture with exactly one WASM payload.")
        cls.encoded = matches[0]
        cls.guest = base64.b64decode(cls.encoded, validate=True)
        if sha(cls.wrapper) != cls.identity["index_sha256"] or sha(cls.guest) != cls.identity["wasm_sha256"]:
            raise AssertionError("The local source portable fixture no longer matches its identity.")

    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="mossrail-web-import-boundary-")
        self.addCleanup(holder.cleanup)
        self.home = Path(holder.name)
        self.package = self.home / "source"
        self.package.mkdir()

    def provision(self, wrapper, *, index_pin=None, wasm_pin=None):
        (self.package / "index.html").write_bytes(wrapper)
        (self.package / "IDENTIDADE.json").write_text(json.dumps({
            **self.identity,
            "index_sha256": sha(wrapper) if index_pin is None else index_pin,
            "wasm_sha256": sha(self.guest) if wasm_pin is None else wasm_pin,
        }), encoding="utf-8")

    def pack(self, out):
        return subprocess.run(
            [sys.executable, str(ENTRY), str(self.package), "--out", str(out)],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )

    def verify_build(self, proc, output):
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        receipt = json.loads(proc.stdout)
        self.assertIs(receipt["ok"], True)
        self.assertRegex(receipt["graph_revision"], r"^[0-9a-f]{64}$")
        self.assertEqual(receipt["wasm_sha256"], sha(self.guest))
        packaged = output.read_bytes()
        self.assertEqual(receipt["index_sha256"], sha(packaged))
        self.assertEqual(TAG.findall(packaged), [self.encoded])
        self.assertIn(b'id="portable-visual-script-status"', packaged)
        return packaged, receipt

    def test_pinned_input_wrapper_is_not_part_of_the_generated_player(self):
        self.provision(self.wrapper)
        baseline = self.home / "baseline.html"
        expected, baseline_receipt = self.verify_build(self.pack(baseline), baseline)
        insertion = (b'<aside data-import-boundary="true">' + MARKER + b'</aside>'
                     b'<script type="text/plain">' + MARKER + b'</script>'
                     b'<!-- ' + MARKER + b' -->')
        self.assertIn(b"</body>", self.wrapper)
        wrapped = self.wrapper.replace(b"</body>", insertion + b"</body>", 1)
        self.assertNotEqual(sha(wrapped), self.identity["index_sha256"])
        self.provision(wrapped)
        output = self.home / "decorated.html"
        generated, reported = self.verify_build(self.pack(output), output)
        self.assertEqual(generated, expected)
        self.assertEqual(reported, baseline_receipt)
        self.assertNotIn(MARKER, generated)
        self.assertNotIn(b"data-import-boundary", generated)

    def test_rejected_input_does_not_replace_or_create_an_output_file(self):
        cases = (
            ("wrapper pin", self.wrapper + b"\n<!-- changed local wrapper -->",
             self.identity["index_sha256"], None, "index.html hash does not match"),
            ("guest pin", self.wrapper, None, "0" * 64, "WASM does not match portable identity"),
            ("ambiguous guest field", self.wrapper + TAG.search(self.wrapper).group(),
             None, None, "Missing or ambiguous portable WASM script"),
        )
        output = self.home / "existing.html"
        existing = b"already exists and cannot be changed\n"
        output.write_bytes(existing)
        before = output.stat()
        for case, content, index_pin, wasm_pin, expected_error in cases:
            with self.subTest(case=case):
                self.provision(content, index_pin=index_pin, wasm_pin=wasm_pin)
                mismatch = self.pack(output)
                self.assertEqual(mismatch.returncode, 2)
                self.assertEqual(mismatch.stdout, "")
                self.assertIn(expected_error, mismatch.stderr)
                self.assertEqual(output.read_bytes(), existing)
                self.assertEqual((output.stat().st_ino, output.stat().st_mtime_ns),
                                 (before.st_ino, before.st_mtime_ns))
                missing = self.home / "never-created.html"
                mismatch = self.pack(missing)
                self.assertEqual(mismatch.returncode, 2)
                self.assertIn(expected_error, mismatch.stderr)
                self.assertEqual(mismatch.stdout, "")
                self.assertFalse(missing.exists())


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--portable-build")
    parsed, remaining = options.parse_known_args()
    if parsed.portable_build is not None:
        PORTABLE_OVERRIDE = parsed.portable_build
    unittest.main(argv=[sys.argv[0], *remaining])
