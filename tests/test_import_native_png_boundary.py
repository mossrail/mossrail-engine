#!/usr/bin/env python3
"""Exercise native PNG imports with temporary, inert fixtures and explicit outputs."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
PNG = b"\x89PNG\r\n\x1a\n"
PIXEL = b"\x11\x22\x33\xff"
MARKER = b"boundary-copper-4b300d"


def chunk(kind, value):
    body = kind + value
    return struct.pack(">I", len(value)) + body + struct.pack(">I", zlib.crc32(body))


def png(*metadata, width=1, data=None):
    return (PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", width, 1, 8, 6, 0, 0, 0)) +
            b"".join(metadata) + chunk(b"IDAT", zlib.compress(b"\x00" + PIXEL) if data is None else data) +
            chunk(b"IEND", b""))


class NativePNGBoundary(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-png-boundary-")))
        self.input = self.root / "fixture.png"
        self.spec = self.root / "spec.json"
        self.canary = self.root / "canary.txt"
        self.canary.write_bytes(b"leave this unrelated file alone\n")
        self.metadata = (chunk(b"tEXt", b"Output\x00canary.txt " + MARKER),
                         chunk(b"sRGB", b"\x00"))
        self.input.write_bytes(png(*self.metadata))

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*")}

    def import_png(self, output, *, mode=None):
        spec = {"version":2,"id":"fixture"} if mode == "--faithful" else {
            "version":1, "id":"fixture", "palette":["#112233"],
            "frames":[{"id":"idle", "rect":[0,0,1,1], "pivot":[0,0], "duration":1}],
        }
        self.spec.write_text(json.dumps(spec), encoding="utf-8")
        before = self.snapshot()
        command = [ENGINE, "asset", "import", "--in", self.input, "--spec", self.spec,
                   "--out", output, "--json", *([] if mode is None else [mode])]
        proc = subprocess.run(command, cwd=self.root, capture_output=True, timeout=10)
        after = self.snapshot()
        self.assertEqual({name:after.get(name) for name in before}, before)
        self.assertNotIn(MARKER, proc.stdout + proc.stderr)
        return proc, set(after) - set(before)

    def test_indexed_import_ignores_text_metadata_and_writes_only_selected_file(self):
        output = self.root / "selected.json"
        result, created = self.import_png(output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(created, {output.name})
        self.assertTrue(json.loads(result.stdout)["lossless"])
        asset = json.loads(output.read_bytes())
        self.assertEqual(asset["size"], [1, 1])
        self.assertEqual(asset["dependencies"][0]["sha256"],
                         hashlib.sha256(self.input.read_bytes()).hexdigest())
        self.assertNotIn(MARKER, output.read_bytes())

    def test_faithful_metadata_is_observed_as_digest_and_archived_not_interpreted(self):
        output = self.root / "selected-bundle"
        result, created = self.import_png(output, mode="--faithful")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        digest = hashlib.sha256(self.input.read_bytes()).hexdigest()
        archive = digest + ".png"
        self.assertEqual(report["original_sha256"], digest)
        self.assertEqual(report["original"], archive)
        self.assertEqual(report["visible_rgba_values"], 1)
        self.assertEqual(report["color"]["source_chunks"],
                         [{"kind":"sRGB","length":1,"sha256":hashlib.sha256(b"\x00").hexdigest()}])
        self.assertEqual(created, {output.name, *(f"{output.name}/{name}"
                                                 for name in ("asset.json", "manifest.json", archive))})
        self.assertEqual((output / archive).read_bytes(), self.input.read_bytes())
        for name in ("asset.json", "manifest.json"):
            self.assertNotIn(MARKER, (output / name).read_bytes())

    def test_bounded_invalid_pngs_leave_no_selected_file_or_bundle(self):
        valid = png(*self.metadata)
        wrong_crc = valid[:-1] + bytes([valid[-1] ^ 1])
        for raw, message in (
            (b"ordinary non-image data", "invalid PNG signature"),
            (valid[:-4], "incomplete PNG"),
            (wrong_crc, "invalid PNG CRC"),
            (png(width=16385), "invalid PNG header"),
            (png(data=zlib.compress(b"\x00")), "invalid PNG compressed data"),
        ):
            for mode in (None, "--faithful"):
                with self.subTest(message=message, mode=mode):
                    self.input.write_bytes(raw)
                    result, created = self.import_png(self.root / "must-not-exist", mode=mode)
                    self.assertEqual(result.returncode, 1, result)
                    self.assertEqual(result.stdout, b"")
                    self.assertIn(message, json.loads(result.stderr)["diagnostics"][0]["message"])
                    self.assertFalse(created)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
