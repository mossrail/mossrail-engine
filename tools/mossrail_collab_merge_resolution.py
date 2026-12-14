"""Verify a prebuilt merge candidate for the explicitly reviewed paths only."""
import hmac
import json
import re

from mossrail_collab_ancestry import _parents
from mossrail_collab_git import Loose, need, sha256
from mossrail_collab_merge import check_tip, preview_merge, scope_for
from mossrail_collab_refs import branch_name, pin, recheck, repository

SCHEMA = "mossrail.collab-merge-verification/v1"
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def choose(options):
    selected = {}
    for raw in options:
        path, sep, side = raw.rpartition("=")
        need(sep and path and path not in selected and side in ("local","incoming"),
             "MR_COLLAB_MERGE_CHOICE", "Supply one exact PATH=local or PATH=incoming per reviewed conflict.")
        selected[path] = side
    return selected


def verify_candidate(repo, branch, base, local, incoming, paths, plan_digest, candidate, resolutions):
    """Read only; never promotes a branch or creates a commit."""
    need(type(plan_digest) is str and DIGEST.fullmatch(plan_digest),
         "MR_COLLAB_MERGE_PLAN", "Supply an exact SHA-256 of the previously reviewed merge plan.")
    branch, candidate = branch_name(branch), pin(candidate)
    need(local != incoming, "MR_COLLAB_MERGE_PARENTS", "A candidate requires two distinct reviewed tips.")
    scope = scope_for(paths)
    wanted = choose(resolutions)
    with repository(repo) as (root, namespace, objects):
        check_tip(namespace, branch, local)
        plan = preview_merge(repo,branch,base,local,incoming,paths)
        need(hmac.compare_digest(plan["plan_sha256"],plan_digest), "MR_COLLAB_MERGE_PLAN",
             "The merge plan differs from the reviewed digest.")
        need(plan["blocked"] == 0, "MR_COLLAB_MERGE_BLOCKED", "A blocked path cannot be verified by this scoped tool.")
        conflict_paths = {row["path"] for row in plan["rows"] if row["decision"]=="conflict"}
        need(wanted.keys() == conflict_paths, "MR_COLLAB_MERGE_CHOICE",
             "Supply one explicit side for every conflict, and no choices for other paths.")
        store = Loose(objects)
        parents = _parents(store.read(candidate, "commit"))
        need(parents == [local,incoming], "MR_COLLAB_MERGE_PARENTS",
             "Candidate must have the reviewed local tip then the incoming tip as its only parents.")
        tree = store.root_tree(candidate)
        verified = []
        for row, (path, parts) in zip(plan["rows"], scope):
            decision = row["decision"]
            side = wanted[path] if decision == "conflict" else "incoming" if decision == "incoming-only" else "local"
            entry = store.baseline(tree, parts)
            need("status" not in entry and entry == row[side], "MR_COLLAB_MERGE_RESOLUTION",
                 "Candidate does not match the chosen version at a reviewed path.")
            verified.append({"path":path,"decision":decision,"selected":side,"kind":entry["kind"],
                             **({"sha256":entry["sha256"]} if "sha256" in entry else {})})
        recheck(repo,root,namespace,objects)
        check_tip(namespace,branch,local)
    report = {"schema":SCHEMA,"ref":plan["ref"],"plan_sha256":plan_digest,"candidate_oid":candidate,
              "scope":"explicit-paths-only","rows":verified}
    report["verification_sha256"] = sha256(json.dumps(report,sort_keys=True,ensure_ascii=True,
                                                     separators=(",",":")).encode("ascii"))
    return report
