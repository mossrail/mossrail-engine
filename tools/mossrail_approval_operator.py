"""Trusted-host review and one-use receipt issuance; never runs the edit.

Imported arguments only describe a proposed project edit. The operator
provides project/actor, policy, expiry, key, inbox and explicit review digest.
"""
from pathlib import Path
import hmac
import os

from mossrail_access_policy import (
    APPROVAL_SECONDS, HEX64, AccessPolicyError, canonical, epoch,
    request_digest, seal_approval, valid_key,
)
from mossrail_approval_inbox import ApprovalInbox, InboxError
from mossrail_bounded_engine import PIN
from mossrail_document import (
    TX, Fault, Workspace, actor_label, changes, decode, encode, fail, graph,
    read_at, require_rev, revision, sha,
)
from mossrail_managed_session import ManagedSession, _read_owned
from mossrail_scene_audit import projection, verified_snapshot

SCHEMA = "mossrail.approval-operator/v1"
PARAMS = {
    "scene.apply": {"path", "expected_revision", "operations"},
    "scene.revert": {"path", "expected_revision", "transaction"},
}
RECEIPT_FIELDS = {"schema", "transaction", "path", "before", "after", "actor", "operations", "reverts"}
MAX_AFFECTED = 24


def authorized(session, method, params):
    try:
        intent = session.policy.grant(method, params, project=session.project,
                                      actor=session.actor, write_session=True)
    except AccessPolicyError as exc:
        raise Fault(exc.code, str(exc)) from exc
    if not (intent.writes and intent.destructive):
        fail("MR_APPROVAL_OPERATOR_INTENT", "This edit does not require a destructive-operation approval.")


def apply_preview(work, request):
    # Use the exact write planner through its non-mutating entry point.
    plan = work.apply(**request, dry_run=True)
    if not plan["changed"]:
        fail("MR_APPROVAL_OPERATOR_NO_CHANGE", "The proposed operation does not change the scene.")
    base = work.read(request["path"])[0]
    require_rev(plan["before"], sha(base))
    # Recreate the exact bytes so the displayed effect comes from the native
    # before/after graphs, not labels or requested changes in isolation.
    target = encode(changes(decode(base), request["operations"]))
    require_rev(plan["after"], sha(target))
    return base, target


def revert_preview(work, request):
    path, tx = request["path"], request["transaction"]
    if not isinstance(tx, str) or not TX.fullmatch(tx):
        fail("MR_TRANSACTION", "Invalid transaction ID.")
    try:
        with work.read_journal(path) as folder:
            try:
                os.stat("pending.json", dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                fail("MR_JOURNAL", "Pending scene recovery must be resolved before reviewing a revert.")
            base = work.read(path)[0]
            current = sha(base)
            require_rev(request["expected_revision"], current)
            record = decode(read_at(folder, "r-" + tx + ".json", 16384, private_link=True)[0])
            if (type(record) is not dict or set(record) != RECEIPT_FIELDS
                    or type(record["schema"]) is not int or record["schema"] != 1
                    or record["path"] != path or record["transaction"] != tx
                    or type(record["operations"]) is not int or not 0 <= record["operations"] <= 256
                    or (record["reverts"] is not None and
                        (not isinstance(record["reverts"], str) or not TX.fullmatch(record["reverts"])))
                    or (record["operations"] == 0) != (record["reverts"] is not None)):
                fail("MR_JOURNAL", "Invalid committed scene journal receipt.")
            actor_label(record["actor"])
            revision(record["before"])
            revision(record["after"])
            if record["after"] != current:
                fail("MR_REVERT_CONFLICT", "Revert requires the exact current result of the selected transaction.")
            target = verified_snapshot(folder, record)
            if target == base:
                fail("MR_APPROVAL_OPERATOR_NO_CHANGE", "The proposed revert does not change the scene.")
            require_rev(current, sha(work.read(path)[0]))
    except FileNotFoundError as exc:
        raise Fault("MR_TRANSACTION", "No matching committed scene transaction was found.") from exc
    return base, target


def summarize(work, method, request, base, target):
    prior, left_settings = projection(*graph(work.engine, base, work.native_pin))
    newer, right_settings = projection(*graph(work.engine, target, work.native_pin))
    removed, added = prior.keys() - newer.keys(), newer.keys() - prior.keys()
    changed = {node for node in prior.keys() & newer.keys() if prior[node] != newer[node]}
    affected = sorted(removed | added | changed)
    rows = request.get("operations", ())
    summary = {
        "operations": len(rows),
        "kinds": sorted({row["op"] for row in rows}) if method == "scene.apply" else ["revert"],
        "nodes": {"before": len(prior), "after": len(newer), "added": len(added),
                  "removed": len(removed), "changed": len(changed)},
        "affected_nodes": affected[:MAX_AFFECTED],
        "affected_nodes_truncated": len(affected) > MAX_AFFECTED,
        "settings_changed": sorted(k for k in left_settings if left_settings[k] != right_settings[k]),
        "operation_details": [{k: row[k] for k in ("op", "id", "new_id", "parent", "cascade") if k in row}
                              for row in rows],
    }
    if method == "scene.revert":
        summary["transaction"] = request["transaction"]
    return summary


def check_workspace(work, session):
    live = os.stat(session.workspace, follow_symlinks=False)
    opened = os.fstat(work.root)
    if (live.st_dev, live.st_ino) != (opened.st_dev, opened.st_ino) or work.path != session.workspace:
        fail("MR_APPROVAL_OPERATOR_REVIEW", "The managed workspace changed during review.")
    return sha(canonical([str(session.workspace), opened.st_dev, opened.st_ino]))


def operate(workspace, policy_path, project, actor, engine, engine_sha256, inbox_path, key_path,
            method, params, *, approve_review=None, ttl=120):
    """Return an unsigned review; optionally issue the exact HMAC approval privately."""
    if type(method) is not str or method not in PARAMS:
        fail("MR_APPROVAL_OPERATOR_REQUEST", "Review only scene.apply or scene.revert requests.")
    if type(params) is not dict or set(params) != PARAMS[method]:
        fail("MR_APPROVAL_OPERATOR_REQUEST", "Supply only the parameters of the requested scene edit.")
    if type(ttl) is not int or not 1 <= ttl <= APPROVAL_SECONDS:
        fail("MR_APPROVAL_OPERATOR_TTL", "Approval lifetime must be 1 to 300 seconds.")
    if approve_review is not None and (type(approve_review) is not str or not HEX64.fullmatch(approve_review)):
        fail("MR_APPROVAL_OPERATOR_REVIEW", "Supply the exact lowercase review SHA-256.")
    if engine_sha256 is not None and (type(engine_sha256) is not str or not PIN.fullmatch(engine_sha256)):
        fail("MR_BOUND_PIN", "Supply the trusted lowercase native SHA-256.")

    # The review path never opens or resolves approval input paths.
    session = ManagedSession.open(policy_path, workspace, project, actor)
    request = {**params, "actor": session.actor}
    authorized(session, method, request)
    with Workspace(session.workspace, engine, read_only=True, native_pin=engine_sha256) as work:
        scope = check_workspace(work, session)
        base, target = (apply_preview(work, request) if method == "scene.apply"
                        else revert_preview(work, request))
        review = {
            "project": session.project, "actor": session.actor, "method": method,
            "path": request["path"], "before": sha(base), "after": sha(target),
            "request_sha256": request_digest(method, request), "workspace_sha256": scope, "ttl": ttl,
            "effect": summarize(work, method, request, base, target),
        }
        require_rev(review["before"], sha(work.read(request["path"])[0]))
        code = sha(canonical(review))
        report = {"schema": SCHEMA, "ok": True, "issued": False, "review_sha256": code, "review": review}
        if approve_review is None:
            return report
        if not hmac.compare_digest(approve_review, code):
            fail("MR_APPROVAL_OPERATOR_REVIEW", "The review digest does not match the revalidated scene edit.")
        if inbox_path is None or key_path is None:
            fail("MR_POLICY_APPROVAL", "Configure both the trusted approval inbox and key to issue a receipt.")

        bound = ManagedSession.open(policy_path, workspace, project, actor, inbox_path, key_path)
        authorized(bound, method, request)
        check_workspace(work, bound)
        key = _read_owned(bound.approval_key, bound.workspace, 128, private=True)
        if not valid_key(key):
            fail("MR_POLICY_APPROVAL", "Expected a 32 to 128 byte raw approval key.")
        try:
            inbox = Path(bound.approval_inbox)
            if inbox.resolve(strict=True).is_relative_to(bound.workspace):
                fail("MR_POLICY_APPROVAL", "Approval inbox must remain outside the project.")
            with ApprovalInbox(inbox) as destination:
                # Detect a scene update during issuance work. Any later race
                # still fails the exact revision check at actual consumption.
                require_rev(review["before"], sha(work.read(request["path"])[0]))
                now = epoch(None)
                expires = now + ttl
                receipt = seal_approval(key, project=bound.project, actor=bound.actor, method=method,
                                        params=request, expires_at=expires, now=now)
                destination.install_receipt(receipt)
        except (InboxError, AccessPolicyError) as exc:
            raise Fault(exc.code, str(exc)) from exc
        except (OSError, RuntimeError) as exc:
            raise Fault("MR_POLICY_APPROVAL", "Cannot access the trusted approval inbox.") from exc
        return {**report, "issued": True, "expires_at": expires}
