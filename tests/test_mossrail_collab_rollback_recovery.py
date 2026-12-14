#!/usr/bin/env python3
"""Exercise competing corrective descendants and recovery of pending rollback."""
from concurrent.futures import ThreadPoolExecutor
import json

from test_mossrail_collab_journal_cli import JournalCLI, REF, json_file


def exercise(fixture):
    json_file(fixture.authority, {**fixture.host, "operations": ["promote", "reconcile", "rollback"]})
    promoted = fixture.promote(approval=fixture.promote()["review_sha256"])
    source_tx = promoted["transaction_id"]
    corrections = [fixture.commit(fixture.local_files, title, fixture.candidate)
                   for title in ("restore as reviewed A", "restore as reviewed B")]
    third = fixture.commit(fixture.local_files, "third local state", corrections[0])
    initial = fixture.snapshot()
    records_before = fixture.journal_json()

    def rollback(corrective, approval=None, *, reject=False):
        return fixture.command("merge-rollback", [
            "--transaction", source_tx, "--corrective", corrective,
            *([] if approval is None else ["--approve-review", approval]),
        ], reject=reject)

    reviews = [rollback(corrective) for corrective in corrections]
    assert all(not review["rolled_back"] for review in reviews)
    assert reviews[0]["transaction_id"] != reviews[1]["transaction_id"]
    assert fixture.snapshot() == initial
    assert fixture.journal_json() == records_before

    def compete(index):
        try:
            return rollback(corrections[index], reviews[index]["review_sha256"])
        except AssertionError as failure:
            # Journal or ref contention must be a normal refusal, not a crash.
            cmd_result = failure.args[0]
            assert cmd_result.returncode == 2 and not cmd_result.stdout
            code = json.loads(cmd_result.stderr)["diagnostics"][0]["code"]
            assert code.startswith("MR_COLLAB_REF_"), code
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(compete, (0, 1)))
    winners = [row for row in results if row is not None and row["rolled_back"]]
    assert len(winners) == 1, results
    idx = results.index(winners[0])
    corrective, tx = corrections[idx], winners[0]["transaction_id"]
    assert fixture.git("rev-parse", REF) == corrective
    assert fixture.git("rev-parse", corrective + "^") == fixture.candidate
    assert fixture.git("rev-parse", corrective + "^{tree}") == fixture.git("rev-parse", fixture.local + "^{tree}")
    final = fixture.snapshot()
    assert set(initial) == set(final) and {p for p in initial if initial[p] != final[p]} == {REF}
    records = fixture.journal_json()
    assert set(records) == set(records_before) | {tx + ".intent.json", tx + ".outcome.json"}
    assert all(records[k] == v for k, v in records_before.items())
    intent = records[tx + ".intent.json"]
    assert intent["source_transaction"] == source_tx
    assert (intent["original_oid"], intent["candidate_oid"]) == (fixture.candidate, corrective)

    rollback(corrective, reviews[idx]["review_sha256"], reject=True)
    assert fixture.snapshot() == final and fixture.journal_json() == records

    # Model crashes between intent and outcome in the disposable fixture.
    # Only fixture setup moves Git tips directly; reconcile must never do so.
    outcome = fixture.journal / (tx + ".outcome.json")
    for tip, observed, expected_status in [
        (fixture.candidate, "original", "not_promoted"),
        (third, "neither", None),
        (corrective, "candidate", "promoted"),
    ]:
        if outcome.exists():
            outcome.unlink()
        fixture.git("update-ref", REF, tip)
        exact_git = fixture.snapshot()
        pending = fixture.journal_snapshot()
        review = fixture.reconcile(tx)
        assert review["observed"] == observed and review["observed_oid"] == tip
        assert review["journal_outcome"] is None and not review["recorded"]
        assert fixture.snapshot() == exact_git and fixture.journal_snapshot() == pending
        if expected_status is None:
            denied = fixture.reconcile(tx, record=True, reject=True)
            assert denied["code"] == "MR_COLLAB_REF_JOURNAL_UNCERTAIN"
            assert fixture.journal_snapshot() == pending
        else:
            recovered = fixture.reconcile(tx, record=True)
            assert recovered["recorded"]
            assert recovered["journal_outcome"]["status"] == expected_status
            assert recovered["journal_outcome"]["source"] == "observed"
            assert not fixture.reconcile(tx, record=True)["recorded"]
            assert json.loads(outcome.read_bytes()) == recovered["journal_outcome"]
        assert fixture.snapshot() == exact_git
        assert fixture.journal_json()[tx + ".intent.json"] == intent


if __name__ == "__main__":
    fixture = JournalCLI()
    fixture.setUp()
    try:
        fixture.prepare()
        exercise(fixture)
    finally:
        fixture.doCleanups()
    print("Managed rollback recovery: one corrective CAS, exact history/tree, original/candidate/third pending reconciliation.")
