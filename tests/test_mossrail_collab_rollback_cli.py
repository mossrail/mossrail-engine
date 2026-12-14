#!/usr/bin/env python3
"""Real local CLI for an explicitly reviewed forward corrective commit."""
import hashlib
import json
import unittest

import test_mossrail_collab_journal_cli as fixture


class RollbackCLI(unittest.TestCase):
    def setUp(self):
        self.case = fixture.JournalCLI()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.prepare()
        c = self.case
        self.host = {**c.host, "operations":["promote", "reconcile", "rollback"]}
        fixture.json_file(c.authority, self.host)
        source = c.promote(approval=c.promote()["review_sha256"])
        self.assertTrue(source["promoted"])
        self.source = source["transaction_id"]
        self.corrective = c.commit(c.local_files, "forward corrective", c.candidate)

    def rollback(self, *extra, corrective=None, reject=False):
        return self.case.command("merge-rollback", [
            "--transaction", self.source, "--corrective", corrective or self.corrective, *extra,
        ], reject=reject)

    def deny(self, *extra, corrective=None, code=None):
        c = self.case
        before = c.snapshot(), c.journal_snapshot()
        diagnostic = self.rollback(*extra, corrective=corrective, reject=True)
        self.assertEqual(c.snapshot(), before[0])
        self.assertEqual(c.journal_snapshot(), before[1])
        self.assertEqual(diagnostic["severity"], "error")
        if code is not None:
            self.assertEqual(diagnostic["code"], code)
        else:
            self.assertRegex(diagnostic["code"], r"^MR_COLLAB_")
        return diagnostic

    def test_review_and_apply_move_forward_to_corrective_commit(self):
        c = self.case
        before, journal = c.snapshot(), c.journal_snapshot()
        preview = self.rollback()
        self.assertEqual(preview["schema"], "mossrail.collab-ref-rollback/v1")
        detail = preview["review"]
        self.assertEqual(detail["schema"], "mossrail.collab-ref-rollback-review/v1")
        self.assertEqual(detail["source_transaction"], self.source)
        self.assertEqual(detail["restored_from_oid"], c.local)
        self.assertEqual(detail["expected_oid"], c.candidate)
        self.assertEqual(detail["corrective_oid"], self.corrective)
        self.assertEqual(detail["ref"], fixture.REF)
        review = json.dumps(detail, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=True).encode("ascii")
        self.assertEqual(preview["review_sha256"], hashlib.sha256(review).hexdigest())
        self.assertEqual(preview["transaction_id"], preview["review_sha256"])
        self.assertNotEqual(preview["transaction_id"], self.source)
        self.assertIs(preview["rolled_back"], False)
        self.assertIsNone(preview["ref_update"])
        self.assertIsNone(preview["journal_outcome"])
        self.assertEqual(c.snapshot(), before)
        self.assertEqual(c.journal_snapshot(), journal)

        result = self.rollback("--approve-review", preview["review_sha256"])
        self.assertIs(result["rolled_back"], True)
        self.assertIs(result["ref_update"]["changed"], True)
        self.assertEqual(result["review"], preview["review"])
        self.assertEqual(result["transaction_id"], preview["transaction_id"])
        tip = c.git("rev-parse", fixture.REF)
        self.assertEqual(tip, self.corrective)
        self.assertNotEqual(tip, c.local)
        self.assertEqual(c.git("show", "-s", "--format=%P", tip), c.candidate)
        self.assertEqual(c.git("rev-parse", tip + "^{tree}"), c.git("rev-parse", c.local + "^{tree}"))
        after = c.snapshot()
        self.assertEqual(set(after), set(before))
        self.assertEqual({k for k in before if before[k] != after[k]}, {fixture.REF})
        final = c.journal_snapshot()
        tx = result["transaction_id"]
        self.assertEqual(set(final) - set(journal), {tx + ".intent.json", tx + ".outcome.json"})
        self.assertEqual({k:final[k] for k in journal}, journal)
        self.assertEqual(json.loads(final[tx + ".outcome.json"][1]), result["journal_outcome"])

    def test_corrective_must_have_exactly_the_promoted_tip_as_sole_parent(self):
        c = self.case
        for label, parents in (("wrong sole parent", (c.local,)), ("merge parent list", (c.candidate, c.local))):
            with self.subTest(label=label):
                wrong = c.commit(c.local_files, label, *parents)
                self.deny(corrective=wrong, code="MR_COLLAB_REF_ROLLBACK_PROOF")

    def test_corrective_tree_must_equal_old_tree_including_modes(self):
        c = self.case
        for label, changed in (
            ("changed blob", {**c.local_files, "rooms/local.json": b"different local data"}),
            ("changed mode", {**c.local_files, "rooms/mode.json": c.local_files["rooms/mode.json"][1]}),
        ):
            with self.subTest(label=label):
                wrong = c.commit(changed, label, c.candidate)
                self.deny(corrective=wrong, code="MR_COLLAB_REF_ROLLBACK_PROOF")

    def test_host_grant_without_rollback_cannot_approve(self):
        fixture.json_file(self.case.authority, self.case.host)
        self.deny(code="MR_COLLAB_REF_AUTHORITY_SCOPE")

    def test_approval_digest_cannot_be_substituted(self):
        self.rollback()
        self.deny("--approve-review", "0" * 64, code="MR_COLLAB_REF_ROLLBACK_APPROVAL")

    def test_source_must_have_a_recorded_promotion_outcome(self):
        # Model an interruption in this fixture only. Rollback is not recovery.
        (self.case.journal / (self.source + ".outcome.json")).unlink()
        self.deny(code="MR_COLLAB_REF_ROLLBACK_SOURCE")

    def test_promoted_tip_moving_after_review_invalidates_approval(self):
        c = self.case
        review = self.rollback()
        intervening = c.commit(c.local_files, "intervening forward commit", c.candidate)
        c.git("update-ref", fixture.REF, intervening, c.candidate)
        self.deny("--approve-review", review["review_sha256"], code="MR_COLLAB_REF_CONFLICT")
        self.assertEqual(c.git("rev-parse", fixture.REF), intervening)


if __name__ == "__main__":
    unittest.main()
