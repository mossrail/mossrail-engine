#!/usr/bin/env python3
"""Inject trusted host I/O failures immediately before and after corrective CAS."""
import sys
from unittest.mock import patch

from test_mossrail_collab_journal_cli import JournalCLI, REF, ROOT, json_file
from test_mossrail_collab_merge import BRANCH

sys.path.insert(0, str(ROOT/"tools"))
from mossrail_collab_git import ReviewError
from mossrail_collab_ref_journal import Journal
from mossrail_collab_ref_rollback import rollback


def exercise(fixture, phase):
    json_file(fixture.authority, {**fixture.host, "operations": ["promote", "reconcile", "rollback"]})
    original = fixture.promote(approval=fixture.promote()["review_sha256"])
    src = original["transaction_id"]
    next_tip = fixture.commit(fixture.local_files, "restored state", fixture.candidate)
    args = (fixture.bare, BRANCH, fixture.authority, fixture.journal, src, next_tip)
    preview = rollback(*args)
    txid = preview["transaction_id"]
    records = fixture.journal_json()
    real_put = Journal.put

    def put(log, transaction, name, payload):
        if transaction == txid and name == phase:
            if phase == "intent":
                real_put(log, transaction, name, payload)
            raise ReviewError("MR_TEST_INTERRUPTED", "Injected local I/O interruption.")
        return real_put(log, transaction, name, payload)

    with patch.object(Journal, "put", put):
        try:
            rollback(*args, approve_review=preview["review_sha256"])
        except ReviewError as failure:
            assert failure.code == "MR_TEST_INTERRUPTED", failure
        else:
            raise AssertionError("Expected injected failure")

    live = next_tip if phase == "outcome" else fixture.candidate
    assert fixture.git("rev-parse", REF) == live
    assert set(fixture.journal_json()) == set(records) | {txid+".intent.json"}
    before = fixture.snapshot()
    observation = fixture.reconcile(txid)
    assert observation["observed"] == ("candidate" if phase == "outcome" else "original")
    assert observation["journal_outcome"] is None
    fixed = fixture.reconcile(txid, record=True)
    assert fixed["journal_outcome"]["source"] == "observed"
    assert fixed["journal_outcome"]["status"] == ("promoted" if phase == "outcome" else "not_promoted")
    assert before == fixture.snapshot()
    assert all(fixture.journal_json()[key] == value for key, value in records.items())


if __name__ == "__main__":
    for phase in ("intent", "outcome"):
        item = JournalCLI()
        item.setUp()
        try:
            item.prepare()
            exercise(item, phase)
        finally:
            item.doCleanups()
    print("Rollback software interruption: durable intent before CAS, absent outcome after CAS, exact reconciliation on both.")
