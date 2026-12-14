"""Read-only machine and human views of the same local monitor journal."""
from collections import Counter
from copy import deepcopy
import hashlib
import json

from mossrail_monitor_observations import KINDS

SCHEMA = "mossrail.monitor-status/v1"
RECENT = 64
OBSERVATION_FIELDS = {"kind", "operation", "subject", "status", "detail"}


def status(records, *, full=False):
    """Summarize trusted records, retaining the order of events in each session.

    The SHA-256 covers the complete snapshot (canonical JSON sorted by
    session), not just the visible tail. It is not an authentication proof.
    """
    from mossrail_monitor_store import STATE, state

    ordered = sorted(records, key=lambda record: record["session"])
    keep_all = full and len(ordered) == 1
    digest = hashlib.sha256()
    digest.update(b"[")
    sessions, agents = [], set()
    states, all_kinds = Counter(), Counter()
    event_total = 0
    for index, record in enumerate(ordered):
        if index:
            digest.update(b",")
        digest.update(json.dumps(record, sort_keys=True, ensure_ascii=True, allow_nan=False,
                                 separators=(",", ":")).encode("ascii"))
        session, agent, events = (record[key] for key in ("session", "agent", "events"))
        current = state(record)
        agents.add(agent)
        states[current] += 1
        event_total += len(events)
        event_counts = Counter(event["kind"] for event in events)
        all_kinds.update(event_counts)
        skip = 0 if keep_all else max(0, len(events) - RECENT)
        sessions.append({
            "session": session, "agent": agent, "state": current,
            "event_counts": dict(sorted(event_counts.items())),
            "event_total": len(events), "events_truncated": skip,
            "history": [{"index": pos, "kind": event["kind"]} for pos, event in enumerate(events)
                        if pos >= skip and event["kind"] in STATE],
            "events": deepcopy(events[skip:]),
        })
    digest.update(b"]")
    return {
        "schema": SCHEMA, "sessions": sessions,
        "counts": {"sessions": len(sessions), "agents": len(agents), "events": event_total,
                   "states": dict(sorted(states.items())), "event_counts": dict(sorted(all_kinds.items()))},
        "source_sha256": digest.hexdigest(),
    }


def _display(value):
    return "".join(char if char.isprintable() else json.dumps(char, ensure_ascii=True)[1:-1]
                   for char in str(value))


def text(report):
    """Show the same projected events and counts as the structured report."""
    counts = report["counts"]
    lines = [
        f"Monitor local: {counts['agents']} agente(s), {counts['sessions']} sessão(ões), "
        f"{counts['events']} evento(s).",
        "Observações são relatos; não confirmam ações nem concedem aprovação.",
        f"SHA-256 do estado observado: {report['source_sha256']}",
    ]
    for session in report["sessions"]:
        lines.append(
            f"{_display(session['session'])} | agente {_display(session['agent'])} | "
            f"estado {_display(session['state'])} | {session['event_total']} evento(s)"
        )
        lines.append("  categorias: " + ", ".join(f"{_display(k)}={n}"
                                                    for k, n in session["event_counts"].items()))
        skip = session["events_truncated"]
        if skip:
            lines.append(f"  {skip} evento(s) anterior(es) omitido(s).")
        for index, event in enumerate(session["events"], start=skip):
            kind = _display(event["kind"])
            if event["kind"] in KINDS and event.keys() == OBSERVATION_FIELDS:
                operation, subject, state, detail = (_display(event[k]) for k in
                                                      ("operation", "subject", "status", "detail"))
                suffix = f": {detail}" if detail else ""
                lines.append(f"  [{index}] relato {kind} ({state}) | {operation} | {subject}{suffix}")
            else:
                details = {k: v for k, v in event.items() if k != "kind"}
                suffix = " " + json.dumps(details, sort_keys=True, ensure_ascii=True,
                                           separators=(",", ":")) if details else ""
                lines.append(f"  [{index}] {kind}{suffix}")
    return "\n".join(lines) + "\n"
