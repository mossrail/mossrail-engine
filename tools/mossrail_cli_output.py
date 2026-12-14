"""Bounded machine and readable views for Mossrail CLI batch reports."""
import json
import math
import re

from asset_inventory import InventoryError
from mossrail_document import fail
from scene_dependencies import ref_path

MAX_OUTPUT = 2 * 1024 * 1024
MAX_DEPTH = 32
MAX_STRING = 128 * 1024
MAX_STEPS = 128
CURSOR_LIMIT = 128
SAFE_CODE = re.compile(r"[A-Za-z0-9_.-]{1,96}\Z")
ABSOLUTE_PATH = re.compile(r"(?<![A-Za-z0-9_])(?:file://|[A-Za-z]:[\\/]|/)[^\s<>\x22\x27,;]+", re.I)


def require(ok, message):
    if not ok:
        fail("MR_CLI_OUTPUT", message)


def clean_text(value, limit=256):
    if type(value) is not str:
        return ""
    return "".join(c if c.isprintable() else " " for c in value)[:limit]


def diagnostic(value):
    if type(value) is not dict:
        return {"code": "MR_CLI_DIAGNOSTIC", "message": "Diagnostic details unavailable."}
    code = value.get("code")
    severity = value.get("severity")
    message = ABSOLUTE_PATH.sub("[path]", clean_text(value.get("message")))
    result = {"code": code if type(code) is str and SAFE_CODE.fullmatch(code) else "MR_CLI_DIAGNOSTIC",
              "message": message or "Diagnostic details unavailable."}
    if severity in ("info", "warning", "error"):
        result["severity"] = severity
    for key in ("location", "path", "pointer", "documentation"):
        entry = value.get(key)
        if type(entry) is str:
            if key == "pointer" and entry.startswith("/") and len(entry) <= 128:
                if re.fullmatch(r"/[A-Za-z0-9_/~.-]*", entry):
                    result[key] = entry
                continue
            try:
                ref_path(entry)
            except InventoryError:
                continue
            result[key] = entry
        elif type(entry) is dict and key == "location" and type(entry.get("path")) is str:
            clean = diagnostic({"path": entry["path"]}).get("path")
            if clean:
                result[key] = {"path": clean, **{
                    k: entry[k] for k in ("line", "column") if type(entry.get(k)) is int and 0 < entry[k] <= 10**8}}
    return result


def prepared(value, depth=0, budget=None):
    if budget is None:
        budget = [MAX_OUTPUT]
    charge = len(value) if type(value) is str else 1
    budget[0] -= charge
    require(budget[0] >= 0, "CLI report exceeds its traversal budget.")
    require(depth <= MAX_DEPTH, "CLI report exceeds its nesting budget.")
    if type(value) is dict:
        result = {}
        require(len(value) <= 16384, "CLI report object exceeds its entry budget.")
        for key, child in value.items():
            require(type(key) is str and len(key) <= 1024, "Unsupported CLI report key.")
            if key == "diagnostics" and type(child) is list:
                require(len(child) <= MAX_STEPS, "CLI diagnostics exceed their entry budget.")
                result[key] = [diagnostic(row) for row in child]
            elif key in ("diagnostic", "error") and type(child) is dict and "code" in child:
                result[key] = diagnostic(child)
            else:
                result[key] = prepared(child, depth + 1, budget)
        return result
    if type(value) is list:
        require(len(value) <= 65536, "CLI report list exceeds its entry budget.")
        return [prepared(child, depth + 1, budget) for child in value]
    require(value is None or type(value) is bool or
            type(value) is str and len(value) <= MAX_STRING or
            type(value) is int and value.bit_length() <= 512 or
            type(value) is float and math.isfinite(value), "Unsupported or oversized CLI report value.")
    return value


def envelope(report):
    return {key: value for key, value in report.items() if key != "steps"}


def render(report, format="json", quiet=False, verbose=False):
    """Serialize a versioned, bounded report without replaying any actions."""
    require(format in ("json", "jsonl", "text") and type(quiet) is bool and type(verbose) is bool
            and not (quiet and verbose), "Unsupported render format or conflicting output flags.")
    require(type(report) is dict and type(report.get("steps")) is list
            and len(report["steps"]) <= MAX_STEPS and all(type(row) is dict for row in report["steps"]),
            "Expected a bounded CLI report with step records.")
    step_counts = {"steps": len(report["steps"]),
                   "succeeded": sum(row.get("status") == "ok" for row in report["steps"]),
                   "failed": sum(row.get("status") == "error" for row in report["steps"])}
    projected = envelope(report) if quiet else report
    if (quiet or format != "json") and "summary" not in projected:
        projected = {**projected, "summary": step_counts}
    data = prepared(projected)
    steps = data.get("steps", [])
    out = bytearray()

    def write(line):
        encoded = line.encode("utf-8")
        require(len(out) + len(encoded) <= MAX_OUTPUT, "CLI report exceeds the output byte budget.")
        out.extend(encoded)

    encoder = json.JSONEncoder(ensure_ascii=True, separators=(",", ":"), allow_nan=False)

    def row(record):
        for chunk in encoder.iterencode(record):
            write(chunk)
        write("\n")

    if format == "json":
        row(data)
    elif format == "jsonl":
        row({"type": "header", "schema": data.get("schema"), "ok": data.get("ok")})
        for step in steps:
            row({"type": "step", "step": step})
        row({"type": "summary", **envelope(data)})
    else:
        summary = data.get("summary", {})
        counts = " ".join(f"{key}={value}" for key, value in summary.items()
                          if type(value) is int and SAFE_CODE.fullmatch(key)) if type(summary) is dict else ""
        outcome = "OK" if data.get("ok") is True else "Falha"
        batch_status = clean_text(data.get("status"), 64)
        write(f"{outcome}{' (' + batch_status + ')' if batch_status else ''}{': ' + counts if counts else ''}\n")
        for index, step in enumerate(steps):
            label = clean_text(step.get("id"), 96) or str(index + 1)
            method = clean_text(step.get("method"), 96)
            state = clean_text(step.get("status"), 64) or ("ok" if step.get("ok") is True else "falha")
            write(f"{label} {method}: {state}\n")
            if verbose:
                rows = step.get("diagnostics", [])
                single = step.get("diagnostic") or step.get("error")
                if type(single) is dict:
                    rows = [*rows, single] if type(rows) is list else [single]
                for detail in rows if type(rows) is list else []:
                    code = detail.get("code") if type(detail) is dict else None
                    if type(code) is str and SAFE_CODE.fullmatch(code):
                        write(f"  {code}\n")
    return bytes(out)


def select_rows(rows, fields=None, contains=None, limit=CURSOR_LIMIT, offset=0):
    """Project top-level fields after filtering and paginate bounded report rows."""
    require(type(rows) is list and len(rows) <= 65536 and all(type(row) is dict for row in rows)
            and type(limit) is int and 1 <= limit <= CURSOR_LIMIT and type(offset) is int and offset >= 0,
            "Invalid row page or bounds.")
    require(fields is None or type(fields) in (tuple, list) and 1 <= len(fields) <= 32
            and all(type(key) is str and SAFE_CODE.fullmatch(key) for key in fields)
            and len(fields) == len(set(fields)), "Expected a unique list of valid row field names.")
    require(contains is None or type(contains) is str and len(contains) <= 128, "Invalid row search text.")
    term = contains.casefold() if contains is not None else None
    matched, result = 0, []
    for row in rows:
        if term is not None and not any(type(value) is str and term in value.casefold() for value in row.values()):
            continue
        if offset <= matched < offset + limit:
            result.append(dict(row) if fields is None else {key: row[key] for key in fields if key in row})
        matched += 1
    return {"rows": result, "total": matched, "next_offset": offset + limit if offset + limit < matched else None}
