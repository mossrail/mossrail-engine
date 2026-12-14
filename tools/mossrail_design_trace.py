"""Resolve explicit game-design trace links to read-only file identities."""
import re

from mossrail_document import Fault, sha

MAX_LINKS = 64
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
FIELDS = frozenset(("id", "objective", "implementation", "test"))
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
SCHEMA = "MR_DESIGN_SCHEMA"
REFERENCE = "MR_DESIGN_REFERENCE"


def _id(value):
    return type(value) is str and ID.fullmatch(value) is not None


def _need(condition, code, message):
    if not condition:
        raise Fault(code, message)


def report(workspace, links, design):
    """Return implementation/test paths and byte hashes, not test outcomes."""
    _need(type(links) is list and 1 <= len(links) <= MAX_LINKS,
          SCHEMA, "Expected one to 64 game design trace links.")
    objectives = design.get("objectives") if type(design) is dict else None
    _need(type(objectives) is list and 1 <= len(objectives) <= MAX_LINKS
          and all(type(item) is dict and _id(item.get("id")) for item in objectives),
          SCHEMA, "Expected one to 64 well-formed design objective identifiers.")
    objective_ids = {item["id"] for item in objectives}
    _need(len(objective_ids) == len(objectives), SCHEMA, "Duplicate design objective identifier.")

    ids, covered = set(), set()
    for row in links:
        _need(type(row) is dict and row.keys() == FIELDS and _id(row["id"]) and _id(row["objective"])
              and type(row["implementation"]) is str and type(row["test"]) is str,
              SCHEMA, "Invalid game design trace link.")
        _need(row["id"] not in ids, SCHEMA, "Duplicate game design trace link identifier.")
        _need(row["objective"] in objective_ids, REFERENCE, "A trace links to an unknown objective.")
        _need(row["implementation"] != row["test"], REFERENCE,
              "Implementation and test must reference distinct files.")
        ids.add(row["id"])
        covered.add(row["objective"])
    _need(covered == objective_ids, REFERENCE, "Each design objective needs a trace link.")

    hashes = {}
    size = 0

    def target(path):
        nonlocal size
        if path not in hashes:
            try:
                raw, _ = workspace.read(path, MAX_FILE_BYTES)
            except (Fault, OSError, ValueError):
                raise Fault(REFERENCE, "Expected a readable workspace-relative trace file of at most 4 MiB.") from None
            size += len(raw)
            _need(size <= MAX_TOTAL_BYTES, REFERENCE, "Traced source bytes exceed 16 MiB.")
            hashes[path] = sha(raw)
        return {"path": path, "sha256": hashes[path]}

    return [{"id": row["id"], "objective": row["objective"],
             "implementation": target(row["implementation"]), "test": target(row["test"])}
            for row in sorted(links, key=lambda row: row["id"])]
