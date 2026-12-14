#!/usr/bin/env python3
"""Offline whole-tree merge promotion, exact confirmation and scoped ref CAS."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import subprocess

from test_mossrail_collab_merge import BRANCH, MergePlanCLI, PRIVATE, ROOT


def main():
    fixture = MergePlanCLI()
    fixture.setUp()
    try:
        conflict = "rooms/local.json"
        incoming_files = {**fixture.incoming_files, conflict: b"incoming choice"}
        incoming = fixture.commit(incoming_files, "incoming conflict", fixture.base)
        choices = {**fixture.local_files, conflict: incoming_files[conflict],
                   "rooms/incoming.json": incoming_files["rooms/incoming.json"]}
        del choices["rooms/remove.json"]
        candidate = fixture.commit(choices, "merge choice A", fixture.local, incoming)
        other = fixture.commit(choices, "merge choice B", fixture.local, incoming)
        paths = sorted(fixture.base_files.keys() | choices.keys())
        plan = fixture.plan(paths, incoming=incoming)["plan_sha256"]
        ref = "refs/heads/mossrail/" + BRANCH
        args = [str(ROOT / "mossrail"), "--workspace", str(fixture.bare), "collab", "merge-promote",
                "--branch", BRANCH, "--base", fixture.base, "--local", fixture.local,
                "--incoming", incoming, "--plan", plan, "--resolve", conflict + "=incoming",
                *(word for path in paths for word in ("--path", path))]
        initial = fixture.snapshot()

        def call(selected=candidate, approval=None, operator="local-reviewer"):
            result = subprocess.run(
                [*args, "--candidate", selected, "--operator", operator,
                 *([] if approval is None else ["--approve-review", approval])],
                cwd=ROOT, capture_output=True, text=True, timeout=15,
            )
            assert PRIVATE.decode() not in result.stdout + result.stderr
            if result.returncode:
                assert not result.stdout, result
                return None, json.loads(result.stderr)["diagnostics"][0]["code"]
            assert not result.stderr, result
            receipt = json.loads(result.stdout)
            assert set(receipt) == {"schema", "review", "review_sha256", "promoted", "ref_update"}
            assert receipt["schema"] == "mossrail.collab-merge-promotion/v1"
            canonical = json.dumps(receipt["review"], sort_keys=True, ensure_ascii=True,
                                   separators=(",", ":")).encode("ascii")
            assert receipt["review_sha256"] == hashlib.sha256(canonical).hexdigest()
            return receipt, None

        def review(which):
            receipt, error = call(which)
            assert not error and not receipt["promoted"] and receipt["ref_update"] is None
            assert receipt["review"]["candidate_oid"] == which
            assert receipt["review"]["ref"] == ref
            assert receipt["review"]["proof"]["scope"] == "whole-tree"
            assert receipt["review"]["operator_label"] == "local-reviewer"
            assert receipt["review"]["operator_authenticated"] is False
            assert fixture.snapshot() == initial
            return receipt["review_sha256"]

        approved = (review(candidate), review(other))
        assert approved[0] != approved[1]
        for selected, approval, operator in [(candidate, "0" * 64, "local-reviewer"),
                                             (candidate, approved[1], "local-reviewer"),
                                             (candidate, approved[0], "other-reviewer")]:
            assert call(selected, approval, operator) == (None, "MR_COLLAB_MERGE_APPROVAL")
            assert fixture.snapshot() == initial

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(call, selected, code)
                       for selected, code in zip((candidate, other), approved)]
            outcomes = [future.result(timeout=20) for future in futures]
        winners = [receipt for receipt, error in outcomes if error is None]
        assert len(winners) == 1, outcomes
        assert winners[0]["promoted"] is True and winners[0]["ref_update"]["changed"] is True
        assert fixture.git("rev-parse", ref) == winners[0]["review"]["candidate_oid"]
        final = fixture.snapshot()
        assert set(final) == set(initial), "Unexpected files or lock remnants"
        assert {path for path in initial if initial[path] != final[path]} == {ref}

        # An explicit retry with the now-obsolete base must continue to fail.
        assert call(candidate, approved[0])[0] is None
        assert fixture.snapshot() == final
    finally:
        fixture.doCleanups()
    print("Merge promotion: read-only exact review, approval mismatch and stale rejection, one concurrent CAS winner.")


if __name__ == "__main__":
    main()
