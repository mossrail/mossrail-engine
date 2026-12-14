#!/usr/bin/env python3
"""Trusted clock checks at both sides of durable promotion-intent storage."""
import importlib.util
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_collab_ref_signed_cli as signed_fixture

OPENSSL, fixture = signed_fixture.OPENSSL, signed_fixture.fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mossrail_collab_ref_signature as signature
from mossrail_collab_git import ReviewError
from mossrail_collab_ref_journal import Journal
from mossrail_collab_ref_transaction import managed_promote


@unittest.skipUnless(OPENSSL and shutil.which("git") and importlib.util.find_spec("cryptography"),
                     "requires local Git, OpenSSL and Ed25519 backend")
class SignedRefClock(unittest.TestCase):
    setUp = signed_fixture.SignedRefCLI.setUp
    review = signed_fixture.SignedRefCLI.review
    signed = signed_fixture.SignedRefCLI.signed
    promote_args = signed_fixture.SignedRefCLI.promote_args

    def expiry(self, after_sync):
        c = self.case
        preview = self.review("merge-promote", *self.promote_args())
        issued, expires = 1000, 1010
        receipt, options = self.signed("promote", preview,
                                       claims={"issued_at": issued, "expires_at": expires})
        clock = [issued if after_sync else expires]
        observed = []
        original_put = Journal.put

        def put(log, tx, kind, value):
            result = original_put(log, tx, kind, value)
            observed.append(kind)
            self.assertEqual(kind, "intent")
            self.assertEqual(c.git("rev-parse", fixture.REF), c.local)
            clock[0] = expires
            return result

        with patch.object(signature, "time", SimpleNamespace(time=lambda: clock[0])), \
             patch.object(Journal, "put", put):
            with self.assertRaises(ReviewError) as error:
                managed_promote(c.bare, fixture.BRANCH, c.base, c.local, c.incoming, c.paths,
                                c.plan_digest, c.candidate, [c.resolution],
                                operator=fixture.ACTOR, approve_review=preview["review_sha256"],
                                authority_file=c.authority, journal_path=c.journal,
                                receipt_path=options[-1])
        self.assertEqual(error.exception.code, "MR_COLLAB_REF_SIGNATURE")
        self.assertIn("expired", str(error.exception))
        self.assertEqual(c.git("rev-parse", fixture.REF), c.local)
        tx = preview["transaction_id"]
        self.assertEqual(observed, ["intent"] if after_sync else [])
        records = c.journal_json()
        self.assertNotIn(tx + ".outcome.json", records)
        if after_sync:
            self.assertEqual(records[tx + ".intent.json"]["approval_receipt"], receipt)
            reconciled = c.command("merge-reconcile", ["--transaction", tx])
            self.assertEqual(reconciled["observed"], "original")
        else:
            self.assertNotIn(tx + ".intent.json", records)

    def test_expired_before_intent_not_stored(self):
        self.expiry(after_sync=False)

    def test_expired_after_sync_does_not_replace_ref(self):
        self.expiry(after_sync=True)


if __name__ == "__main__":
    unittest.main()
