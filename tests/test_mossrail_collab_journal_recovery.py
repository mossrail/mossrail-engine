#!/usr/bin/env python3
"""Recover three real local ref states from a managed, interrupted merge intent.

The fault model reuses a genuine host-created durable intent. Tests remove
only its disposable terminal outcome and reposition the disposable ref to
the old/advanced/unrelated tip an operator might observe after interruption.
No injected Git objects, access-policy bypass or production paths are used.
"""
import json
import subprocess
import sys
import unittest

import test_mossrail_collab_journal_cli as fixture


class MergeJournalRecovery(unittest.TestCase):
    def setUp(self):
        self.case = fixture.JournalCLI()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.prepare()

    def interrupted(self, observed):
        c = self.case
        # All authority, exact review, host-owned journal and ref mutations
        # up to this point go through the public managed promotion command.
        review = c.promote()
        result = c.promote(approval=review["review_sha256"])
        self.assertTrue(result["promoted"] and result["ref_update"]["changed"])
        tx = result["transaction_id"]
        self.assertEqual(tx, review["review_sha256"])
        intent = c.journal / (tx+".intent.json")
        outcome = c.journal / (tx+".outcome.json")
        intent_bytes = intent.read_bytes()
        self.assertTrue(outcome.is_file())
        self.assertEqual(json.loads(outcome.read_bytes())["status"],"promoted")
        outcome.unlink()  # Emulate interruption after intent, before the outcome reaches disk.
        ref = {"candidate": c.candidate, "original": c.local, "neither": c.incoming}[observed]
        if ref != c.candidate:
            # Modeling external state in a disposable fixture, not recovery's implementation.
            c.git("update-ref", fixture.REF, ref, c.candidate)
        self.assertEqual(c.git("rev-parse",fixture.REF),ref)
        self.assertEqual(intent.read_bytes(),intent_bytes)
        return tx,outcome

    def assert_coherent(self, phase, expected):
        c = self.case
        tx,outcome = self.interrupted(phase)
        git_before,journal_before = c.snapshot(),c.journal_snapshot()
        preview = c.reconcile(tx)
        self.assertEqual(preview["observed"],phase)
        self.assertFalse(preview["recorded"])
        self.assertIsNone(preview["journal_outcome"])
        self.assertEqual(c.snapshot(),git_before)
        self.assertEqual(c.journal_snapshot(),journal_before)

        recorded = c.reconcile(tx,record=True)
        self.assertEqual(recorded["observed"],phase)
        self.assertTrue(recorded["recorded"])
        self.assertEqual(recorded["journal_outcome"]["status"],expected)
        self.assertEqual(json.loads(outcome.read_bytes()),recorded["journal_outcome"])
        self.assertEqual(c.snapshot(),git_before,"Reconciliation must not edit any Git ref or object.")
        journal_after = c.journal_snapshot()
        self.assertEqual(set(journal_after)-set(journal_before),{outcome.name})
        self.assertEqual({k:journal_after[k] for k in journal_before},journal_before)
        once = outcome.read_bytes()
        preview_after = c.reconcile(tx)
        self.assertFalse(preview_after["recorded"],"Preview must not write even when outcome already exists.")
        self.assertEqual(preview_after["journal_outcome"],recorded["journal_outcome"])
        c.reconcile(tx,record=True)
        self.assertEqual(outcome.read_bytes(),once,"Existing durable outcome cannot be replaced.")
        self.assertEqual(c.snapshot(),git_before)
        self.assertEqual(c.journal_snapshot(),journal_after)

    def test_ref_already_points_to_candidate(self):
        self.assert_coherent("candidate","promoted")

    def test_ref_remains_at_original(self):
        self.assert_coherent("original","not_promoted")

    def inject(self, boundary, phase, outcome_status):
        c = self.case
        digest = c.promote()["review_sha256"]
        # Fault injection is confined to one trusted child process. At the
        # first boundary let the real intent fully sync before throwing;
        # at the second leave the real ref CAS untouched and stop just
        # before the outcome write. No mocked Git object, ref or journal.
        worker = r"""
import sys
from unittest.mock import patch
tools, boundary = sys.argv[1:3]
sys.path.insert(0, tools)
from mossrail_agent import main
from mossrail_collab_git import ReviewError
from mossrail_collab_ref_journal import Journal
put = Journal.put
def interrupted(self, txid, phase, payload):
    if boundary == 'before-outcome' and phase == 'outcome':
        raise ReviewError('MR_TEST_INTERRUPTED', 'Simulated pause before durable outcome.')
    result = put(self, txid, phase, payload)
    if boundary == 'after-intent' and phase == 'intent':
        raise ReviewError('MR_TEST_INTERRUPTED', 'Simulated pause after durable intent.')
    return result
with patch.object(Journal, 'put', interrupted):
    raise SystemExit(main(sys.argv[3:]))
"""
        args = [sys.executable,"-c",worker,str(fixture.ROOT/"tools"),boundary,
                "--workspace",str(c.bare),"collab","merge-promote","--branch",fixture.BRANCH,
                "--authority",str(c.authority),"--journal",str(c.journal),"--base",c.base,
                "--local",c.local,"--incoming",c.incoming,"--plan",c.plan_digest,
                "--candidate",c.candidate,"--operator",fixture.ACTOR,
                "--approve-review",digest,"--resolve",c.resolution,
                *(word for path in c.paths for word in ("--path",path))]
        result = subprocess.run(args,cwd=fixture.ROOT,text=True,capture_output=True,timeout=20)
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertFalse(result.stdout)
        self.assertEqual(json.loads(result.stderr)["diagnostics"][0]["code"],"MR_TEST_INTERRUPTED")
        self.assertEqual(c.git("rev-parse",fixture.REF),c.local if phase=="original" else c.candidate)
        intent = c.journal/(digest+".intent.json")
        outcome = c.journal/(digest+".outcome.json")
        self.assertTrue(intent.is_file())
        self.assertFalse(outcome.exists())
        git_before,journal_before = c.snapshot(),c.journal_snapshot()
        self.assertEqual(c.reconcile(digest)["observed"],phase)
        self.assertEqual(c.journal_snapshot(),journal_before)
        recorded = c.reconcile(digest,record=True)
        self.assertTrue(recorded["recorded"])
        self.assertEqual(recorded["journal_outcome"]["status"],outcome_status)
        self.assertEqual(c.snapshot(),git_before)

    def test_injected_failure_after_intent_before_ref_is_not_promoted(self):
        self.inject("after-intent","original","not_promoted")

    def test_injected_failure_after_ref_before_outcome_is_promoted(self):
        self.inject("before-outcome","candidate","promoted")

    def test_ref_neither_candidate_nor_original_is_not_reconciled(self):
        c = self.case
        tx,outcome = self.interrupted("neither")
        git_before,journal_before = c.snapshot(),c.journal_snapshot()
        preview = c.reconcile(tx)
        self.assertEqual(preview["observed"],"neither")
        self.assertFalse(preview["recorded"])
        self.assertIsNone(preview["journal_outcome"])
        denied = c.reconcile(tx,record=True,reject=True)
        self.assertEqual(denied["code"],"MR_COLLAB_REF_JOURNAL_UNCERTAIN")
        self.assertFalse(outcome.exists(),"An unrelated third tip cannot justify terminal agreement.")
        self.assertEqual(c.snapshot(),git_before)
        self.assertEqual(c.journal_snapshot(),journal_before)
        self.assertEqual(c.git("rev-parse",fixture.REF),c.incoming)


if __name__=="__main__":
    unittest.main()
