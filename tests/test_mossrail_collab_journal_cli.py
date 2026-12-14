#!/usr/bin/env python3
"""Exercise managed merge review, promotion and reconciliation via real CLI."""
import hashlib
import json
import re
import subprocess

from test_mossrail_collab_merge import BRANCH, MergePlanCLI, PRIVATE, ROOT


ACTOR = "merge-reviewer"
PROJECT = "test-project"
REF = "refs/heads/mossrail/" + BRANCH


def json_file(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o600)


class JournalCLI(MergePlanCLI):
    def prepare(self):
        conflict = "rooms/local.json"
        theirs = {**self.incoming_files, conflict: b"chosen incoming position"}
        self.incoming = self.commit(theirs, "incoming conflict", self.base)
        result = {**self.local_files, conflict: theirs[conflict],
                  "rooms/incoming.json": theirs["rooms/incoming.json"]}
        del result["rooms/remove.json"]
        self.candidate = self.commit(result, "reviewed merge", self.local, self.incoming)
        self.paths = sorted(self.base_files.keys() | result.keys())
        self.plan_digest = self.plan(self.paths)["plan_sha256"]
        self.resolution = conflict + "=incoming"
        self.journal = self.home / "journal"
        self.journal.mkdir(mode=0o700)
        self.authority = self.home / "authority.json"

        trusted = self.promote(managed=False)["review"]["repository_sha256"]
        self.host = {
            "schema": "mossrail.collab-ref-authority/v1", "repository_sha256": trusted,
            "project": PROJECT, "actor": ACTOR, "branch": BRANCH, "operations": ["promote", "reconcile"],
        }
        json_file(self.authority, self.host)

    def command(self, subcommand, args, *, reject=False, managed=True):
        cmd = [str(ROOT / "mossrail"), "--workspace", str(self.bare), "collab", subcommand,
               "--branch", BRANCH,
               *(["--authority", str(self.authority), "--journal", str(self.journal)] if managed else []),
               *args]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=15)
        assert PRIVATE.decode() not in result.stdout + result.stderr
        if reject:
            assert result.returncode and not result.stdout, result
            return json.loads(result.stderr)["diagnostics"][0]
        assert not result.returncode and not result.stderr, result
        return json.loads(result.stdout)

    def promote(self, *, operator=ACTOR, approval=None, reject=False, managed=True):
        return self.command("merge-promote", [
            "--base", self.base, "--local", self.local, "--incoming", self.incoming,
            "--plan", self.plan_digest, "--candidate", self.candidate, "--resolve", self.resolution,
            "--operator", operator, *(word for path in self.paths for word in ("--path", path)),
            *([] if approval is None else ["--approve-review", approval]),
        ], reject=reject, managed=managed)

    def reconcile(self, tx, *, record=False, reject=False):
        return self.command("merge-reconcile", ["--transaction", tx, *(["--record"] if record else [])], reject=reject)

    def journal_snapshot(self):
        return {p.relative_to(self.journal).as_posix(): (p.stat().st_mode, None if p.is_dir() else p.read_bytes())
                for p in self.journal.rglob("*")}

    def journal_json(self):
        return {p: json.loads(raw) for p, (_, raw) in self.journal_snapshot().items() if p.endswith(".json")}


def exercise_cli(fixture):
    prior = fixture.snapshot()
    clean = fixture.journal_snapshot()
    review = fixture.promote()
    assert not review["promoted"] and review["ref_update"] is None
    assert review["journal_outcome"] is None
    assert review["review"]["operator_label"] == ACTOR
    assert review["review"]["ref"] == REF
    assert review["review"]["candidate_oid"] == fixture.candidate
    assert review["review"]["proof"]["scope"] == "whole-tree"
    assert review["review"]["operator_authenticated"] is False
    assert review["review"]["authority"]["actor"] == ACTOR
    assert review["review"]["authority"]["project"] == PROJECT
    assert re.fullmatch(r"[0-9a-f]{64}", review["review"]["authority"]["authority_sha256"])
    assert re.fullmatch(r"[0-9a-f]{64}", review["review"]["journal_sha256"])
    digest = review["review_sha256"]
    canonical = json.dumps(review["review"], sort_keys=True, ensure_ascii=True,
                           separators=(",", ":")).encode("ascii")
    assert digest == hashlib.sha256(canonical).hexdigest()
    assert review["transaction_id"] == digest
    assert fixture.promote(approval="0" * 64, reject=True)["code"] == "MR_COLLAB_MERGE_APPROVAL"
    assert fixture.promote(operator="another-actor", approval=digest, reject=True)["code"] == (
        "MR_COLLAB_REF_AUTHORITY_SCOPE"
    )
    json_file(fixture.authority, {**fixture.host, "project": "separate-project"})
    assert fixture.promote(approval=digest, reject=True)["code"] == "MR_COLLAB_MERGE_APPROVAL"
    json_file(fixture.authority, {**fixture.host, "repository_sha256": "0" * 64})
    assert fixture.promote(reject=True)["code"] == "MR_COLLAB_REF_AUTHORITY_SCOPE"
    json_file(fixture.authority, fixture.host)
    assert fixture.snapshot() == prior
    assert fixture.journal_snapshot() == clean

    promoted = fixture.promote(approval=digest)
    assert promoted["promoted"] and promoted["ref_update"]["changed"]
    assert promoted["review_sha256"] == digest
    tx = promoted["transaction_id"]
    assert tx == digest
    outcome = promoted["journal_outcome"]
    assert (outcome["status"], outcome["source"], outcome["observed_oid"]) == (
        "promoted", "cas", fixture.candidate
    )
    after = fixture.snapshot()
    assert set(after) == set(prior)
    assert {p for p in after if after[p] != prior[p]} == {REF}
    assert fixture.git("rev-parse", REF) == fixture.candidate

    journal = fixture.journal_snapshot()
    assert journal != clean
    assert all(mode & 0o077 == 0 for mode, _ in journal.values())
    intent_name, outcome_name = tx + ".intent.json", tx + ".outcome.json"
    records = fixture.journal_json()
    assert set(records) == {intent_name, outcome_name}, "Expected one durable intent and outcome"
    for record in records.values():
        assert PRIVATE.decode() not in json.dumps(record)
    assert fixture.reconcile(tx)["journal_outcome"] == outcome
    assert fixture.snapshot() == after and fixture.journal_snapshot() == journal
    assert fixture.reconcile(tx, record=True)["recorded"] is False
    assert fixture.snapshot() == after and fixture.journal_snapshot() == journal

    json_file(fixture.authority, {**fixture.host, "operations": ["promote"]})
    assert fixture.reconcile(tx, reject=True)["code"] == "MR_COLLAB_REF_AUTHORITY_SCOPE"
    json_file(fixture.authority, {**fixture.host, "project": "separate-project"})
    fixture.reconcile(tx, record=True, reject=True)
    json_file(fixture.authority, fixture.host)
    fixture.promote(approval=digest, reject=True)
    assert fixture.snapshot() == after and fixture.journal_snapshot() == journal

    # Simulate the state after the durable ref update but before recording
    # the outcome, in this disposable journal only.
    (fixture.journal / outcome_name).unlink()
    pending = fixture.journal_snapshot()
    observed = fixture.reconcile(tx)
    assert observed["observed"] == "candidate" and observed["journal_outcome"] is None and not observed["recorded"]
    assert fixture.journal_snapshot() == pending and fixture.snapshot() == after
    recorded = fixture.reconcile(tx, record=True)
    assert recorded["recorded"] and recorded["journal_outcome"]["status"] == "promoted"
    assert recorded["journal_outcome"]["source"] == "observed"
    recovered = fixture.journal_snapshot()
    assert set(recovered) == set(journal) and recovered[intent_name] == journal[intent_name]
    assert json.loads(recovered[outcome_name][1]) == recorded["journal_outcome"]
    assert fixture.snapshot() == after
    assert fixture.reconcile(tx, record=True)["recorded"] is False
    assert fixture.journal_snapshot() == recovered and fixture.snapshot() == after


if __name__ == "__main__":
    fixture = JournalCLI()
    fixture.setUp()
    try:
        fixture.prepare()
        exercise_cli(fixture)
    finally:
        fixture.doCleanups()
    print("Managed merge journal: scoped review, durable promotion, read-only pending reconciliation and idempotent record.")
