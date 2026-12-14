"""Read-only proof that a corrective descendant restores the original tree."""
import json

from mossrail_collab_ancestry import _parents
from mossrail_collab_git import Loose, OID, ReviewError, need, sha256
from mossrail_collab_tree_inventory import inventory

CODE = "MR_COLLAB_REF_ROLLBACK_PROOF"
SCHEMA = "mossrail.collab-ref-reverse-proof/v1"


def verify_reverse(objects, original, promoted, corrective):
    """Verify exact original-tree restoration without constructing any object."""
    pins = (original, promoted, corrective)
    need(all(type(oid) is str and OID.fullmatch(oid) and oid != "0" * 40 for oid in pins)
         and len(set(pins)) == 3, CODE, "Rollback proof needs three distinct pinned loose SHA-1 commits.")
    store = Loose(objects)
    try:
        # Parsing the original commit is required even though its own ancestry
        # is irrelevant to this exact first-parent restoration.
        _parents(store.read(original, "commit"))
        merge_parents = _parents(store.read(promoted, "commit"))
        corrective_parents = _parents(store.read(corrective, "commit"))
        need(len(merge_parents) == 2 and merge_parents[0] == original, CODE,
             "Promoted commit must be a two-parent merge with the original commit as its exact first parent.")
        need(corrective_parents == [promoted], CODE,
             "Corrective commit must have the promoted commit as its only parent.")

        original_tree, promoted_tree, corrective_tree = (store.root_tree(oid) for oid in pins)
        need(corrective_tree == original_tree, CODE,
             "Corrective commit does not restore the exact original tree.")

        original_files = inventory(store, original_tree)
        for blob in sorted({oid for _, oid in original_files.values()}):
            store.read(blob, "blob")
    except ReviewError as exc:
        if exc.code == CODE:
            raise
        raise ReviewError(CODE, "Could not prove a supported and complete loose corrective tree and history.") from exc

    witness = {
        "schema": SCHEMA,
        "original_oid": original,
        "promoted_oid": promoted,
        "corrective_oid": corrective,
        "original_tree_oid": original_tree,
        "promoted_tree_oid": promoted_tree,
        "file_count": len(original_files),
    }
    canonical = json.dumps(witness, sort_keys=True, ensure_ascii=True,
                           separators=(",", ":"), allow_nan=False).encode("ascii")
    return {"original_tree_oid": original_tree, "corrective_oid": corrective,
            "file_count": len(original_files), "proof_sha256": sha256(canonical)}
