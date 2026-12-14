#!/usr/bin/env python3
"""Analyze native Mossrail JSON loot tables against the engine's actual RNG."""
import argparse
from bisect import bisect_right
from hashlib import sha256
from itertools import accumulate
import json
import os
import stat

MAX_TABLE_BYTES = 32 * 1024
MAX_DRAWS = 1_000_000
MAX_PREVIEW = 64
UINT32_MODULUS = 1 << 32
UINT32_MAX = UINT32_MODULUS - 1
LOOT_SEED_XOR = 0x991A


class Invalid(ValueError):
    def __init__(self, code, message, index=None):
        super().__init__(message)
        self.code = code
        self.index = index


def require(condition, code, message, index=None):
    if not condition:
        raise Invalid(code, message, index)


def unique(items):
    result = {}
    for k, v in items:
        require(k not in result, "MR_LOOT_JSON", "duplicate JSON key")
        result[k] = v
    return result


def reject_number(_):
    raise Invalid("MR_LOOT_JSON", "expected JSON integers only")


def bounded_integer(text):
    require(len(text) <= 16, "MR_LOOT_LIMIT", "numeric token exceeds size bound")
    return int(text)


def load(path, colors):
    with open(path, "rb", opener=lambda f, flags: os.open(f, flags | getattr(os, "O_NONBLOCK", 0))) as file:
        require(stat.S_ISREG(os.fstat(file.fileno()).st_mode), "MR_LOOT_IO", "expected a regular file")
        raw = file.read(MAX_TABLE_BYTES + 1)
    require(len(raw) <= MAX_TABLE_BYTES, "MR_LOOT_LIMIT", "table exceeds 32 KiB")
    entries = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_int=bounded_integer, parse_constant=reject_number, parse_float=reject_number)
    require(isinstance(entries, list) and 1 <= len(entries) <= 64, "MR_LOOT_TABLE",
            "expected a nonempty table of up to 64 items")
    ids = set()
    for i, row in enumerate(entries):
        require(isinstance(row, dict) and row.keys() == {"id", "color", "weight"}, "MR_LOOT_ROW",
                "expected exact fields id, color and weight", i)
        eid = row["id"]
        require(isinstance(eid, str), "MR_LOOT_ID", "expected a string id", i)
        try:
            valid_id = 1 <= len(eid.encode("utf-8")) <= 64 and eid not in ids
        except UnicodeEncodeError:
            valid_id = False
        require(valid_id, "MR_LOOT_ID", "invalid UTF-8 byte length or duplicate id", i)
        ids.add(eid)
        require(type(row["weight"]) is int and 1 <= row["weight"] <= 1000, "MR_LOOT_WEIGHT",
                "expected integer weight 1..1000", i)
        require(type(row["color"]) is int and 0 <= row["color"] < colors, "MR_LOOT_COLOR",
                f"expected integer index for {colors}-color palette", i)
    return entries, sha256(raw).hexdigest()


def roll(state):
    state ^= (state << 13) & UINT32_MAX
    state ^= state >> 17
    state ^= (state << 5) & UINT32_MAX
    return state


def residue_count(period, start, stop):
    """Count positive uint32 values whose residue is in [start, stop)."""
    quotient, remainder = divmod(UINT32_MODULUS, period)
    return quotient * (stop - start) + max(0, min(stop, remainder) - start) - (start == 0)


def round_ratio(numerator, denominator):
    result = (2 * abs(numerator) + denominator) // (2 * denominator)
    return -result if numerator < 0 else result


def analyze(entries, digest, project_seed, trials, preview):
    upper = list(accumulate(row["weight"] for row in entries))
    total = upper[-1]
    counts = [0] * len(entries)
    state = (project_seed ^ LOOT_SEED_XOR) or 1
    picks = []
    for draw in range(trials):
        state = roll(state)
        ix = bisect_right(upper, state % total)
        counts[ix] += 1
        if draw < preview:
            picks.append(entries[ix]["id"])

    items, abs_error_numer = [], 0
    denominator = trials * UINT32_MAX
    low = 0
    for row, stop, observed in zip(entries, upper, counts):
        cycle = residue_count(total, low, stop)
        delta = observed * UINT32_MAX - cycle * trials
        abs_error_numer += abs(delta)
        items.append({"id": row["id"], "weight": row["weight"],
                      "ideal_probability": [row["weight"], total],
                      "engine_probability": [cycle, UINT32_MAX],
                      "observed": observed,
                      "error_ppb": round_ratio(delta * 1_000_000_000, denominator)})
        low = stop
    return {"version": 1, "ok": True, "sampler": "native-xorshift32-modulo-v1",
            "table_sha256": digest, "project_seed": project_seed,
            "trials": trials, "total_weight": total,
            "total_variation_ppb": round_ratio(abs_error_numer * 1_000_000_000, 2 * denominator),
            "items": items, "first_picks": picks}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--table", required=True, help="engine loot JSON array")
    cli.add_argument("--project-seed", type=int, required=True)
    cli.add_argument("--draws", type=int, default=100_000)
    cli.add_argument("--palette-size", type=int, choices=(16, 32, 64), required=True)
    cli.add_argument("--first", type=int, default=0, help="show at most 64 initial assignments")
    args = cli.parse_args()
    scope = "policy"
    try:
        require(0 <= args.project_seed <= UINT32_MAX and 1 <= args.draws <= MAX_DRAWS
                and 0 <= args.first <= min(args.draws, MAX_PREVIEW), "MR_LOOT_POLICY",
                "expected uint32 seed, 1..1000000 draws and a preview no larger than draws or 64")
        scope = "table"
        entries, digest = load(args.table, args.palette_size)
        report = analyze(entries, digest, args.project_seed, args.draws, args.first)
        status = 0
    except (Invalid, OSError, ValueError, RecursionError) as err:
        if isinstance(err, Invalid):
            diagnostic = {"scope": scope, "code": err.code, "message": str(err)}
            if err.index is not None:
                diagnostic["row"] = err.index
        else:
            code = ("MR_LOOT_IO" if isinstance(err, OSError) else "MR_LOOT_LIMIT"
                    if isinstance(err, RecursionError) else "MR_LOOT_JSON")
            diagnostic = {"scope": scope, "code": code, "message": "could not read or parse bounded loot data"}
        report = {"version": 1, "ok": False, "diagnostic": diagnostic}
        status = 2
    print(json.dumps(report, separators=(",", ":")))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
