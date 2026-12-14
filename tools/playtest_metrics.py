#!/usr/bin/env python3
"""Offline aggregate playtest metrics for consented native telemetry."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import sys
from statistics import median

sys.dont_write_bytecode = True
from replay_compare import Invalid, trace

MAX_SESSIONS = 64
MIN_COHORT = 3
MAX_EVENTS = 32
EVENT_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_.:-]{0,63}", re.ASCII)


def valid_event(value):
    return isinstance(value, str) and EVENT_NAME.fullmatch(value) is not None


def round_half_away(x):
    magnitude = abs(x)
    answer = (2 * magnitude.numerator + magnitude.denominator) // (2 * magnitude.denominator)
    return -answer if x < 0 else answer


def distribution(samples):
    if not samples:
        return None
    return {"min_ms": round_half_away(min(samples)),
            "median_ms": round_half_away(median(samples)),
            "mean_ms": round_half_away(sum(samples) / len(samples)),
            "max_ms": round_half_away(max(samples))}


def cohort(paths, event_names, seen):
    elapsed, to_goal = [], []
    counts = dict.fromkeys(event_names, 0)
    for index, path in enumerate(paths, 1):
        try:
            st = Path(path).stat()
            identity = (st.st_dev, st.st_ino)
            if identity in seen:
                raise Invalid("MR_PLAYTEST_DUPLICATE", "the same trace was supplied more than once")
            seen.add(identity)
            meta, frames = trace(path)
            elapsed.append(Fraction(1000 * len(frames), int(meta["fps"])))
            hit = next((i for i, frame in enumerate(frames, 1) if frame["goal"]), None)
            if hit is not None:
                to_goal.append(Fraction(1000 * hit, int(meta["fps"])))
            for frame in frames:
                for event in frame["events"]:
                    kind = event.get("type") if isinstance(event, dict) else None
                    if not isinstance(kind, str) or not 1 <= len(kind) <= 128 or not kind.isprintable():
                        raise Invalid("MR_PLAYTEST_EVENT", "invalid event type")
                    if kind in counts:
                        counts[kind] += 1
            del frames, meta  # release the session before loading the next
        except (Invalid, OSError, ValueError, RecursionError) as error:
            # Never return path names or trace-derived raw content, including error text.
            if isinstance(error, Invalid):
                code = error.code.removeprefix("MR_REPLAY_")
                if not code.startswith("MR_PLAYTEST_"):
                    code = f"MR_PLAYTEST_{code}"
            elif isinstance(error, OSError):
                code = "MR_PLAYTEST_IO"
            elif isinstance(error, RecursionError):
                code = "MR_PLAYTEST_LIMIT"
            else:
                code = "MR_PLAYTEST_JSON"
            raise SessionError(code, index) from None
    n = len(paths)
    if n < MIN_COHORT:
        return {"sessions": n, "suppressed": True}, None
    rate = Fraction(len(to_goal), n)
    return {"sessions": n, "suppressed": False,
            "goal_reached": len(to_goal), "goal_not_observed": n - len(to_goal),
            "completion_rate_bps": round_half_away(rate * 10_000),
            "recorded_time": distribution(elapsed),
            "time_to_first_goal": distribution(to_goal) if len(to_goal) >= MIN_COHORT else None,
            "requested_event_totals": counts}, rate


class SessionError(ValueError):
    def __init__(self, code, index):
        super().__init__(code)
        self.code = code
        self.index = index


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ack-consent", action="store_true",
                        help="confirm authorization to aggregate the selected recordings")
    parser.add_argument("--event", action="append", default=[], help="exact type to count; repeatable")
    parser.add_argument("--variant", action="append", default=[], metavar="TELEMETRY",
                        help="optional comparison cohort; repeatable")
    parser.add_argument("baseline", metavar="TELEMETRY", nargs="+")
    args = parser.parse_args()
    error = None
    output = {"version": 1, "ok": False}
    scope = "policy"
    if not args.ack_consent:
        error = {"code": "MR_PLAYTEST_CONSENT"}
    elif len(args.baseline) + len(args.variant) > MAX_SESSIONS or len(args.event) > MAX_EVENTS:
        error = {"code": "MR_PLAYTEST_LIMIT"}
    elif not all(valid_event(x) for x in args.event) or len(set(args.event)) != len(args.event):
        error = {"code": "MR_PLAYTEST_POLICY"}
    else:
        seen = set()
        names = sorted(args.event)
        try:
            scope = "baseline"
            baseline, baseline_rate = cohort(args.baseline, names, seen)
            summary = {"mode": "single_cohort", "baseline": baseline}
            if args.variant:
                scope = "variant"
                variant, variant_rate = cohort(args.variant, names, seen)
                summary.update({"mode": "cohort_comparison", "variant": variant,
                                "variant_minus_baseline_completion_bps":
                                    round_half_away((variant_rate - baseline_rate) * 10_000)
                                    if baseline_rate is not None and variant_rate is not None else None})
            output.update(summary, ok=True)
        except SessionError as err:
            error = {"code": err.code, "session": err.index}
    if error:
        output["diagnostic"] = {"scope": scope, **error}
    print(json.dumps(output, separators=(",", ":"), ensure_ascii=True))
    return 0 if output["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(cli())
