#!/usr/bin/env python3
"""Tests for host-only preparation; no configured session or live state is changed."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_mossrail_approval_inbox as fixture
from mossrail_access_policy import AccessPolicyError, seal_approval
from mossrail_approval_epoch import KEY_BYTES, EpochError, prepare_epoch
from mossrail_approval_inbox import ApprovalInbox


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "mossrail_approval_epoch.py"


class EpochTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mossrail-epoch-")
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name)
        self.parent.chmod(0o700)

    def cli(self, *paths):
        result = subprocess.run([sys.executable, str(SCRIPT), *map(str, paths)],
                                capture_output=True, check=False, timeout=5)
        self.assertEqual(result.stderr, b"")
        return result.returncode, json.loads(result.stdout), result.stdout

    def test_cli_prepares_private_epoch_without_selecting_it(self):
        old_path = self.parent / "old"
        new_path = self.parent / "new"
        code, old, _ = self.cli(old_path)
        self.assertEqual(code, 0)
        old_key = (old_path / "key").read_bytes()
        self.assertEqual(len(old_key), KEY_BYTES)
        (old_path / "inbox/used" / "historical.used").touch(mode=0o600)
        code, new, stdout = self.cli(new_path)
        self.assertEqual(code, 0)
        self.assertEqual(new, {
            "status": "prepared", "active": False, "epoch": str(new_path),
            "approval_key": str(new_path / "key"), "approval_inbox": str(new_path / "inbox"),
        })
        new_key = Path(new["approval_key"]).read_bytes()
        self.assertEqual(len(new_key), KEY_BYTES)
        self.assertNotEqual(old_key, new_key)
        self.assertNotIn(new_key, stdout)
        self.assertNotIn(new_key.hex().encode(), stdout)
        for folder in (new_path, new_path / "inbox", new_path / "inbox/receipts", new_path / "inbox/used"):
            details = folder.stat()
            self.assertEqual(stat.S_IMODE(details.st_mode), 0o700)
            self.assertEqual(details.st_uid, os.geteuid())
        key_info = (new_path / "key").stat()
        self.assertEqual(stat.S_IMODE(key_info.st_mode), 0o600)
        self.assertEqual(key_info.st_nlink, 1)
        self.assertEqual(set(path.name for path in new_path.iterdir()), {"inbox", "key"})
        self.assertEqual((old_path / "key").read_bytes(), old_key)
        self.assertTrue((old_path / "inbox/used" / "historical.used").is_file())
        with ApprovalInbox(new["approval_inbox"], clock=fixture.fixture_clock) as inbox:
            self.assertIsNone(inbox.lookup(fixture.PROJECT, fixture.ACTOR, fixture.METHOD, fixture.PARAMS))
            from_prior_epoch = seal_approval(
                old_key, project=fixture.PROJECT, actor=fixture.ACTOR, method=fixture.METHOD,
                params=fixture.PARAMS, now=fixture.STAMP, expires_at=fixture.STAMP + 60,
            )
            inbox.install_receipt(from_prior_epoch)
            entry = inbox.lookup(fixture.PROJECT, fixture.ACTOR, fixture.METHOD, fixture.PARAMS)
            with self.assertRaises(AccessPolicyError) as rejected:
                fixture.approved_policy().authorize(
                    fixture.METHOD, fixture.PARAMS, project=fixture.PROJECT, actor=fixture.ACTOR,
                    write_session=True, receipt=entry.receipt, approval_key=new_key,
                    consume=entry.consume, now=fixture.STAMP + 1,
                )
            self.assertEqual(rejected.exception.code, "MR_POLICY_APPROVAL")
            self.assertEqual(list((new_path / "inbox/used").iterdir()), [])

    def test_cli_rejects_existing_and_paths_through_links(self):
        kept = self.parent / "kept"
        kept.write_bytes(b"leave this unchanged")
        link = self.parent / "symlink"
        link.symlink_to(kept)
        private = self.parent / "private"
        private.mkdir(mode=0o700)
        ancestor = self.parent / "ancestor"
        ancestor.symlink_to(private)
        for target, error in ((kept, "MR_APPROVAL_EPOCH_EXISTS"),
                              (link, "MR_APPROVAL_EPOCH_EXISTS"),
                              (ancestor / "attempt", "MR_APPROVAL_EPOCH_PARENT")):
            with self.subTest(target=target):
                code, result, _ = self.cli(target)
                self.assertEqual((code, result["code"]), (1, error))
        self.assertEqual(kept.read_bytes(), b"leave this unchanged")
        self.assertEqual(list(private.iterdir()), [])

    def test_cli_rejects_nonprivate_parent_and_noncanonical_paths(self):
        public = self.parent / "public"
        public.mkdir(mode=0o755)
        for target, error in ((public / "new", "MR_APPROVAL_EPOCH_UNSAFE"),
                              ("relative", "MR_APPROVAL_EPOCH_PATH"),
                              (str(self.parent / "x") + "/../new", "MR_APPROVAL_EPOCH_PATH"),
                              (str(self.parent) + "//new", "MR_APPROVAL_EPOCH_PATH")):
            with self.subTest(target=target):
                code, result, _ = self.cli(target)
                self.assertEqual((code, result["code"]), (1, error))
        self.assertEqual(list(public.iterdir()), [])

    def test_prepublication_failure_leaves_target_reserved_without_live_layout(self):
        target = self.parent / "partial"
        write = os.write

        def short_write_then_error(fd, buffer):
            if len(buffer) == KEY_BYTES:
                return write(fd, buffer[:3])
            raise OSError("Controlled partial write failure")

        with patch("mossrail_approval_epoch.os.write", side_effect=short_write_then_error):
            with self.assertRaises(EpochError) as failure:
                prepare_epoch(target)
        self.assertEqual(failure.exception.code, "MR_APPROVAL_EPOCH_INCOMPLETE")
        self.assertFalse((target / "inbox").exists())
        self.assertEqual((target / "key").stat().st_size, 3)
        code, result, _ = self.cli(target)
        self.assertEqual((code, result["code"]), (1, "MR_APPROVAL_EPOCH_EXISTS"))
        self.assertEqual((target / "key").stat().st_size, 3)
        self.assertEqual(self.cli(self.parent / "fresh")[0], 0)

    def test_concurrent_preparation_only_one_can_reserve_path(self):
        target = self.parent / "concurrent"
        command = [sys.executable, str(SCRIPT), str(target)]
        processes = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        results = []
        try:
            for process in processes:
                stdout, stderr = process.communicate(timeout=5)
                self.assertEqual(stderr, b"")
                result = json.loads(stdout)
                results.append((process.returncode, result.get("code")))
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=5)
        self.assertCountEqual(results, [(0, None), (1, "MR_APPROVAL_EPOCH_EXISTS")])
        self.assertEqual((target / "key").stat().st_size, KEY_BYTES)


if __name__ == "__main__":
    unittest.main()
