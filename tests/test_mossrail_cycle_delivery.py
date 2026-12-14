#!/usr/bin/env python3
"""Offline publication against disposable real directories."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_cycle_delivery import LIMIT, publish
from mossrail_document import Fault


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="mossrail-cycle-publish-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.staged = self.root / "verified-staging.tar.gz"
        self.body = bytes(range(256)) * 500
        self.staged.write_bytes(self.body)
        self.digest = hashlib.sha256(self.body).hexdigest()
        self.destination = self.root / "local-export.tar.gz"

    def reject(self, staged, destination, approved, code):
        with self.assertRaises(Fault) as failure:
            publish(staged, destination, approved)
        self.assertEqual(failure.exception.data["code"], code)
        self.assertEqual(list(self.root.glob(".mossrail-cycle-*.tmp")), [])

    def test_success_preserves_source_and_writes_exact_private_bytes(self):
        prior = self.staged.stat()
        self.assertEqual(publish(self.staged, self.destination, self.digest), {
            "sha256": self.digest, "bytes": len(self.body), "path": str(self.destination),
            "distributed_to_network": False,
        })
        self.assertEqual(self.destination.read_bytes(), self.body)
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o600)
        self.assertEqual(self.staged.read_bytes(), self.body)
        self.assertEqual((self.staged.stat().st_ino, self.staged.stat().st_mtime_ns),
                         (prior.st_ino, prior.st_mtime_ns))
        self.assertEqual(list(self.root.glob(".mossrail-cycle-*.tmp")), [])

    def test_wrong_or_missing_approval_never_publishes(self):
        for approval in (None, "", self.digest.upper(), "0" * 64):
            self.reject(self.staged, self.destination, approval, "MR_CYCLE_APPROVAL")
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.staged.read_bytes(), self.body)

    def test_existing_file_or_symlink_and_untrusted_paths_are_never_replaced(self):
        self.destination.write_bytes(b"older output")
        self.reject(self.staged, self.destination, self.digest, "MR_CYCLE_OUTPUT")
        self.assertEqual(self.destination.read_bytes(), b"older output")
        self.destination.unlink()
        nonexistent = self.root / "absent-target"
        self.destination.symlink_to(nonexistent)
        self.reject(self.staged, self.destination, self.digest, "MR_CYCLE_OUTPUT")
        self.assertTrue(self.destination.is_symlink())
        self.assertFalse(nonexistent.exists())
        link = self.root / "source-symlink"
        link.symlink_to(self.staged)
        self.reject(link, self.root / "other", self.digest, "MR_CYCLE_OUTPUT")
        alias = self.root / "parent-link"
        actual = self.root / "dir"
        actual.mkdir()
        alias.symlink_to(actual)
        self.reject(self.staged, alias / "output", self.digest, "MR_CYCLE_OUTPUT")
        self.assertEqual(list(actual.iterdir()), [])

    def test_size_ceiling_and_concurrent_no_overwrite(self):
        giant = self.root / "large"
        with giant.open("wb") as output:
            output.truncate(LIMIT)
        self.reject(giant, self.destination, self.digest, "MR_CYCLE_OUTPUT")

        def export(_):
            try:
                return publish(self.staged, self.destination, self.digest)["sha256"]
            except Fault as error:
                return error.data["code"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(export, range(4)))
        self.assertCountEqual(results, [self.digest, *["MR_CYCLE_OUTPUT"] * 3])
        self.assertEqual(self.destination.read_bytes(), self.body)
        self.assertEqual(list(self.root.glob(".mossrail-cycle-*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
