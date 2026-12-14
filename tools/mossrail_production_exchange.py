"""Deterministic, offline exchange of §66 production plans. Does not apply changes."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import re
import unicodedata

from mossrail_production_model import ProductionError, validate


SCHEMA = "mossrail.production-exchange/v1"
SECTIONS = ("roadmap", "milestones", "tasks", "records", "tests", "assets", "scenes", "regressions")
RELATIONS = (
    ("depends_on", "dependency"), ("requirements", "requirement"), ("files", "file"),
    ("commits", "commit"), ("tests", "test"), ("assets", "asset"), ("scenes", "scene"),
)
MAX_PLAN_BYTES = 4 * 1024 * 1024
HEX = re.compile(r"[0-9a-f]{64}\Z")
CSV_FIELDS = ("record_type", "project", "task_id", "title", "milestone", "status",
              "relation_type", "relation_value")
_JSON = json.JSONEncoder(ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))


class ExchangeError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def _canonical(plan: dict) -> bytes:
    if type(plan) is not dict:
        raise ExchangeError("PRODUCTION_EXCHANGE_SCHEMA", "Expected a production plan object.")
    result = bytearray()
    try:
        for part in _JSON.iterencode(plan):
            if len(part) > MAX_PLAN_BYTES - len(result):
                raise ExchangeError("PRODUCTION_EXCHANGE_LIMIT", "Production plan exceeds 4 MiB.")
            result.extend(part.encode("ascii"))
    except ExchangeError:
        raise
    except (TypeError, ValueError, RecursionError) as error:
        raise ExchangeError("PRODUCTION_EXCHANGE_SCHEMA", "Plan is not serializable as strict JSON.") from error
    return bytes(result)


def _validated(plan: dict) -> dict:
    try:
        return validate(plan)
    except ProductionError as error:
        raise ExchangeError(error.code, f"Invalid production plan: {error}") from error


def export_json(plan: dict) -> dict:
    """Return a detached JSON envelope; the digest binds the canonical plan content."""
    canonical = _canonical(plan)
    data = _validated(json.loads(canonical))
    return {"schema": SCHEMA, "sha256": hashlib.sha256(canonical).hexdigest(), "plan": data}


def _csv_text(value) -> str:
    value = str(value)
    if not value:
        return value
    # A CSV reader that treats text as executable may ignore leading whitespace
    # and format/control characters. A leading apostrophe escapes formula-like
    # fields without changing the canonical JSON exchange.
    if value[0] in "\t\r\n":
        return "'" + value
    for c in value:
        if c.isspace() or unicodedata.category(c) in {"Cc", "Cf"}:
            continue
        return "'" + value if c in "=+-@" else value
    return value


def export_csv(plan: dict) -> str:
    """Flatten tasks and their relations to RFC 4180 CSV (UTF-8 when written)."""
    plan = export_json(plan)["plan"]
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_FIELDS)

    def row(*cells):
        writer.writerow(_csv_text(value) for value in cells)

    for task in sorted(plan["tasks"], key=lambda task: task["id"]):
        task_id = task["id"]
        row("task", plan["project"], task_id, task["title"], task["milestone"], task["status"], "", "")
        for field, relation in RELATIONS:
            for value in sorted(task[field]):
                row("trace", plan["project"], task_id, "", "", "", relation, value)
    return buffer.getvalue()


def _section_delta(old: list, new: list) -> dict:
    before = {entry["id"]: entry for entry in old}
    after = {entry["id"]: entry for entry in new}
    shared = before.keys() & after.keys()
    changed = []
    for ident in sorted(shared):
        a, b = before[ident], after[ident]
        fields = sorted(key for key in a.keys() | b.keys() if key not in a or key not in b or a[key] != b[key])
        if fields:
            changed.append({"id": ident, "fields": fields})
    return {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": changed,
        "order_changed": ([v["id"] for v in old if v["id"] in shared] !=
                          [v["id"] for v in new if v["id"] in shared]),
    }


def preview(current: dict, envelope: dict) -> dict:
    """Verify an external JSON envelope and compare it without editing either input."""
    if type(envelope) is not dict or set(envelope) != {"schema", "sha256", "plan"} or envelope["schema"] != SCHEMA:
        raise ExchangeError("PRODUCTION_EXCHANGE_SCHEMA", "Unknown or malformed production exchange envelope.")
    received = envelope["sha256"]
    if type(received) is not str or not HEX.fullmatch(received):
        raise ExchangeError("PRODUCTION_EXCHANGE_INTEGRITY", "Expected lowercase SHA-256.")
    content = _canonical(envelope["plan"])
    computed = hashlib.sha256(content).hexdigest()
    if not hmac.compare_digest(received, computed):
        raise ExchangeError("PRODUCTION_EXCHANGE_INTEGRITY", "Production plan SHA-256 does not match.")
    candidate = _validated(json.loads(content))
    baseline = export_json(current)
    prior = baseline["plan"]
    if prior["project"] != candidate["project"]:
        raise ExchangeError("PRODUCTION_EXCHANGE_PROJECT", "Exchange is for a different project.")
    sections = {name: _section_delta(prior[name], candidate[name]) for name in SECTIONS}
    summary = {kind: sum(len(delta[kind]) for delta in sections.values()) for kind in ("added", "removed", "changed")}
    summary["reordered_sections"] = sum(delta["order_changed"] for delta in sections.values())
    return {
        "schema": "mossrail.production-exchange-preview/v1",
        "project": prior["project"],
        "base_sha256": baseline["sha256"],
        "incoming_sha256": computed,
        "identical": baseline["sha256"] == computed,
        "sections": sections,
        "summary": summary,
    }
