#!/usr/bin/env python3
"""Summarize native 2D rigid-body samples and draw a numeric debug overlay."""
import argparse
from contextlib import ExitStack
from collections import Counter
import math
import os
from pathlib import Path
import sys

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, decode, encode, write_new


CODE = "MR_RIGID_DEBUG"
MAX_TRACE = 32 * 1024 * 1024
MAX_TICKS = 3600
MAX_ROWS = 100_000
MAX_BODY_ID = 2**32 - 1
SCHEMA = "mossrail.rigid2d-debug/v1"


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def number(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi


def vector(value, limit):
    need(type(value) is list and len(value) == 2 and all(number(v, -limit, limit) for v in value),
         "Invalid native planar vector.")
    return value[:]


def pair(raw, bodies):
    a, b = raw.get("a"), raw.get("b")
    need(integer(a, 1, MAX_BODY_ID) and integer(b, 1, MAX_BODY_ID) and a != b
         and a in bodies and b in bodies, "Native contact refers to invalid or unknown bodies.")
    return a, b


def summarize(report, tick=None):
    """Return metrics and final-state contact geometry without simulating physics."""
    need(type(report) is dict and integer(report.get("hz"), 30, 240),
         "Expected a bounded native rigid-shape-2d report.")
    rows = report.get("samples")
    need(type(rows) is list and 1 <= len(rows) <= MAX_TICKS
         and all(type(row) is dict for row in rows), "Native report has invalid sample rows.")
    selection = rows[-1].get("tick") if tick is None else tick
    need(integer(selection, 1, MAX_TICKS), "Select an existing native physics tick.")
    prev = 0
    selected = None
    budget = 0
    contact_count = nonzero_contacts = 0
    peak = 0
    pairs = Counter()
    intervals = []
    active = {}
    stream_fields = ["sensor_events" in row for row in rows]
    sensors = all(stream_fields)
    need(sensors or not any(stream_fields), "Native sensor stream is inconsistently sampled.")
    for row in rows:
        time = row.get("tick")
        need(integer(time, prev + 1, MAX_TICKS), "Native ticks must increase strictly.")
        interval_start, prev = prev, time
        bodies, contacts = row.get("bodies"), row.get("contacts")
        events = row["sensor_events"] if sensors else []
        need(type(bodies) is list and len(bodies) <= 128 and type(contacts) is list
             and type(events) is list, "Invalid native physics sample shape.")
        budget += len(bodies) + len(contacts) + len(events)
        need(budget <= MAX_ROWS, "Native physics evidence exceeds the row budget.")
        centers = {}
        for body in bodies:
            need(type(body) is dict and integer(body.get("id"), 1, MAX_BODY_ID) and body["id"] not in centers,
                 "Duplicate or invalid native body ID.")
            centers[body["id"]] = vector(body.get("center"), 1e12)
        current_contacts = []
        for raw in contacts:
            need(type(raw) is dict and raw.keys() == {"a", "b", "point", "normal", "impulse"},
                 "Incomplete native contact sample.")
            a, b = pair(raw, centers)
            at, normal = vector(raw["point"], 1e12), vector(raw["normal"], 1.00001)
            need(abs(math.hypot(*normal) - 1) <= 1e-5, "Native contact normal is not a unit vector.")
            impulse = raw["impulse"]
            need(number(impulse, 0, 1e15), "Invalid native contact impulse.")
            contact_count += 1
            nonzero_contacts += impulse > 0
            peak = max(peak, impulse)
            pairs[tuple(sorted((a, b)))] += 1
            if time == selection:
                current_contacts.append({"a": a, "b": b, "point": at, "normal": normal, "impulse": impulse})
        current_events = []
        last_event = interval_start + 1
        for event in events:
            need(type(event) is dict and event.keys() == {"a", "b", "type", "tick"}
                 and event["type"] in ("begin", "end") and integer(event["tick"], last_event, time),
                 "Invalid native sensor transition or interval.")
            last_event = event["tick"]
            ab = pair(event, centers)
            need(ab[0] < ab[1], "Native sensor IDs must be in deterministic order.")
            if event["type"] == "begin":
                need(ab not in active, "Sensor pair entered twice without an exit.")
                life = {"a": ab[0], "b": ab[1], "entered": last_event, "exited": None}
                active[ab] = life
                intervals.append(life)
            else:
                need(ab in active, "Sensor pair exited without an observed enter.")
                active.pop(ab)["exited"] = last_event
            if time == selection:
                current_events.append(dict(event))
        if time == selection:
            selected = {"tick": time, "bodies": [{"id": key, "center": value}
                                                for key, value in sorted(centers.items())],
                        "contacts": current_contacts, "sensor_events": current_events if sensors else None}
    need(selected is not None, "Requested physics tick was not sampled.")
    return {"schema": SCHEMA, "hz": report["hz"], "samples": len(rows),
            "first_tick": rows[0]["tick"], "last_tick": rows[-1]["tick"],
            "contacts_observed": contact_count, "nonzero_impulse_contacts": nonzero_contacts,
            "peak_normal_impulse": peak if contact_count else None,
            "contact_pairs": [{"a": a, "b": b, "contacts_observed": count} for (a, b), count in sorted(pairs.items())],
            "sensor_lifecycles": intervals if sensors else None,
            "selected_sample": selected}


def svg_overlay(summary):
    """Generate a tiny static SVG from numeric native points, never raw markup."""
    row = summary["selected_sample"]
    data = [body["center"] for body in row["bodies"]] + [contact["point"] for contact in row["contacts"]]
    xs, ys = ([a[i] for a in data] or [0.] for i in (0, 1))
    world_x, world_y = min(xs), min(ys)
    extent_x, extent_y = max(xs) - world_x, max(ys) - world_y
    scale = min(560 / max(extent_x, 1), 280 / max(extent_y, 1))
    margin_x, margin_y = (640 - extent_x * scale) / 2, (360 - extent_y * scale) / 2

    def point(v):
        return margin_x + (v[0] - world_x) * scale, margin_y + (v[1] - world_y) * scale

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">',
           '<title>Native physics contact overlay</title><rect width="640" height="360" fill="#061322"/>']
    for body in row["bodies"]:
        x, y = point(body["center"])
        svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="4" fill="#87bfff"/>')
        svg.append(f'<text x="{x+7:.3f}" y="{y-5:.3f}" fill="#f4f8ff" font-size="12">{body["id"]}</text>')
    for contact in row["contacts"]:
        x, y = point(contact["point"])
        nx, ny = contact["normal"]
        svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="2.5" fill="#ffd86e"/>')
        svg.append(f'<line x1="{x:.3f}" y1="{y:.3f}" x2="{x+nx*14:.3f}" y2="{y+ny*14:.3f}"'
                   ' stroke="#ffd86e" stroke-width="1.5"/>')
    svg.append(f'<text x="12" y="22" fill="#f4f8ff" font-size="14">Native tick {row["tick"]}</text></svg>')
    return "\n".join(svg) + "\n"


def local_path(value):
    raw = os.fspath(value)
    need(type(raw) is str and raw.isprintable() and raw.rsplit("/", 1)[-1] not in ("", ".", "..")
         and ".." not in Path(raw).parts, "Expected an explicit local filename.")
    return Path(os.path.abspath(raw))


def read_trace(value):
    path = local_path(value)
    with project_root(path.parent) as root, file_fd(root, path.name) as (fd, info):
        need(0 < info.st_size <= MAX_TRACE, "Native report exceeds its byte budget.")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(MAX_TRACE + 1)
        need(len(raw) == info.st_size, "Native report changed while reading.")
    return decode(raw)


def write_local(outputs):
    with ExitStack() as stack:
        targets, seen = [], set()
        for requested, content in outputs:
            path = local_path(requested)
            root = stack.enter_context(project_root(path.parent))
            st = os.fstat(root)
            identity = (st.st_dev, st.st_ino, path.name)
            need(identity not in seen, "Native debug outputs must have different local names.")
            seen.add(identity)
            try:
                os.stat(path.name, dir_fd=root, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise Fault(CODE, "Refusing to overwrite an existing debug output.")
            targets.append((root, path.name, content))
        for root, name, content in targets:
            write_new(root, name, content, mode=0o600)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--out", required=True)
    parser.add_argument("--tick", type=int)
    parser.add_argument("--svg")
    options = parser.parse_args(argv)
    try:
        result = summarize(read_trace(options.source), options.tick)
        outputs = [(options.out, encode(result))]
        if options.svg:
            outputs.append((options.svg, svg_overlay(result).encode("ascii")))
        write_local(outputs)
    except (Fault, InventoryError, OSError, TypeError, ValueError) as exc:
        message = str(exc) if isinstance(exc, Fault) and exc.data["code"] == CODE else (
            "Cannot read the native report or write new local debug artifacts.")
        sys.stderr.buffer.write(encode({"diagnostics": [{"code": CODE, "severity": "error", "message": message}]}))
        return 2
    sys.stdout.buffer.write(encode({"schema": SCHEMA, "written": True, "overlay": bool(options.svg)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
