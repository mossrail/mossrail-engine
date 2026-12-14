"""Reverse one journaled merge by advancing to a prebuilt corrective commit."""
import hmac

from mossrail_access_policy import HEX64
from mossrail_collab_git import need
from mossrail_collab_merge_promote import digest, identity
from mossrail_collab_ref_authority import authorize
from mossrail_collab_ref_journal import identify_journal, open_journal
from mossrail_collab_ref_rollback_proof import verify_reverse
from mossrail_collab_ref_transaction import (
    INTENT, RECORD, ROLLBACK_INTENT, SIGNED_INTENT, SCOPE, approval_intent,
    inspect_intent, outcome_for, repository_sha256,
)
from mossrail_collab_refs import branch_name, fast_forward, pin, read_tip, recheck, repository

SCHEMA = "mossrail.collab-ref-rollback/v1"
REVIEW = "mossrail.collab-ref-rollback-review/v1"
SOURCE = "MR_COLLAB_REF_ROLLBACK_SOURCE"
APPROVAL = "MR_COLLAB_REF_ROLLBACK_APPROVAL"
CONFLICT = "MR_COLLAB_REF_CONFLICT"


def rollback(repo, branch, authority_file, journal_path, transaction, corrective,
             *, approve_review=None, receipt_path=None):
    """Preview only or append a reviewed corrective fast-forward and journal it."""
    branch, corrective = branch_name(branch), pin(corrective)
    need(type(transaction) is str and HEX64.fullmatch(transaction), SOURCE,
         "Supply the full digest of the earlier managed merge transaction.")
    need(approve_review is None or (type(approve_review) is str and HEX64.fullmatch(approve_review)),
         APPROVAL, "Supply the exact SHA-256 of the rollback review.")
    need(receipt_path is None or approve_review is not None, 'MR_COLLAB_REF_SIGNATURE',
         'A receipt requires exact review approval.')
    repo_id = repository_sha256(repo)
    grant = authorize(authority_file, repo, branch, "rollback", repo_id)
    journal_id = identify_journal(journal_path, repo)

    def source(log):
        intent, outcome = inspect_intent(log, transaction, repo_id, journal_id, grant, branch)
        need(intent["schema"] in (INTENT, SIGNED_INTENT) and "source_transaction" not in intent
             and outcome is not None and outcome["status"] == "promoted",
             SOURCE, "Rollback requires a completed managed merge; a corrective transaction is not a source.")
        return intent, outcome

    def confirm_host():
        need(repository_sha256(repo) == repo_id
             and authorize(authority_file, repo, branch, "rollback", repo_id) == grant,
             SCOPE, "Host grant or repository changed since review.")
        need(identify_journal(journal_path, repo) == journal_id, RECORD,
             "Private journal changed since review.")

    def build(log, objects):
        intent, outcome = source(log)
        original, expected = intent["original_oid"], intent["candidate_oid"]
        return {"schema": REVIEW, "source_transaction": transaction,
                "source_intent_sha256": digest(intent), "source_outcome_sha256": digest(outcome),
                "repository_sha256": repo_id, "journal_sha256": journal_id, "authority": grant,
                "ref": intent["ref"], "expected_oid": expected, "restored_from_oid": original,
                "corrective_oid": corrective,
                "proof": verify_reverse(objects, original, expected, corrective)}

    with open_journal(journal_path, repo, read_only=True) as log:
        with repository(repo) as fds:
            need(digest([identity(fd) for fd in fds]) == repo_id, SCOPE,
                 "Repository changed since opening the source journal.")
            original_source = source(log)
            expected = original_source[0]["candidate_oid"]
            need(read_tip(repo, branch) == expected, CONFLICT,
                 "The branch no longer points to the exact recorded merge.")
            review = build(log, fds[2])
            recheck(repo, *fds)
            confirm_host()
            need(read_tip(repo, branch) == expected and source(log) == original_source, CONFLICT,
                 "The recorded merge or current tip changed during review.")

    txid = digest(review)
    response = {"schema": SCHEMA, "review": review, "review_sha256": txid,
                "transaction_id": txid, "rolled_back": False, "ref_update": None,
                "journal_outcome": None}
    if approve_review is None:
        return response
    need(hmac.compare_digest(txid, approve_review), APPROVAL,
         "The exact reviewed corrective advance does not match approval.")

    receipt = None
    if receipt_path is not None:
        from mossrail_collab_ref_signature import verify
        receipt = verify(receipt_path, grant, "rollback", txid)
    base_intent = {"schema": ROLLBACK_INTENT, "transaction_id": txid,
               "source_transaction": transaction,
               "repository_sha256": repo_id, "journal_sha256": journal_id, "authority": grant,
               "ref": review["ref"], "original_oid": expected, "candidate_oid": corrective,
               "verification_sha256": review["proof"]["proof_sha256"]}
    pending = approval_intent(base_intent, grant, "rollback", receipt=receipt)
    with open_journal(journal_path, repo) as log:
        need(log.identity == journal_id and log.get(txid, "intent") is None
             and log.get(txid, "outcome") is None, RECORD,
             "Corrective transaction already exists or journal changed; inspect before retrying.")
        check = None

        def verify(actual, target, objects):
            nonlocal check
            confirm_host()
            need((actual, target) == (expected, corrective), CONFLICT,
                 "The current ref or corrective pin differs from the reviewed advance.")
            check = build(log, objects)
            need(check == review, APPROVAL, "The corrective tree or source transaction changed.")
            return True

        def stage():
            need(check == review and source(log) == original_source, APPROVAL,
                 "Source transaction changed before corrective write.")
            confirm_host()
            approval_intent(base_intent, grant, "rollback", receipt=receipt)
            log.put(txid, "intent", pending)
            confirm_host()
            approval_intent(base_intent, grant, "rollback", receipt=receipt)
            need(source(log) == original_source, APPROVAL,
                 "Source transaction changed while syncing the corrective intent.")

        changed = fast_forward(repo, branch, expected, corrective, verify_fast_forward=verify,
                               commit=True, before_replace=stage)
        outcome = outcome_for(pending, "promoted", "cas")
        log.put(txid, "outcome", outcome)
    return {**response, "rolled_back": changed["changed"], "ref_update": changed,
            "journal_outcome": outcome}
