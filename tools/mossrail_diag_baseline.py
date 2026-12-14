"""Deterministic diagnostic grouping and comparison with a compact snapshot."""
import json
import re

from mossrail_document import Fault, address, sha

SCHEMA = "mossrail.diagnostic-baseline/v1"
ERROR = "MR_DIAGNOSTICS_SCHEMA"
MAX_GROUPS = 128
MAX_ROWS = 4096
MAX_EXAMPLE_BYTES = 8192
KEY = re.compile(r"[0-9a-f]{64}\Z")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
REQUIRED = frozenset(("code", "severity", "message", "suggested_actions", "documentation", "domain", "id"))
OPTIONAL = frozenset(("location", "cause", "stack", "evidence_sha256"))


def need(condition, message):
    if not condition:
        raise Fault(ERROR, message)


def canonical(value):
    try:
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError):
        raise Fault(ERROR, "Expected a finite normalized diagnostic.") from None


def location_of(row):
    # Text-only JSON pointers and other non-file locations do not alter the
    # group key. Columns are omitted so incidental reformatting of one line
    # does not split a group. Positional native locations must be relative.
    loc = row.get("location")
    if type(loc) is not dict:
        return None
    path = loc.get("path", loc.get("file"))
    if path is None:
        return None
    try:
        address(path)
    except Fault:
        raise Fault(ERROR, "Expected a stable workspace-relative diagnostic file.") from None
    line = loc.get("line")
    need(line is None or type(line) is int and 1 <= line <= 1_000_000_000,
         "Expected a positive diagnostic source line.")
    return {"path": path, "line": line}


def group(rows):
    """Count occurrences; keep the canonical least instance, not every repeat."""
    need(type(rows) is list and len(rows) <= MAX_ROWS, "Expected at most 4096 normalized diagnostics.")
    buckets = {}
    for row in rows:
        need(type(row) is dict and REQUIRED <= row.keys() <= REQUIRED | OPTIONAL,
             "Expected normalized diagnostic fields.")
        need(all(type(row[k]) is str and TOKEN.fullmatch(row[k]) for k in ("domain", "code", "severity")),
             "Expected bounded diagnostic domain, code and severity.")
        need(type(row["id"]) is str and 1 <= len(row["id"]) <= 256 and type(row["message"]) is str
             and type(row["suggested_actions"]) is list, "Invalid normalized diagnostic payload.")
        location = location_of(row)
        identity = {k: row[k] for k in ("domain", "code", "severity")}
        identity["location"] = location
        key = sha(canonical(identity))
        example = canonical(row)
        need(len(example) <= MAX_EXAMPLE_BYTES, "Diagnostic representative exceeds its byte budget.")
        if key not in buckets:
            need(len(buckets) < MAX_GROUPS, "Expected at most 128 diagnostic groups.")
            buckets[key] = (identity, 1, example)
        else:
            old_identity, count, old_example = buckets[key]
            buckets[key] = (old_identity, count+1, min(old_example, example))
    return [{"key": key, **identity, "count": count, "example": json.loads(example)}
            for key, (identity, count, example) in sorted(buckets.items())]


def _counts(groups, *, exact):
    need(type(groups) is list and len(groups) <= MAX_GROUPS, "Expected at most 128 baseline groups.")
    counts = {}
    total = 0
    for row in groups:
        need(type(row) is dict and (row.keys() == {"key", "count"} if exact else {"key","count"} <= row.keys()),
             "Expected a diagnostic group key and count.")
        key, count = row["key"], row["count"]
        need(type(key) is str and KEY.fullmatch(key) and key not in counts
             and type(count) is int and 1 <= count <= MAX_ROWS,
             "Invalid or duplicate diagnostic baseline group.")
        total += count
        need(total <= MAX_ROWS, "Diagnostic baseline occurrence count exceeds its limit.")
        counts[key] = count
    return counts


def snapshot(groups):
    """Produce exactly the compact input accepted by compare()."""
    return {"schema": SCHEMA, "groups": [{"key": key, "count": count}
            for key, count in sorted(_counts(groups, exact=False).items())]}


def compare(groups, baseline):
    """Return only changed group counts; zero means not observed in that side."""
    need(type(baseline) is dict and baseline.keys() == {"schema", "groups"} and baseline["schema"] == SCHEMA,
         "Expected a diagnostic baseline v1 object.")
    current = _counts(groups, exact=False)
    previous = _counts(baseline["groups"], exact=True)
    changed = {kind: [] for kind in ("new", "increased", "resolved", "decreased")}
    for key in sorted(previous.keys() | current.keys()):
        before, after = previous.get(key, 0), current.get(key, 0)
        if before == after:
            continue
        kind = "new" if not before else "resolved" if not after else "increased" if after > before else "decreased"
        changed[kind].append({"key": key, "before": before, "after": after, "delta": after-before})
    return changed
