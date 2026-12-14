"""Audit a real local signed ref promotion; fixtures never touch a remote."""
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import unittest

import test_collab_ref_signed_cli as signed
import test_mossrail_collab_journal_cli as fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_collab_git import ReviewError
from mossrail_governance_attestation import REPORT, SCHEMA, run


@unittest.skipUnless(signed.OPENSSL and signed.shutil.which("git"), "local Git/OpenSSL required")
class Attestation(unittest.TestCase):
    def setUp(self):
        original = signed.SignedRefCLI()
        self.addCleanup(original.doCleanups)
        original.setUp()
        self.case = original.case
        self.signer = original.signer
        args = original.promote_args()
        preview = original.review("merge-promote", *args)
        self.receipt, approval = original.signed("promote", preview)
        committed = self.case.command("merge-promote", [*args, *approval])
        self.review = self.case.home / "verified-review.json"
        fixture.json_file(self.review, committed)
        self.plan = {"schema": SCHEMA, "repository": self.case.bare.name,
                     "authority": self.case.authority.name, "journal": self.case.journal.name,
                     "branch": fixture.BRANCH, "transaction": committed["transaction_id"],
                     "review": self.review.name, "expected_tip": self.case.candidate}

    def verify(self, plan=None):
        before = self.case.snapshot(), self.case.journal_snapshot()
        try:
            return run(self.case.home, self.plan if plan is None else plan)
        finally:
            self.assertEqual(before, (self.case.snapshot(), self.case.journal_snapshot()))

    def test_signed_actor_and_key_bind_exact_native_tree_and_cas_tip(self):
        result = self.verify()
        self.assertEqual(result, self.verify())
        job=self.case.home/'governance-plan.json'
        fixture.json_file(job,{'schema':'mossrail.governance-plan/v1','checks':{'attestation':self.plan}})
        p=subprocess.run([str(Path(__file__).resolve().parents[1]/'mossrail'),'--workspace',str(self.case.home),
                          'governance','verify','--plan',job.name,'--part','attestation'],capture_output=True,timeout=30,check=True)
        self.assertEqual(json.loads(p.stdout)['checks']['attestation'],result)
        self.assertEqual(result["schema"], REPORT)
        self.assertTrue(result["verified"])
        self.assertFalse(result["changed"])
        self.assertEqual(result["tip_oid"], self.case.git("rev-parse", fixture.REF))
        self.assertEqual(result["proof"]["tree_oid"], self.case.git("rev-parse", fixture.REF + "^{tree}"))
        self.assertEqual(result["attribution"]["actor"], fixture.ACTOR)
        self.assertFalse(result["attribution"]["independent_people_verified"])
        fingerprint = hashlib.sha256(bytes.fromhex(self.signer.public_key)).hexdigest()
        self.assertEqual(result["attribution"]["approval_key_fingerprint_sha256"], fingerprint)
        wire = json.dumps(result)
        for excluded in (self.receipt["signature"], self.signer.public_key, fixture.PRIVATE.decode()):
            self.assertNotIn(excluded, wire)

    def test_stale_tip_and_changed_scope_fail_read_only(self):
        with self.assertRaises(ReviewError) as stale:
            self.verify({**self.plan, "expected_tip": self.case.local})
        self.assertEqual(stale.exception.code, "MR_GOVERNANCE_TIP")
        self.case.git("update-ref", fixture.REF, self.case.incoming)
        with self.assertRaises(ReviewError) as divergent:
            self.verify()
        self.assertEqual(divergent.exception.code, "MR_COLLAB_REF_CONFLICT")
        self.case.git("update-ref", fixture.REF, self.case.candidate)
        fixture.json_file(self.case.authority, {**self.case.host, "operations": ["reconcile"]})
        with self.assertRaises(ReviewError) as scope:
            self.verify()
        self.assertEqual(scope.exception.code, "MR_COLLAB_REF_AUTHORITY_SCOPE")

    def test_different_review_is_not_attributed_to_valid_receipt(self):
        report = json.loads(self.review.read_bytes())
        report["review"]["operator_label"] = "different-actor"
        fixture.json_file(self.review, report)
        with self.assertRaises(ReviewError) as tampered:
            self.verify()
        self.assertEqual(tampered.exception.code, "MR_GOVERNANCE_REVIEW")


if __name__ == "__main__":
    unittest.main()
