"""Inventory a bounded, supported whole tree of verified loose Git entries.

The caller supplies the same descriptor-bound Loose store used for the merge.
No blobs are loaded here: output refers to them by mode and complete pin.
"""
import unicodedata

from asset_inventory import InventoryError
from mossrail_collab_git import OID, PRIVATE, ReviewError, need
from scene_dependencies import ref_path

MAX_DEPTH = 32
MAX_FILES = 4096
MAX_EXPANDED_ENTRIES = 8192
MAX_TREE_VISITS = 4096
MAX_EXPANDED_PATH_BYTES = 1024 * 1024
LIMIT = "MR_COLLAB_GIT_LIMIT"
CORRUPT = "MR_COLLAB_GIT_OBJECT_CORRUPT"
SCOPE = "MR_COLLAB_GIT_SCOPE"
UNSUPPORTED = "MR_COLLAB_GIT_TREE_UNSUPPORTED"
REGULAR = {"file": "100644", "executable": "100755"}


def check_oid(oid):
    need(type(oid) is str and OID.fullmatch(oid) and oid != "0" * 40, CORRUPT,
         "Whole-tree inventory encountered an invalid Git object pin.")
    return oid


def supported_path(parent, raw):
    try:
        part = raw.decode("utf-8", errors="strict")
        path = "/".join((*parent, part))
        pieces = tuple(ref_path(path))
    except (InventoryError, UnicodeError) as exc:
        raise ReviewError(SCOPE, "Whole-tree inventory encountered a forbidden or malformed path.") from exc
    need(pieces == (*parent, part) and not any(item.casefold() in PRIVATE for item in pieces), SCOPE,
         "Whole-tree inventory encountered a forbidden or ambiguous path.")
    return path, pieces


def inventory(store, root_tree_oid):
    """Return the exact leaf map {relative path: (Git mode string, blob SHA-1)}.

    A root with no entries is valid; an explicit nested empty tree is not
    representable in the flat leaf map, so it is deliberately rejected.
    """
    pending = [(check_oid(root_tree_oid), (), frozenset())]
    result = {}
    visits = expanded = path_bytes = 0
    while pending:
        oid, prefix, ancestors = pending.pop()
        need(oid not in ancestors, CORRUPT, "A tree repeats one of its ancestor object pins.")
        need(visits < MAX_TREE_VISITS, LIMIT, "Whole-tree directory visit budget exceeded.")
        visits += 1
        entries = store.tree(oid)  # Verifies the loose tree type, size, and SHA-1.
        if prefix:
            need(bool(entries), UNSUPPORTED, "Whole-tree inventory cannot represent nested empty directories.")
        need(expanded + len(entries) <= MAX_EXPANDED_ENTRIES, LIMIT,
             "Whole-tree expanded entry budget exceeded.")
        expanded += len(entries)
        sibling_names = set()
        next_ancestors = ancestors | {oid}
        previous = None
        for raw, (kind, child) in entries.items():
            order = raw + (b"/" if kind == "tree" else b"")
            need(previous is None or previous < order, CORRUPT,
                 "Whole-tree inventory requires canonical Git tree entry ordering.")
            previous = order
            path, pieces = supported_path(prefix, raw)
            folded = unicodedata.normalize("NFC", pieces[-1].casefold())
            need(folded not in sibling_names, UNSUPPORTED,
                 "Whole-tree inventory refuses ambiguous case-folded sibling paths.")
            sibling_names.add(folded)
            path_bytes += len(path.encode("utf-8"))
            need(path_bytes <= MAX_EXPANDED_PATH_BYTES, LIMIT, "Whole-tree expanded path byte budget exceeded.")
            need(len(pieces) <= MAX_DEPTH, LIMIT, "Whole-tree path depth budget exceeded.")
            if kind == "tree":
                need(len(pieces) < MAX_DEPTH, LIMIT, "Whole-tree directory depth budget exceeded.")
                pending.append((check_oid(child), pieces, next_ancestors))
            else:
                need(kind in REGULAR, UNSUPPORTED,
                     "Whole-tree inventory accepts only regular files and executable regular files.")
                need(path not in result, CORRUPT, "Duplicate expanded Git tree path.")
                need(len(result) < MAX_FILES, LIMIT, "Whole-tree file count budget exceeded.")
                result[path] = REGULAR[kind], check_oid(child)
    return dict(sorted(result.items()))
