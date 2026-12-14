#!/usr/bin/env python3
"""Evaluate versioned gameplay assertions on native Mossrail telemetry."""
import argparse
import json
import math
import os
import stat
import sys

MISSING = object()
DOC = "docs/GAMEPLAY-CHECK.md"
MAX_BYTES = 32 * 1024 * 1024
MAX_FRAMES = 100000
MAX_MATCHES = MAX_FRAMES * 1024
MAX_WORK = 32_000_000
MODES = {"every", "eventually", "final", "count", "occurrences"}
OPS = {"eq", "ne", "lt", "lte", "gt", "gte", "contains", "exists"}


class Invalid(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def need(condition, code, message):
    if not condition:
        raise Invalid(code, message)


def strict_object(items):
    result = {}
    for key, value in items:
        need(key not in result, "MR_QA_JSON", "duplicate key")
        result[key] = value
    return result


def finite_float(text):
    val = float(text)
    need(math.isfinite(val), "MR_QA_JSON", "non-finite number")
    return val


def constant(_):
    raise Invalid("MR_QA_JSON", "non-finite number")


def load(path):
    with open(path, "rb", opener=lambda f, flags: os.open(f, flags | getattr(os, "O_NONBLOCK", 0))) as source:
        need(stat.S_ISREG(os.fstat(source.fileno()).st_mode), "MR_QA_IO", "expected regular file")
        raw = source.read(MAX_BYTES + 1)
    need(len(raw) <= MAX_BYTES, "MR_QA_LIMIT", "input exceeds 32 MiB")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object, parse_float=finite_float, parse_constant=constant)


def fields(value, allowed, required, where):
    need(isinstance(value, dict) and required <= value.keys() <= allowed, "MR_QA_RULE", where)


def identifier(value):
    return isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable()


def number(value):
    return type(value) in (int, float)


def scalar(value):
    return value is None or type(value) in (str, bool) or number(value)


def compile_rules(spec):
    fields(spec, {"version", "rules"}, {"version", "rules"}, "expected {version,rules}")
    need(type(spec["version"]) is int and spec["version"] == 1, "MR_QA_VERSION", "unsupported rule schema")
    items = spec["rules"]
    need(isinstance(items, list) and 1 <= len(items) <= 128, "MR_QA_RULE", "expected 1..128 rules")
    ids = set()
    for rule in items:
        basic = {"id", "mode", "path", "op"}
        fields(rule, basic | {"value", "entity", "collection", "from", "to", "min", "max"}, basic, "invalid rule keys")
        rid, mode, path, op = (rule[k] for k in ("id", "mode", "path", "op"))
        need(identifier(rid) and rid not in ids, "MR_QA_RULE", "invalid or duplicate rule id")
        ids.add(rid)
        need(isinstance(mode, str) and mode in MODES and isinstance(op, str) and op in OPS, "MR_QA_RULE", "unknown mode or op")
        need(isinstance(path, list) and 1 <= len(path) <= 12 and all(identifier(k) or type(k) is int and 0 <= k <= 65535 for k in path), "MR_QA_RULE", "invalid path")
        need(("value" in rule) == (op != "exists") and (op == "exists" or scalar(rule["value"])), "MR_QA_RULE", "invalid expected value")
        if isinstance(rule.get("value"), str):
            need(len(rule["value"]) <= 128, "MR_QA_RULE", "expected string exceeds 128 characters")
        if op in {"lt", "lte", "gt", "gte"}:
            need(number(rule["value"]), "MR_QA_RULE", "ordered comparison requires a number")
        if "entity" in rule:
            need(identifier(rule["entity"]), "MR_QA_RULE", "entity must be a short printable ID")
        if mode == "occurrences":
            need(rule.get("collection") in ("events", "warnings", "collisions") and "entity" not in rule,
                 "MR_QA_RULE", "occurrences requires a telemetry collection and no entity")
        else:
            need("collection" not in rule, "MR_QA_RULE", "collection is only valid for occurrences")
        for key in ("from", "to", "min", "max"):
            if key in rule:
                need(type(rule[key]) is int and 0 <= rule[key] <= (MAX_FRAMES if key in ("from", "to") else MAX_MATCHES), "MR_QA_RULE", "invalid window or match count")
        need(rule.get("from", 0) <= rule.get("to", MAX_FRAMES), "MR_QA_RULE", "reversed frame window")
        if mode in ("count", "occurrences"):
            need("min" in rule or "max" in rule, "MR_QA_RULE", "count requires min or max")
            need(rule.get("min", 0) <= rule.get("max", MAX_MATCHES), "MR_QA_RULE", "reversed count bounds")
        else:
            need("min" not in rule and "max" not in rule, "MR_QA_RULE", "count bounds on non-count rule")
    return items


def trace_frames(trace):
    need(isinstance(trace, dict) and type(trace.get("version")) is int and trace["version"] == 1, "MR_QA_TRACE", "expected native telemetry version 1")
    frames = trace.get("frames")
    need(isinstance(frames, list) and 1 <= len(frames) <= MAX_FRAMES
         and type(trace.get("frame_count")) is int and trace["frame_count"] == len(frames), "MR_QA_TRACE", "frame_count does not match nonempty frames")
    indices = []
    for i, record in enumerate(frames):
        need(isinstance(record, dict) and type(record.get("frame")) is int and record["frame"] == i, "MR_QA_TRACE", f"non-contiguous frame at index {i}")
        need(type(record.get("goal")) is bool, "MR_QA_TRACE", f"invalid goal at frame {i}")
        for key in ("entities", "events", "collisions", "warnings"):
            need(isinstance(record.get(key), list), "MR_QA_TRACE", f"invalid {key} at frame {i}")
        index = {}
        for entity in record["entities"]:
            eid = entity.get("id") if isinstance(entity, dict) else None
            need(identifier(eid) and eid not in index, "MR_QA_TRACE", f"invalid or duplicate entity at frame {i}")
            index[eid] = entity
        indices.append(index)
    return frames, indices


def read_path(value, path):
    for key in path:
        if isinstance(key, str) and isinstance(value, dict):
            value = value.get(key, MISSING)
        elif type(key) is int and isinstance(value, list) and key < len(value):
            value = value[key]
        else:
            return MISSING
    return value


def equal(a, b):
    return (number(a) and number(b) or type(a) is type(b)) and a == b


def match(value, op, expected):
    if value is MISSING:
        return False
    if op == "exists":
        return True
    if op == "contains":
        return isinstance(value, list) and any(scalar(x) and equal(x, expected) for x in value)
    if op in ("eq", "ne"):
        return scalar(value) and (equal(value, expected) == (op == "eq"))
    if not number(value):
        return False
    if op == "lt":
        return value < expected
    if op == "lte":
        return value <= expected
    if op == "gt":
        return value > expected
    return value >= expected


def compact(value):
    if value is MISSING:
        return {"missing": True}
    if isinstance(value, dict):
        return {"type": "object", "fields": len(value)}
    if isinstance(value, list):
        return {"type": "array", "length": len(value)}
    if isinstance(value, str):
        return value[:128]
    return value


def evaluate(frames, indices, rules):
    reports = []
    work = 0
    for rule in rules:
        hi = min(rule.get("to", len(frames) - 1), len(frames) - 1)
        lo = rule.get("from", 0)
        mode, path, op, expected = rule["mode"], rule["path"], rule["op"], rule.get("value")
        cursor = range(hi if mode == "final" and lo <= hi else lo, hi + 1)
        work += len(cursor) * len(path)
        need(work <= MAX_WORK, "MR_QA_LIMIT", "evaluation exceeded operation budget")
        hits = 0
        first_miss = None
        entity = rule.get("entity")
        checked_items = 0
        matching_items = 0
        for i in cursor:
            if mode == "occurrences":
                items = frames[i][rule["collection"]]
                checked_items += len(items)
                work += len(items) * len(path)
                need(work <= MAX_WORK, "MR_QA_LIMIT", "evaluation exceeded operation budget")
                matches = 0
                for item in items:
                    value = read_path(item, path)
                    if op == "contains" and isinstance(value, list):
                        work += len(value)
                        need(work <= MAX_WORK, "MR_QA_LIMIT", "evaluation exceeded operation budget")
                    matches += match(value, op, expected)
                matching_items += matches
                hits += int(matches > 0)
                continue
            record = frames[i] if entity is None else indices[i].get(entity, MISSING)
            value = read_path(record, path)
            if op == "contains" and isinstance(value, list):
                work += len(value)
                need(work <= MAX_WORK, "MR_QA_LIMIT", "evaluation exceeded operation budget")
            if match(value, op, expected):
                hits += 1
            elif first_miss is None:
                first_miss = {"frame": i, "observed": compact(value)}
        observed = len(cursor)
        ok = observed > 0 and {
            "every": hits == observed, "eventually": hits > 0, "final": hits == 1,
            "count": rule.get("min", 0) <= hits <= rule.get("max", observed),
            "occurrences": rule.get("min", 0) <= matching_items <= rule.get("max", checked_items),
        }[mode]
        report = {"id": rule["id"], "ok": ok, "checked_frames": observed, "matching_frames": hits}
        if mode == "occurrences":
            report.update(checked_items=checked_items, matching_items=matching_items)
        if not ok:
            report["diagnostic"] = {
                "code": "MR_QA_EMPTY_WINDOW" if not observed else "MR_QA_INVARIANT",
                "severity": "error", "mode": mode, "path": path, "op": op,
                "window": [lo, hi], "documentation": DOC,
                "message": "window has no frames" if not observed else "gameplay invariant failed",
            }
            for key in ("entity", "collection", "value", "min", "max"):
                if key in rule:
                    report["diagnostic"][key] = rule[key]
            if first_miss is not None and mode not in ("count", "occurrences"):
                report["diagnostic"].update(first_miss)
        reports.append(report)
    return reports


class CliParser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid("MR_QA_ARGS", message)


def main():
    parser = CliParser(description=__doc__)
    parser.add_argument("--trace", required=True, help="native telemetry.json")
    parser.add_argument("--rules", required=True, help="version 1 invariant file")
    try:
        args = parser.parse_args()
        rules = compile_rules(load(args.rules))
        frames, indices = trace_frames(load(args.trace))
        for rule in rules:
            need(rule.get("to", 0) < len(frames), "MR_QA_RULE", "explicit window ends after the replay")
        reports = evaluate(frames, indices, rules)
        invalid = sum(not report["ok"] for report in reports)
        result = {"version": 1, "ok": invalid == 0, "frame_count": len(frames), "failed": invalid, "rules": reports}
        rc = int(invalid > 0)
    except (ValueError, OSError, RecursionError) as exc:
        code = exc.code if isinstance(exc, Invalid) else "MR_QA_IO" if isinstance(exc, OSError) else "MR_QA_JSON"
        message = str(exc) if isinstance(exc, Invalid) else "cannot open input" if isinstance(exc, OSError) else "invalid UTF-8 or JSON"
        result = {"version": 1, "ok": False, "diagnostic": {"code": code, "severity": "error", "message": message, "documentation": DOC}}
        rc = 2
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=True, allow_nan=False))
    return rc


if __name__ == "__main__":
    sys.exit(main())
