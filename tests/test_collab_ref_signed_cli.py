#!/usr/bin/env python3
"""Real CLI proofs for signed ref promotion and forward corrective rollback."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

import test_mossrail_collab_journal_cli as fixture

DOMAIN = b"MOSSRAIL-COLLAB-REF-APPROVAL-V1\x00"
SCHEMA = "mossrail.collab-ref-approval/v1"
SIGNED_INTENT = "mossrail.collab-ref-intent/v2"
SPKI_ED25519 = bytes.fromhex("302a300506032b6570032100")
OPENSSL = shutil.which("openssl")


def canonical(payload):
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(payload):
    return hashlib.sha256(canonical(payload)).hexdigest()


class EphemeralSigner:
    """Independent test signer; private PEM exists only in process memory."""

    def __init__(self):
        self._key = self.call("genpkey", "-algorithm", "ED25519")
        encoded = self.call("pkey", "-pubout", "-outform", "DER", data=self._key)
        if len(encoded) != len(SPKI_ED25519) + 32 or not encoded.startswith(SPKI_ED25519):
            raise AssertionError("Unexpected Ed25519 public key encoding")
        self.public_key = encoded[len(SPKI_ED25519):].hex()

    @staticmethod
    def call(*args, data=None):
        result = subprocess.run((OPENSSL, *args), input=data, capture_output=True, timeout=10,
                                env={"OPENSSL_CONF": os.devnull, "LANG": "C", "PATH": os.defpath})
        if result.returncode:
            raise AssertionError("The ephemeral fixture signer failed")
        return result.stdout

    def receipt(self, directory, operation, reviewed, *, claims=None):
        issued_at = int(time.time())
        grant = reviewed["review"]["authority"]
        body = {
            "schema": SCHEMA, "actor": grant["actor"], "authority_sha256": grant["authority_sha256"],
            "operation": operation, "review_sha256": reviewed["review_sha256"],
            "issued_at": issued_at, "expires_at": issued_at + 120,
        }
        if claims:
            body.update(claims)
        # OpenSSL's one-shot Ed25519 mode needs a sized payload file.
        # Only the public message goes into that short-lived mode-0600 file.
        with tempfile.NamedTemporaryFile(dir=directory) as raw:
            raw.write(DOMAIN + canonical(body))
            raw.flush()
            signature = self.call("pkeyutl", "-sign", "-rawin", "-inkey", "/dev/stdin",
                                  "-in", raw.name, data=self._key)
        if len(signature) != 64:
            raise AssertionError("Expected an Ed25519 signature of 64 bytes")
        return {**body, "signature": signature.hex()}


@unittest.skipUnless(OPENSSL and shutil.which("git"), "requires local Git and OpenSSL test signer")
class SignedRefCLI(unittest.TestCase):
    def setUp(self):
        self.case = fixture.JournalCLI()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.prepare()
        self.signer = EphemeralSigner()
        self.case.host = {**self.case.host, "schema": "mossrail.collab-ref-authority/v2",
                          "operations": ["promote", "reconcile", "rollback"],
                          "approval_public_key": self.signer.public_key}
        fixture.json_file(self.case.authority, self.case.host)

    def review(self, operation, *args):
        response = self.case.command(operation, list(args))
        self.assertEqual(response["review_sha256"], digest(response["review"]))
        self.assertEqual(response["transaction_id"], response["review_sha256"])
        st = self.case.journal.stat()
        self.assertEqual(response["review"]["journal_sha256"],
                         digest({"device": st.st_dev, "inode": st.st_ino}))
        grant = response["review"]["authority"]
        self.assertEqual(grant["actor"], fixture.ACTOR)
        self.assertEqual(grant["authority_sha256"], digest(self.case.host))
        return response

    def signed(self, operation, reviewed, *, claims=None, suffix="valid"):
        receipt = self.signer.receipt(self.case.home, operation, reviewed, claims=claims)
        path = self.case.home / f"{operation}-{suffix}-receipt.json"
        fixture.json_file(path, receipt)
        self.assertTrue(path.is_absolute())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return receipt, ["--approve-review", reviewed["review_sha256"], "--approval-receipt", str(path)]

    def promote_args(self):
        c = self.case
        return [
            "--base", c.base, "--local", c.local, "--incoming", c.incoming,
            "--plan", c.plan_digest, "--candidate", c.candidate,
            "--resolve", c.resolution, "--operator", fixture.ACTOR,
            *(word for path in c.paths for word in ("--path", path)),
        ]

    def assert_denied_unchanged(self, operation, args):
        c = self.case
        before = c.snapshot(), c.journal_snapshot()
        error = c.command(operation, args, reject=True)
        self.assertRegex(error["code"], r"^MR_COLLAB_")
        self.assertEqual((c.snapshot(), c.journal_snapshot()), before)
        return error

    def assert_signed_intent(self, committed, receipt):
        c = self.case
        tx = committed["transaction_id"]
        records = c.journal_json()
        intent = records[tx + ".intent.json"]
        self.assertEqual(intent["schema"], SIGNED_INTENT)
        self.assertEqual(intent["approval_receipt"], receipt)
        self.assertEqual(intent["journal_sha256"], committed["review"]["journal_sha256"])
        self.assertEqual(records[tx + ".outcome.json"], committed["journal_outcome"])
        self.assertNotIn(receipt["signature"], json.dumps(committed))

    def test_signed_promotion_and_corrective_advance_with_durable_replay_guard(self):
        c = self.case
        args = self.promote_args()
        original = c.snapshot()
        empty = c.journal_snapshot()
        preview = self.review("merge-promote", *args)
        self.assertFalse(preview["promoted"])
        self.assertEqual((c.snapshot(), c.journal_snapshot()), (original, empty))
        unsigned = ["--approve-review", preview["review_sha256"]]
        self.assertEqual(self.assert_denied_unchanged("merge-promote", [*args, *unsigned])["code"],
                         "MR_COLLAB_REF_SIGNATURE")
        for suffix, claims in (("wrong-actor", {"actor": "other-reviewer"}),
                               ("wrong-scope", {"authority_sha256": "0" * 64})):
            with self.subTest(receipt=suffix):
                _, wrong = self.signed("promote", preview, claims=claims, suffix=suffix)
                self.assertEqual(self.assert_denied_unchanged("merge-promote", [*args, *wrong])["code"],
                                 "MR_COLLAB_REF_SIGNATURE")
        receipt, with_receipt = self.signed("promote", preview)

        # The same signed review cannot authorize a different private journal.
        selected = c.journal
        alternate = c.home / "different-journal"
        alternate.mkdir(mode=0o700)
        c.journal = alternate
        try:
            self.assert_denied_unchanged("merge-promote", [*args, *with_receipt])
        finally:
            c.journal = selected

        promoted = c.command("merge-promote", [*args, *with_receipt])
        self.assertIs(promoted["promoted"], True)
        self.assertEqual(c.git("rev-parse", fixture.REF), c.candidate)
        self.assertEqual(promoted["review"], preview["review"])
        self.assert_signed_intent(promoted, receipt)
        self.assert_denied_unchanged("merge-promote", [*args, *with_receipt])

        corrective = c.commit(c.local_files, "forward corrective under signature", c.candidate)
        rollback = ["--transaction", promoted["transaction_id"], "--corrective", corrective]
        reverse = self.review("merge-rollback", *rollback)
        self.assertFalse(reverse["rolled_back"])
        self.assertEqual(reverse["review"]["journal_sha256"], preview["review"]["journal_sha256"])
        self.assertEqual(reverse["review"]["expected_oid"], c.candidate)
        self.assertEqual(reverse["review"]["restored_from_oid"], c.local)
        _, wrong_operation = self.signed("rollback", reverse, claims={"operation": "promote"},
                                         suffix="wrong-operation")
        self.assertEqual(self.assert_denied_unchanged("merge-rollback", [*rollback, *wrong_operation])["code"],
                         "MR_COLLAB_REF_SIGNATURE")
        rollback_receipt, approval = self.signed("rollback", reverse)
        undone = c.command("merge-rollback", [*rollback, *approval])
        self.assertIs(undone["rolled_back"], True)
        self.assertEqual(undone["review"], reverse["review"])
        self.assertEqual(c.git("rev-parse", fixture.REF), corrective)
        self.assertEqual(c.git("show", "-s", "--format=%P", corrective), c.candidate)
        self.assertEqual(c.git("rev-parse", corrective + "^{tree}"), c.git("rev-parse", c.local + "^{tree}"))
        self.assert_signed_intent(undone, rollback_receipt)
        self.assert_denied_unchanged("merge-rollback", [*rollback, *approval])

        # Model an independently restored tip in this disposable fixture.
        # Even when CAS would again see the expected OID, the signed
        # transaction already exists and must not be replayed.
        c.git("update-ref", fixture.REF, c.candidate, corrective)
        self.assertEqual(self.assert_denied_unchanged("merge-rollback", [*rollback, *approval])["code"],
                         "MR_COLLAB_REF_JOURNAL_RECORD")
        self.assertEqual(c.git("rev-parse", fixture.REF), c.candidate)


if __name__ == "__main__":
    unittest.main()
