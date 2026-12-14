"""Check declared lifecycle invariants against native replay event telemetry."""
import re
from collections import Counter

from mossrail_document import Fault


FIELDS = {"kind", "id", "minimum_goal_frame", "terminal", "defeat_event",
          "progress_events", "transitions", "max_event_repeats", "max_cycle_repeats"}
SYMBOL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
MAX_ITEMS = 64
MAX_LIMIT = 1_000_000


def need(condition, explanation):
    if not condition:
        raise Fault("MR_GAMEPLAY_SCHEMA", explanation)


def symbol(value):
    return type(value) is str and SYMBOL.fullmatch(value) is not None


def number(value):
    return type(value) is int and 0 <= value <= MAX_LIMIT


def entries(value):
    return type(value) is list and len(value) <= MAX_ITEMS


def validate(check):
    need(type(check) is dict and check.keys() == FIELDS and check["kind"] == "lifecycle"
         and symbol(check["id"]), "Expected a named lifecycle check.")
    need(number(check["minimum_goal_frame"]) and number(check["max_cycle_repeats"]),
         "Expected bounded lifecycle frame and cycle limits.")
    need(check["terminal"] in ("victory", "defeat", "either")
         and (check["defeat_event"] is None or symbol(check["defeat_event"])),
         "Expected victory, defeat or either and an optional defeat event.")
    progress, transitions, caps = (check[key] for key in ("progress_events", "transitions", "max_event_repeats"))
    need(entries(progress) and all(symbol(value) for value in progress),
         "Expected a bounded list of progress events.")
    need(entries(transitions) and all(type(edge) is dict and edge.keys() == {"from", "to"}
         and symbol(edge["from"]) and symbol(edge["to"]) for edge in transitions),
         "Expected bounded from/to transition declarations.")
    need(entries(caps) and all(type(cap) is dict and cap.keys() == {"type", "max"}
         and symbol(cap["type"]) and number(cap["max"]) for cap in caps),
         "Expected bounded event repetition caps.")
    need(len({cap["type"] for cap in caps}) == len(caps), "Event repetition caps must be unique.")
    return check


def repeats(events, word):
    """Maximum contiguous consecutive exact copies in the declared projection.

    Copies are whole, nonoverlapping words. A single event type is handled
    by event-count caps instead of being treated as a progress cycle.
    """
    kinds = frozenset(word)
    if len(kinds) < 2:
        return 0
    projected = [event for event, _ in events if event in kinds]
    width = len(word)
    # Cache streaks ending by start modulo width to allow overlapping
    # candidate starts; copies in any one streak never overlap.
    streak = [0] * width
    best = 0
    for start in range(len(projected) - width + 1):
        lane = start % width
        streak[lane] = streak[lane] + 1 if projected[start:start + width] == word else 0
        best = max(best, streak[lane])
    return best


def evaluate(frames, check):
    """Evaluate normalized frames; do not attach or rewrite data in the replay."""
    validate(check)
    first_goal = first_defeat = None
    events = []
    for row in frames:
        frame = row["frame"]
        if row.get("goal") is True and first_goal is None:
            first_goal = frame
        for event in row.get("events", ()):
            kind = event["type"]
            events.append((kind, frame))
            if kind == check["defeat_event"] and first_defeat is None:
                first_defeat = frame

    progress = check["progress_events"]
    matched = []
    for kind, frame in events:
        if len(matched) < len(progress) and kind == progress[len(matched)]:
            matched.append(frame)

    declared_edges = check["transitions"]
    endpoints = {event for edge in declared_edges for event in edge.values()}
    projected = [(kind, frame) for kind, frame in events if kind in endpoints]
    seen = []
    for (before, a), (after, b) in zip(projected, projected[1:]):
        if len(seen) < len(declared_edges):
            edge = declared_edges[len(seen)]
            if (before, after) == (edge["from"], edge["to"]):
                seen.append({"from_frame": a, "to_frame": b})

    counts = Counter(kind for kind, _ in events)
    caps = [{"type": cap["type"], "max": cap["max"], "observed": counts[cap["type"]]}
            for cap in check["max_event_repeats"]]
    limit = check["max_cycle_repeats"]
    cycles = repeats(events, progress) if limit else None
    actual = ("conflict" if first_goal is not None and first_defeat is not None else
              "victory" if first_goal is not None else "defeat" if first_defeat is not None else "none")
    issues = []
    if actual not in ("victory", "defeat") or check["terminal"] not in ("either", actual):
        issues.append("terminal")
    if first_goal is not None and first_goal < check["minimum_goal_frame"]:
        issues.append("early_goal")
    if len(matched) != len(progress):
        issues.append("progress_order")
    if len(seen) != len(declared_edges):
        issues.append("transition_order")
    if any(cap["observed"] > cap["max"] for cap in caps):
        issues.append("event_repeats")
    if cycles is not None and cycles > limit:
        issues.append("progress_cycle")
    return {"passed": not issues, "evidence": {
        "terminal": actual, "goal_frame": first_goal, "defeat_frame": first_defeat,
        "minimum_goal_frame": check["minimum_goal_frame"],
        "progress_frames": matched, "transition_frames": seen, "event_repeats": caps,
        "max_consecutive_progress_cycles": cycles, "issues": issues,
    }}
