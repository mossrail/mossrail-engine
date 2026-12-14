"""Read-only verification of all entries in a prebuilt two-parent merge."""
import json

from mossrail_collab_git import Loose, need, sha256
from mossrail_collab_merge import check_tip
from mossrail_collab_merge_resolution import verify_candidate
from mossrail_collab_refs import branch_name, pin, recheck, repository
from mossrail_collab_tree_inventory import inventory

SCHEMA = "mossrail.collab-merge-full-verification/v1"
SCOPE = "MR_COLLAB_MERGE_SCOPE"
TREE = "MR_COLLAB_MERGE_TREE"


def verify_full(repo, branch, base, local, incoming, paths, plan_digest, candidate, resolutions):
    """Check exact reviewed choices, complete input scope and whole candidate.

    Accepts only the inventory tool's bounded regular file/exec trees. All
    candidate blobs (including unchanged ones) must be verified loose objects
    under the same byte/object budget as the tree walk. The report never
    updates Git refs; promotion needs a separate compare-and-swap.
    """
    branch = branch_name(branch)
    base, local, incoming, candidate = map(pin, (base, local, incoming, candidate))
    with repository(repo) as (root, namespace, objects):
        check_tip(namespace, branch, local)
        scoped = verify_candidate(repo, branch, base, local, incoming, paths, plan_digest,
                                  candidate, resolutions)
        reviewed = {row["path"]: row["selected"] for row in scoped["rows"]}
        store = Loose(objects)
        trees = {}

        def files(commit):
            oid = store.root_tree(commit)
            if oid not in trees:
                trees[oid] = inventory(store, oid)
            return trees[oid]

        original, ours, theirs, result = map(files, (base, local, incoming, candidate))
        input_paths = original.keys() | ours.keys() | theirs.keys()
        # A file in any input may not double as a directory in another.
        # Reject even when a user explicitly lists all descendant leaves.
        for path in input_paths:
            parent, _, _ = path.rpartition("/")
            while parent:
                need(parent not in input_paths, TREE,
                     "File/directory transitions are outside whole-tree merge verification.")
                parent, _, _ = parent.rpartition("/")
        changed = {path for path in input_paths
                   if ours.get(path) != original.get(path) or theirs.get(path) != original.get(path)}
        need(changed <= reviewed.keys(), SCOPE,
             "All input paths changed from the shared ancestor must be included in the reviewed scope.")

        expected = {}
        for path in input_paths:
            # Any path not reviewed is unchanged in both tips.
            source = theirs if reviewed.get(path) == "incoming" else ours
            if path in source:
                expected[path] = source[path]
        need(result == expected, TREE, "Candidate tree differs from the exact reviewed merge result.")
        for path in sorted(result):
            store.read(result[path][1], "blob")
        recheck(repo, root, namespace, objects)
        check_tip(namespace, branch, local)

    report = {
        "schema": SCHEMA,
        "ref": scoped["ref"],
        "base_oid": base,
        "local_oid": local,
        "incoming_oid": incoming,
        "candidate_oid": candidate,
        "plan_sha256": plan_digest,
        "scope": "whole-tree",
        "reviewed_paths": len(reviewed),
        "changed_paths": len(changed),
        "candidate_files": len(result),
        "rows": scoped["rows"],
    }
    report["verification_sha256"] = sha256(json.dumps(
        report, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii"))
    return report
