#!/usr/bin/env python3
"""Operator retention and fail-closed inbox capacity, through the real policy."""
import stat
import threading
import unittest
from unittest.mock import patch

import test_mossrail_approval_inbox as fixture
from mossrail_access_policy import AccessPolicyError, seal_approval
from mossrail_approval_inbox import ApprovalInbox, InboxError


def issue(path, nonce, start=fixture.STAMP, key=fixture.KEY):
    params = {**fixture.PARAMS, "path": path}
    receipt = seal_approval(key, project=fixture.PROJECT, actor=fixture.ACTOR,
                           method=fixture.METHOD, params=params, now=start,
                           expires_at=start + 60, nonce=nonce)
    return params, receipt


class RetentionTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        directory = tempfile.TemporaryDirectory(prefix="mossrail-retention-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in ("receipts", "used"):
            (self.root / name).mkdir(mode=0o700)

    def lookup(self, inbox, params):
        return inbox.lookup(fixture.PROJECT, fixture.ACTOR, fixture.METHOD, params)

    def check(self, entry, params):
        return fixture.approved_policy().authorize(
            fixture.METHOD, params, project=fixture.PROJECT, actor=fixture.ACTOR,
            write_session=True, receipt=entry.receipt, approval_key=fixture.KEY,
            consume=entry.consume, now=fixture.STAMP + 1)["approval_consumed"]

    def test_install_and_prune_does_not_reactivate_consumed_nonce(self):
        params, receipt = issue("rooms/old.json", "01" * 16)
        live_params, live = issue("rooms/live.json", "02" * 16, fixture.STAMP + 59)
        with ApprovalInbox(self.root, clock=fixture.fixture_clock) as inbox:
            name = inbox.install_receipt(receipt)
            self.assertEqual(stat.S_IMODE((self.root / "receipts" / name).stat().st_mode), 0o600)
            old = self.lookup(inbox, params)
            self.assertTrue(self.check(old, params))
            inbox.install_receipt(live)
            with self.assertRaises(InboxError) as collision:
                inbox.install_receipt(receipt)
            self.assertEqual(collision.exception.code, "MR_APPROVAL_INBOX_EXISTS")
            self.assertEqual(inbox.prune_expired_receipts(now=fixture.STAMP + 60),
                             {"dry_run": True, "examined": 2, "expired": 1, "removed": 0})
            self.assertEqual(inbox.prune_expired_receipts(now=fixture.STAMP + 60, dry_run=False)["removed"], 1)
            self.assertIsNotNone(self.lookup(inbox, live_params))
            self.assertFalse(old.consume(receipt["nonce"]))
            # Simulate an operator reinstall or local clock rollback: the
            # original lease is still spent after the receipt has been pruned.
            inbox.install_receipt(receipt)
            with self.assertRaises(AccessPolicyError) as replay:
                self.check(self.lookup(inbox, params), params)
            self.assertEqual(replay.exception.code, "MR_POLICY_APPROVAL_REPLAY")
        self.assertEqual(len(list((self.root / "used").iterdir())), 1)

    def test_cap_enforced_at_commit_not_only_at_issuance(self):
        first, r1 = issue("rooms/first.json", "03" * 16)
        second, r2 = issue("rooms/second.json", "04" * 16)
        _, r3 = issue("rooms/third.json", "05" * 16)
        with ApprovalInbox(self.root, clock=fixture.fixture_clock) as inbox, patch("mossrail_approval_inbox.MAX_ACTIVE_RECEIPTS", 2), \
             patch("mossrail_approval_inbox.MAX_USED_NONCES", 1):
            inbox.install_receipt(r1)
            inbox.install_receipt(r2)
            with self.assertRaises(InboxError) as full:
                inbox.install_receipt(r3)
            self.assertEqual(full.exception.code, "MR_APPROVAL_INBOX_LIMIT")
            self.assertTrue(self.check(self.lookup(inbox, first), first))
            with self.assertRaises(InboxError) as blocked:
                self.lookup(inbox, second).consume(r2["nonce"])
            self.assertEqual(blocked.exception.code, "MR_APPROVAL_INBOX_LIMIT")
            self.assertFalse(self.lookup(inbox, first).consume(r1["nonce"]))
            self.assertEqual(len(list((self.root / "used").iterdir())), 1)
            inbox.prune_expired_receipts(now=fixture.STAMP + 61, dry_run=False)
            with self.assertRaises(InboxError) as still_full:
                inbox.install_receipt(r3)
            self.assertEqual(still_full.exception.code, "MR_APPROVAL_INBOX_LIMIT")

    def test_maintenance_refuses_unsafe_or_unbounded_inventory_before_deleting(self):
        _, receipt = issue("rooms/old.json", "06" * 16)
        with ApprovalInbox(self.root, clock=fixture.fixture_clock) as inbox:
            old = inbox.install_receipt(receipt)
            malformed = self.root / "receipts" / "foreign.json"
            malformed.write_text("{}", encoding="utf-8")
            malformed.chmod(0o600)
            for limit, code in ((1, "MR_APPROVAL_INBOX_LIMIT"), (2, "MR_APPROVAL_INBOX_INVALID")):
                with patch("mossrail_approval_inbox.MAX_MAINTENANCE_ENTRIES", limit):
                    with self.assertRaises(InboxError) as blocked:
                        inbox.prune_expired_receipts(now=fixture.STAMP + 60, dry_run=False)
                    self.assertEqual(blocked.exception.code, code)
                    self.assertTrue((self.root / "receipts" / old).exists())

    def test_busy_storage_refuses_work_without_touching_receipts(self):
        params, receipt = issue("rooms/busy.json", "08" * 16)
        with ApprovalInbox(self.root, clock=fixture.fixture_clock) as blocker, ApprovalInbox(self.root, clock=fixture.fixture_clock) as client:
            blocker.install_receipt(receipt)
            with blocker._locked(blocker._epoch), patch("mossrail_approval_inbox.LOCK_TIMEOUT_SECONDS", 0):
                with self.assertRaises(InboxError) as busy:
                    client.prune_expired_receipts(now=fixture.STAMP + 61, dry_run=False)
                self.assertEqual(busy.exception.code, "MR_APPROVAL_INBOX_BUSY")
            self.assertIsNotNone(self.lookup(client, params))

    def test_receipt_expiring_during_locked_commit_cannot_spend_nonce(self):
        params, receipt = issue("rooms/expiry.json", "09" * 16)
        clock = [fixture.STAMP + 1]
        with ApprovalInbox(self.root, clock=lambda: clock[0]) as inbox:
            inbox.install_receipt(receipt)
            entry = self.lookup(inbox, params)
            names = inbox._names

            def advance_during_capacity_check(directory, limit):
                if directory == inbox._used:
                    clock[0] = receipt["expires_at"]
                return names(directory, limit)

            with patch.object(inbox, "_names", side_effect=advance_during_capacity_check):
                with self.assertRaises(AccessPolicyError) as blocked:
                    self.check(entry, params)
                self.assertEqual(blocked.exception.code, "MR_POLICY_APPROVAL")
            self.assertEqual(list((self.root / "used").iterdir()), [])

    def test_prune_waits_for_consumption_under_same_lock(self):
        params, receipt = issue("rooms/race.json", "07" * 16)
        with ApprovalInbox(self.root, clock=fixture.fixture_clock) as inbox:
            inbox.install_receipt(receipt)
            entry = self.lookup(inbox, params)
            reached, release, maintenance_started, maintenance_done = (
                threading.Event() for _ in range(4))
            outcomes, errors = {}, []
            load = inbox._load

            def slow_load(name):
                if threading.current_thread().name == "consumer" and not reached.is_set():
                    reached.set()
                    if not release.wait(4):
                        raise RuntimeError("test release timed out")
                return load(name)

            def run(key, call):
                try:
                    if key == "maintenance":
                        maintenance_started.set()
                    outcomes[key] = call()
                except Exception as error:
                    errors.append(error)
                finally:
                    if key == "maintenance":
                        maintenance_done.set()

            consume = threading.Thread(name="consumer", target=run,
                                       args=("consume", lambda: self.check(entry, params)))
            maintenance = threading.Thread(name="maintenance", target=run, args=(
                "maintenance", lambda: inbox.prune_expired_receipts(now=fixture.STAMP + 60, dry_run=False)))
            with patch.object(inbox, "_load", side_effect=slow_load):
                consume.start()
                try:
                    self.assertTrue(reached.wait(2))
                    maintenance.start()
                    self.assertTrue(maintenance_started.wait(2))
                    self.assertFalse(maintenance_done.wait(.1))
                finally:
                    release.set()
                    consume.join(4)
                    if maintenance.ident is not None:
                        maintenance.join(4)
            self.assertEqual(errors, [])
            self.assertEqual(outcomes["consume"], True)
            self.assertEqual(outcomes["maintenance"]["removed"], 1)
            self.assertEqual(len(list((self.root / "used").iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
