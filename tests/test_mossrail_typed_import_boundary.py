#!/usr/bin/env python3
"""Exercise four typed, inert audit inputs through the actual CLI."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))


PNG = (b"\x89PNG\r\n\x1a\n" +
       chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) +
       chunk(b"IDAT", zlib.compress(b"\0\x7f")) + chunk(b"IEND", b""))
ITEMS = {
    "x.md": ("text", b"inert-marker-text"),
    "x.json": ("json", b'{"sample":"inert-marker-json"}'),
    "x.png": ("png", PNG),
    "x.html": ("web-package", b"<!doctype html><p>inert-marker-html</p>"),
}


class TypedImport(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="mossrail-typed-audit-")
        self.addCleanup(t.cleanup)
        self.workspace = Path(t.name)

    def call(self, items):
        plan = []
        for name, (kind, raw) in items.items():
            (self.workspace/name).write_bytes(raw)
            plan.append({"op": "import-audit", "kind": kind, "path": name})
        (self.workspace/"plan.json").write_text(json.dumps({
            "schema": "mossrail.context-plan/v1", "operations": plan,
        }))
        before = {f.name: f.read_bytes() for f in self.workspace.iterdir()}
        result = subprocess.run(
            [str(ROOT/"mossrail"), "--workspace", str(self.workspace), "context",
             "gather", "--plan", "plan.json"],
            capture_output=True, timeout=10,
        )
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.workspace.iterdir()})
        return result

    def test_four_formats(self):
        response = self.call(ITEMS)
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(response.stderr, b"")
        self.assertNotIn(b"inert-marker", response.stdout)
        rows = {r["path"]:r for r in json.loads(response.stdout)["results"]}
        self.assertEqual(rows.keys(), ITEMS.keys())
        for name, (kind, raw) in ITEMS.items():
            self.assertEqual((rows[name]["kind"], rows[name]["authority"], rows[name]["execution"],
                              rows[name]["bytes"], rows[name]["sha256"]),
                             (kind, "none", "none", len(raw), hashlib.sha256(raw).hexdigest()))
        self.assertEqual(rows["x.png"]["summary"]["width"], 1)
        self.assertEqual(rows["x.html"]["summary"]["validation"], "format-marker-only")

    def test_bad_container_and_depth(self):
        for name, kind, raw in (
            ("a.png","png",PNG[:-1]+bytes([PNG[-1]^1])),
            ("a.html","web-package",b"<p>inert-marker-html</p>"),
            ("a.json","json",b"["*49+b'"inert-marker-json"'+b"]"*49),
            ("a.md","text",b"inert-marker-text\xff"),
        ):
            with self.subTest(kind=kind):
                response = self.call({name: (kind, raw)})
                self.assertNotEqual(response.returncode, 0)
                self.assertEqual(response.stdout, b"")
                self.assertNotIn(b"inert-marker", response.stderr)
                self.assertEqual(json.loads(response.stderr)["diagnostics"][0]["code"],
                                 "MR_CONTEXT_IMPORT")


if __name__ == "__main__":
    unittest.main()
