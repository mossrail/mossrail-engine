#!/usr/bin/env python3
"""Versioned native Mossrail telemetry differ; does not launch the engine."""
import argparse
from collections import defaultdict
from itertools import chain, zip_longest
from decimal import Decimal, InvalidOperation, localcontext
import json
import os
import stat

MAX_BYTES = 16 * 1024 * 1024
MAX_TICKS = 100_000
MAX_NODES = 2_000_000
MAX_DEPTH = 24
MAX_GROUPS = 128
MAX_TOLERANCES = 128
MISSING = object()
CAPTURE_ONLY = {"frames", "frame_count", "scale", "gif_first_frame"}


class Invalid(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def need(predicate, code, message):
    if not predicate:
        raise Invalid(code, message)


def number(text):
    # Bound significant digits and both positive and negative exponents, so exact
    # decimal arithmetic in the fixed comparison context cannot overflow or round.
    need(len(text) <= 64, "MR_REPLAY_LIMIT", "numeric token exceeds 64 characters")
    try:
        value = Decimal(text)
    except InvalidOperation as err:
        raise Invalid("MR_REPLAY_LIMIT", "numeric exponent exceeds protocol bound") from err
    need(abs(value.as_tuple().exponent) <= 100 and abs(value.adjusted()) <= 100,
         "MR_REPLAY_LIMIT", "numeric magnitude or precision exceeds protocol bound")
    return value


def forbidden_constant(_):
    raise Invalid("MR_REPLAY_JSON", "non-finite number")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "MR_REPLAY_JSON", "duplicate object key")
        need(len(key) <= 128, "MR_REPLAY_LIMIT", "object key exceeds 128 characters")
        result[key] = value
    return result


def decode(text):
    return json.loads(text, object_pairs_hook=unique_object, parse_float=number,
                      parse_int=number, parse_constant=forbidden_constant)


def load(path):
    with open(path, "rb", opener=lambda f, flags: os.open(f, flags | getattr(os, "O_NONBLOCK", 0))) as file:
        need(stat.S_ISREG(os.fstat(file.fileno()).st_mode), "MR_REPLAY_IO", "expected a regular file")
        data = file.read(MAX_BYTES + 1)
    need(len(data) <= MAX_BYTES, "MR_REPLAY_LIMIT", "trace exceeds 16 MiB")
    parsed = decode(data.decode("utf-8"))
    stack = [(0, iter([parsed]))]
    nodes = 0
    while stack:
        depth, values = stack[-1]
        value = next(values, MISSING)
        if value is MISSING:
            stack.pop()
            continue
        nodes += 1
        need(nodes <= MAX_NODES and depth <= MAX_DEPTH, "MR_REPLAY_LIMIT",
             "trace exceeds value count or nesting limit")
        if isinstance(value, dict):
            stack.append((depth + 1, iter(value.values())))
        elif isinstance(value, list):
            stack.append((depth + 1, iter(value)))
    return parsed


def integral(value, low, high):
    return isinstance(value, Decimal) and low <= value <= high and value == value.to_integral_value()


def trace(path):
    doc = load(path)
    need(isinstance(doc, dict) and integral(doc.get("version"), 1, 1),
         "MR_REPLAY_VERSION", "expected native telemetry version 1")
    frames = doc.get("frames")
    need(isinstance(frames, list) and 1 <= len(frames) <= MAX_TICKS,
         "MR_REPLAY_TRACE", "expected 1..100000 frames")
    need(integral(doc.get("frame_count"), len(frames), len(frames)),
         "MR_REPLAY_TRACE", "frame_count does not match frames")
    need(integral(doc.get("fps"), 1, 1_000_000) and integral(doc.get("seed"), -(2**63), 2**64 - 1),
         "MR_REPLAY_TRACE", "invalid fps or seed")
    res = doc.get("resolution")
    need(isinstance(res, list) and len(res) == 2 and all(integral(x, 1, 1_000_000) for x in res),
         "MR_REPLAY_TRACE", "invalid logical resolution")
    for i, record in enumerate(frames):
        need(isinstance(record, dict) and integral(record.get("frame"), i, i),
             "MR_REPLAY_TRACE", f"non-contiguous frame at index {i}")
        need(type(record.get("goal")) is bool and all(isinstance(record.get(k), list)
             for k in ("entities", "collisions", "warnings", "events")),
             "MR_REPLAY_TRACE", f"invalid native state at frame {i}")
        entities = {}
        for entity in record["entities"]:
            eid = entity.get("id") if isinstance(entity, dict) else None
            need(isinstance(eid, str) and 0 < len(eid) <= 128 and eid not in entities,
                 "MR_REPLAY_TRACE", f"invalid or duplicate entity at frame {i}")
            entities[eid] = {key: value for key, value in entity.items() if key != "id"}
        record["entities"] = entities
    return {key: value for key, value in doc.items() if key not in CAPTURE_ONLY}, frames


def tolerances(args):
    need(len(args) <= MAX_TOLERANCES, "MR_REPLAY_LIMIT", "at most 128 tolerances")
    result = {}
    for arg in args:
        need(len(arg) <= 2048, "MR_REPLAY_LIMIT", "tolerance argument too long")
        raw, delim, amount = arg.rpartition("=")
        need(delim, "MR_REPLAY_POLICY", "expected JSON_PATH=ABSOLUTE")
        try:
            fields, eps = decode(raw), decode(amount)
        except (ValueError, OverflowError) as err:
            raise Invalid("MR_REPLAY_POLICY", "invalid tolerance path or amount") from err
        need(isinstance(fields, list) and 1 <= len(fields) <= MAX_DEPTH and
             isinstance(fields[0], str) and fields[0] not in {"frame", "goal", "events", "warnings", "collisions"} and
             all((isinstance(key, str) and 0 < len(key) <= 128) or integral(key, 0, MAX_NODES) for key in fields),
             "MR_REPLAY_POLICY", "expected exact numeric frame field path (not frame, goal, or event streams)")
        path = tuple(int(key) if isinstance(key, Decimal) else key for key in fields)
        need(isinstance(eps, Decimal) and eps > 0 and path not in result,
             "MR_REPLAY_POLICY", "expected positive absolute tolerance and unique path")
        result[path] = eps
    return result


def preview(value):
    if value is MISSING:
        return {"type": "missing"}
    if isinstance(value, dict):
        return {"type": "object", "size": len(value)}
    if isinstance(value, list):
        return {"type": "array", "size": len(value)}
    if isinstance(value, Decimal):
        return {"type": "number", "value": str(value)}
    if isinstance(value, str) and len(value) > 120:
        return {"type": "string", "prefix": value[:120], "length": len(value)}
    return value


def changes(left, right, policy, used, stats, path=()):
    if type(left) is type(right):
        if isinstance(left, dict):
            for key in sorted(left.keys() | right.keys()):
                yield from changes(left.get(key, MISSING), right.get(key, MISSING),
                                   policy, used, stats, (*path, key))
            return
        if isinstance(left, list):
            for index in range(max(len(left), len(right))):
                yield from changes(left[index] if index < len(left) else MISSING,
                                   right[index] if index < len(right) else MISSING,
                                   policy, used, stats, (*path, index))
            return
        if isinstance(left, Decimal) and path in policy:
            used.add(path)
            if left != right and abs(left - right) <= policy[path]:
                stats["tolerated"] += 1
                return
        if left == right:
            return
        reason = "MR_REPLAY_VALUE"
    elif left is MISSING:
        reason = "MR_REPLAY_ADDED"
    elif right is MISSING:
        reason = "MR_REPLAY_REMOVED"
    else:
        reason = "MR_REPLAY_TYPE"
    yield path, reason, left, right


def compare(base, current, policy, limit):
    meta_a, frames_a = base
    meta_b, frames_b = current
    stats = defaultdict(int)
    fields = {}
    ticks = []
    used = set()
    first = None
    runs = ((None, meta_a, meta_b),)
    for tick, left, right in chain(runs, ((i, a, b) for i, (a, b) in
            enumerate(zip_longest(frames_a, frames_b, fillvalue=MISSING)))):
        count = 0
        for path, code, a, b in changes(left, right, policy if tick is not None else {}, used, stats):
            count += 1
            field = ((path[0] if path else None), tick is None)
            if field in fields:
                fields[field]["count"] += 1
            elif len(fields) < MAX_GROUPS:
                fields[field] = {"scope": "metadata" if field[1] else "frame",
                                 "field": field[0], "count": 1}
            else:
                stats["unlisted_field_differences"] += 1
            if first is None:
                first = {"tick": tick, "path": path, "code": code,
                         "baseline": preview(a), "current": preview(b)}
        if count:
            stats["differences"] += count
            if tick is not None:
                stats["different_ticks"] += 1
                if len(ticks) < limit:
                    ticks.append({"tick": tick, "count": count})
            else:
                stats["metadata_differences"] += count
    need(len(used) == len(policy), "MR_REPLAY_POLICY",
         "a tolerance did not match a numeric pair in any common tick")
    return {"version": 1, "ok": first is None, "baseline_ticks": len(frames_a),
            "current_ticks": len(frames_b), "difference_count": stats["differences"],
            "different_ticks": stats["different_ticks"], "metadata_differences": stats["metadata_differences"],
            "tolerated_differences": stats["tolerated"], "first_difference": first,
            "ticks": ticks, "omitted_ticks": stats["different_ticks"] - len(ticks),
            "fields": list(fields.values()), "unlisted_field_differences": stats["unlisted_field_differences"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--current", required=True)
    parser.add_argument("--tolerance", action="append", default=[], metavar="JSON_PATH=ABSOLUTE")
    parser.add_argument("--max-ticks", type=int, default=20, help="report sample size (0..128), not work limit")
    args = parser.parse_args(argv)
    side = "policy"
    try:
        need(0 <= args.max_ticks <= 128, "MR_REPLAY_POLICY", "--max-ticks must be 0..128")
        policy = tolerances(args.tolerance)
        side = "baseline"
        left = trace(args.baseline)
        side = "current"
        right = trace(args.current)
        side = "comparison"
        with localcontext() as ctx:
            ctx.prec = 256
            report = compare(left, right, policy, args.max_ticks)
        exit_code = 0 if report["ok"] else 1
    except (Invalid, OSError, ValueError, RecursionError) as err:
        code = (err.code if isinstance(err, Invalid) else "MR_REPLAY_IO" if isinstance(err, OSError)
                else "MR_REPLAY_LIMIT" if isinstance(err, RecursionError) else "MR_REPLAY_JSON")
        msg = str(err) if isinstance(err, Invalid) else "failed to read or decode bounded native JSON"
        report = {"version": 1, "ok": False, "diagnostic": {"code": code, "source": side, "message": msg}}
        exit_code = 2
    print(json.dumps(report, separators=(",", ":"), ensure_ascii=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
