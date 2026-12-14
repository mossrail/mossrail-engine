#!/usr/bin/env python3
"""Authority regression checks on disposable local host configuration."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_collab_ref_authority import ReviewError, authorize


class Authority(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-ref-authority-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.config = self.root / "authority.json"
        self.doc = {"schema": "mossrail.collab-ref-authority/v1",
                    "repository_sha256": "a"*64, "project": "world", "actor": "editor",
                    "branch": "review", "operations": ["promote"]}
        self.write(self.config, self.doc)

    @staticmethod
    def write(path, doc):
        path.write_text(json.dumps(doc), encoding="utf-8")
        path.chmod(0o600)

    def call(self, *, path=None, branch="review", operation="promote", pin="a"*64):
        return authorize(path or self.config, self.repo, branch, operation, pin)

    def deny(self, code, **kwargs):
        with self.assertRaises(ReviewError) as result:
            self.call(**kwargs)
        self.assertEqual(result.exception.code, code)

    def test_exact_subject_and_canonical_digest(self):
        self.doc["operations"] = ["reconcile", "promote"]
        self.write(self.config, self.doc)
        canonical = json.dumps({**self.doc, "operations": ["promote", "reconcile"]},
                               ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(self.call(), {"project": "world", "actor": "editor",
                                       "authority_sha256": hashlib.sha256(canonical).hexdigest()})
        self.assertEqual(self.call(operation="reconcile"), self.call())
        self.doc["operations"].reverse()
        self.write(self.config, self.doc)
        self.assertEqual(self.call()["authority_sha256"], hashlib.sha256(canonical).hexdigest())

    def test_rollback_requires_explicit_grant_and_changes_digest(self):
        old = {**self.doc, "operations": ["reconcile", "promote"]}
        self.write(self.config, old)
        legacy_digest = self.call()["authority_sha256"]
        expected = json.dumps({**old, "operations": ["promote", "reconcile"]},
                              ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(legacy_digest, hashlib.sha256(expected).hexdigest())
        self.deny("MR_COLLAB_REF_AUTHORITY_SCOPE", operation="rollback")

        upgraded = {**old, "operations": ["reconcile", "rollback", "promote"]}
        self.write(self.config, upgraded)
        grant = self.call(operation="rollback")
        self.assertEqual(grant, self.call(operation="promote"))
        self.assertEqual(grant, self.call(operation="reconcile"))
        self.assertNotEqual(legacy_digest, grant["authority_sha256"])
        self.deny("MR_COLLAB_REF_AUTHORITY_SCOPE", operation="rollback", branch="another")
        self.deny("MR_COLLAB_REF_AUTHORITY_SCOPE", operation="rollback", pin="b"*64)

        self.write(self.config, {**upgraded, "operations": ["rollback"]})
        self.assertEqual(self.call(operation="rollback")["actor"], "editor")
        self.deny("MR_COLLAB_REF_AUTHORITY_SCOPE", operation="promote")
        self.deny("MR_COLLAB_REF_AUTHORITY_SCOPE", operation="reconcile")

    def test_scope_mismatch(self):
        for args in ({"branch": "other"}, {"operation": "reconcile"}, {"pin": "b"*64}):
            with self.subTest(**args):
                self.deny("MR_COLLAB_REF_AUTHORITY_SCOPE", **args)

    def test_in_repo_link_duplicate_and_public_file_denied(self):
        inside = self.repo / "inside.json"
        self.write(inside, self.doc)
        symlink = self.root / "linked.json"
        symlink.symlink_to(self.config)
        malformed = self.root / "duplicate-operation.json"
        self.write(malformed, {**self.doc, "operations": ["promote", "promote"]})
        for path in (inside, symlink, malformed):
            with self.subTest(name=path.name):
                self.deny("MR_COLLAB_REF_AUTHORITY", path=path)
        self.config.chmod(0o644)
        self.deny("MR_COLLAB_REF_AUTHORITY")


if __name__ == "__main__":
    unittest.main()
