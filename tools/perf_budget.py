"""Evaluate observational per-tick durations, separate from deterministic gameplay parity."""
import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sys

from migration_gate import parse, within

LIMIT_BYTES = 16 * 1024 * 1024
LIMIT_ROWS = 100_000
SAFE_INT = 9_007_199_254_740_991


def read_trace(path):
    raw = within(path, LIMIT_BYTES)
    rows = []
    previous = -1
    for lineno, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if lineno > LIMIT_ROWS:
            raise ValueError(f"{path.name}: trace row limit exceeded")
        try:
            row = parse(line)
            tick = row["tick"]
            duration = row["duration_ns"]
            if type(tick) is not int or not previous < tick <= SAFE_INT:
                raise ValueError("expected unique increasing nonnegative integer tick")
            if type(duration) is not int or not 0 <= duration <= SAFE_INT:
                raise ValueError("expected nonnegative safe integer duration_ns")
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError(f"{path.name}:{lineno}: {exc}") from None
        rows.append((tick, duration))
        previous = tick
    if not rows:
        raise ValueError(f"{path.name}: empty trace")
    return rows, hashlib.sha256(raw).hexdigest()


def ms(value_ns):
    return value_ns / 1_000_000


def summarize(rows, count, slow_ms):
    ordered = sorted(t for _, t in rows)
    n = len(ordered)
    # Preserve half nanoseconds exactly during comparisons when the middle pair
    # differs by an odd integer.
    middle = Decimal(ordered[n // 2] + ordered[(n - 1) // 2]) / 2
    p95 = ordered[(95 * n + 99) // 100 - 1]  # nearest rank
    high = sorted(rows, key=lambda x: (-x[1], x[0]))[:8]
    stats = {
        "samples": n, "first_tick": rows[0][0], "last_tick": rows[-1][0],
        "median_ms": ms(float(middle)), "p95_ms": ms(p95),
        "max_ms": ms(ordered[-1]),
        "slowest": [{"tick": t, "duration_ms": ms(v)} for t, v in high],
        "warmup_samples_discarded": count,
    }
    slow_count = None
    if slow_ms is not None:
        slow_count = sum(x > slow_ms * 1_000_000 for _, x in rows)
        stats["slow_sample_threshold_ms"] = float(slow_ms)
        stats["slow_samples"] = slow_count
    return stats, {"median": middle, "p95": Decimal(p95), "slow": slow_count}


def nonnegative_decimal(text):
    try:
        value = Decimal(text)
        if not value.is_finite() or not 0 <= value <= 1_000_000_000:
            raise ValueError()
    except (InvalidOperation, ValueError):
        raise argparse.ArgumentTypeError("expected finite number from 0 to 1000000000") from None
    return value


def check(args):
    candidate, chash = read_trace(args.candidate)
    if args.warmup < 0 or args.min_samples < 1:
        raise ValueError("warmup must be nonnegative and min-samples must be positive")
    if args.max_slow_samples is not None and (args.max_slow_samples < 0 or args.slow_ms is None):
        raise ValueError("max-slow-samples requires a threshold --slow-ms and a nonnegative count")
    if args.max_p95_regression_pct is not None and args.baseline is None:
        raise ValueError("max-p95-regression-pct requires --baseline")
    if len(candidate) - args.warmup < args.min_samples:
        raise ValueError("not enough candidate samples after warmup")
    c, cstats = summarize(candidate[args.warmup:], args.warmup, args.slow_ms)
    out = {
        "version": 1, "kind": "per_tick_timing",
        "p95_method": "nearest_rank", "candidate": {**c, "trace_sha256": chash},
        "checks": [],
    }
    checks = out["checks"]
    for label, requested in (("median", args.max_median_ms), ("p95", args.max_p95_ms)):
        if requested is not None:
            checks.append({"name": f"max_{label}_ms", "max": float(requested),
                           "observed": c[f"{label}_ms"], "ok": cstats[label] <= requested * 1_000_000})
    if args.max_slow_samples is not None:
        checks.append({"name": "max_slow_samples", "max": args.max_slow_samples,
                       "observed": cstats["slow"], "ok": cstats["slow"] <= args.max_slow_samples})
    if args.baseline is not None:
        baseline, bhash = read_trace(args.baseline)
        if [t for t, _ in baseline] != [t for t, _ in candidate]:
            raise ValueError("trace tick sequences differ; compare equivalent workloads")
        b, bstats = summarize(baseline[args.warmup:], args.warmup, args.slow_ms)
        out["baseline"] = {**b, "trace_sha256": bhash}
        out["delta"] = {}
        for name in ("median", "p95"):
            diff = cstats[name] - bstats[name]
            pct = None if bstats[name] == 0 else float(diff * 100 / bstats[name])
            out["delta"][name + "_ms"] = ms(float(diff))
            out["delta"][name + "_pct"] = pct
        if args.max_p95_regression_pct is not None:
            threshold = args.max_p95_regression_pct
            checks.append({"name": "max_p95_regression_pct", "max": float(threshold),
                           "observed": out["delta"]["p95_pct"],
                           "ok": cstats["p95"] * 100 <= bstats["p95"] * (100 + threshold)})
    out["ok"] = all(x["ok"] for x in checks)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, help="JSONL records containing tick and duration_ns")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--warmup", type=int, default=0, help="discard this many initial samples")
    parser.add_argument("--min-samples", type=int, default=20)
    for flag in ("max-median-ms", "max-p95-ms", "slow-ms", "max-p95-regression-pct"):
        parser.add_argument("--" + flag, type=nonnegative_decimal)
    parser.add_argument("--max-slow-samples", type=int)
    args = parser.parse_args()
    try:
        out = check(args)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({"ok": False, "invalid_input": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
