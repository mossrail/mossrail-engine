"""Exercise strict inventory on real loose Git trees and bounded expansion."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import test_mossrail_collab_merge as fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import mossrail_collab_tree_inventory as subject
from asset_inventory import descend, project_root
from mossrail_collab_git import Loose, ReviewError


class WholeTreeInventory(unittest.TestCase):
    def setUp(self):
        fixture.MergePlanCLI.setUp(self)

    git = fixture.MergePlanCLI.git
    commit = fixture.MergePlanCLI.commit
    snapshot = fixture.MergePlanCLI.snapshot

    def inspect(self, tree):
        with project_root(self.bare) as directory, descend(directory, ("objects",)) as objects:
            store = Loose(objects)
            original = store.read

            def no_blob(oid, kind):
                self.assertEqual(kind, "tree")
                return original(oid, kind)

            with patch.object(store, "read", side_effect=no_blob), patch(
                    "subprocess.Popen", side_effect=AssertionError("inventory must not invoke Git")):
                return subject.inventory(store, tree)

    def reject(self, code, tree):
        with self.assertRaises(ReviewError) as caught:
            self.inspect(tree)
        self.assertEqual(caught.exception.code, code)

    def make(self, rows):
        return self.git("mktree", data="".join(f"{mod} {kind} {oid}\t{name}\n"
                                               for name, mod, kind, oid in rows).encode())

    def test_modes_and_aliased_subtrees_are_inventoried_without_blob_reads(self):
        tree = self.git("rev-parse", self.local + "^{tree}")
        before = self.snapshot()
        found = self.inspect(tree)
        self.assertEqual(set(found), set(self.local_files))
        self.assertEqual(found["rooms/mode.json"][0], "100755")
        self.assertEqual(found["rooms/stable.json"][0], "100644")
        self.assertEqual(found["rooms/stable.json"][1], self.git("rev-parse", self.local + ":rooms/stable.json"))
        self.assertEqual(self.snapshot(), before)
        alias = self.make([("a", "040000", "tree", tree), ("b", "040000", "tree", tree)])
        expanded = self.inspect(alias)
        self.assertEqual(expanded, {prefix + "/" + path: row for prefix in ("a", "b")
                                    for path, row in found.items()})

    def test_empty_root_but_no_nested_empty_tree_or_unsupported_modes(self):
        empty = self.make([])
        self.assertEqual(self.inspect(empty), {})
        nested = self.make([("left", "040000", "tree", empty)])
        self.reject(subject.UNSUPPORTED, nested)
        blob = self.git("hash-object", "-w", "--stdin", data=b"somewhere")
        for rows in ([("link", "120000", "blob", blob)],
                     [("module", "160000", "commit", self.local)]):
            self.reject(subject.UNSUPPORTED, self.make(rows))

    def test_path_syntax_collisions_noncanonical_order_and_bounded_expansion(self):
        blob = self.git("hash-object", "-w", "--stdin", data=b"opaque")
        self.reject(subject.SCOPE, self.make([("private.pem", "100644", "blob", blob)]))
        self.reject(subject.UNSUPPORTED, self.make([("Sample", "100644", "blob", blob),
                                                   ("sample", "100644", "blob", blob)]))
        tree = self.git("rev-parse", self.local + "^{tree}")
        with patch.object(subject, "MAX_FILES", 1):
            self.reject(subject.LIMIT, tree)
        with patch.object(subject, "MAX_EXPANDED_PATH_BYTES", 4):
            self.reject(subject.LIMIT, tree)
        bad_order = b"".join(b"100644 " + name + b"\0" + bytes.fromhex(blob) for name in (b"z", b"a"))
        bad_tree = self.git("hash-object", "--literally", "-w", "-t", "tree", "--stdin", data=bad_order)
        self.reject(subject.CORRUPT, bad_tree)


if __name__ == "__main__":
    unittest.main()
