#!/usr/bin/env python3
"""Positive and negative Ed25519 receipt verification with disposable keys."""
import builtins
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_collab_git import ReviewError
from mossrail_collab_ref_signature import verify, verify_document
from mossrail_document import Fault


STAMP = 25_000
PREFIX = b"MOSSRAIL-COLLAB-REF-APPROVAL-V1\x00"
REVIEW = "8f" * 32
SCHEMA = "mossrail.collab-ref-approval/v1"


class SignatureTest(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="mossrail-signature-fixture-")
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.key = self.root / "temporary.pem"
        self.message = self.root / "wire"
        self.receipt_path = self.root / "receipt.json"
        self.openssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        blob = self.openssl("pkey", "-in", self.key, "-pubout", "-outform", "DER")
        self.assertEqual(blob[:-32].hex(), "302a300506032b6570032100")
        self.auth = {"actor": "reviewer", "authority_sha256": "3a" * 32,
                     "approval_public_key": blob[-32:].hex()}

    @staticmethod
    def openssl(*args):
        return subprocess.run(["openssl", *map(str, args)], capture_output=True, check=True, timeout=5).stdout

    def issue(self, operation="promote", domain=PREFIX, **changes):
        document = {
            "schema": SCHEMA, "actor": self.auth["actor"], "authority_sha256": self.auth["authority_sha256"],
            "operation": operation, "review_sha256": REVIEW, "issued_at": STAMP, "expires_at": STAMP + 300,
            **changes,
        }
        body = json.dumps(document, ensure_ascii=True, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii")
        self.message.write_bytes(domain + body)
        signature = self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", self.key, "-in", self.message)
        self.assertEqual(len(signature), 64)
        return {**document, "signature": signature.hex()}

    def check(self, receipt, *, operation="promote", review=REVIEW, now=STAMP, historical=False, auth=None):
        return verify_document(receipt, self.auth if auth is None else auth, operation, review,
                               now=now, historical=historical)

    def deny(self, receipt, **kwargs):
        with self.assertRaises((ReviewError, Fault)) as denied:
            self.check(receipt, **kwargs)
        self.assertNotIn(receipt.get("signature") or "not-a-signature", str(denied.exception))

    def test_explicit_window_both_operations_and_historical_signature(self):
        for op in ("promote", "rollback"):
            receipt = self.issue(op)
            self.check(receipt, operation=op, now=STAMP)
            self.check(receipt, operation=op, now=STAMP + 299)
            self.deny(receipt, operation=op, now=STAMP - 1)
            self.deny(receipt, operation=op, now=STAMP + 300)
            self.check(receipt, operation=op, now=STAMP + 600, historical=True)
            altered = {**receipt, "signature": ("00" if receipt["signature"][:2] != "00" else "aa")
                                                   + receipt["signature"][2:]}
            self.deny(altered, operation=op, now=STAMP + 600, historical=True)

    def test_missing_crypto_backend_fails_closed(self):
        receipt = self.issue()
        real_import = builtins.__import__

        def no_crypto(name, *args, **kwargs):
            if name.startswith("cryptography."):
                raise ImportError("unavailable in this fixture")
            return real_import(name, *args, **kwargs)

        with patch.object(builtins, "__import__", no_crypto):
            for historical in (False, True):
                with self.assertRaises(ReviewError) as denied:
                    self.check(receipt, historical=historical)
                self.assertEqual(denied.exception.code, "MR_COLLAB_REF_SIGNATURE_UNAVAILABLE")

    def test_exact_context_and_signature_domain(self):
        receipt = self.issue()
        self.deny(receipt, operation="rollback")
        self.deny(receipt, review="00" * 32)
        self.deny(receipt, auth={**self.auth, "actor": "different-actor"})
        self.deny(receipt, auth={**self.auth, "authority_sha256": "df" * 32})
        self.deny(self.issue(domain=b"other application\x00"))
        self.deny({**receipt, "expires_at": STAMP + 2})
        self.deny(self.issue(actor="different-actor"), historical=True)
        other_key = self.root / "other.pem"
        self.openssl("genpkey", "-algorithm", "ED25519", "-out", other_key)
        public = self.openssl("pkey", "-in", other_key, "-pubout", "-outform", "DER")[-32:]
        self.deny(receipt, auth={**self.auth, "approval_public_key": public.hex()})

    def test_strict_signature_document_even_when_signed_and_historical(self):
        receipt = self.issue()
        for invalid in (
            self.issue(expires_at=STAMP + 301), self.issue(expires_at=STAMP),
            self.issue(issued_at=True), self.issue(issued_at=float(STAMP)), self.issue(expires_at="25300"),
            self.issue(schema="unknown"), self.issue(extra="not allowed"),
            {k: v for k, v in receipt.items() if k != "actor"},
            {**receipt, "signature": "F" * 128}, {**receipt, "signature": "0" * 126},
        ):
            self.deny(invalid, historical=True)

    def test_private_file_loader_and_rejects_duplicate_json_keys(self):
        receipt = self.issue()
        payload = json.dumps(receipt).encode()
        self.receipt_path.write_bytes(payload)
        self.receipt_path.chmod(0o600)
        verify(self.receipt_path, self.auth, "promote", REVIEW, now=STAMP)

        link = self.root / "link.json"
        link.symlink_to(self.receipt_path)
        for bad_path in (link, self.root / "missing.json"):
            with self.assertRaises((ReviewError, Fault)):
                verify(bad_path, self.auth, "promote", REVIEW, now=STAMP)

        self.receipt_path.write_bytes(payload[:-1] + b', "actor": "reviewer"}')
        with self.assertRaises((ReviewError, Fault)):
            verify(self.receipt_path, self.auth, "promote", REVIEW, now=STAMP)


if __name__ == "__main__":
    unittest.main()
