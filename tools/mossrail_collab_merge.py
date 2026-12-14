"""Read-only, scoped three-way comparison of pinned loose Git snapshots.

The operator selects a shared ancestor, not an automatically discovered merge
base. Only commits and explicit project paths are compared. This code never
constructs merged content, writes Git objects or refs, or invokes Git.
"""
import json

from asset_inventory import InventoryError
from mossrail_collab_ancestry import verify_fast_forward
from mossrail_collab_git import Loose, MAX_PATHS, PRIVATE, ReviewError, need, sha256
from mossrail_collab_refs import branch_name, check_case, loose_tip, pin, recheck, repository
from scene_dependencies import ref_path

SCHEMA = "mossrail.collab-merge-plan/v1"
MAX_PLAN_BYTES = 512 * 1024
TIP_CONFLICT = "MR_COLLAB_REF_CONFLICT"


def scope_for(paths):
    code = "MR_COLLAB_GIT_SCOPE"
    need(type(paths) in (tuple, list) and 1 <= len(paths) <= MAX_PATHS, code,
         "Supply one to 128 explicit project paths.")
    scope = {}
    for path in paths:
        try:
            parts = ref_path(path)
        except (InventoryError, TypeError, UnicodeError) as exc:
            raise ReviewError(code, "Forbidden or malformed path in merge scope.") from exc
        need(path not in scope and not any(i.casefold() in PRIVATE for i in parts),
             code, "Duplicate or prohibited path in merge scope.")
        scope[path] = tuple(parts)
    return sorted(scope.items())


def decision(base, local, incoming):
    if any("status" in row for row in (base, local, incoming)):
        return "blocked"
    if local == incoming:
        return "unchanged" if local == base else "same-change"
    if incoming == base:
        return "local-only"
    if local == base:
        return "incoming-only"
    return "conflict"


def check_tip(namespace, branch, expected):
    check_case(namespace, branch)
    need(loose_tip(namespace, branch) == expected, TIP_CONFLICT,
         "The direct local branch does not match the pinned merge-plan tip.")


def preview_merge(repo, branch, base, local, incoming, paths):
    """Describe classifications only; no conflict is resolved automatically."""
    branch = branch_name(branch)
    base, local, incoming = pin(base), pin(local), pin(incoming)
    scope = scope_for(paths)
    rows = []
    with repository(repo) as (root, namespace, objects):
        check_tip(namespace, branch, local)
        verify_fast_forward(base, local, objects)
        verify_fast_forward(base, incoming, objects)
        store = Loose(objects)
        roots = [store.root_tree(oid) for oid in (base, local, incoming)]
        for path, parts in scope:
            before, ours, theirs = [store.baseline(tree, parts) for tree in roots]
            rows.append({
                "path": path, "decision": decision(before, ours, theirs),
                "base": before, "local": ours, "incoming": theirs,
            })
        # Read-only observation, not a lock. Any later ref write must use CAS.
        recheck(repo, root, namespace, objects)
        check_tip(namespace, branch, local)
    plan = {
        "schema": SCHEMA, "ref": "refs/heads/mossrail/" + branch,
        "base_oid": base, "local_oid": local, "incoming_oid": incoming,
        "rows": rows, "conflicts": sum(row["decision"] == "conflict" for row in rows),
        "blocked": sum(row["decision"] == "blocked" for row in rows),
    }
    canonical = json.dumps(plan, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    need(len(canonical) + 96 <= MAX_PLAN_BYTES, "MR_COLLAB_GIT_LIMIT",
         "Merge plan exceeds its byte budget; select fewer or shorter paths.")
    plan["plan_sha256"] = sha256(canonical)
    return plan
