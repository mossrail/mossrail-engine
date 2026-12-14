#!/usr/bin/env python3
"""Exercise design traces through the real read-only Workspace."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_design_trace import report
from mossrail_document import Fault, Workspace


class DesignTrace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-design-trace-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.design = {"objectives": [{"id": "bridge"}, {"id": "intro"}]}
        self.rows = [
            {"id": "z", "objective": "intro", "implementation": "intro.txt", "test": "test.txt"},
            {"id": "a", "objective": "bridge", "implementation": "bridge.txt", "test": "test.txt"},
        ]
        self.contents = {"intro.txt": b"intro implementation", "bridge.txt": b"bridge implementation",
                         "test.txt": b"test declaration; not an executed test"}
        for path, payload in self.contents.items():
            (self.root / path).write_bytes(payload)

    def call(self, rows=None):
        with Workspace(self.root, ROOT / "build/engine", read_only=True) as work:
            return report(work, self.rows if rows is None else rows, self.design)

    def test_return_only_identity_and_preserve_workspace(self):
        actual = self.call()
        self.assertEqual([row["id"] for row in actual], ["a", "z"])
        self.assertEqual(self.call(list(reversed(self.rows))), actual)
        for output, source in zip(actual, reversed(self.rows)):
            self.assertEqual(set(output), set(source))
            self.assertEqual(output["objective"], source["objective"])
            for field in ("implementation", "test"):
                payload = self.contents[source[field]]
                self.assertEqual(output[field], {"path": source[field], "sha256": hashlib.sha256(payload).hexdigest()})
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, self.contents)

    def deny(self, rows, code):
        with self.assertRaises(Fault) as result:
            self.call(rows)
        self.assertEqual(result.exception.data["code"], code)

    def test_bad_links_missing_coverage_and_duplicate_id(self):
        first, second = self.rows
        for rows in ([], self.rows * 33, [first, {**second, "id": first["id"]}],
                     [first, {**second, "id": "Bad ID"}], [first, {**second, "notes": "extra"}]):
            self.deny(rows, "MR_DESIGN_SCHEMA")
        for rows in ([first], [first, {**second, "objective": "missing"}],
                     [first, {**second, "test": second["implementation"]}]):
            self.deny(rows, "MR_DESIGN_REFERENCE")

    def test_alias_missing_directory_and_size_denied(self):
        (self.root/"directory").mkdir()
        (self.root/"linked.txt").symlink_to(self.root/"intro.txt")
        os.link(self.root/"intro.txt", self.root/"hardlink.txt")
        with (self.root/"large.bin").open("wb") as target:
            target.truncate(4 * 1024 * 1024 + 1)
        first, second = self.rows
        for path in ("../escape.txt", "/not-a-project-file.txt", "missing.txt",
                     "directory", "linked.txt", "hardlink.txt", "large.bin"):
            with self.subTest(path=path):
                self.deny([{**first, "implementation": path}, second], "MR_DESIGN_REFERENCE")


if __name__ == "__main__":
    unittest.main()
