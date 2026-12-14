"""Actual SQLite save history, deduplication, recovery and concurrent CAS."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_save_store import SaveFault, Store


def saved(option=1):
    return {"version": 2, "profile": {"id": "person", "settings": {}, "preferences": {"scale": option}},
            "worlds": {"level": {"entities": {"pawn": {"x": 18}}, "components": {"body": {}},
                                 "checkpoint": {"next_frame": 30}}}}


class Saves(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.database = self.root / "local.sqlite"
        self.store = Store(self.database)
        self.key = ("local", "person", "main")

    def denied(self, code, call):
        with self.assertRaises(SaveFault) as caught:
            call()
        self.assertEqual(caught.exception.code, code)

    def test_incremental_payload_reuse_and_exact_scope(self):
        self.assertEqual(self.database.stat().st_mode & 0o777, 0o600)
        first = self.store.commit(*self.key, saved())
        self.assertEqual(first["rev"], 1)
        before = self.store.stats(*self.key)
        second = self.store.commit(*self.key, saved(2), expected=1)
        after = self.store.stats(*self.key)
        self.assertEqual(after["chunks"], before["chunks"] + 1)
        self.assertEqual(after["revisions"], 2)
        self.assertEqual(self.store.load(*self.key), second)
        self.assertEqual(self.store.history(*self.key), [{"rev": 2, "sha256": second["sha256"]},
                                                         {"rev": 1, "sha256": first["sha256"]}])
        self.denied("MR_SAVE_NOT_FOUND", lambda: self.store.load("server", "person", "main", recover=True))
        self.denied("MR_SAVE_NOT_FOUND", lambda: self.store.load("local", "another", "main"))
        self.denied("MR_SAVE_CONFLICT", lambda: self.store.commit(*self.key, saved(), expected=None))

    def test_recovery_does_not_repoint_or_allow_overwrite(self):
        self.store.commit(*self.key, saved())
        self.store.commit(*self.key, saved(2), expected=1)
        with sqlite3.connect(self.database) as editor:
            editor.execute("UPDATE revisions SET digest=? WHERE scope=? AND owner=? AND slot=? AND rev=2",
                           ("f" * 64, *self.key))
        self.denied("MR_SAVE_CORRUPT", lambda: self.store.load(*self.key))
        backup = self.store.load(*self.key, recover=True)
        self.assertTrue(backup["recovered"])
        self.assertEqual(backup["rev"], 1)
        self.assertEqual(backup["state"], saved())
        self.assertEqual(self.store.history(*self.key)[0]["rev"], 2)
        self.denied("MR_SAVE_CORRUPT", lambda: self.store.commit(*self.key, saved(99), expected=2))

    def test_real_concurrent_compare_and_swap(self):
        self.store.commit(*self.key, saved())

        def writer(i):
            try:
                return Store(self.database).commit(*self.key, saved(i), expected=1)
            except SaveFault as error:
                self.assertEqual(error.code, "MR_SAVE_CONFLICT")
                return None

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(writer, range(2, 14)))
        successes = [row for row in results if row]
        self.assertEqual(len(successes), 1)
        self.assertEqual(self.store.load(*self.key), successes[0])

    def test_links_and_nonprivate_parent_denied(self):
        alias = self.root / "alias.sqlite"
        alias.symlink_to(self.database)
        self.denied("MR_SAVE_STORAGE", lambda: Store(alias))
        shared = self.root / "shared"
        shared.mkdir(mode=0o755)
        self.denied("MR_SAVE_STORAGE", lambda: Store(shared / "a.sqlite"))
        self.assertFalse((shared / "a.sqlite").exists())


if __name__ == "__main__":
    unittest.main()
