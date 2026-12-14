#!/usr/bin/env python3
"""Defensive quarantine tests with benign temporary data; no external actions."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from mossrail_document import Fault
from mossrail_governance_import import run


class Quarantine(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mossrail-governance-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_shapes_no_content(self):
        docs = {"s.json": (b'{"internal-field":["ordinary-value",42]}', "json"),
                "n.md": (b"Example heading\nhttps://example.invalid/inert-reference\n", "text"),
                "a.csv": (b'title,description\r\n"notes","line 1\nline 2"\r\n', "csv")}
        entries = []
        for filename, (raw, kind) in docs.items():
            (self.root / filename).write_bytes(raw)
            entries.append({"path": filename, "kind": kind, "sha256": sha256(raw).hexdigest()})
        report = run(self.root, {"files": entries})
        self.assertEqual(report["quarantine"], "logical-read-only")
        self.assertEqual([report[k] for k in ("authority", "execution", "network")], ["none"] * 3)
        a, b, c = report["files"]
        self.assertEqual(a["summary"], {"root_type": "object", "container_depth": 2, "values": 4})
        self.assertEqual(b["summary"]["line_count"], 2)
        self.assertEqual(c["summary"]["rows"], 2)
        self.assertEqual(c["summary"]["columns"], 2)
        serialized = json.dumps(report)
        for token in ("ordinary-value", "internal-field", "inert-reference", "line 1", "description"):
            self.assertNotIn(token, serialized)
        for filename, (raw, _) in docs.items():
            self.assertEqual((self.root / filename).read_bytes(), raw)
        self.assertEqual(set(p.name for p in self.root.iterdir()), set(docs))

    def assert_refused(self, path, kind, code, **extra):
        with self.assertRaises(Fault) as result:
            run(self.root, {"files": [{"path": path, "kind": kind, **extra}]})
        self.assertEqual(result.exception.data["code"], code)

    def test_format_extensions_duplicates_and_pin(self):
        (self.root / "sample.json").write_text('{"color":1,"color":2}')
        self.assert_refused("sample.json", "text", "MR_GOV_IMPORT_SCHEMA")
        self.assert_refused("sample.json", "json", "MR_GOV_IMPORT_FORMAT")
        self.assert_refused("sample.json", "json", "MR_GOV_IMPORT_PIN", sha256="0" * 64)
        (self.root / "sample.csv").write_text("one,two\r\nthree\r\n")
        self.assert_refused("sample.csv", "csv", "MR_GOV_IMPORT_FORMAT")
        row = {"path": "sample.csv", "kind": "csv"}
        with self.assertRaises(Fault) as result:
            run(self.root, {"files": [row, row]})
        self.assertEqual(result.exception.data["code"], "MR_GOV_IMPORT_SCHEMA")

    def test_read_scope_and_limits(self):
        (self.root / "valid.txt").write_text("A benign fixture.")
        (self.root / "shortcut.txt").symlink_to("valid.txt")
        self.assert_refused("shortcut.txt", "text", "MR_GOV_IMPORT_READ")
        self.assert_refused("../valid.txt", "text", "MR_PATH")
        (self.root / "large.txt").write_bytes(b"a" * ((256 * 1024) + 1))
        self.assert_refused("large.txt", "text", "MR_GOV_IMPORT_LIMIT")


if __name__ == "__main__":
    unittest.main()
