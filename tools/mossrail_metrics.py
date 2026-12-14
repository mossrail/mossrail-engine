"""Validate observed §73 events and produce a deterministic read-only report."""
from collections import defaultdict
import re

from mossrail_document import Fault, decode, sha
from mossrail_metrics_quality import summarize as quality
from mossrail_metrics_times import summarize as times
from mossrail_metrics_usage import summarize as usage

SCHEMA = "mossrail.metrics-events/v1"
REPORT = "mossrail.metrics-report/v1"
INPUT_LIMIT = 1024 * 1024
MAX_EVENTS = 4096
MAX_TASKS = 256
MAX_TIME = 4_000_000_000_000
MAX_MEASUREMENT = 1_000_000_000_000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
CURRENCY = re.compile(r"[A-Z]{3}\Z")
COMMON = frozenset(("task", "kind", "at_ms"))
SINGLE = frozenset(("task_started", "first_playable", "implementation_completed", "task_finished"))


def bounded(lo=0, hi=MAX_MEASUREMENT):
    return lambda x: type(x) is int and lo <= x <= hi


def matches(pattern):
    return lambda x: type(x) is str and pattern.fullmatch(x) is not None


def boolean(x):
    return type(x) is bool


IDENTIFIER = matches(ID)
TIME = bounded(0, MAX_TIME)
EVENTS = {
    "task_started": {}, "first_playable": {}, "implementation_completed": {},
    "task_finished": {"success": boolean},
    "tokens": {"input": bounded(), "output": bounded()},
    "api_call": {"ok": boolean},
    "correction": {}, "human_intervention": {},
    "regression": {"key": IDENTIFIER}, "requirement_met": {"key": IDENTIFIER},
    "visual": {"score_ppm": bounded(0, 1_000_000)}, "bug": {"key": IDENTIFIER},
    "build": {"duration_ms": bounded(), "memory_bytes": bounded(), "executable_bytes": bounded()},
    "runtime": {"frames": bounded(0, 100_000_000), "duration_ms": bounded(1), "memory_bytes": bounded()},
    "cost": {"amount_micros": bounded(), "currency": matches(CURRENCY)},
}


def invalid(message, line=None, code="MR_METRICS_SCHEMA"):
    raise Fault(code, message, **({"event_index": line} if line is not None else {}))


def checked(data):
    if len(data) > INPUT_LIMIT:
        invalid("Metrics event file exceeds 1 MiB.")
    try:
        parsed = decode(data)
    except Fault:
        invalid("Expected strict UTF-8 metrics JSON without repeated keys.")
    if (type(parsed) is not dict or set(parsed) != {"schema", "events"}
            or parsed["schema"] != SCHEMA or type(parsed["events"]) is not list
            or len(parsed["events"]) > MAX_EVENTS):
        invalid("Expected metrics events v1 with at most 4096 events.")
    groups = defaultdict(list)
    milestones = defaultdict(set)
    for index, row in enumerate(parsed["events"]):
        if type(row) is not dict or not COMMON <= row.keys():
            invalid("Expected task, kind and event time.", index)
        task, kind, moment = (row[k] for k in ("task", "kind", "at_ms"))
        if not IDENTIFIER(task) or not TIME(moment) or type(kind) is not str or kind not in EVENTS:
            invalid("Unknown kind or invalid task identifier or event time.", index)
        fields = EVENTS[kind]
        if row.keys() != COMMON | fields.keys() or any(not valid(row[key]) for key, valid in fields.items()):
            invalid("Event fields do not match the supported kind.", index)
        if task not in groups and len(groups) >= MAX_TASKS:
            invalid("Expected at most 256 task identifiers.", index)
        previous, seen = groups[task], milestones[task]
        if ((not previous and kind != "task_started")
                or (previous and previous[-1]["at_ms"] > moment)
                or "task_finished" in seen or (kind in SINGLE and kind in seen)):
            invalid("Task events must start once, follow time order and stop when finished.",
                    index, "MR_METRICS_TIMELINE")
        if kind in SINGLE:
            seen.add(kind)
        previous.append(row)
    return parsed["events"], groups


def merge_summaries(events):
    return {**usage(events), **times(events), **quality(events)}


def report(workspace, source):
    raw, _ = workspace.read(source, INPUT_LIMIT)
    events, groups = checked(raw)
    return {"schema": REPORT, "source_sha256": sha(raw),
            "summary": merge_summaries(events),
            "tasks": [{"task": key, "summary": merge_summaries(groups[key])}
                      for key in sorted(groups)]}
