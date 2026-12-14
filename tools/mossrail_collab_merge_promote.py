"""Trusted local review and explicit CAS promotion of a verified merge."""
import hashlib
import hmac
import json
import os

from mossrail_access_policy import HEX64, identifier
from mossrail_collab_git import need
from mossrail_collab_refs import branch_name, fast_forward, pin, recheck, repository

SCHEMA = "mossrail.collab-merge-promotion/v1"


def digest(value):
    payload = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                         allow_nan=False).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def identity(fd):
    info = os.fstat(fd)
    return [info.st_dev, info.st_ino]


def promote(repo, branch, base, local, incoming, paths, plan_digest, candidate, resolutions,
            *, operator, approve_review=None, bind_review=None, before_replace=None):
    """Preview or commit one pinned ref; no external log or implied identity."""
    from mossrail_collab_merge_full import verify_full

    need(identifier(operator), "MR_COLLAB_MERGE_OPERATOR", "Supply a bounded local operator label.")
    need(approve_review is None or (
        isinstance(approve_review, str) and HEX64.fullmatch(approve_review)
    ), "MR_COLLAB_MERGE_APPROVAL", "Supply the exact locally reviewed SHA-256.")
    name = branch_name(branch)
    base, local, incoming, candidate = map(pin, (base, local, incoming, candidate))
    # Bind the review to the opened bare repo, namespace and object store.
    with repository(repo) as (root, namespace, objects):
        scope = digest([identity(fd) for fd in (root, namespace, objects)])

        def review():
            proof = verify_full(repo, name, base, local, incoming, paths,
                                plan_digest, candidate, resolutions)
            recheck(repo, root, namespace, objects)
            out = {"operator_label": operator, "operator_authenticated": False,
                    "repository_sha256": scope, "ref": "refs/heads/mossrail/" + name,
                    "base_oid": base, "local_oid": local, "incoming_oid": incoming,
                    "candidate_oid": candidate, "plan_sha256": plan_digest,
                    "proof": proof}
            return bind_review(out) if bind_review is not None else out

        if approve_review is None:
            reviewed = review()
            return {"schema": SCHEMA, "review": reviewed, "review_sha256": digest(reviewed),
                    "promoted": False, "ref_update": None}

        reviewed = None

        def confirm(actual, target, cas_objects):
            nonlocal reviewed
            need(actual == local and target == candidate and identity(cas_objects) == identity(objects),
                 "MR_COLLAB_REF_CONFLICT", "The promotion target or repository changed.")
            # Under the same exclusive ref lock used by create/advance.
            reviewed = review()
            need(hmac.compare_digest(approve_review, digest(reviewed)), "MR_COLLAB_MERGE_APPROVAL",
                 "The fully revalidated merge does not match the approved review.")
            # The full verifier proves the exact local first parent and pins
            # the entire candidate; CAS independently checks the live ref.
            return True

        stage = (lambda: before_replace(reviewed)) if before_replace is not None else None
        result = fast_forward(repo, name, local, candidate, verify_fast_forward=confirm,
                              commit=True, before_replace=stage)
        return {"schema": SCHEMA, "review": reviewed, "review_sha256": approve_review,
                "promoted": result["changed"], "ref_update": result}
