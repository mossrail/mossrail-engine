"""Exercise private ref journal storage on real local Linux directories."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mossrail_collab_ref_journal as journal
from mossrail_collab_git import ReviewError


@unittest.skipUnless(sys.platform == "linux", "requires Linux atomic no-replace rename")
class RefJournal(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "bare"
        self.repo.mkdir()
        self.storage = self.root / "journal"
        self.storage.mkdir(mode=0o700)
        self.tx = "1" * 64

    def reject(self, code, function, *args, **kwargs):
        with self.assertRaises(ReviewError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, journal.code(code))

    def open(self, **opts):
        return journal.open_journal(self.storage, self.repo, **opts)

    def test_preview_and_identity_do_not_create_files(self):
        stat = self.storage.stat()
        expected = hashlib.sha256(json.dumps(
            {"device": stat.st_dev, "inode": stat.st_ino},
            sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
        self.assertEqual(journal.identify_journal(self.storage, self.repo), expected)
        with self.open(read_only=True) as reader:
            self.assertEqual(reader.identity, expected)
            self.assertIsNone(reader.get(self.tx, "intent"))
            self.reject("READ_ONLY", reader.put, self.tx, "intent", {})
        self.assertEqual(list(self.storage.iterdir()), [])
        self.reject("UNSAFE", reader.get, self.tx, "intent")

    def test_exclusive_lock_orphan_cleanup_and_immutable_mode(self):
        stage = self.storage / (".tmp-" + "c" * 32)
        stage.touch(mode=0o600)
        (self.storage / ".lock").touch(mode=0o600)
        with self.open(read_only=True):
            self.assertTrue(stage.exists())
        with self.open() as writer:
            self.assertFalse(stage.exists())
            writer.put(self.tx, "intent", {"phase": "intent"})
            self.reject("EXISTS", writer.put, self.tx, "intent", {})
            self.reject("REQUEST", writer.get, "../", "outcome")

            def second_writer():
                with self.open():
                    self.fail("A second writer acquired the held lock")

            self.reject("BUSY", second_writer)
            with self.open(read_only=True) as reader:
                self.assertEqual(reader.get(self.tx, "intent"), {"phase": "intent"})
            writer.put(self.tx, "outcome", {"phase": "outcome"})
        with self.open(read_only=True) as reader:
            self.assertEqual(reader.get(self.tx, "outcome"), {"phase": "outcome"})
        self.assertEqual({p.name for p in self.storage.iterdir()},
                         {".lock", self.tx + ".intent.json", self.tx + ".outcome.json"})
        for item in self.storage.iterdir():
            self.assertEqual(item.stat().st_nlink, 1)
            self.assertEqual(item.stat().st_mode & 0o077, 0)

    def test_capacity_reserves_outcomes_and_rejects_non_json(self):
        with patch.object(journal, "MAX_RECORDS", 2), self.open() as writer:
            self.reject("RECORD", writer.put, self.tx, "outcome", {})
            self.reject("LIMIT", writer.put, self.tx, "intent",
                        {"text": "x" * journal.MAX_RECORD_BYTES})
            self.reject("RECORD", writer.put, self.tx, "intent", {1: "not a JSON key"})
            writer.put(self.tx, "intent", {"phase": "intent"})
            self.reject("LIMIT", writer.put, "2" * 64, "intent", {"phase": "intent"})
            writer.put(self.tx, "outcome", {"phase": "outcome"})
        with self.open(read_only=True) as reader:
            self.assertEqual(reader.get(self.tx, "outcome"), {"phase": "outcome"})

    def test_storage_must_be_external_disjoint_and_link_free(self):
        self.reject("UNSAFE", journal.identify_journal, self.repo, self.repo)
        inside = self.repo / "inside"
        inside.mkdir(mode=0o700)
        self.reject("UNSAFE", journal.identify_journal,
                    "//" + str(inside).lstrip("/"), self.repo)
        alias = self.root / "alias"
        alias.symlink_to(self.storage)
        self.reject("UNSAFE", journal.identify_journal, alias, self.repo)
        (self.storage / ".lock").symlink_to(self.repo)
        self.reject("UNSAFE", lambda: self.open().__enter__())


if __name__ == "__main__":
    unittest.main()
