"""Independently check a signed, already-applied local merge and its reviewed tree."""
import hashlib
import hmac
import os
from pathlib import Path

from asset_inventory import InventoryError, descend, file_fd, project_root, relparts
from mossrail_access_policy import HEX64
from mossrail_collab_ancestry import _parents, verify_fast_forward
from mossrail_collab_git import Loose, ReviewError, need, sha256
from mossrail_collab_merge import SCHEMA as PLAN_SCHEMA, check_tip, decision, scope_for
from mossrail_collab_merge_full import SCHEMA as PROOF_SCHEMA
from mossrail_collab_merge_promote import digest, identity
from mossrail_collab_ref_authority import authorize
from mossrail_collab_ref_journal import identify_journal, open_journal
from mossrail_collab_ref_transaction import inspect_intent
from mossrail_collab_refs import branch_name, pin, recheck, repository
from mossrail_collab_tree_inventory import inventory
from mossrail_document import Fault, decode

SCHEMA = "mossrail.governance-attestation/v1"
REPORT = "mossrail.governance-attestation-report/v1"
SCOPE = "MR_GOVERNANCE_SCOPE"
REVIEW = "MR_GOVERNANCE_REVIEW"
OUTCOME = "MR_GOVERNANCE_OUTCOME"
TIP = "MR_GOVERNANCE_TIP"
LIMIT = 2 * 1024 * 1024
FIELDS = {"schema", "repository", "authority", "journal", "branch", "transaction", "review", "expected_tip"}
REVIEW_FIELDS = {"operator_label", "operator_authenticated", "repository_sha256", "ref", "base_oid",
                 "local_oid", "incoming_oid", "candidate_oid", "plan_sha256", "proof", "authority",
                 "journal_sha256"}


def path_for(root, selection):
    try:
        return root.joinpath(*relparts(selection))
    except InventoryError as exc:
        raise ReviewError(SCOPE, "Use explicit paths within the selected local workspace.") from exc


def read_review(root_fd, relative, txid):
    try:
        parts = relparts(relative)
        with descend(root_fd, parts[:-1]) as folder, file_fd(folder, parts[-1]) as (fd, info):
            need(0 < info.st_size <= LIMIT, REVIEW, "The review document exceeds the audit byte limit.")
            with os.fdopen(os.dup(fd), "rb") as stream:
                data = stream.read(info.st_size+1)
            need(len(data) == info.st_size, REVIEW, "The exact review bytes could not be read.")
        value = decode(data)
    except (Fault, InventoryError, OSError) as exc:
        raise ReviewError(REVIEW, "Expected a bounded, well-formed local review without links.") from exc
    if type(value) is dict and "review" in value:
        need(value.get("review_sha256") == txid, REVIEW, "The review wrapper reports a different transaction.")
        value = value["review"]
    need(type(value) is dict and value.keys() == REVIEW_FIELDS and hmac.compare_digest(digest(value), txid),
         REVIEW, "Review bytes do not match the exact signed transaction digest.")
    return value


def verify_tree(objects, review):
    """Recompute whole-tree approval without requiring the old ref to remain current."""
    code = "MR_GOVERNANCE_TREE"
    base, local, incoming, candidate = (pin(review[name]) for name in
                                       ("base_oid", "local_oid", "incoming_oid", "candidate_oid"))
    verify_fast_forward(base, local, objects)
    verify_fast_forward(base, incoming, objects)
    store = Loose(objects)
    need(_parents(store.read(candidate, "commit")) == [local, incoming], code,
         "Candidate parent order differs from the approved review.")
    tree_ids = [store.root_tree(oid) for oid in (base, local, incoming, candidate)]
    before, ours, theirs, result = [inventory(store, tree) for tree in tree_ids]
    proof = review["proof"]
    need(type(proof) is dict and type(proof.get("rows")) is list and all(
        type(row) is dict and "path" in row for row in proof["rows"]), code, "Invalid review proof rows.")
    scope = scope_for([row["path"] for row in proof["rows"]])
    reviewed = {row["path"]: row.get("selected") for row in proof["rows"]}
    plan_rows, proof_rows, selections = [], [], {}
    for path, parts in scope:
        prev, own, other = [store.baseline(tree, parts) for tree in tree_ids[:3]]
        classification = decision(prev, own, other)
        selected = reviewed[path]
        need(classification != "blocked" and selected in ("local", "incoming") and
             (classification == "conflict" or selected == ("incoming" if classification == "incoming-only" else "local")),
             code, "Review selected an invalid side.")
        entry = own if selected == "local" else other
        plan_rows.append({"path": path, "decision": classification, "base": prev, "local": own, "incoming": other})
        proof_rows.append({"path": path, "decision": classification, "selected": selected,
                           "kind": entry["kind"], **({"sha256": entry["sha256"]} if "sha256" in entry else {})})
        selections[path] = selected
    plan = {"schema": PLAN_SCHEMA, "ref": review["ref"], "base_oid": base, "local_oid": local,
            "incoming_oid": incoming, "rows": plan_rows,
            "conflicts": sum(row["decision"] == "conflict" for row in plan_rows), "blocked": 0}
    need(review["plan_sha256"] == digest(plan), code, "Reconstructed merge plan does not match its pin.")
    all_paths = before.keys() | ours.keys() | theirs.keys()
    for path in all_paths:
        parent, _, _ = path.rpartition("/")
        while parent:
            need(parent not in all_paths, code, "Cross-tree file and directory transitions are outside audit scope.")
            parent, _, _ = parent.rpartition("/")
    changed = {p for p in all_paths if ours.get(p) != before.get(p) or theirs.get(p) != before.get(p)}
    need(changed <= selections.keys(), code, "Whole-tree proof omits changed paths.")
    expected = {}
    for path in all_paths:
        source = theirs if selections.get(path) == "incoming" else ours
        if path in source:
            expected[path] = source[path]
    need(result == expected, code, "Candidate tree no longer reproduces the reviewed choices.")
    for blob in sorted({oid for _, oid in result.values()}):
        store.read(blob, "blob")
    computed = {"schema": PROOF_SCHEMA, "ref": review["ref"], "base_oid": base,
                "local_oid": local, "incoming_oid": incoming, "candidate_oid": candidate,
                "plan_sha256": review["plan_sha256"], "scope": "whole-tree", "reviewed_paths": len(scope),
                "changed_paths": len(changed), "candidate_files": len(result), "rows": proof_rows}
    proof_sha = digest(computed)
    need(proof == {**computed, "verification_sha256": proof_sha}, code,
         "Whole-tree verification receipt does not reproduce.")
    return {"tree_oid": tree_ids[-1], "files": len(result), "changed_paths": len(changed),
            "verification_sha256": proof_sha}


def run(root, spec):
    need(type(spec) is dict and spec.keys() == FIELDS and spec["schema"] == SCHEMA
         and type(spec["transaction"]) is str and HEX64.fullmatch(spec["transaction"]),
         SCOPE, "Expected a versioned local promotion attestation plan.")
    branch = branch_name(spec["branch"])
    expected_tip, txid = pin(spec["expected_tip"]), spec["transaction"]
    root = Path(os.path.abspath(root))
    repo, authority, journal = (path_for(root, spec[key]) for key in ("repository", "authority", "journal"))
    try:
        with project_root(root) as workspace_fd:
            review = read_review(workspace_fd, spec["review"], txid)
        with repository(repo) as (bare, namespace, objects):
            repo_id = digest([identity(fd) for fd in (bare, namespace, objects)])
            grant = authorize(authority, repo, branch, "promote", repo_id)
            need("approval_public_key" in grant, SCOPE, "Attestation requires signed v2 host authority.")
            journal_id = identify_journal(journal, repo)
            with open_journal(journal, repo, read_only=True) as log:
                intent, outcome = inspect_intent(log, txid, repo_id, journal_id, grant, branch)
                need("source_transaction" not in intent and type(outcome) is dict
                     and outcome["status"] == "promoted" and outcome["source"] == "cas",
                     OUTCOME, "A completed writer-recorded promotion is required; observed recovery is not equivalent.")
                need(expected_tip == intent["candidate_oid"], TIP, "The expected revision is not the audited candidate.")
                need(review["authority"] == grant and review["operator_label"] == grant["actor"]
                     and review["operator_authenticated"] is False and review["repository_sha256"] == repo_id
                     and review["journal_sha256"] == journal_id and review["ref"] == intent["ref"]
                     and review["local_oid"] == intent["original_oid"] and review["candidate_oid"] == expected_tip,
                     REVIEW, "Reviewed attribution, scope or pins differ from the signed intent.")
                check_tip(namespace, branch, expected_tip)
                proof = verify_tree(objects, review)
                need(proof["verification_sha256"] == intent["verification_sha256"], REVIEW,
                     "The audited tree does not match the stored intent proof.")
                recheck(repo, bare, namespace, objects)
                check_tip(namespace, branch, expected_tip)
                need(authorize(authority, repo, branch, "promote", repo_id) == grant
                     and identify_journal(journal, repo) == journal_id
                     and inspect_intent(log, txid, repo_id, journal_id, grant, branch) == (intent, outcome),
                     SCOPE, "Host policy or immutable evidence changed while checking.")
    except InventoryError as exc:
        raise ReviewError(SCOPE, "Local workspace scope could not be opened without links.") from exc
    return {"schema": REPORT, "verified": True, "transaction_id": txid, "ref": intent["ref"],
            "repository_sha256": repo_id, "journal_sha256": journal_id, "tip_oid": expected_tip,
            "original_oid": intent["original_oid"], "proof": proof,
            "attribution": {"actor": grant["actor"], "actor_basis": "local-host-authority-label",
                            "approval_key_fingerprint_sha256": hashlib.sha256(bytes.fromhex(
                                grant["approval_public_key"])).hexdigest(),
                            "approval_basis": "verified-pinned-ed25519-signature",
                            "approval_scope": "exact-reviewed-promotion",
                            "independent_people_verified": False},
            "outcome": "writer-recorded-cas", "changed": False}
