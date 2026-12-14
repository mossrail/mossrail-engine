"""Bound a trusted local merge promotion to immutable intent and outcome files."""
import hmac

from mossrail_access_policy import HEX64
from mossrail_collab_git import OID, need
from mossrail_collab_merge_promote import digest, identity, promote
from mossrail_collab_ref_authority import authorize
from mossrail_collab_ref_journal import identify_journal, open_journal
from mossrail_collab_refs import branch_name, locked_tip, read_tip, recheck, repository

INTENT = "mossrail.collab-ref-intent/v1"
SIGNED_INTENT = "mossrail.collab-ref-intent/v2"
ROLLBACK_INTENT = "mossrail.collab-ref-rollback-intent/v1"
OUTCOME = "mossrail.collab-ref-outcome/v1"
RECONCILE = "mossrail.collab-ref-reconcile/v1"
SCOPE = "MR_COLLAB_REF_AUTHORITY_SCOPE"
RECORD = "MR_COLLAB_REF_JOURNAL_RECORD"


def repository_sha256(repo):
    with repository(repo) as fds:
        recheck(repo, *fds)
        return digest([identity(fd) for fd in fds])


def approval_intent(intent, grant, operation, *, receipt=None):
    """Seal an intent shape to the current grant and an independently signed review."""
    signed = "approval_public_key" in grant
    need(signed == (receipt is not None), "MR_COLLAB_REF_SIGNATURE",
         "Signed ref authority requires an approval receipt; legacy authority does not accept one.")
    if not signed:
        return intent
    from mossrail_collab_ref_signature import verify_document
    receipt = verify_document(receipt, grant, operation, intent["transaction_id"], historical=False)
    return {**intent, "schema": SIGNED_INTENT, "approval_receipt": receipt}


def intent_for(review, *, receipt=None):
    intent = {
        "schema": INTENT,
        "transaction_id": digest(review),
        "repository_sha256": review["repository_sha256"],
        "journal_sha256": review["journal_sha256"],
        "authority": review["authority"],
        "ref": review["ref"],
        "original_oid": review["local_oid"],
        "candidate_oid": review["candidate_oid"],
        "verification_sha256": review["proof"]["verification_sha256"],
    }
    return approval_intent(intent, review["authority"], "promote", receipt=receipt)


def outcome_for(intent, status, source):
    """For either intent schema, promoted means the candidate pin took effect.

    source=cas records the writer's result; observed records later recovery
    at one of the intent pins, not proof of who changed the ref or when.
    For rollback the candidate is the corrective tip, not the old base.
    """
    return {
        "schema": OUTCOME,
        "transaction_id": intent["transaction_id"],
        "intent_sha256": digest(intent),
        "status": status,
        "source": source,
        "observed_oid": intent["candidate_oid" if status == "promoted" else "original_oid"],
    }


def managed_promote(repo, branch, *args, operator, approve_review,
                    authority_file, journal_path, receipt_path=None):
    branch = branch_name(branch)
    repo_id = repository_sha256(repo)
    grant = authorize(authority_file, repo, branch, "promote", repo_id)
    need(grant["actor"] == operator, SCOPE, "Requested operator does not match the host grant.")
    journal_id = identify_journal(journal_path, repo)

    def bind(review):
        live = authorize(authority_file, repo, branch, "promote", repo_id)
        need(review["repository_sha256"] == repo_id and live == grant, SCOPE,
             "Host grant does not match the repository and requested operator.")
        need(identify_journal(journal_path, repo) == journal_id, RECORD,
             "Private journal changed since this review started.")
        return {**review, "authority": grant, "journal_sha256": journal_id}

    preview = promote(repo, branch, *args, operator=operator, bind_review=bind)
    txid = preview["review_sha256"]
    if approve_review is None:
        need(receipt_path is None, "MR_COLLAB_REF_SIGNATURE",
             "An approval receipt is only accepted when applying an exact review.")
        return {**preview, "transaction_id": txid, "journal_outcome": None}
    need(type(approve_review) is str and HEX64.fullmatch(approve_review)
         and hmac.compare_digest(txid, approve_review), "MR_COLLAB_MERGE_APPROVAL",
         "The fully revalidated merge does not match the approved review.")
    receipt = None
    if receipt_path is not None:
        from mossrail_collab_ref_signature import verify
        receipt = verify(receipt_path, grant, "promote", txid)
    pending = intent_for(preview["review"], receipt=receipt)
    with open_journal(journal_path, repo) as log:
        need(log.identity == journal_id, RECORD, "Private journal changed since review.")
        need(log.get(txid, "intent") is None and log.get(txid, "outcome") is None, RECORD,
             "A transaction already exists; inspect its outcome or reconcile it.")
        def stage(review):
            # Called with both locks held, after staging the exact ref pin, before rename.
            need(intent_for(bind(review), receipt=receipt) == pending, RECORD,
                 "The reviewed intent changed before staging.")
            log.put(txid, "intent", pending)
            # A grant or directory replacement while syncing stops the ref write.
            need(intent_for(bind(review), receipt=receipt) == pending, RECORD,
                 "Host grant or journal changed while syncing the intent.")

        result = promote(repo, branch, *args, operator=operator, approve_review=approve_review,
                         bind_review=bind, before_replace=stage)
        outcome = outcome_for(pending, "promoted", "cas")
        log.put(txid, "outcome", outcome)
    return {**result, "transaction_id": txid, "journal_outcome": outcome}


def inspect_intent(log, transaction, repo_id, journal_id, grant, branch):
    branch = branch_name(branch)
    need(type(transaction) is str and HEX64.fullmatch(transaction), RECORD,
         "Supply a complete transaction digest.")
    need(log.identity == journal_id, RECORD, "Private journal changed during recovery.")
    intent = log.get(transaction, "intent")
    fields = {"schema", "transaction_id", "repository_sha256", "journal_sha256", "authority",
              "ref", "original_oid", "candidate_oid", "verification_sha256"}
    need(type(intent) is dict and intent.get("transaction_id") == transaction, RECORD,
         "Expected the immutable intent for this exact transaction.")
    schema = intent.get("schema")
    signed = "approval_public_key" in grant
    rollback = "source_transaction" in intent
    schema_fields = fields | ({"source_transaction"} if rollback else set())
    expected_schema = ROLLBACK_INTENT if rollback else INTENT
    if signed:
        schema_fields |= {"approval_receipt"}
        expected_schema = SIGNED_INTENT
    need(schema == expected_schema and set(intent) == schema_fields
         and (not rollback or (
             type(intent["source_transaction"]) is str
             and HEX64.fullmatch(intent["source_transaction"])
             and intent["source_transaction"] != transaction)),
         RECORD, "Expected a supported immutable transaction intent.")
    need(intent["authority"] == grant and intent["repository_sha256"] == repo_id
         and intent["journal_sha256"] == journal_id
         and intent["ref"] == "refs/heads/mossrail/" + branch, SCOPE,
         "Host grant cannot inspect this intent.")
    need(all(type(intent[k]) is str and OID.fullmatch(intent[k]) and intent[k] != "0"*40
             for k in ("original_oid", "candidate_oid"))
         and intent["original_oid"] != intent["candidate_oid"]
         and type(intent["verification_sha256"]) is str
         and HEX64.fullmatch(intent["verification_sha256"]), RECORD,
         "Intent does not carry valid distinct pins and proof.")
    if signed:
        from mossrail_collab_ref_signature import verify_document
        verify_document(intent["approval_receipt"], grant, "rollback" if rollback else "promote",
                        transaction, historical=True)
    outcome = log.get(transaction, "outcome")
    if outcome is not None:
        need(outcome in [outcome_for(intent, status, source) for status, source in (
            ("promoted", "cas"), ("promoted", "observed"), ("not_promoted", "observed")
        )], RECORD, "Journal outcome does not match its immutable intent.")
    return intent, outcome


def reconcile(repo, branch, authority_file, journal_path, transaction, *, record=False):
    branch = branch_name(branch)
    need(type(transaction) is str and HEX64.fullmatch(transaction), RECORD,
         "Supply a complete transaction digest.")
    repo_id = repository_sha256(repo)
    grant = authorize(authority_file, repo, branch, "reconcile", repo_id)
    journal_id = identify_journal(journal_path, repo)

    def observe(tip, intent, prior, log):
        need(repository_sha256(repo) == repo_id
             and authorize(authority_file, repo, branch, "reconcile", repo_id) == grant,
             SCOPE, "Host grant or repository changed while observing this ref.")
        observed = ("original" if tip == intent["original_oid"] else
                    "candidate" if tip == intent["candidate_oid"] else "neither")
        wrote = False
        if record and prior is None:
            need(observed != "neither", "MR_COLLAB_REF_JOURNAL_UNCERTAIN",
                 "The ref matches neither intent pin. Nothing was written.")
            prior = outcome_for(intent, "promoted" if observed == "candidate" else "not_promoted",
                                "observed")
            log.put(transaction, "outcome", prior)
            wrote = True
        return {"schema": RECONCILE, "transaction_id": transaction, "ref": intent["ref"],
                "observed_oid": tip, "observed": observed, "recorded": wrote,
                "journal_outcome": prior}

    with open_journal(journal_path, repo, read_only=not record) as log:
        intent, prior = inspect_intent(log, transaction, repo_id, journal_id, grant, branch)
        if record:
            with locked_tip(repo, branch, sync_namespace=True) as tip:
                return observe(tip, intent, prior, log)
        tip = read_tip(repo, branch)
        need(inspect_intent(log, transaction, repo_id, journal_id, grant, branch) == (intent, prior), RECORD, "Journal changed during read-only observation.")
        return observe(tip, intent, prior, log)
