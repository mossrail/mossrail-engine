#!/usr/bin/env python3
"""Offline, consent-acknowledged aggregation of bounded portable playtest reports."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import io
import json
import os
from pathlib import Path
import secrets
import sys

from asset_inventory import InventoryError, file_fd, inode, project_root
from mossrail_document import Fault, decode, encode


CODE = "MR_PLAYTEST_COHORT"
SCHEMA = "mossrail.playtest-session/v1"
REPORT = "mossrail.playtest-cohorts/v1"
FIELDS = {"schema", "arm", "outcome", "ticks", "level_ticks", "events", "cells",
          "routes", "performance", "stability", "feedback"}
EVENTS = frozenset(("goal", "coin", "jump", "step", "land", "interact", "volume_enter", "volume_exit",
                    "ability_used", "ability_denied", "defeated", "respawn"))
OUTCOMES = ("completed", "abandoned", "stopped")
MAX_FILE = 1024 * 1024
MAX_SESSIONS = 64
MAX_TICKS = 3600
MAX_ROWS = 1024
MAX_INTERVAL_MS = 1000
MAX_EVENTS = 921_600
MAX_ERRORS = 3600
MIN_SUPPORT = 3
FPS = 60


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def point(value):
    need(type(value) is list and len(value) == 2 and all(integer(axis, 0, 31) for axis in value),
         "Invalid coarse playtest coordinates.")
    return tuple(value)


def validate(session):
    need(type(session) is dict and session.keys() == FIELDS and session["schema"] == SCHEMA
         and session["arm"] in ("A", "B") and session["outcome"] in OUTCOMES,
         "Expected an exact playtest session report.")
    ticks = session["ticks"]
    need(integer(ticks, 0, MAX_TICKS) and integer(session["level_ticks"], 0, ticks),
         "Invalid bounded playtest timing.")
    feedback = session["feedback"]
    need(feedback is None or integer(feedback, 1, 5), "Invalid numeric playtest feedback.")
    counts = session["events"]
    need(type(counts) is dict and counts.keys() <= EVENTS
         and all(integer(n, 1, MAX_EVENTS) for n in counts.values()), "Invalid playtest event summary.")
    perf, stability = session["performance"], session["stability"]
    need(type(perf) is dict and perf.keys() == {"samples", "total_ms", "max_ms", "slow"}
         and integer(perf["samples"], 0, MAX_TICKS), "Invalid browser-cadence summary.")
    samples = perf["samples"]
    need(integer(perf["max_ms"], bool(samples), MAX_INTERVAL_MS)
         and integer(perf["total_ms"], max(samples, perf["max_ms"]), samples * perf["max_ms"])
         and integer(perf["slow"], 0, samples) and bool(perf["slow"]) == (perf["max_ms"] >= 34),
         "Inconsistent browser-cadence counters.")
    need(type(stability) is dict and stability.keys() == {"errors"}
         and integer(stability["errors"], 0, MAX_ERRORS), "Invalid local runtime stability count.")
    cells, routes = {}, {}
    for key in ("cells", "routes"):
        need(type(session[key]) is list and len(session[key]) <= MAX_ROWS,
             "Playtest spatial rows exceed their budget.")
    for row in session["cells"]:
        need(type(row) is dict and row.keys() == {"x", "y", "n"} and integer(row["n"], 1, ticks),
             "Invalid playtest cell counter.")
        cell = point([row["x"], row["y"]])
        need(cell not in cells, "Duplicate playtest cell row.")
        cells[cell] = row["n"]
    for row in session["routes"]:
        need(type(row) is dict and row.keys() == {"from", "to", "n"} and integer(row["n"], 1, ticks),
             "Invalid playtest route counter.")
        start, end = point(row["from"]), point(row["to"])
        edge = (start, end)
        need(start in cells and end in cells and edge not in routes
             and abs(start[0] - end[0]) + abs(start[1] - end[1]) == 1,
             "Playtest route must join two different adjacent observed cells.")
        routes[edge] = row["n"]
    need(sum(cells.values()) <= ticks and sum(routes.values()) <= max(0, ticks - 1),
         "Inconsistent playtest spatial sample totals.")
    return {**session, "cells": cells, "routes": routes}


def rounded(numerator, denominator):
    return (2 * numerator + denominator) // (2 * denominator)


def duration(ticks):
    ticks = sorted(ticks)
    n = len(ticks)
    return {"mean_ms": rounded(sum(ticks) * 1000, n * FPS),
            "median_ms": rounded((ticks[(n - 1) // 2] + ticks[n // 2]) * 500, FPS)}


def spatial(sessions, kind):
    support = Counter()
    totals = Counter()
    for session in sessions:
        counts = session[kind]
        support.update(counts.keys())
        totals.update(counts)
    rows = []
    for key in sorted(totals):
        if support[key] < MIN_SUPPORT:
            continue
        geometry = {"x": key[0], "y": key[1]} if kind == "cells" else {"from": list(key[0]), "to": list(key[1])}
        rows.append({**geometry, "observed_count": totals[key], "supporting_sessions": support[key]})
    return rows


def coverage(n):
    return "unobserved" if not n else "below_threshold" if n < MIN_SUPPORT else "reported"


def cohort(sessions):
    total = len(sessions)
    outcomes = Counter(row["outcome"] for row in sessions)
    counts = Counter()
    event_support = Counter()
    feedback = []
    perf = []
    errors = []
    event_sessions = death_sessions = deaths = 0
    for row in sessions:
        counts.update(row["events"])
        event_support.update(row["events"].keys())
        event_sessions += bool(row["events"])
        if row["events"].get("defeated", 0):
            death_sessions += 1
            deaths += row["events"]["defeated"]
        if row["feedback"] is not None:
            feedback.append(row["feedback"])
        if row["performance"]["samples"]:
            perf.append(row["performance"])
        if row["performance"]["samples"] or row["stability"]["errors"]:
            errors.append(row["stability"]["errors"])
    samples = sum(row["samples"] for row in perf)
    return {
        "sessions": total,
        "outcomes": {outcome: outcomes[outcome] for outcome in OUTCOMES},
        "completion_ppm": rounded(outcomes["completed"] * 1_000_000, total),
        "abandonment_ppm": rounded(outcomes["abandoned"] * 1_000_000, total),
        "game_time": duration([row["ticks"] for row in sessions]),
        "level_time": duration([row["level_ticks"] for row in sessions]),
        "events": {kind: {"count": count, "sessions": event_support[kind]}
                   for kind, count in sorted(counts.items()) if event_support[kind] >= MIN_SUPPORT},
        "event_reporting_sessions": event_sessions if event_sessions >= MIN_SUPPORT else None,
        "deaths_observed": {"count": deaths, "sessions": death_sessions} if death_sessions >= MIN_SUPPORT else None,
        "feedback": {"mean_milli": rounded(sum(feedback) * 1000, len(feedback)),
                     "sessions": len(feedback)} if len(feedback) >= MIN_SUPPORT else None,
        "browser_cadence": {"sessions": len(perf), "samples": samples,
                            "mean_interval_milli_ms": rounded(sum(row["total_ms"] for row in perf) * 1000, samples),
                            "max_interval_ms": max(row["max_ms"] for row in perf),
                            "slow_samples": sum(row["slow"] for row in perf)} if len(perf) >= MIN_SUPPORT else None,
        "runtime_stability": {"sessions": len(errors), "errors_observed": sum(errors)} if len(errors) >= MIN_SUPPORT else None,
        "coverage": {"event_reporting": coverage(event_sessions), "deaths": coverage(death_sessions),
                     "feedback": coverage(len(feedback)), "browser_cadence": coverage(len(perf)),
                     "runtime_stability": coverage(len(errors))},
        "heatmap": spatial(sessions, "cells"),
        "routes": spatial(sessions, "routes"),
    }


def aggregate(sessions):
    cohorts = defaultdict(list)
    for row in sessions:
        row = validate(row)
        cohorts[row["arm"]].append(row)
    need(all(len(cohorts[name]) >= MIN_SUPPORT for name in ("A", "B")),
         "Each arm needs at least three provided session files before any export.")
    arms = {arm: cohort(cohorts[arm]) for arm in ("A", "B")}
    return {
        "schema": REPORT, "arms": arms, "native_hz": FPS,
        "minimum_sessions_per_arm": MIN_SUPPORT, "minimum_spatial_support": MIN_SUPPORT,
        "minimum_optional_metric_support": MIN_SUPPORT,
        "comparison": {metric + "_B_minus_A": arms["B"][metric] - arms["A"][metric]
                       for metric in ("completion_ppm", "abandonment_ppm")},
        "notes": [
            "Local descriptive study; no causal, anonymity or deduplication claims.",
            "Coverage counts are provided files, not independently verified people or sessions.",
            "The same file inode is refused; independent copies cannot reliably be distinguished.",
            "Stopped is not abandonment; missing defeat events are not proof of zero deaths.",
            "Cadence samples are browser intervals, not performance benchmarks.",
        ],
    }


def local_path(value):
    raw = os.fspath(value)
    need(type(raw) is str and raw.isprintable() and raw.rsplit("/", 1)[-1] not in ("", ".", "..")
         and ".." not in Path(raw).parts, "Expected an explicit local filename.")
    return Path(os.path.abspath(raw))


def read_inputs(paths):
    need(2 * MIN_SUPPORT <= len(paths) <= MAX_SESSIONS, "Expected 6–64 local playtest reports.")
    results, seen = [], set()
    for supplied in paths:
        source = local_path(supplied)
        with project_root(source.parent) as parent, file_fd(parent, source.name) as (fd, info):
            identity = inode(info)
            need(identity not in seen, "The same reported file cannot count twice.")
            seen.add(identity)
            need(0 < info.st_size <= MAX_FILE, "Playtest source exceeds its file size limit.")
            with os.fdopen(os.dup(fd), "rb") as stream:
                contents = stream.read(MAX_FILE + 1)
            need(len(contents) == info.st_size, "Playtest source changed while reading.")
            results.append(decode(contents))
    return results


def csv_summary(report):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("arm", "metric", "value"))
    for arm, values in report["arms"].items():
        writer.writerow((arm, "sessions", values["sessions"]))
        for key in ("completion_ppm", "abandonment_ppm"):
            writer.writerow((arm, key, values[key]))
        for label in ("outcomes", "game_time", "level_time", "deaths_observed", "feedback",
                      "browser_cadence", "runtime_stability"):
            for field, number in (values[label] or {}).items():
                writer.writerow((arm, label + "." + field, number))
        for event, entry in values["events"].items():
            writer.writerow((arm, "event." + event, entry["count"]))
    return stream.getvalue().encode("ascii")


def same_named_file(parent, name, handle):
    try:
        return inode(os.stat(name, dir_fd=parent, follow_symlinks=False)) == inode(os.fstat(handle))
    except FileNotFoundError:
        return False


def save(outputs):
    """Preflight, stage and exclusively publish each file; no cross-file atomicity."""
    with ExitStack() as stack:
        selected = []
        used = set()
        for path, payload in outputs:
            dest = local_path(path)
            parent = stack.enter_context(project_root(dest.parent))
            key = (inode(os.fstat(parent)), dest.name)
            need(key not in used, "Cohort JSON and CSV destinations must be distinct.")
            used.add(key)
            try:
                os.stat(dest.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise Fault(CODE, "Cohort output refuses to overwrite an existing entry.")
            selected.append((parent, dest.name, payload))
        staged, linked = [], []
        try:
            for parent, name, payload in selected:
                temp = ".mossrail-playtest-" + secrets.token_hex(12)
                handle = os.open(temp, os.O_WRONLY | os.O_NOFOLLOW | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
                                 0o600, dir_fd=parent)
                staged.append((parent, name, temp, handle))
                with os.fdopen(os.dup(handle), "wb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
            for parent, name, _, handle in staged:
                os.link(f"/proc/self/fd/{handle}", name, dst_dir_fd=parent, follow_symlinks=True)
                linked.append((parent, name, handle))
            for parent, _, _, _ in staged:
                os.fsync(parent)
        except OSError:
            # Only remove links to the exact inodes we just published if a
            # competing publisher prevented the complete requested export.
            for parent, name, handle in linked:
                if same_named_file(parent, name, handle):
                    os.unlink(name, dir_fd=parent)
                    os.fsync(parent)
            raise
        finally:
            for parent, _, temp, handle in staged:
                try:
                    if same_named_file(parent, temp, handle):
                        os.unlink(temp, dir_fd=parent)
                        os.fsync(parent)
                finally:
                    os.close(handle)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Fault(CODE, "Expected consent acknowledgement, an output and local session report files.")


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--ack-consent", action="store_true")
    parser.add_argument("--out", required=True)
    parser.add_argument("--csv")
    parser.add_argument("sessions", nargs="+")
    try:
        args = parser.parse_args(argv)
        need(args.ack_consent, "Explicitly acknowledge consent before aggregating local reports.")
        report = aggregate(read_inputs(args.sessions))
        outputs = [(args.out, encode(report))]
        if args.csv is not None:
            outputs.append((args.csv, csv_summary(report)))
        save(outputs)
    except (Fault, OSError, InventoryError, ValueError, TypeError, RecursionError) as exc:
        message = str(exc) if isinstance(exc, Fault) and exc.data["code"] == CODE else (
            "Invalid or inaccessible playtest report or local publication target.")
        print(json.dumps({"diagnostics": [{"code": CODE, "severity": "error", "message": message}]}),
              file=sys.stderr)
        return 2
    print(json.dumps({"written": True, "csv": args.csv is not None}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
