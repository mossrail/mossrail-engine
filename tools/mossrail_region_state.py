"""Versioned local region patches pinned to an immutable terrain base."""
import hashlib
import json
import re

from mossrail_access_policy import identifier
from mossrail_document import fail

SCHEMA = "mossrail.region-checkpoint/v1"
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
MAX_COORD = 8192
MAX_PATCHES = 1024


def need(ok, code, message):
    if not ok:
        fail("MR_REGION_STATE_" + code, message)


def exact_sha(value):
    return type(value) is str and DIGEST.fullmatch(value) is not None


def integer(value):
    return type(value) is int and -MAX_COORD <= value <= MAX_COORD


def checksum(body):
    wire = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")
    return hashlib.sha256(wire).hexdigest()


def edit_rows(rows):
    """Parse and detach the whole batch before any caller mutation."""
    need(type(rows) is list and len(rows) <= MAX_PATCHES,
         "LIMIT", "Expected a region edit list bounded to 1024 rows.")
    result = {}
    for row in rows:
        need(type(row) is dict and {"x", "z"} < row.keys()
             and row.keys() <= {"x", "z", "height", "material"}
             and all(integer(row[key]) for key in ("x", "z"))
             and ("height" not in row or integer(row["height"]))
             and ("material" not in row or identifier(row["material"])),
             "SCHEMA", "Expected integer coordinates and at least one valid absolute edit.")
        coordinate = (row["x"], row["z"])
        need(coordinate not in result, "SCHEMA", "A region edit batch cannot repeat a coordinate.")
        result[coordinate] = {key: row[key] for key in ("height", "material") if key in row}
    return result


class Journal:
    """Sparse per-cell absolute overrides; import never mutates its caller data."""
    def __init__(self, base_sha256, checkpoint=None):
        need(exact_sha(base_sha256), "BASE", "Expected the exact terrain base SHA-256.")
        self._base_sha256 = base_sha256
        self._patches = {}
        if checkpoint is not None:
            need(type(checkpoint) is dict and checkpoint.keys() ==
                 {"schema", "base_sha256", "patches", "revision"}
                 and checkpoint["schema"] == SCHEMA and exact_sha(checkpoint["revision"]),
                 "SCHEMA", "Expected an exact region checkpoint envelope.")
            need(checkpoint["base_sha256"] == base_sha256, "BASE",
                 "The checkpoint was recorded for a different terrain base.")
            restored = edit_rows(checkpoint["patches"])
            need(list(restored) == sorted(restored), "SCHEMA",
                 "Checkpoint rows must use ascending coordinate order.")
            body = {key: checkpoint[key] for key in ("schema", "base_sha256", "patches")}
            need(checksum(body) == checkpoint["revision"], "CHECKSUM",
                 "Region checkpoint revision did not verify.")
            self._patches = restored

    @property
    def base_sha256(self):
        return self._base_sha256

    def apply(self, edits):
        changed = edit_rows(edits)
        need(len(self._patches.keys() | changed.keys()) <= MAX_PATCHES,
             "LIMIT", "Sparse region exceeds its 1024-cell override budget.")
        updated = dict(self._patches)
        for coordinate, values in changed.items():
            updated[coordinate] = {**updated.get(coordinate, {}), **values}
        self._patches = updated
        return self.dump()

    def get(self, x, z):
        need(integer(x) and integer(z), "SCHEMA", "Region query coordinates must be bounded integers.")
        return dict(self._patches.get((x, z), {}))

    def dump(self):
        patches = [{"x": x, "z": z, **values} for (x, z), values in sorted(self._patches.items())]
        body = {"schema": SCHEMA, "base_sha256": self.base_sha256, "patches": patches}
        return {**body, "revision": checksum(body)}
