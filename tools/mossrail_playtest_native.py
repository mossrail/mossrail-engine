#!/usr/bin/env python3
"""Convert explicitly consented native Framework reports to private playtest summaries."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import stat
import sys

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, decode, write_new

LIMIT = 16 * 1024 * 1024
EVENTS = {"goal", "coin", "jump", "step", "land", "interact", "volume_enter", "volume_exit",
          "ability_used", "ability_denied", "defeated", "respawn"}


class NativeError(ValueError):
    pass


def need(decision, code):
    if not decision:
        raise NativeError(code)


def read_source(path):
    with project_root(path.parent) as directory:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= LIMIT,
                 "MR_PLAYTEST_NATIVE_FILE")
            raw = source.read(LIMIT + 1)
            need(len(raw) <= LIMIT and len(raw) == info.st_size, "MR_PLAYTEST_NATIVE_FILE")
    return decode(raw)


def integer(val, low, high):
    need(type(val) is int and low <= val <= high, "MR_PLAYTEST_NATIVE_TRACE")
    return val


def event_counts(rows, branch, counter):
    need(type(rows) is list and len(rows) <= 2048, "MR_PLAYTEST_NATIVE_TRACE")
    for event in rows:
        need(type(event) is dict and type(event.get("type")) is str, "MR_PLAYTEST_NATIVE_TRACE")
        name = event["type"]
        if name in branch:
            counter[name] += 1
            need(counter[name] <= 921_600, "MR_PLAYTEST_NATIVE_LIMIT")


def convert(doc, arm):
    need(type(doc) is dict and doc.get("schema") == "mossrail.gameplay-framework/v1"
         and arm in ("A", "B"), "MR_PLAYTEST_NATIVE_SCHEMA")
    ticks = integer(doc.get("processed_frames"), 1, 3000)
    rules, rows = doc.get("rules"), doc.get("events")
    need(type(rows) is list and len(rows) <= ticks and type(rules) is dict
         and rules.get("phase") in ("running", "lost", "won"), "MR_PLAYTEST_NATIVE_TRACE")
    previous = -1
    counts = Counter()
    signals = {"ability_used", "ability_denied", "defeated"}
    for row in rows:
        need(type(row) is dict, "MR_PLAYTEST_NATIVE_TRACE")
        frame = integer(row.get("frame"), 0, ticks - 1)
        need(frame > previous, "MR_PLAYTEST_NATIVE_TRACE")
        previous = frame
        event_counts(row.get("engine"), EVENTS - signals - {"respawn"}, counts)
        effects = row.get("effects")
        need(type(effects) is dict, "MR_PLAYTEST_NATIVE_TRACE")
        event_counts(effects.get("signals"), signals, counts)
        rules_at = row.get("rules")
        need(type(rules_at) is dict and type(rules_at.get("respawn")) is bool, "MR_PLAYTEST_NATIVE_TRACE")
        if rules_at["respawn"]:
            counts["respawn"] += 1
    # Native Framework traces are sparse: don't invent a route or browser speed.
    # A native defeat is not voluntary abandonment.
    return {"schema": "mossrail.playtest-session/v1", "arm": arm,
            "outcome": "completed" if rules["phase"] == "won" else "stopped",
            "ticks": ticks, "level_ticks": ticks, "events": dict(sorted(counts.items())),
            "cells": [], "routes": [],
            "performance": {"samples": 0, "total_ms": 0, "max_ms": 0, "slow": 0},
            "stability": {"errors": 0}, "feedback": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("framework_report", type=Path)
    parser.add_argument("--ack-consent", action="store_true")
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.ack_consent:
        print("MR_PLAYTEST_CONSENT", file=sys.stderr)
        return 2
    try:
        session = convert(read_source(args.framework_report), args.arm)
        out = json.dumps(session, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        with project_root(args.out.parent) as folder:
            write_new(folder, args.out.name, out, mode=0o600)
    except NativeError as fault:
        print(str(fault), file=sys.stderr)
        return 2
    except (OSError, Fault, InventoryError, ValueError, RecursionError):
        print("MR_PLAYTEST_NATIVE_IO", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
